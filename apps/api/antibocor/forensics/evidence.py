"""Evidence files of one incident: timing, OCR revisions and the combined extraction.

Each file keeps its raw extraction untouched. Corrections are revisions over
the raw lines, and fusion reads one extraction combined from every completed
file with its latest revision applied.
"""
from datetime import datetime

from antibocor.domain.models import Sitting


def _position(at: datetime, sitting: Sitting) -> str:
    return "before_sitting" if at < sitting.starts_at else "during_sitting" if at <= sitting.ends_at else "after_sitting"


def timing(first_seen: datetime | None, submitted: datetime, reported: datetime | None, sittings: list[Sitting]) -> dict:
    """Place the evidence against the sitting: by first-seen time when known, otherwise by submission time.

    The reported post time is classified separately and never changes the position.
    Several sitting windows leave both positions undetermined.
    """
    windows = {(sitting.starts_at, sitting.ends_at) for sitting in sittings}
    sitting = sittings[0] if len(windows) == 1 else None

    def position(at: datetime | None) -> str | None:
        if at is None:
            return None
        return _position(at, sitting) if sitting else "undetermined"

    return {"first_seen_at": first_seen.isoformat() if first_seen else None, "submitted_at": submitted.isoformat(),
            "reported_posted_at": reported.isoformat() if reported else None,
            "sitting_starts_at": sitting.starts_at.isoformat() if sitting else None, "sitting_ends_at": sitting.ends_at.isoformat() if sitting else None,
            "position": position(first_seen or submitted), "basis": "first_seen" if first_seen else "submitted", "reported_position": position(reported)}


def merge_timing(timings: list[dict], sittings: list[Sitting]) -> dict:
    """Timing from the earliest known value of each field across submissions or files."""
    def earliest(key: str) -> datetime | None:
        values = [datetime.fromisoformat(item[key]) for item in timings if item.get(key)]
        return min(values) if values else None
    return timing(earliest("first_seen_at"), earliest("submitted_at"), earliest("reported_posted_at"), sittings)


def latest_revision(file: dict) -> dict | None:
    return file["revisions"][-1] if file["revisions"] else None


def revised_lines(file: dict, index: int) -> list[dict]:
    """The file's raw lines with its latest revision applied, each tagged with the file's index."""
    revision = latest_revision(file)
    edits = {edit["line"]: edit["text"] for edit in revision["edits"]} if revision else {}
    lines = [{**line, "text": edits.get(number, line["text"]), "file": index, "revised": number in edits} for number, line in enumerate(file["extraction"]["lines"])]
    return lines + [{"text": text, "score": None, "box": None, "page": 0, "file": index, "revised": True} for text in (revision["added"] if revision else [])]


def _completed(files: list[dict]) -> list[tuple[int, dict]]:
    return [(index, file) for index, file in enumerate(files) if file["analysis_status"] == "completed"]


def combine(files: list[dict]) -> dict:
    """One extraction over every completed file, in upload order; lines and passes carry their file index."""
    used = _completed(files)
    extractions = [file["extraction"] for _, file in used]
    lines = [line for index, file in used for line in revised_lines(file, index)]
    confidences = [item["confidence"] for item in extractions if item["confidence"] is not None]
    return {
        "method": "+".join(dict.fromkeys(item["method"] for item in extractions)),
        "text": "\n".join(line["text"] for line in lines),
        "lines": lines,
        "codes": sorted({code for item in extractions for code in item["codes"]}),
        "passes": [{**item, "file": index} for index, file in used for item in file["extraction"]["passes"]],
        "chosen_pass": extractions[0]["chosen_pass"] if len(extractions) == 1 else None,
        "confidence": round(sum(confidences) / len(confidences), 3) if confidences else None,
        "limitations": list(dict.fromkeys(limitation for item in extractions for limitation in item["limitations"])),
    }


def basis(files: list[dict]) -> list[dict]:
    """The completed files and the revision of each that a fused report reads."""
    return [{"sha256": file["sha256"], "revision": revision["number"] if (revision := latest_revision(file)) else None} for _, file in _completed(files)]


def report_current(incident: dict) -> bool:
    """Whether the saved report fused every file as it is now; an incident never analysed has nothing to be stale."""
    report = incident["report"]
    if report is None:
        return True
    files = incident["evidence"]
    return not any(file["analysis_status"] == "pending" for file in files) and report.get("basis") == basis(files)
