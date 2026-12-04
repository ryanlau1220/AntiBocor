"""Proposals in the typed expression language, the normalisers that repair recurring slips, and ``assess``, which builds a family and runs every gate.

A proposal is what the guided registry (``patterns``) builds: sampled answer or
givens, computed values, the relation, marking steps and, for multiple choice,
distractors with their rationales. ``assess`` normalises recurring slips, builds
the family and runs the deterministic gates. Nothing here calls a model.
"""
from __future__ import annotations

from math import prod
import re
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict, Field, ValidationError
import sympy as sp

from antibocor.compiler.service import family_report
from antibocor.domain.expressions import ExpressionError, Var, names, parse_expression, parse_relation, to_sympy
from antibocor.domain.models import MAX_COMBINATIONS, Label, Objective, QuestionFamily, parse_family
from antibocor.domain.units import UnitId
from antibocor.studio.gates import MIN_VALID, Validation, citations, failed, validate
from antibocor.studio.realize import drop_statements, realize, statement
from antibocor.studio.retrieval import RetrievedChunk
from antibocor.studio.sources import Source

EXPRESSION = r"^[a-z0-9_ ()+*/^-]{1,80}$"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Value(StrictModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,11}$")
    min: int = Field(ge=0, le=100000)
    max: int = Field(ge=0, le=100000)
    step: int = Field(default=1, ge=1, le=10000)
    unit: UnitId | None = None
    label_ms: str = Field(min_length=1, max_length=60)
    label_en: str = Field(min_length=1, max_length=60)


class Answer(Value):
    name: str = Field(pattern=r"^[a-z]$")


class Computed(StrictModel):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,11}$")
    expression: str = Field(pattern=EXPRESSION)
    unit: UnitId | None = None
    label_ms: str = Field(min_length=1, max_length=60)
    label_en: str = Field(min_length=1, max_length=60)
    shown: bool


class StepDraft(StrictModel):
    expression: str = Field(pattern=EXPRESSION)
    marks: int = Field(ge=1, le=20)
    label_ms: str = Field(min_length=1, max_length=60)
    label_en: str = Field(min_length=1, max_length=60)


class DistractorDraft(StrictModel):
    expression: str = Field(pattern=EXPRESSION)
    why_ms: str = Field(min_length=3, max_length=120)
    why_en: str = Field(min_length=3, max_length=120)


class NumericProposal(StrictModel):
    """Exactly what the model may write for a numeric question, in the order it should think.

    The answer comes first and is always sampled, which makes every family
    answer-first by construction. The model writes the situation (context),
    labels and marking steps; code writes the question. IDs, status and
    versions come from code.
    """
    answer: Answer
    givens: list[Value] = Field(min_length=1, max_length=4)
    computed: list[Computed] = Field(min_length=1, max_length=3)
    relation: str = Field(pattern=r"^[a-z0-9_ ()+*/^=-]{3,80}$")
    show_relation: bool
    context_ms: str = Field(min_length=10, max_length=300)
    context_en: str = Field(min_length=10, max_length=300)
    steps: list[StepDraft] = Field(min_length=1, max_length=3)
    source_chunk_ids: list[str] = Field(min_length=1, max_length=2)


class ChoiceProposal(NumericProposal):
    """A multiple-choice proposal: the numeric fields plus three distractors, each with the error it models."""
    distractors: list[DistractorDraft] = Field(min_length=3, max_length=3)


def _quantities(proposal: NumericProposal) -> list[dict]:
    quantities = [{"name": proposal.answer.name, "role": "target", "unit": proposal.answer.unit,
                   "label": {"ms": proposal.answer.label_ms, "en": proposal.answer.label_en}}]
    for given in proposal.givens:
        quantities.append({"name": given.name, "role": "given", "unit": given.unit, "label": {"ms": given.label_ms, "en": given.label_en}})
    for computed in proposal.computed:
        quantities.append({"name": computed.name, "role": "intermediate", "unit": computed.unit, "label": {"ms": computed.label_ms, "en": computed.label_en}})
    return quantities


