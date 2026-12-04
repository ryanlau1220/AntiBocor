import re
from fractions import Fraction
from functools import lru_cache
from io import BytesIO
from itertools import combinations
from math import prod

import pdfplumber
import pytest
from hypothesis import given, settings, strategies as st
from pydantic import ValidationError

from antibocor.compiler.blueprints import blueprint_satisfied
from antibocor.compiler.fixtures import OBJECTIVES, demo_blueprint, demo_families, demo_request
import pypdfium2 as pdfium
import zxingcpp
from antibocor.compiler.pdf import _payload, render_pdf
from antibocor.compiler.reports import replay_report
from antibocor.compiler.service import (
    CompilationError, _build, answer_text, check_blueprint, compile_exam, family_report, generate_instances, siblings, validate_instance, with_unit,
)
from antibocor.domain.expressions import evaluate, names, parse_relation
from antibocor.compiler.fairness import fairness_report
from antibocor.domain.models import OPTION_LABELS, Blueprint, ExamForm, FairnessTolerances, MultipleChoiceFamily, MultipleChoiceInstance, NumericFamily, parse_family
from antibocor.recovery.service import impact


def family_ids(form):
    return {item.family_id for item in form.instances}


def choices(form) -> int:
    return sum(isinstance(item, MultipleChoiceInstance) for item in form.instances)


def pdf_text(data: bytes) -> str:
    with pdfplumber.open(BytesIO(data)) as pdf:
        return "\n".join(page.extract_text() or "" for page in pdf.pages)


def holds(relation: str, values: dict) -> bool:
    """Exact substitution: do these values satisfy the relation?"""
    parsed = parse_relation(relation)
    try:
        return evaluate(parsed.left, values) == evaluate(parsed.right, values)
    except ZeroDivisionError:
        return False


@pytest.fixture(scope="module")
def compiled():
    return compile_exam(demo_request())


def test_every_fixture_family_yields_independently_validated_instances():
    families = demo_families()
    assert len(families) == 24
    for objective in {f.objective_id for f in families}:
        same = [f for f in families if f.objective_id == objective]
        assert len(same) == 6 and sum(isinstance(f, MultipleChoiceFamily) for f in same) == 2, objective
    for family in families:
        report = family_report(family)
        assert report["valid"] >= 20 and report["valid"] == report["checked"], family.family_id
        assert not siblings(family, families), family.family_id
        for item in generate_instances(family, limit=50):
            assert validate_instance(item)
            assert "{" not in item.stem.en
            if isinstance(item, MultipleChoiceInstance):
                assert len(set(item.options)) == 4 and item.options[OPTION_LABELS.index(item.key)] == item.answer


# For every fixture family, the shown values that state the quantity the
# question asks for under another condition: y at another x, the hours taken
# by another number of painters, the price before a discount or tax.
SAME_QUANTITY = {
    "demo.linear.001": (), "demo.linear.002": (), "demo.linear.003": (), "demo.linear.004": (), "demo.linear.005": (), "demo.linear.006": (),
    "demo.variation.001": ("r",), "demo.variation.002": ("r",), "demo.variation.003": ("r",), "demo.variation.004": ("r",), "demo.variation.005": (), "demo.variation.006": ("r",),
    "demo.money.001": ("p",), "demo.money.002": ("p",), "demo.money.003": (), "demo.money.004": (), "demo.money.005": (), "demo.money.006": (),
    "demo.motion.001": (), "demo.motion.002": (), "demo.motion.003": (), "demo.motion.004": (), "demo.motion.005": (), "demo.motion.006": (),
}


def test_no_question_states_its_own_answer():
    families = demo_families()
    assert set(SAME_QUANTITY) == {f.family_id for f in families}
    for family in families:
        given = SAME_QUANTITY[family.family_id]
        assert set(given) <= family.shown_names(), family.family_id
        if not given:
            continue
        everything = generate_instances(family, limit=prod(len(p.values()) for p in family.parameters))
        stated = [item.prompt.en for item in everything if int(item.answer) in {item.values[name] for name in given}]
        assert everything and not stated, (family.family_id, stated[:3])


