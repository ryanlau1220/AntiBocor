"""Evidence intake, forensic analysis, confirmation and recovery routes."""
from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import uuid4

from ag_ui.core import RunAgentInput
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import AwareDatetime, Field, model_validator
from sqlalchemy import select

from antibocor.agent_ui.forensics import StaleForensicAnalysis, stream_forensics
from antibocor.api import state
from antibocor.api.common import Strict, active_scenario, forwarded_props, lock, now, persist_artifacts, require
from antibocor.api.contracts import CumulativeExposure, Impact, Incident, Plan, RecoveryOptions
from antibocor.compiler.pdf import render_pdf
from antibocor.domain.models import MYT, Compilation, Sitting
from antibocor.forensics import synthetic
from antibocor.forensics.extract import MAX_EVIDENCE_BYTES, open_image, render_pdf_page
from antibocor.forensics.history import capture_history
from antibocor.forensics.preprocess import derive
from antibocor.persistence import artifacts, repository, schema
from antibocor.persistence.artifacts import ArtifactError
from antibocor.persistence.db import Session
from antibocor.recovery.cumulative import cumulative_exposure
from antibocor.recovery.options import REQUIRED, compare
from antibocor.recovery.preview import assignment_preview
from antibocor.recovery.recompile import plan_recompilation, snapshot_hash
from antibocor.recovery.report import incident_report
from antibocor.recovery.service import impact, plan

router = APIRouter(prefix="/api")
EVIDENCE_TYPES = {"text/plain", "application/pdf", "image/png", "image/jpeg"}


def _current_locked(session, scenario_id: str) -> dict | None:
    """Serialize a version check against deployment updates in other processes."""
    table = schema.ScenarioState
    current = session.execute(select(table).where(table.scenario_id == scenario_id).with_for_update()).scalar_one_or_none()
    return {"compilation_id": current.compilation_id, "version": current.version} if current else None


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
    reserve_ids: list[str] = Field(default_factory=list, max_length=10)


class OperationalAssumptions(Strict):
    """Facts only the operator can establish; the software never infers them, not even from a successful compile."""
    printing_feasible: bool = False
    delivery_feasible: bool = False
    reserve_available: bool = False
    reserve_separately_protected: bool = False


class ApplyRequest(Strict):
    assumptions: OperationalAssumptions


