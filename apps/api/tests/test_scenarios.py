from itertools import combinations
from io import BytesIO
import json
import zipfile

import pypdfium2 as pdfium
import pytest

from antibocor.api import state
from antibocor.compiler.fixtures import demo_families
from antibocor.persistence import artifacts, db, repository
from antibocor.scenarios.presets import PRESETS


def create(client, preset="quick", name="Second"):
    response = client.post("/api/scenarios", json={"name": name, "preset": preset})
    response.raise_for_status()
    return response.json()


def activate(client, scenario_id):
    client.post(f"/api/scenarios/{scenario_id}/activate").raise_for_status()


def upload(client, text=b"synthetic leaked question"):
    return client.post("/api/evidence", files={"file": ("leak.txt", text, "text/plain")}).json()


def issue_with_incident(client):
    """Compile the active scenario and confirm an incident against its Perak batch."""
    compilation = client.post("/api/compile", json={}).json()
    incident = upload(client)
    client.post(f"/api/incidents/{incident['id']}/confirm", json={"scope": "batch", "target_id": "batch-prk"}).raise_for_status()
    return compilation, incident


def files_intact(scenario_id):
    with db.Session() as session:
        hashes = repository.stored_hashes(session, scenario_id)
    assert hashes
    return all(artifacts.intact(sha256) for sha256 in hashes)


@pytest.mark.parametrize("preset", PRESETS)
def test_each_preset_creates_a_valid_scenario_that_compiles(client, preset):
    summary = create(client, preset, PRESETS[preset].name)
    assert (summary["preset"], summary["issued"], summary["active"]) == (preset, False, False)
    activate(client, summary["id"])
    workspace = client.get("/api/scenario").json()
    network, blueprint = PRESETS[preset].network(), PRESETS[preset].blueprint()
    assert workspace["scenario"]["id"] == summary["id"] and workspace["scenario"]["active"]
    assert workspace["network"]["batches"] == [batch.model_dump() for batch in network.batches]
    assert workspace["network"]["reserve_storage_site_id"] == network.reserve_storage_site_id
    assert workspace["blueprint"]["sitting"]["paper_code"] == blueprint.sitting.paper_code
    compilation = client.post("/api/compile", json={"mode": "isolated"}).json()
    assert compilation["solver_status"] in {"OPTIMAL", "FEASIBLE"}
    assert len(compilation["forms"]) == len(network.batches) + blueprint.reserve_count
    families = [{item["family_id"] for item in form["instances"]} for form in compilation["forms"]]
    assert max(len(a & b) for a, b in combinations(families, 2)) <= blueprint.max_shared_families
    if preset == "booklet":
        assert len(workspace["families"]) == 60
        assert blueprint.total_marks == 55
        pdfs = {}
        for form in compilation["forms"]:
            assert len(form["instances"]) == 20
            assert sum(item["kind"] == "multiple_choice" for item in form["instances"]) == 8
            assert sum(item["kind"] == "numeric" for item in form["instances"]) == 12
            assert form["total_marks"] == 55
            for kind in ("paper", "marking-scheme"):
                response = client.get(f"/api/forms/{form['id']}/{kind}")
                assert response.status_code == 200 and response.content.startswith(b"%PDF-")
                pdfs[(form["id"], kind)] = response.content
                document = pdfium.PdfDocument(response.content)
                try:
                    text = "\n".join(document[i].get_textpage().get_text_range() for i in range(len(document)))
                finally:
                    document.close()
                assert "Bahagian A / Section A" in text and "Bahagian B / Section B" in text
                assert ("Jawapan / Answer:" in text) == (kind == "marking-scheme")
        package = client.get(f"/api/compilations/{compilation['id']}/package")
        assert package.status_code == 200 and package.headers["content-type"] == "application/zip"
        with zipfile.ZipFile(BytesIO(package.content)) as archive:
            manifest = json.loads(archive.read("manifest.json"))
            assert manifest["blueprint"]["total_marks"] == 55
            assert len(manifest["batches"]) == 2 and len(manifest["reserves"]) == 1
            for (form_id, kind), content in pdfs.items():
                folder = "papers" if kind == "paper" else "marking-schemes"
                assert archive.read(f"{folder}/{form_id}-{kind}.pdf") == content
    assert blueprint.max_shared_families == (1 if preset == "national" else 0)
    assert client.get("/api/scenario").json()["scenario"]["issued"]