def test_every_paper_carries_the_same_number_of_multiple_choice_questions(compiled):
    # Five of the eight multiple-choice families give each paper exactly one.
    assert compiled.seed == 42
    assert [choices(form) for form in compiled.forms] == [1] * 5


def reference_failures(family, item) -> list[str]:
    """Re-check an accepted instance from first principles, without the validator's code."""
    failures = []
    values = {name: Fraction(value) for name, value in item.values.items()}
    if not holds(item.relation, values):
        failures.append("relation")
    if Fraction(item.answer) != values[item.unknown] or Fraction(item.answer) <= 0:
        failures.append("answer")
    if any(brace in getattr(text, lang) for text in (item.prompt, item.stem) for lang in ("ms", "en") for brace in "{}"):
        failures.append("placeholder")
    visible = set(re.findall(r"[0-9]+", item.prompt.en + " " + (item.math["text"] if item.math else "")))
    if any(str(item.values[name]) not in visible for name in family.shown_names()):
        failures.append("shown value")
    if isinstance(item, MultipleChoiceInstance):
        if len(set(item.options)) != 4 or item.options[OPTION_LABELS.index(item.key)] != item.answer:
            failures.append("options")
        if any(holds(item.relation, {**values, item.unknown: Fraction(option)}) for option in item.options if option != item.answer):
            failures.append("distractor satisfies the relation")
    if _build(family, {p.name: item.values[p.name] for p in family.parameters}) != item:
        failures.append("rebuild")
    return failures


def test_generation_acceptance_over_1000_instances():
    accepted = {}
    for family in demo_families():
        for seed in (42, 7):
            accepted.update({item.id: (family, item) for item in generate_instances(family, seed, limit=60)})
    assert len(accepted) >= 1000
    failed = {item_id: problems for item_id, (family, item) in accepted.items() if (problems := reference_failures(family, item))}
    assert len(failed) == 0, list(failed.items())[:5]


def test_isolated_forms_share_no_family_or_instance(compiled):
    assert compiled.solver_status == "OPTIMAL"
    assert len(compiled.forms) == 5 and sum(f.is_reserve for f in compiled.forms) == 2
    families = [{i.family_id for i in f.instances} for f in compiled.forms]
    for a in range(len(families)):
        for b in range(a + 1, len(families)):
            assert not families[a] & families[b]
    for form in compiled.forms:
        assert form.total_marks == 11 and len(form.instances) == 4
        assert {i.objective_id for i in form.instances} == {"algebra.linear", "relations.variation", "consumer.money", "measurement.motion"}
    assert {f.storage_site_id for f in compiled.forms if f.is_reserve} == {"store-reserve"}
    assert compiled.mode == "isolated" and compiled.solver_objective == 0
    solver = compiled.solver_settings
    assert (solver.workers, solver.random_seed, solver.deterministic_time_limit, solver.time_limit_seconds) == (1, 42, 10, 60)
    # Four questions per paper: every sharing penalty is scaled past the largest possible kind spread.
    assert (solver.family_share_weight, solver.instance_share_weight, solver.kind_balance_weight) == (5, 50, 1)
    assert 0 < compiled.solver_deterministic_time < solver.deterministic_time_limit
    assert solver.paper_weights == {f"{compiled.id}-primary-batch-prk": 1160, f"{compiled.id}-primary-batch-sgr": 1640, f"{compiled.id}-primary-batch-sbh": 760,
                                    f"{compiled.id}-reserve-1": 3560, f"{compiled.id}-reserve-2": 3560}


def scarce_request():
    """Four families per objective for five papers, one shared family allowed: some pairs must share."""
    request = demo_request()
    objectives = sorted({f.objective_id for f in request.families})
    request.excluded_family_ids = [i for o in objectives for i in sorted(f.family_id for f in request.families if f.objective_id == o)[:2]]
    request.blueprint.max_shared_families = 1
    return request


