"""Measure Studio authoring against a local Ollama model on the fixed case set.
Run from apps/api:  uv run python ../../evals/studio.py --model qwen3:8b --screen --negative --warm --output ../../artifacts/evals/screen.json
Modes: `run` (default), `plan` (list cases for a manual browser run), `report` (score the drafts an owner made in the browser, see authoring_quality.py).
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
from authoring_quality import quality, summarize_quality
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))
from antibocor.compiler.fixtures import MARKS, OBJECTIVES, demo_families  # noqa: E402
from antibocor.studio import StudioError, ollama  # noqa: E402
from antibocor.studio.local import author  # noqa: E402
from antibocor.studio.pipeline import MAX_ATTEMPTS as STAGE_ATTEMPTS, TEMPERATURE  # noqa: E402
from antibocor.studio.sources import DEFAULT_SOURCE  # noqa: E402
from provenance import acceleration, commit, listed, load, loaded, machine, ollama_api, sha256  # noqa: E402
CASES = Path(__file__).resolve().parent / "studio_cases.json"
NEGATIVE = Path(__file__).resolve().parent / "studio_negative_cases.json"
# The balanced dev screen: two cases per objective, one numeric and one multiple choice; screened before the full 16 dev cases.
SCREEN = ["dev-linear-numeric-1", "dev-linear-mcq-1", "dev-variation-numeric-1", "dev-variation-mcq-1", "dev-money-numeric-2", "dev-money-mcq-1",
          "dev-motion-numeric-1", "dev-motion-mcq-2"]
MAX_REQUESTS = sum(STAGE_ATTEMPTS.values())  # two intent and two wording requests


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
    name = ('validate_intent' if ordinal == 1 else 'validate_intent_retry') if attempt.kind == 'intent' else f'validate_wording_{ordinal}'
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
        attempts.append({**a.model_dump(include={"attempt", "kind", "fields", "model_digest", "seed", "latency_ms", "prompt_tokens", "output_tokens", "proposal", "provenance"}),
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
        return sum(max(0, sum(a['kind'] == kind for a in row['attempts']) - 1) for kind in ('intent', 'wording'))

    return {
        "passed": len(passed), "total": len(rows), "errors": len(rows) - len(drafted),
        "by_split": tally(rows, "split"), "by_objective": tally(rows, "objective_id"), "by_format": tally(rows, "format"),
        "median_seconds": round(statistics.median(seconds), 1) if seconds else None,
        "p90_seconds": round(statistics.quantiles(seconds, n=10, method="inclusive")[8], 1) if len(seconds) > 1 else (seconds[0] if seconds else None),
        "max_seconds": seconds[-1] if seconds else None,
        "passes_by_attempt": {str(n): sum(len(r["attempts"]) == n for r in passed) for n in range(1, MAX_REQUESTS + 1)},
        "repairs": sum(repairs(r) for r in drafted),
        "passed_after_repair": sum(repairs(r) > 0 for r in passed),
        "failures_by_check": dict(Counter(f["check"] for r in drafted for a in r["attempts"] for f in a["failed"]).most_common()),
        "errors_by_code": dict(Counter(r["error"]["code"] for r in rows if r["status"] == "error")),
    }
def selected(args) -> list[dict]:
    """The cases of the run: the screen, a split or named cases, then the negative cases when asked."""
    cases = json.loads(args.cases.read_text())
    if args.screen:
        cases = select_cases(cases, "dev", SCREEN)
        cases.sort(key=lambda case: SCREEN.index(case["id"]))
    else:
        cases = select_cases(cases, args.split, args.case)
    return [*cases, *json.loads(NEGATIVE.read_text())] if args.negative else cases


def examiner_edits(draft) -> int:
    return sum(revision.author == "examiner" for revision in draft.revisions)


def rows_from_api(cases: list[dict], base: str) -> list[dict]:
    """Rows for drafts an owner generated through the browser in a running app: the newest draft per case with client-reported attempts.

    Cases are matched by objective, format and brief. Seconds are the run's wall time from /api/studio/runs when the
    server still holds it; once it expires, end-to-end latency is unknown, not the sum of model-only latencies.
    """
    from antibocor.studio.drafts import Draft
    with httpx.Client(base_url=base, timeout=30.0, trust_env=False) as client:
        drafts = [Draft.model_validate(d) for d in client.get("/api/drafts").json()]  # newest first
        runs = {r["draft_id"]: r for r in client.get("/api/studio/runs").json() if r["draft_id"]}
    rows = []
    for case in cases:
        draft = next((d for d in drafts if (d.objective_id, d.format, d.brief) == (case["objective_id"], case["format"], case["brief"])
                      and d.attempts and d.attempts[0].provenance == "client_reported"), None)
        if draft is None:
            rows.append({**case, "status": "not_run", "seconds": 0, "attempts": [], "checks": [], "flags": [], "family": None})
            continue
        run = runs.get(draft.id)
        seconds = (datetime.fromisoformat(run["updated_at"]) - datetime.fromisoformat(run["created_at"])).total_seconds() if run else None
        row = case_row(case, [{"type": "result", "draft": draft}], seconds if seconds is not None else 0)
        row["seconds"] = round(seconds, 1) if seconds is not None else None
        row["examiner_edits"] = examiner_edits(draft)
        row["models"] = sorted({a.model for a in draft.attempts})
        row["test_fixture"] = any(a.model.startswith("mock:") for a in draft.attempts)
        row["quality"] = quality(row)
        rows.append(row)
    return rows


def plan(cases: list[dict]) -> None:
    """The owner's checklist for the browser run: each case as it must be entered in the Studio."""
    print(f"{'id':26} {'objective':22} {'format':16} brief")
    for case in cases:
        print(f"{case['id']:26} {case['objective_id']:22} {case['format']:16} {case['brief']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="mode run: author the cases; plan: list them for a manual browser run; report: score drafts made in a running app")
    parser.add_argument("mode", nargs="?", choices=["run", "plan", "report"], default="run")
    parser.add_argument("--cases", type=Path, default=CASES)
    parser.add_argument("--split", choices=["dev", "held_out", "all"], default="dev")
    parser.add_argument("--screen", action="store_true", help="the balanced 8-case dev screen; overrides --split and --case")
    parser.add_argument("--negative", action="store_true", help="add the unsupported and scenario-stale cases")
    parser.add_argument("--executor", choices=["ollama", "staged"], default="ollama",
                        help="ollama: the production executor; staged: the staged contract with Ollama standing in for the browser worker (not WebGPU)")
    parser.add_argument("--api", default="http://127.0.0.1:8000", help="report mode: the running app that holds the browser-generated drafts")
    parser.add_argument("--case", action="append", help="repeatable case id, for smoke runs")
    parser.add_argument("--model", default=ollama.authoring_model())
    parser.add_argument("--warm", action="store_true", help="one untimed request per model, then wait for the load to settle")
    parser.add_argument("--max-load", type=float, default=2.0, help="with --warm: wait until the 1-minute load average is below this")
    parser.add_argument("--max-wait", type=float, default=1200, help="with --warm: give up waiting after this many seconds")
    parser.add_argument("--stop-below", type=int, help="stop once the passes so far plus the cases left are fewer than this")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        cases = selected(args)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    if args.mode == "plan":
        return plan(cases)
    output = args.output or new_output("studio")
    output.parent.mkdir(parents=True, exist_ok=True)
    objectives = {o.id: o for o in OBJECTIVES}
    if args.mode == "report":
        rows = rows_from_api(cases, args.api)
        output.write_text(json.dumps({"complete": all(r["status"] != "not_run" for r in rows), "executor": "browser (client-reported)", "api": args.api, "rows": rows,
                                      "quality": summarize_quality(rows), **commit()}, indent=1, ensure_ascii=False) + "\n")
        print(json.dumps(summarize_quality(rows), indent=1)[:2000])
        print(f"Report: {output}", flush=True)
        return
    if args.executor == "staged":
        import staged_executor  # needs the API's database: imported only here
        staged_executor.require_evaluation_database(staged_executor.db.engine.url.database)
    show = ollama_api("/api/show", {"model": args.model})
    digest = ollama.model_digest(args.model)
    warm = {"warm_up": warm_up(args.model), **wait_for_load(args.max_load, args.max_wait)} if args.warm else None
    started_at, load_start, checkout = datetime.now(timezone.utc), load(), commit()
    families, rows, dropped = demo_families(), [], None
    for case in cases:
        passed = sum(r["status"] == "validated" for r in rows)
        if args.stop_below and passed + len(cases) - len(rows) < args.stop_below:
            dropped = {"after_cases": len(rows), "needed": args.stop_below}
            print(f"Dropped early after {len(rows)} cases: {passed} passed, {len(cases) - len(rows)} left, {args.stop_below} needed", flush=True)
            break
        objective = objectives[case["objective_id"]]
        started = time.monotonic()
        stale = None
        if args.executor == "staged":
            try:
                events, stale = staged_executor.run_case(case, args.model, digest)
                error = None
            except StudioError as exc:
                events, error = [], exc
        elif case.get("kind", "").startswith("stale"):
            rows.append({**case, "status": "not_applicable", "seconds": 0, "note": "Scenario-stale cases run only with --executor staged."})
            continue
        else:
            events, error = drain_with_trace(author(objective, DEFAULT_SOURCE, families, family_id=f"eval.{case['id']}", marks=MARKS[objective.id],
                                                     format=case["format"], brief=case["brief"], model=args.model))
        seconds = round(time.monotonic() - started, 1)
        if error:
            rows.append({**case, "status": "error", "seconds": seconds, "error": {"code": error.code, "message": error.message}, "events": events})
            print(f"{case['id']:26} error     {seconds:6.1f}s {error.code}: {error.message}", flush=True)
        elif stale:
            rows.append({**case, "status": "stale", "stale": True, "seconds": seconds, "rejection": stale, "attempts": [], "checks": [], "flags": [], "family": None})
            print(f"{case['id']:26} stale     {seconds:6.1f}s {stale['code']}", flush=True)
        else:
            row = case_row(case, events, seconds)
            row["quality"] = quality(row)
            rows.append(row)
            print(f"{case['id']:26} {row['status']:9} {row['seconds']:6.1f}s {[(a['kind'], [f['check'] for f in a['failed']]) for a in row['attempts']]}", flush=True)
        output.write_text(json.dumps({"complete": False, "model": args.model, "executor": args.executor, "rows": rows}, indent=1, ensure_ascii=False) + "\n")
    resident = listed(args.model, loaded()) or {}
    tags = listed(args.model, ollama_api("/api/tags").get("models", [])) or {}
    scored = [r for r in rows if r.get("kind") is None]
    result = {"complete": dropped is None, "planned_cases": len(cases), "executor": args.executor,
        "executor_note": ("Ollama through the staged contract as a stand-in for the browser worker; not WebGPU." if args.executor == "staged" else "Production Ollama executor; acceleration is recorded separately."),
        "engine": "pydantic-ai" if args.executor == "ollama" else "ollama /api/chat", "pydantic_ai_slim": version("pydantic-ai-slim"), "model": args.model,
        "model_digest": digest, "manifest_digest": tags.get("digest"),
        "details": {k: show.get("details", {}).get(k) for k in ("family", "parameter_size", "quantization_level")},
        "resident_bytes": resident.get("size"), "size_vram": resident.get("size_vram"), "context_length": resident.get("context_length"),
        "max_attempts": MAX_REQUESTS, "temperature": TEMPERATURE,
        "cases_file": str(args.cases.resolve().relative_to(ROOT)) if args.cases.resolve().is_relative_to(ROOT) else str(args.cases),
        "cases_sha256": sha256(args.cases), "negative_cases_sha256": sha256(NEGATIVE) if args.negative else None, "split": "screen" if args.screen else args.split,
        "case_filter": args.case, "dropped_early": dropped, **summarize(scored), "quality": summarize_quality(rows),
        "warm": warm, "load_start": load_start, "load_end": load(),
        "started_at": started_at.isoformat(timespec="seconds"), "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **checkout, "hardware": machine(), "acceleration": acceleration(),
        "notes": "Passing means every deterministic gate passed; relevance and wording still need examiner review (studio_review.py). Metrics are separate; see authoring_quality.py.",
        "rows": rows,
    }
    output.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    print(f"{args.model}: {result['passed']}/{result['total']} drafts passed every gate; median {result['median_seconds']} s, p90 {result['p90_seconds']} s", flush=True)
    print(f"Report: {output}", flush=True)
if __name__ == "__main__":
    main()
