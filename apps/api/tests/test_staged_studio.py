"""Staged authoring: the server issues requests and validates results; a deterministic fake browser stands in for the GPU worker.

No real model runs here. The fake browser returns canned raw text for each request, which is exactly what a real client would send:
untrusted text plus a self-reported model descriptor.
"""
from datetime import datetime, timedelta, timezone
import json

import pytest

from antibocor.persistence import db, repository
from antibocor.studio import runs
from antibocor.studio.local import author
from tests.test_api import AGENT, sse
from tests.test_guided_studio import INTENT, WORDING
from tests.test_studio import drain, fake_model
from antibocor.compiler.fixtures import OBJECTIVES, demo_families
from antibocor.studio.sources import DEFAULT_SOURCE

MODEL = {"id": "Qwen3-4B-q4f16_1-MLC", "runtime": "webllm-webgpu", "revision": "fake-test-revision"}
INTENT_LINEAR = {**INTENT, "pattern": "linear_count", "item_ms": "tiket", "item_en": "ticket"}
WORDING_LINEAR = {"context_ms": "Sebuah dewan menjual tiket untuk acara.", "context_en": "A venue sells tickets for an event."}


@pytest.fixture(autouse=True)
def staged(client, monkeypatch):
    fake_model(monkeypatch, iter([]))  # embeddings and the model digest only; the browser generates
    runs.store.clear()
    yield
    runs.store.clear()


def result(request: dict, payload, **overrides) -> dict:
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return {"run_id": request["run_id"], "stage": request["stage"], "attempt": request["attempt"], "text": text, "model": MODEL, "latency_ms": 1234,
            "prompt_tokens": 800, "output_tokens": 90, "error": None, **overrides}


def start(client, **props):
    response = client.post("/api/studio/runs", json={"objective_id": "relations.variation", **props})
    assert response.status_code == 200, response.text
    return response.json()


def send(client, run: dict, payload, **overrides):
    return client.post(f"/api/studio/runs/{run['run_id']}/result", json=result(run["request"], payload, **overrides))


def finish(client, intent=INTENT, wording=WORDING, **props) -> dict:
    run = start(client, **props)
    run = send(client, run, intent).json()
    assert run["status"] == "awaiting_client" and run["stage"] == "wording", run
    return send(client, run, wording).json()


def test_a_run_issues_typed_requests_and_saves_the_validated_draft(client):
    run = start(client, brief="Find the price of one sheet.")
    request = run["request"]
    assert run["status"] == "awaiting_client" and run["stage"] == "intent" and request["attempt"] == 1 and request["run_id"] == run["run_id"]
    assert request["json_schema"]["properties"]["pattern"]["enum"] == ["variation_price", "variation_direct", "variation_inverse", "unsupported"]
    assert request["max_tokens"] == 240 and request["temperature"] == 0.2 and 0 <= request["seed"] < 2**31
    assert datetime.fromisoformat(request["expires_at"]) > datetime.now(timezone.utc) and "Find the price of one sheet." in request["prompt"]
    assert run["scenario_generation"] == 0 and run["retrieved_chunk_ids"] == ["sec-2-variation"] and run["schema_version"] == 1 and run["family_id"] == "ai.variation.001"
    run = send(client, run, INTENT).json()
    assert run["stage"] == "wording" and run["request"]["attempt"] == 2 and "Malay item noun: helaian" in run["request"]["prompt"]
    run = send(client, run, WORDING).json()
    assert run["status"] == "completed" and run["request"] is None and run["stage"] is None and run["draft_status"] == "validated"
    assert [(r["stage"], r["attempt"], r["errors"]) for r in run["results"]] == [("intent", 1, []), ("wording", 2, [])]
    draft = client.get(f"/api/drafts/{run['draft_id']}").json()
    assert draft["status"] == "validated" and draft["family_id"] == run["family_id"]
    assert [a["provenance"] for a in draft["attempts"]] == ["client_reported"] * 2
    assert draft["attempts"][0]["model"] == "webllm-webgpu:Qwen3-4B-q4f16_1-MLC" and draft["attempts"][0]["model_digest"] == "fake-test-revision"
    assert json.loads(draft["attempts"][1]["output"]) == WORDING and draft["attempts"][1]["latency_ms"] == 1234
    # The server decides everything else: approval is a separate examiner action on the saved draft.
    approved = client.post(f"/api/drafts/{draft['id']}/approve", json={"version": 1})
    assert approved.status_code == 200 and approved.json()["approval_status"] == "approved"


