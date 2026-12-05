"""API-level compile timings per scenario, including real PDF generation and the payload the web app renders.

Run from apps/api:  uv run --locked python ../../evals/compiler_scale_api.py

Needs PostgreSQL (./manage.sh db-up). It creates and drops its own database and
artifact directory and never touches the application's. Each scenario is created
from a synthetic preset, activated and compiled through the FastAPI app in
process. Times are wall seconds on this machine and depend on its load. The
browser render time is measured separately by the Playwright specs.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import sys
import tempfile
import time
import uuid

os.environ["POSTGRES_DB"] = f"antibocor_scale_{uuid.uuid4().hex[:10]}"
os.environ["ARTIFACT_DIR"] = tempfile.mkdtemp(prefix="antibocor-scale-")
os.environ["OLLAMA_URL"] = "http://127.0.0.1:1"
from output_paths import new_output  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
import pypdfium2 as pdfium  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from antibocor.api import state  # noqa: E402
from antibocor.api.main import app  # noqa: E402
from antibocor.persistence import db  # noqa: E402

SCENARIOS = [
    ("quick", {"preset": "quick"}), ("booklet", {"preset": "booklet"}), ("structured", {"preset": "structured"}), ("state", {"preset": "state"}), ("national", {"preset": "national"}),
    ("generated-24-batches", {"preset": "generated", "generator": {"seed": 7, "storage_sites": 8, "batches_per_site": 3, "centres_per_batch": 3, "min_candidates": 100, "max_candidates": 1200}}),
]


def timed(call):
    started = time.perf_counter()
    response = call()
    return response, round(time.perf_counter() - started, 3)


def measure(client: TestClient, name: str, body: dict, balance: bool, limit: float) -> dict:
    created = client.post("/api/scenarios", json={"name": name, **body}).json()
    client.post(f"/api/scenarios/{created['id']}/activate").raise_for_status()
    response, seconds = timed(lambda: client.post("/api/compile", json={"structural_balance": balance, "deterministic_time_limit": limit}))
    row = {"scenario": name, "structural_balance": balance, "compile_http_seconds": seconds, "http_status": response.status_code}
    if response.status_code != 200:
        detail = response.json()["detail"]
        return {**row, "code": detail["code"] if isinstance(detail, dict) else None, "message": detail["message"] if isinstance(detail, dict) else detail}
    compilation = response.json()
    form = compilation["forms"][0]["id"]
    scenario, scenario_seconds = timed(lambda: client.get("/api/scenario"))
    paper, paper_seconds = timed(lambda: client.get(f"/api/forms/{form}/paper"))
    scheme = client.get(f"/api/forms/{form}/marking-scheme")
    report, report_seconds = timed(lambda: client.get(f"/api/forms/{form}/validation-report"))
    package, package_seconds = timed(lambda: client.get(f"/api/compilations/{compilation['id']}/package"))
    document = pdfium.PdfDocument(paper.content)
    pages = len(document)
    document.close()
    return {**row, "solver_status": compilation["solver_status"], "solver_seconds": round(compilation["solver_seconds"], 3), "solver_deterministic_time": round(compilation["solver_deterministic_time"], 3),
            "solver_objective": compilation["solver_objective"], "solver_best_bound": compilation["solver_best_bound"], "papers": len(compilation["forms"]),
            "questions_per_paper": len(compilation["forms"][0]["instances"]), "paper_pages": pages, "paper_bytes": len(paper.content), "marking_scheme_bytes": len(scheme.content),
            "scenario_payload_seconds": scenario_seconds, "scenario_payload_bytes": len(scenario.content), "paper_fetch_seconds": paper_seconds, "validation_report_seconds": report_seconds,
            "package_seconds": package_seconds, "package_bytes": len(package.content), "fairness_flags": len(compilation["fairness"]["flags"])}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    parser.add_argument("--deterministic-time-limit", type=float, default=10)
    args = parser.parse_args()
    out = args.output or new_output("compiler-scale-api")
    db.create_database()
    try:
        db.migrate()
        with db.lock, db.Session() as session:
            state.reset_database(session)
        rows = []
        with TestClient(app) as client:
            for name, body in SCENARIOS:
                for balance in (False, True):
                    row = measure(client, name, body, balance, args.deterministic_time_limit)
                    rows.append(row)
                    print(row, flush=True)
    finally:
        db.engine.dispose()
        db.drop_database()
    out.write_text(json.dumps({"machine": {"platform": platform.platform(), "cpus": os.cpu_count(), "load_average": os.getloadavg()}, "rows": rows}, indent=2) + "\n")
    print(out)


if __name__ == "__main__":
    main()
