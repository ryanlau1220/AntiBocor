"""Evidence intake, forensic analysis, confirmation and recovery routes."""
from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Annotated, Literal
from uuid import uuid4

from ag_ui.core import RunAgentInput
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import AwareDatetime, Field, model_validator
from sqlalchemy import select

from antibocor.agent_ui.forensics import StaleForensicAnalysis, stream_forensics
from antibocor.api import state
from antibocor.api.common import Strict, active_scenario, forwarded_props, lock, now, persist_artifacts, require
from antibocor.api.contracts import AssumptionName, CumulativeExposure, EvidenceAdded, Impact, Incident, Plan, RecoveryOptions, SourceMatch
from antibocor.compiler.pdf import render_pdf
from antibocor.domain.models import MYT, Compilation, ExamForm, Sitting
from antibocor.forensics import synthetic
from antibocor.forensics.evidence import merge_timing, report_current
from antibocor.forensics.source import locate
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


class LineEdit(Strict):
    line: int = Field(ge=0)
    text: str = Field(max_length=2000)


class OcrRevisionRequest(Strict):
    """Corrections against the raw OCR lines of one file; a revision is complete on its own."""
    edits: list[LineEdit] = Field(default_factory=list, max_length=500)
    added: list[Annotated[str, Field(max_length=2000)]] = Field(default_factory=list, max_length=50)


OPEN = {"uploaded", "investigating"}


def _moment(value: str | None, name: str, submitted: datetime) -> datetime | None:
    """An optional time from the form; empty means unknown, never the submission time."""
    if not value:
        return None
    try:
        moment = datetime.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(422, f"{name} must be an ISO date and time") from exc
    moment = moment.replace(tzinfo=MYT) if moment.tzinfo is None else moment
    if moment > submitted:
        raise HTTPException(422, "Evidence cannot be first seen or posted in the future")
    return moment


async def _upload(file: UploadFile, first_seen_at: str | None, reported_posted_at: str | None) -> tuple[bytes, dict]:
    data = await file.read(MAX_EVIDENCE_BYTES + 1)
    if not data or len(data) > MAX_EVIDENCE_BYTES:
        raise HTTPException(422, "Evidence must contain 1 byte to 8 MiB")
    if file.content_type not in EVIDENCE_TYPES:
        raise HTTPException(422, "Supported evidence types are text, PDF, PNG and JPEG")
    submitted = now()
    seen, reported = _moment(first_seen_at, "first_seen_at", submitted), _moment(reported_posted_at, "reported_posted_at", submitted)
    return data, {"filename": (file.filename or "evidence")[:200], "submitted_at": submitted.isoformat(),
                  "first_seen_at": seen.isoformat() if seen else None, "reported_posted_at": reported.isoformat() if reported else None}


def _new_file(data: bytes, mime_type: str, submission: dict, sittings: list[Sitting]) -> dict:
    sha256 = artifacts.write(data)
    return {"sha256": sha256, "filename": submission["filename"], "mime_type": mime_type, "bytes": len(data), "submissions": [submission],
            "timing": merge_timing([submission], sittings), "analysis_status": "pending", "failure_reason": None, "extraction": None, "revisions": []}


@router.post("/evidence", response_model=Incident, response_model_exclude_unset=True)
async def evidence(file: UploadFile = File(...), first_seen_at: str | None = Form(default=None), reported_posted_at: str | None = Form(default=None)):
    data, submission = await _upload(file, first_seen_at, reported_posted_at)
    with lock, Session() as session:
        scenario_id = active_scenario(session)
        view = require(state.active_view(session, scenario_id), 409, "Compile papers before investigating evidence")
        incident_id = f"incident-{uuid4().hex[:12]}"
        sittings = list(state.active_sittings(session, scenario_id).values())
        entry = _new_file(data, file.content_type, submission, sittings)
        incident = {"id": incident_id, "compilation_id": view.id, "view_version": repository.current(session, scenario_id)["version"], "status": "uploaded", "scope": None, "impact": None,
                    "evidence": [entry], "timing": merge_timing([entry["timing"]], sittings), "report": None, "created_at": submission["submitted_at"]}
        repository.save_incident(session, scenario_id, incident)
        repository.add_evidence(session, scenario_id, incident_id, entry["sha256"], entry["mime_type"], entry["bytes"], 0)
        session.commit()
        return incident


