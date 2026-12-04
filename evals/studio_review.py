"""Blinded semantic review of the Studio drafts that passed every gate.
Run from apps/api:
  uv run python ../../evals/studio_review.py export --results ../../evals/studio-results/qwen3-8b-v4.json ... --output ../../evals/studio-review/blind-<date>.json
  (fill in evals/studio-review/blind-<date>.json; never edit the drafts)
  uv run python ../../evals/studio_review.py merge --review ../../evals/studio-review/blind-<date>.json --key ../../evals/studio-review/key-<date>.json
`export` takes every gate-passing case of the given full runs, renders two
seeded sample instances of each family (Malay and English prompt, the answer
with its unit, the options with the key and the distractor rationales, the
marking steps), gives each a random review ID, shuffles them and writes the
review file without model or case names. The key mapping review IDs to
(model, case) goes to a separate file. `merge` checks the review is complete
and writes summary-<date>.json: usable counts per model, split, objective and
format next to the gate pass counts of the same runs.
"""
from __future__ import annotations
import argparse
from collections import defaultdict
import json
from pathlib import Path
import random
import secrets
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))
from antibocor.compiler.service import answer_text, generate_instances, with_unit  # noqa: E402
from antibocor.domain.models import MultipleChoiceFamily, MultipleChoiceInstance, parse_family  # noqa: E402
SAMPLE_SEED = 7
QUESTIONS = ("target_correct", "meaning_clear", "bm_en_equivalent", "relevant_to_objective", "mathematically_correct", "distractors_plausible", "usable_as_written", "notes")
USABLE = ("yes", "minor_edit", "no")
def rendered(family_data: dict) -> dict:
    family = parse_family(family_data)
    samples = []
    for item in generate_instances(family, seed=SAMPLE_SEED, limit=2):
        sample = {"prompt_ms": item.prompt.ms, "prompt_en": item.prompt.en, "answer": answer_text(item),
                  "working": [f"{w.label.ms} / {w.label.en}: {w.text} = {w.value} ({w.marks} marks)" for w in item.working]}
        if isinstance(item, MultipleChoiceInstance):
            sample["options"] = [f"{letter}. {with_unit(value, item.answer_unit)}" for letter, value in zip("ABCD", item.options)]
            sample["key"] = item.key
        samples.append(sample)
    item = {"objective_id": family.objective_id, "format": family.kind, "marks": family.marks, "samples": samples}
    if isinstance(family, MultipleChoiceFamily):
        item["distractor_rationales"] = [f"{d.expression}: {d.rationale.ms} / {d.rationale.en}" for d in family.distractors]
    return item
def export(args) -> None:
    items, key = [], {}
    for path in args.results:
        result = json.loads(path.read_text())
        for row in result["rows"]:
            if row["status"] != "validated":
                continue
            review_id = f"r-{secrets.token_hex(4)}"
            key[review_id] = {"model": result["model"], "model_digest": result["model_digest"], "case": row["id"], "split": row["split"],
                              "results_file": str(path.resolve().relative_to(ROOT))}
            items.append({"review_id": review_id, **rendered(row["family"]), **{q: None for q in QUESTIONS}})
    random.SystemRandom().shuffle(items)
    blind = args.output
    keyfile = blind.with_name(blind.name.replace("blind-", "key-"))
    blind.parent.mkdir(parents=True, exist_ok=True)
    blind.write_text(json.dumps({"reviewer": None, "instructions": "Answer each question with true/false (distractors_plausible null for numeric items), "
                                 "usable_as_written with yes, minor_edit or no, and add notes. Do not edit the items.", "items": items},
                                indent=1, ensure_ascii=False) + "\n")
    keyfile.write_text(json.dumps(key, indent=1) + "\n")
    print(f"{len(items)} items -> {blind}; key -> {keyfile}")
def merge(args) -> None:
    review, key = json.loads(args.review.read_text()), json.loads(args.key.read_text())
    if not review.get("reviewer"):
        raise SystemExit("The review names no reviewer.")
    for item in review["items"]:
        missing = [q for q in QUESTIONS if q not in ("notes", "distractors_plausible") and item.get(q) is None]
        if missing or item["usable_as_written"] not in USABLE or (item["format"] == "multiple_choice") != (item["distractors_plausible"] is not None):
            raise SystemExit(f"{item['review_id']} is incomplete: {missing or item['usable_as_written']}")
    reviewed = {item["review_id"]: item for item in review["items"]}
    gate: dict = {}
    for path in sorted({k["results_file"] for k in key.values()}):
        result = json.loads((ROOT / path).read_text())
        gate[result["model"]] = result
    table: dict = defaultdict(lambda: {"cases": 0, "gate_passed": 0, "reviewed": 0, "usable_yes": 0, "usable_minor_edit": 0, "usable_no": 0})
    for model, result in gate.items():
        for row in result["rows"]:
            for group in (("all",), ("split", row["split"]), ("objective", row["objective_id"]), ("format", row["format"])):
                cell = table[(model, *group)]
                cell["cases"] += 1
                cell["gate_passed"] += row["status"] == "validated"
    for review_id, item in reviewed.items():
        origin = key[review_id]
        row = next(r for r in gate[origin["model"]]["rows"] if r["id"] == origin["case"])
        for group in (("all",), ("split", row["split"]), ("objective", row["objective_id"]), ("format", row["format"])):
            cell = table[(origin["model"], *group)]
            cell["reviewed"] += 1
            cell[f"usable_{item['usable_as_written']}"] += 1
    summary: dict = defaultdict(lambda: defaultdict(dict))
    for (model, *group), cell in sorted(table.items()):
        if group == ["all"]:
            summary[model]["all"] = cell
        else:
            summary[model][group[0]][group[1]] = cell
    criteria = {q: {model: sum(bool(reviewed[i][q]) for i in reviewed if key[i]["model"] == model) for model in gate}
                for q in QUESTIONS if q not in ("usable_as_written", "notes")}
    output = args.review.with_name(args.review.name.replace("blind-", "summary-"))
    output.write_text(json.dumps({
        "reviewer": review["reviewer"], "review_file": str(args.review.resolve().relative_to(ROOT)), "key_file": str(args.key.resolve().relative_to(ROOT)),
        "models": {model: {"model_digest": r["model_digest"], "commit": r["commit"], "results_file": next(k["results_file"] for k in key.values() if k["model"] == model)}
                   for model, r in gate.items()},
        "definitions": {"gate_passed": "drafts that passed every deterministic gate", "usable_yes": "reviewed drafts usable as written",
                        "usable_minor_edit": "usable after a minor edit", "usable_no": "not usable"},
        "summary": summary, "criteria_true": criteria,
    }, indent=1, ensure_ascii=False) + "\n")
    print(f"Summary -> {output}")
    for model, groups in summary.items():
        cell = groups["all"]
        print(f"{model}: gate {cell['gate_passed']}/{cell['cases']}; usable as written {cell['usable_yes']}, after minor edit {cell['usable_minor_edit']}, no {cell['usable_no']}")
def main() -> None:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    exporting = commands.add_parser("export")
    exporting.add_argument("--results", type=Path, nargs="+", required=True)
    exporting.add_argument("--output", type=Path, required=True, help="evals/studio-review/blind-<date>.json; the key goes next to it as key-<date>.json")
    merging = commands.add_parser("merge")
    merging.add_argument("--review", type=Path, required=True)
    merging.add_argument("--key", type=Path, required=True)
    args = parser.parse_args()
    export(args) if args.command == "export" else merge(args)
if __name__ == "__main__":
    main()
