"""Known-truth Studio gate cases: model proposals with their expected gate results, checked without a model.

Run from the repository root:  apps/api/.venv/bin/python evals/studio_gates.py [--output PATH]
A Pydantic Evals dataset. Each case is one proposal as the model would return
it, with the checks it must fail (none for a known-good proposal). The task
validates the proposal schema and runs the product's assess() for the
Variation objective, with retrieval fixed to the variation section and the 24
approved demo families as the inventory, as the authoring loop does for every
model attempt. No model is called. Writes a timestamped artifact (the
Pydantic Evals report) and exits 1 when a verdict or a failing check differs
from the expected result.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Literal

from output_paths import new_output

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))

from pydantic import ValidationError  # noqa: E402
from pydantic_evals import Case, Dataset  # noqa: E402
from pydantic_evals.evaluators import EvaluatorContext, ReportEvaluator, ReportEvaluatorContext  # noqa: E402
from pydantic_evals.reporting import EvaluationReportAdapter, ReportAnalysis, TableResult  # noqa: E402

from antibocor.compiler.fixtures import MARKS, OBJECTIVES, demo_families  # noqa: E402
from antibocor.studio import gates  # noqa: E402
from antibocor.studio.retrieval import RetrievedChunk  # noqa: E402
from antibocor.studio.service import NumericProposal, assess  # noqa: E402
from antibocor.studio.sources import DEFAULT_SOURCE, excerpt  # noqa: E402

OBJECTIVE = OBJECTIVES[1]
CHECKS = ("schema", "language", "citations", "instances", "answers", "concealment", "siblings", "novelty",
          "target", "leakage", "units", "consistency", "distractors", "working")
# The variation proposal of apps/api/tests/test_studio.py.
GOOD = {"answer": {"name": "k", "min": 2, "max": 9, "step": 1, "unit": "RM", "label_ms": "pemalar ubahan k", "label_en": "constant of variation k"},
        "givens": [{"name": "p", "min": 2, "max": 20, "step": 1, "unit": None, "label_ms": "bilangan helaian", "label_en": "number of sheets"}],
        "computed": [{"name": "r", "expression": "k*p", "unit": "RM", "label_ms": "kos", "label_en": "cost", "shown": True}], "relation": "r = k*p", "show_relation": False,
        "context_ms": "Kos mencetak berubah secara langsung dengan bilangan helaian. {p} helai berharga RM{r}.",
        "context_en": "The cost of printing varies directly as the number of sheets. {p} sheets cost RM{r}.",
        "steps": [{"expression": "r/p", "marks": 3, "label_ms": "kos dibahagi bilangan helaian", "label_en": "cost divided by the number of sheets"}],
        "source_chunk_ids": ["sec-2-variation"]}
# Retrieval is not under test: every case sees the variation section as the one retrieved chunk.
_SECTION = next(chunk for chunk in DEFAULT_SOURCE.chunks if chunk.id == "sec-2-variation")
RETRIEVED = [RetrievedChunk(chunk_id=_SECTION.id, code=_SECTION.code, page=_SECTION.page, heading=_SECTION.heading, excerpt=excerpt(_SECTION.text),
                            sha256=_SECTION.sha256, lexical=1.0, semantic=1.0, score=1.0)]


def assessed(proposal: NumericProposal, family_id: str, existing: list) -> tuple:
    return assess(proposal, objective=OBJECTIVE, family_id=family_id, source=DEFAULT_SOURCE, retrieved=RETRIEVED, existing=existing, marks=MARKS[OBJECTIVE.id])


_COPY = assessed(NumericProposal.model_validate(GOOD), "ai.variation.009", demo_families())[0].model_copy(update={"approval_status": "approved"})
INVENTORY = {"demo": demo_families(), "with_copy": [*demo_families(), _COPY]}


@dataclass
class GateCase:
    proposal: dict
    inventory: Literal["demo", "with_copy"] = "demo"


def check(case: GateCase) -> dict:
    """The gates' result for one proposal: the schema first, then every gate assess() runs."""
    try:
        proposal = NumericProposal.model_validate(case.proposal)
    except ValidationError as exc:
        # The wording the authoring loop gives an attempt that does not parse.
        family, notes = None, []
        validation = gates.failed("schema", [f"Output did not match the schema: {e['msg']}" for e in exc.errors()][:3])
    else:
        family, validation, notes = assessed(proposal, "eval.variation.001", INVENTORY[case.inventory])
    names = dict.fromkeys(c.name for c in validation.checks)
    return {"passed": validation.passed, "failed": sorted({c.name for c in validation.checks if not c.passed}, key=CHECKS.index),
            "details": {name: " ".join(dict.fromkeys(c.detail for c in validation.checks if c.name == name)) for name in names},
            "family_built": family is not None, "notes": notes}


