"""Measure Studio authoring against a local Ollama model on the fixed case set.
Run from apps/api:  uv run python ../../evals/studio.py --model qwen3:8b --split dev --warm --output ../../evals/studio-results/qwen3-8b-v4.json
Every case in evals/studio_cases.json (an objective, a format and an examiner
brief) is drafted through the app's own author() pipeline: hybrid retrieval, a
guided or freeform drafting with bounded retries, and the
deterministic gates against the 24 approved demo families. Each case records
its status, gate checks, review flags, every attempt (kind, fields, latency,
tokens, failing checks), wall seconds and the final family. The summary holds
gate passes per split, objective and format, passes by attempt, repairs,
failures by check, latency percentiles, the model's weights digest,
quantization and resident size, the versions, the commit, the case file's
sha256, the machine, whether inference used a GPU, and the load at start and end.
With --stop-below N the run stops once the passes so far plus the cases left
fall below N, and records "dropped_early" (the screening's early-drop rule).
No model judge is used; passing the deterministic gates is not a quality verdict.
"""
from __future__ import annotations
import argparse
import asyncio
from collections import Counter, defaultdict
from datetime import datetime, timezone
from importlib.metadata import version
import json
import os
from pathlib import Path
import statistics
import sys
import time
import httpx
from output_paths import new_output
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))
from antibocor.compiler.fixtures import MARKS, OBJECTIVES, demo_families  # noqa: E402
from antibocor.studio import StudioError, ollama  # noqa: E402
from antibocor.studio.service import GUIDED_MAX_MODEL_CALLS, MAX_ATTEMPTS, TEMPERATURE, author  # noqa: E402
from antibocor.studio.sources import DEFAULT_SOURCE  # noqa: E402
from provenance import acceleration, commit, listed, load, loaded, machine, ollama_api, sha256  # noqa: E402
CASES = Path(__file__).resolve().parent / "studio_cases.json"


def select_cases(cases: list[dict], split: str, requested: list[str] | None) -> list[dict]:
    """Resolve the requested cases before contacting Ollama; never silently benchmark an empty or partial selection."""
    ids = [case['id'] for case in cases]
    if len(set(ids)) != len(ids):
        raise ValueError('Case IDs must be unique.')
    selected = [case for case in cases if split == 'all' or case['split'] == split]
    if requested:
        missing = set(requested) - {case['id'] for case in selected}
        if missing:
            raise ValueError(f"Unknown case IDs for split {split}: {', '.join(sorted(missing))}.")
        selected = [case for case in selected if case['id'] in requested]
    if not selected:
        raise ValueError(f'No cases selected for split {split}.')
    return selected


def drain(events) -> list[dict]:
    async def collect():
        return [event async for event in events]
    return asyncio.run(collect())


def drain_with_trace(events) -> tuple[list[dict], StudioError | None]:
    """Keep progress already emitted when an actionable authoring error ends a run."""
    async def collect():
        captured = []
        try:
            async for event in events:
                captured.append(event)
        except StudioError as exc:
            return captured, exc
        return captured, None
    return asyncio.run(collect())
def warm_up(model: str) -> dict:
    """Load the chat and embedding models, send one short untimed generation, and report how long it took."""
    started = time.monotonic()
    ollama.warm(model)
    ollama.warm(ollama.embedding_model())
    with httpx.Client(timeout=httpx.Timeout(300.0, connect=3.0), trust_env=False) as client:
        client.post(ollama.endpoint() + "/api/generate", json={"model": model, "prompt": "Reply with OK.", "stream": False, "keep_alive": "30m",
                                                                "options": {"num_predict": 8}}).raise_for_status()
    return {"seconds": round(time.monotonic() - started, 1)}
def wait_for_load(max_load: float, max_wait: float) -> dict:
    """Wait until the 1-minute load average is below ``max_load`` or ``max_wait`` seconds passed."""
    started = time.monotonic()
    while os.getloadavg()[0] >= max_load and time.monotonic() - started < max_wait:
        time.sleep(15)
    return {"max_load": max_load, "waited_seconds": round(time.monotonic() - started), "reached": os.getloadavg()[0] < max_load,
            "load_average": [round(x, 2) for x in os.getloadavg()]}


