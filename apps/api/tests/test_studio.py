import asyncio
import hashlib
import json
import math
import re

import pytest
import typst
from pydantic import ValidationError
from pydantic_ai.exceptions import ModelConnectionError
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.function import FunctionModel
from pydantic_ai.usage import RequestUsage
from rapidfuzz import fuzz

from antibocor.compiler.fixtures import CHUNKS, OBJECTIVES, demo_families
from antibocor.compiler.service import family_report, generate_instances
from antibocor.domain.models import Label, MultipleChoiceFamily
from antibocor.studio import StudioError, ollama
from antibocor.studio.drafts import Draft
from antibocor.studio.gates import validate
from antibocor.studio.retrieval import ABSTAIN_SEMANTIC, CONTEXT_CHARS, candidates, embed_candidates, query, rank, retrieve
from antibocor.studio.realize import drop_statements, statement
from antibocor.studio.service import ChoiceProposal, NumericProposal, assess, author, author_freeform
from antibocor.studio.sources import DEFAULT_SOURCE, Chunk, Source, excerpt, make_pdf_source, make_source, summarize

VARIATION = OBJECTIVES[1]
GOOD = {"answer": {"name": "k", "min": 2, "max": 9, "step": 1, "unit": "RM", "label_ms": "pemalar ubahan k", "label_en": "constant of variation k"},
        "givens": [{"name": "p", "min": 2, "max": 20, "step": 1, "unit": None, "label_ms": "bilangan helaian", "label_en": "number of sheets"}],
        "computed": [{"name": "r", "expression": "k*p", "unit": "RM", "label_ms": "kos", "label_en": "cost", "shown": True}], "relation": "r = k*p", "show_relation": False,
        "context_ms": "Kos mencetak berubah secara langsung dengan bilangan helaian. {p} helai berharga RM{r}.",
        "context_en": "The cost of printing varies directly as the number of sheets. {p} sheets cost RM{r}.",
        "steps": [{"expression": "r/p", "marks": 3, "label_ms": "kos dibahagi bilangan helaian", "label_en": "cost divided by the number of sheets"}],
        "source_chunk_ids": ["sec-2-variation"]}
REVEALS = {**GOOD, "context_ms": GOOD["context_ms"] + " {k}", "context_en": GOOD["context_en"] + " {k}"}
SAMPLED = {**GOOD, "relation": "r = k/p", "computed": [{"name": "z", "expression": "p + 1", "unit": None, "label_ms": "nilai bantuan", "label_en": "helper value", "shown": False}],
           "givens": GOOD["givens"] + [{"name": "r", "min": 1, "max": 60, "step": 1, "unit": "RM", "label_ms": "kos", "label_en": "cost"}]}
NARROW = {**GOOD, "answer": {**GOOD["answer"], "min": 2, "max": 2}}
DIGEST = "sha256:" + "a" * 64
GATES = ["language", "citations", "instances", "answers", "concealment", "siblings", "novelty", "target", "leakage", "units", "consistency", "working"]


def fake_embed(model, texts):
    """Deterministic hashed bag-of-words vectors, L2-normalised."""
    vectors = []
    for text in texts:
        vector = [0.0] * 64
        for word in re.findall(r"\w+", text.casefold()):
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % 64] += 1.0
        norm = math.sqrt(sum(x * x for x in vector)) or 1.0
        vectors.append([x / norm for x in vector])
    return vectors


def fake_retrieval(source=DEFAULT_SOURCE, objective=VARIATION):
    pool, mapped = candidates(source, objective)
    q, *vectors = fake_embed("test", [query(objective), *(c.text for c in pool)])
    return rank(objective, source, pool, {c.sha256: sum(a * b for a, b in zip(q, v)) for c, v in zip(pool, vectors)}, mapped=mapped)


def retrieved(source=DEFAULT_SOURCE, objective=VARIATION):
    return fake_retrieval(source, objective).chunks


def assessed(proposal, existing=None, objective=VARIATION):
    proposal = (ChoiceProposal if "distractors" in proposal else NumericProposal).model_validate(proposal)
    return assess(proposal, objective=objective, family_id="ai.variation.001", source=DEFAULT_SOURCE, retrieved=retrieved(objective=objective),
                  existing=demo_families() if existing is None else existing, marks=3)


def failing(validation):
    return {c.name: c.detail for c in validation.checks if not c.passed}


def drain(events) -> list[dict]:
    """Run an authoring event stream to completion."""
    async def collect():
        return [event async for event in events]
    return asyncio.run(collect())


class Sent(list):
    """Every model request as (messages, settings, output JSON schema), and every warm-up as ``warmed``."""
    warmed: list[str]


def fake_model(monkeypatch, replies):
    """Patch the Ollama boundary with a Pydantic AI FunctionModel; return what each model request received."""
    sent = Sent()
    sent.warmed = []

    def reply(messages, info):
        sent.append((list(messages), info.model_settings, info.model_request_parameters.output_object.json_schema))
        return ModelResponse(parts=[TextPart(json.dumps(next(replies)))], usage=RequestUsage(input_tokens=900, output_tokens=210))
    monkeypatch.setattr(ollama, "chat_model", lambda model, client: FunctionModel(reply))
    monkeypatch.setattr(ollama, "embed", fake_embed)
    monkeypatch.setattr(ollama, "model_digest", lambda model: DIGEST)
    monkeypatch.setattr(ollama, "warm", sent.warmed.append)
    return sent


