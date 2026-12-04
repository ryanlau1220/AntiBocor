"""Measure Studio authoring against the local Ollama model.

Run from apps/api:  uv run python ../../evals/studio.py [--model qwen3:8b] [--runs 2]
Every run drafts one family per objective through the app's own pipeline
(hybrid retrieval, a full draft and targeted repairs within three model
requests, the deterministic gates) and records retrieval scores, every attempt
with its kind (draft or repair), the field groups it wrote, the model digest,
latency, token counts and failed checks, and a summary with the
pass count, latency, resident size and load average.
No model judge is used; passing the deterministic gates is not a quality verdict.
"""
from __future__ import annotations

import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
from importlib.metadata import version
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

import httpx

from output_paths import new_output

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from antibocor.compiler.fixtures import MARKS, OBJECTIVES, demo_families  # noqa: E402
from antibocor.studio import StudioError, ollama  # noqa: E402
from antibocor.studio.service import MAX_ATTEMPTS, TEMPERATURE, author  # noqa: E402
from antibocor.studio.sources import DEFAULT_SOURCE  # noqa: E402


def drain(events) -> list[dict]:
    async def collect():
        return [event async for event in events]
    return asyncio.run(collect())


def ollama_get(path: str, body: dict | None = None) -> dict:
    with httpx.Client(timeout=httpx.Timeout(30.0, connect=3.0), trust_env=False) as client:
        response = client.post(ollama.endpoint() + path, json=body) if body is not None else client.get(ollama.endpoint() + path)
        response.raise_for_status()
        return response.json()


def resident_bytes(model: str) -> int | None:
    loaded = [m for m in ollama_get("/api/ps").get("models", []) if m.get("name") == model or m.get("model") == model]
    return loaded[0].get("size") if loaded else None


def draft_row(run: int, objective_id: str, events: list[dict], seconds: float) -> dict:
    draft = events[-1]["draft"]
    failed = {e["name"]: e.get("failed_checks", []) for e in events if e["type"] == "step" and e["name"].startswith("validate_attempt_") and e["status"] == "finished"}
    attempts = []
    for a in draft.attempts:
        names = failed.get(f"validate_attempt_{a.attempt}", [])
        attempts.append({**a.model_dump(include={"attempt", "kind", "fields", "model", "model_digest", "temperature", "latency_ms", "prompt_tokens", "output_tokens", "proposal", "patch"}),
                         "failed": [{"check": n, "detail": d} for n, d in zip(names, a.errors)]})
    revision = draft.revisions[-1]
    return {"run": run, "objective": objective_id, "status": draft.status, "seconds": round(seconds, 1),
            "retrieved": [{"chunk_id": c.chunk_id, "lexical": c.lexical, "semantic": c.semantic, "score": c.score} for c in draft.retrieved],
            "attempts": attempts, "checks": [c.model_dump() for c in revision.validation.checks],
            "family": revision.family.model_dump(mode="json") if revision.family else None}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=ollama.authoring_model())
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument("--objective", action="append", choices=[o.id for o in OBJECTIVES], help="repeatable; default all (for smoke runs)")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or new_output("studio")
    objectives = [o for o in OBJECTIVES if not args.objective or o.id in args.objective]
    started_at, load_start = datetime.now(timezone.utc), os.getloadavg()
    families, rows = demo_families(), []
    show = ollama_get("/api/show", {"model": args.model})
    for run in range(args.runs):
        for objective in objectives:
            started = time.monotonic()
            try:
                events = drain(author(objective, DEFAULT_SOURCE, families, family_id=f"eval.{run}", marks=MARKS[objective.id], model=args.model))
            except StudioError as exc:
                rows.append({"run": run, "objective": objective.id, "status": "error", "seconds": round(time.monotonic() - started, 1), "error": {"code": exc.code, "message": str(exc)}})
                print(f"{run} {objective.id:22} error     {rows[-1]['seconds']:6.1f}s {exc.code}: {exc}", flush=True)
                continue
            rows.append(draft_row(run, objective.id, events, time.monotonic() - started))
            row = rows[-1]
            print(f"{run} {objective.id:22} {row['status']:9} {row['seconds']:6.1f}s {[(a['kind'], a['fields'], [f['check'] for f in a['failed']]) for a in row['attempts']]}", flush=True)
    drafted = [r for r in rows if r["status"] != "error"]
    passed = [r for r in drafted if r["status"] == "validated"]
    seconds = [r["seconds"] for r in drafted]
    summary = {
        "engine": "pydantic-ai", "pydantic_ai_slim": version("pydantic-ai-slim"), "model": args.model, "model_digest": ollama.model_digest(args.model),
        "details": {k: show.get("details", {}).get(k) for k in ("parameter_size", "quantization_level")},
        "resident_bytes": resident_bytes(args.model), "ollama_version": ollama_get("/api/version").get("version"),
        "max_attempts": MAX_ATTEMPTS, "temperatures": [TEMPERATURE] * MAX_ATTEMPTS,
        "passed": len(passed), "total": len(rows), "errors": len(rows) - len(drafted),
        "median_seconds": round(statistics.median(seconds), 1) if seconds else None, "max_seconds": max(seconds) if seconds else None,
        "passes_by_attempt": {str(n): sum(len(r["attempts"]) == n for r in passed) for n in range(1, MAX_ATTEMPTS + 1)},
        "failures_by_check": dict(Counter(f["check"] for r in drafted for a in r["attempts"] for f in a["failed"]).most_common()),
        "load_average_start": [round(x, 2) for x in load_start], "load_average_end": [round(x, 2) for x in os.getloadavg()],
        "started_at": started_at.isoformat(timespec="seconds"), "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
        "notes": "Passing means every deterministic gate passed; relevance and wording still need examiner review.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({**summary, "rows": rows}, indent=1, ensure_ascii=False) + "\n")
    print(f"pydantic-ai {args.model}: {len(passed)}/{len(rows)} drafts passed every gate; median {summary['median_seconds']} s", flush=True)
    print(f"Report: {output}", flush=True)


if __name__ == "__main__":
    main()
