import json
import re

from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.function import FunctionModel

from antibocor.studio import StudioError, ollama
from antibocor.api import state
from antibocor.persistence import db
from tests.test_api import AGENT, analyse, sse
from tests.test_studio import CHOICE, DIGEST, GOOD, fake_embed, fake_model, standards_pdf

GUIDED_INTENT = {"pattern": "variation_price", "item_ms": "helaian", "item_en": "sheet", "setting_ms": "", "setting_en": "", "reason": "Find a unit price from a total."}
GUIDED_WORDING = {"context_ms": "Sebuah kedai menjual helaian kertas.", "context_en": "A shop sells sheets of paper."}

def import_standards(client, tmp_path):
    response = client.post("/api/sources/import", files={"file": ("dskp.pdf", standards_pdf(tmp_path), "application/pdf")}, data={"attribution": "Synthetic test document"})
    assert response.status_code == 200, response.text
    return response.json()


def start(client, **props):
    return client.post("/api/agents/studio/run", json={**AGENT, "threadId": "t", "runId": "r", "forwardedProps": {"objective_id": "relations.variation", **props}})


def run(client, source_id, **props):
    return sse(start(client, source_id=source_id, **props))


def review(client, draft_id):
    return client.post("/api/agents/studio/review", json={**AGENT, "threadId": "t", "runId": "r", "forwardedProps": {"draft_id": draft_id}})


def stored(client, draft_id):
    return next(d for d in client.get("/api/scenario").json()["drafts"] if d["id"] == draft_id)


def drafted(client, monkeypatch, replies=1):
    """Draft ids from the patched model returning GOOD; afterwards any model call fails the test."""
    fake_model(monkeypatch, iter([item for _ in range(replies) for item in (GUIDED_INTENT, GUIDED_WORDING)]))
    ids = []
    for _ in range(replies):
        events = run(client, "synthetic-curriculum-v2")
        assert events[-1]["type"] == "RUN_FINISHED" and events[-1]["result"]["status"] == "validated", events[-1]
        ids.append(events[-1]["result"]["draft_id"])

    def no_model(*args, **kwargs):
        raise AssertionError("Only authoring may call the model")
    monkeypatch.setattr(ollama, "chat_model", no_model)
    return ids


def edit(draft, ranges=None):
    family = draft["revisions"][-1]["family"]
    return {"stem_ms": family["stem"]["ms"], "stem_en": family["stem"]["en"], "relation": family["relation"],
            "parameters": [{**p, **(ranges or {}).get(p["name"], {})} for p in family["parameters"]], "derived": family["derived"]}


def test_sources_are_exposed_only_as_summaries(client, tmp_path):
    summary = import_standards(client, tmp_path)
    assert set(summary) == {"id", "revision_id", "title", "attribution", "license", "sha256", "chunks", "standards", "synthetic"}
    assert summary["standards"] == 4 and summary["attribution"] == "Synthetic test document" and summary["synthetic"] is False
    assert client.post("/api/sources/import", files={"file": ("dskp.pdf", standards_pdf(tmp_path), "application/pdf")}).status_code == 422
    sources = client.get("/api/scenario").json()["sources"]
    assert {s["id"] for s in sources} >= {summary["id"], "synthetic-curriculum-v2"}
    assert all("text" not in s and isinstance(s["chunks"], int) for s in sources)
    assert next(s for s in sources if s["id"] == "synthetic-curriculum-v2")["synthetic"] is True
    assert client.get(f"/api/sources/{summary['id']}/chunks/p1-1-1-1").status_code == 404