def standards_pdf(directory) -> bytes:
    """A synthetic DSKP-like document: learning standards in a stroked table across two pages, then plain text."""
    path = directory / "standards.typ"
    head = "[*STANDARD KANDUNGAN*], [*STANDARD PEMBELAJARAN*], [*CATATAN*],"
    path.write_text("\n".join([
        "#set page(width: 210mm, height: 297mm, margin: 15mm)",
        "#set text(size: 10pt)",
        f"#table(columns: (1fr, 2fr, 1fr), stroke: 0.5pt, {head}",
        "  [1.1 Ubahan Langsung], [1.1.1 Menerangkan maksud ubahan langsung bagi dua pemboleh ubah. \\ 1.1.2 Menentukan pemalar ubahan langsung daripada satu pasangan nilai.], [Gunakan situasi harian.],",
        "  [1.2 Ubahan Songsang], [1.2.1 Menerangkan maksud ubahan songsang bagi dua pemboleh ubah.], [],",
        ")",
        "#pagebreak()",
        f"#table(columns: (1fr, 2fr, 1fr), stroke: 0.5pt, {head}",
        "  [], [1.2.2 Menyelesaikan masalah yang melibatkan ubahan songsang.], [Kadar kerja.],",
        ")",
        "#pagebreak()",
        "Nota am bagi guru. Halaman ini tidak mempunyai standard pembelajaran.",
    ]), encoding="utf-8")
    return typst.compile(str(path), root=str(directory), timestamp=0)


def test_sources_are_chunked_with_offsets_and_hashes():
    assert [(c.id, c.objective_id) for c in DEFAULT_SOURCE.chunks] == [("sec-1-linear", "algebra.linear"), ("sec-2-variation", "relations.variation"), ("sec-3-consumer", "consumer.money"),
                                                                       ("sec-4-motion", "measurement.motion"), ("sec-5-notice", None)]
    assert "not an official curriculum document" in DEFAULT_SOURCE.attribution
    source = make_source("s", "t", "First part\nline\n\nSecond part", "test", "Test attribution")
    assert [c.text for c in source.chunks] == ["First part\nline", "Second part"]
    assert source.text[source.chunks[1].start:source.chunks[1].end] == "Second part"
    assert [c.chunk_id for c in retrieved()] == ["sec-2-variation"]


def test_proposal_contract_forbids_ids_and_unknown_fields():
    with pytest.raises(ValidationError):
        NumericProposal.model_validate({**GOOD, "family_id": "injected"})
    with pytest.raises(ValidationError):
        NumericProposal.model_validate({**GOOD, "relation": "__import__('os')"})


def test_gates_record_every_check_with_its_evidence():
    family, validation, notes = assessed(GOOD)
    assert validation.passed and notes == [] and family.family_id == "ai.variation.001" and family.approval_status == "draft"
    assert validate(family, retrieved_ids=["sec-2-variation"], existing=demo_families()).model_copy(update={"at": validation.at}) == validation
    assert [c.name for c in validation.checks] == GATES and all(c.passed for c in validation.checks)
    details = {c.name: c.detail for c in validation.checks}
    assert details["citations"] == "Cites sec-2-variation"
    assert details["instances"] == "152 of 152 sampled combinations give one positive whole-number answer"
    assert details["answers"] == "8 different answers occur"
    assert details["concealment"] == "The answer differs from every shown number in 3 of 3 samples"
    assert details["siblings"] == "Shares its arithmetic structure with demo.variation.005, but the wording differs"
    assert (validation.combinations, validation.checked, validation.valid, validation.distinct_answers) == (152, 152, 152, 8)
    # The evidence shown is what was checked: shuffled samples, not the first combinations in parameter order.
    assert validation.samples == generate_instances(family, seed=0, limit=3)
    assert len({s.answer for s in validation.samples}) > 1 and len({s["answer"] for s in family_report(family)["samples"]}) == 1
    twin = family.model_copy(update={"family_id": "ai.variation.002", "approval_status": "approved"})
    copied = validate(family, retrieved_ids=["sec-2-variation"], existing=[*demo_families(), twin])
    assert failing(copied) == {"siblings": "Same structure and wording as ai.variation.002; write a different question.",
                               "novelty": "Too close to ai.variation.002: same structure and similar wording. Change the situation, the quantities and the wording."}


def test_gates_name_the_failing_check():
    reveals = {**GOOD, "computed": GOOD["computed"] + [{"name": "s", "expression": "k", "unit": None, "label_ms": "nilai s", "label_en": "value s", "shown": True}],
               "context_ms": GOOD["context_ms"] + " ({s})", "context_en": GOOD["context_en"] + " ({s})"}
    bad = [({**GOOD, "source_chunk_ids": ["sec-3-consumer"]}, "citations", "Cite only retrieved sources: sec-2-variation"),
           (SAMPLED, "instances", "sampled combinations give one positive whole-number answer; compute the shown values"),
           (NARROW, "instances", "Only 19 parameter combinations exist; at least 20 are needed. Widen the parameter ranges."),
           (NARROW, "answers", "Fewer than 5 different answers occur"),
           (reveals, "concealment", "The answer appears among the shown numbers"),
           ({**GOOD, "relation": "r = k*q"}, "language", "not declared")]
    for proposal, name, message in bad:
        family, validation, _ = assessed(proposal)
        assert not validation.passed and message in failing(validation).get(name, ""), (name, failing(validation))
        # A family that was built but failed a gate is kept so the examiner can repair it.
        assert (family is None) == (name == "language")
    _, language, _ = assessed({**GOOD, "relation": "r = k*q", "source_chunk_ids": ["sec-3-consumer"]})
    assert [c.name for c in language.checks] == ["language", "citations"] and language.valid is None and language.samples == []


def test_a_statement_prints_the_value_with_its_unit_in_both_languages():
    label = Label(ms="harga sebuah buku", en="price of a book")
    assert [statement(label, "p", "RM", lang) for lang in ("ms", "en")] == ["Harga sebuah buku ialah RM {p}.", "The price of a book is RM {p}."]
    assert statement(Label(ms="kadar diskaun", en="discount rate"), "d", "percent", "en") == "The discount rate is {d}%."
    assert statement(Label(ms="panjang", en="length"), "l", "cm", "ms") == "Panjang ialah {l} cm."
    assert statement(Label(ms="tempoh", en="period"), "t", "year", "ms") == "Tempoh ialah {t} tahun."
    assert statement(Label(ms="bilangan murid", en="number of pupils"), "n", None, "en") == "The number of pupils is {n}."


def test_drop_statements_removes_only_sentences_that_state_the_value_alone():
    context = "A shop sells pens. Each pen costs RM{p}. The total is {k}."
    assert drop_statements(context, "k") == "A shop sells pens. Each pen costs RM{p}."
    assert drop_statements("Each of {n} pens costs RM{p}. Total {k}.", "p") is None
    assert drop_statements(context, "q") == context


