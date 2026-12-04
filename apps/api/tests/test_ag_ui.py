import asyncio
import json

from antibocor.agent_ui import forensics, studio
from antibocor.compiler.fixtures import demo_request
from antibocor.compiler.service import compile_exam
from antibocor.studio import StudioError
from tests.test_a2ui_review import draft


def frames(stream):
    async def collect():
        return [json.loads(frame.removeprefix("data: ").strip()) async for frame in stream]
    return asyncio.run(collect())


def test_studio_stream_reports_real_steps_and_emits_a2ui_activity():
    saved = []

    async def run():
        yield {"type": "step", "name": "retrieve_sources", "status": "started"}
        yield {"type": "step", "name": "retrieve_sources", "status": "finished", "chunks": ["sec-2-variation"]}
        yield {"type": "result", "draft": draft()}
    events = frames(studio.stream_studio(run, "thread", "run", saved.append))
    types = [e["type"] for e in events]
    assert types[0] == "RUN_STARTED" and types[-1] == "RUN_FINISHED"
    assert "ACTIVITY_SNAPSHOT" in types and saved and saved[0].id == "draft-1"
    assert types.index("ACTIVITY_SNAPSHOT") > types.index("STEP_FINISHED")
    assert any(e["type"] == "CUSTOM" and e["value"]["chunks"] == ["sec-2-variation"] for e in events)
    assert events[-1]["result"] == {"draft_id": "draft-1", "status": "validated"}


def test_review_stream_delivers_the_current_version_as_an_activity_snapshot():
    events = frames(studio.stream_review(draft(), "thread", "run"))
    assert [e["type"] for e in events] == ["RUN_STARTED", "STEP_STARTED", "STEP_FINISHED", "ACTIVITY_SNAPSHOT", "STATE_SNAPSHOT", "RUN_FINISHED"]
    assert events[1]["stepName"] == events[2]["stepName"] == "compose_review_surface" and events[3]["activityType"] == "a2ui-surface"
    assert events[4]["snapshot"] == {"phase": "awaiting_examiner_review", "draft_id": "draft-1", "version": 1, "status": "validated"}
    assert events[-1]["result"] == {"draft_id": "draft-1", "version": 1, "status": "validated"}
    assert frames(studio.stream_review(draft("approved"), "thread", "run"))[4]["snapshot"]["phase"] == "approved"


def test_review_stream_fails_without_finishing(monkeypatch):
    def broken(draft):
        raise ValueError("contract")
    monkeypatch.setattr(studio, "review_event", broken)
    events = frames(studio.stream_review(draft(), "thread", "run"))
    assert events[-1] == {"type": "RUN_ERROR", "message": "The review surface could not be composed.", "code": "ValueError"}
    assert "RUN_FINISHED" not in [e["type"] for e in events]


def test_studio_stream_fails_without_finishing_when_saving_fails():
    async def run():
        yield {"type": "result", "draft": draft()}

    def fail(_):
        raise OSError("disk")
    types = [e["type"] for e in frames(studio.stream_studio(run, "thread", "run", fail))]
    assert types[-1] == "RUN_ERROR" and "RUN_FINISHED" not in types


def test_studio_stream_reports_actionable_errors():
    async def run():
        raise StudioError("embedding_unavailable", "The local embedding model bge-m3 is unavailable.")
        yield
    events = frames(studio.stream_studio(run, "thread", "run", lambda _: None))
    assert events[-1] == {"type": "RUN_ERROR", "message": "The local embedding model bge-m3 is unavailable.", "code": "embedding_unavailable"}


def test_forensics_stream_emits_actual_steps_and_saves_report(monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:1")
    saved = []
    events = frames(forensics.stream_forensics(b"Selesaikan persamaan linear berikut.", "text/plain", compile_exam(demo_request()), "thread", "run", saved.append))
    steps = [e["stepName"] for e in events if e["type"] == "STEP_FINISHED"]
    assert steps == ["read_text", "match_channels", "semantic_retrieval", "fuse_evidence", "save_report"]
    assert saved and set(saved[0]) == {"extraction", "semantic", "fusion"} and events[-1]["type"] == "RUN_FINISHED"
    assert events[-1]["result"] == {"lead": saved[0]["fusion"]["lead"]}


def test_forensics_stream_reports_actionable_stale_view(monkeypatch):
    monkeypatch.setattr(forensics, "analyse", lambda *_: iter([{"type": "result", "report": {"fusion": {"lead": None}}}]))
    def stale(_):
        raise forensics.StaleForensicAnalysis("internal detail")
    events = frames(forensics.stream_forensics(b"text", "text/plain", None, "thread", "run", stale))
    assert events[-1] == {"type": "RUN_ERROR", "code": "stale_view", "message": "Papers or the incident changed during analysis. Run the investigation again."}
    assert "RUN_FINISHED" not in [event["type"] for event in events]
