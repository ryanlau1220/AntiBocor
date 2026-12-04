"""Structural balance objective against the original objective, on synthetic scenarios.

Run from apps/api:  uv run --locked python ../../evals/compiler_balance.py

Each scenario is compiled twice with the same seed and limits: once with the
original objective (exposure first, then multiple-choice count per paper) and once
with ``structural_balance``, which adds spreads of operations, values shown,
multiple-choice count and cognitive levels per objective as a lower tier below
exposure. Reports the solver status (OPTIMAL, FEASIBLE, or the error code if
unknown/infeasible), wall and deterministic time, the objective and CP-SAT's
bound, the cost spent on balance, and the structural flags. Flags are advisory;
this does not measure difficulty or equivalence.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import platform
import sys
import time

from output_paths import new_output

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from antibocor.compiler.booklet import booklet_families  # noqa: E402
from antibocor.compiler.fixtures import demo_families  # noqa: E402
from antibocor.compiler.service import CompilationError, compile_exam  # noqa: E402
from antibocor.compiler.structured import structured_families  # noqa: E402
from antibocor.domain.models import Blueprint, CompileRequest  # noqa: E402
from antibocor.scenarios.presets import PRESETS  # noqa: E402

SCENARIOS = {"quick": [], "booklet": booklet_families(), "structured": structured_families()}


def request(preset: str, balance: bool, deterministic_time_limit: float) -> CompileRequest:
    network = PRESETS[preset].network()
    blueprint = Blueprint.model_validate({**PRESETS[preset].blueprint().model_dump(), "version": 1})
    return CompileRequest(blueprint=blueprint, families=[*demo_families(), *SCENARIOS[preset]], batches=network.batches, storage_sites=network.storage_sites,
                          reserve_storage_site_id=network.reserve_storage_site_id, reserve_count=blueprint.reserve_count, structural_balance=balance,
                          deterministic_time_limit=deterministic_time_limit)


def run(preset: str, balance: bool, limit: float) -> dict:
    started = time.perf_counter()
    try:
        c = compile_exam(request(preset, balance, limit))
    except CompilationError as exc:
        return {"preset": preset, "structural_balance": balance, "status": exc.code, "detail": exc.detail, "wall_seconds": round(time.perf_counter() - started, 3)}
    flags = Counter(flag.check for flag in c.fairness.flags)
    return {"preset": preset, "structural_balance": balance, "status": c.solver_status, "wall_seconds": round(time.perf_counter() - started, 3),
            "solver_seconds": round(c.solver_seconds, 3), "solver_deterministic_time": round(c.solver_deterministic_time, 3), "objective": c.solver_objective,
            "best_bound": c.solver_best_bound, "balance_cost": c.solver_balance_cost, "balance_terms": c.solver_settings.balance_terms,
            "balance_scale": c.solver_settings.balance_scale, "flags": sum(flags.values()), "flags_by_check": dict(flags)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    parser.add_argument("--deterministic-time-limit", type=float, default=10)
    args = parser.parse_args()
    out = args.output or new_output("compiler-balance")
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = [run(preset, balance, args.deterministic_time_limit) for preset in SCENARIOS for balance in (False, True)]
    report = {"machine": {"platform": platform.platform(), "cpus": os.cpu_count(), "load_average": os.getloadavg()}, "seed": 42, "rows": rows}
    out.write_text(json.dumps(report, indent=2) + "\n")
    for row in rows:
        print(row)
    print(out)


if __name__ == "__main__":
    main()
