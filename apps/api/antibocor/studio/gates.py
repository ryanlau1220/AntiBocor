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

from antibocor.compiler.service import family_report, generate_instances, siblings, structure
from antibocor.domain.expressions import PLACEHOLDER
from antibocor.domain.models import NumericFamily, QuestionFamily, QuestionInstance
from antibocor.studio.sources import StrictModel

MIN_VALID = 20  # distinct valid instances needed; invalid combinations are skipped at generation
MIN_ANSWERS = 5
CLOSE_WORDING = 70  # RapidFuzz token set ratio between English stems with placeholders masked

# A deliberately off-topic example (rectangle perimeter): it shows the format
# without offering a question the model could re-skin for any objective.
PROMPT_EXAMPLE = {
    "answer": {"name": "w", "min": 2, "max": 15, "step": 1},
    "givens": [{"name": "l", "min": 16, "max": 40, "step": 1}],
    "computed": [{"name": "p", "expression": "2*(l + w)"}],
    "relation": "2*(l + w) = p", "show_relation": False,
    "stem_ms": "Sebuah segi empat tepat mempunyai panjang {l} cm dan perimeter {p} cm. Hitung lebar, dalam cm, segi empat tepat itu.",
    "stem_en": "A rectangle has a length of {l} cm and a perimeter of {p} cm. Calculate its width, in cm.",
    "answer_unit": "cm", "source_chunk_ids": ["sec-0"],
}
EXAMPLE_FAMILY = NumericFamily.model_validate({"family_id": "example", "objective_id": "example", "marks": 1, "stem": {"ms": PROMPT_EXAMPLE["stem_ms"], "en": PROMPT_EXAMPLE["stem_en"]},
                                                "parameters": [PROMPT_EXAMPLE["answer"], *PROMPT_EXAMPLE["givens"]], "derived": PROMPT_EXAMPLE["computed"], "unknown": "w",
                                                "relation": PROMPT_EXAMPLE["relation"], "source_refs": [{"document_version_id": "example", "chunk_id": "sec-0"}]})

CheckName = Literal["schema", "language", "citations", "instances", "answers", "concealment", "siblings", "novelty"]
CHECK_LABELS: dict[str, str] = {
    "schema": "Output matches the proposal schema",
    "language": "Family language rules",
    "citations": "Citations match retrieved sources",
    "instances": "Sampled answers solved independently by SymPy",
    "answers": "Enough different answers",
    "concealment": "Answer hidden from the candidate",
    "siblings": "No structural sibling in the inventory",
    "novelty": "Different from existing families and the prompt example",
}


class Check(StrictModel):
    name: CheckName
    passed: bool
    detail: str


class Validation(StrictModel):
    """One run of the gates over one family; the samples are the instances the concealment check inspected."""
    at: datetime
    passed: bool
    checks: list[Check] = Field(min_length=1)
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


def _instances(report: dict) -> Check:
    valid, checked = report["valid"], report["checked"]
    if valid >= MIN_VALID:
        return Check(name="instances", passed=True, detail=f"{valid} of {checked} sampled combinations give one positive whole-number answer")
    if valid == checked:
        # Every combination works; there are simply too few of them.
        return Check(name="instances", passed=False, detail=f"Only {report['combinations']} parameter combinations exist; at least {MIN_VALID} are needed. Widen the parameter ranges.")
    return Check(name="instances", passed=False, detail=f"Only {valid} of {checked} sampled combinations give one positive whole-number answer; "
                                                        "compute the shown values from the answer instead of sampling them.")


def _concealment(shown: Sequence[QuestionInstance]) -> Check:
    if not shown:
        return Check(name="concealment", passed=False, detail="No valid instance was generated, so the shown numbers could not be checked.")
    hidden = [item for item in shown if item.answer not in {str(v) for k, v in item.values.items() if k != item.unknown}]
    if len(hidden) != len(shown):
        return Check(name="concealment", passed=False, detail=f"The answer appears among the shown numbers in {len(shown) - len(hidden)} of {len(shown)} samples; review the quantities and question wording.")
    return Check(name="concealment", passed=True, detail=f"The answer differs from every shown number in {len(hidden)} of {len(shown)} samples")


def _siblings(family: QuestionFamily, existing: Sequence[QuestionFamily]) -> Check:
    duplicate = siblings(family, existing)
    if duplicate:
        return Check(name="siblings", passed=False, detail=f"Same structure and wording as {', '.join(duplicate)}; write a different question.")
    shape = structure(family)
    shared = [other.family_id for other in existing if other.family_id != family.family_id and other.objective_id == family.objective_id and structure(other) == shape]
    if shared:
        return Check(name="siblings", passed=True, detail=f"Shares its arithmetic structure with {', '.join(shared)}, but the wording differs")
    return Check(name="siblings", passed=True, detail="No family in the inventory has the same structure and wording")


def _novelty(family: QuestionFamily, existing: Sequence[QuestionFamily]) -> Check:
    shape, wording = structure(family), _wording(family)
    close = [other.family_id for other in [*existing, EXAMPLE_FAMILY] if other.family_id != family.family_id and structure(other) == shape
             and fuzz.token_set_ratio(wording, _wording(other)) >= CLOSE_WORDING]
    if close:
        return Check(name="novelty", passed=False, detail=f"Too close to {close[0]}: same structure and similar wording. Change the situation, the quantities and the wording.")
    return Check(name="novelty", passed=True, detail="No existing family or the prompt example combines this structure with similar wording")


def validate(family: QuestionFamily, *, retrieved_ids: Collection[str], existing: Sequence[QuestionFamily]) -> Validation:
    """Run every gate on a family that was built; ``existing`` is the approved inventory."""
    report = family_report(family)
    shown = samples(family, 0, report)
    distinct = report["distinct_answers"]
    checks = [
        Check(name="language", passed=True, detail="The relation, values and both stems follow every rule"),
        citations([ref.chunk_id for ref in family.source_refs], retrieved_ids),
        _instances(report),
        Check(name="answers", passed=True, detail=f"{distinct} different answers occur") if distinct >= MIN_ANSWERS
        else Check(name="answers", passed=False, detail=f"Fewer than {MIN_ANSWERS} different answers occur; widen the parameter ranges."),
        _concealment(shown),
        _siblings(family, existing),
        _novelty(family, existing),
    ]
    return Validation(at=_now(), passed=all(c.passed for c in checks), checks=checks, combinations=report["combinations"], checked=report["checked"],
                      valid=report["valid"], distinct_answers=distinct, samples=shown)


def failed(name: CheckName, messages: Sequence[str], *, also: Sequence[Check] = ()) -> Validation:
    """Evidence for a candidate that never became a family: no counts and no samples."""
    return Validation(at=_now(), passed=False, checks=[*(Check(name=name, passed=False, detail=m) for m in messages), *also],
                      combinations=None, checked=None, valid=None, distinct_answers=None, samples=[])
