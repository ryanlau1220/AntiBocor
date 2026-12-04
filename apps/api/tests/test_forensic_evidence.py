"""Several evidence files per incident, OCR revisions and recovery from failed reads (text evidence for speed)."""
import json
from datetime import datetime

from antibocor.domain.models import MYT, Sitting
from antibocor.forensics import pipeline
from antibocor.forensics.evidence import timing
from tests.test_api import AGENT, active, sse

PNG = ("broken.png", b"not really a png", "image/png")


def upload(client, text, name="leak.txt", **data):
    response = client.post("/api/evidence", files={"file": (name, text.encode(), "text/plain")}, data=data)
    assert response.status_code == 200, response.text
    return response.json()


def add(client, incident_id, file, **data):
    return client.post(f"/api/incidents/{incident_id}/evidence", files={"file": file}, data=data)


def run(client, incident_id):
    return sse(client.post("/api/agents/forensics/run", json={**AGENT, "threadId": "t", "runId": incident_id, "forwardedProps": {"incident_id": incident_id}}))


def stored(client, incident_id):
    return next(i for i in client.get("/api/scenario").json()["incidents"] if i["id"] == incident_id)


def step_results(events, step):
    return [e["value"] for e in events if e["type"] == "CUSTOM" and e["value"]["step"] == step]


def test_two_files_fuse_into_two_leads_over_the_lexical_channels(client):
    client.post("/api/compile", json={}).raise_for_status()
    prk, sbh = active(client, "batch-prk")["instances"][1], active(client, "batch-sbh")["instances"][2]
    incident = upload(client, prk["stem"]["en"])
    added = add(client, incident["id"], ("second.txt", sbh["stem"]["en"].encode(), "text/plain"))
    assert added.status_code == 200 and added.json()["duplicate"] is False and len(added.json()["incident"]["evidence"]) == 2
    events = run(client, incident["id"])
    assert events[-1]["type"] == "RUN_FINISHED" and events[-1]["result"]["degraded"] == ["semantic"]
    assert step_results(events, "semantic_retrieval")[0]["errors"]
    report = stored(client, incident["id"])["report"]
    leads = [report["fusion"]["lead"], *report["fusion"]["other_leads"]]
    assert {"type": "instance", "id": prk["id"]} in leads and {"type": "instance", "id": sbh["id"]} in leads
    assert report["semantic"]["status"] == "unavailable"
    assert report["basis"] == [{"sha256": item["sha256"], "revision": None} for item in added.json()["incident"]["evidence"]]
    assert {line["file"] for line in report["extraction"]["lines"]} == {0, 1} and report["extraction"]["chosen_pass"] is None


def test_same_bytes_again_are_another_submission_with_separate_times(client):
    client.post("/api/compile", json={}).raise_for_status()
    incident = upload(client, "Synthetic excerpt reported by a teacher.")
    assert incident["timing"]["first_seen_at"] is None and incident["timing"]["basis"] == "submitted" and incident["timing"]["reported_position"] is None
    again = add(client, incident["id"], ("forwarded.txt", b"Synthetic excerpt reported by a teacher.", "text/plain"), reported_posted_at="2026-12-03T21:40").json()
    assert again["duplicate"] is True and again["sha256"] == incident["evidence"][0]["sha256"]
    [file] = again["incident"]["evidence"]
    assert [s["filename"] for s in file["submissions"]] == ["leak.txt", "forwarded.txt"]
    for record in (file["timing"], again["incident"]["timing"]):
        assert record["first_seen_at"] is None and record["basis"] == "submitted"
        assert record["reported_posted_at"].startswith("2026-12-03T21:40") and record["reported_position"] == "before_sitting"
        assert record["position"] == incident["timing"]["position"]


def test_reported_time_never_changes_the_position():
    sitting = Sitting(paper_code="P", starts_at=datetime(2026, 12, 14, 8, 0, tzinfo=MYT), ends_at=datetime(2026, 12, 14, 10, 30, tzinfo=MYT))
    submitted, reported = datetime(2026, 12, 20, 9, 0, tzinfo=MYT), datetime(2026, 12, 13, 9, 0, tzinfo=MYT)
    placed = timing(None, submitted, reported, [sitting])
    assert (placed["position"], placed["basis"], placed["reported_position"]) == ("after_sitting", "submitted", "before_sitting")
    assert timing(datetime(2026, 12, 14, 9, 0, tzinfo=MYT), submitted, None, [sitting])["position"] == "during_sitting"
    other = sitting.model_copy(update={"starts_at": datetime(2026, 12, 15, 8, 0, tzinfo=MYT)})
    assert {k: v for k, v in timing(None, submitted, reported, [sitting, other]).items() if k != "submitted_at"} == {
        "first_seen_at": None, "reported_posted_at": reported.isoformat(), "sitting_starts_at": None, "sitting_ends_at": None,
        "position": "undetermined", "basis": "submitted", "reported_position": "undetermined"}


def test_times_after_the_submission_are_rejected(client):
    client.post("/api/compile", json={}).raise_for_status()
    file = {"file": ("x.txt", b"text", "text/plain")}
    assert client.post("/api/evidence", files=file, data={"reported_posted_at": "2999-01-01T00:00"}).status_code == 422
    incident = upload(client, "text")
    assert add(client, incident["id"], file["file"], first_seen_at="2999-01-01T00:00").status_code == 422
    assert add(client, incident["id"], file["file"], reported_posted_at="2999-01-01T00:00").status_code == 422
    assert add(client, incident["id"], file["file"], first_seen_at="yesterday").status_code == 422


