"""Render printable candidate papers and separate marking schemes with Typst.

Layout lives in registered template files under templates/. Python passes them
JSON through sys.inputs, so wording is always rendered verbatim. Math comes only
from the trusted expression renderer, is checked against a narrow character
whitelist and is the only value the templates evaluate. Answers and
multiple-choice keys enter only the marking-scheme payload.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

import qrcode
import typst

from antibocor.compiler.blueprints import assign, slot_specs
from antibocor.compiler.service import answer_text, with_unit
from antibocor.domain.models import OPTION_LABELS, Compilation, ExamForm, MultipleChoiceInstance, StructuredInstance

TEMPLATES = Path(__file__).with_name("templates")
FONTS = TEMPLATES / "fonts"
LAYOUTS = {"paper": "paper.typ", "marking-scheme": "marking-scheme.typ"}

_MATH = re.compile(r"[0-9a-z ()+\-/^=]+")


def _qr_rows(value: str) -> list[str]:
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=4, box_size=1)
    qr.add_data(value)
    qr.make(fit=True)
    return ["".join("1" if filled else "0" for filled in row) for row in qr.get_matrix()]


def _math(item) -> str | None:
    if not item.math:
        return None
    if not _MATH.fullmatch(item.math["typst"]):
        raise ValueError("Unexpected characters in rendered math")
    return item.math["typst"]


def _table(item) -> dict | None:
    """The table or chart exactly as rendered on the instance; cell names are internal and stay out of the payload."""
    if not isinstance(item, StructuredInstance) or item.table is None:
        return None
    table = item.table
    texts = lambda t: {"ms": t.ms, "en": t.en}  # noqa: E731
    return {"display": table.display, "label_header": texts(table.label_header), "columns": [texts(c) for c in table.columns], "description": texts(table.description),
            "rows": [{"label": texts(row.label), "cells": [{"value": cell.value} for cell in row.cells]} for row in table.rows]}


def _parts(item, marking: bool) -> list[dict]:
    """The lettered parts. Answers and working enter only the marking-scheme payload."""
    if not isinstance(item, StructuredInstance):
        return []
    parts = []
    for part, step in zip(item.parts, item.working):
        entry = {"letter": part.letter, "prompt": {"ms": part.prompt.ms, "en": part.prompt.en}, "marks": part.marks}
        if marking:
            entry |= {"answer": with_unit(part.answer, part.answer_unit), "working": {"text": step.text, "value": step.value}}
        parts.append(entry)
    return parts


def _payload(compilation: Compilation, form: ExamForm, marking: bool) -> dict:
    batch = next((b for b in compilation.batches if b.id == form.batch_id), None)
    site = next(s for s in compilation.storage_sites if s.id == form.storage_site_id)
    sitting = compilation.blueprint.sitting
    questions = []
    section_by_item = {}
    sections = compilation.blueprint.sections
    if len(sections) > 1:
        ordered = sorted(form.instances, key=lambda item: (item.family_id, item.id))
        assigned = assign(ordered, slot_specs(compilation.blueprint))
        if any(spec is None for spec in assigned):
            raise ValueError("The form does not fill its blueprint sections")
        section_by_item = {item.id: spec.section_id for item, spec in zip(ordered, assigned)}
    section_titles = {section.id: section.title for section in sections}
    previous_section = None
    for number, item in enumerate(form.instances, 1):
        choice = isinstance(item, MultipleChoiceInstance)
        options = [{"label": label, "text": with_unit(value, item.answer_unit)} for label, value in zip(OPTION_LABELS, item.options)] if choice else []
        question = {"number": number, "kind": item.kind, "prompt": {"ms": item.prompt.ms, "en": item.prompt.en}, "math": _math(item), "marks": item.marks, "options": options,
                    "table": _table(item), "parts": _parts(item, marking)}
        section = section_by_item.get(item.id)
        if section and section != previous_section:
            title = section_titles[section]
            question["section"] = {"ms": title.ms, "en": title.en}
            previous_section = section
        if marking:
            question["answer"] = answer_text(item)
            if choice:
                question["key"] = item.key
            if item.working:
                question["working"] = [{"label": {"ms": w.label.ms, "en": w.label.en}, "text": w.text, "value": w.value, "marks": w.marks} for w in item.working]
        questions.append(question)
    return {
        "title": {"ms": compilation.blueprint.title.ms, "en": compilation.blueprint.title.en},
        "kind": "SKEMA PEMARKAHAN / MARKING SCHEME" if marking else "KERTAS SOALAN / QUESTION PAPER",
        "paper_code": sitting.paper_code,
        "form_id": form.id,
        "held_for": f"{batch.name} · {', '.join(c.name for c in batch.centres)}" if batch else "Reserve / Simpanan",
        "held_at": site.name,
        "date": sitting.starts_at.strftime("%d %b %Y, %H:%M") + "–" + sitting.ends_at.strftime("%H:%M"),
        "total_marks": form.total_marks,
        "qr": _qr_rows(form.id),
        "questions": questions,
    }


def render_pdf(compilation: Compilation, form_id: str, marking: bool = False) -> bytes:
    form = next((f for f in compilation.forms if f.id == form_id), None)
    if form is None:
        raise ValueError("Unknown form ID")
    layout = LAYOUTS["marking-scheme" if marking else "paper"]
    pdf, warnings = typst.compile_with_warnings(
        str(TEMPLATES / layout),
        root=str(TEMPLATES),
        font_paths=[str(FONTS)],
        ignore_system_fonts=True,
        sys_inputs={"data": json.dumps(_payload(compilation, form, marking), ensure_ascii=False)},
        timestamp=0,
    )
    if warnings:
        # Unverified typesetting (missing glyphs, fallback fonts) is never published.
        raise RuntimeError("Typst warnings: " + "; ".join(w.message for w in warnings))
    return pdf
