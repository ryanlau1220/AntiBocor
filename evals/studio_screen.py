"""Screen the pre-registered Studio authoring models, apply the switch rule, and optionally run the real-inference demo.
Run from apps/api on a database of its own:
  POSTGRES_DB=antibocor_eval_studio5 ARTIFACT_DIR=/tmp/antibocor-eval-studio5 uv run python ../../evals/studio_screen.py --tag v5 --demo
The models run in the order docs/decisions.md pre-registers, one at a time:
each is pulled when Ollama lacks it, runs the 16 dev cases through studio.py
(warmed, no load wait), and is unloaded. An alternative stops early once it
cannot reach qwen3:8b's dev gate passes. qwen3:8b and the best alternative
that was not dropped (most passes, then the lower median) then run the 8
held-out cases. The switch rule is applied on dev plus held-out for gate
passes and median time; the blinded-usable criterion comes from the later
review and is recorded as pending. The summary goes to
studio-results/screening-<tag>.json. With --demo, studio_demo.py --save runs
with the model that had the most full-set passes (ties keep qwen3:8b), and
once more on the objective where that model passed most only if the first
demo exits 1.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import httpx
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "apps" / "api"))
from antibocor.studio import ollama  # noqa: E402
from provenance import acceleration, commit, listed, load, machine, ollama_api  # noqa: E402
MODELS = ["qwen3:8b", "qwen3:4b", "qwen2.5:7b", "gemma3:4b", "llama3.1:8b"]  # pre-registered order; the first is the default
BASELINE = MODELS[0]
RESULTS = HERE / "studio-results"
DEMO_OBJECTIVE = "measurement.motion"  # studio_demo.py's default
RULE = ("The default changes only if the best screened alternative, on the full 24 cases, has at least qwen3:8b's gate passes, "
        "at least its blinded-usable count, and a median draft time at least 20% lower.")
def slug(model: str) -> str:
    return model.replace(":", "-")
def pull(model: str) -> bool:
    """Pull ``model`` through the Ollama API when it is not installed; True when it was pulled."""
    if listed(model, ollama_api("/api/tags").get("models", [])):
        return False
    print(f"pulling {model}", flush=True)
    with httpx.Client(timeout=httpx.Timeout(3600.0, connect=3.0), trust_env=False) as client:
        client.post(ollama.endpoint() + "/api/pull", json={"model": model, "stream": False}).raise_for_status()
    return True
def unload(model: str) -> None:
    """Free the model's memory before the next one loads; a failure only means the next load competes for it."""
    try:
        with httpx.Client(timeout=httpx.Timeout(60.0, connect=3.0), trust_env=False) as client:
            client.post(ollama.endpoint() + "/api/generate", json={"model": model, "keep_alive": 0}).raise_for_status()
    except httpx.HTTPError as exc:
        print(f"unload {model} failed: {exc}", flush=True)
def run(model: str, split: str, tag: str, stop_below: int | None) -> dict:
    """One studio.py run as a subprocess; its result file's summary."""
    output = RESULTS / f"{slug(model)}-{tag}-{split.replace('_', '-')}.json"
    command = [sys.executable, str(HERE / "studio.py"), "--model", model, "--split", split, "--warm", "--max-wait", "0", "--output", str(output)]
    if stop_below:
        command += ["--stop-below", str(stop_below)]
    print(" ".join(command), flush=True)
    exit_code = subprocess.run(command, check=False).returncode
    result = json.loads(output.read_text()) if output.exists() else {}
    keys = ("complete", "passed", "total", "errors", "median_seconds", "p90_seconds", "max_seconds", "dropped_early", "failures_by_check", "by_format",
            "model_digest", "manifest_digest", "details", "size_vram", "resident_bytes", "load_start", "load_end", "commit", "dirty")
    return {"file": str(output.relative_to(ROOT)), "exit_code": exit_code, **{k: result.get(k) for k in keys}, "rows": result.get("rows", [])}
def full(runs: list[dict]) -> dict:
    """Gate passes and median draft seconds over a model's dev and held-out rows."""
    rows = [r for run in runs for r in run["rows"]]
    seconds = [r["seconds"] for r in rows if r["status"] != "error"]
    return {"passed": sum(r["status"] == "validated" for r in rows), "total": len(rows), "median_seconds": round(statistics.median(seconds), 1) if seconds else None}
