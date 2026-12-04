from antibocor.persistence import artifacts
from tests.test_api import active, analyse

PERAK = {"scope": "storage_site", "target_id": "vault-prk-01"}


def primaries(client):
    return [f for f in client.get("/api/scenario").json()["compilation"]["forms"] if not f["is_reserve"]]


def test_shared_baseline_exposes_every_batch_then_variants_contain_it(client):
    assert client.post("/api/compile", json={"mode": "shared"}).json()["mode"] == "shared"
    shared = primaries(client)
    assert len({tuple(i["id"] for i in f["instances"]) for f in shared}) == 1 and len({f["id"] for f in shared}) == 3
    incident = analyse(client, shared[0]["instances"][1]["stem"]["en"])
    preview = client.post(f"/api/incidents/{incident['id']}/impact-preview", json=PERAK).json()
    assert preview["affected_candidate_count"] == 3560 and len(preview["affected_batch_ids"]) == 3

    assert client.post("/api/compile", json={}).json()["mode"] == "isolated"
    incident = analyse(client, primaries(client)[0]["instances"][1]["stem"]["en"])
    preview = client.post(f"/api/incidents/{incident['id']}/impact-preview", json=PERAK).json()
    assert preview["affected_candidate_count"] == 1160 and preview["affected_batch_ids"] == ["batch-prk"]


def test_manifest_and_replay(client):
    compiled = client.post("/api/compile", json={}).json()
    manifest = client.get(f"/api/compilations/{compiled['id']}/manifest").json()
    assert len(manifest["compilation"]["solver_settings"]["paper_weights"]) == 5 and manifest["input_snapshot"]["mode"] == "isolated"
    report = client.post(f"/api/compilations/{compiled['id']}/replay").json()
    assert report["matches"] and len(report["papers"]) == 5 and report["original_objective"] == report["replay_objective"] == 0
    assert client.post("/api/compilations/comp-unknown/replay").status_code == 404
    sgr = active(client, "batch-sgr")
    incident = analyse(client, sgr["instances"][0]["stem"]["ms"])
    client.post(f"/api/incidents/{incident['id']}/confirm", json={"scope": "family", "target_id": sgr["instances"][0]["family_id"]})
    plan = client.post(f"/api/incidents/{incident['id']}/recompile").json()
    assert client.post(f"/api/recovery-plans/{plan['id']}/apply", json={"printing_feasible": True}).json()["applied"]
    replacement = plan["replacement_compilation"]["id"]
    assert client.get(f"/api/compilations/{replacement}/manifest").json()["input_snapshot"] == {"recovery_plan_id": plan["id"], "replaces": [sgr["id"]]}
    assert client.post(f"/api/compilations/{replacement}/replay").status_code == 409


def test_validation_report_per_paper(client):
    compiled = client.post("/api/compile", json={}).json()
    assert compiled["fairness"]["calibration_status"] == "uncalibrated" and len(compiled["fairness"]["papers"]) == 5
    first = primaries(client)[0]["id"]
    response = client.get(f"/api/forms/{first}/validation-report")
    report = response.json()
    assert report["passed"] and report["blueprint_satisfied"] and report["calibration_status"] == "uncalibrated"
    assert len(report["instances"]) == 4 and all(i["passed"] for i in report["instances"])
    assert [a["kind"] for a in report["artifacts"]] == ["paper", "marking-scheme"] and all(a["intact"] for a in report["artifacts"])
    assert len(report["overlap"]) == 4 and all(o["shared_families"] == o["shared_instances"] == 0 and not o["same_paper"] for o in report["overlap"])
    assert report["profile"]["form_id"] == first and all(first in f["form_ids"] for f in report["flags"])
    assert "validation-report.json" in response.headers["content-disposition"]
    assert client.get("/api/forms/form-unknown/validation-report").status_code == 404

    client.post("/api/compile", json={"mode": "shared"})
    shared = primaries(client)
    report = client.get(f"/api/forms/{shared[0]['id']}/validation-report").json()
    copies = [o for o in report["overlap"] if o["same_paper"]]
    assert {o["form_id"] for o in copies} == {f["id"] for f in shared[1:]} and all(o["shared_instances"] == 4 for o in copies)
    assert report["passed"] and report["mode"] == "shared"


def test_papers_out_of_use_are_checked_only_within_their_compilation(client):
    earlier = client.post("/api/compile", json={}).json()
    compiled = client.post("/api/compile", json={}).json()
    # The same request selects the same questions, so the earlier papers repeat the papers in use.
    report = client.get(f"/api/forms/{earlier['forms'][0]['id']}/validation-report").json()
    assert report["passed"] and {o["form_id"] for o in report["overlap"]} == {f["id"] for f in earlier["forms"][1:]}

    sgr = active(client, "batch-sgr")
    incident = analyse(client, sgr["instances"][0]["stem"]["ms"])
    client.post(f"/api/incidents/{incident['id']}/confirm", json={"scope": "family", "target_id": sgr["instances"][0]["family_id"]})
    plan = client.post(f"/api/incidents/{incident['id']}/recompile").json()
    assert client.post(f"/api/recovery-plans/{plan['id']}/apply", json={"printing_feasible": True}).json()["applied"]
    replacement = active(client, "batch-sgr")["id"]
    # The replacement may reuse the superseded paper's unexposed questions; the two are never in use together.
    superseded = client.get(f"/api/forms/{sgr['id']}/validation-report").json()
    assert superseded["passed"] and {o["form_id"] for o in superseded["overlap"]} == {f["id"] for f in compiled["forms"]} - {sgr["id"]}
    perak = client.get(f"/api/forms/{compiled['forms'][0]['id']}/validation-report").json()
    assert perak["passed"] and replacement in {o["form_id"] for o in perak["overlap"]}
    assert client.get(f"/api/forms/{replacement}/validation-report").json()["passed"]


def test_reset_restores_the_seeded_scenario(client):
    client.post("/api/compile", json={})
    incident = client.post("/api/evidence", files={"file": ("leak.txt", b"Synthetic excerpt reported by a teacher.", "text/plain")}).json()
    hashes = {a["sha256"] for a in client.get("/api/scenario").json()["artifacts"]} | {incident["evidence"]["sha256"]}
    assert len(hashes) == 11 and all(artifacts.path(sha256).exists() for sha256 in hashes)
    assert client.post("/api/reset").json() == {"status": "reset"}
    scenario = client.get("/api/scenario").json()
    assert scenario["compilation"] is None and scenario["state"] is None and scenario["incidents"] == scenario["drafts"] == scenario["artifacts"] == []
    assert len(scenario["families"]) == 24 and len(scenario["sources"]) == 1
    assert (len(scenario["network"]["storage_sites"]), len(scenario["network"]["batches"])) == (4, 3)
    assert not any(artifacts.path(sha256).exists() for sha256 in hashes)
