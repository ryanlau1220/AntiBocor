"""Real-inference acceptance: draft a numeric and a multiple-choice family with the local model, approve both through the API and compile them onto papers.
Run from apps/api on a database of its own (it resets the scenario):
  POSTGRES_DB=antibocor_ai_studio ARTIFACT_DIR=/tmp/antibocor-ai-studio-artifacts uv run python ../../evals/studio_demo.py \
      --output ../../evals/studio-demo-results.json
It drives the FastAPI app in process (TestClient) with the real Ollama: reset,
then for each format up to three Studio runs on the given objective until one
draft passes every gate (all tries are recorded), approval of the current
version, a compile that excludes enough fixture families of the objective that
the approved AI families must appear, and the family library afterwards. With
--save it writes the approved drafts to apps/api/antibocor/studio/pregenerated/,
which reset seeds as labelled pre-generated drafts. Exits 1 when a format
produced no approvable draft or an AI family is missing from the papers.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))
from fastapi.testclient import TestClient  # noqa: E402
from antibocor.api.main import app  # noqa: E402
from antibocor.compiler.fixtures import demo_families  # noqa: E402
from antibocor.studio import ollama  # noqa: E402
from antibocor.studio.drafts import PREGENERATED  # noqa: E402
from provenance import acceleration, commit, load, machine  # noqa: E402
AGENT = {"state": {}, "messages": [], "tools": [], "context": []}
TRIES = 3
FORMS = 5  # 3 batches and 2 reserves, each needing a different family per objective
def events(response) -> list[dict]:
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
def studio_run(client: TestClient, objective_id: str, format: str, brief: str) -> dict:
    started = time.monotonic()
    response = client.post("/api/agents/studio/run", json={**AGENT, "threadId": "demo", "runId": f"{format}-{time.time_ns()}",
                                                          "forwardedProps": {"objective_id": objective_id, "format": format, "brief": brief}})
    stream = events(response)
    finished = stream[-1] if stream else {}
    record = {"format": format, "objective_id": objective_id, "brief": brief, "seconds": round(time.monotonic() - started, 1), "http_status": response.status_code}
    if finished.get("type") != "RUN_FINISHED":
        return {**record, "status": "error", "error": finished}
    draft = client.get(f"/api/drafts/{finished['result']['draft_id']}").json()
    return {**record, "status": draft["status"], "draft_id": draft["id"], "family_id": draft["family_id"],
            "attempts": [{k: a[k] for k in ("attempt", "kind", "fields", "model", "model_digest", "latency_ms", "prompt_tokens", "output_tokens", "errors")} for a in draft["attempts"]],
            "notes": draft["revisions"][-1]["notes"], "flags": draft["revisions"][-1]["validation"]["flags"]}
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--objective", default="measurement.motion")
    parser.add_argument("--numeric-brief", default="A train runs between two towns at a constant speed; the candidate finds the journey time in hours.")
    parser.add_argument("--choice-brief", default="A swimmer completes a number of pool lengths in a given time; the candidate finds the average speed in m/s.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--save", action="store_true", help="write the approved drafts to the pre-generated directory")
    args = parser.parse_args()
    if os.environ.get("POSTGRES_DB", "antibocor") == "antibocor":
        raise SystemExit("Set POSTGRES_DB to a database of its own; this script resets the scenario.")
    started_at, load_start, checkout = datetime.now(timezone.utc), load(), commit()
    model = ollama.authoring_model()
    tries, approved = [], {}
    with TestClient(app) as client:
        client.post("/api/reset").raise_for_status()
        for format, brief in (("numeric", args.numeric_brief), ("multiple_choice", args.choice_brief)):
            for _ in range(TRIES):
                tries.append(studio_run(client, args.objective, format, brief))
                print(f"{format:15} {tries[-1]['status']:9} {tries[-1]['seconds']:6.1f}s {[(a['kind'], a['errors']) for a in tries[-1].get('attempts', [])]}", flush=True)
                if tries[-1]["status"] == "validated":
                    break
            if tries[-1]["status"] != "validated":
                continue
            draft = client.get(f"/api/drafts/{tries[-1]['draft_id']}").json()
            response = client.post(f"/api/drafts/{draft['id']}/approve", json={"version": draft["revisions"][-1]["version"]})
            approved[format] = {"draft_id": draft["id"], "family_id": draft["family_id"], "approval_status": response.status_code, "approval": response.json()}
            print(f"{format:15} approve -> {response.status_code}", flush=True)
        ai_ids = [a["family_id"] for a in approved.values() if a["approval_status"] == 200]
        fixtures = [f.family_id for f in demo_families() if f.objective_id == args.objective]
        excluded = fixtures[: max(0, len(fixtures) + len(ai_ids) - FORMS)]
        compiled = client.post("/api/compile", json={"excluded_family_ids": excluded})
        compilation = compiled.json()
        placed = {fid: sorted(form["id"] for form in compilation.get("forms", []) for item in form["instances"] if item["family_id"] == fid) for fid in ai_ids}
        library = client.get("/api/families", params={"objective_id": args.objective}).json()
        drafts = {a["draft_id"]: client.get(f"/api/drafts/{a['draft_id']}").json() for a in approved.values()}
    statuses = {e["family_id"]: e["status"] for e in library["families"] if e["family_id"] in ai_ids}
    ok = set(approved) == {"numeric", "multiple_choice"} and len(ai_ids) == 2 and compiled.status_code == 200 and all(placed.values())
    result = {
        "ok": ok, "objective_id": args.objective, "model": model, "model_digest": ollama.model_digest(model),
        "embedding_model": ollama.embedding_model(), "embedding_digest": ollama.model_digest(ollama.embedding_model()),
        "tries": tries, "approved": approved, "compile": {"http_status": compiled.status_code, "compilation_id": compilation.get("id"), "excluded_family_ids": excluded,
                                                           "forms_with_ai_family": placed},
        "library_status": statuses,
        "started_at": started_at.isoformat(timespec="seconds"), "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **checkout, "hardware": machine(), "acceleration": acceleration(), "load_start": load_start, "load_end": load(),
    }
    args.output.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    if args.save and ok:
        PREGENERATED.mkdir(exist_ok=True)
        for format, entry in approved.items():
            (PREGENERATED / f"{args.objective.split('.')[1]}-{format.replace('_', '-')}.json").write_text(
                json.dumps(drafts[entry["draft_id"]], indent=1, ensure_ascii=False) + "\n")
    print(f"ok={ok}; placed {placed}; library {statuses}; report {args.output}", flush=True)
    raise SystemExit(0 if ok else 1)
if __name__ == "__main__":
    main()
