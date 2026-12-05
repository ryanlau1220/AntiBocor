"""The pattern registry, the wording checks and the negative cases of guided authoring. No model runs."""
import re

import pytest
from pydantic import ValidationError

from antibocor.compiler.fixtures import OBJECTIVES, demo_families
from antibocor.compiler.service import generate_instances, validate_instance
from antibocor.domain.models import MultipleChoiceFamily
from antibocor.studio.gates import validate
from antibocor.studio.patterns import BY_ID, FORMATS, PATTERNS, for_objective
from antibocor.studio.pipeline import GuidedIntent, GuidedWording, Plan, fallback_wording, intent_model, intent_problem, proposal_for, wording_problem
from antibocor.studio.service import assess
from antibocor.studio.sources import DEFAULT_SOURCE
from tests.test_studio import retrieved

OBJECTIVE = {o.id: o for o in OBJECTIVES}
ITEM = {"item_ms": "tiket", "item_en": "ticket", "setting_ms": "", "setting_en": "", "reason": "Supported."}
SETTING = {"linear_count": ("Sebuah dewan menjual tiket.", "A hall sells tickets."), "linear_rate": ("Sebuah dewan menjual tiket.", "A hall sells tickets.")}


def plan(pattern, format, brief=None) -> Plan:
    chunks = retrieved(objective=OBJECTIVE[pattern.objective_id])
    return Plan(OBJECTIVE[pattern.objective_id], DEFAULT_SOURCE, chunks, [{"id": chunks[0].chunk_id, "text": "synthetic"}], demo_families(), "ai.test.001", 3, format, brief, "test")


def build(pattern, format, **intent):
    context = plan(pattern, format)
    given = GuidedIntent.model_validate({**ITEM, "pattern": pattern.id, **intent})
    proposal = proposal_for(pattern, given, "Sebuah dewan menjual tiket.", "A hall sells tickets.", context)
    return context, proposal, assess(proposal, objective=context.objective, family_id=context.family_id, source=DEFAULT_SOURCE, retrieved=context.retrieved,
                                     existing=context.existing, marks=3)


def test_the_registry_covers_every_objective_and_both_formats_with_distinct_ids():
    assert len({p.id for p in PATTERNS}) == len(PATTERNS) == 13
    assert {p.objective_id for p in PATTERNS} == {o.id for o in OBJECTIVES} and FORMATS == ("numeric", "multiple_choice")
    assert {o.id: len(for_objective(o.id)) for o in OBJECTIVES} == {"algebra.linear": 2, "relations.variation": 3, "consumer.money": 4, "measurement.motion": 4}
    # Targets of one relation are different tasks but one concept; the concept count is the independent mathematical content.
    concepts = {p.concept for p in PATTERNS}
    assert concepts == {"fixed-plus-rate", "direct-variation", "inverse-variation", "percentage-change", "simple-interest", "speed-distance-time", "average-speed"}
    assert {"percentage-change", "speed-distance-time"} <= concepts  # the first targets: consumer percentage and speed, distance and time


@pytest.mark.parametrize("format", FORMATS)
@pytest.mark.parametrize("pattern", PATTERNS, ids=lambda p: p.id)
def test_every_pattern_builds_a_family_that_passes_every_gate(pattern, format):
    context, proposal, (family, validation, notes) = build(pattern, format)
    assert family is not None and validation.passed, [(c.name, c.detail) for c in validation.checks if not c.passed]
    assert isinstance(family, MultipleChoiceFamily) == (format == "multiple_choice") and all(note.startswith("Code made the answer") for note in notes)
    assert validation.valid >= 20 and validation.distinct_answers >= 5
    # The answer is solved independently of the construction (the gate's SymPy check), and the target is the one the pattern names.
    assert next(c for c in validation.checks if c.name == "instances").passed and next(c for c in validation.checks if c.name == "target").passed
    spec = pattern.build("tiket", "ticket")
    assert family.target.label.en == spec.answer["label_en"] and family.target.unit == spec.answer["unit"]
    for item in generate_instances(family, seed=11, limit=20):
        assert validate_instance(item) and "{" not in item.stem.en + item.stem.ms and re.fullmatch(r"\d+", item.answer)
        if format == "multiple_choice":
            assert len(set(item.options)) == 4 and item.options["ABCD".index(item.key)] == item.answer


@pytest.mark.parametrize("pattern", PATTERNS, ids=lambda p: p.id)
def test_distractors_each_name_a_distinct_error_in_both_languages(pattern):
    distractors = pattern.build("tiket", "ticket").distractors
    assert len(distractors) == 3 and len({expression for expression, _, _ in distractors}) == 3
    for expression, ms, en in distractors:
        assert len(ms) >= 3 and len(en) >= 3 and ms != en and re.fullmatch(r"[a-z0-9_ ()+*/^-]+", expression)


