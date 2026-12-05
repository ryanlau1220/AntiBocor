"""RES-R1: what-if simulations are bounded, versioned, compatible by construction and never change live records."""
from antibocor.api import state
from antibocor.persistence import repository
from antibocor.persistence.db import Session

POLICY = {"mode": "isolated", "reserve_count": 2, "max_shared_families": 0, "max_shared_instances": 0}


def upload(client, text=b"synthetic leaked question"):
    return client.post("/api/evidence", files={"file": ("leak.txt", text, "text/plain")}).json()


def live_records(client) -> dict:
    """Everything a simulation must leave alone, read straight from the database."""
    scenario_id = client.get("/api/scenario").json()["scenario"]["id"]
    with Session() as session:
        current = repository.current(session, scenario_id)
        compilation_id = current["compilation_id"]
        incidents = repository.incidents(session, scenario_id)
        return {
            "current": current, "generation": repository.scenario(session, scenario_id)["generation"], "exposure": repository.exposure(session, scenario_id, state.OPEN_STATUSES),
            "deployments": repository.deployments(session, scenario_id, compilation_id), "artifacts": repository.artifacts(session, scenario_id), "incidents": incidents,
            "evidence": {i["id"]: repository.evidence_files(session, scenario_id, i["id"]) for i in incidents}, "plans": repository.plans(session, scenario_id),
            "files": repository.stored_hashes(session, scenario_id), "blueprints": repository.blueprint_versions(session, scenario_id),
            "compilations": repository.compilation(session, scenario_id, compilation_id).model_dump(mode="json"),
        }


def issued_with_cumulative_exposure(client):
    client.post("/api/compile", json={"mode": "shared"}).raise_for_status()
    compilation = client.post("/api/compile", json={}).json()
    incident = upload(client)
    client.post(f"/api/incidents/{incident['id']}/confirm", json={"scope": "batch", "target_id": "batch-prk"}).raise_for_status()
    return compilation


def test_every_simulation_kind_leaves_live_records_untouched(client):
    compilation = issued_with_cumulative_exposure(client)
    reserve_site = next(s["id"] for s in client.get("/api/scenario").json()["network"]["storage_sites"] if s["kind"] == "reserve_store")
    before = live_records(client)
    version = client.get("/api/resilience/sites").json()["view_version"]
    family = compilation["forms"][1]["instances"][0]["family_id"]
    requests = [
        [{"type": "storage_site", "id": reserve_site}],  # reserve-store breach
        [{"type": "storage_site", "id": "vault-sgr-02"}, {"type": "storage_site", "id": "vault-sbh-03"}],  # multiple sites
        [{"type": "batch", "id": "batch-sgr"}, {"type": "storage_site", "id": reserve_site}],
        [{"type": "family", "id": family}],
    ]
    for scopes in requests:
        response = client.post("/api/resilience/simulate", json={"scopes": scopes, "check_replacement": True, "expected_view_version": version})
        assert response.status_code == 200, response.text
    assert client.get(f"/api/resilience/sites?expected_view_version={version}").status_code == 200
    comparison = client.post("/api/resilience/compare-policies", json={"policies": [POLICY, {**POLICY, "mode": "shared"}, {**POLICY, "reserve_count": 10}], "deterministic_time_limit": 1})
    assert comparison.status_code == 200
    assert live_records(client) == before


def test_cumulative_exposure_reduces_reserves_and_is_not_recorded_by_the_simulation(client):
    issued_with_cumulative_exposure(client)
    before = live_records(client)
    assert before["exposure"][0] or before["exposure"][1]  # the confirmed Perak batch
    single = client.post("/api/resilience/simulate", json={"scopes": [{"type": "storage_site", "id": "vault-sgr-02"}]}).json()["current"]
    both = client.post("/api/resilience/simulate", json={"scopes": [{"type": "storage_site", "id": "vault-sgr-02"}, {"type": "storage_site", "id": "vault-sbh-03"}]}).json()["current"]
    assert single["required_reserves"] == 1 and both["required_reserves"] == 2
    assert both["affected_candidate_count"] == 1640 + 760
    # Existing confirmed exclusions already remove content from reserves; a further hypothetical scope can only leave fewer.
    assert len(both["eligible_reserve_ids"]) <= len(single["eligible_reserve_ids"])
    assert live_records(client) == before


def test_insufficient_reserves_and_a_breached_reserve_store_come_with_recommendations(client):
    client.post("/api/compile", json={}).raise_for_status()
    reserve_site = next(s["id"] for s in client.get("/api/scenario").json()["network"]["storage_sites"] if s["kind"] == "reserve_store")
    result = client.post("/api/resilience/simulate", json={"scopes": [{"type": "storage_site", "id": "vault-sgr-02"}, {"type": "storage_site", "id": "vault-sbh-03"}, {"type": "storage_site", "id": reserve_site}],
                                                         "check_replacement": True}).json()
    current = result["current"]
    assert current["required_reserves"] == 2 and not current["eligible_reserve_ids"] and current["compromised_reserve_ids"] and current["reserve_capacity_sufficient"] is False
    tips = {(tip["kind"], tip["amount"]) for tip in result["recommendations"]}
    assert ("reserves", 2) in tips and all(tip["text"] for tip in result["recommendations"])
    # The recommendation changes nothing: the policy stays as compiled.
    assert client.get("/api/scenario").json()["blueprint"]["reserve_count"] == 2


