def content(client):
    blueprint = client.get("/api/scenarios/quick/blueprint").json()
    return {key: value for key, value in blueprint.items() if key != "version"}


def test_blueprint_versions_are_insert_only(client):
    first = client.get("/api/scenarios/quick/blueprint").json()
    assert (first["id"], first["version"], first["reserve_count"]) == ("demo-mathematics", 1, 2)
    assert client.get("/api/scenario").json()["blueprint"] == first
    second = client.post("/api/scenarios/quick/blueprint", json={**content(client), "max_shared_families": 1}).json()
    third = client.post("/api/scenarios/quick/blueprint", json={**content(client), "reserve_count": 1}).json()
    assert (second["version"], third["version"]) == (2, 3)
    assert (third["max_shared_families"], third["reserve_count"]) == (1, 1)
    assert client.get("/api/scenarios/quick/blueprint").json() == third
    assert client.get("/api/scenarios/quick/blueprint/versions").json() == [first, second, third]


def test_blueprint_lineage_and_scenario_are_checked(client):
    assert client.post("/api/scenarios/quick/blueprint", json={**content(client), "id": "another-blueprint"}).status_code == 422
    assert client.post("/api/scenarios/quick/blueprint", json={**content(client), "version": 5}).status_code == 422
    assert client.post("/api/scenarios/quick/blueprint", json={**content(client), "reserve_count": 11}).status_code == 422
    assert client.post("/api/scenarios/unknown/blueprint", json=content(client)).status_code == 404
    assert client.get("/api/scenarios/unknown/blueprint").status_code == 404
    assert client.get("/api/scenarios/unknown/blueprint/versions").status_code == 404
    assert [b["version"] for b in client.get("/api/scenarios/quick/blueprint/versions").json()] == [1]


def test_compile_uses_the_latest_version_and_keeps_earlier_manifests(client):
    earlier = client.post("/api/compile", json={}).json()
    assert earlier["blueprint"]["version"] == 1 and sum(f["is_reserve"] for f in earlier["forms"]) == 2
    client.post("/api/scenarios/quick/blueprint", json={**content(client), "reserve_count": 1}).raise_for_status()
    later = client.post("/api/compile", json={"seed": 7}).json()
    assert later["blueprint"]["version"] == 2 and later["seed"] == 7 and sum(f["is_reserve"] for f in later["forms"]) == 1
    manifest = client.get(f"/api/compilations/{earlier['id']}/manifest").json()
    assert manifest["compilation"] == earlier and manifest["input_snapshot"]["reserve_count"] == 2
    assert client.get(f"/api/compilations/{later['id']}/manifest").json()["input_snapshot"]["blueprint"]["version"] == 2
    assert client.get("/api/scenario").json()["scenario"]["issued"]


def test_reset_returns_the_blueprint_to_its_preset(client):
    client.post("/api/scenarios/quick/blueprint", json={**content(client), "reserve_count": 1}).raise_for_status()
    client.post("/api/reset").raise_for_status()
    assert [b["version"] for b in client.get("/api/scenarios/quick/blueprint/versions").json()] == [1]
    assert client.get("/api/scenarios/quick/blueprint").json()["reserve_count"] == 2