def _stem(proposal: NumericProposal) -> dict:
    label = Label(ms=proposal.answer.label_ms, en=proposal.answer.label_en)
    return {"ms": f"{proposal.context_ms} {realize(label, proposal.answer.unit, 'ms')}",
            "en": f"{proposal.context_en} {realize(label, proposal.answer.unit, 'en')}"}


def _content(proposal: NumericProposal, computed_answer: str | None = None) -> dict:
    """The family fields the proposal decides; ``computed_answer`` makes the answer a computed value of the givens instead of a sampled one."""
    sampled = proposal.givens if computed_answer else [proposal.answer, *proposal.givens]
    derived = [{"name": c.name, "expression": c.expression} for c in proposal.computed]
    quantities = _quantities(proposal)
    relation = proposal.relation
    if computed_answer:
        derived.append({"name": proposal.answer.name, "expression": computed_answer})
        quantities = [*quantities[1:], quantities[0]]
        relation = f"{proposal.answer.name} = {computed_answer}"
    data = {"kind": "numeric", "stem": _stem(proposal),
            "parameters": [{"name": v.name, "min": v.min, "max": v.max, "step": v.step} for v in sampled],
            "derived": derived, "quantities": quantities,
            "unknown": proposal.answer.name, "relation": relation, "show_relation": proposal.show_relation,
            "steps": [{"expression": s.expression, "marks": s.marks, "label": {"ms": s.label_ms, "en": s.label_en}} for s in proposal.steps]}
    if isinstance(proposal, ChoiceProposal):
        data["kind"] = "multiple_choice"
        data["distractors"] = [{"expression": d.expression, "rationale": {"ms": d.why_ms, "en": d.why_en}} for d in proposal.distractors]
    return data


def _family(proposal: NumericProposal, objective: Objective, family_id: str, source: Source, retrieved: Sequence[RetrievedChunk], marks: int,
            computed_answer: str | None = None) -> QuestionFamily:
    pages = {c.chunk_id: c.page for c in retrieved}
    return parse_family({
        "family_id": family_id, "version": 1, "objective_id": objective.id, "marks": marks, **_content(proposal, computed_answer),
        "source_refs": [{"document_version_id": source.id, "page": pages.get(cid), "chunk_id": cid} for cid in proposal.source_chunk_ids],
        "approval_status": "draft",
    })


def _for_model(message: str) -> str:
    """Phrase family-language errors in the vocabulary of the proposal schema."""
    message = message.replace("must be listed in parameters (sampled answer) or derived (computed answer)", "must be the answer")
    message = message.replace("undefined values", "names that are not declared in answer, givens or computed")
    message = message.replace("Parameter and derived names must be unique", "Each name must be used once across answer, givens and computed")
    absent = re.match(r"The relation must contain the unknown (\w)", message)
    if absent:
        return f"The relation does not contain the answer {absent.group(1)}. Copy the computed value whose expression uses {absent.group(1)}, as '<name> = <its expression>'."
    hidden = re.match(r"The candidate cannot see ([a-z0-9_, ]+); show it in the stem or display the relation", message)
    if hidden:
        missing = [name.strip() for name in hidden.group(1).split(",")]
        return f"The stems never state {', '.join(missing)}. Add " + " and ".join("{" + name + "}" for name in missing) + " to both stems where the question gives that value."
    leaked = re.match(r"The stem must not reveal the unknown (\w)", message)
    if leaked:
        return (f"The context contains {{{leaked.group(1)}}}, which is the answer. Do not state it; code writes the question. "
                "Keep {placeholders} only for shown givens and computed values.")
    return message


def _shape(proposal: NumericProposal, marks: int) -> QuestionFamily:
    return parse_family({"family_id": "probe", "objective_id": "probe", "marks": marks, **_content(proposal),
                         "source_refs": [{"document_version_id": "probe", "chunk_id": "probe"}]})