def test_no_evidence_is_added_after_confirmation(client):
    client.post("/api/compile", json={}).raise_for_status()
    incident = upload(client, "Synthetic excerpt reported by a teacher.")
    client.post(f"/api/incidents/{incident['id']}/confirm", json={"scope": "batch", "target_id": "batch-prk"}).raise_for_status()
    assert add(client, incident["id"], ("later.txt", b"more", "text/plain")).status_code == 409
    confirmed = stored(client, incident["id"])
    assert len(confirmed["evidence"]) == 1 and confirmed["decisions"][0]["evidence"] == []


def test_new_evidence_blocks_confirmation_until_the_analysis_runs_again(client):
    client.post("/api/compile", json={}).raise_for_status()
    item = active(client, "batch-prk")["instances"][1]
    incident = upload(client, item["stem"]["en"])
    assert run(client, incident["id"])[-1]["type"] == "RUN_FINISHED"
    second = add(client, incident["id"], ("second.txt", b"Synthetic excerpt reported by a teacher.", "text/plain")).json()
    confirmation = {"scope": "instance", "target_id": item["id"]}
    for route in ("impact-preview", "confirm"):
        response = client.post(f"/api/incidents/{incident['id']}/{route}", json=confirmation)
        assert response.status_code == 409 and "run the analysis again" in response.json()["detail"]
    assert run(client, incident["id"])[-1]["type"] == "RUN_FINISHED"
    assert client.post(f"/api/incidents/{incident['id']}/impact-preview", json=confirmation).status_code == 200
    confirmed = client.post(f"/api/incidents/{incident['id']}/confirm", json=confirmation).json()
    assert confirmed["decisions"][0]["evidence"] == [f["sha256"] for f in second["incident"]["evidence"]]


def test_revision_keeps_the_raw_extraction_and_rerun_reuses_the_ocr(client, monkeypatch):
    client.post("/api/compile", json={}).raise_for_status()
    item = active(client, "batch-prk")["instances"][1]
    incident = upload(client, f"Forwarded from a group chat\n{item['stem']['en']}")
    sha256 = incident["evidence"][0]["sha256"]
    url = f"/api/incidents/{incident['id']}/evidence/{sha256}/revisions"
    assert client.post(url, json={"edits": [{"line": 0, "text": "x"}]}).status_code == 409
    assert run(client, incident["id"])[-1]["type"] == "RUN_FINISHED"
    raw = json.dumps(stored(client, incident["id"])["evidence"][0]["extraction"], sort_keys=True)
    assert client.post(url, json={"edits": [{"line": 2, "text": "x"}]}).status_code == 422
    assert client.post(url, json={"edits": [{"line": 0, "text": "Forwarded from a group chat"}], "added": [" "]}).status_code == 422
    revised = client.post(url, json={"edits": [{"line": 0, "text": "Forwarded from a teacher"}], "added": ["Page 1"]})
    assert revised.status_code == 200
    [revision] = revised.json()["evidence"][0]["revisions"]
    assert (revision["number"], revision["edits"], revision["added"]) == (1, [{"line": 0, "original": "Forwarded from a group chat", "text": "Forwarded from a teacher"}], ["Page 1"])
    assert json.dumps(revised.json()["evidence"][0]["extraction"], sort_keys=True) == raw
    assert client.post(f"/api/incidents/{incident['id']}/impact-preview", json={"scope": "instance", "target_id": item["id"]}).status_code == 409
    calls = []
    original = pipeline.extract_steps
    monkeypatch.setattr(pipeline, "extract_steps", lambda *args: calls.append(args) or original(*args))
    events = run(client, incident["id"])
    assert events[-1]["type"] == "RUN_FINISHED" and calls == [] and "read_evidence_file" not in {e.get("stepName") for e in events}
    after = stored(client, incident["id"])
    lines = after["report"]["extraction"]["lines"]
    assert (lines[0]["text"], lines[0]["revised"], lines[1]["revised"]) == ("Forwarded from a teacher", True, False)
    assert (lines[-1]["text"], lines[-1]["revised"], lines[-1]["box"], lines[-1]["score"]) == ("Page 1", True, None, None)
    assert after["report"]["basis"] == [{"sha256": sha256, "revision": 1}]
    assert after["report"]["fusion"]["lead"] == {"type": "instance", "id": item["id"]}
    assert json.dumps(after["evidence"][0]["extraction"], sort_keys=True) == raw
    assert client.post(f"/api/incidents/{incident['id']}/impact-preview", json={"scope": "instance", "target_id": item["id"]}).status_code == 200


def test_a_failed_file_does_not_stop_the_others(client):
    client.post("/api/compile", json={}).raise_for_status()
    item = active(client, "batch-prk")["instances"][1]
    incident = upload(client, item["stem"]["en"])
    assert add(client, incident["id"], PNG).status_code == 200
    events = run(client, incident["id"])
    assert events[-1]["type"] == "RUN_FINISHED"
    assert any(result.get("errors") == ["broken.png: Invalid or oversized image"] for result in step_results(events, "read_evidence_file"))
    after = stored(client, incident["id"])
    good, bad = after["evidence"]
    assert (good["analysis_status"], bad["analysis_status"], bad["failure_reason"], bad["extraction"]) == ("completed", "failed", "Invalid or oversized image", None)
    assert after["report"]["basis"] == [{"sha256": good["sha256"], "revision": None}]
    assert after["report"]["fusion"]["lead"] == {"type": "instance", "id": item["id"]}


def test_no_readable_file_ends_the_run_without_a_report(client):
    client.post("/api/compile", json={}).raise_for_status()
    incident = client.post("/api/evidence", files={"file": PNG}).json()
    events = run(client, incident["id"])
    assert events[-1]["type"] == "RUN_ERROR" and events[-1]["code"] == "extraction_failed" and "broken.png" in events[-1]["message"]
    after = stored(client, incident["id"])
    assert after["report"] is None and after["evidence"][0]["analysis_status"] == "failed"
