"""Capture kit for physical forensic evidence: print-ready forms, a capture manifest, a checklist and clearly labelled simulations.

Run from the repository root (``./manage.sh eval capture-kit ...``):

  capture_kit.py prepare  --out DIR   compile ORIGINAL synthetic quick and booklet forms, render them with the
                                      Typst compiler path, and write PDFs, kit.json (ground truth),
                                      manifest.template.json and CHECKLIST.md
  capture_kit.py simulate --kit DIR --out DIR
                                      apply OpenCV degradations to the rendered pages and write the images plus
                                      manifest.json. Every row is labelled source="simulated". These are
                                      transformed renders, never photographs, and are not real-photo evidence.

kit.json is the ground truth: the printed compilation, an independent unseen compilation of the same blueprint
(different seed) and every printed question's page and content tags. Nothing in it is a real candidate record.
"""
from __future__ import annotations

import argparse
from io import BytesIO
import json
from pathlib import Path
import random
import re
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import pypdfium2 as pdfium
import zxingcpp

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from antibocor.compiler.booklet import booklet_families  # noqa: E402
from antibocor.compiler.fixtures import demo_families, demo_request  # noqa: E402
from antibocor.compiler.pdf import FONTS, render_pdf  # noqa: E402
from antibocor.compiler.service import compile_exam  # noqa: E402
from antibocor.domain.models import Blueprint, Compilation, CompileRequest  # noqa: E402
from antibocor.scenarios.presets import PRESETS  # noqa: E402

PRINTED_SEED = 20261205  # the compilation that is printed and photographed
UNSEEN_SEED = 20261206   # an independent compilation of the same blueprint, never printed
SCALE = 2.2              # about 160 dpi when rendering a page to pixels
PROBE_LINES = (
    ("fraction", "3/4 of the 24 pupils, then 2 1/2 hours"),
    ("fraction", "Simplify 15/36 and add 7/12"),
    ("grouped", "The hall seats 12,500 candidates; RM1,250,000 was spent"),
    ("grouped", "A fine of RM3,750 was paid by 1,024 drivers"),
    ("decimal", "A rod of 3.75 m costs RM12.50 per metre"),
    ("decimal", "The speed was 0.85 km per minute, or 51.0 km/h"),
    ("notation", "5(x + 9) = 75 and 3x² - 4x + 1 = 0"),
    ("notation", "y = 2x - 7, so x ≥ 3.5 and p = kq"),
    ("notation", "Area = ½ × 12 × 9 = 54 cm²"),
    ("percentage", "A 15% discount and 6.5% interest per year"),
)
PRACTICE_QUESTIONS = (
    "A bakery sells 93 rolls for RM279. Find the price for 17 rolls.",
    "Mr Hassan drives 340 km at 85 km/h. Calculate the time taken, in hours.",
    "Solve the equation 4(x - 3) = 52.",
    "The number of days a tank lasts varies inversely as the number of taps. 6 taps empty it in 20 days. How long do 8 taps take?",
)


# ---------------------------------------------------------------- kits and ground truth

def build_requests() -> dict[str, CompileRequest]:
    booklet = PRESETS["booklet"]
    network = booklet.network()
    return {
        "quick": demo_request(),
        "booklet": CompileRequest(
            blueprint=Blueprint(**booklet.blueprint().model_dump(), version=1), families=demo_families() + booklet_families(), batches=network.batches,
            storage_sites=network.storage_sites, reserve_storage_site_id=next(s.id for s in network.storage_sites if s.kind == "reserve_store"),
            reserve_count=1),
    }


def content_tags(item) -> list[str]:
    text = " ".join([item.stem.en, item.math["text"] if item.math else "", *getattr(item, "options", [])])
    tags = [("notation", item.math is not None or bool(re.search(r"[²³≥≤×√½]", text))), ("decimal", bool(re.search(r"\d\.\d", text))),
            ("grouped", bool(re.search(r"\d,\d{3}", text))), ("fraction", bool(re.search(r"\d/\d", text)))]
    return [name for name, present in tags if present]