def derive(proposal: NumericProposal, marks: int) -> tuple[NumericProposal, str] | None:
    """Make one sampled given a computed value when the relation fixes it.

    Models often sample a shown value that the relation determines. If SymPy
    can isolate that given as a rational expression of the answer and the
    other givens, code computes it instead. The question, relation and wording
    are unchanged, and the result is validated like any other family.
    """
    try:
        relation = parse_relation(proposal.relation)
        symbols = {name: sp.Symbol(name, positive=True) for name in [proposal.answer.name, *(g.name for g in proposal.givens), *(c.name for c in proposal.computed)]}
        values = dict(symbols)
        for item in proposal.computed:
            values[item.name] = to_sympy(parse_expression(item.expression), values)
        equation = sp.Eq(to_sympy(relation.left, values), to_sympy(relation.right, values))
    except (ExpressionError, KeyError):
        return None
    best = None
    for given in proposal.givens:
        if given.name not in names(relation) or len(proposal.givens) < 2:
            continue
        solutions = sp.solve(equation, symbols[given.name])
        if len(solutions) != 1:
            continue
        text = sp.sstr(sp.factor(solutions[0])).replace("**", "^")
        if not re.fullmatch(EXPRESSION, text):
            continue
        candidate = proposal.model_copy(update={"givens": [g for g in proposal.givens if g.name != given.name],
                                                "computed": [Computed(name=given.name, expression=text, unit=given.unit, label_ms=given.label_ms, label_en=given.label_en, shown=True),
                                                             *proposal.computed]})
        try:
            report = family_report(_shape(candidate, marks))
        except (ValidationError, ExpressionError):
            continue
        if report["valid"] >= MIN_VALID and (best is None or report["valid"] > best[2]):
            best = (candidate, f"Code computes {given.name} = {text} from the relation instead of sampling it.", report["valid"])
    return (best[0], best[1]) if best else None


def forward(proposal: NumericProposal) -> tuple[NumericProposal, str, str] | None:
    """The answer computed under another name: the proposal without that value, its expression and its name.

    Models often write the question forward: cost c is the answer, but they
    add computed t = a*r with the relation t = a*r and leave c unused. When
    the answer's letter appears in no relation or expression, the relation's
    left side is a computed value that nothing else uses and the context does
    not show it, that value is the answer, computed from the givens.
    """
    try:
        relation = parse_relation(proposal.relation)
        used = [names(parse_expression(c.expression)) for c in proposal.computed]
    except ExpressionError:
        return None
    answer = proposal.answer.name
    if answer in names(relation) or any(answer in u for u in used) or not isinstance(relation.left, Var):
        return None
    name = relation.left.name
    computed = next((c for c in proposal.computed if c.name == name), None)
    if (computed is None or any(name in u for u in used) or "{" + name + "}" in proposal.context_en + proposal.context_ms
            or any(name in names(parse_expression(s.expression)) for s in proposal.steps)):
        return None
    rest = [c for c in proposal.computed if c.name != name]
    return proposal.model_copy(update={"computed": rest}), computed.expression, name


def _used(proposal: NumericProposal) -> set[str] | None:
    """Every name the relation, the computed expressions and the steps use; None when one does not parse."""
    try:
        used = names(parse_relation(proposal.relation))
        for expression in [*(c.expression for c in proposal.computed), *(s.expression for s in proposal.steps)]:
            used |= names(parse_expression(expression))
    except ExpressionError:
        return None
    return used


def orient(proposal: NumericProposal) -> tuple[NumericProposal, list[str]]:
    """Write a relation whose right side is a lone name (``p / h = t``) as ``t = p / h``, so forward() can read it."""
    try:
        relation = parse_relation(proposal.relation)
    except ExpressionError:
        return proposal, []
    if not isinstance(relation.right, Var) or isinstance(relation.left, Var):
        return proposal, []
    left, right = (side.strip() for side in proposal.relation.split("=", 1))
    proposal = proposal.model_copy(update={"relation": f"{right} = {left}"})
    return proposal, [f"Code wrote the relation as {proposal.relation}."]


def unstate_twin(proposal: NumericProposal) -> tuple[NumericProposal, list[str]]:
    """Stop stating the answer restated under another name, so forward() makes that value the computed answer.

    Models often name the answer twice: answer c 'total commission' unused,
    computed k 'total commission' = s*r/100, and a context that states {k}.
    When the answer's letter is used nowhere and exactly one computed value
    carries the answer's label, the sentences that state that value alone are
    removed in both languages.
    """
    used = _used(proposal)
    answer = proposal.answer
    twins = [c for c in proposal.computed if c.label_en.casefold() == answer.label_en.casefold()]
    if used is None or answer.name in used or len(twins) != 1:
        return proposal, []
    name = twins[0].name
    token = "{" + name + "}"
    if token not in proposal.context_ms + proposal.context_en:
        return proposal, []
    dropped_ms, dropped_en = drop_statements(proposal.context_ms, name), drop_statements(proposal.context_en, name)
    if dropped_ms is None or dropped_en is None:
        return proposal, []
    proposal = proposal.model_copy(update={"context_ms": dropped_ms, "context_en": dropped_en})
    return proposal, [f"Code removed the sentence that stated {name}, the answer {answer.name} under another name."]