def test_webllm_empty_thinking_prefix_is_recorded_and_nonempty_reasoning_is_rejected(client):
    prefix = "<think>\n\n</think>\n\n"
    run = start(client)
    raw_intent = prefix + json.dumps(INTENT)
    run = send(client, run, raw_intent).json()
    assert run["stage"] == "wording"
    raw_wording = prefix + json.dumps(WORDING)
    run = send(client, run, raw_wording).json()
    draft = client.get(f"/api/drafts/{run['draft_id']}").json()
    assert draft["status"] == "validated"
    assert [a["output"] for a in draft["attempts"]] == [raw_intent, raw_wording]
    assert sum("empty thinking prefix" in note for note in draft["revisions"][0]["notes"]) == 2

    other = start(client)
    other = send(client, other, '<think>hidden reasoning</think>\n\n' + json.dumps(INTENT)).json()
    assert other["stage"] == "intent" and other["results"][0]["errors"]


def test_the_staged_and_ollama_paths_share_prompts_schemas_and_gates(client, monkeypatch):
    run = start(client)
    staged_prompt, staged_schema = run["request"]["prompt"], run["request"]["json_schema"]
    sent = fake_model(monkeypatch, iter([INTENT, WORDING]))
    events = drain(author(OBJECTIVES[1], DEFAULT_SOURCE, demo_families(), family_id="ai.variation.001", marks=3))
    assert sent[0][0][-1].parts[0].content == staged_prompt
    assert set(sent[0][2]["properties"]) == set(staged_schema["properties"])
    local = events[-1]["draft"]
    remote = client.get(f"/api/drafts/{finish_with(client)['draft_id']}").json()
    assert [c.name for c in local.current.validation.checks] == [c["name"] for c in remote["revisions"][0]["validation"]["checks"]]
    assert local.current.family.relation == remote["revisions"][0]["family"]["relation"] and local.current.validation.passed
    assert [a.provenance for a in local.attempts] == ["server_observed"] * 2


def finish_with(client):
    return finish(client)


def test_a_repeated_identical_result_changes_nothing_and_a_different_one_conflicts(client):
    run = start(client)
    first = send(client, run, INTENT)
    again = send(client, run, INTENT)
    assert again.status_code == 200 and again.json() == first.json() and len(again.json()["results"]) == 1
    changed = send(client, run, {**INTENT, "item_en": "page"})
    assert changed.status_code == 409 and changed.json()["detail"]["code"] == "conflicting_result"
    done = send(client, first.json(), WORDING)
    assert done.status_code == 200 and send(client, first.json(), WORDING).json() == done.json()
    assert len(client.get("/api/drafts").json()) == 1
    late = send(client, first.json(), {**WORDING, "context_en": "A shop sells sheets for school."})
    assert late.status_code == 409 and late.json()["detail"]["code"] == "conflicting_result"


def test_stage_attempt_and_run_identity_are_enforced(client):
    run = start(client)
    wrong_stage = client.post(f"/api/studio/runs/{run['run_id']}/result", json=result({**run["request"], "stage": "wording"}, WORDING))
    assert wrong_stage.status_code == 409 and wrong_stage.json()["detail"]["code"] == "out_of_order"
    skipped = client.post(f"/api/studio/runs/{run['run_id']}/result", json=result({**run["request"], "attempt": 3}, INTENT))
    assert skipped.status_code == 409 and skipped.json()["detail"]["code"] == "out_of_order"
    foreign = client.post(f"/api/studio/runs/{run['run_id']}/result", json=result({**run["request"], "run_id": "someone-else"}, INTENT))
    assert foreign.status_code == 409 and foreign.json()["detail"]["code"] == "wrong_run"
    assert client.post("/api/studio/runs/unknown/result", json=result(run["request"], INTENT)).status_code == 404
    assert client.get("/api/studio/runs/unknown").status_code == 404
    assert client.get(f"/api/studio/runs/{run['run_id']}").json()["request"] == run["request"]  # nothing above changed the run


def test_untrusted_result_fields_are_bounded(client):
    run = start(client)
    assert send(client, run, "x" * 4001).status_code == 422
    assert send(client, run, INTENT, error="e" * 501).status_code == 422
    assert send(client, run, INTENT, latency_ms=-1).status_code == 422
    assert send(client, run, INTENT, model={**MODEL, "id": "m" * 121}).status_code == 422
    assert send(client, run, INTENT, approved=True).status_code == 422  # no client-controlled approval or citations
    assert client.get(f"/api/studio/runs/{run['run_id']}").json()["results"] == []