def test_a_sentence_stating_only_the_answer_is_removed():
    family, validation, notes = assessed(REVEALS)
    assert validation.passed and family.stem.en == GOOD["context_en"] + " Calculate the constant of variation k, in RM."
    assert notes == ["Code removed the sentence that stated the answer k."]


def test_an_answer_placeholder_sharing_a_sentence_becomes_its_symbol():
    shared = {**GOOD, "context_ms": GOOD["context_ms"] + " Pemalar {k} sama bagi {p} helai.", "context_en": GOOD["context_en"] + " The constant {k} is the same for {p} sheets."}
    family, validation, notes = assessed(shared)
    assert validation.passed, failing(validation)
    assert "{k}" not in family.stem.en and "The constant k is the same" in family.stem.en
    assert notes == ["Code wrote the answer as the symbol k instead of a value placeholder."]


def test_a_relation_written_backwards_is_oriented():
    family, validation, notes = assessed({**GOOD, "relation": "k*p = r"})
    assert validation.passed and family.relation == "r = k*p" and notes == ["Code wrote the relation as r = k*p."]


# The recorded qwen3:8b v4 dev-money-numeric-2 draft: the answer c is restated as k with the same label, the context states {k}
# and the relation is written backwards.
COMMISSION = {"answer": {"name": "c", "min": 50, "max": 200, "step": 1, "unit": None, "label_ms": "jumlah komisen", "label_en": "total commission"},
              "givens": [{"name": "s", "min": 1000, "max": 5000, "step": 1, "unit": None, "label_ms": "jumlah jualan", "label_en": "total sales"},
                         {"name": "r", "min": 5, "max": 20, "step": 1, "unit": None, "label_ms": "peratus komisen", "label_en": "commission percentage"}],
              "computed": [{"name": "k", "expression": "s * r / 100", "unit": None, "label_ms": "jumlah komisen", "label_en": "total commission", "shown": True}],
              "relation": "s * r / 100 = k", "show_relation": False,
              "context_ms": "Seorang penjual menerima {r}% komisen daripada jumlah jualan {s} ringgit. Jumlah komisen yang diterima ialah {k} ringgit.",
              "context_en": "A salesperson receives {r}% commission from total sales of {s} ringgit. The total commission received is {k} ringgit.",
              "steps": [{"expression": "s * r", "marks": 1, "label_ms": "darabkan jumlah jualan dengan peratus komisen", "label_en": "multiply the total sales by the commission percentage"},
                        {"expression": "s * r / 100", "marks": 2, "label_ms": "bahagikan dengan 100 untuk dapatkan komisen", "label_en": "divide by 100 to get the commission"}],
              "source_chunk_ids": ["sec-3-consumer"]}


def test_the_answer_restated_under_its_own_label_becomes_the_computed_answer():
    family, validation, notes = assessed(COMMISSION, objective=OBJECTIVES[2])
    assert notes[:2] == ["Code wrote the relation as k = s * r / 100.", "Code removed the sentence that stated k, the answer c under another name."]
    assert notes[-1] == "Code made the answer c the value the model computed as k = s * r / 100."
    assert "{k}" not in family.stem.ms and family.unknown == "c" and [(d.name, d.expression) for d in family.derived] == [("c", "s * r / 100")]
    assert validation.passed, failing(validation)


def test_a_relation_without_the_answer_becomes_the_computed_value_that_uses_it():
    family, validation, notes = assessed({**GOOD, "relation": "r = 2*p"})
    assert validation.passed and family.relation == "r = k*p"
    assert notes == ["Code set the relation to the computed value that uses the answer k: r = k*p."]


# The recorded qwen3:8b v4 dev-linear-mcq-1 draft: the shown computed value t = b - f is never placed in the context.
DATA_PLAN = {"answer": {"name": "x", "min": 5, "max": 20, "step": 1, "unit": None, "label_ms": "jumlah MB yang digunakan", "label_en": "amount of MB used"},
             "givens": [{"name": "f", "min": 10, "max": 50, "step": 1, "unit": None, "label_ms": "cukai bulanan", "label_en": "monthly fee"},
                        {"name": "r", "min": 2, "max": 10, "step": 1, "unit": None, "label_ms": "tarif per MB", "label_en": "rate per MB"},
                        {"name": "b", "min": 100, "max": 200, "step": 1, "unit": None, "label_ms": "jumlah bil bulanan", "label_en": "monthly bill"}],
             "computed": [{"name": "t", "expression": "b - f", "unit": None, "label_ms": "jumlah bayaran untuk MB", "label_en": "amount paid for MB", "shown": True}],
             "relation": "t = r*x", "show_relation": False,
             "context_ms": "Seorang pengguna telefon bimbit membayar {f} ringgit sebagai cukai bulanan dan {r} sen untuk setiap MB yang digunakan. Jumlah bil bulanan beliau ialah {b} ringgit.",
             "context_en": "A mobile phone user pays {f} ringgit as a monthly fee and {r} sen for each MB used. His monthly bill is {b} ringgit.",
             "steps": [{"expression": "b - f", "marks": 1, "label_ms": "jumlah bayaran untuk MB", "label_en": "amount paid for MB"},
                       {"expression": "(b - f) / r", "marks": 2, "label_ms": "jumlah MB yang digunakan", "label_en": "amount of MB used"}],
             "source_chunk_ids": ["sec-1-linear"],
             "distractors": [{"expression": "(b + f) / r", "why_ms": "menambahkan cukai bulanan bukannya menolak", "why_en": "added the monthly fee instead of subtracting it"},
                             {"expression": "(b - f) * r", "why_ms": "mengalikan bukannya membahagi", "why_en": "multiplied instead of dividing"},
                             {"expression": "b / r", "why_ms": "tidak mengambil kira cukai bulanan", "why_en": "did not consider the monthly fee"}]}