def test_draft_records_learning_standard_retrieval(client, tmp_path, monkeypatch):
    source = import_standards(client, tmp_path)

    def reply(messages, info):
        properties = info.model_request_parameters.output_object.json_schema["properties"]
        return ModelResponse(parts=[TextPart(json.dumps(GUIDED_INTENT if "pattern" in properties else GUIDED_WORDING))])
    monkeypatch.setattr(ollama, "chat_model", lambda model, client: FunctionModel(reply))
    monkeypatch.setattr(ollama, "embed", fake_embed)
    monkeypatch.setattr(ollama, "model_digest", lambda model: DIGEST)
    events = run(client, source["id"])
    assert events[-1]["type"] == "RUN_FINISHED", events[-1]
    draft = stored(client, events[-1]["result"]["draft_id"])
    assert draft["status"] == "validated" and draft["embedding_model"] == "bge-m3" and draft["source"]["id"] == source["id"]
    assert all(a["model_digest"] == DIGEST and a["temperature"] == 0.2 and a["model"] for a in draft["attempts"])
    for chunk in draft["retrieved"]:
        assert re.fullmatch(r"\d+\.\d+\.\d+", chunk["code"]) and chunk["page"] in {1, 2} and len(chunk["excerpt"]) <= 200
        assert {"lexical", "semantic", "score"} <= set(chunk)
    ref = draft["revisions"][-1]["family"]["source_refs"][0]
    assert ref["chunk_id"] in {c["chunk_id"] for c in draft["retrieved"]} and ref["page"] in {1, 2}
    labels = next(e["value"]["chunks"] for e in events if e["type"] == "CUSTOM" and e["value"]["step"] == "retrieve_sources")
    assert all(re.fullmatch(r"\d+\.\d+\.\d+ \(p\. \d\)", label) for label in labels)


def test_format_and_brief_reach_the_draft(client, monkeypatch):
    sent = fake_model(monkeypatch, iter([GUIDED_INTENT, GUIDED_WORDING]))
    brief = "A shop sells sheets of paper; find the price per sheet from the total cost."
    events = run(client, "synthetic-curriculum-v2", format="multiple_choice", brief=brief)
    assert events[-1]["type"] == "RUN_FINISHED" and events[-1]["result"]["status"] == "validated", events[-1]
    draft = stored(client, events[-1]["result"]["draft_id"])
    assert (draft["format"], draft["brief"]) == ("multiple_choice", brief) and draft["revisions"][-1]["family"]["kind"] == "multiple_choice"
    assert [(a["kind"], a["provenance"]) for a in draft["attempts"]] == [("intent", "server_observed"), ("wording", "server_observed")]
    assert all(f'Examiner brief: "{brief}"' in call[0][-1].parts[0].content for call in sent)
    result = next(e["value"] for e in events if e["type"] == "CUSTOM" and e["value"]["step"] == "validate_wording_1")
    assert result == {"step": "validate_wording_1", "errors": [], "failed_checks": []}
    for props in ({"format": "essay"}, {"brief": "x" * 201}, {"brief": ""}):
        assert start(client, **props).status_code == 422
    assert len(sent) == 2


def test_unavailable_embedding_model_keeps_explicitly_mapped_authoring(client, monkeypatch):
    fake_model(monkeypatch, iter([GUIDED_INTENT, GUIDED_WORDING]))
    def unavailable(model, texts):
        raise StudioError("embedding_unavailable", "Model unavailable")
    monkeypatch.setattr(ollama, "embed", unavailable)
    events = run(client, "synthetic-curriculum-v2")
    assert events[-1]["type"] == "RUN_FINISHED"
    draft = stored(client, events[-1]["result"]["draft_id"])
    assert draft["embedding_model"] == "lexical-only"
    assert all(chunk["semantic"] is None for chunk in draft["retrieved"])