def test_an_expired_request_ends_the_run_and_releases_its_family_id(client):
    run = start(client)
    stored = runs.store.get(run["run_id"])
    stored.authoring.request = stored.authoring.request.model_copy(update={"expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)})
    late = send(client, run, INTENT)
    assert late.status_code == 410 and late.json()["detail"]["code"] == "request_expired"
    record = client.get(f"/api/studio/runs/{run['run_id']}").json()
    assert record["status"] == "expired" and record["request"] is None and "did not answer" in record["reason"]
    assert send(client, run, INTENT).status_code == 410
    assert start(client)["family_id"] == run["family_id"]
    assert client.get("/api/drafts").json() == []


def test_a_cancelled_run_stays_inspectable_and_accepts_nothing(client):
    run = start(client)
    other = start(client)
    assert other["family_id"] == "ai.variation.002"  # the first run's ID is reserved while it awaits
    cancelled = client.post(f"/api/studio/runs/{run['run_id']}/cancel")
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled" and cancelled.json()["request"] is None
    assert client.post(f"/api/studio/runs/{run['run_id']}/cancel").json()["status"] == "cancelled"
    assert send(client, run, INTENT).status_code == 409
    assert [r["status"] for r in client.get("/api/studio/runs").json()] == ["awaiting_client", "cancelled"]
    done = finish(client)
    assert client.post(f"/api/studio/runs/{done['run_id']}/cancel").status_code == 409
    assert client.get(f"/api/drafts/{done['draft_id']}").status_code == 200  # cancelling never loses a saved draft


@pytest.mark.parametrize("change", ["generation", "inventory"])
def test_a_changed_scenario_or_inventory_makes_the_run_stale(client, change):
    run = start(client)
    run = send(client, run, INTENT).json()
    with db.lock, db.Session() as session:
        scenario_id = repository.active_scenario_id(session)
        if change == "generation":
            repository.bump_generation(session, scenario_id)
        else:
            repository.add_family(session, scenario_id, demo_families()[0].model_copy(update={"family_id": "ai.other.001", "version": 1}))
        session.commit()
    stale = send(client, run, WORDING)
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "stale_run"
    record = client.get(f"/api/studio/runs/{run['run_id']}").json()
    assert record["status"] == "stale" and "changed during authoring" in record["reason"] and record["draft_id"] is None
    assert client.get("/api/drafts").json() == []


def test_a_change_during_the_final_validation_is_caught_at_save(client, monkeypatch):
    from antibocor.api import staged
    run = send(client, start(client), INTENT).json()
    monkeypatch.setattr(staged, "_stale", lambda run: None)  # the pre-check passed; the scenario changes before the write
    with db.lock, db.Session() as session:
        repository.bump_generation(session, repository.active_scenario_id(session))
        session.commit()
    saved = send(client, run, WORDING)
    assert saved.status_code == 409 and saved.json()["detail"]["code"] == "scenario_changed"
    assert client.get(f"/api/studio/runs/{run['run_id']}").json()["status"] == "stale" and client.get("/api/drafts").json() == []


def test_an_unsupported_brief_is_declined_with_the_supported_structures_and_saved_as_failed(client):
    run = start(client, brief="Find the cost for another quantity.")
    unsupported = {**INTENT, "pattern": "unsupported", "item_ms": "", "item_en": "", "reason": "The brief asks for a different target."}
    done = send(client, run, unsupported).json()
    assert done["status"] == "completed" and done["draft_status"] == "failed" and len(done["results"]) == 1
    draft = client.get(f"/api/drafts/{done['draft_id']}").json()
    detail = draft["revisions"][0]["validation"]["checks"][0]["detail"]
    assert draft["revisions"][0]["family"] is None and "supports only these structures" in detail and "nothing was changed silently" in detail
    assert all(pattern in detail for pattern in ("variation_price", "variation_direct", "variation_inverse"))


def test_unparsable_output_and_client_errors_consume_attempts_then_fail_the_draft(client):
    run = start(client)
    run = send(client, run, "not json").json()
    assert run["stage"] == "intent" and run["request"]["attempt"] == 2 and "Correct your previous response" in run["request"]["prompt"]
    failed = send(client, run, "", error="WebGPU device lost").json()
    assert failed["status"] == "completed" and failed["draft_status"] == "failed"
    assert failed["results"][1]["errors"][0].startswith("The generator reported an error: WebGPU device lost")
    draft = client.get(f"/api/drafts/{failed['draft_id']}").json()
    assert [a["proposal"] for a in draft["attempts"]] == [None, None] and draft["attempts"][0]["output"] == "not json"
    assert draft["revisions"][0]["family"] is None


def test_wording_that_drifts_from_the_requested_setting_is_retried_then_replaced_by_a_labelled_template(client):
    intent = {**INTENT, "setting_ms": "muzium", "setting_en": "museum", "item_ms": "tiket", "item_en": "ticket", "pattern": "linear_count"}
    drift = {"context_ms": "Sebuah hospital menjual tiket parkir.", "context_en": "A hospital sells parking tickets."}
    run = start(client, objective_id="algebra.linear", brief="A museum sells tickets with a fixed booking fee; find how many were sold.")
    run = send(client, run, intent).json()
    assert "Malay sentence must include the exact word muzium" in run["request"]["prompt"]
    assert "English sentence must include the exact word museum" in run["request"]["prompt"]
    run = send(client, run, drift).json()
    assert run["stage"] == "wording" and "must keep the requested setting" in run["request"]["prompt"]
    done = send(client, run, drift).json()
    draft = client.get(f"/api/drafts/{done['draft_id']}").json()
    assert done["draft_status"] == "validated" and all("must keep the requested setting" in a["errors"][0] for a in draft["attempts"][1:])
    assert "hospital" not in draft["revisions"][0]["family"]["stem"]["en"] and "museum" in draft["revisions"][0]["family"]["stem"]["en"]
    assert any(f["name"] == "deterministic_wording" for f in draft["revisions"][0]["validation"]["flags"])


def test_a_setting_the_brief_never_names_is_rejected(client):
    run = start(client, brief="Find the price of one sheet.")
    run = send(client, run, {**INTENT, "setting_ms": "hospital", "setting_en": "hospital"}).json()
    assert run["stage"] == "intent" and run["request"]["attempt"] == 2 and "must be a word that the examiner's brief uses" in run["request"]["prompt"]


def test_staged_multiple_choice_and_other_objectives(client):
    done = finish(client, INTENT_LINEAR, WORDING_LINEAR, objective_id="algebra.linear", format="multiple_choice")
    draft = client.get(f"/api/drafts/{done['draft_id']}").json()
    family = draft["revisions"][0]["family"]
    assert draft["status"] == "validated" and draft["format"] == "multiple_choice" and family["kind"] == "multiple_choice" and len(family["distractors"]) == 3


def test_active_runs_are_limited_and_a_failed_start_leaves_nothing_behind(client):
    assert client.post("/api/studio/runs", json={"objective_id": "unknown"}).status_code == 422
    assert client.post("/api/studio/runs", json={"objective_id": "relations.variation", "source_id": "missing"}).status_code == 404
    assert client.post("/api/studio/runs", json={"objective_id": "relations.variation", "role": "admin"}).status_code == 422
    for _ in range(runs.MAX_ACTIVE):
        start(client)
    assert client.post("/api/studio/runs", json={"objective_id": "relations.variation"}).status_code == 429
    assert len({r["family_id"] for r in client.get("/api/studio/runs").json()}) == runs.MAX_ACTIVE


def test_terminal_records_expire_from_memory_but_saved_drafts_remain(client):
    done = finish(client)
    stored = runs.store.get(done["run_id"])
    stored.updated_at = datetime.now(timezone.utc) - runs.RETENTION - timedelta(seconds=1)
    assert client.get(f"/api/studio/runs/{done['run_id']}").status_code == 404
    assert client.get(f"/api/drafts/{done['draft_id']}").status_code == 200


def test_the_registry_is_published(client):
    patterns = client.get("/api/studio/patterns").json()
    assert {p["objective_id"] for p in patterns} == {o.id for o in OBJECTIVES} and len(patterns) == 13
    assert all(p["formats"] == ["numeric", "multiple_choice"] for p in patterns)


def agent(client, props, thread="thread"):
    return sse(client.post("/api/agents/studio/staged", json={**AGENT, "threadId": thread, "runId": "r", "forwardedProps": props}))


def test_agui_template_wording_has_a_matching_started_event(client):
    first = agent(client, {"action": "start", "objective_id": "algebra.linear", "brief": "A museum sells tickets with a fixed booking fee; find how many were sold."})
    request = next(e["value"] for e in first if e["type"] == "CUSTOM" and e["name"] == "antibocor.client_generation_request")
    run_id = request["run_id"]
    intent = {**INTENT_LINEAR, "setting_ms": "muzium", "setting_en": "museum"}
    second = agent(client, {"action": "result", "run_id": run_id, "result": result(request, intent)})
    request = next(e["value"] for e in second if e["type"] == "CUSTOM" and e["name"] == "antibocor.client_generation_request")
    drift = {"context_ms": "Sebuah hospital menjual tiket parkir.", "context_en": "A hospital sells parking tickets."}
    third = agent(client, {"action": "result", "run_id": run_id, "result": result(request, drift)})
    request = next(e["value"] for e in third if e["type"] == "CUSTOM" and e["name"] == "antibocor.client_generation_request")
    final = agent(client, {"action": "result", "run_id": run_id, "result": result(request, drift)})
    matching = [(e["type"], e.get("stepName")) for e in final if e["type"] in {"STEP_STARTED", "STEP_FINISHED"} and e.get("stepName") == "deterministic_wording"]
    assert matching == [("STEP_STARTED", "deterministic_wording"), ("STEP_FINISHED", "deterministic_wording")]
    assert final[-1]["type"] == "RUN_FINISHED" and final[-1]["result"]["status"] == "validated"


def test_agui_turns_stream_server_steps_the_next_request_and_the_review_surface(client):
    first = agent(client, {"action": "start", "objective_id": "relations.variation"})
    types = [e["type"] for e in first]
    assert types[0] == "RUN_STARTED" and types[-1] == "RUN_FINISHED" and "ACTIVITY_SNAPSHOT" not in types
    assert [e["stepName"] for e in first if e["type"] == "STEP_STARTED"] == ["retrieve_sources", "prepare_intent_request"]
    request = next(e["value"] for e in first if e["type"] == "CUSTOM" and e["name"] == "antibocor.client_generation_request")
    snapshot = next(e["snapshot"] for e in first if e["type"] == "STATE_SNAPSHOT")
    assert snapshot["phase"] == "awaiting_client_generation" and snapshot["request"] == request and request["stage"] == "intent"
    run_id = first[-1]["result"]["run_id"]
    assert first[-1]["result"] == {"run_id": run_id, "status": "awaiting_client_generation"} and request["run_id"] == run_id
    second = agent(client, {"action": "result", "run_id": run_id, "result": result(request, INTENT)})
    assert [e["stepName"] for e in second if e["type"] == "STEP_STARTED"] == ["validate_intent"]
    request = next(e["value"] for e in second if e["type"] == "CUSTOM" and e["name"] == "antibocor.client_generation_request")
    assert request["stage"] == "wording"
    third = agent(client, {"action": "result", "run_id": run_id, "result": result(request, WORDING)})
    types = [e["type"] for e in third]
    assert "ACTIVITY_SNAPSHOT" in types and types[-1] == "RUN_FINISHED" and third[-1]["result"]["status"] == "validated"
    assert [e["stepName"] for e in third if e["type"] == "STEP_STARTED"] == ["validate_wording_1", "save_draft", "compose_review_surface"]
    assert client.get(f"/api/drafts/{third[-1]['result']['draft_id']}").status_code == 200
    assert not any(e["type"] == "TEXT_MESSAGE_CONTENT" for e in first + second + third)  # no fabricated token streaming


def test_agui_turns_report_rejections_and_cancellation_as_terminal_events(client):
    run_id = agent(client, {"action": "start", "objective_id": "relations.variation"})[-1]["result"]["run_id"]
    request = runs.store.get(run_id).authoring.request.model_dump(mode="json")
    bad = agent(client, {"action": "result", "run_id": run_id, "result": result({**request, "attempt": 5}, INTENT)})
    assert bad[-1]["type"] == "RUN_ERROR" and bad[-1]["code"] == "out_of_order" and "RUN_FINISHED" not in [e["type"] for e in bad]
    missing = agent(client, {"action": "cancel", "run_id": "nope"})
    assert missing[-1]["type"] == "RUN_ERROR" and missing[-1]["code"] == "run_not_found"
    cancelled = agent(client, {"action": "cancel", "run_id": run_id})
    assert cancelled[-1]["type"] == "RUN_FINISHED" and cancelled[-1]["result"] == {"run_id": run_id, "status": "cancelled"}
    assert client.post("/api/agents/studio/staged", json={**AGENT, "threadId": "t", "runId": "r", "forwardedProps": {"action": "approve"}}).status_code == 422


def test_no_lock_is_held_while_the_client_generates(client):
    run = start(client)
    assert db.lock.acquire(blocking=False)  # a waiting run holds neither the write lock nor a transaction
    db.lock.release()
    assert client.get("/api/families").status_code == 200
    assert runs.store.get(run["run_id"]).lock.acquire(blocking=False)


def test_a_family_that_repeats_an_approved_structure_is_flagged_as_no_new_independent_structure(client):
    done = finish(client)
    draft = client.get(f"/api/drafts/{done['draft_id']}").json()
    flags = {f["name"]: f["detail"] for f in draft["revisions"][0]["validation"]["flags"]}
    assert "demo.variation.005" in flags["shared_structure"] and "not a new independent structure" in flags["shared_structure"]