def test_presets_are_listed_from_the_backend(client):
    listed = client.get("/api/presets").json()
    assert [p["id"] for p in listed] == ["quick", "school", "state", "national", "booklet", "structured"]
    assert all("Synthetic" in p["description"] for p in listed)


def test_create_does_not_change_the_active_scenario(client):
    before = client.get("/api/scenario").json()
    second = create(client, "school", "School")
    assert second["id"].startswith("scn-")
    assert client.get("/api/scenario").json() == before
    listed = client.get("/api/scenarios").json()
    assert [(s["id"], s["active"]) for s in listed] == [("quick", True), (second["id"], False)]
    assert client.post("/api/scenarios", json={"name": "", "preset": "quick"}).status_code == 422
    assert client.post("/api/scenarios", json={"name": "x", "preset": "galaxy"}).status_code == 422
    assert client.post("/api/scenarios/unknown/activate").status_code == 404
    assert client.post("/api/scenarios/unknown/duplicate", json={"name": "x"}).status_code == 404
    assert client.get("/api/scenarios/unknown/network").status_code == 404


def test_activate_switches_the_workspace_and_back(client):
    compilation, incident = issue_with_incident(client)
    original = client.get("/api/scenario").json()
    school = create(client, "school", "School")
    activate(client, school["id"])
    switched = client.get("/api/scenario").json()
    assert switched["scenario"]["id"] == school["id"]
    assert [b["id"] for b in switched["network"]["batches"]] == ["batch-north-wing", "batch-south-wing"]
    assert switched["blueprint"]["sitting"]["paper_code"] == "MATH-SCH-1"
    assert (switched["compilation"], switched["incidents"], switched["deployments"], switched["artifacts"]) == (None, [], [], [])
    assert switched["families"] == original["families"]
    # Scenario A's records are not reachable while B is active.
    form_id = compilation["forms"][0]["id"]
    for path in (f"/api/forms/{form_id}/paper", f"/api/forms/{form_id}/validation-report", f"/api/compilations/{compilation['id']}/manifest",
                 f"/api/incidents/{incident['id']}/evidence/{incident['evidence'][0]['sha256']}"):
        assert client.get(path).status_code == 404, path
    assert client.post(f"/api/incidents/{incident['id']}/confirm", json={"scope": "batch", "target_id": "batch-prk"}).status_code == 404
    activate(client, "quick")
    assert client.get("/api/scenario").json() == original
    assert client.get(f"/api/forms/{form_id}/paper").status_code == 200


def test_a_family_approved_in_one_scenario_is_absent_from_the_other(client):
    other = create(client)
    family = demo_families()[0].model_copy(update={"family_id": "demo.linear.900"})
    with db.lock, db.Session() as session:
        repository.add_family(session, "quick", family)
        session.commit()
    assert "demo.linear.900" in {f["family_id"] for f in client.get("/api/scenario").json()["families"]}
    activate(client, other["id"])
    assert "demo.linear.900" not in {f["family_id"] for f in client.get("/api/scenario").json()["families"]}


def test_reset_of_one_scenario_leaves_the_others_intact(client):
    issue_with_incident(client)
    original = client.get("/api/scenario").json()
    other = create(client)
    activate(client, other["id"])
    # Identical evidence in both scenarios shares one content-addressed file.
    issue_with_incident(client)
    assert client.post("/api/reset").json() == {"status": "reset"}
    reset = client.get("/api/scenario").json()
    assert (reset["compilation"], reset["incidents"], reset["scenario"]["issued"]) == (None, [], False)
    activate(client, "quick")
    assert client.get("/api/scenario").json() == original
    assert files_intact("quick")
    incident = original["incidents"][0]
    assert client.get(f"/api/incidents/{incident['id']}/evidence/{incident['evidence'][0]['sha256']}").content == b"synthetic leaked question"


