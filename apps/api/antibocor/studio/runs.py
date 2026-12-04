"""Server-owned run records for staged authoring: the browser generates, the server decides.

A run wraps one ``pipeline.Authoring``. The server issues one request at a
time and the client answers it; the run enforces stage order, attempt
numbers, expiry, idempotent retries and the legal status transitions. Nothing
the client reports is trusted: model identity is recorded as reported, and
approval, citations and validation are always the server's.

Records live in memory (``RunStore``) and are lost when the API restarts. A
run lasts at most one request lifetime per stage (``REQUEST_TTL``) and
terminal records are kept for ``RETENTION``; the draft a completed run saved,
including a failed draft, is stored in the database like any other. No lock
is held while the client generates: the per-run lock only covers one result's
validation, and the store lock only the dictionary.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import hashlib
import threading
from typing import Literal

from pydantic import Field

from antibocor.studio import StudioError
from antibocor.studio.drafts import Draft, Format, snapshot
from antibocor.studio.pipeline import SCHEMA_VERSION, Authoring, ClientGenerationRequest, ClientGenerationResult, ModelDescriptor, Stage
from antibocor.studio.sources import StrictModel

RunStatus = Literal["awaiting_client", "completed", "cancelled", "expired", "stale"]
RETENTION = timedelta(hours=1)
MAX_ACTIVE = 8
MAX_RECORDS = 200
# Terminal states are final; an awaiting run may end in any of them.
LEGAL: dict[str, set[str]] = {"awaiting_client": {"awaiting_client", "completed", "cancelled", "expired", "stale"},
                              "completed": set(), "cancelled": set(), "expired": set(), "stale": set()}


class RunError(Exception):
    """A request the run's state forbids; ``status`` is the HTTP status and ``code`` a stable machine-readable reason."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class RunAttempt(StrictModel):
    """One accepted result. ``model`` is what the client reported."""
    attempt: int
    stage: Stage
    at: datetime
    model: ModelDescriptor
    latency_ms: int
    errors: list[str]
    result_sha256: str


class StagedRun(StrictModel):
    """The public record of a run. ``request`` is set exactly while the run awaits the client."""
    run_id: str
    status: RunStatus
    stage: Stage | None
    request: ClientGenerationRequest | None
    objective_id: str
    format: Format
    source_id: str
    family_id: str
    scenario_id: str
    scenario_generation: int
    inventory_sha256: str
    retrieved_chunk_ids: list[str]
    schema_version: int
    created_at: datetime
    updated_at: datetime
    reason: str | None
    draft_id: str | None
    draft_status: Literal["failed", "validated"] | None
    results: list[RunAttempt] = Field(max_length=8)


@dataclass
class Run:
    authoring: Authoring
    scenario_id: str
    generation: int
    created_at: datetime
    updated_at: datetime
    status: RunStatus = "awaiting_client"
    reason: str | None = None
    draft: Draft | None = None
    digests: dict[int, str] = field(default_factory=dict)  # attempt -> sha256 of the accepted result
    results: list[RunAttempt] = field(default_factory=list)
    lock: threading.Lock = field(default_factory=threading.Lock)

    @property
    def id(self) -> str:
        return self.authoring.run_id

    def transition(self, status: RunStatus, now: datetime, reason: str | None = None) -> None:
        if status not in LEGAL[self.status]:
            raise RunError(409, f"run_{self.status}", f"The run is {self.status}.")
        self.status, self.updated_at = status, now
        if reason:
            self.reason = reason

    def public(self) -> StagedRun:
        plan = self.authoring.plan
        request = self.authoring.request if self.status == "awaiting_client" else None
        return StagedRun(run_id=self.id, status=self.status, stage=request.stage if request else None, request=request, objective_id=plan.objective.id, format=plan.format,
                         source_id=plan.source.id, family_id=plan.family_id, scenario_id=self.scenario_id, scenario_generation=self.generation,
                         inventory_sha256=snapshot(plan.existing).sha256, retrieved_chunk_ids=[c.chunk_id for c in plan.retrieved], schema_version=SCHEMA_VERSION,
                         created_at=self.created_at, updated_at=self.updated_at, reason=self.reason, draft_id=self.draft.id if self.draft else None,
                         draft_status=self.draft.status if self.draft else None, results=self.results)  # type: ignore[arg-type]



