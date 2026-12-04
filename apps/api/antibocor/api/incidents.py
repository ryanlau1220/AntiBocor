"""Evidence intake, forensic analysis, confirmation and recovery routes."""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import uuid4

from ag_ui.core import RunAgentInput
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import Field

from antibocor.agent_ui.forensics import stream_forensics
from antibocor.api import state
from antibocor.api.common import Strict, forwarded_props, lock, now, persist_artifacts, require
from antibocor.compiler.fixtures import MYT
from antibocor.domain.models import Compilation
from antibocor.forensics import synthetic
from antibocor.forensics.extract import MAX_EVIDENCE_BYTES, open_image
from antibocor.forensics.preprocess import derive
from antibocor.persistence import artifacts, repository
from antibocor.persistence.artifacts import ArtifactError
from antibocor.persistence.db import Session
from antibocor.recovery.recompile import plan_recompilation, snapshot_hash
from antibocor.recovery.service import impact, plan

router = APIRouter(prefix="/api")
EVIDENCE_TYPES = {"text/plain", "application/pdf", "image/png", "image/jpeg"}


class Confirmation(Strict):
    scope: Literal["instance", "family", "batch", "paper", "storage_site"]
    target_id: str = Field(min_length=1, max_length=100)
    sitting_status: Literal["not_yet_sat", "sat"] = "not_yet_sat"


class ScopeItem(Strict):
    type: Literal["instance", "family", "paper"]
    id: str = Field(min_length=1, max_length=100)


class IncludeRequest(Strict):
    items: list[ScopeItem] = Field(min_length=1, max_length=20)


class PlanRequest(Strict):
    independently_protected_reserve_ids: list[str] = Field(default_factory=list, max_length=10)


class ApplyRequest(Strict):
    printing_feasible: bool = False


def _timing(first_seen: datetime, submitted: datetime, sitting) -> dict:
    position = "before_sitting" if first_seen < sitting.starts_at else "during_sitting" if first_seen <= sitting.ends_at else "after_sitting"
    return {"first_seen_at": first_seen.isoformat(), "submitted_at": submitted.isoformat(), "sitting_starts_at": sitting.starts_at.isoformat(),
            "sitting_ends_at": sitting.ends_at.isoformat(), "position": position}


@router.post("/evidence")
async def evidence(file: UploadFile = File(...), first_seen_at: str | None = Form(default=None)):
    data = await file.read(MAX_EVIDENCE_BYTES + 1)
    if not data or len(data) > MAX_EVIDENCE_BYTES:
        raise HTTPException(422, "Evidence must contain 1 byte to 8 MiB")
    if file.content_type not in EVIDENCE_TYPES:
        raise HTTPException(422, "Supported evidence types are text, PDF, PNG and JPEG")
    submitted = now()
    try:
        seen = datetime.fromisoformat(first_seen_at) if first_seen_at else submitted
    except ValueError as exc:
        raise HTTPException(422, "first_seen_at must be an ISO date and time") from exc
    seen = seen.replace(tzinfo=MYT) if seen.tzinfo is None else seen
    if seen > submitted:
        raise HTTPException(422, "Evidence cannot be first seen in the future")
    with lock, Session() as session:
        view = require(state.active_view(session), 409, "Compile papers before investigating evidence")
        incident_id = f"incident-{uuid4().hex[:12]}"
        sha256 = artifacts.write(data)
        incident = {"id": incident_id, "compilation_id": view.id, "view_version": repository.current(session)["version"], "status": "uploaded", "scope": None, "impact": None,
                    "evidence": {"sha256": sha256, "filename": (file.filename or "evidence")[:200], "mime_type": file.content_type, "bytes": len(data)},
                    "timing": _timing(seen, submitted, view.blueprint.sitting), "report": None, "created_at": submitted.isoformat()}
        repository.save_incident(session, incident)
        repository.add_evidence(session, incident_id, sha256, file.content_type, len(data))
        session.commit()
        return incident


def _read(sha256: str, failure: str) -> bytes:
    try:
        return artifacts.read(sha256)
    except ArtifactError as exc:
        raise HTTPException(500, failure) from exc


