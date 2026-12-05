"""Answer-first instance generation, independent SymPy validation and joint form assembly."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from fractions import Fraction
from hashlib import sha256
from itertools import combinations, product
import json
import random
import re
from uuid import uuid4

import ortools
from ortools.sat.python import cp_model
from rapidfuzz import fuzz
import sympy as sp

from antibocor.compiler.blueprints import BlueprintCheck, BlueprintIssue, arrange, describe, groups, matches, requirements, shortages, slot_specs
from antibocor.compiler.fairness import fairness_report
from antibocor.domain.expressions import PLACEHOLDER, Relation, canonical, evaluate, fill, operations, parse_expression, parse_relation, render, to_sympy
from antibocor.domain.models import (
    OPTION_LABELS, BilingualText, BlueprintContent, Compilation, CompileRequest, ExamForm, MultipleChoiceFamily, MultipleChoiceInstance, NumericInstance,
    Objective, PaperMode, QuestionFamily, QuestionInstance, RenderedCell, RenderedPart, RenderedRow, RenderedTable, SolverSettings, StructuredFamily, StructuredInstance, WorkingStep,
)
from antibocor.domain.units import UNITS

MAX_VALUE = 1_000_000
WHOLE = re.compile(r"[1-9][0-9]*")
SIBLING_STEM_SIMILARITY = 90
# Sharing between two papers costs this weight, scaled above the kind balance,
# times the candidates exposed through both papers; an identical question
# costs ten times a shared family.
FAMILY_SHARE_WEIGHT = 1
INSTANCE_SHARE_WEIGHT = 10
# Per question between the papers with the most and the fewest multiple-choice questions.
KIND_BALANCE_WEIGHT = 1
# The deterministic time limit stops the search, so a stopped search replays
# exactly; the wall clock is only a safety net against a stalled solve.
WALL_CLOCK_LIMIT_SECONDS = 60


class CompilationError(ValueError):
    def __init__(self, code: str, detail: str, shortages: list[dict] | None = None):
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.shortages = shortages or []


def structure(family: QuestionFamily) -> str:
    return canonical(parse_relation(family.relation), family.unknown)


def _stem_shape(family: QuestionFamily) -> str:
    return PLACEHOLDER.sub("#", family.stem.en).casefold()


def siblings(family: QuestionFamily, others: Sequence[QuestionFamily]) -> list[str]:
    """Families that share this family's structure and wording.

    The same relation alone is not compromise: a direct-variation word problem
    and an abstract one compute alike but expose different questions. The same
    relation with near-identical wording is the same question family.
    """
    shape, stem = structure(family), _stem_shape(family)
    return sorted({other.family_id for other in others if other.family_id != family.family_id and structure(other) == shape
                   and fuzz.token_sort_ratio(stem, _stem_shape(other)) >= SIBLING_STEM_SIMILARITY})


def _instance_id(family: QuestionFamily, shape: str, values: dict[str, int]) -> str:
    # Family ID, structure and sampled values define the instance. Wording and
    # version changes must not make an exposed question look new.
    sampled = {p.name: values[p.name] for p in family.parameters}
    payload = json.dumps({"family_id": family.family_id, "structure": shape, "values": sampled}, sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode()).hexdigest()


def _build(family: QuestionFamily, sampled: dict[str, int]) -> QuestionInstance | None:
    values: dict[str, int] = dict(sampled)
    try:
        for item in family.derived:
            result = evaluate(parse_expression(item.expression), values)
            if result.denominator != 1 or not 0 <= result <= MAX_VALUE:
                return None
            values[item.name] = int(result)
    except ZeroDivisionError:
        return None
    answer = values[family.unknown]
    if answer <= 0:
        return None
    choices = None
    if isinstance(family, MultipleChoiceFamily):
        try:
            distractors = [evaluate(parse_expression(d.expression), values) for d in family.distractors]
        except ZeroDivisionError:
            return None
        if any(value.denominator != 1 or not 0 < value <= MAX_VALUE for value in distractors):
            return None
        choices = [answer, *(int(value) for value in distractors)]
        if len(set(choices)) != len(choices):
            return None
    relation = parse_relation(family.relation)
    shown = {k: v for k, v in values.items() if k != family.unknown}
    working = []
    for step in family.steps:
        result = evaluate(parse_expression(step.expression), values)
        if result.denominator != 1 or result <= 0:
            return None
        working.append(WorkingStep(label=step.label, text=render(parse_expression(step.expression), shown, family.unknown, "text"), value=str(int(result)), marks=step.marks))
    prompt = BilingualText(ms=fill(family.stem.ms, shown), en=fill(family.stem.en, shown))
    table = parts = None
    stem = prompt
    if isinstance(family, StructuredFamily):
        built = _structured(family, values, shown)
        if built is None:
            return None
        table, parts, working = built
        stem = BilingualText(ms=_stem_text(prompt.ms, table, parts, "ms"), en=_stem_text(prompt.en, table, parts, "en"))
    math = None
    if family.show_relation:
        text = render(relation, shown, family.unknown, "text")
        math = {"latex": render(relation, shown, family.unknown, "latex"), "typst": render(relation, shown, family.unknown, "typst"), "text": text}
        stem = BilingualText(ms=f"{prompt.ms} {text}", en=f"{prompt.en} {text}")
    shape = canonical(relation, family.unknown)
    fingerprint = _instance_id(family, shape, values)
    fields = dict(id=f"item-{fingerprint[:20]}", family_id=family.family_id, family_version=family.version, objective_id=family.objective_id,
                  structure=shape, relation=family.relation, unknown=family.unknown, values=values, prompt=prompt, stem=stem, math=math,
                  answer=str(answer), answer_unit=family.answer_unit, marks=family.marks, cognitive_level=family.cognitive_level,
                  operations=sum(operations(parse_relation(part.relation)) for part in family.parts) if parts else operations(relation),
                  shown_values=len(family.given_names()), working=working, fingerprint=fingerprint, validation_passed=False)
    if parts:
        item = StructuredInstance(**fields, table=table, parts=parts)
    elif choices is None:
        item = NumericInstance(**fields)
    else:
        # The option order is fixed by the instance itself, so a rebuild prints the same paper.
        order = list(choices)
        random.Random(int(fingerprint[:16], 16)).shuffle(order)
        item = MultipleChoiceInstance(**fields, options=[str(value) for value in order], key=OPTION_LABELS[order.index(answer)])
    if not validate_instance(item):
        return None
    return item.model_copy(update={"validation_passed": True})


def _structured(family: StructuredFamily, values: dict[str, int], shown: dict[str, int]):
    """The rendered table, the parts with their answers, and one marking step per part; None when a part's answer is not a positive whole number."""
    rendered = None
    if family.table:
        table = family.table
        rows = [RenderedRow(label=row.label, cells=[RenderedCell(name=name, value=str(values[name])) for name in row.cells]) for row in table.rows]
        rendered = RenderedTable(display=table.display, label_header=table.label_header, columns=table.columns, rows=rows, description=_describe_table(table, rows))
    parts, working = [], []
    for index, part in enumerate(family.parts):
        value = values[part.unknown]
        if value <= 0:
            return None
        letter = "abcd"[index]
        unit = family.quantity(part.unknown).unit
        parts.append(RenderedPart(letter=letter, prompt=BilingualText(ms=fill(part.prompt.ms, shown), en=fill(part.prompt.en, shown)), marks=part.marks, unknown=part.unknown,
                                  relation=part.relation, answer=str(value), answer_unit=UNITS[unit].symbol if unit else None))
        text = render(parse_expression(part.expression), shown, part.unknown, "text")
        working.append(WorkingStep(label=BilingualText(ms=f"Bahagian ({letter})", en=f"Part ({letter})"), text=text, value=str(value), marks=part.marks))
    return rendered, parts, working


