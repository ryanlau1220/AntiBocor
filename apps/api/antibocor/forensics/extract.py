"""Bounded evidence extraction in recorded passes.

Images are read with RapidOCR (PaddleOCR PP-OCRv6 small models on ONNX
Runtime) as received, as an OpenCV-corrected copy and, when no printed code
fixed the orientation, as that copy turned 180°. The reading with the most
confidence-weighted characters is used, and every pass is recorded. PDFs are
rendered with pypdfium2. No system executables are needed.
"""
from collections.abc import Iterator
from io import BytesIO
from math import ceil, isfinite
from threading import Lock
from time import perf_counter
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError
import zxingcpp

from antibocor.forensics.preprocess import correction, derive

MAX_EVIDENCE_BYTES = 8 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
MAX_TEXT_CHARS = 50_000
MAX_PDF_PAGES = 3
OCR_LIMITATIONS = ["OCR engine: RapidOCR with PP-OCRv6 small models; Malay is read with the Latin recogniser",
                   "Stacked fractions, handwriting and heavy blur are not reliably read", "Confidence is the recogniser's average score, not a match probability",
                   "Derived copies are recomputed from the original upload, which is never modified"]
_engine = None
_engine_lock = Lock()


def render_pdf_page(page, *, scale: int = 2) -> Image.Image:
    """Bound allocation before PDFium rasterizes an untrusted vector page."""
    width, height = page.get_size()
    if (not all(isfinite(value) and 0 < value <= MAX_IMAGE_PIXELS / scale for value in (width, height))
            or ceil(width * scale) * ceil(height * scale) > MAX_IMAGE_PIXELS):
        raise ValueError("PDF page dimensions exceed the pixel limit")
    return page.render(scale=scale).to_pil().convert("RGB")


def _ocr(image: Image.Image) -> dict:
    """Recognised lines in reading order, their mean score and quality (Σ characters × score)."""
    global _engine
    with _engine_lock:
        if _engine is None:
            from rapidocr import RapidOCR
            _engine = RapidOCR(params={"Global.log_level": "error"})
        result = _engine(image.convert("RGB"))
    quads = [[[float(x), float(y)] for x, y in quad] for quad in (result.boxes if result.boxes is not None else [])]
    lines = [{"text": text, "score": round(float(score), 3), "box": [round(min(p[0] for p in quad)), round(min(p[1] for p in quad)), round(max(p[0] for p in quad)), round(max(p[1] for p in quad))]}
             for text, score, quad in zip(result.txts or [], result.scores or [], quads)]
    mean = sum(float(s) for s in result.scores or []) / len(lines) if lines else 0.0
    return {"lines": lines, "mean_score": round(mean, 3), "quality": round(sum(len(line["text"]) * line["score"] for line in lines), 1), "quads": quads}


def _codes(image: Image.Image) -> list[tuple[str, int]]:
    return [(r.text, r.rotation) for r in zxingcpp.read_barcodes(image.convert("L")) if r.text and len(r.text) <= 256]


def open_image(data: bytes, mime_type: str) -> Image.Image:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as source:
                if source.format != ("PNG" if mime_type == "image/png" else "JPEG"):
                    raise ValueError("Image content does not match its MIME type")
                if source.width * source.height > MAX_IMAGE_PIXELS:
                    raise ValueError("Image dimensions exceed the pixel limit")
                return ImageOps.exif_transpose(source).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ValueError("Invalid or oversized image") from exc


def step(name: str, status: str, summary: str | None = None) -> dict:
    return {"type": "step", "name": name, "status": status, **({"summary": summary} if summary else {})}


def _ocr_pass(name: str, image: Image.Image, page: int, steps: list[str], transform: dict | None, passes: list[dict]) -> Iterator[dict]:
    yield step(f"ocr_{name}", "started")
    started = perf_counter()
    reading = _ocr(image)
    passes.append({"name": name, "page": page, "steps": steps, "transform": transform, "width": image.width, "height": image.height,
                   "lines": [{**line, "page": page} for line in reading["lines"]], "mean_score": reading["mean_score"], "quality": reading["quality"],
                   "elapsed_ms": round((perf_counter() - started) * 1000), "chosen": False, "text": "\n".join(line["text"] for line in reading["lines"])})
    yield step(f"ocr_{name}", "finished", f"{len(reading['lines'])} lines, mean score {reading['mean_score']:.2f}, quality {reading['quality']:.0f}")
    return reading


