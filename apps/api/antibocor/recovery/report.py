"""A plain Markdown record of one incident and its recovery, for people outside the system."""
from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

ASSUMPTION_LABELS = {
    "printing_feasible": "Replacement papers can be printed in time",
    "delivery_feasible": "Papers can be delivered to every affected centre in time",
    "reserve_available": "The reserve is physically available",
    "reserve_separately_protected": "The reserve was stored separately from the breached site",
}
POSITIONS = {"before_sitting": "before the sitting", "during_sitting": "during the sitting", "after_sitting": "after the sitting",
             "undetermined": "undetermined (papers in use have different sittings)"}
UNCERTAINTY = [
    "Operational facts (printing, delivery, reserve availability and separate storage) were confirmed by the operator, not verified by the system.",
    "Papers and candidates outside the recorded exposure are not guaranteed to be unaffected; only what was confirmed is counted.",
    "Related exposure (same family, same structure, same storage site, other items in the evidence) is uncertain and is not counted unless an examiner included it.",
    "A forensic match identifies which content the evidence shows; it does not prove when or how access happened.",
    "This report does not claim that printed copies of compromised papers were recalled or destroyed.",
    "Timings are the recorded upload, analysis and decision times, or values the operator entered.",
]


def _name(names: dict[str, str], item_id: str) -> str:
    return f"{names[item_id]} ({item_id})" if item_id in names else item_id


def _scope(scope: dict | None, names: dict[str, str]) -> str:
    return f"{scope['type'].replace('_', ' ')} {_name(names, scope['id'])}" if scope else "not confirmed"


def incident_report(incident: dict, plans: Sequence[dict], history: Sequence[dict], names: dict[str, str], generated_at: datetime) -> str:
    """``plans`` are the incident's recovery plans, ``history`` the deployment changes they made and ``names`` site and batch names by ID."""
    evidence, timing, impact = incident["evidence"], incident["timing"], incident.get("impact")
    fusion = (incident.get("report") or {}).get("fusion") or {}
    applied = next((p for p in plans if p.get("applied")), None)
    lines = [f"# Incident report {incident['id']}", "", f"Generated {generated_at.isoformat()}.", "", "## Summary", "",
             f"- Status: {incident['status']}",
             f"- Confirmed scope: {_scope(incident.get('scope'), names)}"]
    if incident.get("sitting_status"):
        lines.append(f"- Sitting: {'already sat' if incident['sitting_status'] == 'sat' else 'not yet sat'}")
    if impact:
        lines.append(f"- Affected candidates: {impact['affected_candidate_count']} of {impact['total_candidate_count']}")
    lines.append(f"- Recovery: {applied['kind']} applied {applied['applied_at']}" if applied else "- Recovery: none applied")
    lines += ["", "## Evidence", ""]
    lines += [f"- File: {item['filename']} ({item['mime_type']}, {item['bytes']} bytes), SHA-256 {item['sha256']}" for item in evidence]
    lines += [f"- First seen: {timing['first_seen_at'] or 'unknown'} (timing basis: {timing['basis'].replace('_', ' ')})", f"- Submitted: {timing['submitted_at']}",
              f"- Reported post time: {timing['reported_posted_at'] or 'unknown'}",
              f"- Analysed: {incident.get('analysed_at') or 'not analysed'}", f"- Timing: first seen {POSITIONS[timing['position']]}"]
    lines += ["", "## Forensic finding", ""]
    if fusion.get("lead"):
        lines.append(f"- Lead: {fusion['lead']['type']} {fusion['lead']['id']}")
        lines += [f"- Other lead: {lead['type']} {lead['id']}" for lead in fusion.get("other_leads", [])]
    else:
        lines.append(f"- No lead. {fusion.get('abstention_reason') or 'The evidence has not been analysed.'}")
    lines += ["", "## Confirmed scope", "", f"- {_scope(incident.get('scope'), names)}, confirmed {incident.get('confirmed_at') or 'not yet'}"]
    lines += [f"- Included {item['type']} {item['id']} ({item['reason'].replace('_', ' ')}), {item['at']}" for item in incident.get("included") or []]
    if impact:
        lines += ["", "## Impact", "", "| Batch | Centre | Candidates |", "| --- | --- | ---: |"]
        lines += [f"| {_name(names, c['batch_id'])} | {c['name']} | {c['candidate_count']} |" for c in impact["affected_centres"]]
        lines += ["", f"Affected candidates: {impact['affected_candidate_count']} of {impact['total_candidate_count']}."]
        if impact["compromised_reserve_ids"]:
            lines.append(f"Compromised reserves: {', '.join(impact['compromised_reserve_ids'])}.")
        if impact["related"]:
            lines.append(f"Uncertain related exposure, not counted: {len(impact['related'])} items reaching {impact['related_candidate_count']} more candidates.")
    lines += ["", "## Recovery plans", ""]
    for plan in plans:
        lines.append(f"- {plan['kind']} plan {plan['id']}: {plan['status'].replace('_', ' ')}, created {plan['created_at']}"
                     + (f", applied {plan['applied_at']}" if plan.get("applied") else ", not applied"))
        lines.append(f"  - {plan['reason']}")
        confirmed = plan.get("confirmed_assumptions")
        if confirmed:
            lines += [f"  - Operator confirmed at {confirmed['at']}: {ASSUMPTION_LABELS[name]}" for name in plan["required_assumptions"] if confirmed.get(name)]
    if not plans:
        lines.append("- No recovery plan was made.")
    lines += ["", "## Deployment changes", ""]
    lines += [f"- {_name(names, change['batch_id'])}: {change['from']} → {change['to']}, {change['at']}" for change in history] or ["- No paper assignment changed."]
    lines += ["", "## Assumptions and uncertainty", "", *[f"- {line}" for line in UNCERTAINTY], ""]
    return "\n".join(lines)
