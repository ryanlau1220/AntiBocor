"""Inventory planning before issue: how many independent families each objective needs and how many the approved inventory can supply.

Nothing is solved unless asked, nothing is saved and no policy is applied. The
required count is a necessary lower bound: without family sharing every paper
needs its own family for every question place, with sharing one family per
place. Meeting it does not prove a compilation exists (kinds, cognitive levels
and instance overlap also bind); only a solver run can, and its status is
reported separately.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from pydantic import Field

from antibocor.compiler.blueprints import groups, needed_families, shortages, slot_specs
from antibocor.compiler.service import CompilationError, candidate_pool, compile_exam, siblings, usable_families
from antibocor.domain.models import BlueprintContent, CompileRequest, ExamForm, PaperMode, QuestionKind, StrictModel

SolverVerdict = Literal["not_run", "feasible", "optimal", "infeasible", "unknown", "invalid"]
PROOF_DETERMINISTIC_LIMIT = 5


class PolicyVariant(StrictModel):
    """A policy to evaluate beside the current one. Only these fields differ from the stored blueprint."""
    mode: PaperMode = "isolated"
    max_shared_families: int = Field(default=0, ge=0, le=20)
    max_shared_instances: int = Field(default=0, ge=0, le=20)
    reserve_count: int = Field(default=2, ge=0, le=10)


class PlanRequest(StrictModel):
    variants: list[PolicyVariant] = Field(default_factory=list, max_length=4)
    prove: bool = False


class ObjectivePlan(StrictModel):
    objective_id: str
    marks: int
    kinds: list[QuestionKind]  # kinds the slots require; empty when any kind fits
    places_per_paper: int
    required: int  # necessary lower bound on independent families
    approved: int
    exposed: int
    in_use: int  # held by papers in use that a new paper may not repeat
    usable: int  # independent, unexposed and available
    missing: int  # lower bound on families still to author
    kind_or_matching_short: bool  # the sum fits but the slots cannot all be filled by distinct families


class SolverProof(StrictModel):
    verdict: SolverVerdict
    detail: str | None = None
    seconds: float | None = None
    deterministic_time: float | None = None
    objective: int | None = None
    best_bound: float | None = None


class VariantPlan(StrictModel):
    policy: PolicyVariant
    papers: int
    candidates: int
    candidates_may_share_questions: bool  # a policy that permits sharing never guarantees zero overlap
    objectives: list[ObjectivePlan]
    total_missing: int
    lower_bound_met: bool
    solver: SolverProof


class InventoryPlan(StrictModel):
    scenario_blueprint_version: int
    variants: list[VariantPlan]  # the stored policy first, then each requested variant, in order
    note: str = ("Required families are a necessary lower bound. Meeting it does not prove the papers can be compiled; "
                 "only a solver run does, and its status is reported as such.")


def _independent(families: Sequence) -> list:
    """One family per sibling group, in family-ID order."""
    chosen: list = []
    for family in sorted(families, key=lambda f: (f.family_id, f.version)):
        if not siblings(family, chosen):
            chosen.append(family)
    return chosen


def plan_variant(request: CompileRequest, content: BlueprintContent, policy: PolicyVariant, in_use: Sequence[ExamForm], *, prove: bool) -> VariantPlan:
    """Plan one policy against the request's inventory, exposures and the papers in use."""
    content = content.model_copy(update={"max_shared_families": policy.max_shared_families, "max_shared_instances": policy.max_shared_instances, "reserve_count": policy.reserve_count})
    papers = (1 if policy.mode == "shared" else len(request.batches)) + policy.reserve_count
    specs = slot_specs(content)
    approved = [f for f in request.families if f.approval_status == "approved"]
    exposed_ids = set(request.excluded_family_ids)
    held = {item.family_id for form in in_use for item in form.instances}
    # A family on a paper in use cannot appear on a new paper unless family sharing is allowed.
    blocked = set() if policy.max_shared_families else held
    available = usable_families(request.families, sorted(exposed_ids))
    available = [f for f in available if f.family_id not in blocked]
    pool = candidate_pool(available, request.seed, request.excluded_instance_ids)
    short = shortages(specs, pool, papers, policy.max_shared_families)
    rows = []
    for (objective, marks), group in groups(specs).items():
        matching = [f for f in approved if f.objective_id == objective and f.marks == marks]
        fillers = {item.family_id for item in pool if item.objective_id == objective and item.marks == marks and any(item.kind == s.kind or s.kind is None for s in group)}
        usable = len(_independent([f for f in available if f.family_id in fillers]))
        required = sum(needed_families(spec.count, papers, policy.max_shared_families) for spec in group)
        missing = max(0, required - usable)
        rows.append(ObjectivePlan(
            objective_id=objective, marks=marks, kinds=sorted({s.kind for s in group if s.kind}), places_per_paper=sum(s.count for s in group), required=required,
            approved=len(matching), exposed=sum(f.family_id in exposed_ids for f in matching), in_use=sum(f.family_id in blocked and f.family_id not in exposed_ids for f in matching),
            usable=usable, missing=missing,
            kind_or_matching_short=not missing and any(s["objective_id"] == objective and s["marks"] == marks for s in short)))
    candidates = sum(batch.candidate_count for batch in request.batches)
    return VariantPlan(policy=policy, papers=papers, candidates=candidates, candidates_may_share_questions=bool(policy.max_shared_families or policy.max_shared_instances or policy.mode == "shared"),
                       objectives=rows, total_missing=sum(row.missing for row in rows), lower_bound_met=not any(row.missing for row in rows),
                       solver=_prove(request, content, policy, in_use) if prove else SolverProof(verdict="not_run"))


def _prove(request: CompileRequest, content: BlueprintContent, policy: PolicyVariant, in_use: Sequence[ExamForm]) -> SolverProof:
    """One bounded CP-SAT run on the variant; the compilation is discarded."""
    trial = request.model_copy(update={"blueprint": content, "mode": policy.mode, "reserve_count": policy.reserve_count, "deterministic_time_limit": PROOF_DETERMINISTIC_LIMIT})
    try:
        compilation = compile_exam(trial, existing_forms=in_use)
    except CompilationError as exc:
        verdict = {"infeasible": "infeasible", "solver_unknown": "unknown"}.get(exc.code, "invalid")
        return SolverProof(verdict=verdict, detail=exc.detail)
    return SolverProof(verdict="optimal" if compilation.solver_status == "OPTIMAL" else "feasible", seconds=round(compilation.solver_seconds, 3),
                       deterministic_time=round(compilation.solver_deterministic_time, 3), objective=compilation.solver_objective, best_bound=compilation.solver_best_bound)


def plan_inventory(request: CompileRequest, plan: PlanRequest, in_use: Sequence[ExamForm]) -> InventoryPlan:
    content = request.blueprint
    stored = PolicyVariant(mode=request.mode, max_shared_families=content.max_shared_families, max_shared_instances=content.max_shared_instances, reserve_count=content.reserve_count)
    return InventoryPlan(scenario_blueprint_version=content.version,
                         variants=[plan_variant(request, content, policy, in_use, prove=plan.prove) for policy in [stored, *plan.variants]])