def test_inventory_shortage_in_a_replacement_becomes_an_authoring_recommendation(client):
    client.post("/api/compile", json={}).raise_for_status()
    # Replacing every batch at once exposes every family on the primary papers.
    result = client.post("/api/resilience/simulate", json={"scopes": [{"type": "batch", "id": "batch-prk"}, {"type": "batch", "id": "batch-sgr"}, {"type": "batch", "id": "batch-sbh"}],
                                                         "check_replacement": True}).json()
    shortages = (result["replacement"] or {}).get("shortages", [])
    inventory = [tip for tip in result["recommendations"] if tip["kind"] == "inventory"]
    assert len(inventory) == len(shortages)
    assert all(tip["amount"] >= 1 and "Author" in tip["text"] for tip in inventory)


def test_responses_carry_scope_bounds_and_the_snapshot_version(client):
    client.post("/api/compile", json={}).raise_for_status()
    result = client.post("/api/resilience/simulate", json={"scopes": [{"type": "storage_site", "id": "vault-sgr-02"}]}).json()
    assert result["bounds"] == {"max_scopes": 10, "scopes_simulated": 1, "papers_in_use": 5, "batches": 3, "candidates": 3560, "baseline_comparable_scope_types": ["storage_site", "batch"]}
    sites = client.get("/api/resilience/sites").json()
    assert result["view_version"] == sites["view_version"] and result["compilation_id"] == sites["compilation_id"]
    comparison = client.post("/api/resilience/compare-policies", json={"policies": [POLICY]}).json()
    assert comparison["scenario_generation"] >= 0 and comparison["blueprint_version"] == 1
    too_many = [{"type": "batch", "id": f"b{n}"} for n in range(11)]
    assert client.post("/api/resilience/simulate", json={"scopes": too_many}).status_code == 422


def test_a_result_for_changed_deployments_is_rejected_as_stale(client):
    client.post("/api/compile", json={}).raise_for_status()
    version = client.get("/api/resilience/sites").json()["view_version"]
    # Applying any plan bumps the deployment version; emulate that bump as the repository does.
    scenario_id = client.get("/api/scenario").json()["scenario"]["id"]
    with Session() as session:
        repository.bump_version(session, scenario_id)
        session.commit()
    stale = client.post("/api/resilience/simulate", json={"scopes": [{"type": "batch", "id": "batch-sgr"}], "expected_view_version": version})
    assert stale.status_code == 409 and "run the simulation again" in stale.json()["detail"]
    assert client.get(f"/api/resilience/sites?expected_view_version={version}").status_code == 409
    fresh = client.get("/api/resilience/sites").json()["view_version"]
    assert fresh == version + 1
    assert client.post("/api/resilience/simulate", json={"scopes": [{"type": "batch", "id": "batch-sgr"}], "expected_view_version": fresh}).status_code == 200
    generation = client.post("/api/resilience/compare-policies", json={"policies": [POLICY]}).json()["scenario_generation"]
    assert client.post("/api/resilience/compare-policies", json={"policies": [POLICY], "expected_generation": generation + 1}).status_code == 409


def test_shared_baseline_is_compared_only_for_the_same_blueprint_network_and_scope(client):
    client.post("/api/compile", json={"mode": "shared"}).raise_for_status()
    blueprint = client.get("/api/scenario").json()["blueprint"]
    client.post("/api/compile", json={}).raise_for_status()
    site = {"type": "storage_site", "id": "vault-sgr-02"}
    comparable = client.post("/api/resilience/simulate", json={"scopes": [site]}).json()
    assert comparable["shared_baseline"] is not None and comparable["shared_baseline_reason"] is None
    assert comparable["shared_baseline"]["affected_candidate_count"] == 3560 and comparable["current"]["affected_candidate_count"] == 1640
    # A question or family is a different object on each compilation, so it is never compared across them.
    family = client.get("/api/scenario").json()["compilation"]["forms"][0]["instances"][0]["family_id"]
    other_scope = client.post("/api/resilience/simulate", json={"scopes": [{"type": "family", "id": family}]}).json()
    assert other_scope["shared_baseline"] is None and "site and batch" in other_scope["shared_baseline_reason"]
    # A later blueprint version makes the earlier baseline incomparable.
    content = {k: v for k, v in blueprint.items() if k != "version"}
    client.post("/api/scenarios/quick/blueprint", json={**content, "reserve_count": 1}).raise_for_status()
    client.post("/api/compile", json={}).raise_for_status()
    changed = client.post("/api/resilience/simulate", json={"scopes": [site]}).json()
    assert changed["shared_baseline"] is None and "different blueprint" in changed["shared_baseline_reason"]


def test_policy_comparison_of_modes_uses_one_blueprint_and_one_network(client):
    result = client.post("/api/resilience/compare-policies", json={"policies": [POLICY, {**POLICY, "mode": "shared"}], "deterministic_time_limit": 1}).json()
    isolated, shared = result["results"]
    assert {s["site_id"] for s in isolated["worst_sites"]} <= {"vault-prk-01", "vault-sgr-02", "vault-sbh-03"}
    assert isolated["total_candidates"] == shared["total_candidates"] == 3560 and result["blueprint_version"] == 1


def test_overlap_recommendation_does_not_promise_containment_of_multi_paper_leaks():
    from antibocor.recovery.simulation import recommend

    result = {"required_reserves": 2, "eligible_reserve_ids": ["a", "b"], "reserve_capacity_sufficient": True,
              "compromised_reserve_ids": [], "affected_batch_ids": ["first", "second"]}
    tip = next(item for item in recommend(result, None, 1) if item["kind"] == "overlap")
    assert "single family" in tip["text"] and "cannot contain" in tip["text"]
