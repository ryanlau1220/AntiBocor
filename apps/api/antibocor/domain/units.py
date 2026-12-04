"""A small unit registry and dimensional analysis over the typed expression language.

Dimensions are tuples of ``Fraction`` exponents over four base dimensions
(currency, length, time, mass). A unit prints an answer with its symbol and
carries the words that name it in a 'dalam <unit>' / 'in <unit>' phrase, so the
semantic checker can read back the unit a question asks for. A ``WILDCARD``
dimension stands for a role 'constant' quantity with no unit: it absorbs any
dimension so the equation it appears in passes.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import re
from typing import Literal

from antibocor.domain.expressions import Bin, Expr, Neg, Num, Var

Dimension = tuple[Fraction, Fraction, Fraction, Fraction]  # currency, length, time, mass
DIMENSIONLESS: Dimension = (Fraction(0), Fraction(0), Fraction(0), Fraction(0))


class _Wildcard:
    def __repr__(self) -> str:
        return "WILDCARD"


WILDCARD = _Wildcard()


class DimensionError(ValueError):
    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


def _dim(currency: int = 0, length: int = 0, time: int = 0, mass: int = 0) -> Dimension:
    return (Fraction(currency), Fraction(length), Fraction(time), Fraction(mass))


@dataclass(frozen=True)
class Unit:
    id: str
    symbol: str | None  # printed answer unit; None means the answer prints no unit
    dimension: Dimension
    words: dict[str, list[str]]  # names after 'dalam'/'in', in Bahasa Melayu ('ms') and English ('en')


_UNITS: list[Unit] = [
    Unit("RM", "RM", _dim(currency=1), {"ms": ["RM", "ringgit"], "en": ["RM", "ringgit"]}),
    Unit("sen", "sen", _dim(currency=1), {"ms": ["sen"], "en": ["sen"]}),
    Unit("percent", "%", DIMENSIONLESS, {"ms": ["peratus", "%"], "en": ["percent", "%"]}),
    Unit("mm", "mm", _dim(length=1), {"ms": ["mm"], "en": ["mm"]}),
    Unit("cm", "cm", _dim(length=1), {"ms": ["cm"], "en": ["cm"]}),
    Unit("m", "m", _dim(length=1), {"ms": ["m"], "en": ["m"]}),
    Unit("km", "km", _dim(length=1), {"ms": ["km"], "en": ["km"]}),
    Unit("s", "s", _dim(time=1), {"ms": ["saat", "s"], "en": ["seconds", "s"]}),
    Unit("min", "min", _dim(time=1), {"ms": ["minit", "min"], "en": ["minutes", "min"]}),
    Unit("h", "h", _dim(time=1), {"ms": ["jam", "h"], "en": ["hours", "h"]}),
    Unit("year", None, _dim(time=1), {"ms": ["tahun"], "en": ["years"]}),
    Unit("g", "g", _dim(mass=1), {"ms": ["g"], "en": ["g"]}),
    Unit("kg", "kg", _dim(mass=1), {"ms": ["kg"], "en": ["kg"]}),
    Unit("N", "N", _dim(length=1, time=-2, mass=1), {"ms": ["N"], "en": ["N"]}),
    Unit("km/h", "km/h", _dim(length=1, time=-1), {"ms": ["km/j", "km/h"], "en": ["km/h"]}),
    Unit("m/s", "m/s", _dim(length=1, time=-1), {"ms": ["m/s"], "en": ["m/s"]}),
    Unit("m/s2", "m/s\u00b2", _dim(length=1, time=-2), {"ms": ["m/s\u00b2", "m/s2"], "en": ["m/s\u00b2", "m/s2"]}),
    Unit("cm2", "cm\u00b2", _dim(length=2), {"ms": ["cm\u00b2", "cm2"], "en": ["cm\u00b2", "cm2"]}),
    Unit("m2", "m\u00b2", _dim(length=2), {"ms": ["m\u00b2", "m2"], "en": ["m\u00b2", "m2"]}),
    Unit("cm3", "cm\u00b3", _dim(length=3), {"ms": ["cm\u00b3", "cm3"], "en": ["cm\u00b3", "cm3"]}),
]

UNITS: dict[str, Unit] = {unit.id: unit for unit in _UNITS}

UnitId = Literal[
    "RM", "sen", "percent", "mm", "cm", "m", "km", "s", "min", "h", "year",
    "g", "kg", "N", "km/h", "m/s", "m/s2", "cm2", "m2", "cm3",
]

# Casefolded word -> unit id, longest word first so 'km/j' wins over 'km' and 'm/s' over 'm'.
_WORD_TO_UNIT: dict[str, list[tuple[str, str]]] = {"ms": [], "en": []}
for _unit in _UNITS:
    for _lang in ("ms", "en"):
        for _word in _unit.words[_lang]:
            _WORD_TO_UNIT[_lang].append((_word.casefold(), _unit.id))
for _lang in ("ms", "en"):
    _WORD_TO_UNIT[_lang].sort(key=lambda pair: len(pair[0]), reverse=True)

_ASKED = {"ms": re.compile(r"\bdalam\s+(\S+)"), "en": re.compile(r"\bin\s+(\S+)")}


def dimension(node: Expr, dims: dict[str, Dimension | _Wildcard]) -> Dimension | _Wildcard:
    """Dimension of an expression. ``dims`` maps every name to its dimension or WILDCARD.

    A bare number is dimensionless but adopts the other operand's dimension
    under + and -. Multiplication and division add and subtract exponents; a
    power multiplies them by its whole exponent. A WILDCARD operand makes the
    enclosing term a WILDCARD. Adding or subtracting two different concrete
    dimensions raises ``DimensionError``.
    """
    if isinstance(node, Num):
        return DIMENSIONLESS
    if isinstance(node, Var):
        return dims.get(node.name, DIMENSIONLESS)
    if isinstance(node, Neg):
        return dimension(node.operand, dims)
    if isinstance(node, Bin):
        if node.op in ("+", "-"):
            left = dimension(node.left, dims)
            right = dimension(node.right, dims)
            if isinstance(node.left, Num):
                left = right
            if isinstance(node.right, Num):
                right = left
            if left is WILDCARD:
                return right
            if right is WILDCARD:
                return left
            if left != right:
                raise DimensionError(f"cannot add or subtract {left} and {right}")
            return left
        left = dimension(node.left, dims)
        right = dimension(node.right, dims)
        if node.op == "*":
            if left is WILDCARD or right is WILDCARD:
                return WILDCARD
            return tuple(a + b for a, b in zip(left, right))  # type: ignore[return-value]
        if node.op == "/":
            if left is WILDCARD or right is WILDCARD:
                return WILDCARD
            return tuple(a - b for a, b in zip(left, right))  # type: ignore[return-value]
        # power: the parser guarantees the exponent is a small whole Num.
        if left is WILDCARD:
            return WILDCARD
        exponent = node.right.value if isinstance(node.right, Num) else 0
        return tuple(a * exponent for a in left)  # type: ignore[return-value]
    raise DimensionError("unsupported expression node")


def compatible(left: Dimension | _Wildcard, right: Dimension | _Wildcard) -> bool:
    return left is WILDCARD or right is WILDCARD or left == right


def asked_units(sentence: str, lang: str) -> set[str]:
    """Unit ids named after 'dalam' (ms) or 'in' (en) in the sentence."""
    found: set[str] = set()
    for token in _ASKED[lang].findall(sentence):
        word = token.casefold().strip(".,;:?!")
        for candidate, unit_id in _WORD_TO_UNIT[lang]:
            if word == candidate:
                found.add(unit_id)
                break
    return found