def relate_answer(proposal: NumericProposal) -> tuple[NumericProposal, list[str]]:
    """Set a relation that lacks the answer to the one computed value whose expression uses it, the prompt's own rule."""
    answer = proposal.answer.name
    try:
        relation = parse_relation(proposal.relation)
        users = [c for c in proposal.computed if answer in names(parse_expression(c.expression))]
    except ExpressionError:
        return proposal, []
    if answer in names(relation) or len(users) != 1 or forward(proposal) is not None:
        return proposal, []
    proposal = proposal.model_copy(update={"relation": f"{users[0].name} = {users[0].expression}"})
    return proposal, [f"Code set the relation to the computed value that uses the answer {answer}: {proposal.relation}."]


def state_shown(proposal: NumericProposal) -> tuple[NumericProposal, list[str]]:
    """State every given, and every computed value declared shown, that a context never places.

    The value forward() would make the answer is left alone: stating it would reveal the answer.
    """
    turned = forward(proposal)
    answer_twin = turned[2] if turned else None
    contexts = {"ms": proposal.context_ms, "en": proposal.context_en}
    notes = []
    for value in [*proposal.givens, *(c for c in proposal.computed if c.shown)]:
        token = "{" + value.name + "}"
        missing = [lang for lang, context in contexts.items() if token not in context]
        if value.name == answer_twin or not missing:
            continue
        label = Label(ms=value.label_ms, en=value.label_en)
        for lang in missing:
            contexts[lang] = f"{contexts[lang]} {statement(label, value.name, value.unit, lang)}"
        notes.append(f"Code stated {value.name} in the context; the model declared it shown but never placed it.")
    if not notes:
        return proposal, []
    return proposal.model_copy(update={"context_ms": contexts["ms"], "context_en": contexts["en"]}), notes


RANGE_VALUES = 50  # what the prompt asks for; the family language allows 200 per range and 20,000 combinations


