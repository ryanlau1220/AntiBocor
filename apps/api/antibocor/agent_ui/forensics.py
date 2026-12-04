"""AG-UI lifecycle for the forensic analysis.

Every step event is work that actually ran: reading each evidence file and its
extraction passes, channel matching, semantic retrieval, fusion and saving.
A file that cannot be read is recorded as failed and the run goes on with the
others. Blocking work runs in worker threads, never on the event loop.
"""
from collections.abc import AsyncIterator, Callable, Iterator
from typing import Any

import anyio
from ag_ui.core import CustomEvent, RunErrorEvent, RunFinishedEvent, RunStartedEvent, StateSnapshotEvent, StepFinishedEvent, StepStartedEvent
from ag_ui.encoder import EventEncoder

from antibocor.forensics import analyse_file, basis, combine, fuse_report

READ = "read_evidence_file"


class StaleForensicAnalysis(ValueError):
    """The evidence or deployment changed before the analysis was saved."""


def _result(name: str, summary: str | None, errors: list[str] | None = None) -> CustomEvent:
    return CustomEvent(name="antibocor.step_result", value={"step": name, "summary": summary, **({"errors": errors} if errors else {})})


async def _steps(encoder: EventEncoder, events: Iterator[dict], results: list[dict]) -> AsyncIterator[str]:
    """Encode step events from a blocking generator; collect every other event in ``results``."""
    while True:
        event = await anyio.to_thread.run_sync(next, events, None)
        if event is None:
            return
        if event["type"] != "step":
            results.append(event)
        elif event["status"] == "started":
            yield encoder.encode(StepStartedEvent(step_name=event["name"]))
        else:
            yield encoder.encode(StepFinishedEvent(step_name=event["name"]))
            if event.get("summary") or event.get("errors"):
                yield encoder.encode(_result(event["name"], event.get("summary"), event.get("errors")))


async def stream_forensics(files: list[dict], compilation, thread_id: str, run_id: str, save_file: Callable[[str, dict], None], save_report: Callable[[dict[str, Any]], None],
                           history: dict | None = None) -> AsyncIterator[str]:
    """Read the files not yet read, fuse every completed file and save the report; never confirm an incident.

    ``files`` follow the incident's evidence order: ``{sha256, filename, mime_type, data, file}``,
    with ``data`` None for a file whose extraction is already stored.
    """
    encoder = EventEncoder()
    yield encoder.encode(RunStartedEvent(thread_id=thread_id, run_id=run_id))
    try:
        evidence = [item["file"] for item in files]
        for index, item in enumerate(files):
            if item["data"] is None:
                continue
            yield encoder.encode(StepStartedEvent(step_name=READ))
            outcome: list[dict] = []
            async for frame in _steps(encoder, analyse_file(item["data"], item["mime_type"]), outcome):
                yield frame
            [result] = outcome
            await anyio.to_thread.run_sync(save_file, item["sha256"], result)
            evidence[index] = {**evidence[index], "analysis_status": result["status"], "extraction": result.get("extraction"), "failure_reason": result.get("reason")}
            yield encoder.encode(StepFinishedEvent(step_name=READ))
            yield encoder.encode(_result(READ, item["filename"], [f"{item['filename']}: {result['reason']}"] if result["status"] == "failed" else None))
        if not any(file["analysis_status"] == "completed" for file in evidence):
            failed = ", ".join(item["filename"] for item in files)
            yield encoder.encode(RunErrorEvent(message=f"No evidence file could be read: {failed}", code="extraction_failed"))
            return
        outcome = []
        async for frame in _steps(encoder, fuse_report(combine(evidence), compilation, history=history), outcome):
            yield frame
        report = {**outcome[-1]["report"], "basis": basis(evidence)}
        yield encoder.encode(StepStartedEvent(step_name="save_report"))
        await anyio.to_thread.run_sync(save_report, report)
        yield encoder.encode(StepFinishedEvent(step_name="save_report"))
        lead = report["fusion"]["lead"]
        degraded = [] if report["semantic"]["status"] in {"completed", "skipped"} else ["semantic"]
        yield encoder.encode(StateSnapshotEvent(snapshot={"phase": "awaiting_examiner_review", "lead": lead}))
        yield encoder.encode(RunFinishedEvent(thread_id=thread_id, run_id=run_id, result={"lead": lead, "degraded": degraded}))
    except StaleForensicAnalysis:
        yield encoder.encode(RunErrorEvent(message="Papers or the incident changed during analysis. Run the investigation again.", code="stale_view"))
    except Exception as exc:
        yield encoder.encode(RunErrorEvent(message="Evidence analysis or report storage failed.", code=type(exc).__name__))