def test_examiner_previews_edits_and_approves_a_named_version(client, monkeypatch):
    [draft_id] = drafted(client, monkeypatch)
    draft = stored(client, draft_id)
    wider = edit(draft, {"p": {"max": 25}})
    preview = client.post(f"/api/drafts/{draft_id}/preview", json={**wider, "seed": 7})
    assert preview.status_code == 200 and preview.json()["valid"] == 128 and len(preview.json()["samples"]) == 3
    assert len(stored(client, draft_id)["revisions"]) == 1
    assert "p min" in client.post(f"/api/drafts/{draft_id}/preview", json={**edit(draft, {"p": {"min": -1}}), "seed": 7}).json()["detail"]
    v2 = client.post(f"/api/drafts/{draft_id}/revisions", json={**wider, "version": 1}).json()
    assert v2["status"] == "validated" and [r["version"] for r in v2["revisions"]] == [1, 2] and v2["revisions"][-1]["author"] == "examiner"
    assert any(flag["name"] == "guided_interpretation" for flag in v2["revisions"][-1]["validation"]["flags"])
    v3 = client.post(f"/api/drafts/{draft_id}/revisions", json={**edit(v2, {"k": {"max": 2}}), "version": 2}).json()
    assert v3["status"] == "failed" and not v3["revisions"][-1]["validation"]["passed"]
    assert client.post(f"/api/drafts/{draft_id}/approve", json={"version": 3}).status_code == 409
    assert client.post(f"/api/drafts/{draft_id}/revisions", json={**edit(v3, {"k": {"max": 9}}), "version": 2}).status_code == 409
    v4 = client.post(f"/api/drafts/{draft_id}/revisions", json={**edit(v3, {"k": {"max": 9}}), "version": 3}).json()
    assert v4["status"] == "validated" and v4["revisions"][-1]["version"] == 4
    assert client.post(f"/api/drafts/{draft_id}/approve", json={"version": 3}).status_code == 409
    family = client.post(f"/api/drafts/{draft_id}/approve", json={"version": 4}).json()
    assert family["approval_status"] == "approved" and family["family_id"] == draft["family_id"] and family["parameters"][1]["max"] == 25
    scenario = client.get("/api/scenario").json()
    assert any(f["family_id"] == draft["family_id"] and f["approval_status"] == "approved" for f in scenario["families"])
    approved = next(d for d in scenario["drafts"] if d["id"] == draft_id)
    assert (approved["status"], approved["approved_version"], approved["family_record_id"]) == ("approved", 4, f"family:{draft['family_id']}:v1")
    assert any(flag["name"] == "guided_interpretation" for flag in approved["revisions"][-1]["validation"]["flags"])
    assert client.post(f"/api/drafts/{draft_id}/approve", json={"version": 4}).json() == family
    assert client.post(f"/api/drafts/{draft_id}/revisions", json={**edit(v4), "version": 4}).status_code == 409
    assert client.post(f"/api/drafts/{draft_id}/reject").status_code == 409
    assert client.post("/api/drafts/draft-missing/preview", json={**wider, "seed": 7}).status_code == 404


def test_a_failed_recheck_is_recorded_and_approves_nothing(client, monkeypatch):
    first, second = drafted(client, monkeypatch, replies=2)
    assert client.post(f"/api/drafts/{first}/approve", json={"version": 1}).status_code == 200
    families = len(client.get("/api/scenario").json()["families"])
    refused = client.post(f"/api/drafts/{second}/approve", json={"version": 1})
    assert refused.status_code == 422 and "Same structure and wording as" in refused.json()["detail"]
    scenario = client.get("/api/scenario").json()
    assert len(scenario["families"]) == families
    revisions = stored(client, second)["revisions"]
    assert stored(client, second)["status"] == "failed" and len(revisions) == 1 and not revisions[0]["validation"]["passed"]
    rejected = client.post(f"/api/drafts/{second}/reject").json()
    assert rejected["status"] == "rejected" and rejected["decided_at"]


def test_review_run_streams_the_surface_of_the_current_version(client, monkeypatch):
    [draft_id] = drafted(client, monkeypatch)
    client.post(f"/api/drafts/{draft_id}/revisions", json={**edit(stored(client, draft_id), {"p": {"max": 25}}), "version": 1})
    events = sse(review(client, draft_id))
    assert [e["type"] for e in events] == ["RUN_STARTED", "STEP_STARTED", "STEP_FINISHED", "ACTIVITY_SNAPSHOT", "STATE_SNAPSHOT", "RUN_FINISHED"]
    texts = [c["text"] for c in events[3]["content"]["a2ui_operations"][1]["updateComponents"]["components"] if c["component"] == "Text"]
    assert "Version 2 · passes every check" in texts and "p from 10 to 25" in texts
    assert events[-1]["result"] == {"draft_id": draft_id, "version": 2, "status": "validated"}
    assert review(client, "draft-missing").status_code == 404
    assert client.post("/api/agents/studio/review", json={**AGENT, "threadId": "t", "runId": "r", "forwardedProps": {"objective_id": "x"}}).status_code == 422


def test_reimport_returns_stored_attribution_and_preserves_original(client):
    from antibocor.persistence import artifacts
    data = b'One synthetic curriculum source.'
    first = client.post('/api/sources/import', files={'file': ('first.txt', data, 'text/plain')}, data={'attribution': 'First attribution'}).json()
    second = client.post('/api/sources/import', files={'file': ('second.txt', data, 'text/plain')}, data={'attribution': 'Second attribution'}).json()
    assert first == second
    assert artifacts.read(first['sha256']) == data
    # Sources are a shared catalog: resetting a scenario keeps them and their originals.
    client.post('/api/reset').raise_for_status()
    assert artifacts.read(first['sha256']) == data
    assert first['id'] in {s['id'] for s in client.get('/api/scenario').json()['sources']}