def gates_match(ctx: EvaluatorContext[GateCase, dict, dict]) -> dict:
    return {"result": "accepted" if ctx.output["passed"] else "rejected", "verdict": ctx.output["passed"] == ctx.expected_output["passed"],
            "failing_checks": set(ctx.output["failed"]) == set(ctx.expected_output["failed"])}


def matched(case) -> bool:
    return case.assertions["verdict"].value and case.assertions["failing_checks"].value


@dataclass
class GateSummary(ReportEvaluator):
    """Verdicts, rejections per check and every mismatch, with denominators."""

    def evaluate(self, ctx: ReportEvaluatorContext) -> list[ReportAnalysis]:
        cases = ctx.report.cases
        good = [c for c in cases if c.metadata["kind"] == "known-good"]
        bad = [c for c in cases if c.metadata["kind"] == "known-bad"]
        verdicts = TableResult(title="Verdicts", columns=["measure", "cases", "of"], rows=[
            ["known-good accepted", sum(c.output["passed"] for c in good), len(good)],
            ["known-bad rejected", sum(not c.output["passed"] for c in bad), len(bad)],
            ["failing checks exactly as expected", sum(c.assertions["failing_checks"].value for c in cases), len(cases)]])
        by_check = TableResult(title="Rejections by check", columns=["check", "expected to fail", "observed failing", "observed where expected"], rows=[
            [name, sum(name in c.expected_output["failed"] for c in cases), sum(name in c.output["failed"] for c in cases),
             sum(name in c.expected_output["failed"] and name in c.output["failed"] for c in cases)] for name in CHECKS])
        mismatches = TableResult(title="Mismatches", columns=["case", "expected failing", "observed failing", "observed details"], rows=[
            [c.name, ", ".join(c.expected_output["failed"]) or "none", ", ".join(c.output["failed"]) or "none",
             "; ".join(f"{name}: {detail}" for name, detail in c.output["details"].items() if name in {*c.expected_output["failed"], *c.output["failed"]})]
            for c in cases if not matched(c)])
        return [verdicts, by_check, mismatches]


def gate_case(name: str, proposal: dict, failing: list[str], inventory: Literal["demo", "with_copy"] = "demo") -> Case:
    return Case(name=name, inputs=GateCase(proposal, inventory), expected_output={"passed": not failing, "failed": failing},
                metadata={"kind": "known-bad" if failing else "known-good"})


_HELPER = {"name": "z", "expression": "p + 1", "unit": None, "label_ms": "nilai bantuan", "label_en": "helper value", "shown": False}
_R_SAMPLED = {"name": "r", "min": 4, "max": 180, "step": 2, "unit": "RM", "label_ms": "kos", "label_en": "cost"}
_TWICE = {"name": "s", "expression": "2*k", "unit": "RM", "label_ms": "dua kali pemalar", "label_en": "twice the constant", "shown": False}

