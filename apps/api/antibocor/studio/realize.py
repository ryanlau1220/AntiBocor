"""Render the target-aware question sentence from a quantity label and unit.

The Studio model writes structure, labels and context; code writes the
question so it always asks for the target, in words, in both languages.
"""
from __future__ import annotations

from antibocor.domain.models import Label
from antibocor.domain.units import UNITS


def realize(label: Label, unit: str | None, lang: str) -> str:
    """The question sentence asking for ``label`` in ``lang`` ('ms' or 'en')."""
    if lang == "ms":
        sentence = f"Hitung {label.ms}"
        if unit:
            sentence += f", dalam {UNITS[unit].words['ms'][0]}"
    else:
        sentence = f"Calculate the {label.en}"
        if unit:
            sentence += f", in {UNITS[unit].words['en'][0]}"
    return sentence + "."
