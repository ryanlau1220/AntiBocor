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
import hashlib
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
QUESTIONS = ("target_correct", "meaning_clear", "bm_en_equivalent", "relevant_to_objective", "matches_brief", "mathematically_correct", "distractors_plausible", "usable_as_written", "notes")
USABLE = ("yes", "minor_edit", "no")


def item_digest(item: dict) -> str:
    """Hash the complete review item except the fields the examiner is allowed to answer."""
    content = {key: value for key, value in item.items() if key not in QUESTIONS}
    payload = json.dumps(content, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(payload).hexdigest()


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
    if not args.output.name.startswith("blind-"):
        raise SystemExit("The review output filename must start with blind- so its separate key cannot overwrite it.")
    items, key = [], {}
    for path in args.results:
        result_bytes = path.read_bytes()
        result = json.loads(result_bytes)
        result_digest = hashlib.sha256(result_bytes).hexdigest()
        for row in result["rows"]:
            if row["status"] != "validated":
                continue
            review_id = f"r-{secrets.token_hex(4)}"
            while review_id in key:
                review_id = f"r-{secrets.token_hex(4)}"
            item = {"review_id": review_id, "brief": row.get("brief"), **rendered(row["family"]), **{q: None for q in QUESTIONS}}
            key[review_id] = {"model": result["model"], "model_digest": result["model_digest"], "case": row["id"], "split": row["split"],
                              "results_file": str(path.resolve().relative_to(ROOT)), "results_sha256": result_digest, "content_sha256": item_digest(item)}
            items.append(item)
    if not items:
        raise SystemExit("No gate-passing drafts to review; inspect the evaluation results instead.")
    random.SystemRandom().shuffle(items)
    blind = args.output
    keyfile = blind.with_name(blind.name.replace("blind-", "key-"))
    blind.parent.mkdir(parents=True, exist_ok=True)
    blind.write_text(json.dumps({"reviewer": None, "instructions": "Answer each question with true/false (distractors_plausible null for numeric items; matches_brief null only when there is no brief), "
                                 "usable_as_written with yes, minor_edit or no, and add notes. Do not edit the items.", "items": items},
                                indent=1, ensure_ascii=False) + "\n")
    keyfile.write_text(json.dumps(key, indent=1) + "\n")
    print(f"{len(items)} items -> {blind}; key -> {keyfile}")
def merge(args) -> None:
    review, key = json.loads(args.review.read_text()), json.loads(args.key.read_text())
    if not isinstance(review.get("reviewer"), str) or not review["reviewer"].strip():
        raise SystemExit("The review names no reviewer.")
    items = review.get("items")
    if not isinstance(items, list) or not items or not isinstance(key, dict) or not key:
        raise SystemExit("The review or its key has an invalid format.")
    ids = [item.get("review_id") if isinstance(item, dict) else None for item in items]
    if any(not isinstance(review_id, str) for review_id in ids) or len(set(ids)) != len(ids) or set(ids) != set(key):
        raise SystemExit("Review items must match every key entry exactly once.")
    files_by_model: dict[str, set[str]] = defaultdict(set)
    for origin in key.values():
        if not isinstance(origin, dict) or not isinstance(origin.get("model"), str) or not isinstance(origin.get("results_file"), str):
            raise SystemExit("The review key has an invalid origin.")
        files_by_model[origin["model"]].add(origin["results_file"])
    if any(len(paths) > 1 for paths in files_by_model.values()):
        raise SystemExit("Use only one results file per model in a review; separate repeated runs before merging.")
    boolean_questions = tuple(q for q in QUESTIONS if q not in ("usable_as_written", "notes", "distractors_plausible", "matches_brief"))
    for item in review["items"]:
        invalid = [q for q in QUESTIONS if q not in item] + [q for q in boolean_questions if type(item.get(q)) is not bool]
        kind = item.get("format")
        distractor = item.get("distractors_plausible")
        brief, matches_brief = item.get("brief"), item.get("matches_brief")
        if (invalid or item.get("usable_as_written") not in USABLE or kind not in {"numeric", "multiple_choice"}
                or (kind == "multiple_choice" and type(distractor) is not bool) or (kind == "numeric" and distractor is not None)
                or (brief is not None and (not isinstance(brief, str) or type(matches_brief) is not bool))
                or (brief is None and matches_brief is not None)):
            raise SystemExit(f"{item['review_id']} has incomplete or invalid answers: {invalid or 'format or usability'}")
        if item_digest(item) != key[item['review_id']].get('content_sha256'):
            raise SystemExit(f"{item['review_id']} content changed; edit only the review answers.")
    reviewed = {item["review_id"]: item for item in review["items"]}
    gate: dict = {}
    for path in sorted({k["results_file"] for k in key.values()}):
        data = (ROOT / path).read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if any(origin.get('results_sha256') != digest for origin in key.values() if origin['results_file'] == path):
            raise SystemExit(f"Evaluation results changed: {path}. Export a new review from the current results.")
        result = json.loads(data)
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
    criteria_reviewed = {q: {model: sum(type(reviewed[i].get(q)) is bool for i in reviewed if key[i]["model"] == model) for model in gate}
                         for q in QUESTIONS if q not in ("usable_as_written", "notes")}
    output = args.review.with_name(args.review.name.replace("blind-", "summary-"))
    output.write_text(json.dumps({
        "reviewer": review["reviewer"], "review_file": str(args.review.resolve().relative_to(ROOT)), "key_file": str(args.key.resolve().relative_to(ROOT)),
        "models": {model: {"model_digest": r["model_digest"], "commit": r["commit"], "results_file": next(k["results_file"] for k in key.values() if k["model"] == model)}
                   for model, r in gate.items()},
        "definitions": {"gate_passed": "drafts that passed every deterministic gate", "usable_yes": "reviewed drafts usable as written",
                        "usable_minor_edit": "usable after a minor edit", "usable_no": "not usable"},
        "summary": summary, "criteria_true": criteria, "criteria_reviewed": criteria_reviewed,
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
