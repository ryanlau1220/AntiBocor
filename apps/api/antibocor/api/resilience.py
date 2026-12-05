"""Bounded, non-mutating scenarios based on the active deployment."""
from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field, model_validator

from antibocor.api import state
from antibocor.api.common import Strict, active_scenario, lock, require
from antibocor.api.contracts import ScopeKind
from antibocor.persistence import repository
from antibocor.persistence.db import Session
from antibocor.recovery.recompile import plan_recompilation
from antibocor.recovery.simulation import MAX_SITE_ANALYSIS, assess, recommend

router = APIRouter(prefix="/api/resilience", tags=["resilience"])


class SimulationScope(Strict):
    type: ScopeKind
    id: str = Field(min_length=1, max_length=100)


MAX_SCOPES = 10


class SimulationRequest(Strict):
    scopes: list[SimulationScope] = Field(min_length=1, max_length=MAX_SCOPES)
    check_replacement: bool = False
    # The deployment version the caller based the request on; a newer one is rejected with 409 so a stale result is never produced.
    expected_view_version: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def unique(self):
        if len({(scope.type, scope.id) for scope in self.scopes}) != len(self.scopes):
            raise ValueError("Each hypothetical scope must be unique")
        return self


class SimulationImpact(Strict):
    affected_form_ids: list[str]
    affected_batch_ids: list[str]
    affected_candidate_count: int
    total_candidate_count: int
    outside_recorded_exposure: int
    uncertain_related_candidate_count: int
    excluded_family_ids: list[str]
    excluded_instance_ids: list[str]
    compromised_reserve_ids: list[str]
    eligible_reserve_ids: list[str]
    required_reserves: int
    reserve_capacity_sufficient: bool | None


class Replacement(Strict):
    status: Literal["recompilation_available", "intervention_required", "no_primary_affected"]
    reason: str
    shortages: list[dict] = Field(default_factory=list)


class SimulationBounds(Strict):
    """What the result covers and where it stops."""
    max_scopes: int
    scopes_simulated: int
    papers_in_use: int
    batches: int
    candidates: int
    baseline_comparable_scope_types: list[str]


class Recommendation(Strict):
    """A suggestion derived from the result. Nothing is applied: policy, inventory and reserves change only when an examiner edits them."""
    kind: Literal["reserves", "inventory", "overlap"]
    amount: int
    text: str


class SimulationResult(Strict):
    scenario_id: str
    compilation_id: str
    view_version: int
    bounds: SimulationBounds
    scopes: list[SimulationScope]
    current: SimulationImpact
    shared_baseline: SimulationImpact | None
    shared_baseline_reason: str | None
    replacement: Replacement | None
    recommendations: list[Recommendation]


class SiteResult(Strict):
    site_id: str
    site_name: str
    impact: SimulationImpact


class SiteAnalysis(Strict):
    scenario_id: str
    compilation_id: str
    view_version: int
    complete: bool
    site_limit: int
    sites: list[SiteResult]


def _reject_stale(expected: int | None, actual: int) -> None:
    if expected is not None and expected != actual:
        raise HTTPException(409, f"The deployments changed (version {actual}, not {expected}); run the simulation again.")


def _snapshot(session):
    scenario_id = active_scenario(session)
    view = require(state.active_view(session, scenario_id), 409, "Compile papers before simulating exposure")
    current = repository.current(session, scenario_id)
    exclusions = repository.exposure(session, scenario_id, state.OPEN_STATUSES)
    return scenario_id, view, current, exclusions, state.active_sittings(session, scenario_id)