def attempt_failures(attempt, events: list[dict], ordinal: int = 1) -> list[dict]:
    """Keep each model request's real gate names and details, including guided intent and wording stages."""
    if attempt.kind == 'intent':
        name = 'validate_intent' if ordinal == 1 else 'validate_intent_retry'
    elif attempt.kind == 'wording':
        name = f'validate_wording_{ordinal}'
    else:
        name = f'validate_attempt_{attempt.attempt}'
    event = next((event for event in events if event.get('type') == 'step' and event.get('name') == name and event.get('status') == 'finished'), {})
    names = event.get('failed_checks', [])
    details = event.get('errors', attempt.errors)
    # Preserve diagnostics even if a producer failed to provide matching names;
    # never turn a recorded failure into a pass by truncating with zip().
    return [{'check': names[i] if i < len(names) else 'unclassified', 'detail': detail} for i, detail in enumerate(details)]


def case_row(case: dict, events: list[dict], seconds: float) -> dict:
    draft = events[-1]["draft"]
    attempts = []
    ordinals = Counter()
    for a in draft.attempts:
        ordinals[a.kind] += 1
        attempts.append({**a.model_dump(include={"attempt", "kind", "fields", "model_digest", "seed", "latency_ms", "prompt_tokens", "output_tokens", "proposal", "patch"}),
                         "failed": attempt_failures(a, events, ordinals[a.kind])})
    revision = draft.revisions[-1]
    return {**case, "status": draft.status, "seconds": round(seconds, 1),
            "retrieved": [{"chunk_id": c.chunk_id, "lexical": c.lexical, "semantic": c.semantic, "score": c.score} for c in draft.retrieved],
            "attempts": attempts, "checks": [c.model_dump(include={"name", "passed", "detail"}) for c in revision.validation.checks],
            "flags": [f.model_dump() for f in revision.validation.flags], "notes": revision.notes,
            "family": revision.family.model_dump(mode="json") if revision.family else None}
def tally(rows: list[dict], key: str) -> dict:
    counts: dict = defaultdict(lambda: {"passed": 0, "total": 0})
    for row in rows:
        counts[row[key]]["total"] += 1
        counts[row[key]]["passed"] += row["status"] == "validated"
    return dict(counts)
