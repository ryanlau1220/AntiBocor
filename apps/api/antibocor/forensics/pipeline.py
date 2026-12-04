"""The forensic analysis as a sequence of steps that actually run.

Extraction passes, channel matching, semantic retrieval and fusion each yield
started and finished step events with a summary, then the full report.
"""
from collections.abc import Callable, Iterator

from antibocor.domain.models import Compilation
from antibocor.forensics.extract import extract_steps, step
from antibocor.forensics.fusion import fuse, match, summary
from antibocor.forensics.history import search_history
from antibocor.forensics.semantic import MAX_QUERY_CHARS, semantic_match


def _semantic_summary(result: dict) -> str:
    if result["status"] == "completed":
        return f"{len(result['candidates'])} printed questions ranked with {result['model']}"
    return result.get("reason") or result["status"]


def analyse_file(data: bytes, mime_type: str) -> Iterator[dict]:
    """Yield one file's extraction step events, then ``{"type": "file_result", "status": "completed"|"failed", ...}``; never raise."""
    extraction = None
    try:
        for event in extract_steps(data, mime_type):
            if event["type"] == "result":
                extraction = event["extraction"]
            else:
                yield event
        if extraction is None:
            raise RuntimeError("Extraction produced no result")
    except ValueError as exc:
        yield {"type": "file_result", "status": "failed", "reason": str(exc)}
        return
    except Exception as exc:
        yield {"type": "file_result", "status": "failed", "reason": f"OCR failed ({type(exc).__name__})"}
        return
    yield {"type": "file_result", "status": "completed", "extraction": extraction}


def fuse_report(extraction: dict, compilation: Compilation, *, semantic: Callable[[str, Compilation], dict] = semantic_match, history: dict | None = None) -> Iterator[dict]:
    """Yield the matching, semantic, fusion and historical step events, then ``{"type": "result", "report": ...}``."""
    yield step("match_channels", "started")
    matched = match(extraction, compilation)
    yield step("match_channels", "finished", f"{len(matched['candidates'])} printed questions compared")
    yield step("semantic_retrieval", "started")
    # A long multi-page OCR document cannot be represented faithfully by truncation.
    if len(extraction["text"]) > MAX_QUERY_CHARS:
        retrieved = {"status": "skipped", "reason": "Evidence text exceeds the semantic query limit.", "candidates": []}
    else:
        retrieved = semantic(extraction["text"], compilation)
    finished = step("semantic_retrieval", "finished", _semantic_summary(retrieved))
    if retrieved["status"] not in {"completed", "skipped"}:
        finished["errors"] = [retrieved.get("reason") or retrieved["status"]]
    yield finished
    yield step("fuse_evidence", "started")
    fusion = fuse(extraction, compilation, retrieved, matched=matched)
    yield step("fuse_evidence", "finished", summary(fusion, compilation))
    report = {"extraction": extraction, "semantic": retrieved, "fusion": fusion}
    if history is not None:
        yield step("search_historical_papers", "started")
        historical = search_history(extraction, compilation, history)
        yield step("search_historical_papers", "finished", f"{historical['searched_forms']} historical papers searched; {len(historical['matches'])} possible matches" if historical["complete"] else "Historical search limit exceeded; no historical papers searched")
        report["historical"] = historical
    yield {"type": "result", "report": report}


def analyse(data: bytes, mime_type: str, compilation: Compilation, *, semantic: Callable[[str, Compilation], dict] = semantic_match, history: dict | None = None) -> Iterator[dict]:
    """One file end to end: yield step events, then ``{"type": "result", "report": {"extraction", "semantic", "fusion"}}``."""
    extraction = None
    for event in analyse_file(data, mime_type):
        if event["type"] != "file_result":
            yield event
        elif event["status"] == "failed":
            raise RuntimeError(event["reason"])
        else:
            extraction = event["extraction"]
    yield from fuse_report(extraction, compilation, semantic=semantic, history=history)
