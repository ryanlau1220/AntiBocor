import json

AGENT = {"state": {}, "messages": [], "tools": [], "context": []}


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
    assert incident["timing"]["position"] == "before_sitting"
    preview = client.post(f"/api/incidents/{incident['id']}/impact-preview", json={"scope": "storage_site", "target_id": "vault-prk-01"}).json()
    assert (preview["affected_candidate_count"], preview["total_candidate_count"]) == (1160, 3560)
    confirm = {"scope": "storage_site", "target_id": "vault-prk-01"}
    assert client.post(f"/api/incidents/{incident['id']}/confirm", json=confirm).json()["status"] == "confirmed"
    assert client.post(f"/api/incidents/{incident['id']}/confirm", json=confirm).status_code == 200
    assert client.post(f"/api/incidents/{incident['id']}/confirm", json={**confirm, "scope": "batch"}).status_code == 409
    unprotected = client.post(f"/api/incidents/{incident['id']}/plan", json={}).json()
    assert unprotected["status"] == "intervention_required" and len(unprotected["eligible_reserve_ids"]) == 2
    reserve_plan = client.post(f"/api/incidents/{incident['id']}/plan", json={"independently_protected_reserve_ids": unprotected["eligible_reserve_ids"][:1]}).json()
    assert reserve_plan["status"] == "reserve_available"
    applied = client.post(f"/api/recovery-plans/{reserve_plan['id']}/apply", json={}).json()
    assert applied["applied"] and client.post(f"/api/recovery-plans/{reserve_plan['id']}/apply", json={}).json()["applied"]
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
    assert client.post(f"/api/recovery-plans/{replacement['id']}/apply", json={"printing_feasible": True}).json()["applied"]
    sbh = active(client, "batch-sbh")
    family = next(i["family_id"] for i in sbh["instances"] if i["objective_id"] == objective)
    second = analyse(client, "Synthetic excerpt reported by a teacher.")
    client.post(f"/api/incidents/{second['id']}/confirm", json={"scope": "family", "target_id": family})
    short = client.post(f"/api/incidents/{second['id']}/recompile").json()
    assert short["status"] == "intervention_required" and short["shortages"][0]["objective_id"] == objective

    from tests.test_studio import GOOD, fake_model
    good = {**GOOD, "source_chunk_ids": ["sec-1-linear"], "answer": {"name": "x", "min": 1, "max": 9, "step": 1},
            "givens": [{"name": "n", "min": 2, "max": 6, "step": 1}, {"name": "p", "min": 2, "max": 9, "step": 1}],
            "computed": [{"name": "t", "expression": "n*p + x"}], "relation": "n*p + x = t",
            "stem_ms": "Siti membeli {n} buku nota dengan harga RM{p} sebuah dan sebatang pen. Dia membayar RM{t}. Hitung harga, dalam RM, pen itu.",
            "stem_en": "Siti buys {n} notebooks at RM{p} each and one pen. She pays RM{t}. Calculate the price, in RM, of the pen."}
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
    stale = client.post(f"/api/incidents/{incident['id']}/recompile").json()
    other = analyse(client, active(client, "batch-prk")["instances"][0]["stem"]["en"])
    client.post(f"/api/incidents/{other['id']}/confirm", json={"scope": "batch", "target_id": "batch-prk"})
    reserves = client.post(f"/api/incidents/{other['id']}/plan", json={}).json()["eligible_reserve_ids"]
    activation = client.post(f"/api/incidents/{other['id']}/plan", json={"independently_protected_reserve_ids": reserves[:1]}).json()
    client.post(f"/api/recovery-plans/{activation['id']}/apply", json={})
    assert client.post(f"/api/recovery-plans/{stale['id']}/apply", json={"printing_feasible": True}).status_code == 409


def test_infeasible_compile_publishes_nothing_and_evidence_is_validated(client):
    response = client.post("/api/compile", json={"reserve_count": 5})
    assert response.status_code == 422 and response.json()["detail"]["shortages"]
    assert client.get("/api/scenario").json()["compilation"] is None
    assert client.post("/api/evidence", files={"file": ("x.txt", b"text", "text/plain")}).status_code == 409
    client.post("/api/compile", json={})
    assert client.post("/api/evidence", files={"file": ("x.gif", b"GIF89a", "image/gif")}).status_code == 422
    assert client.post("/api/evidence", files={"file": ("x.txt", b"text", "text/plain")}, data={"first_seen_at": "2999-01-01T00:00"}).status_code == 422
