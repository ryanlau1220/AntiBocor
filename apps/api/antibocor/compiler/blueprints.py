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


class SlotRequirement(StrictModel):
    """The independent families one slot needs across the papers, and how many usable families match it."""
    section_id: str
    objective_id: str
    marks: int
    count: int
    kind: QuestionKind | None
    cognitive_level: CognitiveLevel | None
    needed: int
    available: int


class BlueprintCheck(StrictModel):
    feasible: bool
    total_marks: int
    question_count: int
    papers: int
    issues: list[BlueprintIssue]
    requirements: list[SlotRequirement]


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


def needed_families(count: int, nforms: int, max_shared_families: int) -> int:
    """Independent families a slot needs: one per place on every paper without sharing, one per place with it."""
    return count * nforms if max_shared_families == 0 else count


def requirements(specs: Sequence[SlotSpec], items: Sequence[QuestionInstance], nforms: int, max_shared_families: int) -> list[SlotRequirement]:
    """Each slot on its own, in blueprint order; whether the slots can all be filled together is the job of ``shortages``."""
    return [SlotRequirement(section_id=spec.section_id, objective_id=spec.objective_id, marks=spec.marks, count=spec.count, kind=spec.kind,
                            cognitive_level=spec.cognitive_level, needed=needed_families(spec.count, nforms, max_shared_families),
                            available=len({item.family_id for item in items if matches(item, spec)}))
            for spec in specs]


def shortages(specs: Sequence[SlotSpec], items: Sequence[QuestionInstance], nforms: int, max_shared_families: int) -> list[dict]:
    """Slots with fewer usable independent families than the papers need.

    Without family sharing every paper needs its own families, so a family
    fills at most one question place across all papers; with sharing, at most
    one per paper. Within each (objective, marks) group, families are matched
    to the slots' places. A short slot is reported on its own. Otherwise, when
    the matching leaves a place empty, the slots reachable from it by
    alternating paths are reported together: their matching families are too
    few (Hall's condition). The check is exact without sharing and necessary with it.
    """
    def needed(count: int) -> int:
        return needed_families(count, nforms, max_shared_families)

    def common(values: list):
        return values[0] if len(set(values)) == 1 else None

    result = []
    for group in groups(specs).values():
        # The slots each usable family can fill, from any of its instances.
        fills: dict[str, set[int]] = defaultdict(set)
        for item in items:
            fills[item.family_id].update(j for j, spec in enumerate(group) if matches(item, spec))
        families = [slots for slots in fills.values() if slots]

        def entry(slots: Sequence[int]) -> dict:
            chosen = [group[j] for j in slots]
            return {"section_id": common([s.section_id for s in chosen]), "objective_id": chosen[0].objective_id, "marks": chosen[0].marks,
                    "kind": common([s.kind for s in chosen]), "cognitive_level": common([s.cognitive_level for s in chosen]),
                    "needed": needed(sum(s.count for s in chosen)), "available": sum(1 for f in families if f & set(slots))}

        short = [s for s in (entry([j]) for j in range(len(group))) if s["available"] < s["needed"]]
        if not short:
            # Capacitated bipartite matching of families to slots (augmenting paths).
            holders: list[list[int]] = [[] for _ in group]

            def augment(f: int, seen: set[int]) -> bool:
                for j in families[f]:
                    if j in seen:
                        continue
                    seen.add(j)
                    if len(holders[j]) < needed(group[j].count):
                        holders[j].append(f)
                        return True
                    for n, g in enumerate(holders[j]):
                        if augment(g, seen):
                            holders[j][n] = f
                            return True
                return False

            for f in range(len(families)):
                augment(f, set())
            open_slots = [j for j, spec in enumerate(group) if len(holders[j]) < needed(spec.count)]
            if open_slots:
                reached, frontier = set(), list(open_slots)
                while frontier:
                    j = frontier.pop()
                    if j not in reached:
                        reached.add(j)
                        frontier.extend(k for f, slots in enumerate(families) if j in slots for k, held in enumerate(holders) if f in held)
                short = [entry(sorted(reached))]
        result.extend(short)
    return result


def describe(shortage: dict) -> str:
    qualifiers = ", ".join(q.replace("_", " ") for q in (shortage["kind"], shortage["cognitive_level"]) if q)
    where = f"Section {shortage['section_id']}: " if shortage["section_id"] else ""
    what = f"{shortage['objective_id']}, {shortage['marks']} marks" + (f", {qualifiers}" if qualifiers else "")
    return f"{where}{what}: need {shortage['needed']} independent families, {shortage['available']} usable"