def test_reset_during_authoring_cannot_save_stale_draft(client, monkeypatch):
    from antibocor.api import state
    from antibocor.persistence.db import Session, lock
    from antibocor.studio.drafts import Draft
    [draft_id] = drafted(client, monkeypatch)
    draft = Draft.model_validate(stored(client, draft_id))

    async def reset_during_run(*args, **kwargs):
        with lock, Session() as session:
            state.reset_scenario(session, 'quick')
        yield {'type': 'result', 'draft': draft}

    monkeypatch.setattr('antibocor.api.studio.author', reset_during_run)
    events = run(client, 'synthetic-curriculum-v2')
    assert events[-1]['type'] == 'RUN_ERROR' and events[-1]['code'] == 'scenario_changed'
    assert client.get('/api/scenario').json()['drafts'] == []


def test_concurrent_runs_reserve_distinct_family_ids(client, monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor
    import anyio
    family_ids = []
    barrier = threading.Barrier(2)

    async def simultaneous(*args, **kwargs):
        family_ids.append(kwargs['family_id'])
        await anyio.to_thread.run_sync(barrier.wait)
        if False:
            yield {}

    monkeypatch.setattr('antibocor.api.studio.author', simultaneous)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: run(client, 'synthetic-curriculum-v2'), range(2)))
    assert len(set(family_ids)) == 2
    assert all(events[-1]['type'] == 'RUN_ERROR' for events in results)


def test_pdf_worker_timeout_is_explicit(monkeypatch):
    import subprocess
    from antibocor.studio.pdf_worker import extract_pdf
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired('pdf-worker', 60)
    monkeypatch.setattr(subprocess, 'run', timeout)
    import pytest
    with pytest.raises(ValueError, match='60-second limit'):
        extract_pdf('s', 'title', b'pdf', 'license', 'attribution')


def test_source_reseeded_by_another_process_invalidates_inflight_draft(client, monkeypatch):
    from sqlalchemy import update
    from antibocor.persistence import repository, schema
    from antibocor.persistence.db import Session
    from antibocor.studio.drafts import Draft
    [draft_id] = drafted(client, monkeypatch)
    draft = Draft.model_validate(stored(client, draft_id))

    async def reseed_during_run(*args, **kwargs):
        with Session() as session:
            source = repository.source(session, 'synthetic-curriculum-v2')
            changed = source.model_copy(update={'revision_id': 'new-scenario-revision'})
            session.execute(update(schema.Source).where(schema.Source.id == source.id).values(data=changed.model_dump(mode='json')))
            session.commit()
        yield {'type': 'result', 'draft': draft}

    monkeypatch.setattr('antibocor.api.studio.author', reseed_during_run)
    events = run(client, 'synthetic-curriculum-v2')
    assert events[-1]['type'] == 'RUN_ERROR' and events[-1]['code'] == 'scenario_changed'


def test_drafts_are_listed_read_and_compared(client, monkeypatch):
    first, second = drafted(client, monkeypatch, replies=2)
    assert [d["id"] for d in client.get("/api/drafts").json()] == [second, first]
    assert client.get(f"/api/drafts/{first}").json() == stored(client, first)
    assert client.get("/api/drafts/draft-missing").status_code == 404
    draft = stored(client, first)
    assert draft["inventory"]["sha256"] == draft["revisions"][0]["inventory_sha256"] and draft["source"]["revision_id"]
    many = client.post(f"/api/drafts/{first}/preview", json={**edit(draft), "seed": 5, "count": 12})
    assert many.status_code == 200 and len(many.json()["samples"]) == 12
    assert client.post(f"/api/drafts/{first}/preview", json={**edit(draft), "seed": 5, "count": 13}).status_code == 422
    client.post(f"/api/drafts/{first}/revisions", json={**edit(draft, {"p": {"max": 25}}), "version": 1}).raise_for_status()
    diff = client.get(f"/api/drafts/{first}/compare", params={"base": 1, "head": 2}).json()
    assert diff["base"] == 1 and diff["head"] == 2
    assert diff["changes"] == [{"field": "parameters.p.max", "before": 20, "after": 25}] and diff["checks"] == []
    assert [flag["name"] for flag in diff["flags_before"]] == ["guided_interpretation", "shared_structure"]
    assert diff["flags_before"] == diff["flags_after"]
    assert client.get(f"/api/drafts/{first}/compare", params={"base": 1, "head": 3}).status_code == 404
    assert client.get(f"/api/drafts/{first}/compare", params={"base": 0, "head": 2}).status_code == 422
    client.post(f"/api/drafts/{first}/approve", json={"version": 2}).raise_for_status()
    assert [d["id"] for d in client.get("/api/drafts", params={"status": "approved"}).json()] == [first]
    assert [d["id"] for d in client.get("/api/drafts", params={"objective_id": "relations.variation", "status": "validated"}).json()] == [second]
    assert client.get("/api/drafts", params={"objective_id": "algebra.linear"}).json() == []
    assert client.get("/api/drafts", params={"status": "pending"}).status_code == 422