def _describe_table(table, rows: list[RenderedRow]) -> BilingualText:
    """Every value of the table or chart in words, so a reader who cannot see the graphic has the same data."""
    kind = {"table": ("Jadual", "Table"), "bar_chart": ("Carta palang", "Bar chart")}[table.display]
    def line(lang: str) -> str:
        entries = "; ".join(f"{getattr(row.label, lang)}: " + ", ".join(f"{getattr(column, lang)} {cell.value}" for column, cell in zip(table.columns, row.cells)) for row in rows)
        return f"{kind[0 if lang == 'ms' else 1]} ({getattr(table.label_header, lang)}). {entries}."
    return BilingualText(ms=line("ms"), en=line("en"))


def _stem_text(prompt: str, table: RenderedTable | None, parts: list[RenderedPart], language: str) -> str:
    """The whole question as one text, so forensics compares every number a leak could show."""
    segments = [prompt, getattr(table.description, language)] if table else [prompt]
    return " ".join([*segments, *(f"({part.letter}) {getattr(part.prompt, language)} [{part.marks}]" for part in parts)])


def _options_valid(item: MultipleChoiceInstance, relation: Relation) -> bool:
    """Four distinct whole-number options, the key on the answer, and no other option satisfying the relation."""
    if len(item.options) != len(OPTION_LABELS) or len(set(item.options)) != len(item.options) or not all(WHOLE.fullmatch(o) for o in item.options):
        return False
    if item.options[OPTION_LABELS.index(item.key)] != item.answer:
        return False
    for option in item.options:
        if option == item.answer:
            continue
        values = {**item.values, item.unknown: int(option)}
        if evaluate(relation.left, values) == evaluate(relation.right, values):
            return False
    return True


