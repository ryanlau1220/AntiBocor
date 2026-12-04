"""Exposure confirmed across every incident, and the reserves it leaves usable.

Only confirmed exposure is counted. Families that share an exposed family's
structure are listed as uncertain siblings and never excluded.
"""
from __future__ import annotations

from collections.abc import Sequence

from antibocor.compiler.service import structure
from antibocor.domain.models import Compilation, QuestionFamily
from antibocor.recovery.service import affected


def cumulative_exposure(view: Compilation, incidents: Sequence[dict], reserves: Sequence[dict], families: Sequence[QuestionFamily], populations: dict[str, int]) -> dict:
    """``incidents`` are the confirmed ones, ``reserves`` the reserve states of the active deployments and ``populations`` candidates per batch."""
    instance_ids, family_ids, batch_ids, compromised = set(), set(), set(), set()
    rows = []
    for incident in incidents:
        exposure, result = incident["exposure"], incident["impact"]
        instance_ids |= set(exposure["instance_ids"])
        family_ids |= set(exposure["family_ids"])
        batch_ids |= set(result["affected_batch_ids"])
        compromised |= set(result["compromised_reserve_ids"])
        rows.append({"incident_id": incident["id"], "status": incident["status"], "scope": incident["scope"], "confirmed_at": incident["confirmed_at"],
                     "instance_count": len(exposure["instance_ids"]), "family_count": len(exposure["family_ids"]),
                     "affected_candidate_count": result["affected_candidate_count"]})
    compromised |= {form.id for form in view.forms if form.is_reserve and affected(form, instance_ids, family_ids)}
    shapes: dict[str, str] = {}
    for family in families:
        if family.family_id in family_ids:
            shapes.setdefault(structure(family), family.family_id)
    siblings = [{"family_id": family.family_id, "sibling_of": shapes[shape]} for family in families
                if family.family_id not in family_ids and family.approval_status == "approved" and (shape := structure(family)) in shapes]
    return {"incidents": rows, "instance_ids": sorted(instance_ids), "family_ids": sorted(family_ids), "affected_batch_ids": sorted(batch_ids),
            "affected_candidate_count": sum(populations.get(batch_id, 0) for batch_id in batch_ids), "compromised_reserve_ids": sorted(compromised),
            "allocated_reserve_ids": sorted(r["form_id"] for r in reserves if r["status"] in {"assigned", "retired"}), "structural_siblings": siblings}
