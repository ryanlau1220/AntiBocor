"""Render the target-aware question sentence from a quantity label and unit, and the sentences that state a value.

The Studio model writes structure, labels and context; code writes the
question so it always asks for the target, in words, in both languages.
"""
from __future__ import annotations

from antibocor.compiler.service import with_unit
from antibocor.domain.expressions import PLACEHOLDER
from antibocor.domain.models import Label
from antibocor.domain.semantics import sentences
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


def statement(label: Label, name: str, unit: str | None, lang: str) -> str:
    """The sentence stating the value ``{name}`` of ``label`` in ``lang``, its unit printed as on the paper (a unit without a symbol in words)."""
    value = "{" + name + "}"
    if unit:
        symbol = UNITS[unit].symbol
        value = with_unit(value, symbol) if symbol else f"{value} {UNITS[unit].words[lang][0]}"
    if lang == "ms":
        return f"{label.ms[:1].upper()}{label.ms[1:]} ialah {value}."
    return f"The {label.en} is {value}."


def drop_statements(context: str, name: str) -> str | None:
    """``context`` without the sentences whose only placeholder is ``{name}``; None when ``{name}`` shares a sentence with another value."""
    if "{" + name + "}" not in context:
        return context
    kept = []
    for sentence in sentences(context):
        placeholders = set(PLACEHOLDER.findall(sentence))
        if name not in placeholders:
            kept.append(sentence)
        elif placeholders != {name}:
            return None
    return " ".join(kept)
