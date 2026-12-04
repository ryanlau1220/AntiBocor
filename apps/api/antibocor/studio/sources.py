"""Curriculum sources: chunking with offsets, page numbers, learning-standard codes and hashes.

Imported documents stay in the local database. Outside it they appear only as
summaries and short excerpts with their attribution.
"""
from __future__ import annotations

import hashlib
from io import BytesIO
import re

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Chunk(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9-]{1,40}$")
    heading: str = Field(max_length=200)
    text: str = Field(min_length=1, max_length=4000)
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    page: int | None = Field(default=None, ge=1)
    sha256: str
    code: str | None = Field(default=None, pattern=r"^\d{1,2}\.\d{1,2}\.\d{1,2}$")
    objective_id: str | None = None


class Source(StrictModel):
    id: str
    title: str
    text: str
    sha256: str
    original_sha256: str | None = None
    revision_id: str = ""
    license: str = "Synthetic, created for this demonstration"
    attribution: str = Field(min_length=2, max_length=200)
    chunks: list[Chunk] = Field(min_length=1, max_length=200)


class SourceSummary(StrictModel):
    id: str
    revision_id: str
    title: str
    attribution: str
    license: str
    sha256: str
    chunks: int
    standards: int
    synthetic: bool


class SourceChunk(StrictModel):
    """A chunk as an examiner sees it for mapping: its code, page and heading and a short excerpt, never its full text."""
    chunk_id: str
    code: str | None
    page: int | None
    heading: str
    excerpt: str
    objective_id: str | None


MAX_CHUNKS = 200
_CONTENT_STANDARD = re.compile(r"^(\d{1,2}\.\d{1,2})(?![\d.])\s+(\S.*)$")
_LEARNING_STANDARD = re.compile(r"(?<![\d.])(\d{1,2}\.\d{1,2}\.\d{1,2})(?![\d.])\s+(?=\S)")


def _chunk(text: str, start: int, heading: str, cid: str, page: int | None = None, code: str | None = None) -> Chunk:
    return Chunk(id=cid, heading=heading[:200], text=text, start=start, end=start + len(text), page=page, sha256=hashlib.sha256(text.encode()).hexdigest(), code=code)


def excerpt(text: str, limit: int = 200) -> str:
    """Whitespace-collapsed text of at most ``limit`` characters, including a trailing ellipsis."""
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def summarize(source: Source) -> SourceSummary:
    return SourceSummary(id=source.id, revision_id=source.revision_id, title=source.title, attribution=source.attribution, license=source.license, sha256=source.sha256,
                         chunks=len(source.chunks), standards=sum(1 for c in source.chunks if c.code), synthetic="synthetic" in source.license.casefold())


def standards(source: Source, q: str | None = None) -> list[SourceChunk]:
    """The source's chunks in document order, filtered by a case-insensitive phrase in the code, heading or text."""
    phrase = (q or "").casefold().strip()
    return [SourceChunk(chunk_id=c.id, code=c.code, page=c.page, heading=c.heading, excerpt=excerpt(c.text), objective_id=c.objective_id)
            for c in source.chunks if not phrase or phrase in f"{c.code or ''} {c.heading} {c.text}".casefold()]


def make_source(source_id: str, title: str, text: str, license: str, attribution: str) -> Source:
    """Split text into sections at blank lines, keeping offsets and hashes."""
    chunks, offset = [], 0
    for block in re.split(r"\n\s*\n", text):
        start = text.find(block, offset)
        offset = start + len(block)
        if block.strip():
            leading = len(block) - len(block.lstrip())
            body = block.strip()
            heading = body.splitlines()[0]
            for position in range(0, len(body), 4000):
                if len(chunks) == MAX_CHUNKS:
                    raise ValueError(f"Sources are limited to {MAX_CHUNKS} chunks")
                chunks.append(_chunk(body[position:position + 4000], start + leading + position, heading, f"sec-{len(chunks) + 1}"))
    return Source(id=source_id, title=title, text=text, sha256=hashlib.sha256(text.encode()).hexdigest(), license=license, attribution=attribution, chunks=chunks)


def _rows(page, text: str) -> list[list[str]]:
    tables = page.extract_tables()
    if tables:
        return [[" ".join((cell or "").split()) for cell in row] for table in tables for row in table]
    return [[text]]


def _standards(pages: list[list[list[str]]]) -> list[tuple[str, str, int, str, str | None]]:
    """(id, heading, page, text, code) per learning-standard code, carrying content-standard titles across pages."""
    titles: dict[str, str] = {}
    found: dict[str, tuple[str, str, int, str, str | None]] = {}
    for number, rows in enumerate(pages, 1):
        for row in rows:
            first = next((cell for cell in row if cell.strip()), "")
            content = _CONTENT_STANDARD.match(first)
            if content:
                titles[content.group(1)] = content.group(2)
            for cell in row:
                parts = _LEARNING_STANDARD.split(cell)
                for code, statement in zip(parts[1::2], parts[2::2]):
                    cid = f"p{number}-" + code.replace(".", "-")
                    if cid in found or not statement.strip():
                        continue
                    group = code.rsplit(".", 1)[0]
                    heading = f"{group} {titles[group]}" if group in titles else code
                    text = f"{heading[:200]}\n{code} {statement.strip()}"
                    if len(text) > 4000:
                        raise ValueError("A learning standard exceeds the 4000-character chunk limit")
                    found[cid] = (cid, heading, number, text, code)
    return list(found.values())