def test_sharing_penalties_follow_candidate_exposure():
    request = scarce_request()
    # The optimality proof takes 9.2 units of deterministic time; leave room above the default 10.
    request.deterministic_time_limit = 30
    compiled = compile_exam(request)
    # 11,440 candidate-weighted shared families, the fewest possible, at weight 5; balancing the kinds bought no sharing.
    assert compiled.solver_status == "OPTIMAL" and compiled.solver_objective == 5 * 11440
    assert [choices(form) for form in compiled.forms] == [1] * 5
    primaries = [f for f in compiled.forms if not f.is_reserve]
    reserves = [f for f in compiled.forms if f.is_reserve]
    assert all(len(family_ids(a) & family_ids(b)) == 1 for a, b in combinations(primaries, 2))
    crossing = [(p.batch_id, r.id) for p in primaries for r in reserves if family_ids(p) & family_ids(r)]
    assert len(crossing) == 1 and crossing[0][0] == "batch-sbh"
    assert any(all(not family_ids(r) & family_ids(o) for o in compiled.forms if o is not r) for r in reserves)
    instances = [i.id for f in compiled.forms for i in f.instances]
    assert len(instances) == len(set(instances))


def test_a_search_stopped_by_its_work_limit_replays_exactly():
    # Half a unit of deterministic time stops the scarce scenario before its optimality proof, however loaded the CPU.
    request = scarce_request()
    request.deterministic_time_limit = 0.5
    first, again = compile_exam(request), compile_exam(request)
    assert first.solver_status == "FEASIBLE" and first.solver_deterministic_time >= 0.5
    assert replay_report(first, again).matches


def test_shared_baseline_gives_every_batch_the_same_paper():
    request = demo_request()
    request.mode = "shared"
    compiled = compile_exam(request)
    primaries = [f for f in compiled.forms if not f.is_reserve]
    reserves = [f for f in compiled.forms if f.is_reserve]
    assert compiled.mode == "shared" and len(primaries) == 3 and len(reserves) == 2
    assert len({tuple(i.id for i in f.instances) for f in primaries}) == 1
    assert len({f.id for f in primaries}) == 3
    assert [(f.batch_id, f.storage_site_id) for f in primaries] == [(b.id, b.storage_site_id) for b in request.batches]
    for a, b in combinations([primaries[0], *reserves], 2):
        assert not family_ids(a) & family_ids(b)
    assert len({choices(form) for form in compiled.forms}) == 1
    assert len(compiled.solver_settings.paper_weights) == 5 and set(compiled.solver_settings.paper_weights.values()) == {3560}
    exposed = impact(compiled, "instance", primaries[0].instances[0].id)
    assert exposed["affected_candidate_count"] == 3560 and len(exposed["affected_batch_ids"]) == 3


def test_default_compile_reports_uncalibrated_structure(compiled):
    report = compiled.fairness
    assert report.calibration_status == "uncalibrated" and report.tolerances == FairnessTolerances()
    assert [p.form_id for p in report.papers] == [f.id for f in compiled.forms]
    assert all(len(p.questions) == 4 for p in report.papers)
    assert len({tuple(sorted(p.marks_by_objective.items())) for p in report.papers}) == 1
    assert not [f for f in report.flags if f.check == "marks"]
    for paper, form in zip(report.papers, compiled.forms):
        for question, item in zip(paper.questions, form.instances):
            assert (question.instance_id, question.kind, question.answer_digits) == (item.id, item.kind, len(item.answer))


def test_identical_papers_raise_no_flags():
    request = demo_request()
    request.mode = "shared"
    primaries = [f for f in compile_exam(request).forms if not f.is_reserve]
    assert fairness_report(primaries).flags == []


