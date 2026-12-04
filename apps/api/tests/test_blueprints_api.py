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


REST = [{"objective_id": "relations.variation", "marks": 3}, {"objective_id": "consumer.money", "marks": 3}, {"objective_id": "measurement.motion", "marks": 2}]


def sections(*slots: list[dict]) -> list[dict]:
    return [{"id": chr(65 + n), "title": {"ms": f"Bahagian {chr(65 + n)}", "en": f"Section {chr(65 + n)}"}, "slots": s} for n, s in enumerate(slots)]


def choice_heavy(client) -> dict:
    """Three multiple-choice linear-equation questions; the inventory has two such families."""
    return {**content(client), "sections": sections([{"objective_id": "algebra.linear", "marks": 3, "count": 3, "kind": "multiple_choice"}]), "total_marks": 9}


def check(client, body, **params):
    return client.post("/api/scenarios/quick/blueprint/check", json=body, params=params)


def test_blueprint_totals_and_sitting_times_are_validated(client):
    base = content(client)
    assert (base["subject"], base["total_marks"], [s["id"] for s in base["sections"]]) == ("Mathematics", 11, ["A"])
    mismatch = client.post("/api/scenarios/quick/blueprint", json={**base, "total_marks": 12})
    assert mismatch.status_code == 422 and "Slots add up to 11 marks; the blueprint states 12" in mismatch.text
    assert client.post("/api/scenarios/quick/blueprint", json={**base, "sections": base["sections"] * 2, "total_marks": 22}).status_code == 422
    assert client.post("/api/scenarios/quick/blueprint", json={**base, "slots": base["sections"][0]["slots"]}).status_code == 422
    naive = {**base["sitting"], "starts_at": "2026-12-14T08:00:00"}
    assert client.post("/api/scenarios/quick/blueprint", json={**base, "sitting": naive}).status_code == 422
    utc = {**base["sitting"], "starts_at": "2026-12-14T00:00:00Z", "ends_at": "2026-12-14T02:30:00Z"}
    saved = client.post("/api/scenarios/quick/blueprint", json={**base, "sitting": utc}).json()
    assert saved["sitting"] == base["sitting"] and base["sitting"]["starts_at"] == "2026-12-14T08:00:00+08:00"


def test_check_reports_unknown_objectives_and_kind_shortages_without_saving(client):
    slots = content(client)["sections"][0]["slots"]
    assert len(slots) == 4
    requirements = [{"section_id": "A", "objective_id": s["objective_id"], "marks": s["marks"], "count": 1, "kind": None, "cognitive_level": None,
                     "needed": 5, "available": 6} for s in slots]
    assert check(client, content(client)).json() == {"feasible": True, "total_marks": 11, "question_count": 4, "papers": 5, "issues": [],
                                                     "requirements": requirements}
    assert check(client, content(client), mode="shared").json()["papers"] == 3
    unknown = check(client, {**content(client), "sections": sections([{"objective_id": "geometry.area", "marks": 3}]), "total_marks": 3}).json()
    assert not unknown["feasible"] and [(i["code"], i["objective_id"]) for i in unknown["issues"]] == [("unknown_objective", "geometry.area")]
    short = check(client, choice_heavy(client)).json()
    assert not short["feasible"] and (short["requirements"][0]["needed"], short["requirements"][0]["available"]) == (15, 2)
    assert [(i["code"], i["section_id"], i["kind"], i["needed"], i["available"]) for i in short["issues"]] == [("shortage", "A", "multiple_choice", 15, 2)]
    assert [b["version"] for b in client.get("/api/scenarios/quick/blueprint/versions").json()] == [1]
    assert client.post("/api/scenarios/unknown/blueprint/check", json=content(client)).status_code == 404


def test_compile_refuses_an_infeasible_blueprint_before_solving(client):
    assert client.post("/api/scenarios/quick/blueprint", json=choice_heavy(client)).json()["version"] == 2
    response = client.post("/api/compile", json={})
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "infeasible_blueprint" and "multiple choice" in detail["message"]
    assert [i["code"] for i in detail["issues"]] == ["shortage"]
    assert detail["shortages"] == [{"section_id": "A", "objective_id": "algebra.linear", "marks": 3, "kind": "multiple_choice", "cognitive_level": None,
                                    "needed": 15, "available": 2}]
    scenario = client.get("/api/scenario").json()
    assert scenario["compilation"] is None and not scenario["scenario"]["issued"]


def test_a_new_sitting_leaves_issued_papers_unchanged(client):
    earlier = client.post("/api/compile", json={}).json()
    original = earlier["blueprint"]["sitting"]
    later_sitting = {"paper_code": "MATH-DEMO-3", "starts_at": "2026-12-16T08:00:00+08:00", "ends_at": "2026-12-16T10:30:00+08:00"}
    client.post("/api/scenarios/quick/blueprint", json={**content(client), "sitting": later_sitting}).raise_for_status()
    assert client.get(f"/api/compilations/{earlier['id']}/manifest").json()["compilation"]["blueprint"]["sitting"] == original
    sittings = client.get("/api/scenario").json()["active_sittings"]
    assert len(sittings) == 5 and all(sitting == original for sitting in sittings.values())
    later = client.post("/api/compile", json={}).json()
    assert later["blueprint"]["sitting"] == later_sitting
    assert client.get(f"/api/compilations/{earlier['id']}/manifest").json()["compilation"]["blueprint"]["sitting"] == original


def test_replacements_keep_the_compiled_slot_constraints(client):
    from tests.test_api import REPLACEMENT, active

    numeric = {**content(client), "sections": sections([{"objective_id": "algebra.linear", "marks": 3, "kind": "numeric"}], REST), "reserve_count": 0}
    blueprint = client.post("/api/scenarios/quick/blueprint", json=numeric).json()
    compiled = client.post("/api/compile", json={}).json()
    assert compiled["blueprint"] == blueprint and len(compiled["forms"]) == 3
    assert all(form["instances"][0]["kind"] == "numeric" for form in compiled["forms"])
    family = active(client, "batch-sgr")["instances"][0]["family_id"]
    incident = client.post("/api/evidence", files={"file": ("leak.txt", b"synthetic question", "text/plain")}).json()
    client.post(f"/api/incidents/{incident['id']}/confirm", json={"scope": "family", "target_id": family}).raise_for_status()
    plan = client.post(f"/api/incidents/{incident['id']}/recompile").json()
    assert plan["status"] == "recompilation_available"
    replacement = plan["replacement_compilation"]
    assert replacement["blueprint"] == blueprint
    first = replacement["forms"][0]["instances"][0]
    assert (first["objective_id"], first["kind"]) == ("algebra.linear", "numeric") and first["family_id"] != family
    client.post(f"/api/recovery-plans/{plan['id']}/apply", json=REPLACEMENT).raise_for_status()
    assert active(client, "batch-sgr")["instances"][0]["kind"] == "numeric"
    report = client.get(f"/api/forms/{replacement['forms'][0]['id']}/validation-report").json()
    assert report["passed"] and report["blueprint_satisfied"]