def test_edge_values_of_each_range_stay_whole_positive_and_hidden():
    """Instances at the smallest and largest parameter values are either valid or skipped, never wrong."""
    for pattern in PATTERNS:
        _, _, (family, validation, _) = build(pattern, "numeric")
        corners = [{p.name: p.values()[i] for p in family.parameters} for i in (0, -1)]
        from antibocor.compiler.service import _build
        for values in corners:
            item = _build(family, values)
            assert item is None or (validate_instance(item) and int(item.answer) > 0), (pattern.id, values)


def test_a_wrong_unit_is_caught_by_the_units_gate():
    pattern = BY_ID["speed_find"]
    context, proposal, _ = build(pattern, "numeric")
    wrong = proposal.model_copy(update={"answer": proposal.answer.model_copy(update={"unit": "km"})})
    family, validation, _ = assess(wrong, objective=context.objective, family_id="ai.test.001", source=DEFAULT_SOURCE, retrieved=context.retrieved, existing=context.existing, marks=3)
    assert not validation.passed and "units" in {c.name for c in validation.checks if not c.passed}


def test_a_question_that_asks_another_quantity_is_caught_by_the_target_gate():
    """Code renders the question from the registry, so a wrong target can only arrive through an edit; the gate still catches it."""
    context, _, (family, _, _) = build(BY_ID["discount_rate"], "numeric")
    asked = family.stem.model_copy(update={"en": family.stem.en.replace("Calculate the discount rate, in percent.", "Calculate the original price of the ticket, in RM."),
                                           "ms": family.stem.ms.replace("Hitung kadar diskaun, dalam peratus.", "Hitung harga asal tiket, dalam RM.")})
    assert asked != family.stem
    validation = validate(family.model_copy(update={"stem": asked}), retrieved_ids=[c.chunk_id for c in context.retrieved], existing=context.existing)
    assert not validation.passed and "target" in {c.name for c in validation.checks if not c.passed}


def test_invalid_choices_are_caught_by_the_distractor_gate():
    pattern = BY_ID["variation_price"]
    context, proposal, (family, _, _) = build(pattern, "multiple_choice")
    same_as_answer = proposal.model_copy(update={"distractors": [proposal.distractors[0].model_copy(update={"expression": "r/p"}), *proposal.distractors[1:]]})
    duplicate = proposal.model_copy(update={"distractors": [proposal.distractors[0], proposal.distractors[0], proposal.distractors[2]]})
    for tampered, detail in ((same_as_answer, "equals the answer"), (duplicate, "distinct expressions")):
        _, validation, _ = assess(tampered, objective=context.objective, family_id="ai.test.001", source=DEFAULT_SOURCE, retrieved=context.retrieved, existing=context.existing, marks=3)
        failed = {c.name: c.detail for c in validation.checks if not c.passed}
        assert not validation.passed and (detail in failed.get("distractors", "") or detail in failed.get("language", "") or "instances" in failed), failed
    with pytest.raises(ValidationError):
        proposal.distractors[0].model_validate({**proposal.distractors[0].model_dump(), "why_en": ""})
    # A rationale that is empty after editing cannot pass: the family's own check names the distractor.
    blank = family.model_copy(update={"distractors": [family.distractors[0].model_copy(update={"rationale": family.distractors[0].rationale.model_copy(update={"en": " "})}), *family.distractors[1:]]})
    assert not validate(blank, retrieved_ids=[c.chunk_id for c in context.retrieved], existing=context.existing).passed


def test_the_model_cannot_choose_a_pattern_of_another_objective():
    model = intent_model("relations.variation")
    assert model.model_validate({**ITEM, "pattern": "variation_inverse"}).pattern == "variation_inverse"
    for pattern in ("linear_count", "invented", "discount_rate"):
        with pytest.raises(ValidationError):
            model.model_validate({**ITEM, "pattern": pattern})
    assert model.model_json_schema()["properties"]["pattern"]["enum"] == ["variation_price", "variation_direct", "variation_inverse", "unsupported"]


def intent(**changes):
    return GuidedIntent.model_validate({**ITEM, "pattern": "linear_count", **changes})


def wording(ms, en):
    return GuidedWording(context_ms=ms, context_en=en)


MUSEUM = intent(setting_ms="muzium", setting_en="museum")


