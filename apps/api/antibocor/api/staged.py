"""Staged authoring routes: the server prepares and validates, the browser generates between turns.

``POST /api/studio/runs`` snapshots the scenario, source and approved
inventory, retrieves the grounding chunks and returns the first
``ClientGenerationRequest``. The client answers each request with a
``ClientGenerationResult``; the server validates it, builds the mathematics
and returns the next request or the saved draft. The AG-UI endpoint runs one
such server turn per run and streams its milestones; AG-UI does not invoke
the client's GPU. No database transaction or lock is held between turns.
"""
from __future__ import annotations

from typing import Annotated, Literal
from uuid import uuid4

from ag_ui.core import RunAgentInput
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from starlette.concurrency import run_in_threadpool

from antibocor.agent_ui.studio import stream_staged
from antibocor.api import state
from antibocor.api.common import active_scenario, lock, now, require
from antibocor.api.studio import StudioRunProps, _inflight_family_ids, _run_ids, next_family_id
from antibocor.compiler.fixtures import MARKS
from antibocor.persistence import repository
from antibocor.persistence.db import Session
from antibocor.studio import StudioError, runs
from antibocor.studio.drafts import Draft
from antibocor.studio.patterns import FORMATS, PATTERNS
from antibocor.studio.pipeline import Authoring, ClientGenerationResult, prepare
from antibocor.studio.runs import Run, RunError, StagedRun

router = APIRouter()


class PatternInfo(BaseModel):
    id: str
    objective_id: str
    concept: str
    structure: str
    formats: list[Literal["numeric", "multiple_choice"]]


class StartAction(StudioRunProps):
    action: Literal["start"]


class ResultAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["result"]
    run_id: str
    result: ClientGenerationResult


class CancelAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["cancel"]
    run_id: str


StagedProps = TypeAdapter(Annotated[StartAction | ResultAction | CancelAction, Field(discriminator="action")])
Turn = tuple[StagedRun, list[dict], Draft | None]


def _http(exc: RunError) -> HTTPException:
    return HTTPException(exc.status, {"code": exc.code, "message": exc.message})


def _stale(run: Run) -> str | None:
    """Why the run's snapshot no longer matches the database, or None. A read only; no write lock."""
    plan = run.authoring.plan
    with Session() as session:
        if repository.active_scenario_id(session) != run.scenario_id:
            return "The active scenario changed during authoring. Start a new run."
        scenario = repository.scenario(session, run.scenario_id)
        if scenario is None or scenario["generation"] != run.generation or repository.source(session, plan.source.id) != plan.source:
            return "The scenario or source changed during authoring. Start a new run."
        if repository.latest_families(session, run.scenario_id) != plan.existing:
            return "The approved inventory changed during authoring. Start a new run."
    return None


def _save(run: Run, draft: Draft) -> None:
    plan = run.authoring.plan
    with lock, Session() as session:
        scenario = repository.scenario(session, run.scenario_id)
        if scenario is None or scenario["generation"] != run.generation or repository.source(session, plan.source.id) != plan.source:
            raise StudioError("scenario_changed", "The scenario or source changed during authoring. Start a new run.")
        if repository.latest_families(session, run.scenario_id) != plan.existing:
            raise StudioError("inventory_changed", "The approved inventory changed during authoring. Start a new run.")
        repository.save_draft(session, run.scenario_id, draft)
        session.commit()