class ResitSitting(Strict):
    paper_code: str = Field(min_length=1, max_length=40)
    starts_at: AwareDatetime
    ends_at: AwareDatetime

    @model_validator(mode="after")
    def ordered(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("The resit must end after it starts")
        return self


class RecompileRequest(Strict):
    sitting: ResitSitting | None = None


class OptionsRequest(Strict):
    reserve_lead_hours: float | None = Field(default=None, ge=0, le=720)
    replacement_lead_hours: float | None = Field(default=None, ge=0, le=720)


def _timing(first_seen: datetime, submitted: datetime, sitting) -> dict:
    position = "before_sitting" if first_seen < sitting.starts_at else "during_sitting" if first_seen <= sitting.ends_at else "after_sitting"
    return {"first_seen_at": first_seen.isoformat(), "submitted_at": submitted.isoformat(), "sitting_starts_at": sitting.starts_at.isoformat(),
            "sitting_ends_at": sitting.ends_at.isoformat(), "position": position}


@router.post("/evidence", response_model=Incident, response_model_exclude_unset=True)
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
        scenario_id = active_scenario(session)
        view = require(state.active_view(session, scenario_id), 409, "Compile papers before investigating evidence")
        incident_id = f"incident-{uuid4().hex[:12]}"
        sha256 = artifacts.write(data)
        sittings = list(state.active_sittings(session, scenario_id).values())
        windows = {(sitting.starts_at, sitting.ends_at) for sitting in sittings}
        timing = _timing(seen, submitted, sittings[0]) if len(windows) == 1 else {
            "first_seen_at": seen.isoformat(), "submitted_at": submitted.isoformat(),
            "sitting_starts_at": None, "sitting_ends_at": None, "position": "undetermined",
        }
        incident = {"id": incident_id, "compilation_id": view.id, "view_version": repository.current(session, scenario_id)["version"], "status": "uploaded", "scope": None, "impact": None,
                    "evidence": {"sha256": sha256, "filename": (file.filename or "evidence")[:200], "mime_type": file.content_type, "bytes": len(data)},
                    "timing": timing, "report": None, "created_at": submitted.isoformat()}
        repository.save_incident(session, scenario_id, incident)
        repository.add_evidence(session, scenario_id, incident_id, sha256, file.content_type, len(data))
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
    with lock, Session() as session:
        scenario_id = active_scenario(session)
        incident = require(repository.incident(session, scenario_id, props.get("incident_id", "")), 404, "Incident not found")
        if incident["status"] not in {"uploaded", "investigating"}:
            raise HTTPException(409, "Confirmed incidents keep their original analysis")
        original = require(repository.evidence(session, scenario_id, incident["id"]), 404, "Evidence not found")
        captured = require(_current_locked(session, scenario_id), 409, "Compile papers before investigating evidence")
        view = require(state.active_view(session, scenario_id), 409, "Compile papers before investigating evidence")
        if captured["compilation_id"] != incident["compilation_id"]:
            raise HTTPException(409, "Papers changed since upload; submit the evidence again")
        history = capture_history(session, scenario_id, view)
    data = _read(original["sha256"], "Stored evidence failed its integrity check")

    def save(report):
        with lock, Session() as session:
            latest = repository.incident(session, scenario_id, incident["id"])
            current = _current_locked(session, scenario_id)
            if latest is None or latest["status"] not in {"uploaded", "investigating"}:
                raise StaleForensicAnalysis("Incident changed during analysis")
            if current is None or (current["compilation_id"], current["version"]) != (captured["compilation_id"], captured["version"]):
                raise StaleForensicAnalysis("Papers changed during analysis; run the investigation again")
            repository.save_incident(session, scenario_id, {**latest, "status": "investigating", "report": report, "analysed_view_version": captured["version"],
                                                              "analysed_at": now().isoformat()})
            session.commit()

    return StreamingResponse(stream_forensics(data, incident["evidence"]["mime_type"], view, input.thread_id, input.run_id, save, history=history), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


def _paper_pdf(scenario_id: str, form_id: str) -> bytes:
    with Session() as session:
        artifact = require(repository.artifact(session, scenario_id, form_id, "paper"), 404, "Form artifact not found")
    return _read(artifact["sha256"], "Stored artifact failed its integrity check")


@router.get("/demo-evidence/{kind}")
def demo_evidence(kind: Literal["page-photo", "cropped-question", "occluded-question", "whatsapp-forward", "threads-two-papers", "retyped-message", "unrelated"]):
    """Synthetic evidence made from the compiled papers, for demonstrating the real OCR path."""
    with Session() as session:
        scenario_id = active_scenario(session)
        view = require(state.active_view(session, scenario_id), 409, "Compile papers first")
    data, mime, name = synthetic.demo(kind, view, lambda form_id: _paper_pdf(scenario_id, form_id))
    return Response(data, media_type=mime, headers={"X-Filename": name, "Cache-Control": "no-store"})


def _stored_original(incident_id: str) -> tuple[dict, bytes]:
    with Session() as session:
        scenario_id = active_scenario(session)
        incident = require(repository.incident(session, scenario_id, incident_id), 404, "Evidence not found")
        original = require(repository.evidence(session, scenario_id, incident_id), 404, "Evidence not found")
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
        pdf = pdfium.PdfDocument(data)
        try:
            image = render_pdf_page(pdf[page])
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        finally:
            pdf.close()
    else:
        image = open_image(data, incident["evidence"]["mime_type"])
    return Response(synthetic.jpeg(derive(image, recorded["transform"]), 85), media_type="image/jpeg", headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


@router.get("/incidents/{incident_id}/report")
def report(incident_id: str):
    with Session() as session:
        scenario_id = active_scenario(session)
        incident = require(repository.incident(session, scenario_id, incident_id), 404, "Incident not found")
        plans = [p for p in repository.plans(session, scenario_id) if p["incident_id"] == incident_id]
        ids = {p["id"] for p in plans}
        history = [{**change, "batch_id": d["batch_id"]} for d in repository.deployments(session, scenario_id, incident["compilation_id"])
                   for change in d["history"] if change["plan_id"] in ids]
        sites, batches = repository.network(session, scenario_id)
    names = {item.id: item.name for item in [*sites, *batches]}
    return Response(incident_report(incident, plans, history, names, now()), media_type="text/markdown; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{incident_id}-report.md"', "Cache-Control": "no-store"})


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


def _require_current_analysis(session, scenario_id: str, incident: dict) -> None:
    current = require(_current_locked(session, scenario_id), 409, "No papers are in use")
    version = incident.get("analysed_view_version", incident["view_version"])
    if current["compilation_id"] != incident["compilation_id"] or current["version"] != version:
        raise HTTPException(409, "Papers changed since this evidence was analyzed; investigate it again")


@router.post("/incidents/{incident_id}/impact-preview", response_model=Impact, response_model_exclude_unset=True)
def preview_impact(incident_id: str, confirmation: Confirmation):
    with Session() as session:
        scenario_id = active_scenario(session)
        incident = require(repository.incident(session, scenario_id, incident_id), 404, "Incident not found")
        _require_current_analysis(session, scenario_id, incident)
        return _impact(require(state.active_view(session, scenario_id), 409, "No papers are in use"), confirmation.scope, confirmation.target_id, shown=_shown(incident))


@router.post("/incidents/{incident_id}/confirm", response_model=Incident, response_model_exclude_unset=True)
def confirm(incident_id: str, confirmation: Confirmation):
    with lock, Session() as session:
        scenario_id = active_scenario(session)
        incident = require(repository.incident(session, scenario_id, incident_id), 404, "Incident not found")
        scope = {"type": confirmation.scope, "id": confirmation.target_id}
        if incident["scope"]:
            if incident["scope"] == scope and incident["sitting_status"] == confirmation.sitting_status:
                return incident
            raise HTTPException(409, "This incident's scope was already confirmed")
        _require_current_analysis(session, scenario_id, incident)
        result = _impact(require(state.active_view(session, scenario_id), 409, "No papers are in use"), confirmation.scope, confirmation.target_id, shown=_shown(incident))
        at = now().isoformat()
        incident = {**incident, "status": "confirmed", "scope": scope, "sitting_status": confirmation.sitting_status, "impact": result, "confirmed_at": at, "included": [],
                    "decisions": [{"at": at, "action": "confirmed", "scope": scope, "sitting_status": confirmation.sitting_status}],
                    "exposure": {"instance_ids": result["excluded_instance_ids"], "family_ids": result["excluded_family_ids"]}}
        repository.save_incident(session, scenario_id, incident)
        session.commit()
        return incident


@router.post("/incidents/{incident_id}/include", response_model=Incident, response_model_exclude_unset=True)
def include(incident_id: str, request: IncludeRequest):
    """Add uncertain related exposure to the confirmed scope; plans made before become stale."""
    with lock, Session() as session:
        scenario_id = active_scenario(session)
        incident = _open_incident(session, scenario_id, incident_id)
        view = require(state.active_view(session, scenario_id), 409, "No papers are in use")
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
        repository.save_incident(session, scenario_id, incident)
        session.commit()
        return incident


@router.get("/recovery/exposure", response_model=CumulativeExposure)
def recovery_exposure():
    """Exposure confirmed by every incident so far and the reserves it compromises or already used."""
    with Session() as session:
        scenario_id = active_scenario(session)
        view = require(state.active_view(session, scenario_id), 409, "No papers are in use")
        incidents = [i for i in repository.incidents(session, scenario_id) if i["status"] in state.OPEN_STATUSES]
        return cumulative_exposure(view, incidents, state.active_deployments(session, scenario_id)["reserves"], repository.latest_families(session, scenario_id),
                                   {batch.id: batch.candidate_count for batch in view.batches})


def _open_incident(session, scenario_id: str, incident_id: str) -> dict:
    incident = require(repository.incident(session, scenario_id, incident_id), 404, "Incident not found")
    if not incident["scope"]:
        raise HTTPException(409, "Confirm the scope before planning recovery")
    if incident["status"] == "resolved":
        raise HTTPException(409, "This incident is already resolved")
    return incident


def _reserve_plan(session, scenario_id: str, incident: dict, reserve_ids: list[str]) -> dict:
    view = state.active_view(session, scenario_id)
    if incident["sitting_status"] == "sat":
        result = impact(view, incident["scope"]["type"], incident["scope"]["id"], also=_also(incident))
        return {**result, "status": "resit_scope", "assignments": [], "eligible_reserve_ids": [],
                "reason": "This paper has already been sat. A reserve cannot undo exposure; the affected centres define the recommended resit scope for the authority to decide."}
    instances, families = repository.exposure(session, scenario_id, state.OPEN_STATUSES, exclude=incident["id"])
    result = impact(view, incident["scope"]["type"], incident["scope"]["id"], also=_also(incident))
    sittings = state.active_sittings(session, scenario_id)
    affected = [form for form in view.forms if form.id in result["affected_form_ids"] and not form.is_reserve]
    affected_windows = {sittings[form.id].model_dump_json() for form in affected}
    unavailable = [form.id for form in view.forms if form.is_reserve and any(sittings[form.id].model_dump_json() != window for window in affected_windows)]
    return plan(view, incident["scope"]["type"], incident["scope"]["id"], reserve_ids, also=_also(incident), unavailable_form_ids=unavailable, extra_instances=instances, extra_families=families)


@router.post("/incidents/{incident_id}/plan", response_model=Plan, response_model_exclude_unset=True)
def make_plan(incident_id: str, request: PlanRequest):
    with lock, Session() as session:
        scenario_id = active_scenario(session)
        incident = _open_incident(session, scenario_id, incident_id)
        result = _reserve_plan(session, scenario_id, incident, request.reserve_ids)
        if result["status"] == "reserve_available":
            result["preview"] = assignment_preview(state.active_view(session, scenario_id), result["assignments"], None,
                                                   result["excluded_instance_ids"], result["excluded_family_ids"])
        plan_id = f"plan-{uuid4().hex[:12]}"
        saved = {"id": plan_id, "incident_id": incident_id, "kind": "reserve", **result, "reserve_ids": request.reserve_ids, "required_assumptions": REQUIRED["reserve"],
                 "included": incident["included"], "view_version": repository.current(session, scenario_id)["version"], "applied": False, "created_at": now().isoformat()}
        repository.save_plan(session, scenario_id, saved)
        repository.save_incident(session, scenario_id, {**incident, "status": "planned"})
        session.commit()
        return saved


@router.post("/incidents/{incident_id}/options", response_model=RecoveryOptions)
def recovery_options(incident_id: str, request: OptionsRequest):
    """Reserve, fresh compilation and reschedule side by side; nothing is saved."""
    with Session() as session:
        scenario_id = active_scenario(session)
        incident = _open_incident(session, scenario_id, incident_id)
        if incident["sitting_status"] == "sat":
            raise HTTPException(409, "This paper has already been sat; plan a resit instead")
        view = require(state.active_view(session, scenario_id), 409, "No papers are in use")
        reserve = _reserve_plan(session, scenario_id, incident, [])
        replacement = plan_recompilation(view, incident["scope"]["type"], incident["scope"]["id"], state.compile_inputs(session, scenario_id, view), also=_also(incident))
        sittings = state.active_sittings(session, scenario_id)
        windows = {sittings[form.id].model_dump_json(): sittings[form.id] for form in view.forms if form.id in replacement["affected_form_ids"] and not form.is_reserve}
        sitting = next(iter(windows.values())) if len(windows) == 1 else view.blueprint.sitting if not windows else None
    return compare(reserve, replacement, sitting.starts_at if sitting else None, now(), request.reserve_lead_hours, request.replacement_lead_hours)


@router.post("/incidents/{incident_id}/recompile", response_model=Plan, response_model_exclude_unset=True)
def recompile_plan(incident_id: str, options: RecompileRequest = RecompileRequest()):
    with lock, Session() as session:
        scenario_id = active_scenario(session)
        incident = _open_incident(session, scenario_id, incident_id)
        view = state.active_view(session, scenario_id)
        is_resit = incident["sitting_status"] == "sat"
        if is_resit and options.sitting is None:
            raise HTTPException(422, "Provide the resit paper code, start and end with time zone")
        affected = _impact(view, incident["scope"]["type"], incident["scope"]["id"], _also(incident))
        sittings = state.active_sittings(session, scenario_id)
        affected_sittings = [sittings[form.id] for form in view.forms if form.id in affected["affected_form_ids"] and not form.is_reserve]
        if is_resit:
            if affected_sittings and options.sitting.starts_at <= max(sitting.ends_at for sitting in affected_sittings):
                raise HTTPException(422, "The resit must start after every affected sitting ends")
            target_sitting = Sitting.model_validate(options.sitting.model_dump())
        elif options.sitting is not None:
            start = options.sitting.starts_at
            if start <= now() or (affected_sittings and start <= max(sitting.starts_at for sitting in affected_sittings)):
                raise HTTPException(422, "A rescheduled sitting must start after the original start and in the future")
            target_sitting = Sitting.model_validate(options.sitting.model_dump())
        else:
            if len({sitting.model_dump_json() for sitting in affected_sittings}) > 1:
                raise HTTPException(409, "Affected papers have different sittings; plan each sitting separately")
            target_sitting = affected_sittings[0] if affected_sittings else view.blueprint.sitting
        request = state.compile_inputs(session, scenario_id, view)
        result = plan_recompilation(view, incident["scope"]["type"], incident["scope"]["id"], request, also=_also(incident))
        if result.get("replacement_compilation"):
            replacement = Compilation.model_validate(result["replacement_compilation"])
            blueprint = replacement.blueprint.model_copy(update={"sitting": target_sitting})
            result["replacement_compilation"] = replacement.model_copy(update={"blueprint": blueprint}).model_dump(mode="json")
            result["preview"] = assignment_preview(view, result["assignments"], replacement, result["excluded_instance_ids"], result["excluded_family_ids"])
        plan_id, kind = f"plan-{uuid4().hex[:12]}", "resit" if is_resit else "reschedule" if options.sitting else "replacement"
        saved = {"id": plan_id, "incident_id": incident_id, "kind": kind, **result, "required_assumptions": REQUIRED[kind],
                 "included": incident["included"], "view_version": repository.current(session, scenario_id)["version"], "applied": False, "created_at": now().isoformat()}
        repository.save_plan(session, scenario_id, saved)
        repository.save_incident(session, scenario_id, {**incident, "status": "planned"})
        session.commit()
        return saved


@router.get("/recovery-plans/{plan_id}/forms/{form_id}/{kind}")
def plan_form_pdf(plan_id: str, form_id: str, kind: Literal["paper", "marking-scheme"]):
    """Typeset a replacement paper from an unapplied plan for review; nothing is stored."""
    with Session() as session:
        saved = require(repository.plan(session, active_scenario(session), plan_id), 404, "Plan not found")
    compilation = require(saved.get("replacement_compilation"), 404, "This plan has no replacement paper")
    replacement = Compilation.model_validate(compilation)
    require(any(form.id == form_id for form in replacement.forms), 404, "That paper is not in this plan")
    return Response(render_pdf(replacement, form_id, marking=kind == "marking-scheme"), media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{form_id}-{kind}-preview.pdf"', "Cache-Control": "no-store"})


def _assign(session, scenario_id: str, compilation_id: str, assignments: list[dict], key: str, plan_id: str) -> None:
    for assignment in assignments:
        deployment = repository.deployment(session, scenario_id, compilation_id, assignment["batch_id"])
        if not deployment or deployment["active_form_id"] != assignment["superseded_form_id"]:
            raise HTTPException(409, "A batch assignment changed; create a new plan")
        repository.reassign(session, scenario_id, compilation_id, assignment["batch_id"], assignment[key], plan_id, now())


@router.post("/recovery-plans/{plan_id}/apply", response_model=Plan, response_model_exclude_unset=True)
def apply_plan(plan_id: str, request: ApplyRequest):
    with lock, Session() as session:
        scenario_id = active_scenario(session)
        saved = require(repository.plan(session, scenario_id, plan_id), 404, "Plan not found")
        if saved["applied"]:
            return saved
        assumptions = request.assumptions.model_dump()
        missing = [name for name in saved["required_assumptions"] if not assumptions[name]]
        if missing:
            raise HTTPException(422, {"code": "assumptions_unconfirmed", "message": "Confirm every operational assumption before applying: " + ", ".join(missing), "missing": missing})
        incident = _open_incident(session, scenario_id, saved["incident_id"])
        if saved["included"] != incident["included"]:
            raise HTTPException(409, "The confirmed scope changed; create a new plan")
        current = repository.current(session, scenario_id)
        if current["version"] != saved["view_version"]:
            raise HTTPException(409, "Papers in use changed after this plan was made; create a new plan")
        if saved["kind"] == "reserve":
            if saved["status"] != "reserve_available":
                raise HTTPException(409, "This plan has no reserve to activate")
            fresh = _reserve_plan(session, scenario_id, incident, saved["reserve_ids"])
            if fresh["status"] != "reserve_available" or fresh["assignments"] != saved["assignments"]:
                raise HTTPException(409, "The plan is no longer valid; review it again")
            _assign(session, scenario_id, current["compilation_id"], saved["assignments"], "reserve_form_id", plan_id)
        else:
            if saved["status"] != "recompilation_available":
                raise HTTPException(409, "This plan has no valid replacement")
            view = state.active_view(session, scenario_id)
            if snapshot_hash(view, state.compile_inputs(session, scenario_id, view), incident["scope"]["type"], incident["scope"]["id"], _also(incident)) != saved["snapshot_hash"]:
                raise HTTPException(409, "Inventory or confirmed exposure changed; create a new plan")
            replacement = Compilation.model_validate(saved["replacement_compilation"])
            repository.add_compilation(session, scenario_id, replacement, base_compilation_id=current["compilation_id"],
                                       supersedes={a["replacement_form_id"]: a["superseded_form_id"] for a in saved["assignments"]})
            persist_artifacts(session, scenario_id, replacement)
            _assign(session, scenario_id, current["compilation_id"], saved["assignments"], "replacement_form_id", plan_id)
        repository.bump_version(session, scenario_id)
        at = now().isoformat()
        saved = {**saved, "applied": True, "applied_at": at, "confirmed_assumptions": {**assumptions, "at": at}}
        repository.save_plan(session, scenario_id, saved)
        repository.save_incident(session, scenario_id, {**incident, "status": "resolved", "resolved_by": plan_id})
        session.commit()
        return saved
