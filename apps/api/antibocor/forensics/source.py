"""The matched question on its generated paper page, with only verified highlights.

The stem is found on the paper PDF's text layer and its words are walked in
order. A word is highlighted only when the same normalised token (alphabetic,
3+ characters) or the same number value was read on one of the candidate's
supporting evidence lines; an equation only when its exact displayed text is
on the page. Nothing is guessed: a stem that is not found gives no boxes.
"""
import re
from typing import Literal
import unicodedata

import pypdfium2 as pdfium

from antibocor.domain.models import QuestionInstance
from antibocor.forensics.fusion import NUMBER, TOKEN, _canonical, _math_expressions, _normalize, _numbers

SKIP = 3  # page words that may be skipped before each stem token


def _page_text(textpage) -> tuple[str, list[int]]:
    """NFKC-casefolded page text and the PDFium char index of each of its characters.

    PDFium counts UTF-16 units, so a character outside the BMP (a math italic 𝑥) takes two indexes.
    """
    text, indexes, index = [], [], 0
    for char in textpage.get_text_range():
        folded = unicodedata.normalize("NFKC", char).casefold()
        text.append(folded)
        indexes += [index] * len(folded)
        index += 2 if ord(char) > 0xFFFF else 1
    return "".join(text), indexes


def _box(textpage, indexes: list[int], height: float) -> list[float]:
    boxes = [textpage.get_charbox(i) for i in dict.fromkeys(indexes)]
    return [round(min(b[0] for b in boxes), 2), round(height - max(b[3] for b in boxes), 2),
            round(max(b[2] for b in boxes), 2), round(height - min(b[1] for b in boxes), 2)]


def _verified(token: str, lines: dict[int, tuple[set[str], set[str]]]) -> tuple[Literal["word", "number"], list[int]] | None:
    if re.fullmatch(NUMBER, token):
        value = _canonical(token)
        found = [i for i, (_, numbers) in lines.items() if value in numbers]
        return ("number", found) if found else None
    found = [i for i, (tokens, _) in lines.items() if token in tokens]
    if not found or (token.isalpha() and len(token) < 3):
        return None
    return ("word" if token.isalpha() else "number", found)


def locate(pdf: bytes, instance: QuestionInstance, language: Literal["ms", "en"], evidence_lines: list[dict], line_indexes: list[int],
           equation_exact: bool, math_text: str | None) -> dict:
    """Page and PDF-point boxes (top-left origin) of the stem words the evidence lines confirm."""
    lines = {}
    for i in line_indexes:
        if 0 <= i < len(evidence_lines):
            normal = _normalize(evidence_lines[i]["text"])
            lines[i] = (set(normal.split()), {value for _, _, value in _numbers(normal)})
    stem = getattr(instance.stem, language)
    document = pdfium.PdfDocument(pdf)
    try:
        for number in range(len(document)):
            page = document[number]
            textpage = page.get_textpage()
            hit = textpage.search(stem[:28]).get_next()
            if hit is None:
                continue
            width, height = page.get_width(), page.get_height()
            text, indexes = _page_text(textpage)
            start = next((p for p, i in enumerate(indexes) if i >= hit[0]), len(text))
            page_tokens = [(m.group(), indexes[m.start():m.end()]) for m in TOKEN.finditer(text, start)]
            words, cursor = [], 0
            for token in _normalize(stem).split():
                found = next((k for k in range(cursor, min(cursor + SKIP + 1, len(page_tokens))) if page_tokens[k][0] == token), None)
                if found is None:
                    continue
                cursor = found + 1
                verified = _verified(token, lines)
                if verified:
                    words.append({"text": token, "box": _box(textpage, page_tokens[found][1], height), "kind": verified[0], "lines": verified[1]})
            if equation_exact and math_text:
                shown = unicodedata.normalize("NFKC", math_text).casefold()
                at = text.find(shown, start)
                if at >= 0:
                    expected = set(_math_expressions(math_text))
                    showing = [i for i, line in enumerate(evidence_lines) if expected & set(_math_expressions(line["text"]))]
                    span = [indexes[p] for p in range(at, at + len(shown)) if not text[p].isspace()]
                    words.append({"text": math_text, "box": _box(textpage, span, height), "kind": "equation", "lines": showing})
            return {"located": True, "page": number, "page_count": len(document), "page_width": width, "page_height": height, "words": words}
        return {"located": False, "page": None, "page_count": len(document), "page_width": None, "page_height": None, "words": []}
    finally:
        document.close()
