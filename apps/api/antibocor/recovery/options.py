"""Compare activating a reserve, compiling a fresh paper and rescheduling the sitting.

Pure over plan previews; it never decides. Lead times are what the operator
enters, and the recommendation only orders the options it was given.
"""
from __future__ import annotations

from datetime import datetime

REQUIRED: dict[str, list[str]] = {
    "reserve": ["reserve_available", "reserve_separately_protected", "delivery_feasible"],
    "replacement": ["printing_feasible", "delivery_feasible"],
    "resit": ["printing_feasible", "delivery_feasible"],
    "reschedule": ["printing_feasible", "delivery_feasible"],
}
RESERVE_READY = {"reserve_selection_required", "reserve_available"}


def _lead(label: str, hours: float | None) -> dict:
    return {"label": label, "at": None, "hours": hours, "source": "not_entered" if hours is None else "user_entered"}


def _exposure(result: dict, delayed: bool) -> dict:
    count = result["affected_candidate_count"]
    return {"candidates_switched": count, "candidates_delayed": count if delayed else 0, "uncertain_related_candidates": result["related_candidate_count"],
            "reserves_with_uncertain_overlap": len({r for related in result["related"] for r in related["reserve_ids"]}),
            "excluded_family_count": len(result["excluded_family_ids"])}


def _recommend(reserve: bool, replacement: bool, hours: float | None, reserve_lead: float | None, replacement_lead: float | None) -> tuple[str | None, str]:
    if hours is None:
        return None, "The affected papers have different sitting windows, so the time left cannot be computed; plan each sitting separately."
    if hours <= 0:
        if replacement:
            return "reschedule", "The recorded sitting start has passed; only a fresh paper at a new sitting avoids the exposed content."
        return None, "The recorded sitting start has passed and no fresh paper can be compiled; authority intervention is required."
    if reserve and (reserve_lead is None or reserve_lead <= hours):
        if reserve_lead is None:
            return "reserve", "An eligible sealed reserve is held elsewhere; confirm it can reach the centres before the sitting."
        return "reserve", "An eligible sealed reserve can reach the centres within the entered lead time, before the recorded sitting."
    if replacement and replacement_lead is not None:
        if replacement_lead <= hours:
            return "replacement", "A fresh paper can be printed and delivered within the entered lead time, before the recorded sitting."
        return "reschedule", "Printing and delivery take longer than the time left; a later sitting gives the fresh paper time to arrive."
    if replacement:
        return None, "Enter the printing and delivery lead time to compare a fresh compilation with a reschedule."
    return None, "No reserve or fresh compilation avoids the exposure; authority intervention is required."


def compare(reserve: dict, replacement: dict, sitting_starts_at: datetime | None, now: datetime,
            reserve_lead_hours: float | None, replacement_lead_hours: float | None) -> dict:
    """``reserve`` is an unselected reserve plan preview and ``replacement`` a recompilation preview for the same incident."""
    hours = None if sitting_starts_at is None else round((sitting_starts_at - now).total_seconds() / 3600, 1)
    sitting = ([{"label": "Sitting starts", "at": sitting_starts_at.isoformat(), "hours": None, "source": "recorded"},
                {"label": "Time until the sitting", "at": None, "hours": hours, "source": "computed"}] if sitting_starts_at is not None
               else [{"label": "Sitting starts", "at": None, "hours": None, "source": "undetermined"}])
    has_reserve = reserve["status"] in RESERVE_READY
    has_replacement = replacement["status"] == "recompilation_available"
    shortages = replacement.get("shortages") or []
    options = [
        {"kind": "reserve", "available": has_reserve, "disabled_reason": None if has_reserve else reserve["reason"],
         "timings": [*sitting, _lead("Reserve delivery lead time", reserve_lead_hours)], "exposure": _exposure(reserve, False),
         "eligible_reserve_ids": reserve.get("eligible_reserve_ids") or [], "shortages": []},
        {"kind": "replacement", "available": has_replacement, "disabled_reason": None if has_replacement else replacement["reason"],
         "timings": [*sitting, _lead("Printing and delivery lead time", replacement_lead_hours)], "exposure": _exposure(replacement, False),
         "eligible_reserve_ids": [], "shortages": shortages},
        {"kind": "reschedule", "available": has_replacement,
         "disabled_reason": None if has_replacement else "A reschedule needs a fresh paper, and none can be compiled: " + replacement["reason"],
         "timings": [*sitting, _lead("Printing and delivery lead time", replacement_lead_hours),
                     {"label": "New sitting start", "at": None, "hours": None, "source": "not_entered"}],
         "exposure": _exposure(replacement, True), "eligible_reserve_ids": [], "shortages": shortages},
    ]
    recommendation, reason = _recommend(has_reserve, has_replacement, hours, reserve_lead_hours, replacement_lead_hours)
    for option in options:
        option["recommended"] = option["kind"] == recommendation
        option["required_assumptions"] = REQUIRED[option["kind"]]
    return {"sitting_starts_at": None if sitting_starts_at is None else sitting_starts_at.isoformat(), "hours_until_sitting": hours,
            "options": options, "recommendation": recommendation, "recommendation_reason": reason}
