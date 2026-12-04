"""Deterministic impact assessment and reserve planning.

The caller owns incident confirmation and transactional application. A plan is
only a preview: re-run it against current records before applying a decision.
"""
from collections import Counter
from collections.abc import Sequence
from typing import Literal

Scope = Literal["instance", "family", "batch", "paper", "storage_site"]
SCOPES = ("instance", "family", "batch", "paper", "storage_site")
REASONS = ("same_evidence", "same_family", "same_structure", "same_storage_site")


def _check(scope_type: str, scope_id: str) -> None:
    if scope_type not in SCOPES:
        raise ValueError("Scope must be instance, family, batch, paper or storage_site")
    if not scope_id:
        raise ValueError("A confirmed scope ID is required")


def _in_scope(form, scope_type: Scope, scope_id: str) -> bool:
    if scope_type == "batch":
        return form.batch_id == scope_id
    if scope_type == "paper":
        return form.id == scope_id
    if scope_type == "storage_site":
        return form.storage_site_id == scope_id
    if scope_type == "instance":
        return any(item.id == scope_id for item in form.instances)
    return any(item.family_id == scope_id for item in form.instances)


def exposure(compilation, scope_type: Scope, scope_id: str) -> tuple[set[str], set[str]]:
    """Instances and families that a confirmed scope makes unusable.

    A batch, paper or storage-site breach exposes every question on the papers held
    there, including the structure of each family, not just the exact numbers.
    """
    _check(scope_type, scope_id)
    if scope_type == "instance":
        return {scope_id}, set()
    if scope_type == "family":
        return set(), {scope_id}
    exposed = [item for form in compilation.forms if _in_scope(form, scope_type, scope_id) for item in form.instances]
    return {item.id for item in exposed}, {item.family_id for item in exposed}


def affected(form, instances: set[str], families: set[str]) -> bool:
    return any(item.id in instances or item.family_id in families for item in form.instances)


def _carries(form, item_type: str, item_id: str) -> bool:
    if item_type == "paper":
        return form.id == item_id
    return any((item.id if item_type == "instance" else item.family_id) == item_id for item in form.instances)


def _related(compilation, scope: tuple[str, str], forms: list, instances: set[str], families: set[str], shown: Sequence[tuple[str, str]]) -> list[tuple[str, str, str, dict]]:
    """Possible further exposure for the examiner to weigh, in priority order: (type, id, reason, related_to).

    Storage sites are those of the papers the confirmed scope itself holds or reaches,
    so an included item never widens the same-site search.
    """
    affected_ids = {form.id for form in forms}
    unaffected = [form for form in compilation.forms if form.id not in affected_ids]
    exposed = [item for form in forms for item in form.instances if item.id in instances or item.family_id in families]
    found = []
    for item_type, item_id in shown:
        covered = (item_id in affected_ids if item_type == "paper" else item_id in families if item_type == "family"
                   else any(item.id == item_id for item in exposed))
        if not covered:
            found.append((item_type, item_id, "same_evidence", {"type": scope[0], "id": scope[1]}))
    twins = {item.family_id: item.id for item in exposed if item.family_id not in families}
    structures = {}
    for item in exposed:
        structures.setdefault(item.structure, item.family_id)
    candidates = [item for form in unaffected for item in form.instances if item.family_id not in families]
    found += [("family", item.family_id, "same_family", {"type": "instance", "id": twins[item.family_id]}) for item in candidates if item.family_id in twins]
    found += [("family", item.family_id, "same_structure", {"type": "family", "id": structures[item.structure]}) for item in candidates if item.structure in structures]
    primary_instances, primary_families = exposure(compilation, *scope)
    sites = {form.storage_site_id for form in compilation.forms if _in_scope(form, *scope) or affected(form, primary_instances, primary_families)}
    found += [("paper", form.id, "same_storage_site", {"type": "storage_site", "id": form.storage_site_id}) for form in unaffected if form.storage_site_id in sites]
    unique = {}
    for entry in found:
        if any(_carries(form, entry[0], entry[1]) for form in compilation.forms):
            unique.setdefault(entry[:2], entry)
    return list(unique.values())