@router.post("/simulate", response_model=SimulationResult)
def simulate(request: SimulationRequest):
    """Preview exposure and eligible reserves without creating an incident or changing deployments.

    A previously compiled shared baseline is comparable only for site/batch
    scopes on the same blueprint and network. A replacement check invokes the
    real compiler but never persists its output.
    """
    with lock, Session() as session:
        scenario_id, view, current, exclusions, sittings = _snapshot(session)
        _reject_stale(request.expected_view_version, current["version"])
        shared = repository.latest_compilation(session, scenario_id, "shared")
        inputs = state.compile_inputs(session, scenario_id, view) if request.check_replacement else None
    scopes = [(scope.type, scope.id) for scope in request.scopes]
    try:
        current_result = assess(view, scopes, *exclusions, sittings)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    baseline, reason = None, None
    if not all(kind in {"storage_site", "batch"} for kind, _ in scopes):
        reason = "Only site and batch scopes can be compared across different compilations."
    elif shared is None:
        reason = "Compile a shared-paper baseline to compare the same sites or batches."
    elif shared.blueprint != view.blueprint or shared.batches != view.batches:
        reason = "The shared baseline uses a different blueprint or network. Compile a new baseline to compare."
    else:
        try:
            # A baseline is a separate hypothetical compilation, not current deployments.
            baseline = assess(shared, scopes, set(), set())
        except ValueError:
            reason = "The shared baseline does not contain all selected sites or batches."
    replacement = None
    if inputs is not None:
        proposed = plan_recompilation(view, *scopes[0], inputs, also=scopes[1:])
        replacement = {"status": proposed["status"], "reason": proposed["reason"], "shortages": proposed.get("shortages", [])}
    bounds = {"max_scopes": MAX_SCOPES, "scopes_simulated": len(scopes), "papers_in_use": len(view.forms), "batches": len(view.batches),
              "candidates": sum(batch.candidate_count for batch in view.batches), "baseline_comparable_scope_types": ["storage_site", "batch"]}
    return {"scenario_id": scenario_id, "compilation_id": view.id, "view_version": current["version"], "bounds": bounds, "scopes": request.scopes,
            "current": current_result, "shared_baseline": baseline, "shared_baseline_reason": reason, "replacement": replacement,
            "recommendations": recommend(current_result, replacement, view.blueprint.max_shared_families)}


@router.get("/sites", response_model=SiteAnalysis)
def sites(expected_view_version: Annotated[int | None, Query(ge=0)] = None):
    """Assess every active storage site up to the stated bound; never claim a partial sample is exhaustive."""
    with lock, Session() as session:
        scenario_id, view, current, exclusions, sittings = _snapshot(session)
        _reject_stale(expected_view_version, current["version"])
    used = {form.storage_site_id for form in view.forms}
    candidates = [site for site in view.storage_sites if site.id in used]
    complete = len(candidates) <= MAX_SITE_ANALYSIS
    # Refuse a partial worst-case ranking, which could hide the most exposed site.
    rows = ([{"site_id": site.id, "site_name": site.name, "impact": assess(view, [("storage_site", site.id)], *exclusions, sittings)}
             for site in candidates] if complete else [])
    rows.sort(key=lambda row: (-row["impact"]["affected_candidate_count"], row["site_name"]))
    return {"scenario_id": scenario_id, "compilation_id": view.id, "view_version": current["version"],
            "complete": complete, "site_limit": MAX_SITE_ANALYSIS, "sites": rows}


class Policy(Strict):
    mode: Literal["isolated", "shared"]
    reserve_count: int = Field(ge=0, le=10)
    max_shared_families: int = Field(ge=0, le=20)
    max_shared_instances: int = Field(ge=0, le=20)


class PolicyComparisonRequest(Strict):
    policies: list[Policy] = Field(min_length=1, max_length=3)
    seed: int = Field(default=42, ge=0, le=2147483647)
    expected_generation: int | None = Field(default=None, ge=0)  # the scenario generation the caller saw; a different one is rejected with 409
    deterministic_time_limit: float = Field(default=1.0, ge=0.1, le=2.0, allow_inf_nan=False)


class PolicyWorstSite(Strict):
    site_id: str
    site_name: str
    affected_candidates: int
    uncertain_related_candidates: int
    required_reserves: int
    eligible_reserves: int
    reserve_capacity_sufficient: bool | None


class PolicyResult(Strict):
    policy: Policy
    status: Literal["feasible", "infeasible", "unknown", "unavailable"]
    reason: str | None
    compiler_code: str | None
    shortages: list[dict]
    solver_status: Literal["OPTIMAL", "FEASIBLE"] | None
    solver_seconds: float | None
    solver_deterministic_time: float | None
    total_candidates: int | None
    shared_families_between_papers: int | None
    fairness_flags: int | None
    worst_site_candidates: int | None
    worst_sites: list[PolicyWorstSite]