def test_imbalance_is_flagged():
    families = demo_families()
    numeric = next(f for f in families if isinstance(f, NumericFamily))
    choice = next(f for f in families if isinstance(f, MultipleChoiceFamily) and f.objective_id == numeric.objective_id)
    same = {"marks": 3, "cognitive_level": "application", "shown_values": 3}
    short = generate_instances(numeric, limit=1)[0].model_copy(update={**same, "operations": 1, "answer": "5"})
    long = generate_instances(choice, limit=1)[0].model_copy(update={**same, "operations": 4, "answer": "500"})
    forms = [ExamForm(id=name, batch_id=None, is_reserve=True, storage_site_id="store-reserve", instances=[item], total_marks=3)
             for name, item in (("form-a", short), ("form-b", long))]
    flags = {f.check: f for f in fairness_report(forms).flags}
    assert set(flags) == {"operations", "answer_magnitude", "kind"}
    assert flags["operations"].form_ids == flags["answer_magnitude"].form_ids == ["form-a", "form-b"]
    assert flags["kind"].form_ids == ["form-b"] and flags["kind"].detail == "written and multiple choice"
    assert (flags["operations"].detail, flags["answer_magnitude"].detail) == ("1 to 4 operations", "1 to 3 digits")


def test_numeric_flags_name_only_the_outlying_papers():
    item = generate_instances(demo_families()[0], limit=1)[0]
    forms = [ExamForm(id=f"form-{n}", batch_id=None, is_reserve=True, storage_site_id="store-reserve", instances=[item.model_copy(update={"operations": ops})],
                      total_marks=item.marks) for n, ops in enumerate((2, 4, 2, 2, 2))]
    assert [(f.check, f.form_ids, f.detail) for f in fairness_report(forms).flags] == [("operations", ["form-1"], "2 to 4 operations")]


def test_exclusions_and_shortages_fail_closed():
    request = demo_request()
    request.excluded_family_ids = [f.family_id for f in request.families if f.objective_id == "algebra.linear"][:2]
    with pytest.raises(CompilationError) as exc:
        compile_exam(request)
    assert exc.value.code == "infeasible"
    assert exc.value.shortages == [{"section_id": "A", "objective_id": "algebra.linear", "marks": 3, "kind": None, "cognitive_level": None, "needed": 5, "available": 4}]
    request.excluded_family_ids = request.excluded_family_ids[:1]
    assert request.excluded_family_ids[0] not in {i.family_id for f in compile_exam(request).forms for i in f.instances}


def test_replay_reports_match_and_variance(compiled):
    assert replay_report(compiled, compile_exam(demo_request())).matches
    for changed in (lambda items: items[::-1], lambda items: [items[1], items[0], *items[2:]]):
        forms = list(compiled.forms)
        forms[1] = forms[1].model_copy(update={"instances": changed(forms[1].instances)})
        report = replay_report(compiled, compiled.model_copy(update={"forms": forms}))
        assert not report.matches and [p.matches for p in report.papers] == [True, False, True, True, True]
    failed = replay_report(compiled, None, "x")
    assert not failed.matches and failed.reason == "x" and failed.replay_status is None


@lru_cache(maxsize=None)
def sample_instances(index: int) -> tuple:
    return tuple(generate_instances(demo_families()[index], limit=8))


@settings(max_examples=120, deadline=None)
@given(st.integers(min_value=0, max_value=23), st.integers(min_value=0, max_value=7), st.integers(min_value=1, max_value=40),
       st.sampled_from([1, -1]), st.integers(min_value=0, max_value=11))
def test_independent_validator_rejects_mutants(index, pick, delta, sign, choice):
    items = sample_instances(index)
    item = items[pick % len(items)]
    assert validate_instance(item)
    mutants = {
        "answer": item.model_copy(update={"answer": str(int(item.answer) + sign * delta)}),
        "placeholder": item.model_copy(update={"stem": item.stem.model_copy(update={"en": item.stem.en + " {x}"})}),
    }
    # Only a mutant that exact substitution shows to be wrong must be rejected.
    others = sorted(names(parse_relation(item.relation)) - {item.unknown})
    name = others[choice % len(others)]
    values = {**item.values, name: item.values[name] + delta}
    if not holds(item.relation, values):
        mutants["value"] = item.model_copy(update={"values": values})
    flipped = item.relation.replace("+", "-", 1)
    if flipped != item.relation and not holds(flipped, item.values):
        mutants["operator"] = item.model_copy(update={"relation": flipped})
    if isinstance(item, MultipleChoiceInstance):
        slots = [k for k in range(4) if OPTION_LABELS[k] != item.key]
        slot, source = slots[choice % 3], slots[(choice + 1) % 3]
        mutants["key"] = item.model_copy(update={"key": OPTION_LABELS[slot]})
        mutants["duplicate"] = item.model_copy(update={"options": [item.options[source] if k == slot else o for k, o in enumerate(item.options)]})
        mutants["answer in distractor"] = item.model_copy(update={"options": [item.answer if k == slot else o for k, o in enumerate(item.options)]})
    for kind, mutant in mutants.items():
        assert not validate_instance(mutant), (kind, item.id)