@router.post("/incidents/{incident_id}/evidence", response_model=EvidenceAdded, response_model_exclude_unset=True)
async def add_evidence(incident_id: str, file: UploadFile = File(...), first_seen_at: str | None = Form(default=None), reported_posted_at: str | None = Form(default=None)):
    """Add a file to an open incident; the same bytes again are recorded as another submission of that file."""
    data, submission = await _upload(file, first_seen_at, reported_posted_at)
    with lock, Session() as session:
        scenario_id = active_scenario(session)
        incident = require(repository.incident(session, scenario_id, incident_id), 404, "Incident not found")
        if incident["status"] not in OPEN:
            raise HTTPException(409, "Confirmed incidents keep the evidence they were confirmed on")
        sittings = list(state.active_sittings(session, scenario_id).values())
        sha256 = hashlib.sha256(data).hexdigest()
        files = list(incident["evidence"])
        index = next((i for i, item in enumerate(files) if item["sha256"] == sha256), None)
        if index is None:
            files.append(_new_file(data, file.content_type, submission, sittings))
            repository.add_evidence(session, scenario_id, incident_id, sha256, file.content_type, len(data), len(repository.evidence_files(session, scenario_id, incident_id)))
        else:
            submissions = files[index]["submissions"] + [submission]
            files[index] = {**files[index], "submissions": submissions, "timing": merge_timing(submissions, sittings)}
        incident = {**incident, "evidence": files, "timing": merge_timing([item["timing"] for item in files], sittings)}
        repository.save_incident(session, scenario_id, incident)
        session.commit()
        return {"incident": incident, "sha256": sha256, "duplicate": index is not None}


def _read(sha256: str, failure: str) -> bytes:
    try:
        return artifacts.read(sha256)
    except ArtifactError as exc:
        raise HTTPException(500, failure) from exc


def _revisions(incident: dict) -> list[tuple[str, int]]:
    return [(item["sha256"], len(item["revisions"])) for item in incident["evidence"]]