def summarize(rows: list[dict]) -> dict:
    drafted = [r for r in rows if r["status"] != "error"]
    passed = [r for r in drafted if r["status"] == "validated"]
    seconds = sorted(r["seconds"] for r in drafted)
    def repairs(row: dict) -> int:
        return (sum(a['kind'] == 'repair' for a in row['attempts'])
                + sum(max(0, sum(a['kind'] == kind for a in row['attempts']) - 1) for kind in ('intent', 'wording')))

    return {
        "passed": len(passed), "total": len(rows), "errors": len(rows) - len(drafted),
        "by_split": tally(rows, "split"), "by_objective": tally(rows, "objective_id"), "by_format": tally(rows, "format"),
        "median_seconds": round(statistics.median(seconds), 1) if seconds else None,
        "p90_seconds": round(statistics.quantiles(seconds, n=10, method="inclusive")[8], 1) if len(seconds) > 1 else (seconds[0] if seconds else None),
        "max_seconds": seconds[-1] if seconds else None,
        "passes_by_attempt": {str(n): sum(len(r["attempts"]) == n for r in passed) for n in range(1, max(MAX_ATTEMPTS, GUIDED_MAX_MODEL_CALLS) + 1)},
        "repairs": sum(repairs(r) for r in drafted),
        "passed_after_repair": sum(repairs(r) > 0 for r in passed),
        "failures_by_check": dict(Counter(f["check"] for r in drafted for a in r["attempts"] for f in a["failed"]).most_common()),
        "errors_by_code": dict(Counter(r["error"]["code"] for r in rows if r["status"] == "error")),
    }
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=CASES)
    parser.add_argument("--split", choices=["dev", "held_out", "all"], default="dev")
    parser.add_argument("--case", action="append", help="repeatable case id, for smoke runs")
    parser.add_argument("--model", default=ollama.authoring_model())
    parser.add_argument("--warm", action="store_true", help="one untimed request per model, then wait for the load to settle")
    parser.add_argument("--max-load", type=float, default=2.0, help="with --warm: wait until the 1-minute load average is below this")
    parser.add_argument("--max-wait", type=float, default=1200, help="with --warm: give up waiting after this many seconds")
    parser.add_argument("--stop-below", type=int, help="stop once the passes so far plus the cases left are fewer than this")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    output = args.output or new_output("studio")
    objectives = {o.id: o for o in OBJECTIVES}
    try:
        cases = select_cases(json.loads(args.cases.read_text()), args.split, args.case)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    show = ollama_api("/api/show", {"model": args.model})
    digest = ollama.model_digest(args.model)
    warm = {"warm_up": warm_up(args.model), **wait_for_load(args.max_load, args.max_wait)} if args.warm else None
    started_at, load_start, checkout = datetime.now(timezone.utc), load(), commit()
    families, rows, dropped = demo_families(), [], None
    output.parent.mkdir(parents=True, exist_ok=True)
    for case in cases:
        passed = sum(r["status"] == "validated" for r in rows)
        if args.stop_below and passed + len(cases) - len(rows) < args.stop_below:
            dropped = {"after_cases": len(rows), "needed": args.stop_below}
            print(f"Dropped early after {len(rows)} cases: {passed} passed, {len(cases) - len(rows)} left, {args.stop_below} needed", flush=True)
            break
        objective = objectives[case["objective_id"]]
        started = time.monotonic()
        events, error = drain_with_trace(author(objective, DEFAULT_SOURCE, families, family_id=f"eval.{case['id']}", marks=MARKS[objective.id],
                                                 format=case["format"], brief=case["brief"], model=args.model))
        if error:
            rows.append({**case, "status": "error", "seconds": round(time.monotonic() - started, 1),
                         "error": {"code": error.code, "message": error.message}, "events": events})
            print(f"{case['id']:26} error     {rows[-1]['seconds']:6.1f}s {error.code}: {error.message}", flush=True)
            output.write_text(json.dumps({"complete": False, "model": args.model, "rows": rows}, indent=1, ensure_ascii=False) + "\n")
            continue
        rows.append(case_row(case, events, time.monotonic() - started))
        row = rows[-1]
        print(f"{case['id']:26} {row['status']:9} {row['seconds']:6.1f}s {[(a['kind'], a['fields'], [f['check'] for f in a['failed']]) for a in row['attempts']]}", flush=True)
        output.write_text(json.dumps({"complete": False, "model": args.model, "rows": rows}, indent=1, ensure_ascii=False) + "\n")
    resident = listed(args.model, loaded()) or {}
    tags = listed(args.model, ollama_api("/api/tags").get("models", [])) or {}
    result = {"complete": dropped is None, "planned_cases": len(cases),
        "engine": "pydantic-ai", "pydantic_ai_slim": version("pydantic-ai-slim"), "model": args.model,
        "model_digest": digest, "manifest_digest": tags.get("digest"),
        "details": {k: show.get("details", {}).get(k) for k in ("family", "parameter_size", "quantization_level")},
        "resident_bytes": resident.get("size"), "size_vram": resident.get("size_vram"), "context_length": resident.get("context_length"),
        "max_attempts": max(MAX_ATTEMPTS, GUIDED_MAX_MODEL_CALLS), "temperature": TEMPERATURE,
        "cases_file": str(args.cases.resolve().relative_to(ROOT)) if args.cases.resolve().is_relative_to(ROOT) else str(args.cases),
        "cases_sha256": sha256(args.cases), "split": args.split, "case_filter": args.case,
        "dropped_early": dropped, **summarize(rows),
        "warm": warm, "load_start": load_start, "load_end": load(),
        "started_at": started_at.isoformat(timespec="seconds"), "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **checkout, "hardware": machine(), "acceleration": acceleration(),
        "notes": "Passing means every deterministic gate passed; relevance and wording still need examiner review.",
        "rows": rows,
    }
    output.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    print(f"{args.model}: {result['passed']}/{result['total']} drafts passed every gate; median {result['median_seconds']} s, p90 {result['p90_seconds']} s", flush=True)
    print(f"Report: {output}", flush=True)
if __name__ == "__main__":
    main()
