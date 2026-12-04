import json
from pathlib import Path

import pytest

from antibocor.compiler.fixtures import demo_families
from antibocor.compiler.service import generate_instances, validate_instance
from antibocor.domain.expressions import PLACEHOLDER, parse_expression
from antibocor.domain.models import MultipleChoiceFamily, NumericFamily
from antibocor.domain.semantics import assess_semantics
from antibocor.domain.units import DIMENSIONLESS, UNITS, WILDCARD, DimensionError, asked_units, compatible, dimension
from antibocor.studio.gates import _distractors, validate

ROWS = json.loads((Path(__file__).resolve().parents[3] / "evals" / "studio-results" / "qwen3-8b.json").read_text())["rows"]

# Truthful labels for each recorded wrong-target draft: (label_ms, label_en, unit).
REGRESSION_LABELS = {
    0: {"m": ("harga sebiji mangga", "price of one mango", "RM"), "t": ("jumlah wang asal", "initial amount of money", "RM"),
        "d": ("bilangan mangga", "number of mangoes", None), "s": ("jumlah dibelanjakan", "total spent", "RM")},
    1: {"t": ("bilangan murid", "number of students", None), "m": ("bilangan murid awal", "first number of students", None),
        "n": ("masa", "time", "min"), "s": ("masa diambil", "time taken", "min")},
    4: {"m": ("harga sebiji gula", "price of one sweet", None), "t": ("jumlah wang", "amount of money", None),
        "d": ("bilangan guli", "number of candies", None), "s": ("jumlah belanja", "total expenditure", None), "r": ("jumlah barang", "total items", None)},
    5: {"t": ("bilangan murid", "number of students", None), "m": ("bilangan murid awal", "first number of students", None),
        "n": ("masa", "time", "min"), "s": ("jumlah masa", "total time", "min"), "v": ("kadar masa", "time rate", "min")},
}


def _regression_family(index: int) -> NumericFamily:
    """Rebuild a recorded wrong-target draft as a 4.0 family with truthful labels."""
    family = ROWS[index]["family"]
    params = [p["name"] for p in family["parameters"]]
    derived = [d["name"] for d in family["derived"]]
    shown = set(PLACEHOLDER.findall(family["stem"]["en"]))
    quantities = []
    for name in params + derived:
        label_ms, label_en, unit = REGRESSION_LABELS[index][name]
        if name == family["unknown"]:
            role = "target"
        elif name in derived:
            role = "intermediate"
        elif name in shown:
            role = "given"
        else:
            role, unit = "constant", None
        quantities.append({"name": name, "role": role, "unit": unit, "label": {"ms": label_ms, "en": label_en}})
    data = {k: family[k] for k in ("family_id", "objective_id", "marks", "stem", "parameters", "derived", "unknown", "relation", "show_relation")}
    data["quantities"] = quantities
    data["source_refs"] = [{"document_version_id": "synthetic-curriculum-v2", "chunk_id": "sec-1-linear"}]
    return NumericFamily.model_validate(data)


def _failing(validation) -> set[str]:
    return {c.name for c in validation.checks if not c.passed}


def test_every_fixture_family_passes_every_semantic_check():
    for family in demo_families():
        report = assess_semantics(family)
        failing = [(name, detail) for name, passed, detail in report.checks if not passed]
        assert not failing, (family.family_id, failing)
        # Flags are allowed; record them so the assertion output documents them.
        assert report.flags == report.flags, (family.family_id, report.flags)


# The recorded wrong-target drafts passed every gate of the old pipeline but were unusable.
WRONG_TARGET = {0: {"target"}, 1: {"target", "leakage"}, 4: {"target", "leakage"}, 5: {"target", "leakage"}}


@pytest.mark.parametrize("index, expected", WRONG_TARGET.items())
def test_recorded_wrong_target_drafts_are_rejected(index, expected):
    family = _regression_family(index)
    validation = validate(family, retrieved_ids=["sec-1-linear", "sec-2-variation"], existing=demo_families())
    assert not validation.passed
    assert expected <= _failing(validation), (index, _failing(validation))


def test_dimensions_follow_the_registry():
    speed = {"v": UNITS["km/h"].dimension, "t": UNITS["h"].dimension}
    assert dimension(parse_expression("v*t"), speed) == UNITS["km"].dimension
    with pytest.raises(DimensionError):
        dimension(parse_expression("p + d"), {"p": UNITS["RM"].dimension, "d": UNITS["km"].dimension})
    assert dimension(parse_expression("k*p"), {"k": WILDCARD, "p": DIMENSIONLESS}) is WILDCARD
    assert compatible(WILDCARD, UNITS["RM"].dimension)
    # A count target that asks "in minutes" asks for the wrong unit.
    assert asked_units("Calculate the number of pens, in minutes.", "en") == {"min"}


def test_units_check_rejects_a_wrong_asked_unit():
    family = demo_families()[4]  # demo.linear.005, target in RM
    broken = family.model_copy(update={"stem": family.stem.model_copy(update={"en": family.stem.en.replace("in RM", "in minutes")})})
    report = assess_semantics(broken)
    assert ("units", False) in [(n, p) for n, p, _ in report.checks]


def _mcq_with(distractors: list[str]) -> MultipleChoiceFamily:
    family = next(f for f in demo_families() if f.family_id == "demo.linear.002")  # a*(x + b) = c, answer c/a - b
    return family.model_copy(update={"distractors": [family.distractors[0].model_copy(update={"expression": e}) for e in distractors]})


def test_distractor_equal_to_the_answer_is_rejected():
    check = _distractors(_mcq_with(["c/a - b", "c/a", "c - b"]))
    assert not check.passed and "c/a - b" in check.detail


def test_equivalent_distractors_are_rejected():
    check = _distractors(_mcq_with(["2*a", "a + a", "c - b"]))
    assert not check.passed


def test_working_whose_last_value_differs_from_the_answer_is_rejected():
    from antibocor.domain.models import WorkingStep
    item = generate_instances(demo_families()[4], limit=1)[0]
    good = WorkingStep(label={"ms": "jawapan", "en": "answer"}, text="x", value=item.answer, marks=3)
    bad = good.model_copy(update={"value": str(int(item.answer) + 1)})
    assert validate_instance(item.model_copy(update={"working": [good]}))
    assert not validate_instance(item.model_copy(update={"working": [bad]}))
