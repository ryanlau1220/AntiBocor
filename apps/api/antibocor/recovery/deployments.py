"""The authoritative active deployment view and its operational metrics.

Populations come from the issued compilation's batch snapshot. Reach is the
recovery impact of a leak of each paper in use, so activated reserves and
replacements count and superseded papers do not.
"""
from itertools import combinations

from antibocor.recovery.service import impact


def _reach(compilation, form) -> dict:
    result = impact(compilation, "paper", form.id)
    return {"reach_batch_ids": result["affected_batch_ids"], "reach_candidate_count": result["affected_candidate_count"]}


def shared_family_count(forms) -> int:
    """Families shared between each pair of papers, summed over every pair."""
    families = [{item.family_id for item in form.instances} for form in forms]
    return sum(len(a & b) for a, b in combinations(families, 2))
def active_deployments(base, view, deployments: list[dict], sittings: dict, *, version: int, shared=None) -> dict:
    """Each batch's original and active paper, every reserve's state and the reach of each paper in ``view``."""
    by_batch = {d["batch_id"]: d for d in deployments}
    view_forms = {form.id: form for form in view.forms}
    base_reserves = [form for form in base.forms if form.is_reserve]
    reserve_ids = {form.id for form in base_reserves}
    batches = []
    for batch in base.batches:
        deployment = by_batch[batch.id]
        active_id = deployment["active_form_id"]
        source = "original" if active_id == deployment["original_form_id"] else "reserve" if active_id in reserve_ids else "replacement"
        batches.append({
            "batch_id": batch.id, "batch_name": batch.name, "storage_site_id": batch.storage_site_id,
            "centres": [{"centre_id": c.id, "name": c.name, "candidate_count": c.candidate_count} for c in batch.centres],
            "candidate_count": batch.candidate_count, "original_form_id": deployment["original_form_id"], "active_form_id": active_id,
            "active_form_source": source, "active_form_storage_site_id": view_forms[active_id].storage_site_id,
            "sitting": sittings[active_id], "history": deployment["history"],
        })
    assigned = {d["active_form_id"]: d["batch_id"] for d in deployments}
    retired = {form_id: d["batch_id"] for d in deployments for form_id in d["superseded_form_ids"]}
    reserves = [{"form_id": form.id, "storage_site_id": form.storage_site_id,
                 "status": "assigned" if form.id in assigned else "retired" if form.id in retired else "sealed",
                 "batch_id": assigned.get(form.id, retired.get(form.id))} for form in base_reserves]
    population = {batch.id: batch.candidate_count for batch in base.batches}
    reach = [{"form_id": form.id, "batch_ids": [form.batch_id], "candidate_count": population[form.batch_id], **_reach(view, form)}
             for form in view.forms if not form.is_reserve]
    baseline = None
    if shared is not None:
        paper = next(form for form in shared.forms if not form.is_reserve)
        baseline = {"compilation_id": shared.id, "reach_candidate_count": _reach(shared, paper)["reach_candidate_count"],
                    "total_candidate_count": sum(batch.candidate_count for batch in shared.batches)}
    return {
        "compilation_id": base.id, "mode": base.mode, "version": version,
        "total_candidate_count": sum(population.values()),
        "batches": batches, "reserves": reserves, "reach": reach,
        "worst_reach_candidate_count": max((entry["reach_candidate_count"] for entry in reach), default=0),
        "shared_families_between_papers": shared_family_count(view.forms),
        "shared_baseline": baseline,
    }
