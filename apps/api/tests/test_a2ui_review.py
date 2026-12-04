from datetime import datetime, timezone
import re

import pytest

from antibocor.agent_ui.a2ui_review import MAX_COMPONENTS, review_event, review_messages, validate_messages
from antibocor.compiler.fixtures import OBJECTIVES, demo_families
from antibocor.studio.drafts import Attempt, Draft, Revision, snapshot
from antibocor.studio.gates import failed
from antibocor.studio.retrieval import RetrievedChunk
from antibocor.studio.service import NumericProposal, assess
from antibocor.studio.sources import DEFAULT_SOURCE, excerpt, summarize
from tests.test_studio import DIGEST, GOOD

LANGUAGE_ERROR = "The relation uses names that are not declared in answer, givens or computed: q"


def draft(status="validated"):
    """A typed draft of the GOOD family with one model revision; a 'failed' draft has no family."""
    chunk = DEFAULT_SOURCE.chunks[1]
    retrieved = [RetrievedChunk(chunk_id=chunk.id, code="2.1.1", page=3, heading=chunk.heading, excerpt=excerpt(chunk.text), sha256=chunk.sha256,
                                lexical=1.0, semantic=0.62, score=0.81)]
    if status == "failed":
        family, validation, notes = None, failed("language", [LANGUAGE_ERROR]), []
    else:
        family, validation, notes = assess(NumericProposal.model_validate(GOOD), objective=OBJECTIVES[1], family_id="ai.variation.001", source=DEFAULT_SOURCE,
                                           retrieved=retrieved, existing=demo_families(), marks=3)
    now = datetime(2026, 12, 4, 9, 0, tzinfo=timezone.utc)
    inventory = snapshot(demo_families())
    attempt = Attempt(attempt=1, kind="wording", fields=["context_ms", "context_en"], model="ollama:qwen3:8b", model_digest=DIGEST, temperature=0.2, seed=1, latency_ms=61000, prompt_tokens=900, output_tokens=210,
                      proposal=GOOD, errors=[c.detail for c in validation.checks if not c.passed], output="{}", provenance="server_observed")
    return Draft(id="draft-1", objective_id="relations.variation", family_id="ai.variation.001", format="numeric", brief=None, status=status, source=summarize(DEFAULT_SOURCE),
                 inventory=inventory, retrieved=retrieved, embedding_model="bge-m3", attempts=[attempt],
                 revisions=[Revision(version=1, author="model", at=now, notes=notes, family=family, validation=validation, inventory_sha256=inventory.sha256)],
                 created_at=now, decided_at=None, approved_version=None, approved_inventory_sha256=None, family_record_id=None)


def components(d):
    return review_messages(d)[1]["updateComponents"]["components"]


def plain(text):
    """What the browser shows: Markdown escapes removed."""
    return re.sub(r"\\([\\`*_{}\[\]()<>#+.!|~-])", r"\1", text)


def test_surface_shows_source_wording_samples_and_every_check():
    d = draft()
    items = {c["id"]: c for c in components(d)}
    family, validation = d.current.family, d.current.validation
    texts = [plain(c["text"]) for c in items.values() if c["component"] == "Text"]
    assert {c["component"] for c in items.values()} <= {"Column", "Row", "Card", "Text"}
    assert [c["id"] for c in items.values() if c["component"] == "Card"] == ["source", "wording", "quantities", "structure", "working", "samples", "checks"]
    assert "2.1.1 · p. 3 · match 0.81 (lexical 1.00, semantic 0.62)" in texts
    assert d.retrieved[0].excerpt in texts and len(d.retrieved[0].excerpt) <= 200
    assert f"{DEFAULT_SOURCE.title} — {DEFAULT_SOURCE.attribution}" in texts and "Synthetic curriculum, not an official document" in texts
    row = items["wording_row"]
    columns = [items[c] for c in row["children"]]
    assert row["component"] == "Row" and [(c["component"], c["weight"]) for c in columns] == [("Column", 1), ("Column", 1)]
    assert [[plain(items[t]["text"]) for t in c["children"]] for c in columns] == [["Bahasa Melayu", family.stem.ms], ["English", family.stem.en]]
    assert {"Relation r = k*p · unknown k", "k from 2 to 9", "p from 2 to 20", "r = k*p"} <= set(texts)
    assert "152 of 152 combinations valid · 8 answers" in texts and len(validation.samples) == 3
    for i, item in enumerate(validation.samples):
        cells = [items[c] for c in items[f"sample_{i}"]["children"]]
        assert [plain(c["text"]) for c in cells] == [item.stem.ms, item.stem.en, f"Answer RM {item.answer}"] and [c.get("weight") for c in cells] == [1, 1, None]
    checks = [t for t in texts if t.startswith(("Passed · ", "Failed · "))]
    assert len(checks) == len(validation.checks) == 12 and all(t.startswith("Passed · ") for t in checks)
    assert "Passed · No structural sibling in the inventory: Shares its arithmetic structure with demo.variation.005, but the wording differs" in checks
    assert "Version 1 · passes every check" in texts
    event = review_event(d)
    assert event.activity_type == "a2ui-surface" and event.content["a2ui_operations"][0]["createSurface"]["surfaceId"] == event.message_id


def test_failed_draft_without_a_family_shows_source_and_checks():
    items = components(draft("failed"))
    texts = [plain(c["text"]) for c in items if c["component"] == "Text"]
    assert [c["id"] for c in items if c["component"] == "Card"] == ["source", "checks"]
    assert f"Failed · Family language rules: {LANGUAGE_ERROR}" in texts and "Version 1 · fails a check" in texts


def test_markup_is_escaped():
    d = draft()
    d = d.model_copy(update={"retrieved": [d.retrieved[0].model_copy(update={"excerpt": "[click](http://x) <b>bold</b>"})]})
    text = next(c["text"] for c in components(d) if c["id"] == "src_0")
    assert "\\[" in text and "\\<" in text


def pad(components, total):
    """Attach Text components to the root until the surface has ``total`` components."""
    root = next(c for c in components if c["id"] == "root")
    extra = [{"id": f"pad_{i}", "component": "Text", "text": "x"} for i in range(total - len(components))]
    components.extend(extra)
    root["children"].extend(c["id"] for c in extra)


def weight(value):
    return lambda c: next(x for x in c if x["id"] == "wording_ms").update(weight=value)


@pytest.mark.parametrize("mutate", [weight(1), weight(4), lambda c: pad(c, MAX_COMPONENTS)])
def test_strict_tree_accepts_weights_and_the_component_limit(mutate):
    messages = review_messages(draft())
    mutate(messages[1]["updateComponents"]["components"])
    validate_messages(messages)


@pytest.mark.parametrize("mutate", [
    weight(0),
    weight(5),
    weight(1.5),
    lambda c: c.append({"id": "extra", "component": "Button", "text": "Act"}),
    lambda c: c.append({"id": "orphan", "component": "Text", "text": "Not in tree"}),
    lambda c: next(x for x in c if x["id"] == "root")["children"].append("root"),
    lambda c: next(x for x in c if x["id"] == "root")["children"].append("missing"),
    lambda c: pad(c, MAX_COMPONENTS + 1),
])
def test_strict_tree_rejects_unsupported_or_malformed_graphs(mutate):
    messages = review_messages(draft())
    mutate(messages[1]["updateComponents"]["components"])
    with pytest.raises(ValueError):
        validate_messages(messages)