@router.post("/agents/forensics/run")
def forensics_agent_run(input: RunAgentInput):
    props = forwarded_props(input, {"incident_id"})
    with lock, Session() as session:
        scenario_id = active_scenario(session)
        incident = require(repository.incident(session, scenario_id, props.get("incident_id", "")), 404, "Incident not found")
        if incident["status"] not in OPEN:
            raise HTTPException(409, "Confirmed incidents keep their original analysis")
        stored = {row["sha256"] for row in repository.evidence_files(session, scenario_id, incident["id"])}
        if any(item["sha256"] not in stored for item in incident["evidence"]):
            raise HTTPException(404, "Evidence not found")
        captured = require(_current_locked(session, scenario_id), 409, "Compile papers before investigating evidence")
        view = require(state.active_view(session, scenario_id), 409, "Compile papers before investigating evidence")
        if captured["compilation_id"] != incident["compilation_id"]:
            raise HTTPException(409, "Papers changed since upload; submit the evidence again")
        history = capture_history(session, scenario_id, view)
    revisions = _revisions(incident)
    files = [{"sha256": item["sha256"], "filename": item["filename"], "mime_type": item["mime_type"], "file": item,
              "data": None if item["analysis_status"] == "completed" else _read(item["sha256"], "Stored evidence failed its integrity check")} for item in incident["evidence"]]

    def save_file(sha256: str, result: dict) -> None:
        """Store one file's raw extraction once; it does not depend on the papers, so no version check applies."""
        with lock, Session() as session:
            latest = repository.incident(session, scenario_id, incident["id"])
            if latest is None or latest["status"] not in OPEN:
                return
            files = [item if item["sha256"] != sha256 or item["analysis_status"] == "completed" else
                     {**item, "analysis_status": result["status"], "extraction": result.get("extraction"), "failure_reason": result.get("reason")} for item in latest["evidence"]]
            repository.save_incident(session, scenario_id, {**latest, "evidence": files})
            session.commit()

    def save_report(report):
        with lock, Session() as session:
            latest = repository.incident(session, scenario_id, incident["id"])
            current = _current_locked(session, scenario_id)
            if latest is None or latest["status"] not in OPEN:
                raise StaleForensicAnalysis("Incident changed during analysis")
            if current is None or (current["compilation_id"], current["version"]) != (captured["compilation_id"], captured["version"]):
                raise StaleForensicAnalysis("Papers changed during analysis; run the investigation again")
            if _revisions(latest) != revisions:
                raise StaleForensicAnalysis("Evidence changed during analysis; run the investigation again")
            repository.save_incident(session, scenario_id, {**latest, "status": "investigating", "report": report, "analysed_view_version": captured["version"],
                                                              "analysed_at": now().isoformat()})
            session.commit()

    return StreamingResponse(stream_forensics(files, view, input.thread_id, input.run_id, save_file, save_report, history=history), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


def _paper_pdf(scenario_id: str, form_id: str) -> bytes:
    with Session() as session:
        artifact = require(repository.artifact(session, scenario_id, form_id, "paper"), 404, "Form artifact not found")
    return _read(artifact["sha256"], "Stored artifact failed its integrity check")


def _incident_form(session, scenario_id: str, incident: dict, form_id: str) -> ExamForm:
    """A paper of the incident's compilation, or of a replacement made from it."""
    current = repository.current(session, scenario_id)
    replacements = current["replacement_ids"] if current and current["compilation_id"] == incident["compilation_id"] else []
    forms = state.all_forms(session, scenario_id, {"compilation_id": incident["compilation_id"], "replacement_ids": replacements})
    return require(forms.get(form_id), 404, "Form not found")


@router.get("/incidents/{incident_id}/source-match", response_model=SourceMatch, response_model_exclude_unset=True)
def source_match(incident_id: str, instance_id: str, form_id: str):
    """Where a candidate question is printed on its paper, with the words its evidence lines confirm."""
    with Session() as session:
        scenario_id = active_scenario(session)
        incident = require(repository.incident(session, scenario_id, incident_id), 404, "Incident not found")
        report = require(incident["report"], 409, "Analyse the evidence first")
        candidate = require(next((c for c in report["fusion"]["instances"] if c["instance_id"] == instance_id), None), 404, "That question is not a candidate of this analysis")
        if form_id not in candidate["form_ids"]:
            raise HTTPException(404, "That question is not printed on this paper")
        form = _incident_form(session, scenario_id, incident, form_id)
    instance = require(next((item for item in form.instances if item.id == instance_id), None), 404, "That question is not printed on this paper")
    located = locate(_paper_pdf(scenario_id, form_id), instance, candidate["language"], report["extraction"]["lines"], candidate["spans"],
                     candidate["channels"]["equation"] == "exact", (instance.math or {}).get("text"))
    return {"form_id": form_id, "instance_id": instance_id, "language": candidate["language"], **located}


@router.get("/incidents/{incident_id}/source/{form_id}/pages/{page}")
def source_page(incident_id: str, form_id: str, page: int):
    """A page of one of the incident's generated papers rendered as an image."""
    with Session() as session:
        scenario_id = active_scenario(session)
        incident = require(repository.incident(session, scenario_id, incident_id), 404, "Incident not found")
        _incident_form(session, scenario_id, incident, form_id)
    return Response(synthetic.jpeg(_pdf_page(_paper_pdf(scenario_id, form_id), page), 85), media_type="image/jpeg",
                    headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


@router.get("/demo-evidence/{kind}")
def demo_evidence(kind: Literal["page-photo", "cropped-question", "occluded-question", "whatsapp-forward", "threads-two-papers", "retyped-message", "unrelated"]):
    """Synthetic evidence made from the compiled papers, for demonstrating the real OCR path."""
    with Session() as session:
        scenario_id = active_scenario(session)
        view = require(state.active_view(session, scenario_id), 409, "Compile papers first")
    data, mime, name = synthetic.demo(kind, view, lambda form_id: _paper_pdf(scenario_id, form_id))
    return Response(data, media_type=mime, headers={"X-Filename": name, "Cache-Control": "no-store"})


def _stored_file(incident_id: str, sha256: str) -> tuple[dict, bytes]:
    with Session() as session:
        scenario_id = active_scenario(session)
        incident = require(repository.incident(session, scenario_id, incident_id), 404, "Evidence not found")
        require(repository.evidence(session, scenario_id, incident_id, sha256), 404, "Evidence not found")
    file = require(next((item for item in incident["evidence"] if item["sha256"] == sha256), None), 404, "Evidence not found")
    return file, _read(sha256, "Stored evidence failed its integrity check")


def _pdf_page(data: bytes, page: int):
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(data)
    try:
        if not 0 <= page < len(pdf):
            raise HTTPException(404, "No such page")
        return render_pdf_page(pdf[page])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    finally:
        pdf.close()


@router.get("/incidents/{incident_id}/evidence/{sha256}")
def original_evidence(incident_id: str, sha256: str):
    file, data = _stored_file(incident_id, sha256)
    return Response(data, media_type=file["mime_type"], headers={"Content-Disposition": f'inline; filename="{incident_id}-{sha256[:12]}"', "X-Content-Type-Options": "nosniff"})


@router.get("/incidents/{incident_id}/evidence/{sha256}/pages/{page}")
def evidence_page(incident_id: str, sha256: str, page: int):
    """A page of PDF evidence rendered as an image."""
    file, data = _stored_file(incident_id, sha256)
    if file["mime_type"] != "application/pdf":
        raise HTTPException(404, "Only PDF evidence has pages")
    return Response(synthetic.jpeg(_pdf_page(data, page), 85), media_type="image/jpeg", headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "no-store"})


@router.get("/incidents/{incident_id}/evidence/{sha256}/derived/{pass_name}")
def derived_evidence(incident_id: str, sha256: str, pass_name: str, page: int = 0):
    """Recompute a derived copy from the untouched original using the transform recorded in that file's extraction."""
    file, data = _stored_file(incident_id, sha256)
    passes = (file["extraction"] or {}).get("passes", [])
    recorded = require(next((p for p in passes if p["name"] == pass_name and p["page"] == page and p["transform"] is not None), None), 404, "No derived copy for that pass")
    image = _pdf_page(data, page) if file["mime_type"] == "application/pdf" else open_image(data, file["mime_type"])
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


@router.post("/incidents/{incident_id}/evidence/{sha256}/revisions", response_model=Incident, response_model_exclude_unset=True)
def revise(incident_id: str, sha256: str, request: OcrRevisionRequest):
    """Record an OCR correction of one file as a new revision; the raw extraction is never changed."""
    with lock, Session() as session:
        scenario_id = active_scenario(session)
        incident = require(repository.incident(session, scenario_id, incident_id), 404, "Incident not found")
        index = require(next((i for i, item in enumerate(incident["evidence"]) if item["sha256"] == sha256), None), 404, "Evidence not found")
        file = incident["evidence"][index]
        if incident["status"] not in OPEN:
            raise HTTPException(409, "Confirmed incidents keep the evidence they were confirmed on")
        if file["analysis_status"] != "completed":
            raise HTTPException(409, "Only a file that was read can be corrected")
        raw = file["extraction"]["lines"]
        if any(edit.line >= len(raw) for edit in request.edits):
            raise HTTPException(422, f"This file has {len(raw)} OCR lines")
        changed = {edit.line: edit.text for edit in request.edits if edit.text != raw[edit.line]["text"]}
        edits = [{"line": line, "original": raw[line]["text"], "text": text} for line, text in sorted(changed.items())]
        added = [text for text in request.added if text.strip()]
        if not edits and not added:
            raise HTTPException(422, "The revision changes nothing")
        revision = {"number": len(file["revisions"]) + 1, "at": now().isoformat(), "edits": edits, "added": added}
        files = list(incident["evidence"])
        files[index] = {**file, "revisions": file["revisions"] + [revision]}
        incident = {**incident, "evidence": files}
        repository.save_incident(session, scenario_id, incident)
        session.commit()
        return incident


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
    if not report_current(incident):
        raise HTTPException(409, "New evidence or an OCR correction has not been analysed yet; run the analysis again")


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
                    "decisions": [{"at": at, "action": "confirmed", "scope": scope, "sitting_status": confirmation.sitting_status,
                                   "evidence": [item["sha256"] for item in (incident["report"] or {}).get("basis", [])]}],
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