def _image_passes(image: Image.Image, page: int, codes: set[str]) -> Iterator[dict]:
    """Run the recorded passes on one image; return this page's passes with the best one chosen."""
    passes: list[dict] = []
    yield step("decode_codes", "started")
    found = _codes(image)
    codes.update(text for text, _ in found)
    yield step("decode_codes", "finished", ", ".join(sorted({text for text, _ in found})) or "No printed code found")
    original = yield from _ocr_pass("original", image, page, [], None, passes)
    yield step("derive_copy", "started")
    fix = correction(image, code_rotation=found[0][1] if found else None, boxes=original["quads"])
    transform = {key: fix[key] for key in ("corners", "rotation", "flip")}
    corrected = derive(image, transform)
    yield step("derive_copy", "finished", "; ".join(fix["steps"]))
    copy_codes = _codes(corrected)
    codes.update(text for text, _ in copy_codes)
    yield from _ocr_pass("corrected", corrected, page, fix["steps"], transform, passes)
    if not found and not copy_codes:
        flipped = {**transform, "flip": True}
        yield from _ocr_pass("flipped", derive(image, flipped), page, [*fix["steps"], "Turned 180°"], flipped, passes)
    max(passes, key=lambda item: item["quality"])["chosen"] = True
    return passes


def extract_steps(data: bytes, mime_type: str) -> Iterator[dict]:
    """Yield step events for each pass, then ``{"type": "result", "extraction": ...}``."""
    if not data or len(data) > MAX_EVIDENCE_BYTES:
        raise ValueError("Evidence must contain 1 byte to 8 MiB")
    codes: set[str] = set()
    passes: list[dict] = []
    if mime_type == "text/plain":
        yield step("read_text", "started")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("Text evidence must be UTF-8") from exc
        if len(text) > MAX_TEXT_CHARS:
            raise ValueError("Evidence text is too long")
        yield step("read_text", "finished", f"{len(text):,} characters")
        lines, method = [{"text": line, "score": None, "box": None, "page": 0} for line in text.splitlines() if line.strip()], "utf8"
    elif mime_type == "application/pdf":
        if not data.startswith(b"%PDF-"):
            raise ValueError("Invalid PDF evidence")
        import pypdfium2 as pdfium
        try:
            pdf = pdfium.PdfDocument(data)
        except pdfium.PdfiumError as exc:
            raise ValueError("Unable to read PDF evidence") from exc
        yield step("read_pdf", "started")
        lines, methods = [], set()
        try:
            if len(pdf) > MAX_PDF_PAGES:
                raise ValueError(f"PDF evidence is limited to {MAX_PDF_PAGES} pages")
            for index, page in enumerate(pdf):
                image = render_pdf_page(page)
                layer = page.get_textpage().get_text_range().strip()
                if len(layer) >= 20:
                    codes.update(text for text, _ in _codes(image))
                    lines += [{"text": line, "score": None, "box": None, "page": index} for line in layer.splitlines() if line.strip()]
                    methods.add("pdf-text-layer")
                else:
                    page_passes = yield from _image_passes(image, index, codes)
                    passes += page_passes
                    lines += next(item for item in page_passes if item["chosen"])["lines"]
                    methods.add("rapidocr")
        finally:
            pdf.close()
        method = "+".join(sorted(methods)) or "pdf"
        yield step("read_pdf", "finished", f"{len(lines)} lines, {method}")
    elif mime_type in {"image/png", "image/jpeg"}:
        passes = yield from _image_passes(open_image(data, mime_type), 0, codes)
        lines, method = next(item for item in passes if item["chosen"])["lines"], "rapidocr"
    else:
        raise ValueError("Supported evidence types are text/plain, application/pdf, image/png and image/jpeg")
    text = "\n".join(line["text"] for line in lines)
    if len(text) > MAX_TEXT_CHARS:
        raise ValueError("Extracted text exceeds the text limit")
    chosen = [item for item in passes if item["chosen"]]
    yield {"type": "result", "extraction": {
        "method": method, "text": text, "lines": lines, "codes": sorted(codes)[:20], "passes": passes,
        "chosen_pass": chosen[0]["name"] if chosen else None,
        "confidence": round(sum(item["mean_score"] for item in chosen) / len(chosen), 3) if chosen else None,
        "limitations": OCR_LIMITATIONS if passes else []}}


def extract(data: bytes, mime_type: str) -> dict:
    """Extract text and decodable codes from synthetic text, PDF or image evidence."""
    for event in extract_steps(data, mime_type):
        if event["type"] == "result":
            return event["extraction"]
    raise RuntimeError("Extraction produced no result")
