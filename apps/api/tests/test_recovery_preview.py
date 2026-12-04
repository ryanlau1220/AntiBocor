from antibocor.persistence import repository
from antibocor.persistence.db import Session
from tests.test_api import REPLACEMENT, RESERVE, active, analyse
from tests.test_recovery_assumptions import reserve_plan, unchanged


def artifact_count() -> int:
    with Session() as session:
        return len(repository.artifacts(session, "quick"))


def test_reserve_preview_replaces_every_question_and_changes_nothing_before_apply(client):
    plan = reserve_plan(client)
    before = unchanged(client)
    original = active(client, "batch-prk")["id"]
    [preview] = plan["preview"]
    assignment = plan["assignments"][0]
    assert (preview["batch_id"], preview["before_form_id"], preview["after_form_id"]) == ("batch-prk", original, assignment["reserve_form_id"])
    assert preview["questions"] and all(q["change"] == "replaced" and q["exposed"] for q in preview["questions"])
    assert not preview["retained_family_ids"] and preview["removed_family_ids"] and preview["added_family_ids"]
    assert unchanged(client) == before and active(client, "batch-prk")["id"] == original
    assert client.get(f"/api/recovery-plans/{plan['id']}/forms/{assignment['reserve_form_id']}/paper").status_code == 404


def test_instance_replacement_preview_marks_the_exposed_question_and_renders_without_storing(client):
    client.post("/api/compile", json={}).raise_for_status()
    sgr = active(client, "batch-sgr")
    leaked = sgr["instances"][0]
    incident = analyse(client, leaked["stem"]["en"])
    client.post(f"/api/incidents/{incident['id']}/confirm", json={"scope": "instance", "target_id": leaked["id"]}).raise_for_status()
    before, artifacts = unchanged(client), artifact_count()
    plan = client.post(f"/api/incidents/{incident['id']}/recompile").json()
    assert plan["status"] == "recompilation_available"
    [preview] = plan["preview"]
    first, *others = preview["questions"]
    assert first["before_instance_id"] == leaked["id"] and first["exposed"] and first["change"] != "retained"
    assert not any(q["exposed"] for q in others)
    assert preview["after_form_id"] == plan["assignments"][0]["replacement_form_id"]
    url = f"/api/recovery-plans/{plan['id']}/forms/{preview['after_form_id']}"
    for kind in ("paper", "marking-scheme"):
        pdf = client.get(f"{url}/{kind}")
        assert pdf.content[:5] == b"%PDF-" and pdf.headers["cache-control"] == "no-store"
    assert client.get(f"/api/recovery-plans/{plan['id']}/forms/{sgr['id']}/paper").status_code == 404
    assert unchanged(client) == before and artifact_count() == artifacts and active(client, "batch-sgr")["id"] == sgr["id"]


def test_duplicate_apply_is_idempotent_and_an_older_plan_is_stale(client):
    client.post("/api/compile", json={}).raise_for_status()
    sgr = active(client, "batch-sgr")
    first = analyse(client, sgr["instances"][0]["stem"]["en"])
    client.post(f"/api/incidents/{first['id']}/confirm", json={"scope": "family", "target_id": sgr["instances"][0]["family_id"]}).raise_for_status()
    older = client.post(f"/api/incidents/{first['id']}/recompile").json()
    assert older["preview"]
    second = analyse(client, active(client, "batch-prk")["instances"][0]["stem"]["en"])
    client.post(f"/api/incidents/{second['id']}/confirm", json={"scope": "storage_site", "target_id": "vault-prk-01"}).raise_for_status()
    reserve = client.post(f"/api/incidents/{second['id']}/plan", json={}).json()["eligible_reserve_ids"][0]
    plan = client.post(f"/api/incidents/{second['id']}/plan", json={"reserve_ids": [reserve]}).json()
    applied = client.post(f"/api/recovery-plans/{plan['id']}/apply", json=RESERVE).json()
    assert applied["applied"] and client.post(f"/api/recovery-plans/{plan['id']}/apply", json=RESERVE).json() == applied
    assert client.post(f"/api/recovery-plans/{older['id']}/apply", json=REPLACEMENT).status_code == 409