def families(client, **filters):
    response = client.get("/api/families", params=filters)
    assert response.status_code == 200, response.text
    return response.json()


def capacity(client, objective_id="relations.variation"):
    return next(c for c in families(client)["capacity"] if c["objective_id"] == objective_id)


def test_family_inventory_is_searchable(client):
    everything = families(client)["families"]
    assert len(everything) == 24 and all(e["status"] == "approved" and e["origin"] == "fixture" and e["versions"] == [1] for e in everything)
    assert [c["objective_id"] for c in families(client)["capacity"]] == ["algebra.linear", "relations.variation", "consumer.money", "measurement.motion"]
    assert capacity(client) == {"objective_id": "relations.variation", "approved": 6, "exposed": 0, "on_active_papers": 0, "usable": 6, "needed_per_paper": 1,
                                "papers_supported": 6}
    variation = families(client, objective_id="relations.variation")["families"]
    assert len(variation) == 6 and {e["objective_id"] for e in variation} == {"relations.variation"}
    assert {e["family_id"] for e in families(client, kind="multiple_choice")["families"]} == {e["family_id"] for e in everything if e["kind"] == "multiple_choice"}
    assert len(families(client, kind="multiple_choice")["families"]) == 8
    assert len(families(client, status="approved")["families"]) == 24 and families(client, status="exposed")["families"] == []
    assert len(families(client, source_id="synthetic-curriculum-v2")["families"]) == 24 and families(client, source_id="elsewhere")["families"] == []
    assert len(families(client, version=1)["families"]) == 24 and families(client, version=2)["families"] == []
    target = everything[5]
    word = target["stem"]["ms"].split()[1]
    assert target["family_id"] in {e["family_id"] for e in families(client, q=word.upper())["families"]}
    assert [e["family_id"] for e in families(client, q=target["family_id"])["families"]] == [target["family_id"]]
    for entry in everything:
        shared = [e["family_id"] for e in everything if e["family_id"] != entry["family_id"] and e["structure"] == entry["structure"]]
        assert entry["same_structure_ids"] == shared and entry["sibling_ids"] == []
    assert any(e["same_structure_ids"] for e in everything)
    assert client.get("/api/families", params={"status": "draft"}).status_code == 422


def test_approval_exposure_and_papers_change_the_inventory_immediately(client, monkeypatch):
    [draft_id] = drafted(client, monkeypatch)
    before = capacity(client)
    family = client.post(f"/api/drafts/{draft_id}/approve", json={"version": 1}).json()
    after = capacity(client)
    assert (after["approved"], after["usable"], after["papers_supported"]) == (before["approved"] + 1, before["usable"] + 1, before["papers_supported"] + 1)
    [entry] = families(client, q=family["family_id"])["families"]
    assert (entry["origin"], entry["draft_id"], entry["status"], entry["source_ids"]) == ("studio", draft_id, "approved", ["synthetic-curriculum-v2"])
    assert stored(client, draft_id)["approved_inventory_sha256"] == stored(client, draft_id)["revisions"][-1]["inventory_sha256"]
    with db.Session() as session:
        assert family["family_id"] in {f.family_id for f in state.compile_inputs(session, "quick").families}
    client.post("/api/compile", json={}).raise_for_status()
    on_papers = {i["family_id"] for f in client.get("/api/scenario").json()["active"]["forms"] for i in f["instances"]}
    in_use = families(client, status="in_use")["families"]
    assert {e["family_id"] for e in in_use} == on_papers
    compiled = capacity(client)
    assert compiled["on_active_papers"] == sum(e["objective_id"] == "relations.variation" for e in in_use)
    assert compiled["usable"] == compiled["approved"] - compiled["on_active_papers"] == 2
    sgr = next(f for f in client.get("/api/scenario").json()["active"]["forms"] if f["batch_id"] == "batch-sgr")
    exposed_id = next(i["family_id"] for i in sgr["instances"] if i["objective_id"] == "relations.variation")
    incident = analyse(client, "Synthetic excerpt reported by a teacher.")
    client.post(f"/api/incidents/{incident['id']}/confirm", json={"scope": "family", "target_id": exposed_id}).raise_for_status()
    assert [e["family_id"] for e in families(client, status="exposed")["families"]] == [exposed_id]
    exposed = capacity(client)
    assert (exposed["exposed"], exposed["on_active_papers"], exposed["usable"]) == (1, compiled["on_active_papers"] - 1, compiled["usable"])
    replacement = client.post(f"/api/incidents/{incident['id']}/recompile").json()
    client.post(f"/api/recovery-plans/{replacement['id']}/apply", json={"assumptions": {"printing_feasible": True, "delivery_feasible": True}}).raise_for_status()
    recovered = capacity(client)
    assert [e["family_id"] for e in families(client, status="exposed")["families"]] == [exposed_id]
    assert recovered["usable"] == compiled["usable"] - 1 and recovered["papers_supported"] == recovered["usable"]


