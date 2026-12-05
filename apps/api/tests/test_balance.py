from itertools import combinations

from antibocor.compiler.fixtures import demo_request
from antibocor.compiler.service import compile_exam


def _flags(compilation):
    return len(compilation.fairness.flags)


def test_balance_adds_a_lower_tier_that_never_outweighs_exposure():
    plain = compile_exam(demo_request())
    balanced = compile_exam(demo_request().model_copy(update={"structural_balance": True}))
    settings = balanced.solver_settings
    assert not plain.solver_settings.structural_balance and settings.structural_balance and settings.balance_terms > 0
    # One unit of exposure costs more than every balance spread together, so exposure keeps priority.
    assert settings.balance_scale > balanced.solver_balance_cost
    assert settings.family_share_weight >= settings.balance_scale
    assert balanced.solver_objective - balanced.solver_balance_cost == plain.solver_objective == 0
    assert _flags(balanced) < _flags(plain)
    assert balanced.solver_status in {"OPTIMAL", "FEASIBLE"} and balanced.solver_best_bound <= balanced.solver_objective


def test_hard_quotas_and_overlap_caps_are_unchanged_by_balance():
    request = demo_request().model_copy(update={"structural_balance": True})
    compilation = compile_exam(request)
    for a, b in combinations(compilation.forms, 2):
        assert not {i.family_id for i in a.instances} & {i.family_id for i in b.instances}
        assert not {i.id for i in a.instances} & {i.id for i in b.instances}
    for form in compilation.forms:
        assert [i.objective_id for i in form.instances].count("algebra.linear") == 1 and form.total_marks == request.blueprint.total_marks


def test_balance_does_not_buy_sharing_when_the_cap_allows_it():
    request = demo_request()
    request = request.model_copy(update={"structural_balance": True, "blueprint": request.blueprint.model_copy(update={"max_shared_families": 2})})
    compilation = compile_exam(request)
    shared = sum(len({i.family_id for i in a.instances} & {i.family_id for i in b.instances}) for a, b in combinations(compilation.forms, 2))
    assert shared == 0 and compilation.solver_objective == compilation.solver_balance_cost


def test_balanced_compilation_replays_exactly():
    request = demo_request().model_copy(update={"structural_balance": True})
    first, second = compile_exam(request), compile_exam(request)
    assert [[i.id for i in f.instances] for f in first.forms] == [[i.id for i in f.instances] for f in second.forms]


def test_a_balanced_replacement_is_compared_with_the_papers_in_use():
    original = compile_exam(demo_request())
    request = demo_request()
    exposed = sorted({i.family_id for i in original.forms[0].instances})
    batch = request.batches[0]
    runs = {flag: compile_exam(request.model_copy(update={"batches": [batch], "reserve_count": 0, "excluded_family_ids": exposed, "structural_balance": flag}),
                               existing_forms=original.forms[1:]) for flag in (False, True)}
    assert runs[True].solver_settings.balance_terms > 0
    assert _flags(runs[True]) <= _flags(runs[False])
    assert {p.form_id for p in runs[True].fairness.papers} == {runs[True].forms[0].id, *(f.id for f in original.forms[1:])}


def test_a_search_stopped_before_any_paper_is_solver_unknown_and_publishes_nothing(client):
    summary = client.post("/api/scenarios", json={"name": "National", "preset": "national"}).json()
    client.post(f"/api/scenarios/{summary['id']}/activate").raise_for_status()
    response = client.post("/api/compile", json={"deterministic_time_limit": 0.001, "structural_balance": True})
    detail = response.json()["detail"]
    assert response.status_code == 422 and detail["code"] == "solver_unknown"
    assert "search limit" in detail["message"] and "no forms were published" in detail["message"]
    assert client.get("/api/scenario").json()["compilation"] is None
    assert client.post("/api/compile", json={"deterministic_time_limit": 0}).status_code == 422