def test_duplicate_copies_network_blueprint_and_families_only(client):
    blueprint = client.get("/api/scenarios/quick/blueprint").json()
    content = {key: value for key, value in blueprint.items() if key != "version"}
    client.post("/api/scenarios/quick/blueprint", json={**content, "reserve_count": 1}).raise_for_status()
    with db.lock, db.Session() as session:
        repository.add_family(session, "quick", demo_families()[0].model_copy(update={"version": 2}))
        session.commit()
    issue_with_incident(client)
    original = client.get("/api/scenario").json()
    copy = client.post("/api/scenarios/quick/duplicate", json={"name": "Quick copy"}).json()
    assert (copy["name"], copy["preset"], copy["issued"], copy["active"]) == ("Quick copy", "quick", False, False)
    assert client.get("/api/scenario").json() == original
    assert client.get(f"/api/scenarios/{copy['id']}/blueprint/versions").json() == client.get("/api/scenarios/quick/blueprint/versions").json()
    assert client.get(f"/api/scenarios/{copy['id']}/network").json() == client.get("/api/scenarios/quick/network").json()
    with db.Session() as session:
        assert repository.exposure(session, "quick", state.OPEN_STATUSES) != (set(), set())
        assert repository.exposure(session, copy["id"], state.OPEN_STATUSES) == (set(), set())
        assert repository.stored_hashes(session, copy["id"]) == set()
    activate(client, copy["id"])
    copied = client.get("/api/scenario").json()
    def by_version(families):
        return sorted(families, key=lambda f: (f["family_id"], f["version"]))
    assert len(original["families"]) == 25 and by_version(copied["families"]) == by_version(original["families"])
    assert copied["network"] == original["network"] and copied["blueprint"] == original["blueprint"]
    for key in ("drafts", "incidents", "deployments", "recovery_plans", "artifacts"):
        assert copied[key] == [], key
    assert (copied["compilation"], copied["state"]) == (None, None)
    activate(client, "quick")
    assert client.get("/api/scenario").json() == original


def network(client, scenario_id="quick"):
    return client.get(f"/api/scenarios/{scenario_id}/network").json()


def test_network_replacement_accepts_several_batches_per_vault(client):
    edited = network(client)
    edited["batches"][1]["storage_site_id"] = "vault-prk-01"
    edited["batches"].append({"id": "batch-prk-2", "name": "Perak 2", "storage_site_id": "vault-prk-01",
                              "centres": [{"id": "prk-lumut", "name": "Lumut centre", "candidate_count": 300}]})
    assert client.put("/api/scenarios/quick/network", json=edited).json() == edited
    assert network(client) == edited
    workspace = client.get("/api/scenario").json()
    assert workspace["network"]["batches"] == edited["batches"]
    compilation = client.post("/api/compile", json={}).json()
    assert len(compilation["forms"]) == 4 + 2


def _unknown_site(n):
    n["batches"][0]["storage_site_id"] = "vault-nowhere"


def _at_reserve(n):
    n["batches"][0]["storage_site_id"] = "store-reserve"


def _duplicate_centre(n):
    n["batches"][1]["centres"][0]["id"] = n["batches"][0]["centres"][0]["id"]


def _no_candidates(n):
    for centre in n["batches"][0]["centres"]:
        centre["candidate_count"] = 0


def _negative(n):
    n["batches"][0]["centres"][0]["candidate_count"] = -1


def _two_reserves(n):
    n["storage_sites"].append({"id": "store-second", "name": "Second reserve", "kind": "reserve_store", "region": "Perak"})


