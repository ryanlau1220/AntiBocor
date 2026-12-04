"""Deterministic gates for a candidate question family, each with the evidence it used.

The same gates check model drafts, examiner edits and approvals, so a family
is never promoted on evidence produced for an earlier version.
"""
from __future__ import annotations

from collections.abc import Collection, Sequence
from datetime import datetime, timezone
from typing import Literal

from pydantic import Field
from rapidfuzz import fuzz

import sympy as sp

from antibocor.compiler.service import family_report, generate_instances, siblings, structure
from antibocor.domain.expressions import PLACEHOLDER, evaluate, parse_expression, parse_relation, to_sympy
from antibocor.domain.models import MultipleChoiceFamily, NumericFamily, QuestionFamily, QuestionInstance
from antibocor.domain.semantics import assess_semantics
from antibocor.studio.sources import StrictModel

MIN_VALID = 20  # distinct valid instances needed; invalid combinations are skipped at generation
MIN_ANSWERS = 5
CLOSE_WORDING = 70  # RapidFuzz token set ratio between English stems with placeholders masked

# A deliberately off-topic example (rectangle perimeter): it shows the format
# without offering a question the model could re-skin for any objective.
PROMPT_EXAMPLE = {
    "answer": {"name": "w", "min": 2, "max": 15, "step": 1, "unit": "cm", "label_ms": "lebar segi empat", "label_en": "width of the rectangle"},
    "givens": [{"name": "l", "min": 16, "max": 40, "step": 1, "unit": "cm", "label_ms": "panjang segi empat", "label_en": "length of the rectangle"}],
    "computed": [{"name": "p", "expression": "2*(l + w)", "unit": "cm", "label_ms": "perimeter", "label_en": "perimeter", "shown": True}],
    "relation": "2*(l + w) = p", "show_relation": False,
    "context_ms": "Sebuah segi empat tepat mempunyai panjang {l} cm dan perimeter {p} cm.",
    "context_en": "A rectangle has a length of {l} cm and a perimeter of {p} cm.",
    "steps": [{"expression": "p/2", "marks": 1, "label_ms": "separuh perimeter", "label_en": "half the perimeter"},
              {"expression": "p/2 - l", "marks": 2, "label_ms": "tolak panjang", "label_en": "subtract the length"}],
    "source_chunk_ids": ["sec-0"],
}
EXAMPLE_FAMILY = NumericFamily.model_validate({
    "family_id": "example", "objective_id": "example", "marks": 1,
    "stem": {"ms": PROMPT_EXAMPLE["context_ms"] + " Hitung lebar segi empat, dalam cm.", "en": PROMPT_EXAMPLE["context_en"] + " Calculate the width of the rectangle, in cm."},
    "parameters": [{"name": "w", "min": 2, "max": 15, "step": 1}, {"name": "l", "min": 16, "max": 40, "step": 1}],
    "derived": [{"name": "p", "expression": "2*(l + w)"}], "unknown": "w", "relation": PROMPT_EXAMPLE["relation"],
    "quantities": [{"name": "w", "role": "target", "unit": "cm", "label": {"ms": "lebar segi empat", "en": "width of the rectangle"}},
                   {"name": "l", "role": "given", "unit": "cm", "label": {"ms": "panjang segi empat", "en": "length of the rectangle"}},
                   {"name": "p", "role": "intermediate", "unit": "cm", "label": {"ms": "perimeter", "en": "perimeter"}}],
    "source_refs": [{"document_version_id": "example", "chunk_id": "sec-0"}]})

CheckName = Literal["schema", "language", "citations", "instances", "answers", "concealment", "siblings", "novelty",
                    "target", "leakage", "units", "consistency", "distractors", "working"]
CHECK_LABELS: dict[str, str] = {
    "schema": "Output matches the proposal schema",
    "language": "Family language rules",
    "citations": "Citations match retrieved sources",
    "instances": "Sampled answers solved independently by SymPy",
    "answers": "Enough different answers",
    "concealment": "Answer hidden from the candidate",
    "siblings": "No structural sibling in the inventory",
    "novelty": "Different from existing families and the prompt example",
    "target": "Both stems ask for the target quantity",
    "leakage": "The target symbol and placeholder do not leak",
    "units": "Dimensions and the asked unit are consistent",
    "consistency": "The two stems are consistent",
    "distractors": "Distractors differ from the answer and each other",
    "working": "Marking steps reach the answer",
}


class Check(StrictModel):
    name: CheckName
    passed: bool
    detail: str


class ReviewFlag(StrictModel):
    """A non-blocking observation for the examiner to review."""
    name: str
    detail: str


class Validation(StrictModel):
    """One run of the gates over one family; the samples are the instances the concealment check inspected."""
    at: datetime
    passed: bool
    checks: list[Check] = Field(min_length=1)
    flags: list[ReviewFlag] = Field(default_factory=list)
    combinations: int | None
    checked: int | None
    valid: int | None
    distinct_answers: int | None
    samples: list[QuestionInstance] = Field(max_length=3)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _wording(family: QuestionFamily) -> str:
    return PLACEHOLDER.sub("#", family.stem.en).casefold()


