from antibocor.domain.models import Compilation
from antibocor.recovery.service import impact
from tests.test_api import REPLACEMENT, RESERVE, active, analyse


def deployments(client):
    view = client.get("/api/active-deployments").json()
    assert view == client.get("/api/scenario").json()["active_deployments"]
    return view


def batch(view, batch_id):
    return next(b for b in view["batches"] if b["batch_id"] == batch_id)


def reach_matches_impact(client, view):
    active_view = Compilation.model_validate(client.get("/api/scenario").json()["active"])
    for entry in view["reach"]:
        result = impact(active_view, "paper", entry["form_id"])
        assert (entry["reach_batch_ids"], entry["reach_candidate_count"]) == (result["affected_batch_ids"], result["affected_candidate_count"])
    assert {entry["form_id"] for entry in view["reach"]} == {form.id for form in active_view.forms if not form.is_reserve}


def test_before_compile_there_is_no_active_deployment(client):
    assert client.get("/api/active-deployments").json() is None
    assert client.get("/api/scenario").json()["active_deployments"] is None


def test_after_compile_every_batch_sits_its_original_paper(client):
    compiled = client.post("/api/compile", json={}).json()
    view = deployments(client)
    assert (view["compilation_id"], view["mode"], view["version"], view["total_candidate_count"]) == (compiled["id"], "isolated", 1, 3560)
    assert all(b["active_form_source"] == "original" and b["active_form_id"] == b["original_form_id"] and not b["history"] for b in view["batches"])
    perak = batch(view, "batch-prk")
    assert perak["candidate_count"] == sum(c["candidate_count"] for c in perak["centres"]) == 1160
    assert perak["active_form_storage_site_id"] == "vault-prk-01" and perak["sitting"] == compiled["blueprint"]["sitting"]
    assert [r["status"] for r in view["reserves"]] == ["sealed", "sealed"] and all(r["batch_id"] is None for r in view["reserves"])
    assert [entry["reach_candidate_count"] for entry in view["reach"]] == [1160, 1640, 760]
    assert all(entry["batch_ids"] == entry["reach_batch_ids"] for entry in view["reach"])
    assert view["worst_reach_candidate_count"] == 1640 and view["shared_families_between_papers"] == 0
    assert view["shared_baseline"] is None
    reach_matches_impact(client, view)


def test_shared_baseline_reach_is_reported_after_isolating(client):
    client.post("/api/compile", json={"mode": "shared"}).raise_for_status()
    shared = deployments(client)
    assert shared["mode"] == "shared" and shared["worst_reach_candidate_count"] == 3560 and shared["shared_baseline"]["reach_candidate_count"] == 3560
    client.post("/api/compile", json={}).raise_for_status()
    view = deployments(client)
    assert view["mode"] == "isolated" and view["worst_reach_candidate_count"] == 1640
    assert view["shared_baseline"] == {"compilation_id": shared["compilation_id"], "reach_candidate_count": 3560, "total_candidate_count": 3560}


def test_reserve_activation_and_replacement_change_the_active_paper_only(client):
    client.post("/api/compile", json={}).raise_for_status()
    original = deployments(client)
    incident = analyse(client, active(client, "batch-prk")["instances"][0]["stem"]["en"])
    url = f"/api/incidents/{incident['id']}"
    client.post(f"{url}/confirm", json={"scope": "storage_site", "target_id": "vault-prk-01"}).raise_for_status()
    reserve_id = client.post(f"{url}/plan", json={}).json()["eligible_reserve_ids"][0]
    plan = client.post(f"{url}/plan", json={"reserve_ids": [reserve_id]}).json()
    client.post(f"/api/recovery-plans/{plan['id']}/apply", json=RESERVE).raise_for_status()
    view = deployments(client)
    perak = batch(view, "batch-prk")
    assert perak["original_form_id"] == batch(original, "batch-prk")["original_form_id"]
    assert (perak["active_form_id"], perak["active_form_source"], perak["active_form_storage_site_id"]) == (reserve_id, "reserve", "store-reserve")
    assert perak["history"][0]["plan_id"] == plan["id"] and view["version"] == 2
    assert next(r for r in view["reserves"] if r["form_id"] == reserve_id) == {"form_id": reserve_id, "storage_site_id": "store-reserve", "status": "assigned", "batch_id": "batch-prk"}
    assert next(entry for entry in view["reach"] if entry["batch_ids"] == ["batch-prk"])["form_id"] == reserve_id
    assert perak["original_form_id"] not in {entry["form_id"] for entry in view["reach"]}
    reach_matches_impact(client, view)

    sgr = active(client, "batch-sgr")
    incident = analyse(client, sgr["instances"][0]["stem"]["ms"])
    url = f"/api/incidents/{incident['id']}"
    client.post(f"{url}/confirm", json={"scope": "family", "target_id": sgr["instances"][0]["family_id"]}).raise_for_status()
    replacement = client.post(f"{url}/recompile").json()
    client.post(f"/api/recovery-plans/{replacement['id']}/apply", json=REPLACEMENT).raise_for_status()
    view = deployments(client)
    selangor = batch(view, "batch-sgr")
    assert (selangor["original_form_id"], selangor["active_form_source"]) == (sgr["id"], "replacement")
    assert selangor["active_form_id"] == replacement["assignments"][0]["replacement_form_id"]
    assert batch(view, "batch-prk")["active_form_source"] == "reserve" and batch(view, "batch-sbh")["active_form_source"] == "original"
    reach_matches_impact(client, view)
