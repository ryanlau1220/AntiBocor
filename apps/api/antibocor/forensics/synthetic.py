"""Synthetic leak evidence made from the compiled papers.

Shared by ``/api/demo-evidence`` and ``evals/forensics.py``. Question crops and
covered digits use the exact geometry of the paper PDF's text layer. Chat and
social frames are drawn with PIL using fictional names. All randomness is
seeded, so every kind is reproducible.
"""
from collections.abc import Callable
from io import BytesIO
import random

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
import pypdfium2 as pdfium

from antibocor.domain.models import Compilation, ExamForm

DEMO_KINDS = ("page-photo", "cropped-question", "occluded-question", "whatsapp-forward", "threads-two-papers", "retyped-message", "unrelated")
SCALE = 2.2


def _document(pdf: bytes | pdfium.PdfDocument) -> pdfium.PdfDocument:
    return pdf if isinstance(pdf, pdfium.PdfDocument) else pdfium.PdfDocument(pdf)


def render_page(pdf: bytes | pdfium.PdfDocument, scale: float = SCALE) -> Image.Image:
    return _document(pdf)[0].render(scale=scale).to_pil().convert("RGB")


def _top(page: pdfium.PdfPage, prompt: str) -> float | None:
    """Distance in points from the top of the page to the top of a question's first line."""
    textpage = page.get_textpage()
    match = textpage.search(prompt[:28]).get_next()
    if match is None:
        return None
    return page.get_height() - textpage.get_charbox(match[0])[3]


def question_box(pdf: bytes | pdfium.PdfDocument, form: ExamForm, index: int, scale: float = SCALE) -> tuple[int, int] | None:
    """Pixel rows of question ``index`` (0-based) on page 1, or None when it is not there.

    The block starts just above the question's first line and ends 4 pt above the
    next question, or 140 pt below its own top for the last question on the page.
    """
    page = _document(pdf)[0]
    tops = [_top(page, instance.prompt.ms) for instance in form.instances]
    top = tops[index]
    if top is None:
        return None
    following = [t for t in tops if t is not None and t > top]
    bottom = min(following) - 4 if following else top + 140
    return round((top - 6) * scale), round(min(bottom, page.get_height()) * scale)


def digit_boxes(pdf: bytes | pdfium.PdfDocument, top: int, bottom: int, scale: float = SCALE) -> list[tuple[int, int, int, int]]:
    """Pixel boxes of every digit character between pixel rows ``top`` and ``bottom`` of page 1."""
    page = _document(pdf)[0]
    textpage, height = page.get_textpage(), page.get_height()
    boxes = []
    for i in range(textpage.count_chars()):
        if not textpage.get_text_range(i, 1).isdigit():
            continue
        left, low, right, high = textpage.get_charbox(i)
        box = (round(left * scale), round((height - high) * scale), round(right * scale), round((height - low) * scale))
        if box[1] >= top and box[3] <= bottom:
            boxes.append(box)
    return boxes


def _gradient(size: tuple[int, int], rng: random.Random, low: float, high: float) -> np.ndarray:
    width, height = size
    angle = rng.uniform(0, 2 * np.pi)
    x, y = np.meshgrid(np.linspace(-1, 1, width), np.linspace(-1, 1, height))
    ramp = (x * np.cos(angle) + y * np.sin(angle) + 1.5) / 3
    return low + (high - low) * ramp[..., None]


def _shadow(size: tuple[int, int], polygon: list[tuple[float, float]], strength: float, blur: float) -> np.ndarray:
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).polygon(polygon, fill=255)
    return 1 - strength * np.asarray(mask.filter(ImageFilter.GaussianBlur(blur)), dtype=float)[..., None] / 255


def _apply(image: Image.Image, factor: np.ndarray) -> Image.Image:
    return Image.fromarray(np.clip(np.asarray(image, dtype=float) * factor, 0, 255).astype(np.uint8))


