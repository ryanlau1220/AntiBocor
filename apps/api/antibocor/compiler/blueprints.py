"""What a blueprint asks of each paper: slot specifications, paper checks and inventory shortages."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from antibocor.domain.models import BlueprintContent, CognitiveLevel, ExamForm, QuestionInstance, QuestionKind, StrictModel


@dataclass(frozen=True)
class SlotSpec:
    """One blueprint slot; ``index`` is its position across every section."""
    section_id: str
    index: int
    objective_id: str
    marks: int
    count: int
    kind: QuestionKind | None
    cognitive_level: CognitiveLevel | None

    @property
    def constrained(self) -> bool:
        return self.kind is not None or self.cognitive_level is not None


class BlueprintIssue(StrictModel):
    code: Literal["unknown_objective", "shortage"]
    message: str
    section_id: str | None
    objective_id: str
    marks: int
    kind: QuestionKind | None
    cognitive_level: CognitiveLevel | None
    needed: int | None
    available: int | None


class BlueprintCheck(StrictModel):
    feasible: bool
    total_marks: int
    question_count: int
    papers: int
    issues: list[BlueprintIssue]


def slot_specs(blueprint: BlueprintContent) -> list[SlotSpec]:
    return [SlotSpec(section_id, index, slot.objective_id, slot.marks, slot.count, slot.kind, slot.cognitive_level)
            for index, (section_id, slot) in enumerate(blueprint.all_slots())]


def groups(specs: Sequence[SlotSpec]) -> dict[tuple[str, int], list[SlotSpec]]:
    """Specs by (objective, marks), in order of first appearance."""
    result: dict[tuple[str, int], list[SlotSpec]] = defaultdict(list)
    for spec in specs:
        result[(spec.objective_id, spec.marks)].append(spec)
    return dict(result)


def matches(item: QuestionInstance, spec: SlotSpec) -> bool:
    return ((item.objective_id, item.marks) == (spec.objective_id, spec.marks)
            and spec.kind in (None, item.kind) and spec.cognitive_level in (None, item.cognitive_level))


def assign(items: Sequence[QuestionInstance], specs: Sequence[SlotSpec]) -> list[SlotSpec | None]:
    """The spec each item fills in a maximum assignment of items to the blueprint's question places (Kuhn's matching)."""
    seats = [spec for spec in specs for _ in range(spec.count)]
    owner: list[int | None] = [None] * len(seats)

    def augment(i: int, seen: set[int]) -> bool:
        for s, seat in enumerate(seats):
            if s not in seen and matches(items[i], seat):
                seen.add(s)
                if owner[s] is None or augment(owner[s], seen):
                    owner[s] = i
                    return True
        return False

    for i in range(len(items)):
        augment(i, set())
    filled: list[SlotSpec | None] = [None] * len(items)
    for s, i in enumerate(owner):
        if i is not None:
            filled[i] = seats[s]
    return filled


def arrange(items: Sequence[QuestionInstance], specs: Sequence[SlotSpec]) -> list[QuestionInstance]:
    """Items in section order, then slot order, then family and instance ID."""
    ordered = sorted(items, key=lambda item: (item.family_id, item.id))
    filled = assign(ordered, specs)
    if any(spec is None for spec in filled):
        raise ValueError("The items do not fill the blueprint")
    return [item for _, item in sorted(zip(filled, ordered), key=lambda pair: (pair[0].index, pair[1].family_id, pair[1].id))]


def blueprint_satisfied(form: ExamForm, blueprint: BlueprintContent) -> bool:
    """Every instance validated and unique, the marks add up, and each question fills exactly one place of the blueprint."""
    specs = slot_specs(blueprint)
    ids = [item.id for item in form.instances]
    return (all(item.validation_passed for item in form.instances) and len(set(ids)) == len(ids)
            and form.total_marks == sum(item.marks for item in form.instances) == blueprint.total_marks
            and len(form.instances) == sum(spec.count for spec in specs)
            and None not in assign(form.instances, specs))


def shortages(specs: Sequence[SlotSpec], items: Sequence[QuestionInstance], nforms: int, max_shared_families: int) -> list[dict]:
    """Slots with fewer usable independent families than the papers need.

    Without family sharing every paper needs its own families. Several slots on
    one objective and mark value are also checked together, since one family
    can fill only one of them.
    """
    def needed(count: int) -> int:
        return count * nforms if max_shared_families == 0 else count

    def available(group: Sequence[SlotSpec]) -> int:
        return len({item.family_id for item in items if any(matches(item, spec) for spec in group)})

    result = []
    for (objective, marks), group in groups(specs).items():
        short = [{"section_id": spec.section_id, "objective_id": objective, "marks": marks, "kind": spec.kind, "cognitive_level": spec.cognitive_level,
                  "needed": needed(spec.count), "available": available([spec])} for spec in group]
        short = [s for s in short if s["available"] < s["needed"]]
        if not short and len(group) > 1 and available(group) < needed(sum(spec.count for spec in group)):
            short = [{"section_id": None, "objective_id": objective, "marks": marks, "kind": None, "cognitive_level": None,
                      "needed": needed(sum(spec.count for spec in group)), "available": available(group)}]
        result.extend(short)
    return result


def describe(shortage: dict) -> str:
    qualifiers = ", ".join(q.replace("_", " ") for q in (shortage["kind"], shortage["cognitive_level"]) if q)
    where = f"Section {shortage['section_id']}: " if shortage["section_id"] else ""
    what = f"{shortage['objective_id']}, {shortage['marks']} marks" + (f", {qualifiers}" if qualifiers else "")
    return f"{where}{what}: need {shortage['needed']} independent families, {shortage['available']} usable"