def validate_instance(item: QuestionInstance) -> bool:
    """Independently solve the displayed relation for the hidden unknown.

    The generator computes values forward from sampled parameters; this check
    substitutes every shown value and asks SymPy to solve. The answer must be
    the only real solution, and no placeholder or the answer value's
    symbol may leak into the candidate-facing wording. A multiple-choice key
    must point at the answer, and substituting any other option for the
    unknown must break the relation under exact evaluation.
    """
    try:
        relation = parse_relation(item.relation)
        unknown = sp.Symbol(item.unknown, real=True)
        mapping = {name: (unknown if name == item.unknown else sp.Integer(value)) for name, value in item.values.items()}
        equation = sp.Eq(to_sympy(relation.left, mapping), to_sympy(relation.right, mapping))
        solutions = sp.solve(equation, unknown)
        # Reject unknown reality too: a guessed domain cannot prove uniqueness.
        if any(solution.is_real is None for solution in solutions):
            return False
        real_solutions = [solution for solution in solutions if solution.is_real]
        if len(real_solutions) != 1 or sp.nsimplify(real_solutions[0]) != sp.Integer(int(item.answer)):
            return False
        if any("{" in getattr(text, lang) or "}" in getattr(text, lang) for text in (item.prompt, item.stem) for lang in ("ms", "en")):
            return False
        if item.math and item.math["text"] not in item.stem.en:
            return False
        if isinstance(item, MultipleChoiceInstance) and not _options_valid(item, relation):
            return False
        if item.working and Fraction(item.working[-1].value) != Fraction(item.answer):
            return False
        if isinstance(item, StructuredInstance) and not _parts_valid(item):
            return False
        return Fraction(item.answer) == Fraction(item.values[item.unknown])
    except (ValueError, TypeError, KeyError, ZeroDivisionError, sp.SympifyError):
        return False


def _solves(relation_text: str, values: dict[str, int], unknown: str, answer: int) -> bool:
    """SymPy solves the relation for the unknown, given every other value, and finds exactly the answer."""
    relation = parse_relation(relation_text)
    symbol = sp.Symbol(unknown, real=True)
    mapping = {name: (symbol if name == unknown else sp.Integer(value)) for name, value in values.items()}
    solutions = sp.solve(sp.Eq(to_sympy(relation.left, mapping), to_sympy(relation.right, mapping)), symbol)
    return len(solutions) == 1 and solutions[0].is_real is True and sp.nsimplify(solutions[0]) == sp.Integer(answer)


def _parts_valid(item: StructuredInstance) -> bool:
    """Each part's answer is solved independently from its own relation; marks add up; the table shows the very values the solution used."""
    if sum(part.marks for part in item.parts) != item.marks or [w.value for w in item.working] != [part.answer for part in item.parts]:
        return False
    if (item.parts[-1].answer, item.parts[-1].unknown) != (item.answer, item.unknown):
        return False
    if any(not _solves(part.relation, item.values, part.unknown, int(part.answer)) or int(part.answer) != item.values[part.unknown] for part in item.parts):
        return False
    if any("{" in getattr(part.prompt, lang) or "}" in getattr(part.prompt, lang) for part in item.parts for lang in ("ms", "en")):
        return False
    if item.table and any(cell.value != str(item.values[cell.name]) for row in item.table.rows for cell in row.cells):
        return False
    return True


