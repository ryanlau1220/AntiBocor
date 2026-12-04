import json
import pytest

AGENT = {"state": {}, "messages": [], "tools": [], "context": []}
RESERVE = {"assumptions": {"reserve_available": True, "reserve_separately_protected": True, "delivery_feasible": True}}
REPLACEMENT = {"assumptions": {"printing_feasible": True, "delivery_feasible": True}}


def test_forensic_report_rejected_when_deployment_changes(client, monkeypatch):
    from antibocor.api import incidents

    client.post("/api/compile", json={}).raise_for_status()
    incident = client.post("/api/evidence", files={"file": ("leak.txt", b"synthetic question", "text/plain")}).json()
    captured = {}

    async def capture_stream(files, view, thread, run, save_file, save, **kwargs):
        captured["save"] = save
        if False:
            yield ""

    monkeypatch.setattr(incidents, "stream_forensics", capture_stream)
    client.post("/api/agents/forensics/run", json={**AGENT, "threadId": "t", "runId": "r", "forwardedProps": {"incident_id": incident["id"]}}).raise_for_status()
    client.post("/api/compile", json={}).raise_for_status()
    with pytest.raises(ValueError, match="changed during analysis"):
        captured["save"]({"fusion": {"lead": None}})
    confirmation = {"scope": "batch", "target_id": "batch-prk"}
    assert client.post(f"/api/incidents/{incident['id']}/impact-preview", json=confirmation).status_code == 409
    assert client.post(f"/api/incidents/{incident['id']}/confirm", json=confirmation).status_code == 409


def test_forensic_report_rejected_when_reserve_is_activated(client, monkeypatch):
    from antibocor.api import incidents

    compilation = client.post("/api/compile", json={}).json()
    reserve = next(form for form in compilation["forms"] if form["is_reserve"])
    def upload():
        return client.post("/api/evidence", files={"file": ("leak.txt", b"synthetic question", "text/plain")}).json()
    first, second = upload(), upload()
    client.post(f"/api/incidents/{first['id']}/confirm", json={"scope": "batch", "target_id": "batch-prk"}).raise_for_status()
    plan = client.post(f"/api/incidents/{first['id']}/plan", json={"reserve_ids": [reserve["id"]]}).json()
    assert plan["status"] == "reserve_available"
    captured = {}
    async def capture_stream(files, view, thread, run, save_file, save, **kwargs):
        captured["save"] = save
        if False:
            yield ""
    monkeypatch.setattr(incidents, "stream_forensics", capture_stream)
    client.post("/api/agents/forensics/run", json={**AGENT, "threadId": "t", "runId": "r", "forwardedProps": {"incident_id": second["id"]}}).raise_for_status()
    client.post(f"/api/recovery-plans/{plan['id']}/apply", json=RESERVE).raise_for_status()
    with pytest.raises(ValueError, match="changed during analysis"):
        captured["save"]({"fusion": {"lead": None}})


