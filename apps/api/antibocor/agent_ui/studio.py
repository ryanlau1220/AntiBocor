"""Stream genuine Studio execution milestones using the AG-UI Python SDK.

Each step event corresponds to work that actually ran: retrieval, every model
attempt, every deterministic validation pass, saving and composing the review
surface. Blocking work runs in worker threads, never on the event loop.
"""
from collections.abc import AsyncIterator, Callable
from typing import Any

import anyio
from fastapi import HTTPException
from ag_ui.core import CustomEvent, RunErrorEvent, RunFinishedEvent, RunStartedEvent, StateSnapshotEvent, StepFinishedEvent, StepStartedEvent
from ag_ui.encoder import EventEncoder

from antibocor.agent_ui.a2ui_review import review_event
from antibocor.studio import StudioError
from antibocor.studio.drafts import Draft
from antibocor.studio.runs import RunError, StagedRun


def _finished(encoder: EventEncoder, event: dict[str, Any]) -> list[str]:
    frames = [encoder.encode(StepFinishedEvent(step_name=event["name"]))]
    detail = {key: event[key] for key in ("chunks", "fields", "errors", "summary", "intent", "failed_checks") if key in event}
    if detail:
        frames.append(encoder.encode(CustomEvent(name="antibocor.step_result", value={"step": event["name"], **detail})))
    return frames


def _review_frames(encoder: EventEncoder, draft: Draft, thread_id: str, run_id: str) -> list[str]:
    """Compose the review surface from the saved draft, then finish the run."""
    frames = [encoder.encode(StepStartedEvent(step_name="compose_review_surface"))]
    try:
        surface = review_event(draft)
    except ValueError:
        surface = None
    frames.append(encoder.encode(StepFinishedEvent(step_name="compose_review_surface")))
    if surface is not None:
        frames.append(encoder.encode(surface))
    frames.append(encoder.encode(StateSnapshotEvent(snapshot={"phase": "awaiting_examiner_review", "draft_id": draft.id, "status": draft.status})))
    frames.append(encoder.encode(RunFinishedEvent(thread_id=thread_id, run_id=run_id, result={"draft_id": draft.id, "status": draft.status})))
    return frames


async def stream_studio(run: Callable[[], AsyncIterator[dict[str, Any]]], thread_id: str, run_id: str, save_draft: Callable[[Draft], None]) -> AsyncIterator[str]:
    """Yield SSE frames. ``run`` must do blocking work in worker threads; ``save_draft`` must persist atomically and raise on failure."""
    encoder = EventEncoder()
    yield encoder.encode(RunStartedEvent(thread_id=thread_id, run_id=run_id))
    try:
        draft = None
        async for event in run():
            if event["type"] == "result":
                draft = event["draft"]
            elif event["status"] == "started":
                yield encoder.encode(StepStartedEvent(step_name=event["name"]))
            else:
                for frame in _finished(encoder, event):
                    yield frame
        if draft is None:
            raise RuntimeError("Authoring produced no result")
        yield encoder.encode(StepStartedEvent(step_name="save_draft"))
        await anyio.to_thread.run_sync(save_draft, draft)
        yield encoder.encode(StepFinishedEvent(step_name="save_draft"))
        for frame in _review_frames(encoder, draft, thread_id, run_id):
            yield frame
    except StudioError as exc:
        # Actionable conditions whose messages contain no source text or paths.
        yield encoder.encode(RunErrorEvent(message=str(exc), code=exc.code))
    except Exception as exc:
        # Do not serialize local exception details; they may contain source data or paths.
        yield encoder.encode(RunErrorEvent(message="Studio authoring or draft storage failed.", code=type(exc).__name__))


async def stream_review(draft: Draft, thread_id: str, run_id: str) -> AsyncIterator[str]:
    """Compose the review surface for the draft's current revision, e.g. after an examiner edit."""
    encoder = EventEncoder()
    yield encoder.encode(RunStartedEvent(thread_id=thread_id, run_id=run_id))
    try:
        yield encoder.encode(StepStartedEvent(step_name="compose_review_surface"))
        surface = await anyio.to_thread.run_sync(review_event, draft)
        yield encoder.encode(StepFinishedEvent(step_name="compose_review_surface"))
        yield encoder.encode(surface)
        version = draft.current.version
        phase = "awaiting_examiner_review" if draft.status in {"failed", "validated"} else draft.status
        yield encoder.encode(StateSnapshotEvent(snapshot={"phase": phase, "draft_id": draft.id, "version": version, "status": draft.status}))
        yield encoder.encode(RunFinishedEvent(thread_id=thread_id, run_id=run_id, result={"draft_id": draft.id, "version": version, "status": draft.status}))
    except Exception as exc:
        # Do not serialize local exception details.
        yield encoder.encode(RunErrorEvent(message="The review surface could not be composed.", code=type(exc).__name__))


async def stream_staged(turn: Callable[[], tuple[StagedRun, list[dict[str, Any]], Draft | None]], thread_id: str, run_id: str) -> AsyncIterator[str]:
    """One server turn of a staged run. ``turn`` is blocking: it prepares or validates, saves a finished draft and returns the run, its steps and the draft.

    Each step event is work the server did. While the run awaits the client the
    stream carries the next ``ClientGenerationRequest`` as a custom event and a
    state snapshot, then finishes this AG-UI run; the browser generates
    between turns and starts the next one with its result. AG-UI does not call
    the browser's model.
    """
    encoder = EventEncoder()
    yield encoder.encode(RunStartedEvent(thread_id=thread_id, run_id=run_id))
    try:
        run, events, draft = await anyio.to_thread.run_sync(turn)
        for event in events:
            if event["status"] == "started":
                yield encoder.encode(StepStartedEvent(step_name=event["name"]))
            else:
                for frame in _finished(encoder, event):
                    yield frame
        if run.status == "awaiting_client" and run.request is not None:
            request = run.request.model_dump(mode="json")
            yield encoder.encode(CustomEvent(name="antibocor.client_generation_request", value=request))
            yield encoder.encode(StateSnapshotEvent(snapshot={"phase": "awaiting_client_generation", "run_id": run.run_id, "stage": run.stage, "attempt": run.request.attempt, "request": request}))
            yield encoder.encode(RunFinishedEvent(thread_id=thread_id, run_id=run_id, result={"run_id": run.run_id, "status": "awaiting_client_generation"}))
        elif run.status == "completed" and draft is not None:
            for frame in _review_frames(encoder, draft, thread_id, run_id):
                yield frame
        else:
            yield encoder.encode(StateSnapshotEvent(snapshot={"phase": run.status, "run_id": run.run_id, "reason": run.reason}))
            yield encoder.encode(RunFinishedEvent(thread_id=thread_id, run_id=run_id, result={"run_id": run.run_id, "status": run.status}))
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, dict) else {"code": f"http_{exc.status_code}", "message": str(exc.detail)}
        yield encoder.encode(RunErrorEvent(message=detail["message"], code=detail["code"]))
    except (StudioError, RunError) as exc:
        yield encoder.encode(RunErrorEvent(message=str(exc), code=exc.code))
    except Exception as exc:
        yield encoder.encode(RunErrorEvent(message="Staged authoring failed.", code=type(exc).__name__))