def generate_instances(family: QuestionFamily, seed: int = 42, limit: int = 30, *, excluded_instance_ids: Sequence[str] = ()) -> list[QuestionInstance]:
    """Deterministically sample valid instances; invalid combinations are skipped."""
    keys = [p.name for p in family.parameters]
    combinations_ = list(product(*(p.values() for p in family.parameters)))
    # Family-specific shuffle avoids depending on input order or Python's randomized hash.
    rng = random.Random(int(sha256(f"{seed}:{family.family_id}:{family.version}".encode()).hexdigest()[:16], 16))
    rng.shuffle(combinations_)
    excluded = set(excluded_instance_ids)
    result = []
    for values in combinations_:
        item = _build(family, dict(zip(keys, values)))
        if item is None or item.id in excluded:
            continue
        result.append(item)
        if len(result) >= limit:
            break
    return result


def family_report(family: QuestionFamily, sample_size: int = 400) -> dict:
    """Validate a family by building a bounded sample of parameter combinations."""
    keys = [p.name for p in family.parameters]
    combinations_ = list(product(*(p.values() for p in family.parameters)))
    rng = random.Random(7)
    sample = combinations_ if len(combinations_) <= sample_size else rng.sample(combinations_, sample_size)
    built = [_build(family, dict(zip(keys, values))) for values in sample]
    valid = [item for item in built if item is not None]
    answers = {item.answer for item in valid}
    return {"combinations": len(combinations_), "checked": len(sample), "valid": len(valid), "distinct_answers": len(answers),
            "samples": [item.model_dump(mode="json") for item in valid[:3]]}


def _form_id(compilation_id: str, request: CompileRequest, index: int) -> str:
    if index < len(request.batches):
        return f"{compilation_id}-primary-{request.batches[index].id}"
    return f"{compilation_id}-reserve-{index - len(request.batches) + 1}"


def usable_families(families: Sequence[QuestionFamily], excluded_family_ids: Sequence[str]) -> list[QuestionFamily]:
    return sorted((f for f in families if f.approval_status == "approved" and f.family_id not in excluded_family_ids), key=lambda f: (f.family_id, f.version))


def candidate_pool(families: Sequence[QuestionFamily], seed: int, unavailable_instance_ids: Sequence[str]) -> list[QuestionInstance]:
    """The bounded instance pool the solver chooses from."""
    items: list[QuestionInstance] = []
    for family in families:
        items.extend(generate_instances(family, seed, excluded_instance_ids=unavailable_instance_ids))
    return items


def check_blueprint(content: BlueprintContent, families: Sequence[QuestionFamily], objectives: Sequence[Objective], *, batches: int, mode: PaperMode,
                    excluded_family_ids: Sequence[str], excluded_instance_ids: Sequence[str], seed: int) -> BlueprintCheck:
    """Whether the approved, unexcluded inventory can fill every paper the blueprint asks for, before anything is solved."""
    specs = slot_specs(content)
    papers = (1 if mode == "shared" else batches) + content.reserve_count
    known = {objective.id for objective in objectives}
    issues = [BlueprintIssue(code="unknown_objective", message=f"Section {spec.section_id}: unknown objective {spec.objective_id}", section_id=spec.section_id,
                             objective_id=spec.objective_id, marks=spec.marks, kind=spec.kind, cognitive_level=spec.cognitive_level, needed=None, available=None)
              for spec in specs if spec.objective_id not in known]
    items = candidate_pool(usable_families(families, excluded_family_ids), seed, excluded_instance_ids)
    issues += [BlueprintIssue(code="shortage", message=describe(s), **s) for s in shortages(specs, items, papers, content.max_shared_families)
               if s["objective_id"] in known]
    return BlueprintCheck(feasible=not issues, total_marks=content.total_marks, question_count=sum(spec.count for spec in specs), papers=papers, issues=issues,
                          requirements=requirements(specs, items, papers, content.max_shared_families))


