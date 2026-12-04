"""Dependency exposure: isolated variants versus one paper shared by every centre.

Run from the repository root:  apps/api/.venv/bin/python evals/containment.py
For every confirmable scope on every primary paper, counts the candidates whose
paper carries the exposed content. The shared-paper baseline is the same
request compiled with mode="shared", which gives every batch its own copy of
one common paper. Dependency counts, not observed leak spread or resits.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from output_paths import new_output

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from antibocor.compiler.fixtures import demo_request  # noqa: E402
from antibocor.compiler.service import compile_exam  # noqa: E402
from antibocor.recovery.service import impact  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, help="output JSON path; defaults to a timestamped artifact")
    args = parser.parse_args()
    out = args.output or new_output("containment")
    out.parent.mkdir(parents=True, exist_ok=True)
    isolated = compile_exam(demo_request())
    request = demo_request()
    request.mode = "shared"
    shared = compile_exam(request)
    common = next(f for f in shared.forms if not f.is_reserve)
    rows = []
    for form in (f for f in isolated.forms if not f.is_reserve):
        scopes = [("instance", form.instances[0].id), ("family", form.instances[0].family_id), ("batch", form.batch_id), ("storage_site", form.storage_site_id)]
        for scope, target in scopes:
            ours = impact(isolated, scope, target)
            baseline_target = {"instance": common.instances[0].id, "family": common.instances[0].family_id, "batch": form.batch_id, "storage_site": form.storage_site_id}[scope]
            theirs = impact(shared, scope, baseline_target)
            rows.append({"paper": form.batch_id, "scope": scope, "isolated_candidates": ours["affected_candidate_count"], "shared_paper_candidates": theirs["affected_candidate_count"],
                         "total_candidates": ours["total_candidate_count"], "isolated_batches": ours["affected_batch_ids"], "shared_batches": theirs["affected_batch_ids"]})
            print(f"{form.batch_id:10} {scope:13} isolated {ours['affected_candidate_count']:5} vs shared {theirs['affected_candidate_count']:5} of {ours['total_candidate_count']}")
    out.write_text(json.dumps({"isolated_compilation_id": isolated.id, "shared_compilation_id": shared.id, "rows": rows,
                               "notes": "Synthetic fixture; dependency exposure only."}, indent=1))
    print(f"Report: {out}")


if __name__ == "__main__":
    main()
