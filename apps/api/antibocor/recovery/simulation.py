"""Read-only simulations over the same impact and reserve rules as recovery."""
from __future__ import annotations

from collections.abc import Sequence

from antibocor.domain.models import Compilation, Sitting
from antibocor.recovery.service import eligible_reserves, impact

MAX_SITE_ANALYSIS = 30


def assess(view: Compilation, scopes: Sequence[tuple[str, str]], existing_instances: set[str], existing_families: set[str],
           sittings: dict[str, Sitting] | None = None) -> dict:
    """Union hypothetical scopes; existing exclusions apply to reserve eligibility only.

    Candidate counts come from the recovery impact service, with related exposure
    kept separate. Reserve availability and delivery remain operator assumptions.
    """
    for kind, target in scopes:
        if not impact(view, kind, target)["matched"]:
            raise ValueError(f"{kind} {target} does not occur on a paper in use")
    result = impact(view, *scopes[0], also=scopes[1:])
    excluded_sites = [target for kind, target in scopes if kind == "storage_site"]
    primary = [f for f in view.forms if not f.is_reserve and f.id in result["affected_form_ids"]]
    windows = {sittings[f.id].model_dump_json() for f in primary} if sittings else set()
    unavailable = [f.id for f in view.forms if f.is_reserve and sittings and any(sittings[f.id].model_dump_json() != w for w in windows)]
    reserves = eligible_reserves(view, set(result["excluded_instance_ids"]) | existing_instances, set(result["excluded_family_ids"]) | existing_families,
                                 exclude_sites=excluded_sites, exclude_form_ids=unavailable)
    return {"affected_form_ids": result["affected_form_ids"], "affected_batch_ids": result["affected_batch_ids"],
            "affected_candidate_count": result["affected_candidate_count"], "total_candidate_count": result["total_candidate_count"],
            "outside_recorded_exposure": result["total_candidate_count"] - result["affected_candidate_count"],
            "uncertain_related_candidate_count": result["related_candidate_count"], "excluded_family_ids": result["excluded_family_ids"],
            "excluded_instance_ids": result["excluded_instance_ids"], "compromised_reserve_ids": result["compromised_reserve_ids"],
            "eligible_reserve_ids": [f.id for f in reserves], "required_reserves": len(primary),
            "reserve_capacity_sufficient": len(reserves) >= len(primary) if primary else None}


def recommend(result: dict, replacement: dict | None, max_shared_families: int) -> list[dict]:
    """Plain suggestions from one simulation. They are never applied: reserves, inventory and overlap policy change only by an examiner's edit."""
    tips = []
    missing = result["required_reserves"] - len(result["eligible_reserve_ids"])
    if result["reserve_capacity_sufficient"] is False:
        tips.append({"kind": "reserves", "amount": missing, "text": f"{result['required_reserves']} papers need replacing but only {len(result['eligible_reserve_ids'])} reserves stay eligible. "
                                                                    f"Seal at least {missing} more, in a store outside this scope."})
    if result["compromised_reserve_ids"]:
        tips.append({"kind": "reserves", "amount": len(result["compromised_reserve_ids"]), "text": f"{len(result['compromised_reserve_ids'])} sealed reserves hold exposed content and cannot be used."})
    for shortage in (replacement or {}).get("shortages", []):
        gap = max(1, shortage["needed"] - shortage["available"])
        tips.append({"kind": "inventory", "amount": gap, "text": f"Author {gap} more independent families for {shortage['objective_id']} ({shortage['marks']} marks) before replacements can be compiled."})
    if max_shared_families and len(result["affected_batch_ids"]) > 1:
        tips.append({"kind": "overlap", "amount": max_shared_families, "text": f"This scope reaches {len(result['affected_batch_ids'])} batches while papers may share {max_shared_families} "
                                                                                 "famil" + ("y" if max_shared_families == 1 else "ies") + ". Reducing sharing can limit exposure from a single family; it cannot contain a leak involving multiple papers."})
    return tips