def fallback_objective(rows: list[dict]) -> str | None:
    """The objective where the rows passed most: formats with a pass first, then passes, then an objective other than the demo's default."""
    scores: dict[str, tuple[set, int]] = {}
    for row in rows:
        formats, passes = scores.get(row["objective_id"], (set(), 0))
        if row["status"] == "validated":
            formats, passes = formats | {row["format"]}, passes + 1
        scores[row["objective_id"]] = (formats, passes)
    if not scores:
        return None
    return max(scores, key=lambda o: (len(scores[o][0]), scores[o][1], o != DEMO_OBJECTIVE))
def demo(model: str, output: Path, objective: str | None) -> dict:
    command = [sys.executable, str(HERE / "studio_demo.py"), "--save", "--output", str(output)] + (["--objective", objective] if objective else [])
    print(f"OLLAMA_MODEL={model} " + " ".join(command), flush=True)
    exit_code = subprocess.run(command, env={**os.environ, "OLLAMA_MODEL": model}, check=False).returncode
    return {"model": model, "objective": objective or DEMO_OBJECTIVE, "file": str(output.relative_to(ROOT)), "exit_code": exit_code}
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", required=True, help="result file suffix, e.g. v5")
    parser.add_argument("--demo", action="store_true", help="then run studio_demo.py --save with the chosen model (at most twice)")
    args = parser.parse_args()
    if os.environ.get("POSTGRES_DB", "antibocor") == "antibocor":
        raise SystemExit("Set POSTGRES_DB to a database of its own; studio_demo.py resets the scenario.")
    RESULTS.mkdir(exist_ok=True)
    output = RESULTS / f"screening-{args.tag}.json"
    summary = {"tag": args.tag, "models": MODELS, "rule": RULE, "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **commit(),
               "hardware": machine(), "load_start": load(), "runs": {}}

    def save() -> None:
        runs = {m: {split: {k: v for k, v in r.items() if k != "rows"} for split, r in by_split.items()} for m, by_split in summary["runs"].items()}
        output.write_text(json.dumps({**summary, "runs": runs}, indent=1, ensure_ascii=False) + "\n")
    bar = None
    for model in MODELS:
        try:
            pulled = pull(model)
        except httpx.HTTPError as exc:
            summary["runs"][model] = {"dev": {"error": f"pull failed: {exc}", "complete": False, "passed": None, "dropped_early": None, "rows": []}}
            save()
            continue
        stop_below = bar if model != BASELINE and bar and bar >= 1 else None
        summary["runs"][model] = {"dev": {**run(model, "dev", args.tag, stop_below), "pulled": pulled, "stop_below": stop_below}}
        unload(model)
        if model == BASELINE:
            bar = summary["runs"][model]["dev"]["passed"] or 0
        save()
    alternatives = [m for m in MODELS[1:] if summary["runs"][m]["dev"]["complete"] and not summary["runs"][m]["dev"]["dropped_early"]]
    best = max(alternatives, key=lambda m: (summary["runs"][m]["dev"]["passed"], -(summary["runs"][m]["dev"]["median_seconds"] or float("inf"))), default=None)
    for model in [BASELINE, *([best] if best else [])]:
        summary["runs"][model]["held_out"] = run(model, "held_out", args.tag, None)
        unload(model)
        save()
    totals = {m: full(list(summary["runs"][m].values())) for m in [BASELINE, *([best] if best else [])]}
    switch = None
    if best:
        base, alt = totals[BASELINE], totals[best]
        faster = bool(base["median_seconds"] and alt["median_seconds"] is not None and alt["median_seconds"] <= 0.8 * base["median_seconds"])
        switch = {"candidate": best, "gate_passes": alt["passed"] >= base["passed"], "median_20_percent_lower": faster,
                  "blinded_usable": "pending: applied after the blinded review"}
    demo_model = best if best and totals[best]["passed"] > totals[BASELINE]["passed"] else BASELINE
    summary.update({"best_alternative": best, "full": totals, "switch": switch, "demo_model": demo_model,
                    "demo_objective_fallback": fallback_objective([r for run in summary["runs"][demo_model].values() for r in run["rows"]])})
    save()
    if args.demo:
        demos = [demo(demo_model, RESULTS / f"demo-{args.tag}-1.json", None)]
        if demos[0]["exit_code"] == 1:
            demos.append(demo(demo_model, RESULTS / f"demo-{args.tag}-2.json", summary["demo_objective_fallback"]))
        summary["demos"] = demos
    summary.update({"finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "load_end": load(), "acceleration": acceleration()})
    save()
    print(json.dumps({k: summary.get(k) for k in ("full", "switch", "demo_model", "demo_objective_fallback", "demos")}, indent=1), flush=True)
if __name__ == "__main__":
    main()