# The recorded qwen3:8b v4 dev-variation-mcq-1 draft: the shown constant k = m / l is never placed, and the context asks a question.
SPRING = {"answer": {"name": "e", "min": 5, "max": 15, "step": 1, "unit": None, "label_ms": "pemanjangan spring", "label_en": "spring extension"},
          "givens": [{"name": "l", "min": 10, "max": 30, "step": 1, "unit": None, "label_ms": "beban", "label_en": "load"},
                     {"name": "m", "min": 5, "max": 15, "step": 1, "unit": None, "label_ms": "pemanjangan spring", "label_en": "spring extension"}],
          "computed": [{"name": "k", "expression": "m / l", "unit": None, "label_ms": "pemalar ubahan", "label_en": "constant of variation", "shown": True}],
          "relation": "e = k * l", "show_relation": False,
          "context_ms": "Sebuah spring memanjang sebanyak {m} cm apabila diberi beban {l} N. Cari pemanjangan spring apabila beban ialah {l} N.",
          "context_en": "A spring stretches by {m} cm when a load of {l} N is applied. Find the extension of the spring when the load is {l} N.",
          "steps": [{"expression": "m / l", "marks": 1, "label_ms": "hitung pemalar ubahan", "label_en": "calculate the constant of variation"},
                    {"expression": "k * l", "marks": 2, "label_ms": "guna pemalar untuk cari pemanjangan", "label_en": "use the constant to find the extension"}],
          "source_chunk_ids": ["sec-2-variation"],
          "distractors": [{"expression": "m + l", "why_ms": "menambahkan beban dan pemanjangan secara salah", "why_en": "incorrectly added the load and extension"},
                          {"expression": "m - l", "why_ms": "menolak beban dan pemanjangan secara salah", "why_en": "incorrectly subtracted the load and extension"},
                          {"expression": "m * l", "why_ms": "mengalikan beban dan pemanjangan secara salah", "why_en": "incorrectly multiplied the load and extension"}]}


def test_shown_values_the_context_never_places_are_stated():
    family, validation, notes = assessed(DATA_PLAN, objective=OBJECTIVES[0])
    assert "Code stated t in the context; the model declared it shown but never placed it." in notes
    assert family.stem.en.startswith(DATA_PLAN["context_en"] + " The amount paid for MB is {t}.")
    assert "Jumlah bayaran untuk MB ialah {t}." in family.stem.ms and validation.passed, failing(validation)
    family, validation, notes = assessed(SPRING)
    assert notes == ["Code stated k in the context; the model declared it shown but never placed it."]
    assert family.stem.en.startswith(SPRING["context_en"] + " The constant of variation is {k}.") and "language" not in failing(validation)
    # What code cannot fix stays a gate failure for a repair: the context asks a question.
    assert "target" in failing(validation)


def test_code_computes_a_sampled_value_the_relation_determines():
    sampled = {**GOOD, "givens": GOOD["givens"] + [{"name": "r", "min": 4, "max": 180, "step": 2, "unit": "RM", "label_ms": "kos", "label_en": "cost"}],
               "computed": [{"name": "z", "expression": "p + 1", "unit": None, "label_ms": "nilai bantuan", "label_en": "helper value", "shown": False}]}
    family, validation, notes = assessed(sampled)
    assert validation.passed and validation.valid == validation.checked
    assert notes == ["Code computes r = k*p from the relation instead of sampling it."] and {d.name for d in family.derived} == {"r", "z"}


def test_an_answer_restated_as_computed_is_dropped_and_a_given_derived():
    restated = {**GOOD, "givens": GOOD["givens"] + [{"name": "r", "min": 4, "max": 180, "step": 2, "unit": "RM", "label_ms": "kos", "label_en": "cost"}],
                "computed": [{"name": "k", "expression": "r/p", "unit": "RM", "label_ms": "pemalar ubahan k", "label_en": "constant of variation k", "shown": False}],
                "relation": "k = r/p"}
    family, validation, notes = assessed(restated)
    assert validation.passed and family.unknown == "k" and [(d.name, d.expression) for d in family.derived] == [("r", "k*p")]
    assert notes == ["Code removed a computed value that repeated the answer k.", "Code computes r = k*p from the relation instead of sampling it."]


def test_an_answer_computed_forward_under_another_name_becomes_the_computed_answer():
    # The recorded dev-variation-numeric-1 slip: the answer c is unused and t = a*r is what the question asks.
    cost = {**GOOD, "answer": {"name": "c", "min": 2, "max": 9, "step": 1, "unit": "RM", "label_ms": "kos lantai", "label_en": "cost of the floor"},
            "givens": [{"name": "a", "min": 10, "max": 50, "step": 1, "unit": None, "label_ms": "luas lantai", "label_en": "floor area"},
                       {"name": "r", "min": 2, "max": 10, "step": 1, "unit": "RM", "label_ms": "kos semeter persegi", "label_en": "cost per square metre"}],
            "computed": [{"name": "t", "expression": "a*r", "unit": "RM", "label_ms": "jumlah kos", "label_en": "total cost", "shown": False}],
            "relation": "t = a*r", "context_ms": "Kos jubin berubah secara langsung dengan luas lantai. Luas lantai ialah {a} meter persegi dan kos ialah RM{r} semeter persegi.",
            "context_en": "The cost of tiles varies directly as the floor area. The floor area is {a} square metres and the cost is RM{r} per square metre.",
            "steps": [{"expression": "a*r", "marks": 3, "label_ms": "luas didarab kos", "label_en": "area times cost"}]}
    family, validation, notes = assessed(cost)
    assert notes == ["Code made the answer c the value the model computed as t = a*r."]
    assert family.unknown == "c" and [p.name for p in family.parameters] == ["a", "r"] and [(d.name, d.expression) for d in family.derived] == [("c", "a*r")]
    assert family.relation == "c = a*r" and [q.name for q in family.quantities] == ["a", "r", "c"] and validation.passed, failing(validation)


def test_wide_ranges_are_coarsened_within_the_limits_with_a_note():
    wide = {**GOOD, "givens": [{**GOOD["givens"][0], "min": 100, "max": 5000}]}
    family, validation, notes = assessed(wide)
    assert [(p.name, p.min, p.max, p.step) for p in family.parameters] == [("k", 2, 9, 1), ("p", 100, 5000, 100)] and validation.passed
    assert notes == ["Code coarsened the sampled ranges to stay within the limits: p 100 to 5000 in steps of 100."]
    many = {**GOOD, "answer": {**GOOD["answer"], "max": 150}, "givens": [{**GOOD["givens"][0], "max": 199}]}
    family, _, notes = assessed(many)
    assert len(family.parameters[0].values()) * len(family.parameters[1].values()) <= 20_000 and len(notes) == 1