@router.post("/agents/forensics/run")
def forensics_agent_run(input: RunAgentInput):
    props = forwarded_props(input, {"incident_id"})
    with Session() as session:
        incident = require(repository.incident(session, props.get("incident_id", "")), 404, "Incident not found")
        if incident["status"] not in {"uploaded", "investigating"}:
            raise HTTPException(409, "Confirmed incidents keep their original analysis")
        original = require(repository.evidence(session, incident["id"]), 404, "Evidence not found")
        view = require(state.active_view(session), 409, "Compile papers before investigating evidence")
    data = _read(original["sha256"], "Stored evidence failed its integrity check")

    def save(report):
        with lock, Session() as session:
            latest = repository.incident(session, incident["id"])
            if latest["status"] not in {"uploaded", "investigating"}:
                raise ValueError("Incident changed during analysis")
            repository.save_incident(session, {**latest, "status": "investigating", "report": report, "analysed_view_version": repository.current(session)["version"]})
            session.commit()

    return StreamingResponse(stream_forensics(data, incident["evidence"]["mime_type"], view, input.thread_id, input.run_id, save), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


def _paper_pdf(form_id: str) -> bytes:
    with Session() as session:
        artifact = require(repository.artifact(session, form_id, "paper"), 404, "Form artifact not found")
    return _read(artifact["sha256"], "Stored artifact failed its integrity check")


@router.get("/demo-evidence/{kind}")
def demo_evidence(kind: Literal["page-photo", "cropped-question", "occluded-question", "whatsapp-forward", "threads-two-papers", "retyped-message", "unrelated"]):
    """Synthetic evidence made from the compiled papers, for demonstrating the real OCR path."""
    with Session() as session:
        view = require(state.active_view(session), 409, "Compile papers first")
    data, mime, name = synthetic.demo(kind, view, _paper_pdf)
    return Response(data, media_type=mime, headers={"X-Filename": name, "Cache-Control": "no-store"})


def _stored_original(incident_id: str) -> tuple[dict, bytes]:
    with Session() as session:
        incident = require(repository.incident(session, incident_id), 404, "Evidence not found")
        original = require(repository.evidence(session, incident_id), 404, "Evidence not found")
    return incident, _read(original["sha256"], "Stored evidence failed its integrity check")


@router.get("/incidents/{incident_id}/evidence")
def original_evidence(incident_id: str):
    incident, data = _stored_original(incident_id)
    return Response(data, media_type=incident["evidence"]["mime_type"], headers={"Content-Disposition": f'inline; filename="{incident_id}"', "X-Content-Type-Options": "nosniff"})


@router.get("/incidents/{incident_id}/derived/{pass_name}")
def derived_evidence(incident_id: str, pass_name: str, page: int = 0):
    """Recompute a derived copy from the untouched original using the recorded transform."""
    incident, data = _stored_original(incident_id)
    passes = ((incident.get("report") or {}).get("extraction") or {}).get("passes", [])
    recorded = require(next((p for p in passes if p["name"] == pass_name and p["page"] == page and p["transform"] is not None), None), 404, "No derived copy for that pass")
    if incident["evidence"]["mime_type"] == "application/pdf":
        import pypdfium2 as pdfium
        image = pdfium.PdfDocument(data)[page].render(scale=2).to_pil().convert("RGB")
    else:
        image = open_image(data, incident["evidence"]["mime_type"])
    return Response(synthetic.jpeg(derive(image, recorded["transform"]), 85), media_type="image/jpeg", headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


def _shown(incident: dict) -> list[tuple[str, str]]:
    fusion = (incident.get("report") or {}).get("fusion") or {}
    return [(item["type"], item["id"]) for item in fusion.get("shown", [])]


def _also(incident: dict) -> list[tuple[str, str]]:
    return [(item["type"], item["id"]) for item in incident["included"]]


def _impact(view: Compilation, scope_type: str, scope_id: str, also=(), shown=()) -> dict:
    try:
        result = impact(view, scope_type, scope_id, also=also, shown=shown)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if not result["matched"]:
        raise HTTPException(422, "That scope does not appear on any paper in use")
    return result


@router.post("/incidents/{incident_id}/impact-preview")
def preview_impact(incident_id: str, confirmation: Confirmation):
    with Session() as session:
        incident = require(repository.incident(session, incident_id), 404, "Incident not found")
        return _impact(require(state.active_view(session), 409, "No papers are in use"), confirmation.scope, confirmation.target_id, shown=_shown(incident))


@router.post("/incidents/{incident_id}/confirm")
def confirm(incident_id: str, confirmation: Confirmation):
    with lock, Session() as session:
        incident = require(repository.incident(session, incident_id), 404, "Incident not found")
        scope = {"type": confirmation.scope, "id": confirmation.target_id}
        if incident["scope"]:
            if incident["scope"] == scope and incident["sitting_status"] == confirmation.sitting_status:
                return incident
            raise HTTPException(409, "This incident's scope was already confirmed")
        result = _impact(require(state.active_view(session), 409, "No papers are in use"), confirmation.scope, confirmation.target_id, shown=_shown(incident))
        at = now().isoformat()
        incident = {**incident, "status": "confirmed", "scope": scope, "sitting_status": confirmation.sitting_status, "impact": result, "confirmed_at": at, "included": [],
                    "decisions": [{"at": at, "action": "confirmed", "scope": scope, "sitting_status": confirmation.sitting_status}],
                    "exposure": {"instance_ids": result["excluded_instance_ids"], "family_ids": result["excluded_family_ids"]}}
        repository.save_incident(session, incident)
        session.commit()
        return incident


@router.post("/incidents/{incident_id}/include")
def include(incident_id: str, request: IncludeRequest):
    """Add uncertain related exposure to the confirmed scope; plans made before become stale."""
    with lock, Session() as session:
        incident = _open_incident(session, incident_id)
        view = require(state.active_view(session), 409, "No papers are in use")
        scope, shown = incident["scope"], _shown(incident)
        related = {(r["type"], r["id"]): r for r in _impact(view, scope["type"], scope["id"], _also(incident), shown)["related"]}
        done = set(_also(incident))
        wanted = list(dict.fromkeys((item.type, item.id) for item in request.items if (item.type, item.id) not in done))
        missing = [f"{kind} {target}" for kind, target in wanted if (kind, target) not in related]
        if missing:
            raise HTTPException(422, f"Not an uncertain related exposure of this incident: {', '.join(missing)}")
        if not wanted:
            return incident
        at = now().isoformat()
        added = [{"type": kind, "id": target, "reason": related[(kind, target)]["reason"], "at": at} for kind, target in wanted]
        incident = {**incident, "included": incident["included"] + added}
        result = _impact(view, scope["type"], scope["id"], _also(incident), shown)
        incident = {**incident, "status": "confirmed", "impact": result,
                    "exposure": {"instance_ids": result["excluded_instance_ids"], "family_ids": result["excluded_family_ids"]},
                    "decisions": incident["decisions"] + [{"at": at, "action": "included", "items": added}]}
        repository.save_incident(session, incident)
        session.commit()
        return incident


def _open_incident(session, incident_id: str) -> dict:
    incident = require(repository.incident(session, incident_id), 404, "Incident not found")
    if not incident["scope"]:
        raise HTTPException(409, "Confirm the scope before planning recovery")
    if incident["status"] == "resolved":
        raise HTTPException(409, "This incident is already resolved")
    return incident


def _reserve_plan(session, incident: dict, protected: list[str]) -> dict:
    view = state.active_view(session)
    if incident["sitting_status"] == "sat":
        result = impact(view, incident["scope"]["type"], incident["scope"]["id"], also=_also(incident))
        return {**result, "status": "resit_scope", "assignments": [], "eligible_reserve_ids": [],
                "reason": "This paper has already been sat. A reserve cannot undo exposure; the affected centres define the recommended resit scope for the authority to decide."}
    instances, families = repository.exposure(session, state.OPEN_STATUSES, exclude=incident["id"])
    return plan(view, incident["scope"]["type"], incident["scope"]["id"], protected, also=_also(incident), extra_instances=instances, extra_families=families)


@router.post("/incidents/{incident_id}/plan")
def make_plan(incident_id: str, request: PlanRequest):
    with lock, Session() as session:
        incident = _open_incident(session, incident_id)
        result = _reserve_plan(session, incident, request.independently_protected_reserve_ids)
        plan_id = f"plan-{uuid4().hex[:12]}"
        saved = {"id": plan_id, "incident_id": incident_id, "kind": "reserve", **result, "protected_reserve_ids": request.independently_protected_reserve_ids,
                 "included": incident["included"], "view_version": repository.current(session)["version"], "applied": False, "created_at": now().isoformat()}
        repository.save_plan(session, saved)
        repository.save_incident(session, {**incident, "status": "planned"})
        session.commit()
        return saved


@router.post("/incidents/{incident_id}/recompile")
def recompile_plan(incident_id: str):
    with lock, Session() as session:
        incident = _open_incident(session, incident_id)
        view = state.active_view(session)
        request = state.compile_inputs(session, view)
        result = plan_recompilation(view, incident["scope"]["type"], incident["scope"]["id"], request, also=_also(incident))
        plan_id = f"plan-{uuid4().hex[:12]}"
        saved = {"id": plan_id, "incident_id": incident_id, "kind": "resit" if incident["sitting_status"] == "sat" else "replacement", **result,
                 "included": incident["included"], "view_version": repository.current(session)["version"], "applied": False, "created_at": now().isoformat()}
        repository.save_plan(session, saved)
        repository.save_incident(session, {**incident, "status": "planned"})
        session.commit()
        return saved


def _assign(session, compilation_id: str, assignments: list[dict], key: str, plan_id: str) -> None:
    for assignment in assignments:
        deployment = repository.deployment(session, compilation_id, assignment["batch_id"])
        if not deployment or deployment["active_form_id"] != assignment["superseded_form_id"]:
            raise HTTPException(409, "A batch assignment changed; create a new plan")
        repository.reassign(session, compilation_id, assignment["batch_id"], assignment[key], plan_id, now())


@router.post("/recovery-plans/{plan_id}/apply")
def apply_plan(plan_id: str, request: ApplyRequest = ApplyRequest()):
    with lock, Session() as session:
        saved = require(repository.plan(session, plan_id), 404, "Plan not found")
        if saved["applied"]:
            return saved
        incident = _open_incident(session, saved["incident_id"])
        if saved["included"] != incident["included"]:
            raise HTTPException(409, "The confirmed scope changed; create a new plan")
        current = repository.current(session)
        if current["version"] != saved["view_version"]:
            raise HTTPException(409, "Papers in use changed after this plan was made; create a new plan")
        if saved["kind"] == "reserve":
            if saved["status"] != "reserve_available":
                raise HTTPException(409, "This plan has no reserve to activate")
            fresh = _reserve_plan(session, incident, saved["protected_reserve_ids"])
            if fresh["status"] != "reserve_available" or fresh["assignments"] != saved["assignments"]:
                raise HTTPException(409, "The plan is no longer valid; review it again")
            _assign(session, current["compilation_id"], saved["assignments"], "reserve_form_id", plan_id)
        else:
            if not request.printing_feasible:
                raise HTTPException(422, "Confirm that printing and delivery are feasible before applying")
            if saved["status"] != "recompilation_available":
                raise HTTPException(409, "This plan has no valid replacement")
            view = state.active_view(session)
            if snapshot_hash(view, state.compile_inputs(session, view), incident["scope"]["type"], incident["scope"]["id"], _also(incident)) != saved["snapshot_hash"]:
                raise HTTPException(409, "Inventory or confirmed exposure changed; create a new plan")
            replacement = Compilation.model_validate(saved["replacement_compilation"])
            repository.add_compilation(session, replacement, base_compilation_id=current["compilation_id"],
                                       supersedes={a["replacement_form_id"]: a["superseded_form_id"] for a in saved["assignments"]})
            persist_artifacts(session, replacement)
            _assign(session, current["compilation_id"], saved["assignments"], "replacement_form_id", plan_id)
        repository.bump_version(session)
        saved = {**saved, "applied": True, "applied_at": now().isoformat()}
        repository.save_plan(session, saved)
        repository.save_incident(session, {**incident, "status": "resolved", "resolved_by": plan_id})
        session.commit()
        return saved