STRUCTURAL_METRICS = {
    "operations": lambda item: item.operations,
    "shown_values": lambda item: item.shown_values,
    "multiple_choice": lambda item: int(item.kind == "multiple_choice"),
    "knowledge": lambda item: int(item.cognitive_level == "knowledge"),
    "application": lambda item: int(item.cognitive_level == "application"),
    "reasoning": lambda item: int(item.cognitive_level == "reasoning"),
}


def _on_form(form: ExamForm, objective: str, metric: str) -> int:
    return sum(STRUCTURAL_METRICS[metric](item) for item in form.instances if item.objective_id == objective)


def _spread_plan(items: Sequence[QuestionInstance], specs, existing_forms: Sequence[ExamForm]) -> list[tuple[str, str, list[int], int]]:
    """Per objective and metric: the value of each pool item and the largest spread the metric can show between two papers.

    A paper holds as many questions of an objective as the blueprint asks, so no paper can total more than the
    largest values of that many items (or of a paper already in use); the spread variable ranges over that bound.
    """
    plan = []
    for objective in dict.fromkeys(spec.objective_id for spec in specs):
        places = sum(spec.count for spec in specs if spec.objective_id == objective)
        for metric, value in STRUCTURAL_METRICS.items():
            weights = [value(item) if item.objective_id == objective else 0 for item in items]
            bound = max([sum(sorted(weights, reverse=True)[:places]), *(_on_form(form, objective, metric) for form in existing_forms)])
            if bound:
                plan.append((objective, metric, weights, bound))
    return plan


