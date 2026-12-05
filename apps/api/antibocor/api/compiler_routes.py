"""Compiler routes: blueprint versions, compile, manifest, replay, the issued PDFs, per-paper validation reports and the print package."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import Field

from antibocor.api import state
from antibocor.api.common import active_scenario, lock, persist_artifacts, require
from antibocor.compiler.blueprints import BlueprintCheck
from antibocor.compiler.package import distribution_package
from antibocor.compiler.planning import InventoryPlan, PlanRequest, plan_inventory
from antibocor.compiler.reports import ArtifactCheck, ReplayReport, ValidationReport, replay_report, validation_report
from antibocor.compiler.service import CompilationError, check_blueprint, compile_exam
from antibocor.domain.models import Blueprint, BlueprintContent, Compilation, CompileRequest, PaperMode, StrictModel
from antibocor.persistence import artifacts, repository
from antibocor.persistence.artifacts import ArtifactError
from antibocor.persistence.db import Session

router = APIRouter()


class CompileOptions(StrictModel):
    mode: PaperMode = "isolated"
    seed: int = Field(default=42, ge=0, le=2147483647)
    excluded_family_ids: list[str] = Field(default_factory=list, max_length=200)  # added to the confirmed exposures
    structural_balance: bool = False
    deterministic_time_limit: float = Field(default=10, gt=0, le=60)  # CP-SAT work limit: papers found but not proven best are published as FEASIBLE; none found is solver_unknown


@router.get("/api/scenarios/{scenario_id}/blueprint", response_model=Blueprint)
def scenario_blueprint(scenario_id: str):
    with Session() as session:
        require(repository.scenario(session, scenario_id), 404, "Scenario not found")
        return repository.blueprint(session, scenario_id)


@router.get("/api/scenarios/{scenario_id}/blueprint/versions", response_model=list[Blueprint])
def scenario_blueprint_versions(scenario_id: str):
    with Session() as session:
        require(repository.scenario(session, scenario_id), 404, "Scenario not found")
        return repository.blueprint_versions(session, scenario_id)


@router.post("/api/scenarios/{scenario_id}/blueprint", response_model=Blueprint)
def save_blueprint(scenario_id: str, content: BlueprintContent):
    """Store a new version of the scenario's blueprint; the next compilation uses it."""
    with lock, Session() as session:
        require(repository.scenario(session, scenario_id), 404, "Scenario not found")
        latest = repository.blueprint(session, scenario_id)
        if latest is not None and content.id != latest.id:
            raise HTTPException(422, f"This scenario's blueprint is {latest.id}")
        blueprint = repository.add_blueprint(session, scenario_id, content)
        session.commit()
        return blueprint


def _check(request: CompileRequest, content: BlueprintContent) -> BlueprintCheck:
    return check_blueprint(content, request.families, state.objectives(), batches=len(request.batches), mode=request.mode,
                           excluded_family_ids=request.excluded_family_ids, excluded_instance_ids=request.excluded_instance_ids, seed=request.seed)


@router.post("/api/scenarios/{scenario_id}/blueprint/check", response_model=BlueprintCheck)
def check_scenario_blueprint(scenario_id: str, content: BlueprintContent, mode: PaperMode = "isolated"):
    """Whether the scenario's network and approved inventory can fill ``content``; nothing is saved."""
    with Session() as session:
        require(repository.scenario(session, scenario_id), 404, "Scenario not found")
        request = state.compile_inputs(session, scenario_id)
    request.mode = mode
    return _check(request, content)


@router.post("/api/inventory-plan", response_model=InventoryPlan)
def inventory_plan(options: PlanRequest):
    """Per objective, the independent families the blueprint needs under the stored policy and each requested variant against the approved inventory; nothing is saved."""
    with Session() as session:
        scenario_id = active_scenario(session)
        request = state.compile_inputs(session, scenario_id)
        view = state.active_view(session, scenario_id)
    return plan_inventory(request, options, view.forms if view else [])


@router.post("/api/compile", response_model=Compilation)
def compile_forms(options: CompileOptions):
    with lock, Session() as session:
        scenario_id = active_scenario(session)
        request = state.compile_inputs(session, scenario_id)
        request.mode, request.seed, request.structural_balance = options.mode, options.seed, options.structural_balance
        request.deterministic_time_limit = options.deterministic_time_limit
        request.excluded_family_ids = sorted({*request.excluded_family_ids, *options.excluded_family_ids})
        check = _check(request, request.blueprint)
        if not check.feasible:
            shortages = [issue.model_dump(exclude={"code", "message"}) for issue in check.issues if issue.code == "shortage"]
            raise HTTPException(422, {"code": "infeasible_blueprint", "message": "; ".join(issue.message for issue in check.issues),
                                      "issues": [issue.model_dump() for issue in check.issues], "shortages": shortages})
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


@router.get("/api/compilations/{compilation_id}/package")
def compilation_package(compilation_id: str):
    """A zip for print distribution: every paper, the marking schemes in their own folder, validation reports and the batch manifest."""
    with Session() as session:
        scenario_id = active_scenario(session)
        compilation = require(repository.compilation(session, scenario_id, compilation_id), 404, "Compilation not found")
        stored = {(form.id, kind): require(repository.artifact(session, scenario_id, form.id, kind), 404, "Form artifact not found")["sha256"]
                  for form in compilation.forms for kind in ("paper", "marking-scheme")}
    try:
        files = {key: (digest, artifacts.read(digest)) for key, digest in stored.items()}
    except ArtifactError as exc:
        raise HTTPException(500, "Stored artifact failed its integrity check") from exc
    reports = {form.id: validation_report(compilation, form.id, compilation.forms,
                                          [ArtifactCheck(kind=kind, sha256=files[(form.id, kind)][0], intact=True) for kind in ("paper", "marking-scheme")])
               for form in compilation.forms}
    return Response(distribution_package(compilation, files, reports), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{compilation_id}-print-package.zip"'})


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
