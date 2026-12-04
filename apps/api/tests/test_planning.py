from antibocor.compiler.fixtures import demo_families
from antibocor.compiler.planning import PlanRequest, PolicyVariant, plan_inventory
from antibocor.domain.models import CompileRequest
from antibocor.scenarios.presets import PRESETS


def _request(preset: str, families=None, **policy) -> CompileRequest:
    network, blueprint = PRESETS[preset].network(), PRESETS[preset].blueprint()
    blueprint = blueprint.model_copy(update=policy)
    return CompileRequest(blueprint=blueprint.model_dump() | {"version": 1}, families=families or demo_families(), batches=network.batches, storage_sites=network.storage_sites,
                          reserve_storage_site_id=network.reserve_storage_site_id, reserve_count=blueprint.reserve_count)


def test_quick_needs_one_family_per_paper_and_has_one_spare():
    plan = plan_inventory(_request("quick"), PlanRequest(), [])
    current = plan.variants[0]
    assert current.papers == 5 and current.lower_bound_met and current.total_missing == 0
    assert [(o.required, o.usable, o.missing) for o in current.objectives] == [(5, 6, 0)] * 4
    assert current.solver.verdict == "not_run" and not current.candidates_may_share_questions


def test_a_larger_network_names_the_missing_families_per_objective():
    request = _request("national", max_shared_families=0)
    variant = plan_inventory(request, PlanRequest(), [])
    # 10 batches plus 2 reserves need 12 independent families per objective; the fixture has 6.
    assert variant.variants[0].papers == 12 and all((o.required, o.usable, o.missing) == (12, 6, 6) for o in variant.variants[0].objectives)
    assert not variant.variants[0].lower_bound_met and variant.variants[0].total_missing == 24


def test_policy_variants_are_compared_without_changing_the_stored_policy():
    request = _request("national", max_shared_families=0)
    plan = plan_inventory(request, PlanRequest(variants=[PolicyVariant(max_shared_families=1, reserve_count=2), PolicyVariant(max_shared_families=0, reserve_count=0)]), [])
    assert [(v.policy.max_shared_families, v.policy.reserve_count, v.papers, v.total_missing) for v in plan.variants] == [(0, 2, 12, 24), (1, 2, 12, 0), (0, 0, 10, 16)]
    assert [v.candidates_may_share_questions for v in plan.variants] == [False, True, False]
    assert request.blueprint.max_shared_families == 0 and request.blueprint.reserve_count == 2


def test_the_lower_bound_is_not_a_proof_until_the_solver_runs():
    plan = plan_inventory(_request("national"), PlanRequest(prove=True), [])
    variant = plan.variants[0]
    # The national preset allows one shared family; its 60,000 candidates are therefore not isolated.
    assert variant.candidates == 60000 and variant.candidates_may_share_questions and variant.lower_bound_met
    assert variant.solver.verdict in {"feasible", "optimal"} and variant.solver.best_bound is not None
    short = plan_inventory(_request("national", max_shared_families=0), PlanRequest(prove=True), []).variants[0]
    assert not short.lower_bound_met and short.solver.verdict == "infeasible"


def test_a_required_kind_counts_only_families_of_that_kind():
    request = _request("quick")
    request.blueprint.sections[0].slots[0].kind = "multiple_choice"
    row = next(o for o in plan_inventory(request, PlanRequest(), []).variants[0].objectives if o.objective_id == "algebra.linear")
    # Six approved families, two of them multiple choice, for five papers.
    assert (row.approved, row.kinds, row.required, row.usable, row.missing) == (6, ["multiple_choice"], 5, 2, 3)


def test_endpoint_plans_the_active_scenario_and_changes_nothing(client):
    before = client.get("/api/scenario").json()
    plan = client.post("/api/inventory-plan", json={"variants": [{"max_shared_families": 1, "reserve_count": 1}]}).json()
    assert len(plan["variants"]) == 2 and plan["variants"][0]["policy"]["reserve_count"] == 2
    assert plan["variants"][1]["policy"] == {"mode": "isolated", "max_shared_families": 1, "max_shared_instances": 0, "reserve_count": 1}
    assert client.get("/api/scenario").json() == before
    assert client.post("/api/inventory-plan", json={"variants": [{"reserve_count": 11}]}).status_code == 422