def compile_exam(request: CompileRequest, *, existing_forms: Sequence[ExamForm] = ()) -> Compilation:
    families = usable_families(request.families, request.excluded_family_ids)
    if len({f.family_id for f in families}) != len(families):
        raise CompilationError("invalid_inventory", "Only one approved version of each family may be compiled at a time.")
    for family in families:
        duplicates = siblings(family, families)
        if duplicates:
            raise CompilationError("invalid_inventory", f"{family.family_id} has the same structure and wording as {', '.join(duplicates)}; their independence is not established.")
    # With no family overlap allowed, families on papers still in use cannot
    # appear on a new paper; drop them so shortages are reported precisely.
    if request.blueprint.max_shared_families == 0:
        blocked = {item.family_id for form in existing_forms for item in form.instances}
        families = [f for f in families if f.family_id not in blocked]
    # When no exact overlap is allowed, items in active forms cannot be
    # selected. Remove them before the bounded pool is filled.
    unavailable = set(request.excluded_instance_ids)
    if request.blueprint.max_shared_instances == 0:
        unavailable.update(item.id for form in existing_forms for item in form.instances)
    items = candidate_pool(families, request.seed, sorted(unavailable))
    specs = slot_specs(request.blueprint)
    slots = groups(specs)
    # The shared-paper baseline solves one common paper for every batch.
    shared_paper = request.mode == "shared"
    solved_primaries = 1 if shared_paper else len(request.batches)
    nforms = solved_primaries + request.reserve_count
    if nforms * len(items) > 40000:
        raise CompilationError("inventory_too_large", "Candidate pool exceeds the compilation limit.")
    short = shortages(specs, items, nforms, request.blueprint.max_shared_families)
    if short:
        raise CompilationError("infeasible", "; ".join(describe(s) for s in short), short)
    # Exposure weights: a primary paper weighs the candidates who sit it. The
    # shared paper, a reserve (any batch may receive it) and a paper already in
    # use weigh every candidate, so sharing with them costs most.
    total = sum(batch.candidate_count for batch in request.batches)
    weights = ([total] if shared_paper else [batch.candidate_count for batch in request.batches]) + [total] * request.reserve_count
    # Question kinds are balanced only between selections that share equally:
    # the kind spread cannot exceed the questions on one paper, so with every
    # sharing penalty scaled past it, balance never outweighs exposing a candidate.
    longest = max([sum(spec.count for spec in specs), *(len(form.instances) for form in existing_forms)])
    spreads = _spread_plan(items, specs, existing_forms) if request.structural_balance else []
    scale = KIND_BALANCE_WEIGHT * longest + sum(bound for _, _, _, bound in spreads) + 1
    family_weight, instance_weight = FAMILY_SHARE_WEIGHT * scale, INSTANCE_SHARE_WEIGHT * scale
    model = cp_model.CpModel()
    x = {(f, j): model.new_bool_var(f"f{f}_i{j}") for f in range(nforms) for j in range(len(items))}
    by_family: dict[str, list[int]] = defaultdict(list)
    by_instance: dict[str, list[int]] = defaultdict(list)
    for j, item in enumerate(items):
        by_family[item.family_id].append(j)
        by_instance[item.id].append(j)
    y = {(f, family): model.new_bool_var(f"f{f}_family_{k}") for f in range(nforms) for k, family in enumerate(by_family)}
    for f in range(nforms):
        for family, indices in by_family.items():
            model.add(sum(x[f, j] for j in indices) == y[f, family])
        for indices in by_instance.values():
            model.add(sum(x[f, j] for j in indices) <= 1)
        for (objective, marks), group in slots.items():
            members = [j for j, item in enumerate(items) if (item.objective_id, item.marks) == (objective, marks)]
            if not any(spec.constrained for spec in group):
                model.add(sum(x[f, j] for j in members) == sum(spec.count for spec in group))
                continue
            # A selected item fills exactly one slot it matches; each slot gets its count.
            z = {(j, s): model.new_bool_var(f"f{f}_i{j}_s{spec.index}") for j in members for s, spec in enumerate(group) if matches(items[j], spec)}
            for j in members:
                fills = [z[j, s] for s in range(len(group)) if (j, s) in z]
                if fills:
                    model.add(sum(fills) == x[f, j])
            for s, spec in enumerate(group):
                model.add(sum(z[j, s] for j in members if (j, s) in z) == spec.count)
        for j, item in enumerate(items):
            if not any(matches(item, spec) for spec in specs):
                model.add(x[f, j] == 0)
    penalties = []
    for a, b in combinations(range(nforms), 2):
        shared_families = []
        for family in by_family:
            shared = model.new_bool_var(f"sf_{a}_{b}_{family}")
            model.add(shared <= y[a, family]); model.add(shared <= y[b, family]); model.add(shared >= y[a, family] + y[b, family] - 1)
            shared_families.append(shared)
        model.add(sum(shared_families) <= request.blueprint.max_shared_families)
        shared_items = []
        for k, indices in enumerate(by_instance.values()):
            shared = model.new_bool_var(f"si_{a}_{b}_{k}")
            chosen_a = sum(x[a, j] for j in indices)
            chosen_b = sum(x[b, j] for j in indices)
            model.add(shared <= chosen_a); model.add(shared <= chosen_b); model.add(shared >= chosen_a + chosen_b - 1)
            shared_items.append(shared)
        model.add(sum(shared_items) <= request.blueprint.max_shared_instances)
        penalties.extend(v * family_weight * (weights[a] + weights[b]) for v in shared_families)
        penalties.extend(v * instance_weight * (weights[a] + weights[b]) for v in shared_items)
    # Replacement forms must respect the same overlap caps against every
    # unaffected, still-available form, not just against each other.
    for f in range(nforms):
        for old in existing_forms:
            old_families = {item.family_id for item in old.instances}
            old_instances = {item.id for item in old.instances}
            shared_families = [y[f, family] for family in by_family if family in old_families]
            shared_items = [x[f, j] for j, item in enumerate(items) if item.id in old_instances]
            model.add(sum(shared_families) <= request.blueprint.max_shared_families)
            model.add(sum(shared_items) <= request.blueprint.max_shared_instances)
            penalties.extend(v * family_weight * (weights[f] + total) for v in shared_families)
            penalties.extend(v * instance_weight * (weights[f] + total) for v in shared_items)
    # Every paper, including those already in use, should carry as many
    # multiple-choice questions as every other.
    choice = [j for j, item in enumerate(items) if isinstance(item, MultipleChoiceInstance)]
    counts = [sum(x[f, j] for j in choice) for f in range(nforms)]
    counts += [sum(isinstance(item, MultipleChoiceInstance) for item in form.instances) for form in existing_forms]
    most, fewest = model.new_int_var(0, longest, "most_choice"), model.new_int_var(0, longest, "fewest_choice")
    for count in counts:
        model.add(most >= count)
        model.add(fewest <= count)
    balance = [KIND_BALANCE_WEIGHT * (most - fewest)]
    for objective, metric, weights_by_item, bound in spreads:
        members = [j for j, item in enumerate(items) if item.objective_id == objective and weights_by_item[j]]
        totals = [sum(weights_by_item[j] * x[f, j] for j in members) for f in range(nforms)]
        totals += [_on_form(form, objective, metric) for form in existing_forms]
        high, low = model.new_int_var(0, bound, f"high_{objective}_{metric}"), model.new_int_var(0, bound, f"low_{objective}_{metric}")
        for total in totals:
            model.add(high >= total)
            model.add(low <= total)
        balance.append(high - low)
    model.minimize(sum(penalties) + sum(balance))
    solver = cp_model.CpSolver()
    solver.parameters.max_deterministic_time = request.deterministic_time_limit
    solver.parameters.max_time_in_seconds = WALL_CLOCK_LIMIT_SECONDS
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = request.seed
    status = solver.solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        code = "infeasible" if status == cp_model.INFEASIBLE else "solver_unknown"
        if status == cp_model.INFEASIBLE:
            raise CompilationError(code, "The solver proved that no set of papers satisfies the blueprint, the overlap limits and the exclusions; no forms were published. "
                                         "Check family availability and overlap limits.")
        raise CompilationError(code, f"The solver found no papers within its search limit (deterministic time {request.deterministic_time_limit:g}, wall clock {WALL_CLOCK_LIMIT_SECONDS} s) "
                                     "and could not prove that none exist; no forms were published. Raise the limit, or reduce the papers or the overlap demands.")
    compilation_id = f"comp-{uuid4().hex[:12]}"
    solved = [arrange([item for j, item in enumerate(items) if solver.value(x[f, j])], specs) for f in range(nforms)]
    # Output form i is built from solved form sources[i]: in shared mode every
    # batch receives its own copy of the one common paper.
    sources = [0 if shared_paper else i for i in range(len(request.batches))] + list(range(solved_primaries, nforms))
    forms = []
    for f, source in enumerate(sources):
        selected = solved[source]
        primary = f < len(request.batches)
        forms.append(ExamForm(id=_form_id(compilation_id, request, f), batch_id=request.batches[f].id if primary else None, is_reserve=not primary,
                              storage_site_id=request.batches[f].storage_site_id if primary else request.reserve_storage_site_id,
                              instances=selected, total_marks=sum(i.marks for i in selected)))
    settings = SolverSettings(deterministic_time_limit=solver.parameters.max_deterministic_time, time_limit_seconds=solver.parameters.max_time_in_seconds,
                              workers=solver.parameters.num_search_workers, random_seed=solver.parameters.random_seed,
                              family_share_weight=family_weight, instance_share_weight=instance_weight, kind_balance_weight=KIND_BALANCE_WEIGHT,
                              structural_balance=request.structural_balance, balance_scale=scale, balance_terms=len(spreads),
                              paper_weights={**{form.id: weights[source] for form, source in zip(forms, sources)}, **{form.id: total for form in existing_forms}})
    return Compilation(id=compilation_id, mode=request.mode, blueprint=request.blueprint, batches=request.batches, storage_sites=request.storage_sites, forms=forms, seed=request.seed,
                       solver_status=solver.status_name(status), solver_seconds=solver.wall_time, solver_deterministic_time=solver.deterministic_time,
                       solver_objective=int(round(solver.objective_value)), solver_best_bound=solver.best_objective_bound,
                       solver_balance_cost=int(round(solver.value(sum(balance)))), solver_settings=settings, fairness=fairness_report([*forms, *existing_forms]),
                       solver_version=ortools.__version__)


def with_unit(value: str, unit: str | None) -> str:
    if not unit:
        return value
    if unit == "RM":
        return f"RM {value}"
    return f"{value}%" if unit == "%" else f"{value} {unit}"


def answer_text(item: QuestionInstance) -> str:
    return with_unit(item.answer, item.answer_unit)