def test_family_language_rejects_incoherent_families():
    base = demo_families()[4].model_dump()
    with pytest.raises(ValidationError, match="must not reveal"):
        parse_family({**base, "stem": {"ms": base["stem"]["ms"] + " {x}", "en": base["stem"]["en"] + " {x}"}})
    with pytest.raises(ValidationError, match="cannot see"):
        parse_family({**base, "stem": {"ms": "Hitung harga sebatang pen.", "en": "Calculate the price of one pen."}})
    with pytest.raises(ValidationError, match="same values"):
        parse_family({**base, "stem": {"ms": base["stem"]["ms"], "en": "Ali has RM{t}. Calculate the price of one pen."}})
    with pytest.raises(ValidationError, match="unknown"):
        parse_family({**base, "unknown": "q"})


def _distractor(expression):
    return {"expression": expression, "rationale": {"ms": "silap biasa", "en": "common error"}}


def test_family_language_rejects_invalid_multiple_choice():
    numeric, choice = demo_families()[0], demo_families()[1]
    assert isinstance(parse_family(numeric.model_dump(mode="json")), NumericFamily)
    assert parse_family(choice.model_dump(mode="json")) == choice and choice.schema_version == "4.0"
    base = choice.model_dump()
    invalid = [
        ({**base, "distractors": [_distractor(e) for e in ("c/a", "c/a + b", "c - z")]}, "value_error"),
        ({**base, "distractors": [_distractor(e) for e in ("c/a", "c - b")]}, "too_short"),
        ({**base, "distractors": [_distractor(e) for e in ("c/a", "c / a", "c - b")]}, "value_error"),
        ({**base, "kind": "essay"}, "union_tag_invalid"),
        ({k: v for k, v in base.items() if k != "kind"}, "union_tag_not_found"),
    ]
    for data, error in invalid:
        with pytest.raises(ValidationError) as exc:
            parse_family(data)
        assert exc.value.errors()[0]["type"] == error, data.get("distractors", data.get("kind"))


def test_siblings_need_same_structure_and_wording():
    families = demo_families()
    copy = families[0].model_copy(update={"family_id": "copy.linear.001"})
    reworded = families[0].model_copy(update={"family_id": "other.linear.001", "stem": families[0].stem.model_copy(update={"en": "Sarah thinks of a number and solves for it."})})
    assert siblings(copy, families) == ["demo.linear.001"]
    assert siblings(reworded, families) == []
    with pytest.raises(CompilationError, match="independence"):
        request = demo_request()
        request.families = families + [copy.model_copy(update={"approval_status": "approved"})]
        compile_exam(request)


def test_papers_keep_answers_in_the_marking_scheme_only(compiled):
    form = compiled.forms[0]
    texts = {}
    for marking in (False, True):
        with pdfplumber.open(BytesIO(render_pdf(compiled, form.id, marking=marking))) as pdf:
            texts[marking] = "\n".join(page.extract_text() or "" for page in pdf.pages)
    assert form.id in texts[False] and "Jawapan / Answer" not in texts[False]
    assert texts[True].count("Jawapan / Answer") == len(form.instances)
    assert "Perak vault 01" in texts[False]
    assert all("answer" not in q and "key" not in q for q in _payload(compiled, form, False)["questions"])
    assert all("answer" in q for q in _payload(compiled, form, True)["questions"])