def samples(family: QuestionFamily, seed: int, report: dict) -> list[QuestionInstance]:
    """Up to three valid instances in the family's shuffled order for ``seed``.

    None when the bounded report found no valid combination: searching every
    one of up to 20,000 combinations could take many seconds.
    """
    return generate_instances(family, seed=seed, limit=3) if report["valid"] else []


def citations(cited: Sequence[str], retrieved_ids: Collection[str]) -> Check:
    if set(cited) - set(retrieved_ids):
        return Check(name="citations", passed=False, detail=f"Cite only retrieved sources: {', '.join(sorted(retrieved_ids))}")
    return Check(name="citations", passed=True, detail=f"Cites {', '.join(cited)}")


def _bare(family: QuestionFamily) -> NumericFamily:
    """The family as a numeric question without marking steps: only its relation decides which combinations work."""
    return NumericFamily.model_validate({**family.model_dump(exclude={"kind", "distractors"}), "steps": []})


def _shortfall(family: QuestionFamily) -> str | None:
    """Why combinations whose relation works were still rejected: the marking steps or the options, else None."""
    if not family.steps and not isinstance(family, MultipleChoiceFamily):
        return None
    if family_report(_bare(family))["valid"] < MIN_VALID:
        return None
    if family.steps and family_report(family.model_copy(update={"steps": []}))["valid"] >= MIN_VALID:
        return "keep every marking step a positive whole number ending at the answer; correct the marking steps."
    return "keep four distinct positive whole-number options; change the distractors so none equals the answer or another option."


def _instances(family: QuestionFamily, report: dict) -> Check:
    valid, checked = report["valid"], report["checked"]
    if valid >= MIN_VALID:
        return Check(name="instances", passed=True, detail=f"{valid} of {checked} sampled combinations give one positive whole-number answer")
    if valid == checked:
        # Every combination works; there are simply too few of them.
        return Check(name="instances", passed=False, detail=f"Only {report['combinations']} parameter combinations exist; at least {MIN_VALID} are needed. Widen the parameter ranges.")
    cause = _shortfall(family)
    if cause:
        return Check(name="instances", passed=False, detail=f"Only {valid} of {checked} sampled combinations {cause}")
    return Check(name="instances", passed=False, detail=f"Only {valid} of {checked} sampled combinations give one positive whole-number answer; "
                                                        "compute the shown values from the answer instead of sampling them.")


def _concealment(family: QuestionFamily, shown: Sequence[QuestionInstance]) -> Check:
    if not shown:
        return Check(name="concealment", passed=False, detail="No valid instance was generated, so the shown numbers could not be checked.")
    visible_names = family.shown_names() - {family.unknown}
    hidden = [item for item in shown if item.answer not in {str(item.values[name]) for name in visible_names if name in item.values}]
    if len(hidden) != len(shown):
        return Check(name="concealment", passed=False, detail=f"The answer appears among the shown numbers in {len(shown) - len(hidden)} of {len(shown)} samples; review the quantities and question wording.")
    return Check(name="concealment", passed=True, detail=f"The answer differs from every shown number in {len(hidden)} of {len(shown)} samples")


def _both_ways(family: QuestionFamily) -> list[QuestionFamily]:
    """The family and the same family with its relation's sides swapped.

    Code writes a relation with a lone name on the left; the inventory and the
    prompt example also hold relations written the other way round
    (``s*r/100 = c``). Comparing both orientations keeps a re-skinned copy from
    passing as a new structure.
    """
    left, right = (side.strip() for side in family.relation.split("=", 1))
    return [family, family.model_copy(update={"relation": f"{right} = {left}"})]


def _siblings(family: QuestionFamily, existing: Sequence[QuestionFamily]) -> Check:
    duplicate = sorted({fid for way in _both_ways(family) for fid in siblings(way, existing)})
    if duplicate:
        return Check(name="siblings", passed=False, detail=f"Same structure and wording as {', '.join(duplicate)}; write a different question.")
    shapes = {structure(way) for way in _both_ways(family)}
    shared = [other.family_id for other in existing if other.family_id != family.family_id and other.objective_id == family.objective_id and structure(other) in shapes]
    if shared:
        return Check(name="siblings", passed=True, detail=f"Shares its arithmetic structure with {', '.join(shared)}, but the wording differs")
    return Check(name="siblings", passed=True, detail="No family in the inventory has the same structure and wording")


def _novelty(family: QuestionFamily, existing: Sequence[QuestionFamily]) -> Check:
    shapes, wording = {structure(way) for way in _both_ways(family)}, _wording(family)
    close = [other.family_id for other in [*existing, EXAMPLE_FAMILY] if other.family_id != family.family_id and structure(other) in shapes
             and fuzz.token_set_ratio(wording, _wording(other)) >= CLOSE_WORDING]
    if close:
        return Check(name="novelty", passed=False, detail=f"Too close to {close[0]}: same structure and similar wording. Change the situation, the quantities and the wording.")
    return Check(name="novelty", passed=True, detail="No existing family or the prompt example combines this structure with similar wording")


