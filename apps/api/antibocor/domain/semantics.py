"""Pure semantic checks over a question family: does it ask for its target, in both languages?

No Studio or model imports. The checker reads the two stems and the family's
quantities and reports deterministic ``checks`` (blocking) and ``flags``
(examiner review). A check verifies that each stem's final sentence asks for
the target quantity (and only it), that the target letter and placeholder do
not leak, that the relation and every derived expression are dimensionally
consistent and ask for the target's unit, and that the two stems are
consistent with each other.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re

from antibocor.domain.expressions import PLACEHOLDER, names, parse_expression, parse_relation
from antibocor.domain.models import QuestionFamily
from antibocor.domain.units import DIMENSIONLESS, UNITS, WILDCARD, DimensionError, asked_units, compatible, dimension

_SENTENCE = re.compile(r"(?<=[.?!])\s+")
_WORD = re.compile(r"[a-z0-9]+")

INSTRUCTION_WORDS = {
    "ms": {"hitung", "cari", "selesaikan", "tentukan", "berapakah", "berapa", "nyatakan"},
    "en": {"calculate", "find", "solve", "determine", "how", "what", "state"},
}
_STOPWORDS = {
    "ms": {"dalam", "yang", "itu", "dan", "bagi", "oleh", "pada", "untuk", "ialah", "adalah", "dengan", "kepada", "sebuah", "seorang", "ini", "atau"},
    "en": {"the", "an", "of", "in", "to", "for", "by", "is", "are", "and", "that", "this", "its", "his", "her", "with", "when", "as", "on", "at", "from"},
}


@dataclass
class SemanticReport:
    checks: list[tuple[str, bool, str]] = field(default_factory=list)
    flags: list[tuple[str, str]] = field(default_factory=list)


def _sentences(stem: str) -> list[str]:
    return [s for s in _SENTENCE.split(stem.strip()) if s]


def _tokens(text: str) -> set[str]:
    return set(_WORD.findall(text.casefold()))


def _content(label: str, lang: str) -> set[str]:
    """Content words of a label: tokens of length >= 2, minus the per-language stopwords."""
    return {token for token in _WORD.findall(label.casefold()) if len(token) > 1 and token not in _STOPWORDS[lang]}


def _instruction_word(sentence: str, lang: str) -> bool:
    return bool(_tokens(sentence) & INSTRUCTION_WORDS[lang])


def _check_target(family: QuestionFamily) -> tuple[bool, str]:
    target = family.target
    single_letter = len(target.name) == 1
    for lang in ("ms", "en"):
        stem = getattr(family.stem, lang)
        sentences = _sentences(stem)
        if not sentences:
            return False, "The question has no sentence to ask for the target."
        final = sentences[-1]
        if any(_instruction_word(s, lang) for s in sentences[:-1]):
            return False, "An earlier sentence already asks a question; let the final sentence ask for the target."
        if not _instruction_word(final, lang):
            return False, "The final sentence does not ask for anything; begin it with an instruction such as Hitung / Calculate."
        label_words = _content(target.label.en if lang == "en" else target.label.ms, lang)
        final_tokens = _tokens(final)
        instruction_special = family.show_relation and single_letter and (bool(final_tokens & INSTRUCTION_WORDS[lang]) or target.name in final_tokens)
        if label_words <= final_tokens or instruction_special:
            continue
        for quantity in family.quantities:
            if quantity.name in family.shown_names():
                shown_words = _content(quantity.label.en if lang == "en" else quantity.label.ms, lang)
                if shown_words and shown_words <= final_tokens:
                    return False, f"asks for {quantity.label.en} (shown as {quantity.name})"
        return False, f"The final question does not name the target {target.label.en}."
    return True, f"Both stems ask for {family.target.label.en}"


def _check_leakage(family: QuestionFamily) -> tuple[bool, str]:
    target = family.target
    token = "{" + target.name + "}"
    for lang in ("ms", "en"):
        if token in getattr(family.stem, lang):
            return False, f"The target placeholder {token} appears in the {lang} stem; ask for the target in words."
    if not family.show_relation:
        # Malay never uses a lone letter as an article, so a standalone letter there is always a symbol.
        # A letter touching a word character or '/' (as in "m/s") is part of a unit or word, not the symbol.
        letter = re.compile(rf"(?<![\w/]){re.escape(target.name)}(?![\w/])")
        sentences = _sentences(family.stem.ms)
        final = sentences[-1].casefold() if sentences else ""
        before = " ".join(sentences[:-1]).casefold()
        if letter.search(before) and not letter.search(final):
            return False, f"The target symbol {target.name} appears before the question; it should only be asked for at the end."
    return True, "The target symbol and placeholder appear only where the question asks for the target"


def _check_units(family: QuestionFamily) -> tuple[bool, str]:
    dims = {}
    for quantity in family.quantities:
        if quantity.role == "constant" and quantity.unit is None:
            dims[quantity.name] = WILDCARD
        elif quantity.unit is None:
            dims[quantity.name] = DIMENSIONLESS
        else:
            dims[quantity.name] = UNITS[quantity.unit].dimension
    try:
        for derived in family.derived:
            got = dimension(parse_expression(derived.expression), dims)
            if not compatible(got, dims[derived.name]):
                return False, f"The expression for {derived.name} is not dimensionally consistent with its unit."
        relation = parse_relation(family.relation)
        if not compatible(dimension(relation.left, dims), dimension(relation.right, dims)):
            return False, "The two sides of the relation have different dimensions."
    except DimensionError as exc:
        return False, exc.detail
    target_unit = family.target.unit
    expected = {target_unit} if target_unit else set()
    for lang in ("ms", "en"):
        sentences = _sentences(getattr(family.stem, lang))
        asked = asked_units(sentences[-1], lang) if sentences else set()
        if asked and asked != expected:
            return False, f"The {lang} question asks for {', '.join(sorted(asked))}, not the target unit."
    ms_asked = asked_units(_sentences(family.stem.ms)[-1], "ms") if _sentences(family.stem.ms) else set()
    en_asked = asked_units(_sentences(family.stem.en)[-1], "en") if _sentences(family.stem.en) else set()
    if ms_asked != en_asked:
        return False, "The two stems ask for different units."
    return True, "Every expression is dimensionally consistent and the asked unit matches the target"


def _check_consistency(family: QuestionFamily) -> tuple[bool, str]:
    shown = [q for q in family.quantities if q.name in family.shown_names()]
    for lang in ("ms", "en"):
        labels = [getattr(q.label, lang) for q in shown]
        if len(set(labels)) != len(labels):
            return False, f"Two shown quantities share a {lang} label; give each a distinct name."
    ms_numbers = sorted(re.findall(r"\d+", PLACEHOLDER.sub(" ", family.stem.ms)))
    en_numbers = sorted(re.findall(r"\d+", PLACEHOLDER.sub(" ", family.stem.en)))
    if ms_numbers != en_numbers:
        return False, "The Malay and English stems state different literal numbers."
    return True, "Shown quantities have distinct labels and both stems state the same numbers"


def _flags(family: QuestionFamily) -> list[tuple[str, str]]:
    flags: list[tuple[str, str]] = []
    target = family.target
    for lang in ("ms", "en"):
        sentences = _sentences(getattr(family.stem, lang))
        if not sentences:
            continue
        final_tokens = _tokens(sentences[-1])
        target_words = _content(target.label.en if lang == "en" else target.label.ms, lang)
        for quantity in family.quantities:
            if quantity.name not in family.shown_names():
                continue
            shown_words = _content(quantity.label.en if lang == "en" else quantity.label.ms, lang)
            if shown_words and shown_words <= final_tokens and not (shown_words <= target_words):
                flags.append(("ambiguous_target", f"The question also names {quantity.label.en} (shown as {quantity.name})."))
                break
    for lang in ("ms", "en"):
        stem = getattr(family.stem, lang)
        if re.search(r"(?<!\{)\b\d+\b(?!\})", PLACEHOLDER.sub(" ", stem)) and not family.show_relation:
            flags.append(("literal_numbers", f"The {lang} stem contains a literal number outside a placeholder."))
            break
    return flags


def assess_semantics(family: QuestionFamily) -> SemanticReport:
    report = SemanticReport()
    for name, (passed, detail) in (
        ("target", _check_target(family)),
        ("leakage", _check_leakage(family)),
        ("units", _check_units(family)),
        ("consistency", _check_consistency(family)),
    ):
        report.checks.append((name, passed, detail))
    report.flags = _flags(family)
    return report
