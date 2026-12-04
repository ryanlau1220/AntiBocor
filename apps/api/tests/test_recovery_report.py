from datetime import datetime, timedelta

from tests.test_api import AGENT, active, sse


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
