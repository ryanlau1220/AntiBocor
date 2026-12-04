"""AG-UI lifecycle for the forensic analysis.

Every step event is work that actually ran: each extraction pass, channel
matching, semantic retrieval, fusion and saving. Blocking work runs in worker
threads, never on the event loop.
"""
from collections.abc import AsyncIterator, Callable
from typing import Any

import anyio
from ag_ui.core import CustomEvent, RunErrorEvent, RunFinishedEvent, RunStartedEvent, StateSnapshotEvent, StepFinishedEvent, StepStartedEvent
from ag_ui.encoder import EventEncoder

from antibocor.forensics import analyse


class StaleForensicAnalysis(ValueError):
    """The evidence or deployment changed before the analysis was saved."""


async def stream_forensics(data: bytes, mime_type: str, compilation, thread_id: str, run_id: str, save_report: Callable[[dict[str, Any]], None], history: dict | None = None) -> AsyncIterator[str]:
    """Analyze stored synthetic evidence and save the report; never confirm an incident."""
    encoder = EventEncoder()
    yield encoder.encode(RunStartedEvent(thread_id=thread_id, run_id=run_id))
    try:
        events = analyse(data, mime_type, compilation, history=history) if history is not None else analyse(data, mime_type, compilation)
        report = None
        while True:
            event = await anyio.to_thread.run_sync(next, events, None)
            if event is None:
                break
            if event["type"] == "result":
                report = event["report"]
            elif event["status"] == "started":
                yield encoder.encode(StepStartedEvent(step_name=event["name"]))
            else:
                yield encoder.encode(StepFinishedEvent(step_name=event["name"]))
                if event.get("summary"):
                    yield encoder.encode(CustomEvent(name="antibocor.step_result", value={"step": event["name"], "summary": event["summary"]}))
        if report is None:
            raise RuntimeError("Analysis produced no result")
        yield encoder.encode(StepStartedEvent(step_name="save_report"))
        await anyio.to_thread.run_sync(save_report, report)
        yield encoder.encode(StepFinishedEvent(step_name="save_report"))
        lead = report["fusion"]["lead"]
        yield encoder.encode(StateSnapshotEvent(snapshot={"phase": "awaiting_examiner_review", "lead": lead}))
        yield encoder.encode(RunFinishedEvent(thread_id=thread_id, run_id=run_id, result={"lead": lead}))
    except StaleForensicAnalysis:
        yield encoder.encode(RunErrorEvent(message="Papers or the incident changed during analysis. Run the investigation again.", code="stale_view"))
    except Exception as exc:
        yield encoder.encode(RunErrorEvent(message="Evidence analysis or report storage failed.", code=type(exc).__name__))
