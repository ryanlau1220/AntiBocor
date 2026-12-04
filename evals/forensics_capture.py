"""Evaluate physical captures (or labelled simulations) against the capture kit's ground truth.

Run from the repository root:
  ./manage.sh eval forensics-capture --kit KIT_DIR --captures DIR [--manifest FILE] [--semantic on|off] [--output FILE]

Each manifest row names one capture file and what it shows. Extraction (OCR, QR, perspective correction) runs once
per file through the product pipeline; fusion then runs against two compilations:
  current  the compilation that was printed (exact instance and paper truth)
  unseen   an independent compilation of the same blueprint with another seed, with the printed papers kept as
           historical forms (changed instance in the same family, historical form recovery, lookalike rejection)
Rows with source "simulated" are OpenCV transforms of rendered pages. They are reported separately and are never
real-photo evidence; real_photo rows need consent_no_personal_data. Results are diagnostic, not accuracy estimates:
no threshold is tuned from them. The semantic channel is off unless requested, and its status is recorded.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import json
import mimetypes
from pathlib import Path
import statistics
import sys
import time

from output_paths import new_output

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from antibocor.domain.models import Compilation  # noqa: E402
from antibocor.forensics.pipeline import analyse_file, fuse_report  # noqa: E402
from antibocor.forensics.semantic import semantic_match  # noqa: E402
from forensics import judge  # noqa: E402

SEMANTIC_OFF = {"status": "skipped", "reason": "Semantic channel disabled for this run.", "candidates": []}
PARTIAL = {"correct_narrower", "correct_coarser", "incomplete"}
MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".pdf": "application/pdf", ".txt": "text/plain"}
NEGATIVE = {"expect": "abstain", "form_ids": [], "batch_ids": [], "instance_ids": [], "family_ids": []}


def attribution(label: str) -> str:
    return "correct" if label in {"correct", "correct_abstention"} else "partial" if label in PARTIAL else "incorrect" if label == "false_attribution" else "abstained"


def truth_for(row: dict, compilation: Compilation, context: str) -> dict:
    """Ground truth built from the manifest alone, before any matcher output is seen."""
    if row["material"] != "printed":
        return NEGATIVE
    if row.get("code_form_id"):
        return {**NEGATIVE, "expect": "conflict"}
    forms = {form.id: form for form in compilation.forms}
    shown = [(forms[item["form_id"]], item["questions"]) for item in row["shows"]] if context == "current" else None
    if context == "current":
        expect = "multi" if len(shown) > 1 else "instance" if len(shown[0][1]) == 1 else "paper"
        return {"expect": expect, "form_ids": [form.id for form, _ in shown], "batch_ids": [form.batch_id for form, _ in shown if form.batch_id],
                "instance_ids": [form.instances[n - 1].id for form, questions in shown for n in questions],
                "family_ids": [form.instances[n - 1].family_id for form, questions in shown for n in questions]}
    return {"expect": "family", "form_ids": [], "batch_ids": [], "instance_ids": [], "family_ids": row["_families"]}


def outcome(row: dict, truth: dict, fused: dict, compilation: Compilation) -> str:
    leads = [fused["lead"], *fused["other_leads"]] if fused["lead"] else []
    if truth["expect"] == "conflict":
        return "false_attribution" if leads else "correct" if fused["contradictions"] else "abstained"
    if truth["expect"] == "family" and not truth["family_ids"]:
        truth = NEGATIVE
    return judge(truth, fused, compilation)[0]


def probe_scores(text: str, lines: list[dict]) -> dict:
    """Per number/notation category: lines read exactly and mean character similarity, from the OCR text alone."""
    squashed = "".join(text.split()).lower()
    result = defaultdict(lambda: {"lines": 0, "exact": 0, "similarity": 0.0})
    for line in lines:
        target = "".join(line["text"].split()).lower()
        matcher = SequenceMatcher(None, squashed, target, autojunk=False).find_longest_match(0, len(squashed), 0, len(target))
        best = matcher.size / len(target)
        bucket = result[line["category"]]
        bucket["lines"] += 1
        bucket["exact"] += target in squashed
        bucket["similarity"] += best
    return {category: {"lines": b["lines"], "exact": b["exact"], "mean_longest_run": round(b["similarity"] / b["lines"], 3)} for category, b in result.items()}


def load_kit(kit_dir: Path) -> dict:
    kit = json.loads((kit_dir / "kit.json").read_text(encoding="utf-8"))
    return {"raw": kit, "printed": {n: Compilation.model_validate(v["printed"]) for n, v in kit["kits"].items()},
            "unseen": {n: Compilation.model_validate(v["unseen"]) for n, v in kit["kits"].items()}}


def run_row(row: dict, data: bytes, mime: str, kit: dict, semantic) -> dict:
    started = time.monotonic()
    extraction, failure = None, None
    for event in analyse_file(data, mime):
        if event["type"] == "file_result":
            extraction, failure = event.get("extraction"), event.get("reason")
    extract_seconds = time.monotonic() - started
    case = {"id": row["id"], "kit": row["kit"], "source": row["source"], "material": row["material"], "conditions": row["conditions"], "file": row["file"],
            "input_type": mime, "pages": None, "extract_seconds": round(extract_seconds, 3), "contexts": {}}
    if extraction is None:
        return {**case, "failure": failure}
    case["chosen_pass"], case["codes"], case["ocr_confidence"] = extraction["chosen_pass"], extraction["codes"], extraction["confidence"]
    if row["material"] == "probe":
        case["probe"] = probe_scores(extraction["text"], kit["raw"]["probe"])
    contexts = [(name, kit["printed"][name]) for name in kit["printed"] if name == row["kit"]] if row["material"] == "printed" else list(kit["printed"].items())
    for name, printed in contexts:
        unseen = kit["unseen"][name]
        unseen_families = {item.family_id for form in unseen.forms for item in form.instances}
        row_view = {**row, "_families": sorted({printed_form_item.family_id for item in row["shows"] for printed_form in printed.forms if printed_form.id == item["form_id"]
                                                for number, printed_form_item in enumerate(printed_form.instances, 1) if number in item["questions"]} & unseen_families)}
        history = {"status": "ready", "complete": True, "forms": [(printed, form) for form in printed.forms]}
        for context, active in (("current", printed), ("unseen", unseen)):
            started = time.monotonic()
            report = next(event["report"] for event in fuse_report(extraction, active, semantic=semantic, history=history if context == "unseen" else None) if event["type"] == "result")
            seconds = time.monotonic() - started
            fused = report["fusion"]
            truth = truth_for({**row_view, "code_form_id": row.get("code_form_id")}, active, context)
            if context == "unseen" and row.get("code_form_id"):
                continue
            label = outcome(row, truth, fused, active)
            matches = [m["form_id"] for m in report["historical"]["matches"]] if context == "unseen" else None
            case["contexts"][f"{name}:{context}" if row["material"] != "printed" else context] = {
                "expected": truth["expect"], "outcome": label, "attribution": attribution(label), "granularity": fused["lead"]["type"] if fused["lead"] else "none",
                "lead": fused["lead"], "other_leads": fused["other_leads"], "abstention_reason": fused["abstention_reason"], "contradictions": fused["contradictions"],
                "semantic_status": report["semantic"]["status"], "fuse_seconds": round(seconds, 3),
                **({"historical_form_ids": matches, "historical_hit": bool({item["form_id"] for item in row["shows"]} & set(matches)) if row["material"] == "printed" else None} if matches is not None else {})}
    return case


def stratify(cases: list[dict], key) -> dict:
    """Counts per stratum over every (case, context) result; ``key`` returns the stratum names for one result."""
    table: dict[str, Counter] = defaultdict(Counter)
    for case in cases:
        for context, result in case["contexts"].items():
            for name in key(case, context.split(":")[-1], result):
                table[name]["n"] += 1
                table[name][result["attribution"] if result["expected"] != "abstain" else ("correct_abstention" if result["attribution"] == "correct" else "false_attribution" if result["attribution"] == "incorrect" else result["attribution"])] += 1
    return {name: dict(counts) for name, counts in sorted(table.items())}


def summarise(cases: list[dict], cold: dict) -> dict:
    scored = [c for c in cases if "failure" not in c]
    latencies = [c["extract_seconds"] for c in scored if c["input_type"] != "text/plain"]
    return {
        "captures": len(cases), "failed_extraction": [c["id"] for c in cases if "failure" in c],
        "by_input_type": stratify(scored, lambda c, ctx, r: [f"{c['input_type']} / {ctx}"]),
        "by_source_and_context": stratify(scored, lambda c, ctx, r: [f"{c['source']} / {ctx}"]),
        "by_lead_granularity": stratify(scored, lambda c, ctx, r: [f"{ctx} / lead={r['granularity']}"]),
        "by_expected": stratify(scored, lambda c, ctx, r: [f"{ctx} / expect={r['expected']}"]),
        "by_condition": stratify(scored, lambda c, ctx, r: [f"{ctx} / {condition}" for condition in c["conditions"] or ["none"]]),
        "by_material": stratify(scored, lambda c, ctx, r: [f"{c['material']} / {ctx}"]),
        "historical": {"printed_papers_recovered_as_history": sum(bool(r.get("historical_hit")) for c in scored for r in c["contexts"].values()),
                       "printed_papers_in_unseen_context": sum(r.get("historical_hit") is not None for c in scored for r in c["contexts"].values()),
                       "historical_false_hits_on_non_printed": sum(bool(r.get("historical_form_ids")) for c in scored if c["material"] != "printed" for r in c["contexts"].values())},
        "semantic_status": dict(Counter(r["semantic_status"] for c in scored for r in c["contexts"].values())),
        "latency_seconds": {"cold_first_file": cold["cold"], "same_file_warm_rerun": cold["warm"],
                            "extract_median_warm": round(statistics.median(latencies[1:]), 3) if len(latencies) > 1 else None,
                            "extract_max": max(latencies, default=None)},
        "probe": probe_total(scored),
    }


def probe_total(cases: list[dict]) -> dict:
    total: dict[str, Counter] = defaultdict(Counter)
    for case in cases:
        for category, score in case.get("probe", {}).items():
            total[category]["lines"] += score["lines"]
            total[category]["exact"] += score["exact"]
    return {category: dict(counts) for category, counts in total.items()}


def run(kit_dir: Path, captures: Path, manifest: Path, semantic_on: bool) -> dict:
    rows = json.loads(manifest.read_text(encoding="utf-8"))
    kit = load_kit(kit_dir)
    semantic = semantic_match if semantic_on else (lambda *_: SEMANTIC_OFF)
    captured = [row for row in rows if row["file"]]
    for row in captured:
        if row["source"] == "real_photo" and not row["consent_no_personal_data"]:
            raise SystemExit(f"{row['id']}: real photos need consent_no_personal_data=true")
        if not (captures / row["file"]).is_file():
            raise SystemExit(f"{row['id']}: file {row['file']} not found in {captures}")
    cases, cold = [], {"cold": None, "warm": None}
    for position, row in enumerate(captured):
        path = captures / row["file"]
        mime = MIME.get(path.suffix.lower()) or mimetypes.guess_type(path.name)[0]
        case = run_row(row, path.read_bytes(), mime, kit, semantic)
        if position == 0:
            cold["cold"] = case["extract_seconds"]
        cases.append(case)
    if captured:
        path = captures / captured[0]["file"]
        started = time.monotonic()
        run_row(captured[0], path.read_bytes(), MIME.get(path.suffix.lower()), kit, semantic)
        cold["warm"] = round(time.monotonic() - started, 3)
    real = [c for c in cases if c["source"] == "real_photo"]
    return {"description": __doc__, "kit_seeds": {"printed": kit["raw"]["printed_seed"], "unseen": kit["raw"]["unseen_seed"]}, "planned_rows": len(rows),
            "captured_rows": len(captured), "real_photo_captures": len(real), "simulated_captures": len(cases) - len(real),
            "real_photo_status": "no real photographs in this run" if not real else f"{len(real)} real photographs",
            "semantic_channel": "on" if semantic_on else "off", "summary": {"all": summarise(cases, cold), "real_photo_only": summarise(real, cold) if real else None},
            "cases": cases,
            "limitations": ["Diagnostic, not accuracy estimates. Small, correlated cases from two synthetic kits.",
                            "Simulated rows are OpenCV transforms of rendered pages; they are not photographs and are not evidence about phone cameras.",
                            "PDF evidence is limited to 3 pages and the historical search to 25 papers; neither is exhaustive.",
                            "The unseen context shares question families with the printed papers by construction, so family-level hits there are expected."]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kit", type=Path, required=True)
    parser.add_argument("--captures", type=Path, required=True)
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--semantic", choices=("on", "off"), default="off")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = run(args.kit, args.captures, args.manifest or args.captures / "manifest.json", args.semantic == "on")
    output = args.output or new_output("forensics-capture")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("real_photo_status", "captured_rows", "simulated_captures", "semantic_channel")} | {"summary": result["summary"]["all"], "output": str(output)}, indent=2))


if __name__ == "__main__":
    main()
