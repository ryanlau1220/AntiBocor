"""The family library: every approved family with its sources, independence and use, and the capacity left per blueprint objective.

Everything is derived from the stored records on each read, so an approval,
a compiled paper or a confirmed exposure shows here immediately.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from pydantic import Field

from antibocor.compiler.service import siblings, structure
from antibocor.domain.models import BilingualText, Blueprint, ExamForm, QuestionFamily
from antibocor.studio.drafts import Draft
from antibocor.studio.sources import StrictModel

Status = Literal["approved", "in_use", "exposed"]


class FamilyFilters(StrictModel):
    objective_id: str | None = None
    kind: Literal["numeric", "multiple_choice"] | None = None
    status: Status | None = None
    source_id: str | None = None
    version: int | None = Field(default=None, ge=1)
    q: str | None = Field(default=None, max_length=200)


class FamilyEntry(StrictModel):
    family_id: str
    version: int
    versions: list[int]
    kind: Literal["numeric", "multiple_choice"]
    objective_id: str
    status: Status
    source_ids: list[str]
    structure: str
    same_structure_ids: list[str]
    sibling_ids: list[str]
    stem: BilingualText
    origin: Literal["fixture", "studio"]
    draft_id: str | None


class ObjectiveCapacity(StrictModel):
    objective_id: str
    approved: int
    exposed: int
    on_active_papers: int
    usable: int  # independent families neither exposed nor on an active paper
    needed_per_paper: int
    papers_supported: int


class FamilyInventory(StrictModel):
    families: list[FamilyEntry]
    capacity: list[ObjectiveCapacity]


def _matches(entry: FamilyEntry, filters: FamilyFilters) -> bool:
    q = filters.q.casefold() if filters.q else None
    return ((filters.objective_id is None or entry.objective_id == filters.objective_id) and (filters.kind is None or entry.kind == filters.kind)
            and (filters.status is None or entry.status == filters.status) and (filters.source_id is None or filters.source_id in entry.source_ids)
            and (filters.version is None or entry.version == filters.version)
            and (q is None or any(q in text.casefold() for text in (entry.family_id, entry.stem.ms, entry.stem.en))))


def inventory(families: Sequence[QuestionFamily], drafts: Sequence[Draft], active_forms: Sequence[ExamForm], exposed_family_ids: set[str],
              blueprint: Blueprint, filters: FamilyFilters) -> FamilyInventory:
    """Entries for the latest approved version of each family, filtered, and capacity over the whole inventory.

    ``families`` is every stored version; ``drafts`` supplies the draft each studio family was approved from.
    """
    approved = {f.family_id: f for f in sorted((f for f in families if f.approval_status == "approved"), key=lambda f: f.version)}
    latest = sorted(approved.values(), key=lambda f: f.family_id)
    versions: dict[str, list[int]] = {}
    for family in families:
        versions.setdefault(family.family_id, []).append(family.version)
    in_use = {item.family_id for form in active_forms for item in form.instances}
    from_draft = {d.family_id: d.id for d in drafts if d.status == "approved"}
    entries = []
    for family in latest:
        shape = structure(family)
        entries.append(FamilyEntry(
            family_id=family.family_id, version=family.version, versions=sorted(versions[family.family_id]), kind=family.kind, objective_id=family.objective_id,
            status="exposed" if family.family_id in exposed_family_ids else "in_use" if family.family_id in in_use else "approved",
            source_ids=list(dict.fromkeys(ref.document_version_id for ref in family.source_refs)), structure=shape,
            same_structure_ids=[f.family_id for f in latest if f.family_id != family.family_id and structure(f) == shape], sibling_ids=siblings(family, latest),
            stem=family.stem, origin="fixture" if family.family_id.startswith("demo.") else "studio", draft_id=from_draft.get(family.family_id)))
    needed: dict[str, int] = {}
    for _, slot in blueprint.all_slots():
        needed[slot.objective_id] = needed.get(slot.objective_id, 0) + slot.count
    capacity = []
    for objective_id, count in needed.items():
        group = [e for e in entries if e.objective_id == objective_id]
        usable: set[str] = set()
        for entry in group:  # one family per sibling group
            if entry.status == "approved" and not usable.intersection(entry.sibling_ids):
                usable.add(entry.family_id)
        capacity.append(ObjectiveCapacity(objective_id=objective_id, approved=len(group), exposed=sum(e.status == "exposed" for e in group),
                                          on_active_papers=sum(e.status == "in_use" for e in group), usable=len(usable), needed_per_paper=count,
                                          papers_supported=len(usable) // count))
    return FamilyInventory(families=[e for e in entries if _matches(e, filters)], capacity=capacity)