def start_turn(props: StudioRunProps) -> Turn:
    """Snapshot, retrieve and issue the first request. Blocking."""
    objective = require(state.objective(props.objective_id), 422, "Choose a known objective")
    with lock, Session() as session:
        scenario_id = active_scenario(session)
        generation = repository.scenario(session, scenario_id)["generation"]
        source = require(repository.source(session, props.source_id), 404, "Source not found")
        existing = repository.latest_families(session, scenario_id)
        family_id = next_family_id(session, scenario_id, objective.id)
        _inflight_family_ids.add((scenario_id, family_id))
    try:
        events = [{"type": "step", "name": "retrieve_sources", "status": "started"}]
        try:
            plan = prepare(objective, source, existing, family_id=family_id, marks=MARKS.get(objective.id, 3), format=props.format, brief=props.brief)
        except StudioError as exc:
            raise HTTPException(422 if exc.code in {"no_grounding", "unsupported_objective"} else 503, exc.message) from exc
        events.append({"type": "step", "name": "retrieve_sources", "status": "finished", "chunks": [f"{c.code} (p. {c.page})" if c.code else c.chunk_id for c in plan.retrieved]})
        events += [{"type": "step", "name": "prepare_intent_request", "status": "started"}, {"type": "step", "name": "prepare_intent_request", "status": "finished"}]
        created = now()
        run = Run(Authoring(plan, uuid4().hex), scenario_id, generation, created, created)
        try:
            runs.store.add(run)
        except RunError as exc:
            raise _http(exc) from exc
    finally:
        with lock:
            _inflight_family_ids.discard((scenario_id, family_id))
    return run.public(), events, None


def result_turn(run_id: str, result: ClientGenerationResult) -> Turn:
    try:
        run = runs.store.get(run_id)
        events = runs.submit(run, result, current=_stale, save=_save)
    except RunError as exc:
        raise _http(exc) from exc
    return run.public(), events, run.draft


def cancel_turn(run_id: str) -> Turn:
    try:
        run = runs.store.get(run_id)
        runs.cancel(run, now())
    except RunError as exc:
        raise _http(exc) from exc
    return run.public(), [], None


@router.get("/api/studio/patterns", response_model=list[PatternInfo])
def patterns():
    """The semantic patterns guided authoring supports; a brief outside them is declined, never bent."""
    return [PatternInfo(id=p.id, objective_id=p.objective_id, concept=p.concept, structure=p.structure, formats=list(FORMATS)) for p in PATTERNS]


@router.get("/api/studio/runs", response_model=list[StagedRun])
def list_runs():
    """Staged runs in memory, newest first, with their reasons and results. Lost when the server restarts."""
    return [run.public() for run in runs.store.all()]


@router.post("/api/studio/runs", response_model=StagedRun)
async def start_run(props: StudioRunProps):
    """Start a staged run and return its first ClientGenerationRequest."""
    return (await run_in_threadpool(start_turn, props))[0]


@router.get("/api/studio/runs/{run_id}", response_model=StagedRun)
def get_run(run_id: str):
    try:
        return runs.store.get(run_id).public()
    except RunError as exc:
        raise _http(exc) from exc


@router.post("/api/studio/runs/{run_id}/result", response_model=StagedRun)
async def submit_result(run_id: str, result: ClientGenerationResult):
    """Validate the client's raw model output. Returns the next request, or the saved draft's reference; a repeated identical result changes nothing."""
    return (await run_in_threadpool(result_turn, run_id, result))[0]


@router.post("/api/studio/runs/{run_id}/cancel", response_model=StagedRun)
def cancel_run(run_id: str):
    return cancel_turn(run_id)[0]


@router.post("/api/agents/studio/staged")
async def staged_agent_run(input: RunAgentInput):
    """One server turn of a staged run as an AG-UI stream. forwardedProps: action 'start' (the Studio run props), 'result' or 'cancel' with the run's ID."""
    try:
        props = StagedProps.validate_python(input.forwarded_props)
    except ValidationError as exc:
        raise HTTPException(422, "forwardedProps must have action 'start' (objective_id, source_id, format, brief), 'result' (run_id, result) or 'cancel' (run_id)") from exc
    _run_ids(input)

    def turn() -> Turn:
        if isinstance(props, StartAction):
            return start_turn(StudioRunProps.model_validate(props.model_dump(exclude={"action"})))
        return result_turn(props.run_id, props.result) if isinstance(props, ResultAction) else cancel_turn(props.run_id)

    return StreamingResponse(stream_staged(turn, input.thread_id, input.run_id), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
