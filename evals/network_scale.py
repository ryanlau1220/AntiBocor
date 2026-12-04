"""Compiler scale on generated networks: how many batches the demo inventory supports.

Run from apps/api:  uv run --locked python ../../evals/network_scale.py

Compiles the quick blueprint against seeded synthetic networks of growing size,
once with no family shared between papers and once with one shared family
allowed. Needs no database. Synthetic networks and the 24 demonstration
families; solver times depend on the machine and its load.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import platform
import sys
import time

from output_paths import new_output

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from antibocor.compiler.fixtures import demo_families  # noqa: E402
from antibocor.compiler.service import CompilationError, compile_exam  # noqa: E402
from antibocor.domain.models import Blueprint, CompileRequest  # noqa: E402
from antibocor.scenarios.generator import NetworkGenerator, generate_network  # noqa: E402
from antibocor.scenarios.presets import PRESETS  # noqa: E402

SEED = 7
# (storage sites, batches per site): 3, 6, 12, 24 and 48 batches.
SIZES = [(3, 1), (3, 2), (6, 2), (8, 3), (12, 4)]
SHARED_FAMILIES = [0, 1]


def run(storage_sites: int, batches_per_site: int, max_shared_families: int) -> dict:
    params = NetworkGenerator(seed=SEED, storage_sites=storage_sites, batches_per_site=batches_per_site, centres_per_batch=3, min_candidates=100, max_candidates=1200)
    network = generate_network(params)
    content = PRESETS["quick"].blueprint()
    blueprint = Blueprint.model_validate({**content.model_dump(), "max_shared_families": max_shared_families})
    request = CompileRequest(blueprint=blueprint, families=demo_families(), batches=network.batches, storage_sites=network.storage_sites,
                             reserve_storage_site_id=network.reserve_storage_site_id, reserve_count=blueprint.reserve_count)
    row = {"generator": params.model_dump(), "max_shared_families": max_shared_families, "batches": len(network.batches),
           "papers": len(network.batches) + blueprint.reserve_count, "candidates": sum(batch.candidate_count for batch in network.batches)}
    started = time.perf_counter()
    try:
        compilation = compile_exam(request)
    except CompilationError as exc:
        return {**row, "wall_seconds": round(time.perf_counter() - started, 3), "status": exc.code, "detail": exc.detail, "shortages": exc.shortages, "solver_seconds": None, "solver_deterministic_time": None}
    return {**row, "wall_seconds": round(time.perf_counter() - started, 3), "status": compilation.solver_status, "detail": None, "shortages": [], "solver_seconds": round(compilation.solver_seconds, 3),
            "solver_deterministic_time": round(compilation.solver_deterministic_time, 3)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, help="output JSON path; defaults to a timestamped artifact")
    args = parser.parse_args()
    out = args.output or new_output("network-scale")
    out.parent.mkdir(parents=True, exist_ok=True)
    load_start = os.getloadavg()
    rows = []
    for storage_sites, batches_per_site in SIZES:
        for shared in SHARED_FAMILIES:
            row = run(storage_sites, batches_per_site, shared)
            rows.append(row)
            solver = f"solver {row['solver_seconds']:.3f} s, deterministic {row['solver_deterministic_time']:.3f}" if row["solver_seconds"] is not None else f"{len(row['shortages'])} shortages"
            print(f"{row['batches']:3} batches {row['papers']:3} papers shared<={shared}: {row['status']:16} wall {row['wall_seconds']:.3f} s, {solver}")
    out.write_text(json.dumps({"rows": rows, "seed": SEED, "machine": {"python": platform.python_version(), "platform": platform.platform(),
                                                                      "processor": platform.processor(), "cpus": os.cpu_count(),
                                                                      "load_average_start": load_start, "load_average_end": os.getloadavg()},
                               "notes": "Synthetic generated networks and demonstration families; solver times depend on the machine and its load."}, indent=1))
    print(f"Report: {out}")


if __name__ == "__main__":
    main()