class RunStore:
    def __init__(self, clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc)):
        self.clock = clock
        self._runs: dict[str, Run] = {}
        self._lock = threading.Lock()

    def _sweep(self) -> None:
        now = self.clock()
        for run in list(self._runs.values()):
            if run.status == "awaiting_client" and run.authoring.request and now > run.authoring.request.expires_at and run.lock.acquire(blocking=False):
                try:
                    if run.status == "awaiting_client":
                        run.transition("expired", now, "The client did not answer before the request expired.")
                finally:
                    run.lock.release()
        for run_id in [i for i, r in self._runs.items() if r.status != "awaiting_client" and now - r.updated_at > RETENTION]:
            del self._runs[run_id]

    def add(self, run: Run) -> None:
        with self._lock:
            self._sweep()
            if sum(r.status == "awaiting_client" for r in self._runs.values()) >= MAX_ACTIVE or len(self._runs) >= MAX_RECORDS:
                raise RunError(429, "too_many_runs", "Too many staged runs are active; finish or cancel one first.")
            self._runs[run.id] = run

    def get(self, run_id: str) -> Run:
        with self._lock:
            self._sweep()
            run = self._runs.get(run_id)
        if run is None:
            raise RunError(404, "run_not_found", "Run not found; it may have expired or the server restarted.")
        return run

    def all(self) -> list[Run]:
        with self._lock:
            self._sweep()
            return sorted(self._runs.values(), key=lambda r: r.created_at, reverse=True)

    def reserved(self, scenario_id: str) -> set[str]:
        """Family IDs of the scenario's runs that still await the client."""
        with self._lock:
            self._sweep()
            return {r.authoring.plan.family_id for r in self._runs.values() if r.status == "awaiting_client" and r.scenario_id == scenario_id}

    def clear(self) -> None:
        with self._lock:
            self._runs.clear()


store = RunStore()


def digest(result: ClientGenerationResult) -> str:
    return hashlib.sha256(result.model_dump_json().encode()).hexdigest()


Current = Callable[[Run], str | None]  # why the run's snapshot is stale, or None
Save = Callable[[Run, Draft], None]  # persist the draft; raises StudioError when the snapshot changed


def submit(run: Run, result: ClientGenerationResult, *, current: Current, save: Save) -> list[dict]:
    """Accept one client result, or raise ``RunError``. Returns the server's validation and save steps.

    The same result sent again returns no events: the run is unchanged. A
    different result for an attempt already answered, a stage out of order,
    an expired request and a changed scenario, source or inventory are
    rejected. The run's lock covers validation only, never generation.
    """
    with run.lock:
        now = run.authoring.clock()
        sha = digest(result)
        if result.run_id != run.id:
            raise RunError(409, "wrong_run", "The result belongs to another run.")
        accepted = run.digests.get(result.attempt)
        if accepted is not None:
            if accepted == sha:
                return []
            raise RunError(409, "conflicting_result", "A different result was already accepted for this attempt.")
        if run.status == "expired":
            raise RunError(410, "request_expired", "The request expired before the result arrived. Start a new run.")
        if run.status != "awaiting_client":
            raise RunError(409, f"run_{run.status}", f"The run is {run.status}; it accepts no more results.")
        request = run.authoring.request
        assert request is not None
        if now > request.expires_at:
            run.transition("expired", now, "The client did not answer before the request expired.")
            raise RunError(410, "request_expired", "The request expired before the result arrived. Start a new run.")
        if (result.stage, result.attempt) != (request.stage, request.attempt):
            raise RunError(409, "out_of_order", f"Expected the {request.stage} result of attempt {request.attempt}.")
        if reason := current(run):
            run.transition("stale", now, reason)
            raise RunError(409, "stale_run", reason)
        events = run.authoring.submit(result, provenance="client_reported")
        run.digests[result.attempt] = sha
        errors = run.authoring.attempts[-1].errors
        run.results.append(RunAttempt(attempt=result.attempt, stage=result.stage, at=now, model=result.model, latency_ms=result.latency_ms, errors=errors, result_sha256=sha))
        run.updated_at = now
        draft = run.authoring.draft
        if draft is not None:
            events.append({"type": "step", "name": "save_draft", "status": "started"})
            try:
                save(run, draft)
            except StudioError as exc:
                run.transition("stale", now, exc.message)
                raise RunError(409, exc.code, exc.message) from exc
            run.draft = draft
            run.transition("completed", now)
            events.append({"type": "step", "name": "save_draft", "status": "finished"})
        return events


def cancel(run: Run, now: datetime) -> None:
    """Cancel an awaiting run; cancelling a cancelled run changes nothing and a finished run cannot be cancelled."""
    with run.lock:
        if run.status == "cancelled":
            return
        run.transition("cancelled", now, "The examiner or the client cancelled the run.")