def page_questions(pdf: pdfium.PdfDocument, form) -> dict[int, list[int]]:
    """1-based page -> 1-based question numbers whose first words are in the page's text layer."""
    pages: dict[int, list[int]] = {}
    for number, page in enumerate(pdf, 1):
        textpage = page.get_textpage()
        pages[number] = [index for index, item in enumerate(form.instances, 1) if textpage.search(item.prompt.ms[:28]).get_next() is not None]
    return pages


def printed_forms(compilation: Compilation):
    return [form for form in compilation.forms if not form.is_reserve]


def prepare(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "pdf").mkdir(exist_ok=True)
    kits, rows = {}, []
    for name, request in build_requests().items():
        printed = compile_exam(request.model_copy(update={"seed": PRINTED_SEED}))
        unseen = compile_exam(request.model_copy(update={"seed": UNSEEN_SEED}))
        papers = []
        for form in printed_forms(printed):
            data = render_pdf(printed, form.id)
            path = out / "pdf" / f"{name}-{form.batch_id}.pdf"
            path.write_bytes(data)
            layout = page_questions(pdfium.PdfDocument(data), form)
            papers.append({"form_id": form.id, "batch_id": form.batch_id, "pdf": f"pdf/{path.name}", "pages": len(layout), "questions_by_page": layout,
                           "content": {str(n): content_tags(item) for n, item in enumerate(form.instances, 1)}})
        kits[name] = {"printed": printed.model_dump(mode="json"), "unseen": unseen.model_dump(mode="json"), "papers": papers}
        rows += plan(name, papers)
    probe = render_sheet("Number and notation probe", [text for _, text in PROBE_LINES])
    practice = render_sheet("Practice sheet: Mathematics revision", PRACTICE_QUESTIONS)
    for filename, image in (("number-probe.pdf", probe), ("practice-sheet.pdf", practice)):
        image.save(out / "pdf" / filename, "PDF", resolution=150)
    rows += [row("shared", "probe-flat", "Number and notation probe, flat and well lit (control)", [], "probe", "pdf/number-probe.pdf"),
             row("shared", "probe-angle", "Number and notation probe, photographed at an angle", ["angle"], "probe", "pdf/number-probe.pdf"),
             row("shared", "practice-flat", "Unrelated practice sheet printed from this kit, flat", [], "unrelated", "pdf/practice-sheet.pdf"),
             row("shared", "practice-angle-shadow", "Unrelated practice sheet, angle and a hand shadow", ["angle", "shadow"], "unrelated", "pdf/practice-sheet.pdf")]
    (out / "kit.json").write_text(json.dumps({"printed_seed": PRINTED_SEED, "unseen_seed": UNSEEN_SEED, "kits": kits,
                                              "probe": [{"category": c, "text": t} for c, t in PROBE_LINES], "practice": list(PRACTICE_QUESTIONS)}, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "manifest.template.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "CHECKLIST.md").write_text(checklist(rows, kits), encoding="utf-8")
    print(f"Wrote {len(rows)} planned captures, {sum(len(k['papers']) for k in kits.values()) + 2} PDFs and CHECKLIST.md to {out}")


def render_sheet(title: str, lines) -> Image.Image:
    """A plain A4 page (1240 x 1754 px at 150 dpi) of known lines, set in the compiler's font."""
    page = Image.new("RGB", (1240, 1754), "white")
    draw = ImageDraw.Draw(page)
    draw.text((100, 100), title, fill="black", font=ImageFont.truetype(str(FONTS / "DejaVuSans-Bold.ttf"), 44))
    font, y = ImageFont.truetype(str(FONTS / "DejaVuSans.ttf"), 34), 220
    for number, line in enumerate(lines, 1):
        draw.text((100, y), f"{number}. {line}", fill="black", font=font)
        y += 110
    return page


def row(kit: str, ident: str, instruction: str, conditions: list[str], material: str, source_pdf: str, parts: list[dict] | None = None, shows: list[dict] | None = None) -> dict:
    """One planned capture. The owner fills the blank fields; ``parts`` say what to photograph, ``shows`` is the ground truth."""
    return {"id": f"{kit}-{ident}", "kit": kit, "instruction": instruction, "material": material, "conditions": conditions, "source_pdf": source_pdf,
            "parts": parts or [], "shows": shows or [], "file": "", "source": "real_photo", "device": "", "captured_at": "", "consent_no_personal_data": False, "notes": ""}


def plan(kit: str, papers: list[dict]) -> list[dict]:
    """Ten capture situations per kit. Pages and questions are read from the rendered papers, never hard-coded."""
    first, second = papers[0], papers[1]

    def pages(paper):
        return [number for number, questions in paper["questions_by_page"].items() if questions]

    def part(paper, page, question=None):
        return {"form_id": paper["form_id"], "pdf": paper["pdf"], "page": page, **({"question": question} if question else {})}

    def shows(parts, papers_by_form):
        out: dict[str, list[int]] = {}
        for item in parts:
            questions = [item["question"]] if item.get("question") else papers_by_form[item["form_id"]]["questions_by_page"][item["page"]]
            out.setdefault(item["form_id"], []).extend(q for q in questions if q not in out.get(item["form_id"], []))
        return [{"form_id": form_id, "questions": questions} for form_id, questions in out.items()]

    index = {paper["form_id"]: paper for paper in papers}
    p1, p2 = pages(first), pages(second)
    page_a, page_b = p1[0], p1[min(1, len(p1) - 1)]
    # Prefer a page that carries mathematical notation for the content strata.
    notation = next((n for n in p1 if any("notation" in first["content"][str(q)] for q in first["questions_by_page"][n])), page_b)
    crop_question = first["questions_by_page"][page_a][min(1, len(first["questions_by_page"][page_a]) - 1)]
    other_question = second["questions_by_page"][p2[0]][0]

    def make(ident, instruction, conditions, parts, material="printed"):
        return row(kit, ident, instruction, conditions, material, "", parts, shows(parts, index))

    rows = [
        make("flat", f"Paper {first['batch_id']} page {page_a}, flat, even light (control).", [], [part(first, page_a)]),
        make("angle", f"Paper {first['batch_id']} page {notation}, camera at a clear angle from one side.", ["angle"], [part(first, notation)]),
        make("crop-no-qr", f"Only question {crop_question} of paper {first['batch_id']}: crop so the QR code and header are NOT in the photo.", ["crop_no_qr"], [part(first, page_a, crop_question)]),
        make("blur", f"Paper {second['batch_id']} page {p2[0]}, deliberately out of focus or moving.", ["blur"], [part(second, p2[0])]),
        make("shadow", f"Paper {second['batch_id']} page {p2[-1]}, your hand or phone casting a shadow across the text.", ["shadow"], [part(second, p2[-1])]),
        make("low-light", f"Paper {first['batch_id']} page {page_a}, in a dim room without flash.", ["low_light"], [part(first, page_a)]),
        make("messaging", f"Paper {first['batch_id']} page {page_b}: photograph, send it through WhatsApp or Telegram to yourself, then save the received (compressed) copy.", ["messaging_compression"], [part(first, page_b)]),
        make("occlusion", f"Paper {first['batch_id']} page {page_a}, a finger covering some numbers or words.", ["occlusion"], [part(first, page_a)]),
        make("two-papers", f"One photo containing question {crop_question} of {first['batch_id']} and question {other_question} of {second['batch_id']}, side by side.", ["two_papers"], [part(first, page_a, crop_question), part(second, p2[0], other_question)]),
        make("multi-page-pdf", f"Scan paper {second['batch_id']} pages {p2[0]} to {p2[min(2, len(p2) - 1)]} to ONE PDF with a phone scanning app (at most 3 pages).", ["multi_page_pdf"],
             [part(second, number) for number in p2[:3]]),
    ]
    for item in rows:
        item["source_pdf"] = item["parts"][0]["pdf"]
    return rows


def checklist(rows: list[dict], kits: dict) -> str:
    lines = ["# AntiBocor physical capture checklist", "",
             "Every paper in this kit is ORIGINAL SYNTHETIC material. There are no real candidates, schools or confidential papers. Do not photograph anyone or anything personal.",
             "", "Setup: print every PDF in `pdf/` single-sided, A4, 100% scale (no fit-to-page), black ink. Use one or more real phones. Keep the original, unedited files.", "",
             f"Planned captures: {len(rows)} (minimum 20 varied photographs plus the negatives). Record how many you actually take; do not tune matching on this set.", "",
             "For each capture: save the file (JPEG/PNG/PDF) in one folder, write its filename into `file` in `manifest.json` (copy of `manifest.template.json`),",
             "fill `device` and `captured_at`, set `consent_no_personal_data` to true, and add anything unusual to `notes`. Delete rows you did not capture.", "",
             "| Done | ID | What to capture | Conditions |", "|---|---|---|---|"]
    lines += [f"| [ ] | {item['id']} | {item['instruction']} | {', '.join(item['conditions']) or 'none'} |" for item in rows]
    lines += ["", "Content coverage in the printed papers (from `kit.json`):", ""]
    for name, kit in kits.items():
        tags = sorted({tag for paper in kit["papers"] for found in paper["content"].values() for tag in found})
        lines.append(f"- {name}: tags present in questions = {', '.join(tags) or 'none'}. Fractions, grouped numbers and decimals that the generated questions lack are covered by the number probe sheet.")
    lines += ["", "Extra if you can: re-photograph the same page on a second phone; photograph a page printed from an older compile after a reprint; photograph two copies of the same form.",
              "Then run `./manage.sh eval forensics-capture --kit <kit dir> --captures <folder> --manifest <manifest.json>`."]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- simulation (OpenCV; never photographs)

def render(pdf_path: Path, page: int) -> Image.Image:
    return pdfium.PdfDocument(str(pdf_path))[page - 1].render(scale=SCALE).to_pil().convert("RGB")


def question_rows(pdf_path: Path, page: int, form, question: int) -> tuple[int, int]:
    """Pixel rows of one question on a page, from the text layer's geometry."""
    document = pdfium.PdfDocument(str(pdf_path))
    pdf_page = document[page - 1]
    textpage, height = pdf_page.get_textpage(), pdf_page.get_height()
    tops = {}
    for index, item in enumerate(form.instances, 1):
        found = textpage.search(item.prompt.ms[:28]).get_next()
        if found is not None:
            tops[index] = height - textpage.get_charbox(found[0])[3]
    top = tops[question]
    following = [t for t in tops.values() if t > top]
    bottom = min(following) - 4 if following else min(top + 140, height)
    return round((top - 6) * SCALE), round(bottom * SCALE)


def _array(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("RGB"))


def angle(image: Image.Image, rng: random.Random) -> Image.Image:
    """Perspective: the page photographed from one side on a dark desk, far edge narrower."""
    width, height = image.size
    canvas = (round(width * 1.35), round(height * 1.2))
    side = rng.choice((-1, 1))
    inset = rng.uniform(0.10, 0.16)
    top_left, top_right = (0.15 + (inset if side > 0 else 0)) * canvas[0], (0.85 - (inset if side < 0 else 0)) * canvas[0]
    quad = np.float32([[top_left, 0.08 * canvas[1]], [top_right, 0.08 * canvas[1] + side * 0.03 * canvas[1]], [0.93 * canvas[0], 0.93 * canvas[1]], [0.07 * canvas[0], 0.92 * canvas[1]]])
    matrix = cv2.getPerspectiveTransform(np.float32([[0, 0], [width, 0], [width, height], [0, height]]), quad)
    warped = cv2.warpPerspective(_array(image), matrix, canvas, flags=cv2.INTER_AREA, borderValue=(70, 52, 38))
    return Image.fromarray(warped)


def blur(image: Image.Image, rng: random.Random) -> Image.Image:
    sigma = rng.uniform(2.2, 3.0)
    kernel = np.zeros((9, 9), np.float32)
    kernel[4, :] = 1 / 9  # a little horizontal motion on top of defocus
    return Image.fromarray(cv2.filter2D(cv2.GaussianBlur(_array(image), (0, 0), sigma), -1, kernel))


def shadow(image: Image.Image, rng: random.Random) -> Image.Image:
    array = _array(image).astype(np.float32)
    height, width = array.shape[:2]
    mask = np.zeros((height, width), np.float32)
    x = rng.uniform(0.25, 0.55) * width
    cv2.fillPoly(mask, [np.int32([[x, 0], [x + 0.35 * width, 0], [x + 0.15 * width, height], [x - 0.2 * width, height]])], 1.0)
    mask = cv2.GaussianBlur(mask, (0, 0), width / 25)
    return Image.fromarray(np.clip(array * (1 - 0.55 * mask[..., None]), 0, 255).astype(np.uint8))


def low_light(image: Image.Image, rng: random.Random) -> Image.Image:
    array = (_array(image).astype(np.float32) / 255) ** 1.7 * 0.38
    noise = np.random.default_rng(rng.randrange(2**32)).normal(0, 0.035, array.shape)
    return Image.fromarray(np.clip((array + noise) * 255, 0, 255).astype(np.uint8))


def messaging_compression(image: Image.Image, rng: random.Random) -> Image.Image:
    for quality in (45, 35):
        scale = 1280 / max(image.size)
        if scale < 1:
            image = image.resize((round(image.width * scale), round(image.height * scale)), Image.LANCZOS)
        buffer = BytesIO()
        image.save(buffer, "JPEG", quality=quality)
        image = Image.open(BytesIO(buffer.getvalue())).convert("RGB")
    return image


def occlusion(image: Image.Image, rng: random.Random) -> Image.Image:
    """Two skin-toned finger ellipses over text, together about 6% of the page."""
    array = _array(image).copy()
    ink = np.where((array.min(axis=2) < 110).any(axis=1))[0]
    height, width = array.shape[:2]
    for _ in range(2):
        cy = int(rng.choice(ink)) if len(ink) else height // 2
        cx = rng.randint(width // 5, width * 4 // 5)
        cv2.ellipse(array, (cx, cy), (int(width * 0.09), int(width * 0.05)), rng.uniform(-30, 30), 0, 360, (214 + rng.randint(-10, 10), 160, 128), -1)
    return Image.fromarray(array)


def desk_pair(left: Image.Image, right: Image.Image) -> Image.Image:
    height = max(left.height, right.height)
    canvas = Image.new("RGB", (left.width + right.width + 90, height + 80), (92, 70, 50))
    canvas.paste(left, (30, 40))
    canvas.paste(right, (left.width + 60, 40))
    return canvas


EFFECTS = {"angle": angle, "blur": blur, "shadow": shadow, "low_light": low_light, "messaging_compression": messaging_compression, "occlusion": occlusion}
CHAIN_ORDER = ("occlusion", "shadow", "low_light", "blur", "angle", "messaging_compression")  # scene first, then optics, then transport


def jpeg_bytes(image: Image.Image, quality: int = 88) -> bytes:
    buffer = BytesIO()
    image.save(buffer, "JPEG", quality=quality)
    return buffer.getvalue()


def swap_qr(target: Image.Image, donor: Image.Image) -> Image.Image:
    """Paste the donor page's QR code over the target's: a printed code that disagrees with the text."""
    found = zxingcpp.read_barcodes(target.convert("L"))
    other = zxingcpp.read_barcodes(donor.convert("L"))
    if not found or not other:
        raise RuntimeError("QR code not found on a rendered page")
    box = lambda r: (min(p.x for p in (r.position.top_left, r.position.bottom_right, r.position.top_right, r.position.bottom_left)) - 8,  # noqa: E731
                     min(p.y for p in (r.position.top_left, r.position.bottom_right, r.position.top_right, r.position.bottom_left)) - 8,
                     max(p.x for p in (r.position.top_left, r.position.bottom_right, r.position.top_right, r.position.bottom_left)) + 8,
                     max(p.y for p in (r.position.top_left, r.position.bottom_right, r.position.top_right, r.position.bottom_left)) + 8)
    out = target.copy()
    out.paste(donor.crop(box(other[0])), box(found[0])[:2])
    return out


def simulate(kit_dir: Path, out: Path) -> None:
    kit = json.loads((kit_dir / "kit.json").read_text(encoding="utf-8"))
    rows = json.loads((kit_dir / "manifest.template.json").read_text(encoding="utf-8"))
    forms = {form["id"]: form for item in kit["kits"].values() for form in item["printed"]["forms"]}
    from antibocor.domain.models import ExamForm
    form_of = lambda form_id: ExamForm.model_validate(forms[form_id])  # noqa: E731
    out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for item in rows:
        rng = random.Random(f"antibocor-simulation-{item['id']}")
        parts = item["parts"]
        if item["material"] != "printed":
            images = [render_sheet_from(kit_dir / item["source_pdf"])]
        else:
            images = []
            for part in parts:
                page = render(kit_dir / part["pdf"], part["page"])
                if part.get("question"):
                    top, bottom = question_rows(kit_dir / part["pdf"], part["page"], form_of(part["form_id"]), part["question"])
                    page = page.crop((0, top, page.width, bottom))
                images.append(page)
        if "two_papers" in item["conditions"]:
            images = [desk_pair(*images)]
        if "multi_page_pdf" in item["conditions"]:
            pages = [angle(image, rng) for image in images]
            name = f"SIM-{item['id']}.pdf"
            pages[0].save(out / name, "PDF", resolution=150, save_all=True, append_images=pages[1:])
        else:
            image = images[0]
            for condition in CHAIN_ORDER:
                if condition in item["conditions"]:
                    image = EFFECTS[condition](image, rng)
            name = f"SIM-{item['id']}.jpg"
            (out / name).write_bytes(jpeg_bytes(image))
        manifest.append({**item, "file": name, "source": "simulated", "device": "OpenCV simulation", "captured_at": "", "consent_no_personal_data": True,
                         "notes": "SYNTHETIC SIMULATION of a rendered page. Not a photograph and not real-photo evidence."})
    # A printed code that disagrees with the page's wording, made by swapping QR codes between two papers of one kit.
    name_kit = next(iter(kit["kits"]))
    papers = kit["kits"][name_kit]["papers"]
    target, donor = papers[0], papers[1]
    page = swap_qr(render(kit_dir / target["pdf"], 1), render(kit_dir / donor["pdf"], 1))
    (out / "SIM-conflict-qr-text.jpg").write_bytes(jpeg_bytes(page))
    manifest.append({**row(name_kit, "conflict-qr-text", "Simulated: QR code from one paper pasted onto another paper's page", ["conflicting_qr_text"], "printed", target["pdf"],
                           [{"form_id": target["form_id"], "pdf": target["pdf"], "page": 1}],
                           [{"form_id": target["form_id"], "questions": target["questions_by_page"]["1"]}]),
                     "file": "SIM-conflict-qr-text.jpg", "source": "simulated", "device": "OpenCV simulation", "consent_no_personal_data": True,
                     "code_form_id": donor["form_id"], "notes": "SYNTHETIC SIMULATION: composited QR code. Not a photograph."})
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(manifest)} SIMULATED captures and manifest.json to {out}")


def render_sheet_from(pdf_path: Path) -> Image.Image:
    return pdfium.PdfDocument(str(pdf_path))[0].render(scale=SCALE).to_pil().convert("RGB")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare_parser = sub.add_parser("prepare")
    prepare_parser.add_argument("--out", type=Path, required=True)
    simulate_parser = sub.add_parser("simulate")
    simulate_parser.add_argument("--kit", type=Path, required=True)
    simulate_parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    prepare(args.out) if args.command == "prepare" else simulate(args.kit, args.out)


if __name__ == "__main__":
    main()