@pytest.mark.parametrize("ms, en, expected", [
    ("Pelawat membeli tiket di muzium.", "Visitors buy tickets at the museum.", None),
    ("Pelawat membeli tiket di hospital.", "Visitors buy tickets at the hospital.", "keep the requested setting"),  # context drift: museum to an unrelated facility
    ("Pelawat membeli tiket di muzium.", "Visitors buy tickets at the hospital.", "keep the requested setting"),  # drift in one language only
    ("Visitors buy tickets at the museum.", "Visitors buy tickets at the museum.", "written in Bahasa Melayu"),  # no translation
    ("Visitors buy the tickets for the museum.", "Pelawat membeli tiket yang dijual di muzium untuk dengan.", "written in Bahasa Melayu"),  # swapped languages
    ("Pelawat membeli tiket di muzium.", "Visitors buy tickets for the museum yang dan ini.", "written in English"),
    ("Pelawat membeli pas di muzium.", "Visitors buy tickets at the museum.", "name the item"),  # item lost in translation
    ("Pelawat membeli tiket di muzium. Mereka datang awal.", "Visitors buy tickets at the museum.", "same number of sentences"),
    ("Pelawat membeli 50 tiket di muzium.", "Visitors buy tickets at the museum.", "no numbers"),  # leaked value
    ("Pelawat membeli tiket di muzium.", "Visitors buy tickets at the museum for twelve people.", "no numbers"),  # leaked number word
    ("Pelawat membeli tiket di muzium dengan harga murah.", "Visitors buy tickets at the museum.", "no numbers"),  # states a price
    ("Pelawat membeli tiket di muzium.", "Visitors buy tickets at the museum. How many tickets?", "no numbers"),  # asks a question
    ("Pelawat membeli tiket di muzium.", "A visitor buys a ticket at the museum.", "exactly one item"),  # singular for an unknown count
])
def test_wording_is_checked_for_drift_translation_and_leakage(ms, en, expected):
    problem = wording_problem(BY_ID["linear_count"], MUSEUM, wording(ms, en))
    assert (problem is None) if expected is None else (expected in problem), problem


def test_intent_settings_must_come_from_the_brief_and_be_bilingual():
    context = plan(BY_ID["linear_count"], "numeric", brief="A museum sells tickets with a fixed booking fee; find how many were sold.")
    assert intent_problem(context, MUSEUM) is None and intent_problem(context, intent()) is None
    assert intent_problem(context, intent(setting_ms="hospital", setting_en="hospital"))[0] == "invalid_setting"
    assert intent_problem(context, intent(setting_ms="muzium"))[0] == "invalid_setting"
    assert intent_problem(plan(BY_ID["linear_count"], "numeric"), MUSEUM)[0] == "invalid_setting"
    code, message = intent_problem(context, intent(pattern="unsupported"))
    assert code == "unsupported_intent" and "linear_count" in message and "linear_rate" in message and "nothing was changed silently" in message
    assert intent_problem(context, intent(item_en="number of tickets"))[0] == "invalid_item"


@pytest.mark.parametrize(("pattern", "brief"), [
    ("linear_count", "A school canteen sells set lunches at one fixed price; find how many lunches were sold."),
    ("linear_rate", "A mobile plan charges a monthly fee plus a rate per gigabyte; find the gigabytes used."),
    ("linear_count", "A booking fee and number of tickets are given; find the price per ticket."),
    ("variation_direct", "The extension of a spring varies directly as the load; find the extension for a new load."),
    ("sales_tax", "A restaurant adds a service charge as a percentage of the bill; find the amount paid."),
])
def test_observed_semantic_mismatches_are_declined(pattern, brief):
    context = plan(BY_ID[pattern], "numeric", brief=brief)
    proposed = GuidedIntent.model_validate({**ITEM, "pattern": pattern})
    assert intent_problem(context, proposed)[0] == "unsupported_intent"


def test_explicit_linear_unit_price_and_purchase_variation_remain_supported():
    linear = plan(BY_ID["linear_rate"], "numeric", brief="A booking fee and total for several tickets are given; find the price per ticket.")
    variation = plan(BY_ID["variation_direct"], "numeric", brief="The cost of a purchase varies with the number of notebooks; find the cost of a second purchase.")
    assert intent_problem(linear, GuidedIntent.model_validate({**ITEM, "pattern": "linear_rate"})) is None
    assert intent_problem(variation, GuidedIntent.model_validate({**ITEM, "pattern": "variation_direct"})) is None


def test_the_fallback_sentence_is_neutral_and_passes_the_same_checks():
    for given in (intent(), MUSEUM):
        template = fallback_wording(given)
        assert wording_problem(BY_ID["linear_count"], given, template) is None
        assert "museum" in template.context_en if given.setting_en else "museum" not in template.context_en


@pytest.mark.parametrize("pattern", PATTERNS, ids=lambda p: p.id)
def test_no_valid_combination_shows_a_number_equal_to_the_answer(pattern):
    """Every valid combination of every pattern, not three samples: the ranges are chosen so the answer never equals a shown number."""
    from itertools import product

    from antibocor.compiler.service import _build
    _, _, (family, _, _) = build(pattern, "multiple_choice")
    keys = [p.name for p in family.parameters]
    shown = family.shown_names() - {family.unknown}
    valid = 0
    for values in product(*(p.values() for p in family.parameters)):
        item = _build(family, dict(zip(keys, values)))
        if item is None:
            continue
        valid += 1
        assert item.answer not in {str(v) for k, v in item.values.items() if k in shown}, (pattern.id, dict(zip(keys, values)))
    assert valid >= 20