@pytest.mark.parametrize("change", [_unknown_site, _at_reserve, _duplicate_centre, _no_candidates, _negative, _two_reserves])
def test_invalid_networks_are_rejected_unchanged(client, change):
    before = network(client)
    edited = network(client)
    change(edited)
    response = client.put("/api/scenarios/quick/network", json=edited)
    assert response.status_code == 422
    assert network(client) == before


def test_network_is_fixed_once_papers_are_issued(client):
    client.post("/api/compile", json={}).raise_for_status()
    before = network(client)
    edited = network(client)
    edited["batches"][0]["name"] = "Renamed"
    response = client.put("/api/scenarios/quick/network", json=edited)
    assert response.status_code == 409
    assert response.json()["detail"] == "This scenario has issued papers; duplicate it to change its network"
    assert network(client) == before
    copy = client.post("/api/scenarios/quick/duplicate", json={"name": "Editable"}).json()
    assert client.put(f"/api/scenarios/{copy['id']}/network", json=edited).status_code == 200
    assert client.put("/api/scenarios/unknown/network", json=edited).status_code == 404


GENERATOR = {"seed": 11, "storage_sites": 3, "batches_per_site": 2, "centres_per_batch": 4, "min_candidates": 50, "max_candidates": 900}


def generated(client, name="Generated", **params):
    response = client.post("/api/scenarios", json={"name": name, "preset": "generated", "generator": {**GENERATOR, **params}})
    response.raise_for_status()
    return response.json()


def test_generated_scenarios_are_reproducible_from_their_parameters(client):
    first, second = generated(client), generated(client, "Generated again")
    assert first["preset"] == "generated"
    built = network(client, first["id"])
    assert built == network(client, second["id"])
    assert network(client, generated(client, "Other seed", seed=12)["id"]) != built
    assert [site["id"] for site in built["storage_sites"]] == ["gen-vault-01", "gen-vault-02", "gen-vault-03", "gen-reserve"]
    assert [batch["id"] for batch in built["batches"]][:2] == ["gen-batch-01-01", "gen-batch-01-02"]
    assert built["batches"][0]["centres"][0]["id"] == "gen-centre-01-01-01"
    counts = [centre["candidate_count"] for batch in built["batches"] for centre in batch["centres"]]
    assert len(counts) == 24 and all(50 <= count <= 900 for count in counts)
    assert client.get(f"/api/scenarios/{first['id']}/blueprint").json()["sitting"]["paper_code"] == PRESETS["quick"].blueprint().sitting.paper_code


def test_reset_regenerates_a_generated_network(client):
    scenario = generated(client)
    original = network(client, scenario["id"])
    activate(client, scenario["id"])
    edited = {**original, "batches": original["batches"][:1]}
    client.put(f"/api/scenarios/{scenario['id']}/network", json=edited).raise_for_status()
    client.post("/api/compile", json={}).raise_for_status()
    assert client.post("/api/reset").json() == {"status": "reset"}
    assert network(client, scenario["id"]) == original
    copy = client.post(f"/api/scenarios/{scenario['id']}/duplicate", json={"name": "Copy"}).json()
    activate(client, copy["id"])
    client.put(f"/api/scenarios/{copy['id']}/network", json=edited).raise_for_status()
    client.post("/api/reset").raise_for_status()
    assert network(client, copy["id"]) == original


@pytest.mark.parametrize("body", [
    {"preset": "generated"},
    {"preset": "generated", "generator": {**GENERATOR, "min_candidates": 500, "max_candidates": 100}},
    {"preset": "generated", "generator": {**GENERATOR, "storage_sites": 0}},
    {"preset": "generated", "generator": {**GENERATOR, "batches_per_site": 6}},
    {"preset": "generated", "generator": {**GENERATOR, "seed": -1}},
    {"preset": "generated", "generator": {**GENERATOR, "regions": 2}},
    {"preset": "quick", "generator": GENERATOR},
])
def test_generator_parameters_are_validated(client, body):
    before = client.get("/api/scenarios").json()
    assert client.post("/api/scenarios", json={"name": "Invalid", **body}).status_code == 422
    assert client.get("/api/scenarios").json() == before
