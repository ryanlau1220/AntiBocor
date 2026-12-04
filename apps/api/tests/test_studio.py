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

from antibocor.compiler.fixtures import OBJECTIVES, demo_families
from antibocor.compiler.service import family_report, generate_instances
from antibocor.studio import StudioError, ollama
from antibocor.studio.drafts import Draft
from antibocor.studio.gates import validate
from antibocor.studio.retrieval import CONTEXT_CHARS, candidates, embed_candidates, query, rank
from antibocor.studio.service import Proposal, assess, author
from antibocor.studio.sources import DEFAULT_SOURCE, Chunk, Source, excerpt, make_pdf_source, make_source

VARIATION = OBJECTIVES[1]
GOOD = {"answer": {"name": "k", "min": 2, "max": 9, "step": 1, "unit": "RM", "label_ms": "pemalar ubahan k", "label_en": "constant of variation k"},
        "givens": [{"name": "p", "min": 2, "max": 20, "step": 1, "unit": None, "label_ms": "bilangan helaian", "label_en": "number of sheets"}],
        "computed": [{"name": "r", "expression": "k*p", "unit": "RM", "label_ms": "kos", "label_en": "cost", "shown": True}], "relation": "r = k*p", "show_relation": False,
        "context_ms": "Kos mencetak berubah secara langsung dengan bilangan helaian. {p} helai berharga RM{r}.",
        "context_en": "The cost of printing varies directly as the number of sheets. {p} sheets cost RM{r}.",
        "source_chunk_ids": ["sec-2-variation"]}
REVEALS = {**GOOD, "context_ms": GOOD["context_ms"] + " {k}", "context_en": GOOD["context_en"] + " {k}"}
SAMPLED = {**GOOD, "relation": "r = k/p", "computed": [{"name": "z", "expression": "p + 1", "unit": None, "label_ms": "nilai bantuan", "label_en": "helper value", "shown": False}],
           "givens": GOOD["givens"] + [{"name": "r", "min": 1, "max": 60, "step": 1, "unit": "RM", "label_ms": "kos", "label_en": "cost"}]}
NARROW = {**GOOD, "answer": {**GOOD["answer"], "min": 2, "max": 2}}
DIGEST = "sha256:" + "a" * 64
GATES = ["language", "citations", "instances", "answers", "concealment", "siblings", "novelty", "target", "leakage", "units", "consistency"]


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


def retrieved(source=DEFAULT_SOURCE, objective=VARIATION):
    pool = candidates(source, objective)
    q, *vectors = fake_embed("test", [query(objective), *(c.text for c in pool)])
    return rank(objective, pool, {c.sha256: sum(a * b for a, b in zip(q, v)) for c, v in zip(pool, vectors)})


def assessed(proposal, existing=None):
    return assess(Proposal.model_validate(proposal), objective=VARIATION, family_id="ai.variation.001", source=DEFAULT_SOURCE, retrieved=retrieved(),
                  existing=demo_families() if existing is None else existing, marks=3)


def failing(validation):
    return {c.name: c.detail for c in validation.checks if not c.passed}


def drain(events) -> list[dict]:
    """Run an authoring event stream to completion."""
    async def collect():
        return [event async for event in events]
    return asyncio.run(collect())


def fake_model(monkeypatch, replies):
    """Patch the Ollama boundary with a Pydantic AI FunctionModel; return the (messages, settings) of every model request."""
    sent = []

    def reply(messages, info):
        sent.append((list(messages), info.model_settings))
        return ModelResponse(parts=[TextPart(json.dumps(next(replies)))], usage=RequestUsage(input_tokens=900, output_tokens=210))
    monkeypatch.setattr(ollama, "chat_model", lambda model, client: FunctionModel(reply))
    monkeypatch.setattr(ollama, "embed", fake_embed)
    monkeypatch.setattr(ollama, "model_digest", lambda model: DIGEST)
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
        Proposal.model_validate({**GOOD, "family_id": "injected"})
    with pytest.raises(ValidationError):
        Proposal.model_validate({**GOOD, "relation": "__import__('os')"})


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


def test_answer_placeholder_becomes_its_symbol():
    family, validation, notes = assessed(REVEALS)
    assert validation.passed and "{k}" not in family.stem.en and "constant of variation k" in family.stem.en
    assert notes == ["Code wrote the answer as the symbol k instead of a value placeholder."]


def test_code_computes_a_sampled_value_the_relation_determines():
    sampled = {**GOOD, "givens": GOOD["givens"] + [{"name": "r", "min": 4, "max": 180, "step": 2, "unit": "RM", "label_ms": "kos", "label_en": "cost"}],
               "computed": [{"name": "z", "expression": "p + 1", "unit": None, "label_ms": "nilai bantuan", "label_en": "helper value", "shown": False}]}
    family, validation, notes = assessed(sampled)
    assert validation.passed and validation.valid == validation.checked
    assert notes == ["Code computes r = k*p from the relation instead of sampling it."] and {d.name for d in family.derived} == {"r", "z"}