CASES = [
    gate_case("printing cost varies directly", GOOD, []),
    # assess() notes "Code wrote the answer as the symbol k instead of a value placeholder."
    gate_case("answer placeholder written as its symbol", {**GOOD, "context_ms": GOOD["context_ms"] + " {k}", "context_en": GOOD["context_en"] + " {k}"}, []),
    # assess() notes "Code computes r = k*p from the relation instead of sampling it."
    gate_case("sampled value computed by code", {**GOOD, "givens": GOOD["givens"] + [_R_SAMPLED], "computed": [_HELPER]}, []),
    gate_case("extra field", {**GOOD, "family_id": "injected"}, ["schema"]),
    gate_case("code in the relation", {**GOOD, "relation": "__import__('os')"}, ["schema"]),
    gate_case("missing fields", {"answer": GOOD["answer"]}, ["schema"]),
    gate_case("no citation", {**GOOD, "source_chunk_ids": []}, ["schema"]),
    gate_case("source not retrieved", {**GOOD, "source_chunk_ids": ["sec-3-consumer"]}, ["citations"]),
    gate_case("undeclared name", {**GOOD, "relation": "r = k*q"}, ["language"]),
    gate_case("function call", {**GOOD, "computed": [{"name": "r", "expression": "sqrt(k*p)", "unit": "RM", "label_ms": "kos", "label_en": "cost", "shown": True}], "relation": "r = sqrt(k*p)"}, ["language"]),
    # Code sets a relation without the answer to the one computed value that uses it; with two, it cannot choose.
    gate_case("answer missing from the relation", {**GOOD, "relation": "r = 2*p", "computed": GOOD["computed"] + [_TWICE]}, ["language"]),
    # Code states a value declared shown that the context never places; one declared hidden stays hidden.
    gate_case("context hides a needed value", {**GOOD, "computed": [{**GOOD["computed"][0], "shown": False}],
                                               "context_ms": GOOD["context_ms"].replace("RM{r}", "sejumlah wang"), "context_en": GOOD["context_en"].replace("RM{r}", "some money")}, ["language"]),
    gate_case("shown values sampled, not computed", {**GOOD, "relation": "r = k/p", "computed": [_HELPER], "givens": GOOD["givens"] + [{**_R_SAMPLED, "min": 1, "max": 60, "step": 1}]},
              ["instances", "answers", "concealment", "working"]),
    gate_case("too few combinations", {**GOOD, "answer": {**GOOD["answer"], "min": 2, "max": 2}}, ["instances", "answers"]),
    gate_case("answer shown as a value", {**GOOD, "computed": GOOD["computed"] + [{"name": "s", "expression": "k", "unit": "RM", "label_ms": "nilai s", "label_en": "value s", "shown": True}],
                                          "context_ms": GOOD["context_ms"] + " ({s})", "context_en": GOOD["context_en"] + " ({s})"}, ["concealment"]),
    gate_case("copy of an approved family", GOOD, ["siblings", "novelty"], inventory="with_copy"),
    gate_case("the prompt's format example", {**gates.PROMPT_EXAMPLE, "source_chunk_ids": ["sec-2-variation"]}, ["novelty"]),
    # ExamIR 4.0 wrong-target drafts: each passed the old gates but asks the wrong thing.
    gate_case("context asks for a given", {**GOOD, "context_ms": GOOD["context_ms"] + " Hitung kos.", "context_en": GOOD["context_en"] + " Calculate the cost."}, ["target"]),
    gate_case("answer letter in the context", {**GOOD, "answer": {**GOOD["answer"], "label_ms": "nilai jualan", "label_en": "sale value"},
                                                "context_ms": GOOD["context_ms"] + " Nilai k diberi.", "context_en": GOOD["context_en"] + " Value k given."}, ["leakage"]),
    gate_case("asked unit differs from the target", {**GOOD, "answer": {**GOOD["answer"], "unit": "km"}}, ["units"]),
    gate_case("context asks its own question", {**GOOD, "context_ms": "Hitung sesuatu. " + GOOD["context_ms"], "context_en": "Calculate something. " + GOOD["context_en"]}, ["target"]),
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, help="output JSON path; defaults to a timestamped artifact")
    args = parser.parse_args()
    args.output = args.output or new_output("studio-gates")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    dataset = Dataset(name="studio-gates", cases=CASES, evaluators=[gates_match], report_evaluators=[GateSummary()])
    report = dataset.evaluate_sync(check, max_concurrency=1, progress=False, metadata={
        "objective": OBJECTIVE.id, "retrieved": [chunk.chunk_id for chunk in RETRIEVED], "inventory": "24 approved demo families",
        "notes": "Known-truth gate cases; no model is called."})
    report.print()
    args.output.write_bytes(EvaluationReportAdapter.dump_json(report, indent=1))
    print(f"Report: {args.output}")
    errors = [failure.name for failure in report.failures] + [c.name for c in report.cases if c.evaluator_failures]
    if errors or report.report_evaluator_failures:
        raise SystemExit(f"Errors in cases: {', '.join(errors) or 'none'}; in report evaluators: "
                         f"{', '.join(failure.name for failure in report.report_evaluator_failures) or 'none'}")
    wrong = [c.name for c in report.cases if not matched(c)]
    if wrong:
        raise SystemExit(f"Gate results differ from the expected results: {', '.join(wrong)}")


if __name__ == "__main__":
    main()
