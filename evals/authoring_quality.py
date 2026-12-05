"""Quality metrics for Studio authoring, computed from finished rows so one definition serves every executor.

A row is the dict ``studio.case_row`` builds from a draft. The same function therefore scores the production Ollama
executor, the staged protocol with a CPU stand-in client, and drafts that an owner generated in the browser (``studio.py
report``). Metrics are kept apart on purpose; none implies another:

- schema_pass: every model request returned output that parsed against the schema.
- gate_pass: the draft passed every deterministic gate, whoever wrote the wording.
- model_gate_pass: gate_pass with model-written wording (no code-written template fallback).
- equivalence_checked: the deterministic BM/EN checks (item and setting in both languages, language, sentence count)
  passed. It is a necessary condition, not a judgement of meaning.
- novelty_pass: the novelty gate passed; shared_structure marks a family that adds a wording but no new structure.
- corrections: model re-requests (the pipeline's own retries) and examiner edits.
- semantic_usable: only from the blinded human review (studio_review.py), never inferred here.
"""
from __future__ import annotations

import statistics

DECLINED = "supports only these structures"
TARGET_GATE_PASS = 0.8
TARGET_MEDIAN_SECONDS = 45


def declined(row: dict) -> bool:
    return row["status"] == "failed" and any(DECLINED in c["detail"] for c in row.get("checks", []))


def quality(row: dict) -> dict:
    attempts = row.get("attempts", [])
    flags = {f["name"] for f in row.get("flags", [])}
    checks = {c["name"]: c["passed"] for c in row.get("checks", [])}
    fallback = "deterministic_wording" in flags
    retries = sum(max(0, sum(a["kind"] == kind for a in attempts) - 1) for kind in ("intent", "wording"))
    gate = row["status"] == "validated"
    return {"schema_pass": bool(attempts) and all(a["proposal"] is not None for a in attempts),
            "first_attempt_schema_pass": bool(attempts) and attempts[0]["proposal"] is not None,
            "gate_pass": gate, "model_gate_pass": gate and not fallback, "fallback_used": fallback,
            "equivalence_checked": gate and not fallback, "novelty_pass": checks.get("novelty"), "shared_structure": "shared_structure" in flags,
            "declined": declined(row), "model_retries": retries, "examiner_edits": row.get("examiner_edits", 0),
            "model_seconds": round(sum(a["latency_ms"] for a in attempts) / 1000, 1), "seconds": row["seconds"],
            "semantic_usable": row.get("semantic_usable")}


def expected(row: dict) -> str:
    return {"unsupported": "declined", "stale_generation": "stale", "stale_inventory": "stale"}.get(row.get("kind", ""), "validated")


def outcome(row: dict) -> str:
    """What happened against what the case expects: ok, or a named failure."""
    if row["status"] in {"not_run", "error", "not_applicable"}:
        return row["status"]
    want, q = expected(row), row.get("quality") or quality(row)
    if want == "stale":
        return "ok" if row.get("stale") else "not_rejected_as_stale"
    if want == "declined":
        return "ok" if q["declined"] else ("accepted_unsupported" if q["gate_pass"] else "failed_without_clarification")
    return "ok" if q["gate_pass"] else "gate_failed"


def distinct_stems(rows: list[dict]) -> dict:
    """Pairwise similarity of the English stems of the drafts that passed: capacity counts different questions, not re-skins."""
    from rapidfuzz import fuzz
    stems = [(r["id"], r["family"]["stem"]["en"].casefold()) for r in rows if r.get("family") and r["status"] == "validated"]
    pairs = [(a, b, fuzz.token_set_ratio(x, y)) for i, (a, x) in enumerate(stems) for b, y in stems[i + 1:]]
    return {"drafts": len(stems), "max_pair_similarity": max((s for _, _, s in pairs), default=None), "pairs_at_or_above_70": [[a, b, s] for a, b, s in pairs if s >= 70]}


def rate(values: list[bool]) -> dict:
    return {"passed": sum(values), "total": len(values), "rate": round(sum(values) / len(values), 3) if values else None}


def summarize_quality(rows: list[dict]) -> dict:
    supported = [r for r in rows if expected(r) == "validated"]
    qs = [(r, r.get("quality") or quality(r)) for r in supported]
    seconds = sorted(q["seconds"] for r, q in qs if r["status"] != "not_run" and q["seconds"] is not None)
    by = {}
    for key in ("schema_pass", "first_attempt_schema_pass", "gate_pass", "model_gate_pass", "fallback_used"):
        by[key] = rate([q[key] for _, q in qs])
    median = round(statistics.median(seconds), 1) if seconds else None
    reviewed = [q["semantic_usable"] for _, q in qs if q["semantic_usable"] is not None]
    others = [r for r in rows if expected(r) != "validated"]
    complete = all(r["status"] != "not_run" for r in supported)
    measured = complete and not any(r.get("test_fixture", False) for r in supported)
    timed = measured and all(q["seconds"] is not None for _, q in qs)
    return {"supported_cases": len(supported), "completed_supported_cases": sum(r["status"] != "not_run" for r in supported), **by,
            "novelty_pass": rate([q["novelty_pass"] for _, q in qs if q["novelty_pass"] is not None]), "shared_structure": sum(q["shared_structure"] for _, q in qs),
            "model_retries": sum(q["model_retries"] for _, q in qs), "examiner_edits": sum(q["examiner_edits"] for _, q in qs),
            "median_seconds": median, "semantic_usable": rate([v == "yes" for v in reviewed]) if reviewed else "pending blinded human review (studio_review.py)",
            "distinct_stems": distinct_stems([r for r, _ in qs]),
            "negative": {r["id"]: outcome(r) for r in others},
            "targets": {"gate_pass_at_least_80_percent": by["gate_pass"]["rate"] >= TARGET_GATE_PASS if measured and by["gate_pass"]["rate"] is not None else None,
                        "median_seconds_at_most_45": median <= TARGET_MEDIAN_SECONDS if timed and median is not None else None,
                        "note": "Targets apply to supported held-out prompts on the WebGPU path; CPU numbers are reported against them, not as them."}}