def test_author_retries_with_validator_feedback(clean, monkeypatch):
    sent = fake_model(monkeypatch, iter([{**GOOD, "relation": "r = k*q"}, GOOD]))
    events = drain(author(VARIATION, DEFAULT_SOURCE, demo_families(), family_id="ai.variation.001", marks=3))
    draft = events[-1]["draft"]
    assert isinstance(draft, Draft) and draft.status == "validated" and len(draft.attempts) == 2
    assert [(a.model, a.model_digest, a.temperature, a.prompt_tokens, a.output_tokens) for a in draft.attempts] == [("qwen3:8b", DIGEST, 0.2, 900, 210)] * 2
    assert "not declared" in draft.attempts[0].errors[0] and draft.attempts[1].errors == [] and draft.attempts[1].proposal == Proposal.model_validate(GOOD).model_dump()
    assert [s["temperature"] for _, s in sent] == [0.2, 0.2] and [s["openai_reasoning_effort"] for _, s in sent] == ["none", "none"]
    feedback = sent[1][0][-1].parts[0].content
    assert "Family language rules: " in feedback and "not declared" in feedback
    assert draft.embedding_model == "bge-m3" and draft.source.attribution == DEFAULT_SOURCE.attribution
    [revision] = draft.revisions
    assert (revision.version, revision.author, revision.notes) == (1, "model", []) and revision.validation.passed
    assert draft.retrieved[0].chunk_id == "sec-2-variation" and revision.family.source_refs[0].chunk_id == "sec-2-variation"
    assert (draft.decided_at, draft.approved_version, draft.family_record_id) == (None, None, None)
    assert [e["name"] for e in events if e["type"] == "step" and e["status"] == "finished"] == ["embed_sources", "retrieve_sources", "draft_attempt_1", "validate_attempt_1",
                                                                                              "draft_attempt_2", "validate_attempt_2"]


def test_three_attempts_then_failed_keeping_the_last_family(clean, monkeypatch):
    bad = {**GOOD, "relation": "r = k*q"}
    sent = fake_model(monkeypatch, iter([bad, bad, NARROW]))
    events = drain(author(VARIATION, DEFAULT_SOURCE, demo_families(), family_id="ai.variation.001", marks=3))
    draft = events[-1]["draft"]
    assert draft.status == "failed" and len(draft.attempts) == len(sent) == 3
    assert [e["failed_checks"] for e in events if e.get("name", "").startswith("validate_attempt_") and e["status"] == "finished"] == [["language"], ["language"], ["instances", "answers"]]
    revision = draft.revisions[-1]
    assert revision.family.parameters[0].max == 2 and set(failing(revision.validation)) == {"instances", "answers"}
    assert draft.attempts[-1].errors == [c.detail for c in revision.validation.checks if not c.passed]


def test_output_outside_the_schema_is_a_failed_attempt(clean, monkeypatch):
    fake_model(monkeypatch, iter([{"answer": GOOD["answer"]}, GOOD]))
    events = drain(author(VARIATION, DEFAULT_SOURCE, demo_families(), family_id="ai.variation.001", marks=3))
    draft = events[-1]["draft"]
    assert draft.status == "validated" and draft.attempts[0].proposal is None and draft.attempts[0].errors[0].startswith("Output did not match the schema")
    assert [set(e["failed_checks"]) for e in events if e.get("name") == "validate_attempt_1" and e["status"] == "finished"] == [{"schema"}]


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
    chunks = [_chunk("a-other", "Ubahan Variation in prices", "consumer.money"), _chunk("b-best", "Ubahan Variation one" + filler),
              _chunk("c-second", "Ubahan Variation two" + filler), _chunk("d-third", "Ubahan Variation three" + filler)]
    source = Source(id="s", title="t", text="x", sha256="0", attribution="Test attribution", chunks=chunks)
    pool = candidates(source, VARIATION)
    assert [c.id for c in pool] == ["b-best", "c-second", "d-third"]
    semantic = {"b-best": 0.9, "c-second": 0.88, "d-third": 0.87, "a-other": 1.0}
    ranked = rank(VARIATION, pool, {c.sha256: semantic[c.id] for c in chunks})
    assert [c.chunk_id for c in ranked] == ["b-best", "c-second"]
    assert sum(len(c.text) for c in pool) > CONTEXT_CHARS >= sum(len(c.text) for c in pool[:2])
    for item in ranked:
        assert item.lexical == 1.0 and item.score == pytest.approx((item.lexical + item.semantic) / 2, abs=1e-3)
    short = [_chunk("b-best", "Ubahan Variation one"), _chunk("e-low", "Ubahan Variation low")]
    ranked = rank(VARIATION, short, {short[0].sha256: 0.9, short[1].sha256: 0.6})
    assert [c.chunk_id for c in ranked] == ["b-best"]


def test_embeddings_are_cached_by_chunk_hash(clean, monkeypatch):
    calls = []

    def counting(model, texts):
        calls.append(list(texts))
        return fake_embed(model, texts)
    monkeypatch.setattr(ollama, "embed", counting)
    pool = candidates(DEFAULT_SOURCE, VARIATION)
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


def test_concealment_rejects_even_one_sample_with_answer_among_shown_values():
    from antibocor.studio.gates import _concealment
    family, _, _ = assessed(GOOD)
    items = generate_instances(family, seed=0, limit=3)
    revealed = items[0].model_copy(update={"values": {**items[0].values, "p": int(items[0].answer)}})
    check = _concealment([revealed, *items[1:]])
    assert not check.passed
    assert "1 of 3 samples" in check.detail
    assert _concealment(items).passed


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
    ranked = rank(VARIATION, [chunk], {chunk.sha256: 0.9})
    assert ranked[0].chunk_id == chunk.id
    prompt = _prompt(VARIATION, [chunk], [])
    assert 'A' * CONTEXT_CHARS in prompt
    assert 'A' * (CONTEXT_CHARS + 1) not in prompt