def photograph(page: Image.Image, rng: random.Random, *, upside_down: bool = False) -> tuple[Image.Image, list[list[float]]]:
    """A phone photo of a page lying on a desk: strong perspective, uneven light and a hand's shadow.

    Returns the photo and the page's true corners (tl, tr, br, bl) in its pixels.
    """
    if upside_down:
        page = page.rotate(180)
    width, height = page.size
    canvas = (round(width * 1.3), round(height * 1.15))
    j = lambda: rng.uniform(-0.015, 0.015)  # noqa: E731
    # Photographed from across a desk: the far edge is narrower and the page is turned slightly.
    quad = [((0.22 + j()) * canvas[0], (0.07 + j()) * canvas[1]), ((0.83 + j()) * canvas[0], (0.10 + j()) * canvas[1]),
            ((0.95 + j()) * canvas[0], (0.94 + j()) * canvas[1]), ((0.05 + j()) * canvas[0], (0.90 + j()) * canvas[1])]
    matrix = cv2.getPerspectiveTransform(np.float32([[0, 0], [width, 0], [width, height], [0, height]]), np.float32(quad))
    warped = cv2.warpPerspective(np.asarray(page), matrix, canvas, flags=cv2.INTER_AREA)
    inside = cv2.warpPerspective(np.full((height, width), 255, np.uint8), matrix, canvas)[..., None] / 255
    noise = np.random.default_rng(rng.randrange(2**32)).normal(0, 6, (canvas[1], canvas[0], 1))
    desk = np.clip(np.array([118, 88, 62], dtype=float) + noise, 0, 255)
    photo = Image.fromarray((warped * inside + desk * (1 - inside)).astype(np.uint8))
    shadow = [(canvas[0] * rng.uniform(0.55, 0.65), canvas[1]), (canvas[0] * rng.uniform(0.75, 0.85), canvas[1] * rng.uniform(0.45, 0.55)), (canvas[0], canvas[1] * 0.4), (canvas[0], canvas[1])]
    photo = _apply(photo, _gradient(canvas, rng, 0.72, 1.04) * _shadow(canvas, shadow, 0.35, 60))
    photo = photo.filter(ImageFilter.GaussianBlur(0.7))
    ratio = 1600 / max(canvas)
    photo = photo.resize((round(canvas[0] * ratio), round(canvas[1] * ratio)), Image.LANCZOS)
    return photo, [[round(x * ratio, 1), round(y * ratio, 1)] for x, y in quad]


def shade(image: Image.Image, rng: random.Random) -> Image.Image:
    """Uneven light and a shadow band, without changing the geometry."""
    width, height = image.size
    x = rng.uniform(0.3, 0.6) * width
    band = [(x, 0), (x + 0.25 * width, 0), (x + 0.1 * width, height), (x - 0.15 * width, height)]
    return _apply(image, _gradient(image.size, rng, 0.7, 1.02) * _shadow(image.size, band, 0.3, max(8, width / 40)))


def cover(image: Image.Image, boxes: list[tuple[int, int, int, int]], rng: random.Random) -> Image.Image:
    """Skin-toned thumb blobs over every box, as if the photographer's thumb hid the numbers."""
    image = image.copy()
    draw = ImageDraw.Draw(image)
    for left, top, right, bottom in boxes:
        tone = tuple(c + rng.randint(-12, 12) for c in (214, 160, 128))
        pad_x, pad_y = rng.uniform(4, 9), rng.uniform(5, 10)
        draw.rounded_rectangle((left - pad_x, top - pad_y, right + pad_x, bottom + pad_y), radius=12, fill=tone, outline=tuple(c - 30 for c in tone), width=2)
    return image


def _font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.load_default(size=size)


def _wrap(text: str, size: int, width: int) -> list[str]:
    font, lines = _font(size), []
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split():
            candidate = f"{line} {word}".strip()
            if font.getlength(candidate) <= width:
                line = candidate
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def _fit(image: Image.Image, width: int) -> Image.Image:
    return image.resize((width, round(image.height * width / image.width)), Image.LANCZOS)


def whatsapp(image: Image.Image, caption: str, rng: random.Random) -> Image.Image:
    """A forwarded photo in a WhatsApp group, drawn as a 1080 px phone screenshot."""
    picture = _fit(image, 860)
    caption_lines = _wrap(caption, 34, 840)
    bubble = (60, 260, 1020, 260 + 70 + picture.height + 30 + 46 * len(caption_lines) + 60)
    screen = Image.new("RGB", (1080, bubble[3] + 160), (236, 229, 221))
    draw = ImageDraw.Draw(screen)
    draw.rectangle((0, 0, 1080, 190), fill=(7, 94, 84))
    draw.ellipse((40, 60, 130, 150), fill=(160, 200, 190))
    draw.text((160, 62), "Kelas Tambahan Sains 5A", fill="white", font=_font(40))
    draw.text((160, 116), "Aina, Haziq, Mei Ling, Kumar, You", fill=(200, 230, 225), font=_font(28))
    draw.rounded_rectangle(bubble, radius=24, fill="white")
    draw.text((bubble[0] + 24, bubble[1] + 18), "Forwarded many times", fill=(130, 130, 130), font=_font(26))
    screen.paste(picture, (bubble[0] + 50, bubble[1] + 70))
    y = bubble[1] + 70 + picture.height + 30
    for line in caption_lines:
        draw.text((bubble[0] + 30, y), line, fill=(20, 20, 20), font=_font(34))
        y += 46
    draw.text((bubble[2] - 130, bubble[3] - 46), f"07:{rng.randint(10, 59)}", fill=(130, 130, 130), font=_font(26))
    return screen