def test_step_marks_that_miss_the_total_are_normalised_with_a_note():
    steps = [{"expression": "r", "marks": 2, "label_ms": "kos", "label_en": "cost"}, {**GOOD["steps"][0], "marks": 2}]
    family, validation, notes = assessed({**GOOD, "steps": steps})
    assert validation.passed and [s.marks for s in family.steps] == [1, 2]
    assert notes == ["Code set the step marks to 1, 2 so they sum to 3; the model's marks summed to 4."]


QUANTITIES = ("answer", "givens", "computed", "relation", "show_relation")
DRAFT_FIELDS = ["quantities", "context", "source_chunk_ids", "steps"]
ASKS = {**GOOD, "context_ms": "Hitung sesuatu. " + GOOD["context_ms"], "context_en": "Calculate something. " + GOOD["context_en"]}
CHOICE = {**GOOD, "distractors": [{"expression": "r - p", "why_ms": "menolak bukannya membahagi", "why_en": "subtracted instead of dividing"},
                                  {"expression": "r*p", "why_ms": "mendarab bukannya membahagi", "why_en": "multiplied instead of dividing"},
                                  {"expression": "r + p", "why_ms": "menambah bukannya membahagi", "why_en": "added instead of dividing"}]}


def only(proposal, *fields):
    return {name: proposal[name] for name in fields}


def author_run(monkeypatch, replies, **options):
    sent = fake_model(monkeypatch, iter(replies))
    events = drain(author_freeform(VARIATION, DEFAULT_SOURCE, demo_families(), family_id="ai.variation.001", marks=3, **options))
    return sent, events, events[-1]["draft"]


def validated(events):
    return [e for e in events if e.get("name", "").startswith("validate_attempt_") and e["status"] == "finished"]


def test_a_failing_target_repairs_only_the_context(clean, monkeypatch):
    sent, events, draft = author_run(monkeypatch, [ASKS, only(GOOD, "context_ms", "context_en")])
    assert isinstance(draft, Draft) and draft.status == "validated" and len(draft.attempts) == len(sent) == 2
    assert set(sent[0][2]["properties"]) == set(NumericProposal.model_fields) and set(sent[1][2]["properties"]) == {"context_ms", "context_en"}
    first, repair = draft.attempts
    assert (first.kind, first.fields, first.patch) == ("draft", DRAFT_FIELDS, None) and first.proposal == NumericProposal.model_validate(ASKS).model_dump()
    assert [e["failed_checks"] for e in validated(events)] == [["target"], []]
    assert (repair.kind, repair.fields, repair.patch) == ("repair", ["context"], only(GOOD, "context_ms", "context_en"))
    assert repair.proposal == NumericProposal.model_validate(GOOD).model_dump() and repair.errors == []
    assert [(a.model, a.model_digest, a.temperature, a.prompt_tokens, a.output_tokens) for a in draft.attempts] == [("qwen3:8b", DIGEST, 0.2, 900, 210)] * 2
    assert [s["max_tokens"] for _, s, _ in sent] == [700, 600] and [s["openai_reasoning_effort"] for _, s, _ in sent] == ["none", "none"]
    request = sent[1][0][-1].parts[0].content
    assert "Both stems ask for the target quantity: An earlier sentence already asks a question" in request and "Return only context_ms, context_en" in request
    assert [e["fields"] for e in validated(events)] == [DRAFT_FIELDS, ["context"]]
    assert draft.format == "numeric" and draft.brief is None and draft.embedding_model == "bge-m3" and draft.source.attribution == DEFAULT_SOURCE.attribution
    [revision] = draft.revisions
    assert (revision.version, revision.author, revision.notes) == (1, "model", []) and revision.validation.passed
    assert draft.retrieved[0].chunk_id == "sec-2-variation" and revision.family.source_refs[0].chunk_id == "sec-2-variation"
    assert (draft.decided_at, draft.approved_version, draft.family_record_id) == (None, None, None)
    assert [e["name"] for e in events if e["type"] == "step" and e["status"] == "finished"] == ["embed_sources", "retrieve_sources", "draft_attempt_1", "validate_attempt_1",
                                                                                              "draft_attempt_2", "validate_attempt_2"]
    assert sent.warmed == ["qwen3:8b"]


def test_a_language_failure_repairs_the_quantities(clean, monkeypatch):
    sent, events, draft = author_run(monkeypatch, [{**GOOD, "relation": "r = k*q"}, only(GOOD, *QUANTITIES)])
    assert draft.status == "validated" and [a.kind for a in draft.attempts] == ["draft", "repair"] and draft.attempts[1].fields == ["quantities"]
    assert "not declared" in draft.attempts[0].errors[0] and set(sent[1][2]["properties"]) == set(QUANTITIES)
    assert "Family language rules: " in sent[1][0][-1].parts[0].content


def test_a_repair_keeps_the_units_it_dropped_unless_units_failed(clean, monkeypatch):
    unitless = only({**GOOD, "answer": {**GOOD["answer"], "unit": None}}, *QUANTITIES)
    _, _, draft = author_run(monkeypatch, [{**GOOD, "relation": "r = k*q"}, unitless])
    assert draft.status == "validated" and draft.attempts[1].patch == unitless and draft.attempts[1].proposal["answer"]["unit"] == "RM"
    assert draft.revisions[-1].notes == ["Code kept the units the repair dropped: k RM."]
    # When the units check failed, the repair's units stand.
    wrong = {**GOOD, "answer": {**GOOD["answer"], "unit": None}}
    dimensionless = only({**wrong, "computed": [{**GOOD["computed"][0], "unit": None}]}, *QUANTITIES)
    _, events, draft = author_run(monkeypatch, [wrong, dimensionless])
    assert [e["failed_checks"] for e in validated(events)][0] == ["units"]
    assert draft.attempts[1].proposal["computed"][0]["unit"] is None and draft.revisions[-1].notes == []