def _coarser(value: Value, count: int) -> Value | None:
    """``value`` with the smallest 1-2-5 step that leaves at most ``count`` values, its bounds on that step; None if none fits."""
    for step in (n * 10**k for k in range(4) for n in (1, 2, 5)):
        if step < value.step:
            continue
        low, high = -(-value.min // step) * step, value.max // step * step
        if low <= high and len(range(low, high + 1, step)) <= count:
            return value.model_copy(update={"min": low, "max": high, "step": step})
    return None


def bound(proposal: NumericProposal) -> tuple[NumericProposal, list[str]]:
    """Coarsen sampled ranges that exceed the family language's limits, keeping their bounds.

    Models often sample prices or distances as every whole number from 100 to
    5000. Code gives such a range a 1-2-5 step with at most RANGE_VALUES values
    and, while all ranges together exceed MAX_COMBINATIONS, halves the count of
    the widest. Ranges within the limits are left alone.
    """
    values = {v.name: v for v in [proposal.answer, *proposal.givens]}
    count = lambda v: len(range(v.min, v.max + 1, v.step)) if v.min <= v.max else 0  # noqa: E731
    changed = []
    for name, value in values.items():
        if count(value) > 200 and (coarse := _coarser(value, RANGE_VALUES)):
            values[name] = coarse
            changed.append(name)
    while prod(max(count(v), 1) for v in values.values()) > MAX_COMBINATIONS:
        name = max(values, key=lambda n: count(values[n]))
        coarse = _coarser(values[name], max(count(values[name]) // 2, 1))
        if coarse is None or count(coarse) >= count(values[name]):
            break
        values[name] = coarse
        changed.append(name)
    if not changed:
        return proposal, []
    proposal = proposal.model_copy(update={"answer": values[proposal.answer.name], "givens": [values[g.name] for g in proposal.givens]})
    ranges = ", ".join(f"{n} {values[n].min} to {values[n].max} in steps of {values[n].step}" for n in dict.fromkeys(changed))
    return proposal, [f"Code coarsened the sampled ranges to stay within the limits: {ranges}."]


def assess(proposal: NumericProposal, *, objective: Objective, family_id: str, source: Source, retrieved: Sequence[RetrievedChunk],
           existing: Sequence[QuestionFamily], marks: int) -> tuple[QuestionFamily | None, Validation, list[str]]:
    """Normalise recurring slips, build the family and run every gate.

    Returns the family (None when it cannot be built), its validation and one
    note per normalisation, so the examiner sees what code changed.
    """
    ids = [c.chunk_id for c in retrieved]
    notes = []
    proposal, note = orient(proposal)
    notes += note
    answer = proposal.answer.name
    token = "{" + answer + "}"
    if token in proposal.context_ms or token in proposal.context_en:
        dropped_ms, dropped_en = drop_statements(proposal.context_ms, answer), drop_statements(proposal.context_en, answer)
        if dropped_ms is not None and dropped_en is not None:
            # A sentence that only states the answer would print its value; the question already asks for it.
            proposal = proposal.model_copy(update={"context_ms": dropped_ms, "context_en": dropped_en})
            notes.append(f"Code removed the sentence that stated the answer {answer}.")
        else:
            # Referring to the unknown by its letter ("find the value of m") reveals
            # nothing; a placeholder would print its value. Normalise, and say so.
            proposal = proposal.model_copy(update={"context_ms": proposal.context_ms.replace(token, answer), "context_en": proposal.context_en.replace(token, answer)})
            notes.append(f"Code wrote the answer as the symbol {answer} instead of a value placeholder.")
    restated = [c for c in proposal.computed if c.name == proposal.answer.name]
    if restated:
        # The answer written again as a computed value (t = d/v) duplicates its name. The answer is
        # sampled, so code drops the copy and derive() computes one given from the relation instead.
        proposal = proposal.model_copy(update={"computed": [c for c in proposal.computed if c.name != proposal.answer.name]})
        notes.append(f"Code removed a computed value that repeated the answer {proposal.answer.name}.")
    total = sum(s.marks for s in proposal.steps)
    if total != marks and len(proposal.steps) <= marks:
        # A wrong mark total is the most frequent slip; one mark per step and the rest on the last keeps the model's steps.
        steps = [s.model_copy(update={"marks": 1}) for s in proposal.steps[:-1]]
        steps.append(proposal.steps[-1].model_copy(update={"marks": marks - len(steps)}))
        proposal = proposal.model_copy(update={"steps": steps})
        notes.append(f"Code set the step marks to {', '.join(str(s.marks) for s in steps)} so they sum to {marks}; the model's marks summed to {total}.")
    for normalise in (unstate_twin, relate_answer, state_shown):
        proposal, note = normalise(proposal)
        notes += note
    proposal, bounded = bound(proposal)
    notes += bounded
    computed_answer = None
    turned = forward(proposal)
    if turned:
        proposal, computed_answer, name = turned
        notes.append(f"Code made the answer {proposal.answer.name} the value the model computed as {name} = {computed_answer}.")
    messages: list[str] = []
    try:
        family = _family(proposal, objective, family_id, source, retrieved, marks, computed_answer)
        report = family_report(family)
    except (ValidationError, ExpressionError) as exc:
        details = exc.errors() if isinstance(exc, ValidationError) else [{"msg": str(exc)}]
        messages = [str(d.get("msg", d)).removeprefix("Value error, ") for d in details][:4]
        family = report = None
    if (report is None or report["valid"] < MIN_VALID) and computed_answer is None:
        repaired = derive(proposal, marks)
        if repaired:
            proposal, note = repaired
            notes.append(note)
            family = _family(proposal, objective, family_id, source, retrieved, marks)
    if family is None:
        return None, failed("language", [_for_model(m) for m in messages], also=[citations(proposal.source_chunk_ids, ids)]), notes
    return family, validate(family, retrieved_ids=ids, existing=existing), notes