def threads(images: list[Image.Image], caption: str, rng: random.Random) -> Image.Image:
    """A public Threads post carrying several pictures, drawn as a 1080 px phone screenshot."""
    pictures = [_fit(image, 940) for image in images]
    caption_lines = _wrap(caption, 36, 900)
    height = 330 + 50 * len(caption_lines) + sum(p.height + 30 for p in pictures) + 140
    screen = Image.new("RGB", (1080, height), "white")
    draw = ImageDraw.Draw(screen)
    draw.text((470, 40), "Threads", fill=(10, 10, 10), font=_font(40))
    draw.line((0, 120, 1080, 120), fill=(225, 225, 225), width=2)
    draw.ellipse((40, 160, 130, 250), fill=(190, 170, 220))
    draw.text((150, 170), "kakak.tuisyen.spm", fill=(10, 10, 10), font=_font(34))
    draw.text((150, 215), f"{rng.randint(2, 9)}j", fill=(150, 150, 150), font=_font(28))
    y = 290
    for line in caption_lines:
        draw.text((150, y), line, fill=(20, 20, 20), font=_font(36))
        y += 50
    y += 20
    for picture in pictures:
        screen.paste(picture, (100, y))
        draw.rectangle((100, y, 100 + picture.width, y + picture.height), outline=(220, 220, 220), width=2)
        y += picture.height + 30
    draw.text((150, y + 30), f"{rng.randint(120, 900)} suka   {rng.randint(20, 90)} balasan   {rng.randint(40, 400)} kongsi", fill=(150, 150, 150), font=_font(28))
    return screen


def jpeg(image: Image.Image, quality: int) -> bytes:
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=quality)
    return buffer.getvalue()


def _trim(crop: Image.Image) -> Image.Image:
    """People crop away the blank answer space below the question."""
    ink = ImageOps.invert(crop.convert("L")).point(lambda v: 255 if v > 40 else 0).getbbox()
    return crop.crop((0, 0, crop.width, min(crop.height, ink[3] + 30))) if ink else crop


def question_crop(pdf: pdfium.PdfDocument, form: ExamForm, index: int, rng: random.Random | None = None) -> Image.Image:
    """Question ``index`` (0-based) cut from page 1; with ``rng``, every digit is covered by a thumb."""
    rows = question_box(pdf, form, index)
    if rows is None:
        raise ValueError(f"Question {index + 1} of {form.id} is not on page 1")
    page = render_page(pdf)
    if rng is not None:
        page = cover(page, digit_boxes(pdf, *rows), rng)
    return _trim(page.crop((0, rows[0], page.width, rows[1])))


def demo(kind: str, view: Compilation, paper_pdf: Callable[[str], bytes]) -> tuple[bytes, str, str]:
    """Return ``(data, mime_type, filename)`` for a synthetic evidence kind made from the papers in use."""
    if kind not in DEMO_KINDS:
        raise ValueError(f"Unknown evidence kind {kind}")
    rng = random.Random(f"antibocor-{kind}")
    by_batch = {form.batch_id: form for form in view.forms if form.batch_id}
    pdf = lambda batch: pdfium.PdfDocument(paper_pdf(by_batch[batch].id))  # noqa: E731
    if kind == "page-photo":
        photo, _ = photograph(render_page(pdf("batch-sbh")), rng, upside_down=True)
        return jpeg(photo, 55), "image/jpeg", "desk-photo-sabah.jpg"
    if kind == "cropped-question":
        return jpeg(question_crop(pdf("batch-sgr"), by_batch["batch-sgr"], 1), 60), "image/jpeg", "threads-screenshot-crop.jpg"
    if kind == "occluded-question":
        return jpeg(shade(question_crop(pdf("batch-prk"), by_batch["batch-prk"], 2, rng), rng), 60), "image/jpeg", "thumb-over-numbers.jpg"
    if kind == "whatsapp-forward":
        return jpeg(whatsapp(question_crop(pdf("batch-prk"), by_batch["batch-prk"], 0), "Soalan bocor untuk esok. Share cepat sebelum kena padam!!", rng), 70), "image/jpeg", "whatsapp-forward.jpg"
    if kind == "threads-two-papers":
        perak, sabah = question_crop(pdf("batch-prk"), by_batch["batch-prk"], 1), question_crop(pdf("batch-sbh"), by_batch["batch-sbh"], 2)
        return jpeg(threads([perak, sabah], "Dua soalan dari kertas Matematik esok. Siapa ada yang lain?", rng), 70), "image/jpeg", "threads-two-papers.jpg"
    if kind == "retyped-message":
        item = by_batch["batch-sbh"].instances[2]
        return f"[07:42] Unknown sender: soalan bocor kertas esok!!\n{item.stem.ms}".encode(), "text/plain", "forwarded-chat.txt"
    image = Image.new("RGB", (1100, 260), (250, 248, 240))
    ImageDraw.Draw(image).text((40, 90), "Ramalan cuaca: hujan lebat di pantai timur petang ini.", fill=(30, 30, 30), font=_font(34))
    return jpeg(image, 70), "image/jpeg", "viral-image.jpg"