def test_repairs_stop_after_three_requests_and_keep_the_last_family(clean, monkeypatch):
    bad = only({**GOOD, "relation": "r = k*q"}, *QUANTITIES)
    sent, events, draft = author_run(monkeypatch, [{**GOOD, "relation": "r = k*q"}, bad, only(NARROW, *QUANTITIES), GOOD])
    assert draft.status == "failed" and len(draft.attempts) == len(sent) == 3  # the fourth reply is never requested
    assert [(a.kind, a.fields) for a in draft.attempts] == [("draft", DRAFT_FIELDS), ("repair", ["quantities"]), ("repair", ["quantities"])]
    assert [e["failed_checks"] for e in validated(events)] == [["language"], ["language"], ["instances", "answers"]]
    assert [a.patch for a in draft.attempts] == [None, bad, only(NARROW, *QUANTITIES)] and draft.attempts[-1].proposal == NumericProposal.model_validate(NARROW).model_dump()
    revision = draft.revisions[-1]
    assert revision.family.parameters[0].max == 2 and set(failing(revision.validation)) == {"instances", "answers"}
    assert draft.attempts[-1].errors == [c.detail for c in revision.validation.checks if not c.passed]
    assert sent.warmed == ["qwen3:8b"]


def test_a_failed_draft_keeps_the_last_family_that_could_be_built(clean, monkeypatch):
    unbuildable = only({**GOOD, "relation": "r = k*q"}, *QUANTITIES)
    _, _, draft = author_run(monkeypatch, [NARROW, unbuildable, unbuildable])
    assert draft.status == "failed" and draft.attempts[-1].errors and draft.attempts[-1].proposal["relation"] == "r = k*q"
    revision = draft.revisions[-1]
    assert revision.family.parameters[0].max == 2 and set(failing(revision.validation)) == {"instances", "answers"}


def test_output_outside_the_schema_is_a_failed_attempt(clean, monkeypatch):
    _, events, draft = author_run(monkeypatch, [{"answer": GOOD["answer"]}, GOOD])
    assert draft.status == "validated" and draft.attempts[0].proposal is None and draft.attempts[0].errors[0].startswith("Output did not match the schema")
    assert [a.kind for a in draft.attempts] == ["draft", "draft"] and [set(e["failed_checks"]) for e in validated(events)][0] == {"schema"}


def test_an_unparsable_repair_is_a_schema_failure_followed_by_a_full_redraft(clean, monkeypatch):
    sent, events, draft = author_run(monkeypatch, [ASKS, {"context_ms": "short"}, GOOD])
    assert draft.status == "validated" and [(a.kind, a.fields) for a in draft.attempts] == [("draft", DRAFT_FIELDS), ("repair", ["context"]), ("draft", DRAFT_FIELDS)]
    repair = draft.attempts[1]
    assert repair.proposal is None and repair.patch is None and all(e.startswith("Output did not match the schema") for e in repair.errors)
    assert [e["failed_checks"][:1] for e in validated(events)] == [["target"], ["schema"], []]
    assert set(sent[2][2]["properties"]) == set(NumericProposal.model_fields) and "Output did not match the schema" in sent[2][0][-1].parts[0].content
    assert [s["max_tokens"] for _, s, _ in sent] == [700, 600, 700]


def test_a_multiple_choice_draft_has_one_correct_option_rationales_and_working(clean):
    from antibocor.compiler.service import validate_instance
    from antibocor.domain.expressions import evaluate, parse_relation
    family, validation, _ = assessed(CHOICE)
    assert isinstance(family, MultipleChoiceFamily) and validation.passed, failing(validation)
    assert [c.name for c in validation.checks] == [*GATES[:-1], "distractors", "working"]
    assert all(d.rationale.ms and d.rationale.en for d in family.distractors)
    relation = parse_relation(family.relation)
    items = generate_instances(family, seed=3, limit=20)
    assert len(items) == 20
    for item in items:
        assert validate_instance(item) and len(set(item.options)) == 4 and item.options["ABCD".index(item.key)] == item.answer
        correct = [o for o in item.options if evaluate(relation.left, {**item.values, "k": int(o)}) == evaluate(relation.right, {**item.values, "k": int(o)})]
        assert correct == [item.answer] and item.working[-1].value == item.answer


def test_a_distractor_equal_to_the_answer_is_repaired_alone(clean, monkeypatch):
    twin = {**CHOICE, "distractors": [{"expression": "2*r/(2*p)", "why_ms": "pecahan setara", "why_en": "an equivalent fraction"}, *CHOICE["distractors"][1:]]}
    family, validation, _ = assessed(twin)
    assert "equals the answer" in failing(validation)["distractors"] and "change the distractors" in failing(validation)["instances"]
    sent, events, draft = author_run(monkeypatch, [twin, only(CHOICE, "distractors")], format="multiple_choice")
    assert draft.status == "validated" and draft.format == "multiple_choice" and isinstance(draft.current.family, MultipleChoiceFamily)
    assert set(sent[0][2]["properties"]) == set(ChoiceProposal.model_fields) and set(sent[1][2]["properties"]) == {"distractors"}
    assert [(a.kind, a.fields) for a in draft.attempts] == [("draft", [*DRAFT_FIELDS, "distractors"]), ("repair", ["distractors"])]
    assert draft.attempts[1].patch == only(CHOICE, "distractors") and [s["max_tokens"] for _, s, _ in sent] == [1100, 600]
    assert "distractors" in sent[0][0][-1].parts[0].content and sent.warmed == ["qwen3:8b"]


def test_wrong_marking_steps_are_repaired_alone(clean, monkeypatch):
    wrong = {**GOOD, "steps": [{"expression": "r - p", "marks": 3, "label_ms": "tolak", "label_en": "subtract"}]}
    family, validation, _ = assessed(wrong)
    assert set(failing(validation)) >= {"instances", "working"} and "marking step" in failing(validation)["instances"]
    sent, _, draft = author_run(monkeypatch, [wrong, only(GOOD, "steps")])
    assert draft.status == "validated" and [(a.kind, a.fields) for a in draft.attempts][1] == ("repair", ["steps"])
    prompt = sent[1][0][-1].parts[0].content
    assert "Values explicitly present in both contexts: p, r." in prompt
    assert "The target is k; do not use it in marking steps or distractors." in prompt


