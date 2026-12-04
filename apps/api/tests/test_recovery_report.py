from datetime import datetime, timedelta

from tests.test_api import AGENT, RESERVE, active, sse
from tests.test_recovery_assumptions import reserve_plan, unchanged


def test_analysis_time_is_recorded_separately_from_upload(client, monkeypatch):
    from antibocor.api import incidents
    client.post("/api/compile", json={}).raise_for_status()
    stem = active(client, "batch-prk")["instances"][0]["stem"]["en"]
    uploaded = client.post("/api/evidence", files={"file": ("leak.txt", stem.encode(), "text/plain")}).json()
    analysed = datetime.fromisoformat(uploaded["created_at"]) + timedelta(minutes=7)
    monkeypatch.setattr(incidents, "now", lambda: analysed)
    events = sse(client.post("/api/agents/forensics/run", json={**AGENT, "threadId": "t", "runId": "r", "forwardedProps": {"incident_id": uploaded["id"]}}))
    assert events[-1]["type"] == "RUN_FINISHED"
    incident = next(i for i in client.get("/api/scenario").json()["incidents"] if i["id"] == uploaded["id"])
    assert incident["analysed_at"] == analysed.isoformat() and incident["analysed_at"] != incident["created_at"]


def test_report_records_scope_assumptions_and_uncertainty_without_changing_anything(client):
    plan = reserve_plan(client)
    applied = client.post(f"/api/recovery-plans/{plan['id']}/apply", json=RESERVE).json()
    before = unchanged(client)
    response = client.get(f"/api/incidents/{plan['incident_id']}/report")
    assert response.status_code == 200 and response.headers["content-type"] == "text/markdown; charset=utf-8"
    assert response.headers["content-disposition"] == f'attachment; filename="{plan["incident_id"]}-report.md"'
    text = response.text
    assert "storage site" in text and "vault-prk-01" in text and "## Assumptions and uncertainty" in text
    assert f"Operator confirmed at {applied['confirmed_assumptions']['at']}" in text and applied["assignments"][0]["reserve_form_id"] in text
    assert unchanged(client) == before
    assert client.get("/api/incidents/incident-missing/report").status_code == 404