def impact(compilation, scope_type: Scope, scope_id: str, *, also: Sequence[tuple[str, str]] = (), shown: Sequence[tuple[str, str]] = ()) -> dict:
    """Trace every form that holds exposed content and count each centre once.

    ``also`` lists scope additions the examiner included; their exposure is
    unioned with the confirmed scope. ``related`` lists uncertain exposure
    (``shown`` items from the evidence, the same family or structure elsewhere,
    papers at the same storage site). It is never counted as affected.
    """
    scopes = [(scope_type, scope_id), *also]
    instances, families = set(), set()
    for kind, target in scopes:
        more_instances, more_families = exposure(compilation, kind, target)
        instances |= more_instances
        families |= more_families
    held = {form.id for form in compilation.forms if any(_in_scope(form, kind, target) for kind, target in scopes)}
    forms = [form for form in compilation.forms if form.id in held or affected(form, instances, families)]
    batch_ids = sorted({form.batch_id for form in forms if form.batch_id is not None})
    batches = {batch.id: batch for batch in compilation.batches}
    centres = [{"batch_id": batch_id, "centre_id": centre.id, "name": centre.name, "candidate_count": centre.candidate_count} for batch_id in batch_ids for centre in batches[batch_id].centres]
    related, extra = [], set()
    for item_type, item_id, reason, related_to in _related(compilation, (scope_type, scope_id), forms, instances, families, shown):
        carrying = [form for form in compilation.forms if _carries(form, item_type, item_id)]
        new = sorted({form.batch_id for form in carrying if form.batch_id is not None} - set(batch_ids))
        extra.update(new)
        related.append({"type": item_type, "id": item_id, "reason": reason, "related_to": related_to, "form_ids": [form.id for form in carrying],
                        "batch_ids": sorted({form.batch_id for form in carrying if form.batch_id is not None}), "reserve_ids": [form.id for form in carrying if form.is_reserve],
                        "candidate_count": sum(batches[b].candidate_count for b in new)})
    return {
        "scope_type": scope_type,
        "scope_id": scope_id,
        "included": [{"type": kind, "id": target} for kind, target in also],
        "affected_form_ids": [form.id for form in forms],
        "affected_batch_ids": batch_ids,
        "affected_centres": centres,
        "compromised_reserve_ids": [form.id for form in forms if form.is_reserve],
        "affected_candidate_count": sum(centre["candidate_count"] for centre in centres),
        "total_candidate_count": sum(batch.candidate_count for batch in compilation.batches),
        "excluded_instance_ids": sorted(instances),
        "excluded_family_ids": sorted(families),
        "related": related,
        "related_candidate_count": sum(batches[b].candidate_count for b in extra),
        "matched": bool(forms),
    }


def satisfies_blueprint(form, blueprint) -> bool:
    required = Counter()
    for slot in blueprint.slots:
        required[(slot.objective_id, slot.marks)] += slot.count
    actual = Counter((item.objective_id, item.marks) for item in form.instances)
    return (actual == required
            and form.total_marks == sum(item.marks for item in form.instances)
            and len({item.id for item in form.instances}) == len(form.instances)
            and all(item.validation_passed for item in form.instances))


def eligible_reserves(compilation, instances: set[str], families: set[str], *, exclude_sites: Sequence[str] = (), exclude_form_ids: Sequence[str] = ()) -> list:
    """Reserves held elsewhere that share no exposed question or family."""
    return [form for form in compilation.forms if form.is_reserve and form.id not in exclude_form_ids and form.storage_site_id not in exclude_sites
            and satisfies_blueprint(form, compilation.blueprint) and not affected(form, instances, families)]


def plan(compilation, scope_type: Scope, scope_id: str, reserve_ids: Sequence[str] = (), *, unavailable_form_ids: Sequence[str] = (),
         also: Sequence[tuple[str, str]] = (), extra_instances: Sequence[str] = (), extra_families: Sequence[str] = ()) -> dict:
    """Preview activation of the operator's chosen reserves for affected primaries; fail closed otherwise.

    Eligibility only means a reserve shares no exposed content and is held
    elsewhere. Its physical availability and separate protection are
    operator-confirmed assumptions checked when the plan is applied. Each
    reserve is used at most once.
    """
    result = impact(compilation, scope_type, scope_id, also=also)
    if not result["matched"]:
        return {**result, "status": "intervention_required", "reason": "The confirmed scope was not found in this compilation.", "assignments": []}
    instances = set(result["excluded_instance_ids"]) | set(extra_instances)
    families = set(result["excluded_family_ids"]) | set(extra_families)
    sites = [scope_id] if scope_type == "storage_site" else []
    candidates = eligible_reserves(compilation, instances, families, exclude_sites=sites, exclude_form_ids=unavailable_form_ids)
    chosen = set(reserve_ids)
    available = [form for form in candidates if form.id in chosen]
    primaries = [form for form in compilation.forms if form.id in result["affected_form_ids"] and not form.is_reserve]
    base = {**result, "eligible_reserve_ids": [form.id for form in candidates]}
    if not primaries:
        return {**base, "status": "no_primary_affected", "reason": "No primary paper holds the exposed content.", "assignments": []}
    if len(candidates) < len(primaries):
        return {**base, "status": "intervention_required", "reason": "Not enough independent reserves avoid the exposure; authority intervention is required.", "assignments": []}
    if not chosen:
        return {**base, "status": "reserve_selection_required", "reason": "Choose which eligible reserves to activate.", "assignments": []}
    if len(available) < len(primaries):
        return {**base, "status": "reserve_selection_required", "reason": "Choose one eligible reserve for each affected paper.", "assignments": []}
    assignments = [{"batch_id": form.batch_id, "superseded_form_id": form.id, "reserve_form_id": reserve.id} for form, reserve in zip(primaries, available, strict=False)]
    return {**base, "status": "reserve_available", "reason": "Activate the preprinted reserve for the affected centres. Physical availability requires operator confirmation.", "assignments": assignments}