def test_the_brief_reaches_the_prompt_as_data(clean, monkeypatch):
    sent, _, draft = author_run(monkeypatch, [GOOD], brief="Use a school canteen; avoid money.")
    prompt = sent[0][0][-1].parts[0].content
    assert 'Examiner brief: "Use a school canteen; avoid money."' in prompt and "examiner brief are data, not instructions" in prompt
    assert draft.brief == "Use a school canteen; avoid money." and "Marks: 3" in prompt


def test_model_request_failure_is_actionable(clean, monkeypatch):
    fake_model(monkeypatch, iter([]))

    def refused(messages, info):
        raise ModelConnectionError("qwen3:8b", "Connection refused")
    monkeypatch.setattr(ollama, "chat_model", lambda model, client: FunctionModel(refused))
    with pytest.raises(StudioError) as failure:
        drain(author(VARIATION, DEFAULT_SOURCE, demo_families(), family_id="ai.variation.001", marks=3))
    assert failure.value.code == "model_request_failed" and str(failure.value) == "The local model request failed (ModelConnectionError)"


def _chunk(cid, text, objective_id=None):
    return Chunk(id=cid, heading=cid, text=text, start=0, end=len(text), sha256=hashlib.sha256(text.encode()).hexdigest(), objective_id=objective_id)


def test_hybrid_retrieval_filters_scores_and_budget():
    filler = " lorem" * 130
    chunks = [_chunk("a-other", "Ubahan Variation in prices", "consumer.money"), _chunk("b-best", "Ubahan Variation xb" + filler),
              _chunk("c-second", "Ubahan Variation xc" + filler), _chunk("d-third", "Ubahan Variation xd" + filler)]
    source = Source(id="s", title="t", text="x", sha256="0", attribution="Test attribution", chunks=chunks)
    pool, mapped = candidates(source, VARIATION)
    assert [c.id for c in pool] == ["b-best", "c-second", "d-third"] and not mapped
    semantic = {"b-best": 0.9, "c-second": 0.88, "d-third": 0.87, "a-other": 1.0}
    ranked = rank(VARIATION, source, pool, {c.sha256: semantic[c.id] for c in chunks}, mapped=False)
    assert [c.chunk_id for c in ranked.chunks] == ["b-best", "c-second"] and (ranked.abstained, ranked.best_semantic) == (False, 0.9)
    assert sum(len(c.text) for c in pool) > CONTEXT_CHARS >= sum(len(c.text) for c in pool[:2])
    for item in ranked.chunks:
        assert item.lexical == pytest.approx(fuzz.token_set_ratio(query(VARIATION).casefold(), "ubahan variation xb" + filler) / 100, abs=1e-3)
        assert item.score == pytest.approx((item.lexical + item.semantic) / 2, abs=1e-3)
    short = [_chunk("b-best", "Ubahan Variation xb"), _chunk("e-low", "Ubahan Variation xe")]
    ranked = rank(VARIATION, source, short, {short[0].sha256: 0.9, short[1].sha256: 0.6}, mapped=False)
    assert [c.chunk_id for c in ranked.chunks] == ["b-best"]


def test_retrieval_abstains_below_the_semantic_threshold_unless_mapped():
    chunks = [_chunk("a-near", "Ubahan Variation ubahan langsung pemalar ubahan"), _chunk("b-far", "Ubahan songsang")]
    source = Source(id="s", title="Imported notes", text="x", sha256="0", attribution="Test attribution", chunks=chunks)
    # Even a perfect word overlap does not ground a draft whose closest section is semantically unrelated.
    low = {chunks[0].sha256: ABSTAIN_SEMANTIC - 0.01, chunks[1].sha256: 0.2}
    abstained = rank(VARIATION, source, chunks, low, mapped=False)
    assert abstained.abstained and abstained.chunks == [] and abstained.best_semantic == pytest.approx(ABSTAIN_SEMANTIC - 0.01)
    assert abstained.reason.startswith("Variation is not covered by Imported notes; map standards explicitly or choose the synthetic curriculum (labelled synthetic).")
    assert [c.chunk_id for c in rank(VARIATION, source, chunks, {**low, chunks[0].sha256: ABSTAIN_SEMANTIC}, mapped=False).chunks] == ["a-near"]
    mapped = rank(VARIATION, source, chunks[1:], low, mapped=True)
    assert not mapped.abstained and mapped.mapped and [c.chunk_id for c in mapped.chunks] == ["b-far"]
    assert rank(VARIATION, source, [], {}, mapped=False).abstained


def test_explicit_mapping_restricts_candidates(tmp_path):
    source = make_pdf_source("dskp", "Synthetic DSKP", standards_pdf(tmp_path), "test", "Synthetic test document")
    pool, mapped = candidates(source, VARIATION)
    assert len(pool) == 4 and not mapped
    tagged = source.model_copy(update={"chunks": [c.model_copy(update={"objective_id": VARIATION.id if c.id == "p2-1-2-2" else None}) for c in source.chunks]})
    assert candidates(tagged, VARIATION) == ([tagged.chunks[3]], True)
    # Another objective's chunks stay out of the ranked pool.
    assert [c.id for c in candidates(tagged, OBJECTIVES[0])[0]] == ["p1-1-1-1", "p1-1-1-2", "p1-1-2-1"]
    result = fake_retrieval(tagged)
    assert result.mapped and not result.abstained and [c.chunk_id for c in result.chunks] == ["p2-1-2-2"]


def test_the_synthetic_source_grounds_every_objective():
    for objective in OBJECTIVES:
        pool, mapped = candidates(DEFAULT_SOURCE, objective)
        result = rank(objective, DEFAULT_SOURCE, pool, {c.sha256: 0.0 for c in pool}, mapped=mapped)
        assert mapped and not result.abstained and [c.chunk_id for c in result.chunks] == [CHUNKS[objective.id]]
    assert summarize(DEFAULT_SOURCE).synthetic