def test_multiple_choice_options_print_in_order_and_keys_only_in_schemes(compiled):
    form, item = next((f, i) for f in compiled.forms for i in f.instances if isinstance(i, MultipleChoiceInstance))
    paper, scheme = (pdf_text(render_pdf(compiled, form.id, marking=marking)) for marking in (False, True))
    row = " ".join(f"{label}. {with_unit(value, item.answer_unit)}" for label, value in zip(OPTION_LABELS, item.options))
    assert row in paper and row in scheme
    assert "Jawapan" not in paper
    assert f"Jawapan / Answer: {item.key} · {answer_text(item)}" in scheme
    assert all("answer" not in q and "key" not in q for q in _payload(compiled, form, False)["questions"])
def test_papers_use_bundled_fonts(compiled):
    allowed = {"DejaVuSans", "DejaVuSans-Bold", "DejaVuSans-Oblique", "NewCMMath-Book"}
    for form in compiled.forms:
        for marking in (False, True):
            with pdfplumber.open(BytesIO(render_pdf(compiled, form.id, marking=marking))) as pdf:
                fonts = {char["fontname"].split("+", 1)[-1] for page in pdf.pages for char in page.chars}
            assert fonts <= allowed, (form.id, marking, fonts)
def test_question_blocks_keep_numbering_marks_and_page_breaks(compiled):
    families = demo_families()
    instances = [item for index in (0, 4, 6, 12, 20, 22) for item in generate_instances(families[index], limit=2)]
    assert len(instances) == 12
    total = sum(item.marks for item in instances)
    form = compiled.forms[0].model_copy(update={"instances": instances, "total_marks": total})
    long = compiled.model_copy(update={"forms": [form]})
    for marking in (False, True):
        with pdfplumber.open(BytesIO(render_pdf(long, form.id, marking=marking))) as pdf:
            pages = [(page.extract_text(), page.extract_words()) for page in pdf.pages]
        numbers = [(index, word) for index, (_, words) in enumerate(pages) for word in words
                   if re.fullmatch(r"\d+\.", word["text"]) and word["x0"] < 70]
        assert [word["text"] for _, word in numbers] == [f"{n}." for n in range(1, 13)]
        for (index, number), item in zip(numbers, instances):
            label = [w for w in pages[index][1] if w["text"] == f"[{item.marks}" and abs(w["top"] - number["top"]) < 2]
            assert label, (marking, number["text"])
        assert len(pages) > 1
        for k, (text, _) in enumerate(pages, 1):
            assert f"{k} / {len(pages)}" in text
            assert any(index == k - 1 for index, _ in numbers), f"page {k} holds no question"
        text = "\n".join(text for text, _ in pages)
        assert f"Jumlah markah / Total marks: {total}" in text
        if marking:
            for item in instances:
                key = f"{item.key} · " if isinstance(item, MultipleChoiceInstance) else ""
                assert f"Jawapan / Answer: {key}{answer_text(item)}" in text
def test_rendered_page_carries_a_decodable_code(compiled):
    form = compiled.forms[0]
    image = pdfium.PdfDocument(render_pdf(compiled, form.id))[0].render(scale=2).to_pil()
    assert [result.text for result in zxingcpp.read_barcodes(image.convert("L"))] == [form.id]


def test_validator_requires_unique_real_solution_without_a_domain_assumption():
    item = generate_instances(demo_families()[0], limit=1)[0]
    ambiguous = item.model_copy(update={"relation": "x^2 = c", "unknown": "x", "values": {"x": 2, "c": 4}, "answer": "2", "math": None})
    assert not validate_instance(ambiguous)  # x = -2 is also a real solution.
    unique = ambiguous.model_copy(update={"relation": "x = c", "values": {"x": 2, "c": 2}})
    assert validate_instance(unique)


