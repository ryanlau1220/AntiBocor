from tests.test_api import REPLACEMENT, RESERVE, active, analyse


def reserve_plan(client):
    client.post("/api/compile", json={}).raise_for_status()
    incident = analyse(client, active(client, "batch-prk")["instances"][0]["stem"]["en"])
    url = f"/api/incidents/{incident['id']}"
    client.post(f"{url}/confirm", json={"scope": "storage_site", "target_id": "vault-prk-01"}).raise_for_status()
    reserve_id = client.post(f"{url}/plan", json={}).json()["eligible_reserve_ids"][0]
    return client.post(f"{url}/plan", json={"reserve_ids": [reserve_id]}).json()


def replacement_plan(client):
    client.post("/api/compile", json={}).raise_for_status()
    sgr = active(client, "batch-sgr")
    incident = analyse(client, sgr["instances"][0]["stem"]["ms"])
    client.post(f"/api/incidents/{incident['id']}/confirm", json={"scope": "family", "target_id": sgr["instances"][0]["family_id"]}).raise_for_status()
    return client.post(f"/api/incidents/{incident['id']}/recompile").json()


def unchanged(client):
    scenario = client.get("/api/scenario").json()
    return scenario["deployments"], scenario["state"]


def test_reserve_apply_requires_every_reserve_assumption(client):
    plan = reserve_plan(client)
    assert plan["status"] == "reserve_available" and plan["required_assumptions"] == ["reserve_available", "reserve_separately_protected", "delivery_feasible"]
    before = unchanged(client)
    assert client.post(f"/api/recovery-plans/{plan['id']}/apply").status_code == 422
    partial = {"assumptions": {**RESERVE["assumptions"], "reserve_separately_protected": False}}
    response = client.post(f"/api/recovery-plans/{plan['id']}/apply", json=partial)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "assumptions_unconfirmed" and response.json()["detail"]["missing"] == ["reserve_separately_protected"]
    assert unchanged(client) == before
    applied = client.post(f"/api/recovery-plans/{plan['id']}/apply", json=RESERVE).json()
    assert applied["applied"] and applied["confirmed_assumptions"]["reserve_separately_protected"] and applied["confirmed_assumptions"]["at"]
    assert not applied["confirmed_assumptions"]["printing_feasible"]
    assert client.post(f"/api/recovery-plans/{plan['id']}/apply", json=RESERVE).json() == applied


def test_replacement_apply_requires_printing_and_delivery(client):
    plan = replacement_plan(client)
    assert plan["status"] == "recompilation_available" and plan["required_assumptions"] == ["printing_feasible", "delivery_feasible"]
    before = unchanged(client)
    response = client.post(f"/api/recovery-plans/{plan['id']}/apply", json={"assumptions": {"printing_feasible": True}})
    assert response.status_code == 422 and response.json()["detail"]["missing"] == ["delivery_feasible"]
    assert unchanged(client) == before
    applied = client.post(f"/api/recovery-plans/{plan['id']}/apply", json=REPLACEMENT).json()
    assert applied["applied"] and applied["confirmed_assumptions"]["printing_feasible"] and applied["confirmed_assumptions"]["delivery_feasible"]
    assert client.post(f"/api/recovery-plans/{plan['id']}/apply", json=REPLACEMENT).json() == applied