def _distractors(family: MultipleChoiceFamily) -> Check:
    """Every distractor names its error in both languages and differs from the symbolic solution and from the others."""
    unexplained = [d.expression for d in family.distractors if not d.rationale.ms.strip() or not d.rationale.en.strip()]
    if unexplained:
        return Check(name="distractors", passed=False, detail=f"The distractor {unexplained[0]} needs a Malay and an English rationale naming the error.")
    symbols = {q.name: sp.Symbol(q.name, positive=True) for q in family.quantities}
    relation = parse_relation(family.relation)
    unknown = symbols[family.unknown]
    try:
        solutions = sp.solve(sp.Eq(to_sympy(relation.left, symbols), to_sympy(relation.right, symbols)), unknown)
    except (ValueError, NotImplementedError):
        solutions = []
    solution = solutions[0] if len(solutions) == 1 else None
    trees = [to_sympy(parse_expression(d.expression), symbols) for d in family.distractors]
    if solution is not None:
        for distractor, tree in zip(family.distractors, trees):
            if sp.simplify(tree - solution) == 0:
                return Check(name="distractors", passed=False, detail=f"The distractor {distractor.expression} equals the answer; it would be a second correct option.")
    for (da, ta), (db, tb) in [((family.distractors[i], trees[i]), (family.distractors[j], trees[j])) for i in range(len(trees)) for j in range(i + 1, len(trees))]:
        if sp.simplify(ta - tb) == 0:
            return Check(name="distractors", passed=False, detail=f"The distractors {da.expression} and {db.expression} are the same value; make them distinct.")
    return Check(name="distractors", passed=True, detail="Each distractor differs from the answer and from the others")


def _reaches(family: QuestionFamily, item: QuestionInstance) -> bool:
    try:
        values = [evaluate(parse_expression(step.expression), item.values) for step in family.steps]
    except ZeroDivisionError:
        return False
    return all(v.denominator == 1 and v > 0 for v in values) and values[-1] == int(item.answer)


def _working(family: QuestionFamily) -> Check:
    """Every marking step is a positive whole number and the last equals the answer, in three samples of the bare family.

    The family's own marks fix the step marks: the family language rejects steps whose marks do not sum to them.
    """
    items = generate_instances(_bare(family), seed=0, limit=3)
    reached = sum(_reaches(family, item) for item in items)
    if not items:
        return Check(name="working", passed=False, detail="No valid instance was generated, so the marking steps could not be checked.")
    if reached != len(items):
        return Check(name="working", passed=False, detail=f"The last marking step equals the answer in only {reached} of {len(items)} samples; "
                                                          "each step must be a positive whole number and the last must compute the answer from shown values.")
    return Check(name="working", passed=True, detail=f"The last marking step equals the answer in {reached} of {len(items)} samples")


def validate(family: QuestionFamily, *, retrieved_ids: Collection[str], existing: Sequence[QuestionFamily]) -> Validation:
    """Run every gate on a family that was built; ``existing`` is the approved inventory."""
    report = family_report(family)
    shown = samples(family, 0, report)
    distinct = report["distinct_answers"]
    checks = [
        Check(name="language", passed=True, detail="The relation, values and both stems follow every rule"),
        citations([ref.chunk_id for ref in family.source_refs], retrieved_ids),
        _instances(family, report),
        Check(name="answers", passed=True, detail=f"{distinct} different answers occur") if distinct >= MIN_ANSWERS
        else Check(name="answers", passed=False, detail=f"Fewer than {MIN_ANSWERS} different answers occur; widen the parameter ranges."),
        _concealment(family, shown),
        _siblings(family, existing),
        _novelty(family, existing),
    ]
    report_semantics = assess_semantics(family)
    checks.extend(Check(name=name, passed=passed, detail=detail) for name, passed, detail in report_semantics.checks)
    if isinstance(family, MultipleChoiceFamily):
        checks.append(_distractors(family))
    if family.steps:
        checks.append(_working(family))
    flags = [ReviewFlag(name=name, detail=detail) for name, detail in report_semantics.flags]
    return Validation(at=_now(), passed=all(c.passed for c in checks), checks=checks, flags=flags, combinations=report["combinations"], checked=report["checked"],
                      valid=report["valid"], distinct_answers=distinct, samples=shown)


def failed(name: CheckName, messages: Sequence[str], *, also: Sequence[Check] = ()) -> Validation:
    """Evidence for a candidate that never became a family: no counts and no samples."""
    return Validation(at=_now(), passed=False, checks=[*(Check(name=name, passed=False, detail=m) for m in messages), *also],
                      combinations=None, checked=None, valid=None, distinct_answers=None, samples=[])
