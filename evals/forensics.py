"""Synthetic forensic evaluation: a Pydantic Evals dataset of evidence made from compiled papers, run through the product's analysis pipeline.

Run from the repository root:  apps/api/.venv/bin/python evals/forensics.py [--no-semantic] [--vision MODEL]
Each case is one generated evidence file with its known truth. Deterministic
evaluators label the fused lead against that truth (correct, narrower,
coarser, incomplete, abstained or false attribution) and assert top-1 and
top-3 retrieval per level; no model judges anything. Writes every evidence
file and the Pydantic Evals report (cases with labels and assertions, and the
summary tables) to a timestamped artifacts/evals directory, and prints the report.
Evidence is machine-rendered and synthetically photographed, not real
print-and-photograph captures; every case comes from one compilation, so the
cases are correlated. This is a diagnostic, not an accuracy estimate.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
import io
import json
import os
from pathlib import Path
import random
import re
import statistics
import sys
import time
from urllib.parse import urlparse

from output_paths import new_output

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

import httpx  # noqa: E402
import pypdfium2 as pdfium  # noqa: E402
from PIL import Image, ImageFilter  # noqa: E402
from pydantic_evals import Case, Dataset  # noqa: E402
from pydantic_evals.evaluators import EvaluatorContext, ReportEvaluator, ReportEvaluatorContext  # noqa: E402
from pydantic_evals.reporting import EvaluationReportAdapter, ReportAnalysis, TableResult  # noqa: E402

from antibocor.compiler.fixtures import demo_request  # noqa: E402
from antibocor.compiler.pdf import render_pdf  # noqa: E402
from antibocor.compiler.service import compile_exam  # noqa: E402
from antibocor.domain.models import Compilation, ExamForm  # noqa: E402
from antibocor.forensics import extract, fusion, semantic, synthetic  # noqa: E402
from antibocor.forensics.pipeline import analyse  # noqa: E402

# Colloquial Malay retellings that keep the printed values but not the wording.
PARAPHRASES = {
    "demo.money.002": "weh soalan esok pasal kipas. harga dia RM{p} tapi kena tambah cukai jualan {r}%. kena bayar berapa semua?",
    "demo.money.003": "korang, soalan faedah tu: simpan RM{p} dalam bank, faedah mudah {r}% setahun. lepas {t} tahun dapat faedah berapa?",
    "demo.money.004": "ada soalan komisen jurujual {r}% dari jualan. bulan Mac dia dapat komisen RM{c}. kira jualan dia bulan tu",
}
SPECIFICITY = {"instance": 3, "family": 2, "batch": 1, "paper": 1}
NEGATIVE = {"expect": "abstain", "form_ids": [], "batch_ids": [], "instance_ids": [], "family_ids": []}
IMAGE_TYPES = {"image/jpeg", "image/png"}
VISION_PROMPT = ("Transcribe all printed text in this image exactly, line by line, in its original language. "
                 "Do not translate, explain, summarise or solve anything. Output only the transcription.")
VISION_SIDE = 1024
VISION_LIMIT = 60


def truth(expect: str, places: list[tuple[ExamForm, list[int]]]) -> dict:
    """What the evidence shows: ``places`` pairs each paper with the 0-based questions visible on it."""
    return {"expect": expect, "form_ids": [form.id for form, _ in places], "batch_ids": [form.batch_id for form, _ in places if form.batch_id],
            "instance_ids": [form.instances[i].id for form, shown in places for i in shown], "family_ids": [form.instances[i].family_id for form, shown in places for i in shown]}


def cases(compilation: Compilation, pdfs: dict[str, pdfium.PdfDocument]) -> Iterator[tuple[str, bytes, str, dict]]:
    by_batch = {form.batch_id: form for form in compilation.forms if form.batch_id}
    rng = lambda name: random.Random(f"antibocor-eval-{name}")  # noqa: E731

    def crop(form: ExamForm, index: int, cover: random.Random | None = None) -> Image.Image | None:
        return synthetic.question_crop(pdfs[form.id], form, index, cover) if synthetic.question_box(pdfs[form.id], form, index) else None

    for form in (f for f in compilation.forms if not f.is_reserve):
        name = lambda kind: f"{form.batch_id}-{kind}"  # noqa: E731
        page = synthetic.render_page(pdfs[form.id])
        whole = truth("paper", [(form, [i for i in range(len(form.instances)) if synthetic.question_box(pdfs[form.id], form, i)])])
        yield name("page-clean"), synthetic.jpeg(page, 90), "image/jpeg", whole
        yield name("page-photo"), synthetic.jpeg(synthetic.photograph(page, rng(name("page-photo")))[0], 55), "image/jpeg", whole
        yield name("page-photo-upside-down"), synthetic.jpeg(synthetic.photograph(page, rng(name("page-photo-upside-down")), upside_down=True)[0], 55), "image/jpeg", whole
        yield name("page-shadow"), synthetic.jpeg(synthetic.shade(page, rng(name("page-shadow"))), 70), "image/jpeg", whole
        if (second := crop(form, 1)) is not None:
            yield name("crop-question"), synthetic.jpeg(second, 60), "image/jpeg", truth("instance", [(form, [1])])
            yield name("crop-tilted"), synthetic.jpeg(second.rotate(8, expand=True, fillcolor="white"), 70), "image/jpeg", truth("instance", [(form, [1])])
            yield name("crop-blurred"), synthetic.jpeg(second.filter(ImageFilter.GaussianBlur(2.2)), 40), "image/jpeg", truth("instance", [(form, [1])])
        word = next((i for i in range(2, len(form.instances)) if form.instances[i].math is None), None)
        if word is not None and (covered := crop(form, word, rng(name("crop-occluded")))) is not None:
            yield name("crop-occluded"), synthetic.jpeg(synthetic.shade(covered, rng(name("crop-occluded"))), 60), "image/jpeg", truth("family", [(form, [word])])
        if (first := crop(form, 0)) is not None:
            yield name("whatsapp"), synthetic.jpeg(synthetic.whatsapp(first, "Soalan bocor untuk esok. Share cepat sebelum kena padam!!", rng(name("whatsapp"))), 70), "image/jpeg", truth("instance", [(form, [0])])
        if len(form.instances) > 3 and (fourth := crop(form, 3)) is not None:
            yield name("threads"), synthetic.jpeg(synthetic.threads([fourth], "Soalan terakhir kertas esok. Simpan baik-baik.", rng(name("threads"))), 70), "image/jpeg", truth("instance", [(form, [3])])
        if len(form.instances) > 2:
            yield name("retyped-ms"), f"[07:42] Unknown sender: soalan bocor kertas esok!!\n{form.instances[2].stem.ms}".encode(), "text/plain", truth("instance", [(form, [2])])
        if (equation := next((i for i, item in enumerate(form.instances) if item.math), None)) is not None:
            yield name("equation-only"), f"esok keluar: {form.instances[equation].math['text']}".encode(), "text/plain", truth("instance", [(form, [equation])])
        if (money := next((i for i, item in enumerate(form.instances) if item.family_id in PARAPHRASES), None)) is not None:
            item = form.instances[money]
            yield name("paraphrase"), PARAPHRASES[item.family_id].format(**item.values).encode(), "text/plain", truth("instance", [(form, [money])])
    perak, sabah = by_batch.get("batch-prk"), by_batch.get("batch-sbh")
    if perak and sabah and (left := crop(perak, 1)) is not None and (right := crop(sabah, 2)) is not None:
        post = synthetic.threads([left, right], "Dua soalan dari kertas Matematik esok. Siapa ada yang lain?", rng("threads-two-papers"))
        yield "threads-two-papers", synthetic.jpeg(post, 70), "image/jpeg", truth("multi", [(perak, [1]), (sabah, [2])])
    if perak and (word := next((i for i, item in enumerate(perak.instances) if item.math is None), None)) is not None:
        item = perak.instances[word]
        shifted = re.sub(r"\d+", lambda m: str(int(m.group()) + 7), item.stem.ms)
        yield "foreign-numbers", shifted.encode(), "text/plain", {**truth("family", [(perak, [word])]), "instance_ids": []}
    yield "unrelated-image", synthetic.demo("unrelated", compilation, lambda form_id: b"")[0], "image/jpeg", NEGATIVE
    yield "generic-instruction", b"Selesaikan persamaan linear berikut.", "text/plain", NEGATIVE
    yield "unrelated-chat", "[08:15] Aina: Jom makan nasi lemak lepas kelas tambahan? Kedai dekat padang tu buka pukul 7.".encode(), "text/plain", NEGATIVE


def papers_of(item: dict, compilation: Compilation) -> set[str]:
    if item["type"] == "instance":
        return {form.id for form in compilation.forms if any(i.id == item["id"] for i in form.instances)}
    if item["type"] == "family":
        return {form.id for form in compilation.forms if any(i.family_id == item["id"] for i in form.instances)}
    if item["type"] == "batch":
        return {form.id for form in compilation.forms if form.batch_id == item["id"]}
    return {item["id"]}


def judge(truth: dict, result: dict, compilation: Compilation) -> tuple[str, bool]:
    """The outcome, and whether a false attribution names only papers absent from the truth."""
    leads = [result["lead"], *result["other_leads"]] if result["lead"] else []
    if not leads:
        return ("correct_abstention" if truth["expect"] == "abstain" else "abstained"), False
    field = {"instance": "instance_ids", "family": "family_ids", "batch": "batch_ids", "paper": "form_ids"}
    wrong = [item for item in leads if item["id"] not in truth[field[item["type"]]]]
    if wrong:
        return "false_attribution", any(not papers_of(item, compilation) & set(truth["form_ids"]) for item in wrong)
    if truth["expect"] == "multi":
        covered = set().union(*(papers_of(item, compilation) for item in leads))
        return ("correct" if set(truth["form_ids"]) <= covered else "incomplete"), False
    expected, found = SPECIFICITY["paper" if truth["expect"] == "paper" else truth["expect"]], SPECIFICITY[leads[0]["type"]]
    return ("correct" if found == expected else "correct_narrower" if found > expected else "correct_coarser"), False


@dataclass
class Evidence:
    """A case input: the evidence file in the output directory, so no bytes enter the report."""
    file: str
    mime_type: str


def found(report: dict, compilation: Compilation) -> dict:
    """What the pipeline reported: the leads, the top-3 questions and papers with their channels, and every evidence-backed candidate in rank order."""
    result, extraction = report["fusion"], report["extraction"]
    return {"lead": result["lead"], "other_leads": result["other_leads"], "summary": fusion.summary(result, compilation),
            "lead_reason": result["lead_reason"], "abstention_reason": result["abstention_reason"],
            "instances": [{"instance_id": c["instance_id"], "family_id": c["family_id"], "level": c["level"], "agreeing": c["agreeing"], **{k: v for k, v in c["channels"].items() if k != "semantic_cosine"}}
                          for c in result["instances"][:3]],
            "papers": [{"form_id": p["form_id"], "questions": len(p["questions"]), "families": len(p["families"]), "code": p["code"]} for p in result["papers"][:3]],
            "ranked": {"instance": [c["instance_id"] for c in result["instances"]], "family": [c["family_id"] for c in result["families"]], "batch": [p["batch_id"] for p in result["papers"]]},
            "chosen_pass": extraction["chosen_pass"], "codes": extraction["codes"], "semantic_status": report["semantic"]["status"], "ocr_text": extraction["text"][:600]}


def evaluators(compilation: Compilation) -> list:
    """Deterministic case evaluators against the known truth; the compilation they need stays out of the report."""

    def outcome(ctx: EvaluatorContext[Evidence, dict, dict]) -> dict:
        label, other_paper = judge(ctx.expected_output, ctx.output, compilation)
        return {"outcome": label, "no_false_attribution": label != "false_attribution", "no_attribution_to_another_paper": not other_paper}

    def top_k(ctx: EvaluatorContext[Evidence, dict, dict]) -> dict:
        """A true item among the first k evidence-backed candidates, at every level the truth names."""
        return {f"{level}_top{k}": any(item in ctx.expected_output[field] for item in ctx.output["ranked"][level][:k])
                for level, field in (("instance", "instance_ids"), ("family", "family_ids"), ("batch", "batch_ids")) if ctx.expected_output[field] for k in (1, 3)}

    return [outcome, top_k]


EXPECTED = ("paper", "instance", "family", "multi", "abstain")
OUTCOMES = ("correct", "correct_narrower", "correct_coarser", "incomplete", "abstained", "correct_abstention", "false_attribution")


@dataclass
class ForensicSummary(ReportEvaluator):
    """The experiment-wide tables, with denominators, computed from the case labels and assertions."""

    def evaluate(self, ctx: ReportEvaluatorContext) -> list[ReportAnalysis]:
        cases = ctx.report.cases
        label = {case.name: case.labels["outcome"].value for case in cases}
        groups = [(level, [c for c in cases if c.metadata["expect"] == level]) for level in EXPECTED] + [("all", cases)]
        outcomes = TableResult(title="Outcome by expected level", columns=["expected", "cases", *OUTCOMES],
                               rows=[[level, len(group), *(sum(label[c.name] == outcome for c in group) for outcome in OUTCOMES)] for level, group in groups])
        rows = []
        for level in ("instance", "family", "batch"):
            carrying = [c for c in cases if f"{level}_top1" in c.assertions]
            rows.append([level, *(sum(c.assertions[f"{level}_top{k}"].value for c in carrying) for k in (1, 3)), len(carrying)])
        top = TableResult(title="Top-k retrieval", columns=["level", "top-1", "top-3", "of"], rows=rows)
        false = TableResult(title="False attributions", columns=["total", "to another paper", "of"],
                            rows=[[sum(not c.assertions["no_false_attribution"].value for c in cases), sum(not c.assertions["no_attribution_to_another_paper"].value for c in cases), len(cases)]])
        wrong = TableResult(title="Cases not correct", columns=["case", "expected", "outcome", "lead or abstention"],
                            rows=[[c.name, c.metadata["expect"], label[c.name], c.output["summary"]] for c in cases if label[c.name] not in {"correct", "correct_abstention"}])
        images = [c for c in cases if c.inputs.mime_type in IMAGE_TYPES]
        texts = [c for c in cases if c.inputs.mime_type not in IMAGE_TYPES]
        passes = Counter(c.output["chosen_pass"] for c in images)
        rows = [[f"OCR pass used: {name}", passes[name], len(images)] for name in ("original", "corrected", "flipped")]
        for kind, group in (("image", images), ("text", texts)):
            seconds = [c.task_duration for c in group]
            rows += [[f"{kind} seconds: median", round(statistics.median(seconds), 2), len(group)], [f"{kind} seconds: maximum", round(max(seconds), 2), len(group)]]
        rows += [[f"semantic channel: {status}", count, len(cases)] for status, count in Counter(c.output["semantic_status"] for c in cases).most_common()]
        diagnostics = TableResult(title="Diagnostics", columns=["diagnostic", "value", "of"], rows=rows)
        return [outcomes, top, false, wrong, diagnostics]


def run(data: bytes, mime: str, compilation: Compilation, retrieve) -> tuple[dict, float]:
    started = time.monotonic()
    report = next(event["report"] for event in analyse(data, mime, compilation, semantic=retrieve) if event["type"] == "result")
    return report, round(time.monotonic() - started, 2)


def ollama_endpoint() -> str:
    endpoint = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    parsed = urlparse(endpoint)
    if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"} or parsed.username or parsed.password:
        raise SystemExit("OLLAMA_URL must use localhost; cloud inference is not enabled.")
    return endpoint


def transcribe(data: bytes, model: str, endpoint: str, think: bool) -> dict:
    """One vision-model transcription of the evidence image, downscaled to a 1024 px long side."""
    image = Image.open(io.BytesIO(data)).convert("RGB")
    image.thumbnail((VISION_SIDE, VISION_SIDE))
    body = {"model": model, "messages": [{"role": "user", "content": VISION_PROMPT, "images": [base64.b64encode(synthetic.jpeg(image, 90)).decode()]}],
            "stream": False, "options": {"temperature": 0, "num_predict": 512}, "keep_alive": "2m"} | ({"think": False} if think else {})
    started = time.monotonic()
    response = httpx.post(endpoint + "/api/chat", json=body, timeout=httpx.Timeout(120.0, connect=2.0), trust_env=False)
    response.raise_for_status()
    reply = response.json()
    return {"seconds": round(time.monotonic() - started, 2), "total_duration_s": round(reply.get("total_duration", 0) / 1e9, 2),
            "prompt_tokens": reply.get("prompt_eval_count"), "output_tokens": reply.get("eval_count"), "done_reason": reply.get("done_reason"),
            "thinking_chars": len(reply["message"].get("thinking") or ""), "transcript": reply["message"]["content"].strip()}


def combine(ocr: dict, vision: dict, compilation: Compilation) -> dict:
    """The OCR lead, unless the vision transcript fills an empty lead or refines a family lead inside papers the OCR evidence supports."""
    backed = {paper["form_id"] for paper in ocr["papers"]}
    if vision["lead"] is None:
        return {"lead": ocr["lead"], "other_leads": ocr["other_leads"], "source": "ocr"}
    vision_leads = [vision["lead"], *vision["other_leads"]]
    if ocr["lead"] is None:
        if backed and all(papers_of(item, compilation) <= backed for item in vision_leads):
            return {"lead": vision["lead"], "other_leads": vision["other_leads"], "source": "vision_fill"}
        return {"lead": None, "other_leads": [], "source": "ocr"}
    lead = ocr["lead"]
    if lead["type"] == "family" and vision["lead"]["type"] == "instance" and fusion_family(vision["lead"]["id"], compilation) == lead["id"]:
        return {"lead": vision["lead"], "other_leads": ocr["other_leads"], "source": "vision_refine"}
    return {"lead": lead, "other_leads": ocr["other_leads"], "source": "ocr"}


def fusion_family(instance_id: str, compilation: Compilation) -> str | None:
    return next((i.family_id for form in compilation.forms for i in form.instances if i.id == instance_id), None)


def benchmark(model: str, compilation: Compilation, pdfs: dict, retrieve, output: Path) -> None:
    """Vision-model benchmark on the image cases: OCR-only and combined outcomes, with an early stop."""
    endpoint = ollama_endpoint()
    shown = httpx.post(endpoint + "/api/show", json={"model": model}, timeout=30, trust_env=False)
    shown.raise_for_status()
    think = "thinking" in shown.json().get("capabilities", [])
    rows, slow, stopped = [], 0, None
    for name, data, mime, expected in cases(compilation, pdfs):
        if mime not in IMAGE_TYPES:
            continue
        report, ocr_seconds = run(data, mime, compilation, retrieve)
        ocr = report["fusion"]
        try:
            vision = transcribe(data, model, endpoint, think)
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            vision = {"seconds": 120.0, "error": type(exc).__name__, "transcript": ""}
        text = vision["transcript"]
        if len(text.strip()) >= fusion.MIN_READING:
            transcript = {**extract(text.encode(), "text/plain"), "codes": report["extraction"]["codes"]}
            meaning = retrieve(text, compilation) if len(text) <= semantic.MAX_QUERY_CHARS else {"status": "skipped", "candidates": []}
            fused = fusion.fuse(transcript, compilation, meaning)
        else:
            fused = {"lead": None, "other_leads": [], "abstention_reason": "No transcript.", "papers": []}
        combined = combine(ocr, fused, compilation)
        ocr_outcome, ocr_other = judge(expected, ocr, compilation)
        vision_outcome, _ = judge(expected, fused, compilation)
        combined_outcome, combined_other = judge(expected, combined, compilation)
        rows.append({"case": name, "expect": expected["expect"], "ocr_seconds": ocr_seconds, **{k: v for k, v in vision.items() if k != "transcript"},
                     "ocr": {"outcome": ocr_outcome, "other_paper": ocr_other, "lead": ocr["lead"], "other_leads": ocr["other_leads"]},
                     "vision_only": {"outcome": vision_outcome, "lead": fused["lead"], "other_leads": fused["other_leads"], "abstention_reason": fused["abstention_reason"]},
                     "combined": {"outcome": combined_outcome, "other_paper": combined_other, "source": combined["source"], "lead": combined["lead"], "other_leads": combined["other_leads"]},
                     "transcript_excerpt": text[:400]})
        print(f"{name:36} {vision['seconds']:6.1f}s  ocr {ocr_outcome:18} vision {vision_outcome:18} combined {combined_outcome}", flush=True)
        slow = slow + 1 if vision["seconds"] > VISION_LIMIT else 0
        if slow >= 3:
            stopped = f"Stopped after three consecutive images over {VISION_LIMIT} s."
            break
    seconds = [row["seconds"] for row in rows]
    changes = Counter(f"{row['ocr']['outcome']} -> {row['combined']['outcome']}" for row in rows if row["ocr"]["outcome"] != row["combined"]["outcome"])
    false = lambda key: sum(row[key]["outcome"] == "false_attribution" for row in rows)  # noqa: E731
    summary = {"model": model, "images": len(rows), "think_disabled": think, "early_stop": stopped,
               "seconds_per_image": {"median": round(statistics.median(seconds), 2), "max": max(seconds), "of": len(seconds)} if seconds else None,
               "all_within_limit": bool(rows) and stopped is None and all(s <= VISION_LIMIT for s in seconds),
               "ocr_outcomes": dict(Counter(row["ocr"]["outcome"] for row in rows)), "vision_only_outcomes": dict(Counter(row["vision_only"]["outcome"] for row in rows)),
               "combined_outcomes": dict(Counter(row["combined"]["outcome"] for row in rows)), "outcome_changes": dict(changes),
               "false_attributions": {"ocr": false("ocr"), "combined": false("combined"), "of": len(rows)},
               "notes": "One run on a CPU shared with two other workstreams; seconds are wall time for the vision request only. Synthetic evidence."}
    slug = re.sub(r"[^A-Za-z0-9.]+", "-", model)
    (output / f"vision-{slug}.json").write_text(json.dumps({"summary": summary, "rows": rows}, indent=1, ensure_ascii=False))
    print(json.dumps(summary, indent=1))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, help="output directory; defaults to a timestamped artifact directory")
    parser.add_argument("--no-semantic", action="store_true", help="skip the BGE-M3 channel")
    parser.add_argument("--vision", metavar="MODEL", help="benchmark a local Ollama vision model on the image cases instead of writing report.json")
    args = parser.parse_args()
    args.output = args.output or new_output("forensics", directory=True)
    args.output.mkdir(parents=True, exist_ok=True)
    print(f"Output directory: {args.output}", flush=True)
    compilation = compile_exam(demo_request())
    pdfs = {form.id: pdfium.PdfDocument(render_pdf(compilation, form.id)) for form in compilation.forms}
    retrieve = (lambda text, view: {"status": "skipped", "reason": "Disabled with --no-semantic.", "candidates": []}) if args.no_semantic else semantic.semantic_match
    # Load the OCR models and the embedding model once, so per-case timings exclude cold starts.
    extract(synthetic.jpeg(Image.new("RGB", (400, 120), "white"), 90), "image/jpeg")
    retrieve("Selesaikan persamaan linear berikut.", compilation)
    if args.vision:
        benchmark(args.vision, compilation, pdfs, retrieve, args.output)
        return
    evidence = []
    for name, data, mime, expected in cases(compilation, pdfs):
        file = f"{name}.{'txt' if mime == 'text/plain' else 'jpg'}"
        (args.output / file).write_bytes(data)
        evidence.append(Case(name=name, inputs=Evidence(file, mime), expected_output=expected, metadata={"expect": expected["expect"]}))

    def investigate(item: Evidence) -> dict:
        return found(run((args.output / item.file).read_bytes(), item.mime_type, compilation, retrieve)[0], compilation)

    dataset = Dataset(name="forensics", cases=evidence, evaluators=evaluators(compilation), report_evaluators=[ForensicSummary()])
    report = dataset.evaluate_sync(investigate, max_concurrency=1, progress=False, metadata={
        "compilation_id": compilation.id, "semantic": {"enabled": not args.no_semantic, "model": semantic.MODEL},
        "thresholds": {name: getattr(fusion, name) for name in ("WORDING", "COVERAGE", "FAMILY_SPAN", "WEAK_WORDING", "PAPER_WORDING", "PARAPHRASE_WORDING", "NUMBER_PAD", "SHORT_READING", "MIN_READING")},
        "notes": "Synthetic, machine-rendered evidence from one compilation; cases are correlated. Timings exclude model loading and depend on a shared CPU. Not an accuracy estimate."})
    report.print()
    (args.output / "report.json").write_bytes(EvaluationReportAdapter.dump_json(report, indent=1))
    errors = [failure.name for failure in report.failures] + [case.name for case in report.cases if case.evaluator_failures]
    if errors or report.report_evaluator_failures:
        raise SystemExit(f"Errors in cases: {', '.join(errors) or 'none'}; in report evaluators: "
                         f"{', '.join(failure.name for failure in report.report_evaluator_failures) or 'none'}")


if __name__ == "__main__":
    main()