def test_primary_batch_name_cannot_collide_with_reserve_form_id():
    request = demo_request()
    request.batches[0] = request.batches[0].model_copy(update={"id": "reserve-1"})
    result = compile_exam(request)
    assert len({form.id for form in result.forms}) == len(result.forms)
    assert next(f for f in result.forms if f.batch_id == "reserve-1").id.endswith("-primary-reserve-1")
    assert next(f for f in result.forms if f.is_reserve).id.endswith("-reserve-1")


# Instance IDs per paper that compile_exam gave before blueprints had sections and slot constraints.
QUICK_PAPERS = [
    ["item-2c2097b50b5c5674db8e", "item-ea0b280f3377f3d0b4be", "item-bf38b9f8f2c4af4c8670", "item-1c77a434f277154af0a7"],
    ["item-0f30c002a01f36813af2", "item-42c67cf2fe85a73270d8", "item-4a1511b5570a4934b186", "item-7d299adf1c58b4c2a346"],
    ["item-75ce0c67945b8f982dd2", "item-d30dca6db6f0beacd02f", "item-0814754633255222caf0", "item-537f857178051c2445af"],
    ["item-bc11d8a71ce078c44489", "item-8fb51a6cf41b6a3c691f", "item-1ec368767de0d766338d", "item-c67420c912ec958e6589"],
    ["item-3920ef3d6e26017f77a6", "item-458953a9780bfad1b1cc", "item-3131af367b73d26a2dda", "item-3f6953e866ae52985fb1"],
]
STOPPED_SCARCE_PAPERS = [
    ["item-ad1d6d66a12ef96976c4", "item-821fa4093c69a490e68a", "item-9ab1f31b70418cb00d8d", "item-1549c4ecdf3fd323f904"],
    ["item-b3a26c56d573436d9aa0", "item-17d6538512ef503dcd3b", "item-79b88d55aad8ea366f3b", "item-2c15825ab658a670681d"],
    ["item-0f30c002a01f36813af2", "item-9edc24841574f307296b", "item-3475b97dd11af953a679", "item-2bca1f72b66de331f72a"],
    ["item-eedc67ddb851a6c78adb", "item-ba8aec33ec3d59361a92", "item-3b3917f2b67b4c55bb3f", "item-71f31c0cc121e12db220"],
    ["item-f608988f403e690d76ed", "item-4849029f5cbb34caea5b", "item-551cfcefbe11d4e85f94", "item-4dfbdf0b8192ff282f8c"],
]
LINEAR = "algebra.linear"
REST = [{"objective_id": "relations.variation", "marks": 3}, {"objective_id": "consumer.money", "marks": 3}, {"objective_id": "measurement.motion", "marks": 2}]


def paper_ids(compilation) -> list[list[str]]:
    return [[item.id for item in form.instances] for form in compilation.forms]


def sectioned(*sections: list[dict], **policy) -> Blueprint:
    """The demo blueprint with these sections of slots, named A, B, ..."""
    total = sum(slot["marks"] * slot.get("count", 1) for section in sections for slot in section)
    return Blueprint.model_validate({**demo_blueprint().model_dump(), "total_marks": total, **policy, "sections": [
        {"id": chr(65 + n), "title": {"ms": f"Bahagian {chr(65 + n)}", "en": f"Section {chr(65 + n)}"}, "slots": slots} for n, slots in enumerate(sections)]})


def two_papers(blueprint: Blueprint):
    request = demo_request()
    request.blueprint, request.batches, request.reserve_count = blueprint, request.batches[:1], 1
    return request


def test_the_quick_blueprint_compiles_to_the_same_papers(compiled):
    assert paper_ids(compiled) == QUICK_PAPERS
    assert all(blueprint_satisfied(form, compiled.blueprint) for form in compiled.forms)
    request = scarce_request()
    request.deterministic_time_limit = 0.5
    stopped = compile_exam(request)
    assert (stopped.solver_status, stopped.solver_objective) == ("FEASIBLE", 57200) and paper_ids(stopped) == STOPPED_SCARCE_PAPERS