def _paragraphs(pages: list[str]) -> list[tuple[str, str, int, str, str | None]]:
    """Paragraph groups of at most about 1200 characters per page."""
    found = []
    for number, text in enumerate(pages, 1):
        text = text.strip()
        if not text:
            continue
        block, part = [], 1
        for line in text.splitlines() + [None]:
            if line is not None and sum(len(x) + 1 for x in block) + len(line) <= 1200:
                block.append(line)
                continue
            body = "\n".join(block).strip()
            if body:
                if len(body) > 4000:
                    raise ValueError("A PDF paragraph exceeds the 4000-character chunk limit")
                found.append((f"p{number}-{part}", block[0], number, body, None))
                part += 1
            block = [line] if line is not None else []
    return found


def make_pdf_source(source_id: str, title: str, data: bytes, license: str, attribution: str, max_pages: int = 300) -> Source:
    """Extract a PDF with pdfplumber: one chunk per learning-standard code when the
    document has them (as the KSSM DSKP does), otherwise paragraph groups per page.

    Inline mathematical symbols drawn as glyph images or special fonts may be
    dropped; chunks keep their page number for citation.
    """
    import pdfplumber
    with pdfplumber.open(BytesIO(data)) as pdf:
        if len(pdf.pages) > max_pages:
            raise ValueError(f"PDF sources are limited to {max_pages} pages")
        texts = [page.extract_text() or "" for page in pdf.pages]
        rows = [_rows(page, text) for page, text in zip(pdf.pages, texts)]
    standards = _standards(rows)
    pieces = standards or _paragraphs(texts)
    if len(pieces) > MAX_CHUNKS:
        raise ValueError(f"Sources are limited to {MAX_CHUNKS} chunks")
    chunks, bodies, offset = [], [], 0
    for cid, heading, page, text, code in pieces:
        chunks.append(_chunk(text, offset, heading, cid, page=page, code=code))
        bodies.append(text)
        offset += len(text) + 2
    if not chunks:
        raise ValueError("No extractable text was found in the PDF")
    return Source(id=source_id, title=title, text="\n\n".join(bodies), sha256=hashlib.sha256(data).hexdigest(), license=license, attribution=attribution, chunks=chunks)


SYNTHETIC_TEXT = """§1 Persamaan linear dalam satu pemboleh ubah / Linear equations in one variable
Murid menyelesaikan persamaan linear berbentuk ax + b = c, persamaan dengan tanda kurung, persamaan dengan pecahan seperti x/a + b = c dan persamaan dengan pemboleh ubah pada kedua-dua belah. Murid membentuk persamaan linear daripada situasi harian yang melibatkan wang (RM) dan umur, menyelesaikannya dan menyemak jawapan secara penggantian.
Pupils solve linear equations of the form ax + b = c, equations with brackets, equations with fractions such as x/a + b = c, and equations with the unknown on both sides. Pupils form linear equations from everyday situations involving money (RM) and ages, solve them and check the answer by substitution.

§2 Ubahan / Variation
Murid menerangkan ubahan langsung y = kx, ubahan dengan kuasa dua y = kx², ubahan songsang y = k/x, ubahan songsang kuasa dua y = k/x² dan ubahan bergabung z = kxy. Murid menentukan pemalar ubahan daripada satu pasangan nilai dan menggunakannya untuk mencari nilai yang tidak diketahui, termasuk dalam konteks kadar kerja dan daya.
Pupils describe direct variation y = kx, variation with a square y = kx², inverse variation y = k/x, inverse-square variation y = k/x² and joint variation z = kxy. Pupils determine the constant of variation from one pair of values and use it to find unknown values, including in contexts such as work rates and forces.

§3 Matematik pengguna / Consumer mathematics
Murid mengira diskaun dan harga jualan, cukai jualan, faedah mudah I = Prt, komisen, peratus perubahan dan pampasan insurans selepas deduktibel, menggunakan ringgit (RM).
Pupils calculate discounts and selling prices, sales tax, simple interest I = Prt, commission, percentage change and insurance compensation after a deductible, using ringgit (RM).

§4 Laju, jarak dan masa / Speed, distance and time
Murid mengira laju purata, jarak dan masa, termasuk masa dalam minit dan laju purata bagi perjalanan dua bahagian. Bagi pecutan seragam, murid mengira pecutan a = (v − u)/t dan jarak yang dilalui sebagai luas di bawah graf laju-masa.
Pupils calculate average speed, distance and time, including time in minutes and the average speed of a two-part journey. For uniform acceleration, pupils calculate acceleration a = (v − u)/t and the distance travelled as the area under a speed–time graph.

This is a synthetic teaching fixture written for the AntiBocor demonstration. It is not an official Malaysian curriculum document."""
_DEFAULT = make_source("synthetic-curriculum-v2", "Synthetic mathematics curriculum (bilingual)", SYNTHETIC_TEXT, "Synthetic, created for this demonstration",
                       "Written for the AntiBocor demonstration; not an official curriculum document")
# Fixture families cite stable section IDs; objective tags filter retrieval.
_TAGS = [("sec-1-linear", "algebra.linear"), ("sec-2-variation", "relations.variation"), ("sec-3-consumer", "consumer.money"), ("sec-4-motion", "measurement.motion"), ("sec-5-notice", None)]
DEFAULT_SOURCE = _DEFAULT.model_copy(update={"chunks": [c.model_copy(update={"id": cid, "objective_id": objective}) for c, (cid, objective) in zip(_DEFAULT.chunks, _TAGS)]})