def test_forensic_save_serializes_with_another_database_connection(client, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor, TimeoutError
    from sqlalchemy import select
    from antibocor.api import incidents
    from antibocor.persistence import schema
    from antibocor.persistence.db import Session

    client.post("/api/compile", json={}).raise_for_status()
    incident = client.post("/api/evidence", files={"file": ("leak.txt", b"synthetic question", "text/plain")}).json()
    captured = {}
    async def capture_stream(files, view, thread, run, save_file, save, **kwargs):
        captured["save"] = save
        if False:
            yield ""
    monkeypatch.setattr(incidents, "stream_forensics", capture_stream)
    client.post("/api/agents/forensics/run", json={**AGENT, "threadId": "t", "runId": "r", "forwardedProps": {"incident_id": incident["id"]}}).raise_for_status()

    with Session() as other, ThreadPoolExecutor(max_workers=1) as pool:
        state = other.execute(select(schema.ScenarioState).where(schema.ScenarioState.scenario_id == "quick").with_for_update()).scalar_one()
        future = pool.submit(captured["save"], {"fusion": {"lead": None}})
        with pytest.raises(TimeoutError):
            future.result(timeout=0.25)
        state.version += 1
        other.commit()
        with pytest.raises(ValueError, match="changed during analysis"):
            future.result(timeout=5)


def sse(response):
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def analyse(client, text, first_seen=None):
    data = {"first_seen_at": first_seen} if first_seen else {}
    incident = client.post("/api/evidence", files={"file": ("leak.txt", text.encode(), "text/plain")}, data=data).json()
    events = sse(client.post("/api/agents/forensics/run", json={**AGENT, "threadId": "t", "runId": incident["id"], "forwardedProps": {"incident_id": incident["id"]}}))
    assert events[-1]["type"] == "RUN_FINISHED"
    return next(i for i in client.get("/api/scenario").json()["incidents"] if i["id"] == incident["id"])


def active(client, batch):
    return next(f for f in client.get("/api/scenario").json()["active"]["forms"] if f["batch_id"] == batch)


def test_compile_detect_confirm_and_activate_reserve(client):
    compiled = client.post("/api/compile", json={}).json()
    assert compiled["solver_status"] == "OPTIMAL"
    item = active(client, "batch-prk")["instances"][1]
    incident = analyse(client, item["stem"]["en"], "2026-12-03T21:40")
    assert incident["report"]["fusion"]["lead"] == {"type": "instance", "id": item["id"]}
    assert incident["timing"]["position"] == "before_sitting" and incident["timing"]["basis"] == "first_seen"
    assert incident["report"]["basis"] == [{"sha256": incident["evidence"][0]["sha256"], "revision": None}]
    preview = client.post(f"/api/incidents/{incident['id']}/impact-preview", json={"scope": "storage_site", "target_id": "vault-prk-01"}).json()
    assert (preview["affected_candidate_count"], preview["total_candidate_count"]) == (1160, 3560)
    confirm = {"scope": "storage_site", "target_id": "vault-prk-01"}
    assert client.post(f"/api/incidents/{incident['id']}/confirm", json=confirm).json()["status"] == "confirmed"
    assert client.post(f"/api/incidents/{incident['id']}/confirm", json=confirm).status_code == 200
    assert client.post(f"/api/incidents/{incident['id']}/confirm", json={**confirm, "scope": "batch"}).status_code == 409
    unselected = client.post(f"/api/incidents/{incident['id']}/plan", json={}).json()
    assert unselected["status"] == "reserve_selection_required" and len(unselected["eligible_reserve_ids"]) == 2
    reserve_plan = client.post(f"/api/incidents/{incident['id']}/plan", json={"reserve_ids": unselected["eligible_reserve_ids"][:1]}).json()
    assert reserve_plan["status"] == "reserve_available"
    applied = client.post(f"/api/recovery-plans/{reserve_plan['id']}/apply", json=RESERVE).json()
    assert applied["applied"] and client.post(f"/api/recovery-plans/{reserve_plan['id']}/apply", json=RESERVE).json()["applied"]
    assert active(client, "batch-prk")["id"] == reserve_plan["assignments"][0]["reserve_form_id"]
    pdf = client.get(f"/api/forms/{reserve_plan['assignments'][0]['reserve_form_id']}/paper")
    assert pdf.content[:5] == b"%PDF-" and pdf.headers["x-artifact-sha256"]


def test_replacement_then_shortage_then_studio_family_restores_feasibility(client, monkeypatch):
    client.post("/api/compile", json={})
    sgr = active(client, "batch-sgr")
    objective = sgr["instances"][0]["objective_id"]
    first = analyse(client, sgr["instances"][0]["stem"]["ms"])
    client.post(f"/api/incidents/{first['id']}/confirm", json={"scope": "family", "target_id": sgr["instances"][0]["family_id"]})
    replacement = client.post(f"/api/incidents/{first['id']}/recompile").json()
    assert replacement["status"] == "recompilation_available"
    assert client.post(f"/api/recovery-plans/{replacement['id']}/apply", json={}).status_code == 422
    assert client.post(f"/api/recovery-plans/{replacement['id']}/apply", json=REPLACEMENT).json()["applied"]
    sbh = active(client, "batch-sbh")
    family = next(i["family_id"] for i in sbh["instances"] if i["objective_id"] == objective)
    second = analyse(client, "Synthetic excerpt reported by a teacher.")
    client.post(f"/api/incidents/{second['id']}/confirm", json={"scope": "family", "target_id": family})
    short = client.post(f"/api/incidents/{second['id']}/recompile").json()
    assert short["status"] == "intervention_required" and short["shortages"][0]["objective_id"] == objective

    from tests.test_studio import GOOD, fake_model
    good = {**GOOD, "source_chunk_ids": ["sec-1-linear"], "answer": {"name": "x", "min": 1, "max": 9, "step": 1, "unit": "RM", "label_ms": "harga pen", "label_en": "price of the pen"},
            "givens": [{"name": "n", "min": 2, "max": 6, "step": 1, "unit": None, "label_ms": "bilangan buku", "label_en": "number of notebooks"},
                       {"name": "p", "min": 2, "max": 9, "step": 1, "unit": "RM", "label_ms": "harga buku", "label_en": "price of each notebook"}],
            "computed": [{"name": "t", "expression": "n*p + x", "unit": "RM", "label_ms": "jumlah bayaran", "label_en": "total paid", "shown": True}], "relation": "n*p + x = t",
            "steps": [{"expression": "n*p", "marks": 1, "label_ms": "harga buku nota", "label_en": "cost of the notebooks"},
                      {"expression": "t - n*p", "marks": 2, "label_ms": "tolak harga buku nota", "label_en": "subtract the cost of the notebooks"}],
            "context_ms": "Siti membeli {n} buku nota dengan harga RM{p} sebuah dan sebatang pen. Dia membayar RM{t}.",
            "context_en": "Siti buys {n} notebooks at RM{p} each and one pen. She pays RM{t}."}
    fake_model(monkeypatch, iter([good]))
    events = sse(client.post("/api/agents/studio/run", json={**AGENT, "threadId": "t", "runId": "r", "forwardedProps": {"objective_id": objective}}))
    assert events[-1]["type"] == "RUN_FINISHED" and any(e["type"] == "ACTIVITY_SNAPSHOT" for e in events)
    assert events[-1]["result"]["status"] == "validated"
    assert client.post(f"/api/drafts/{events[-1]['result']['draft_id']}/approve", json={"version": 1}).json()["approval_status"] == "approved"
    retry = client.post(f"/api/incidents/{second['id']}/recompile").json()
    assert retry["status"] == "recompilation_available"
    assert any(i["family_id"].startswith("ai.") for i in retry["replacement_compilation"]["forms"][0]["instances"])


def test_after_sitting_recommends_resit_scope_and_rejects_stale_plans(client):
    client.post("/api/compile", json={})
    item = active(client, "batch-sbh")["instances"][0]
    incident = analyse(client, item["stem"]["en"], "2026-12-03T10:00")
    client.post(f"/api/incidents/{incident['id']}/confirm", json={"scope": "instance", "target_id": item["id"], "sitting_status": "sat"})
    resit = client.post(f"/api/incidents/{incident['id']}/plan", json={}).json()
    assert resit["status"] == "resit_scope" and resit["affected_candidate_count"] == 760
    resit_sitting = {"paper_code": "MATH-RESIT", "starts_at": "2026-12-15T08:00:00+08:00", "ends_at": "2026-12-15T10:30:00+08:00"}
    stale = client.post(f"/api/incidents/{incident['id']}/recompile", json={"sitting": resit_sitting}).json()
    other = analyse(client, active(client, "batch-prk")["instances"][0]["stem"]["en"])
    client.post(f"/api/incidents/{other['id']}/confirm", json={"scope": "batch", "target_id": "batch-prk"})
    reserves = client.post(f"/api/incidents/{other['id']}/plan", json={}).json()["eligible_reserve_ids"]
    activation = client.post(f"/api/incidents/{other['id']}/plan", json={"reserve_ids": reserves[:1]}).json()
    client.post(f"/api/recovery-plans/{activation['id']}/apply", json=RESERVE).raise_for_status()
    assert client.post(f"/api/recovery-plans/{stale['id']}/apply", json=REPLACEMENT).status_code == 409


def test_infeasible_compile_publishes_nothing_and_evidence_is_validated(client):
    blueprint = client.get("/api/scenario").json()["blueprint"]
    content = {key: value for key, value in blueprint.items() if key != "version"}
    assert client.post("/api/scenarios/quick/blueprint", json={**content, "reserve_count": 5}).status_code == 200
    response = client.post("/api/compile", json={})
    assert response.status_code == 422 and response.json()["detail"]["shortages"]
    assert client.get("/api/scenario").json()["compilation"] is None
    assert client.post("/api/scenarios/quick/blueprint", json=content).json()["reserve_count"] == 2
    assert client.post("/api/evidence", files={"file": ("x.txt", b"text", "text/plain")}).status_code == 409
    client.post("/api/compile", json={})
    assert client.post("/api/evidence", files={"file": ("x.gif", b"GIF89a", "image/gif")}).status_code == 422
    assert client.post("/api/evidence", files={"file": ("x.txt", b"text", "text/plain")}, data={"first_seen_at": "2999-01-01T00:00"}).status_code == 422


def test_compile_leaves_out_the_requested_families(client):
    compilation = client.post("/api/compile", json={"excluded_family_ids": ["demo.motion.001"]}).json()
    used = {item["family_id"] for form in compilation["forms"] for item in form["instances"]}
    assert {f"demo.motion.00{n}" for n in range(2, 7)} <= used and "demo.motion.001" not in used
    assert client.post("/api/compile", json={"excluded_family_ids": ["demo.motion.001", "demo.motion.002"]}).status_code == 422


def test_resit_keeps_its_own_sitting_and_subsequent_timing_is_not_misreported(client):
    from io import BytesIO
    import pdfplumber

    compiled = client.post("/api/compile", json={}).json()
    original = compiled["blueprint"]["sitting"]
    item = active(client, "batch-sbh")["instances"][0]
    incident = client.post("/api/evidence", files={"file": ("leak.txt", item["stem"]["en"].encode(), "text/plain")}).json()
    confirmation = {"scope": "instance", "target_id": item["id"], "sitting_status": "sat"}
    client.post(f"/api/incidents/{incident['id']}/confirm", json=confirmation).raise_for_status()
    assert client.post(f"/api/incidents/{incident['id']}/recompile").status_code == 422
    invalid = {"paper_code": "MATH-RESIT", "starts_at": "2026-12-13T08:00:00+08:00", "ends_at": "2026-12-13T10:30:00+08:00"}
    assert client.post(f"/api/incidents/{incident['id']}/recompile", json={"sitting": invalid}).status_code == 422
    schedule = {"paper_code": "MATH-RESIT", "starts_at": "2026-12-15T08:00:00+08:00", "ends_at": "2026-12-15T10:30:00+08:00"}
    response = client.post(f"/api/incidents/{incident['id']}/recompile", json={"sitting": schedule})
    assert response.status_code == 200, response.text
    plan = response.json()
    assert plan["replacement_compilation"]["blueprint"]["sitting"] == schedule
    client.post(f"/api/recovery-plans/{plan['id']}/apply", json=REPLACEMENT).raise_for_status()
    replacement_id = plan["assignments"][0]["replacement_form_id"]
    scenario = client.get("/api/scenario").json()
    assert scenario["active_sittings"][replacement_id] == schedule
    other_primary = next(form for form in scenario["active"]["forms"] if form["batch_id"] == "batch-prk")
    remaining_reserve = next(form for form in scenario["active"]["forms"] if form["is_reserve"])
    assert scenario["active_sittings"][other_primary["id"]] == original
    assert scenario["active_sittings"][remaining_reserve["id"]] == original
    with pdfplumber.open(BytesIO(client.get(f"/api/forms/{replacement_id}/paper").content)) as pdf:
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    assert "MATH-RESIT" in text and "15 Dec 2026" in text
    assert client.get(f"/api/compilations/{compiled['id']}/manifest").json()["compilation"]["blueprint"]["sitting"] == original
    new_item = active(client, "batch-sbh")["instances"][0]
    later = client.post("/api/evidence", files={"file": ("later.txt", new_item["stem"]["en"].encode(), "text/plain")}).json()
    assert later["timing"]["position"] == "undetermined"
    assert later["timing"]["sitting_starts_at"] is None
    assert (later["timing"]["first_seen_at"], later["timing"]["basis"], later["report"]) == (None, "submitted", None)
    client.post(f"/api/incidents/{later['id']}/confirm", json={"scope": "instance", "target_id": new_item["id"], "sitting_status": "not_yet_sat"}).raise_for_status()
    reserve = client.post(f"/api/incidents/{later['id']}/plan", json={}).json()
    assert reserve["status"] == "intervention_required" and not reserve["eligible_reserve_ids"]
    replacement = client.post(f"/api/incidents/{later['id']}/recompile").json()
    assert replacement["status"] == "recompilation_available"
    assert replacement["replacement_compilation"]["blueprint"]["sitting"] == schedule
