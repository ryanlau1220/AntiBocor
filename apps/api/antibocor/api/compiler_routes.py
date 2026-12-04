"""Compiler routes: compile, manifest, replay, the issued PDFs and per-paper validation reports."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import Field

from antibocor.api import state
from antibocor.api.common import active_scenario, lock, persist_artifacts, require
from antibocor.compiler.reports import ArtifactCheck, ReplayReport, ValidationReport, replay_report, validation_report
from antibocor.compiler.service import CompilationError, compile_exam
from antibocor.domain.models import Compilation, CompileRequest, PaperMode, StrictModel
from antibocor.persistence import artifacts, repository
from antibocor.persistence.artifacts import ArtifactError
from antibocor.persistence.db import Session

router = APIRouter()


class CompileOptions(StrictModel):
    mode: PaperMode = "isolated"
    max_shared_families: int = Field(default=0, ge=0, le=20)
    max_shared_instances: int = Field(default=0, ge=0, le=20)
    reserve_count: int = Field(default=2, ge=0, le=5)
    seed: int = Field(default=42, ge=0, le=2147483647)


@router.post("/api/compile", response_model=Compilation)
def compile_forms(options: CompileOptions):
    with lock, Session() as session:
        scenario_id = active_scenario(session)
        request = state.compile_inputs(session, scenario_id)
        request.mode = options.mode
        request.blueprint = request.blueprint.model_copy(update={"max_shared_families": options.max_shared_families, "max_shared_instances": options.max_shared_instances})
        request.reserve_count, request.seed = options.reserve_count, options.seed
        try:
            compilation = compile_exam(request)
        except CompilationError as exc:
            raise HTTPException(422, {"code": exc.code, "message": exc.detail, "shortages": exc.shortages}) from exc
        repository.add_compilation(session, scenario_id, compilation, request=request)
        persist_artifacts(session, scenario_id, compilation)
        repository.start_deployments(session, scenario_id, compilation)
        session.commit()
        return compilation


@router.get("/api/compilations/{compilation_id}/manifest")
def compilation_manifest(compilation_id: str):
    with Session() as session:
        scenario_id = active_scenario(session)
        compilation = require(repository.compilation(session, scenario_id, compilation_id), 404, "Compilation not found")
        return {"compilation": compilation.model_dump(mode="json"), "input_snapshot": repository.compilation_input(session, scenario_id, compilation_id),
                "artifacts": repository.artifacts(session, scenario_id, compilation_id)}


@router.post("/api/compilations/{compilation_id}/replay", response_model=ReplayReport)
def replay_compilation(compilation_id: str):
    """Recompile from the stored request and compare every paper with the original."""
    with Session() as session:
        scenario_id = active_scenario(session)
        original = require(repository.compilation(session, scenario_id, compilation_id), 404, "Compilation not found")
        snapshot = repository.compilation_request(session, scenario_id, compilation_id)
    # Recovery replacements are made from a plan, not from a stored request.
    require(snapshot, 409, "Only compilations made from a stored request can be replayed")
    try:
        replayed = compile_exam(CompileRequest.model_validate(snapshot))
    except CompilationError as exc:
        return replay_report(original, None, exc.detail)
    return replay_report(original, replayed)


def form_pdf(form_id: str, kind: str):
    with Session() as session:
        artifact = require(repository.artifact(session, active_scenario(session), form_id, kind), 404, "Form artifact not found")
    try:
        data = artifacts.read(artifact["sha256"])
    except ArtifactError as exc:
        raise HTTPException(500, "Stored artifact failed its integrity check") from exc
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{form_id}-{kind}.pdf"', "X-Artifact-SHA256": artifact["sha256"]})


@router.get("/api/forms/{form_id}/paper")
def paper(form_id: str):
    return form_pdf(form_id, "paper")


@router.get("/api/forms/{form_id}/marking-scheme")
def marking_scheme(form_id: str):
    return form_pdf(form_id, "marking-scheme")


@router.get("/api/forms/{form_id}/validation-report", response_model=ValidationReport)
def form_validation_report(form_id: str, response: Response):
    """Re-check one paper against its compilation and, while it is in use, every other paper in use."""
    with Session() as session:
        scenario_id = active_scenario(session)
        artifact = require(repository.artifact(session, scenario_id, form_id, "paper"), 404, "Form artifact not found")
        compilation = repository.compilation(session, scenario_id, artifact["compilation_id"])
        view = state.active_view(session, scenario_id)
        # A superseded paper never sits next to its replacement, which may reuse its unexposed questions.
        in_use = view.forms if view and any(form.id == form_id for form in view.forms) else []
        others = [*compilation.forms, *in_use]
        checks = []
        for kind in ("paper", "marking-scheme"):
            stored = require(repository.artifact(session, scenario_id, form_id, kind), 404, "Form artifact not found")
            checks.append(ArtifactCheck(kind=kind, sha256=stored["sha256"], intact=artifacts.intact(stored["sha256"])))
    response.headers["Content-Disposition"] = f'inline; filename="{form_id}-validation-report.json"'
    return validation_report(compilation, form_id, others, checks)