def test_slot_kinds_hold_on_every_paper():
    blueprint = sectioned([{"objective_id": LINEAR, "marks": 3, "kind": "multiple_choice"}], [{"objective_id": LINEAR, "marks": 3, "kind": "numeric"}, *REST])
    compiled = compile_exam(two_papers(blueprint))
    assert len(compiled.forms) == 2 and all(form.total_marks == 14 for form in compiled.forms)
    for form in compiled.forms:
        assert blueprint_satisfied(form, blueprint)
        assert [(item.objective_id, item.kind) for item in form.instances[:2]] == [(LINEAR, "multiple_choice"), (LINEAR, "numeric")]
    form = compiled.forms[0]
    used = {item.family_id for item in form.instances}
    other = next(f for f in demo_families() if f.objective_id == LINEAR and isinstance(f, NumericFamily) and f.family_id not in used)
    two_numeric = form.model_copy(update={"instances": [generate_instances(other, limit=1)[0], *form.instances[1:]]})
    assert not blueprint_satisfied(two_numeric, blueprint)


def test_slot_cognitive_levels_hold_on_every_paper():
    request = demo_request()
    knowledge = {f.family_id for f in request.families if f.objective_id == LINEAR}
    knowledge = set(sorted(knowledge)[::2])
    request.families = [f.model_copy(update={"cognitive_level": "knowledge"}) if f.family_id in knowledge else f for f in request.families]
    request.mode = "shared"
    request.blueprint = sectioned([{"objective_id": LINEAR, "marks": 3, "cognitive_level": "knowledge"}],
                                  [{"objective_id": LINEAR, "marks": 3, "cognitive_level": "application"}, *REST])
    compiled = compile_exam(request)
    assert len(compiled.forms) == 5
    for form in compiled.forms:
        assert blueprint_satisfied(form, request.blueprint)
        first, second = form.instances[:2]
        assert (first.family_id in knowledge, first.cognitive_level, second.family_id in knowledge, second.cognitive_level) == (True, "knowledge", False, "application")


def test_slot_shortages_are_reported_before_solving():
    def check(blueprint, batches=3):
        return check_blueprint(blueprint, demo_families(), OBJECTIVES, batches=batches, mode="isolated", excluded_family_ids=[], excluded_instance_ids=[], seed=42)

    choice = sectioned([{"objective_id": LINEAR, "marks": 3, "count": 3, "kind": "multiple_choice"}])
    result = check(choice)
    assert (result.feasible, result.papers, result.question_count, result.total_marks) == (False, 5, 3, 9)
    assert [(i.code, i.section_id, i.kind, i.needed, i.available) for i in result.issues] == [("shortage", "A", "multiple_choice", 15, 2)]
    assert "multiple choice" in result.issues[0].message
    with pytest.raises(CompilationError) as exc:
        compile_exam(two_papers(choice))
    assert exc.value.code == "infeasible" and exc.value.shortages[0]["kind"] == "multiple_choice"
    # Each slot alone has enough families for four papers; together they need eight of the six.
    together = sectioned([{"objective_id": LINEAR, "marks": 3}], [{"objective_id": LINEAR, "marks": 3, "kind": "numeric"}])
    assert [(i.section_id, i.needed, i.available) for i in check(together, batches=2).issues] == [(None, 8, 6)]
    # Each slot alone and the whole group fit; the two numeric slots together need five of the four numeric families.
    subset = sectioned([{"objective_id": LINEAR, "marks": 3, "count": 3, "kind": "numeric"}],
                       [{"objective_id": LINEAR, "marks": 3, "count": 2, "kind": "numeric"}, {"objective_id": LINEAR, "marks": 3}], max_shared_families=1)
    assert [(i.section_id, i.kind, i.needed, i.available) for i in check(subset).issues] == [(None, "numeric", 5, 4)]
    with pytest.raises(CompilationError) as exc:
        compile_exam(two_papers(subset))
    assert exc.value.code == "infeasible" and exc.value.shortages[0]["needed"] == 5
    assert check(demo_blueprint()).feasible
    unknown = sectioned([{"objective_id": "geometry.area", "marks": 3}])
    assert [(i.code, i.objective_id) for i in check(unknown).issues] == [("unknown_objective", "geometry.area")]