class PolicyComparison(Strict):
    scenario_id: str
    scenario_generation: int
    blueprint_version: int
    seed: int
    deterministic_time_limit: float
    solver_wall_limit_seconds: int
    results: list[PolicyResult]


@router.post("/compare-policies", response_model=PolicyComparison)
def compare_policies(comparison: PolicyComparisonRequest):
    """Solve up to three hypothetical policies against one scenario snapshot.

    Results are independent new compilations, not changes to issued papers.
    The compiler's deterministic work limit is not a wall-time guarantee; its
    separate 60-second wall limit also applies to each solve. A FEASIBLE result
    is a real solution but not proven optimal. No artifacts or plans are saved.
    """
    from antibocor.compiler.service import CompilationError, WALL_CLOCK_LIMIT_SECONDS, compile_exam
    from antibocor.recovery.deployments import shared_family_count

    with lock, Session() as session:
        scenario_id = active_scenario(session)
        request = state.compile_inputs(session, scenario_id)
        generation = repository.scenario(session, scenario_id)["generation"]
    if comparison.expected_generation is not None and comparison.expected_generation != generation:
        raise HTTPException(409, f"The scenario changed (generation {generation}, not {comparison.expected_generation}); compare again.")
    if len(request.batches) > 20:
        raise HTTPException(422, "Policy comparison is limited to 20 batches per scenario.")
    results = []
    for policy in comparison.policies:
        blueprint = request.blueprint.model_copy(update={"reserve_count": policy.reserve_count, "max_shared_families": policy.max_shared_families,
                                                          "max_shared_instances": policy.max_shared_instances})
        proposed = request.model_copy(update={"blueprint": blueprint, "reserve_count": policy.reserve_count, "mode": policy.mode,
                                              "seed": comparison.seed, "deterministic_time_limit": comparison.deterministic_time_limit})
        empty = {"policy": policy, "reason": None, "compiler_code": None, "shortages": [], "solver_status": None, "solver_seconds": None,
                 "solver_deterministic_time": None, "total_candidates": None, "shared_families_between_papers": None, "fairness_flags": None,
                 "worst_site_candidates": None, "worst_sites": []}
        try:
            compiled = compile_exam(proposed)
        except CompilationError as exc:
            status = "infeasible" if exc.code == "infeasible" else "unknown" if exc.code == "solver_unknown" else "unavailable"
            results.append({**empty, "status": status, "reason": exc.detail, "compiler_code": exc.code, "shortages": exc.shortages})
            continue
        used = {form.storage_site_id for form in compiled.forms}
        rows = []
        for site in compiled.storage_sites:
            if site.id not in used:
                continue
            measure = assess(compiled, [("storage_site", site.id)], set(), set())
            rows.append({"site_id": site.id, "site_name": site.name, "affected_candidates": measure["affected_candidate_count"],
                         "uncertain_related_candidates": measure["uncertain_related_candidate_count"], "required_reserves": measure["required_reserves"],
                         "eligible_reserves": len(measure["eligible_reserve_ids"]), "reserve_capacity_sufficient": measure["reserve_capacity_sufficient"]})
        worst = max((row["affected_candidates"] for row in rows), default=0)
        results.append({**empty, "status": "feasible", "solver_status": compiled.solver_status, "solver_seconds": compiled.solver_seconds,
                        "solver_deterministic_time": compiled.solver_deterministic_time,
                        "total_candidates": sum(batch.candidate_count for batch in compiled.batches),
                        "shared_families_between_papers": shared_family_count(compiled.forms), "fairness_flags": len(compiled.fairness.flags),
                        "worst_site_candidates": worst, "worst_sites": [row for row in rows if row["affected_candidates"] == worst]})
    return {"scenario_id": scenario_id, "scenario_generation": generation, "blueprint_version": request.blueprint.version,
            "seed": comparison.seed, "deterministic_time_limit": comparison.deterministic_time_limit, "solver_wall_limit_seconds": WALL_CLOCK_LIMIT_SECONDS,
            "results": results}
