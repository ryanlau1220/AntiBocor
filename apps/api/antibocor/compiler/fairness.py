"""Structural fairness: compare papers question by question within each objective.

The report is advisory. It shows where papers differ in structure (marks,
question kind, cognitive level, operation count, values given and answer
size); it makes no claim about difficulty, which needs calibration data.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence

from antibocor.domain.models import ExamForm, FairnessFlag, FairnessReport, FairnessTolerances, PaperProfile, QuestionProfile

KIND_LABELS = {"numeric": "written", "multiple_choice": "multiple choice", "structured": "structured"}


def _profile(form: ExamForm) -> PaperProfile:
    marks: dict[str, int] = {}
    for item in form.instances:
        marks[item.objective_id] = marks.get(item.objective_id, 0) + item.marks
    questions = [QuestionProfile(instance_id=item.id, objective_id=item.objective_id, kind=item.kind, marks=item.marks, cognitive_level=item.cognitive_level,
                                 operations=item.operations, shown_values=item.shown_values, answer_digits=len(str(int(item.answer))))
                 for item in form.instances]
    return PaperProfile(form_id=form.id, total_marks=form.total_marks, marks_by_objective=marks, questions=questions)


def _join(parts: Sequence[str]) -> str:
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} and {parts[-1]}"


def fairness_report(forms: Sequence[ExamForm], tolerances: FairnessTolerances = FairnessTolerances()) -> FairnessReport:
    papers = [_profile(form) for form in forms]
    objectives = list(dict.fromkeys(q.objective_id for paper in papers for q in paper.questions))
    flags: list[FairnessFlag] = []
    for objective in objectives:
        rows = {paper.form_id: [q for q in paper.questions if q.objective_id == objective] for paper in papers}

        def categorical(check: str, value: Callable[[list[QuestionProfile]], tuple], describe: Callable[[tuple], str], suffix: str = "") -> None:
            values = {form_id: value(questions) for form_id, questions in rows.items()}
            distinct = list(dict.fromkeys(values.values()))
            if len(distinct) > 1:
                # Counter keeps first appearance on ties, so the earliest paper sets the reference.
                common = Counter(values.values()).most_common(1)[0][0]
                flags.append(FairnessFlag(check=check, objective_id=objective, form_ids=[f for f, v in values.items() if v != common],
                                          detail=_join([describe(v) for v in distinct]) + suffix))

        def numeric(check: str, value: Callable[[list[QuestionProfile]], int], tolerance: int, unit: str) -> None:
            values = {form_id: value(questions) for form_id, questions in rows.items()}
            low, high = min(values.values()), max(values.values())
            if high - low > tolerance:
                # The outliers are the papers on the smaller side of the spread; a tie names both sides.
                lows, highs = sum(v == low for v in values.values()), sum(v == high for v in values.values())
                ends = {low, high} if lows == highs else {low if lows < highs else high}
                flags.append(FairnessFlag(check=check, objective_id=objective, form_ids=[f for f, v in values.items() if v in ends],
                                          detail=f"{low} to {high} {unit}"))

        categorical("marks", lambda qs: (sum(q.marks for q in qs),), lambda v: str(v[0]), " marks")
        categorical("kind", lambda qs: tuple(sorted(q.kind for q in qs)), lambda v: " + ".join(KIND_LABELS[k] for k in v) or "none")
        categorical("cognitive_level", lambda qs: tuple(sorted(q.cognitive_level for q in qs)), lambda v: " + ".join(v) or "none")
        numeric("operations", lambda qs: sum(q.operations for q in qs), tolerances.operations, "operations")
        numeric("shown_values", lambda qs: sum(q.shown_values for q in qs), tolerances.shown_values, "values shown")
        numeric("answer_magnitude", lambda qs: max((q.answer_digits for q in qs), default=0), tolerances.answer_digits, "digits")
    return FairnessReport(tolerances=tolerances, papers=papers, flags=flags)