def no_chat_model(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("Retrieval preview must not call the chat model")
    monkeypatch.setattr(ollama, "chat_model", refuse)
    monkeypatch.setattr(ollama, "warm", lambda model: None)
    monkeypatch.setattr(ollama, "embed", fake_embed)
    monkeypatch.setattr(ollama, "model_digest", lambda model: DIGEST)


def preview(client, source_id, objective_id):
    response = client.post(f"/api/sources/{source_id}/retrieval-preview", json={"objective_id": objective_id})
    assert response.status_code == 200, response.text
    return response.json()


def test_standards_are_listed_with_short_excerpts_only(client, tmp_path):
    source = import_standards(client, tmp_path)
    listed = client.get(f"/api/sources/{source['id']}/standards").json()
    assert [(s["chunk_id"], s["code"], s["page"], s["objective_id"]) for s in listed] == [("p1-1-1-1", "1.1.1", 1, None), ("p1-1-1-2", "1.1.2", 1, None),
                                                                                          ("p1-1-2-1", "1.2.1", 1, None), ("p2-1-2-2", "1.2.2", 2, None)]
    assert all(set(s) == {"chunk_id", "code", "page", "heading", "excerpt", "objective_id"} and len(s["excerpt"]) <= 200 for s in listed)
    assert listed[3]["heading"] == "1.2 Ubahan Songsang"
    assert [s["chunk_id"] for s in client.get(f"/api/sources/{source['id']}/standards", params={"q": "SONGSANG"}).json()] == ["p1-1-2-1", "p2-1-2-2"]
    assert [s["chunk_id"] for s in client.get(f"/api/sources/{source['id']}/standards", params={"q": "1.1.2"}).json()] == ["p1-1-1-2"]
    synthetic = client.get("/api/sources/synthetic-curriculum-v2/standards").json()
    assert [(s["chunk_id"], s["code"], s["objective_id"]) for s in synthetic][:2] == [("sec-1-linear", None, "algebra.linear"), ("sec-2-variation", None, "relations.variation")]
    assert client.get("/api/sources/missing/standards").status_code == 404


def test_mapping_replaces_previous_tags_and_changes_the_revision(client, tmp_path):
    from sqlalchemy import select
    from antibocor.persistence import schema
    source = import_standards(client, tmp_path)
    url = f"/api/sources/{source['id']}/mapping"
    first = client.put(url, json={"objective_id": "relations.variation", "chunk_ids": ["p1-1-1-1", "p1-1-1-2"]})
    assert first.status_code == 200 and first.json()["revision_id"] != source["revision_id"]
    second = client.put(url, json={"objective_id": "relations.variation", "chunk_ids": ["p2-1-2-2"]}).json()
    assert second["revision_id"] != first.json()["revision_id"] and (second["id"], second["sha256"]) == (source["id"], source["sha256"])
    tags = {s["chunk_id"]: s["objective_id"] for s in client.get(f"/api/sources/{source['id']}/standards").json()}
    assert tags == {"p1-1-1-1": None, "p1-1-1-2": None, "p1-1-2-1": None, "p2-1-2-2": "relations.variation"}
    with db.Session() as session:
        rows = dict(session.execute(select(schema.Chunk.id, schema.Chunk.objective_id).where(schema.Chunk.source_id == source["id"])).all())
    assert rows == tags
    # Mapping one objective keeps another's tags; an empty list returns the objective to ranked retrieval.
    client.put(url, json={"objective_id": "measurement.motion", "chunk_ids": ["p1-1-1-1"]}).raise_for_status()
    client.put(url, json={"objective_id": "relations.variation", "chunk_ids": []}).raise_for_status()
    assert {s["chunk_id"]: s["objective_id"] for s in client.get(f"/api/sources/{source['id']}/standards").json() if s["objective_id"]} == {"p1-1-1-1": "measurement.motion"}
    assert client.put(url, json={"objective_id": "relations.variation", "chunk_ids": ["p9-9-9-9"]}).status_code == 422
    assert client.put(url, json={"objective_id": "unknown", "chunk_ids": []}).status_code == 422
    assert client.put("/api/sources/missing/mapping", json={"objective_id": "relations.variation", "chunk_ids": []}).status_code == 404


def test_retrieval_preview_abstains_until_mapped_and_never_calls_the_chat_model(client, tmp_path, monkeypatch):
    no_chat_model(monkeypatch)
    source = import_standards(client, tmp_path)
    variation = preview(client, source["id"], "relations.variation")
    assert not variation["abstained"] and not variation["mapped"] and variation["chunks"] and variation["reason"] is None
    assert all(len(c["excerpt"]) <= 200 and re.fullmatch(r"\d+\.\d+\.\d+", c["code"]) for c in variation["chunks"])
    linear = preview(client, source["id"], "algebra.linear")
    assert linear["abstained"] and linear["chunks"] == [] and linear["best_semantic"] < 0.66
    assert linear["reason"].startswith("Linear equations in one variable is not covered by dskp.pdf; map standards explicitly")
    events = run(client, source["id"], objective_id="algebra.linear")
    assert events[-1]["type"] == "RUN_ERROR" and events[-1]["code"] == "no_grounding"
    client.put(f"/api/sources/{source['id']}/mapping", json={"objective_id": "algebra.linear", "chunk_ids": ["p1-1-1-1"]}).raise_for_status()
    mapped = preview(client, source["id"], "algebra.linear")
    assert mapped["mapped"] and not mapped["abstained"] and [c["chunk_id"] for c in mapped["chunks"]] == ["p1-1-1-1"]
    for objective in ("algebra.linear", "relations.variation", "consumer.money", "measurement.motion"):
        synthetic = preview(client, "synthetic-curriculum-v2", objective)
        assert synthetic["mapped"] and not synthetic["abstained"] and len(synthetic["chunks"]) == 1
    assert client.post(f"/api/sources/{source['id']}/retrieval-preview", json={"objective_id": "unknown"}).status_code == 422
    assert client.post("/api/sources/missing/retrieval-preview", json={"objective_id": "algebra.linear"}).status_code == 404


def test_retrieval_preview_reports_an_unavailable_embedding_model(client, monkeypatch):
    def unavailable(model, texts):
        raise StudioError("embedding_unavailable", f"The local embedding model {model} is unavailable. Start Ollama and run `ollama pull {model}`.")
    monkeypatch.setattr(ollama, "embed", unavailable)
    monkeypatch.setattr(ollama, "model_digest", lambda model: DIGEST)
    response = client.post("/api/sources/synthetic-curriculum-v2/retrieval-preview", json={"objective_id": "relations.variation"})
    assert response.status_code == 200
    assert response.json()["mode"] == "lexical" and response.json()["mapped"]
    assert response.json()["chunks"][0]["semantic"] is None

def test_sample_curriculum_imports_as_a_new_source(client):
    sample = client.get("/api/sources/sample")
    assert sample.status_code == 200 and sample.headers["content-type"].startswith("text/plain")
    assert sample.headers["x-filename"] == "synthetic-curriculum.txt"
    imported = client.post("/api/sources/import", files={"file": ("synthetic-curriculum.txt", sample.content, "text/plain")}, data={"attribution": "Synthetic sample"})
    assert imported.status_code == 200 and imported.json()["chunks"] > 0 and imported.json()["id"] != "synthetic-curriculum-v2"