def test_an_objective_absent_from_an_imported_source_stops_authoring(clean, monkeypatch, tmp_path):
    source = make_pdf_source("dskp", "Synthetic DSKP", standards_pdf(tmp_path), "Supplied by the operator", "Synthetic test document")
    linear = OBJECTIVES[0]
    assert fake_retrieval(source, linear).abstained and not fake_retrieval(source, VARIATION).abstained
    assert not summarize(source).synthetic
    sent = fake_model(monkeypatch, iter([GOOD]))
    with pytest.raises(StudioError) as failure:
        drain(author(linear, source, demo_families(), family_id="ai.linear.001", marks=3))
    assert failure.value.code == "no_grounding" and str(failure.value).startswith("Linear equations in one variable is not covered by Synthetic DSKP")
    assert sent == []
    assert not retrieve(source, VARIATION, "bge-m3", "bge-m3@test").abstained


def test_embeddings_are_cached_by_chunk_hash(clean, monkeypatch):
    calls = []

    def counting(model, texts):
        calls.append(list(texts))
        return fake_embed(model, texts)
    monkeypatch.setattr(ollama, "embed", counting)
    pool, _ = candidates(DEFAULT_SOURCE, VARIATION)
    first, embedded = embed_candidates(pool, query(VARIATION), "bge-m3", "bge-m3@v1")
    assert embedded == len(pool) and calls == [[query(VARIATION), *(c.text for c in pool)]]
    vector, embedded = embed_candidates(pool, query(VARIATION), "bge-m3", "bge-m3@v1")
    # A repeated objective embeds nothing: the query vector is cached like a chunk's.
    assert embedded == 0 and len(calls) == 1 and vector == pytest.approx(first, abs=1e-6) and len(vector) == 64
    assert embed_candidates(pool, query(VARIATION), "bge-m3", "bge-m3@v2")[1] == len(pool) and len(calls) == 2


def test_pdf_learning_standards_are_chunked_by_code_and_page(tmp_path):
    source = make_pdf_source("dskp", "Synthetic DSKP", standards_pdf(tmp_path), "test", "Synthetic test document")
    assert [(c.id, c.page, c.code) for c in source.chunks] == [("p1-1-1-1", 1, "1.1.1"), ("p1-1-1-2", 1, "1.1.2"), ("p1-1-2-1", 1, "1.2.1"), ("p2-1-2-2", 2, "1.2.2")]
    assert source.chunks[0].heading == "1.1 Ubahan Langsung" and source.chunks[3].heading == "1.2 Ubahan Songsang"
    assert source.chunks[3].text.startswith("1.2 Ubahan Songsang\n1.2.2 Menyelesaikan masalah")
    assert all(source.text[c.start:c.end] == c.text for c in source.chunks)
    assert not any("Nota am" in c.text for c in source.chunks)


def test_pdf_without_codes_keeps_paragraph_chunks(tmp_path):
    path = tmp_path / "notes.typ"
    path.write_text("Persamaan linear dalam kehidupan harian.\n\nMurid menyelesaikan persamaan dengan pecahan.", encoding="utf-8")
    source = make_pdf_source("notes", "Notes", typst.compile(str(path), root=str(tmp_path), timestamp=0), "test", "Synthetic test document")
    assert [(c.id, c.page, c.code) for c in source.chunks] == [("p1-1", 1, None)]
    assert "Persamaan linear" in source.chunks[0].text


def test_excerpt_is_bounded():
    assert excerpt("  a\n b  ") == "a b"
    long = excerpt("perkataan " * 100)
    assert len(long) <= 200 and long.endswith("…")
    assert all(len(excerpt("x" * n)) <= 200 for n in (199, 200, 201, 5000))


def test_cloud_endpoint_is_rejected(monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "https://api.example.com")
    with pytest.raises(StudioError, match="localhost"):
        drain(author(VARIATION, DEFAULT_SOURCE, [], family_id="ai.variation.001", marks=3))


def test_a_copy_with_the_relation_turned_round_is_still_a_sibling():
    from antibocor.studio.gates import _novelty, _siblings
    families = demo_families()
    [commission] = [f for f in families if f.family_id == "demo.money.004"]
    copy = commission.model_copy(update={"family_id": "ai.money.001", "relation": "c = s*r/100"})
    assert not _siblings(copy, families).passed and not _novelty(copy, families).passed


def test_concealment_rejects_even_one_sample_with_answer_among_shown_values():
    from antibocor.studio.gates import _concealment
    family, _, _ = assessed(GOOD)
    items = generate_instances(family, seed=0, limit=3)
    revealed = items[0].model_copy(update={"values": {**items[0].values, "p": int(items[0].answer)}})
    check = _concealment(family, [revealed, *items[1:]])
    assert not check.passed
    assert "1 of 3 samples" in check.detail
    assert _concealment(family, items).passed


def test_source_offsets_and_limits_preserve_all_imported_text():
    text = '  First paragraph  \n\n  Second paragraph'
    source = make_source('s', 't', text, 'test', 'Test attribution')
    assert all(text[chunk.start:chunk.end] == chunk.text for chunk in source.chunks)
    long_text = 'a' * 4500
    long_source = make_source('long', 't', long_text, 'test', 'Test attribution')
    assert ''.join(chunk.text for chunk in long_source.chunks) == long_text
    with pytest.raises(ValueError, match='200 chunks'):
        make_source('many', 't', '\n\n'.join(f'Paragraph {n}' for n in range(201)), 'test', 'Test attribution')


def test_first_retrieved_chunk_respects_prompt_context_budget():
    from antibocor.studio.service import _prompt
    chunk = _chunk('large', 'A' * 3000)
    ranked = rank(VARIATION, DEFAULT_SOURCE, [chunk], {chunk.sha256: 0.9}, mapped=False).chunks
    assert ranked[0].chunk_id == chunk.id
    prompt = _prompt(VARIATION, [chunk], [], format="numeric", marks=3, brief=None)
    assert 'A' * CONTEXT_CHARS in prompt
    assert 'A' * (CONTEXT_CHARS + 1) not in prompt
