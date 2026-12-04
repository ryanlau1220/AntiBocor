from datetime import datetime, timezone

import pytest

from antibocor.compiler.fixtures import demo_families
from antibocor.studio import ollama
from pydantic import ValidationError
from antibocor.studio.drafts import DraftError, PreviewRequest, RevisionRequest, approve, compare, preview, reject, revise, snapshot
from antibocor.studio.service import author
from antibocor.studio.sources import DEFAULT_SOURCE
from tests.test_studio import VARIATION, drain, fake_model, failing
from tests.test_guided_studio import INTENT, WORDING

NOW = datetime(2026, 12, 4, 9, 0, tzinfo=timezone.utc)
# Every test drafts through author, whose chunk vectors are cached in the test database.
pytestmark = pytest.mark.usefixtures("clean")


def drafted(monkeypatch):
    fake_model(monkeypatch, iter([INTENT, WORDING]))
    return drain(author(VARIATION, DEFAULT_SOURCE, demo_families(), family_id="ai.variation.001", marks=3))[-1]["draft"]


def edit(draft, ranges=None, **changes):
    """The current family as edit fields; ``ranges`` replaces parameter bounds by name."""
    family = draft.current.family
    return {"stem_ms": family.stem.ms, "stem_en": family.stem.en, "relation": family.relation,
            "parameters": [{**p.model_dump(), **(ranges or {}).get(p.name, {})} for p in family.parameters],
            "derived": [d.model_dump() for d in family.derived], **changes}


def revision(draft, ranges=None, **changes):
    return RevisionRequest.model_validate({**edit(draft, ranges, **changes), "version": draft.current.version})


def refused(status, call, *args):
    with pytest.raises(DraftError) as error:
        call(*args)
    assert error.value.status == status, error.value.message
    return error.value


def test_a_saved_edit_is_a_new_revision_with_fresh_validation(monkeypatch):
    draft = drafted(monkeypatch)
    # Prepend a note to the situation so the code-written question stays the final sentence.
    wording = "Beri perhatian. " + draft.current.family.stem.en
    revised = revise(draft, revision(draft, {"p": {"max": 11}}, stem_en=wording), demo_families(), NOW)
    assert revised.status == "validated" and [r.version for r in revised.revisions] == [1, 2] and draft.revisions == revised.revisions[:1]
    latest = revised.current
    assert (latest.author, latest.at, latest.notes) == ("examiner", NOW, ["English stem", "p 2–20 → 2–11"])
    assert latest.family.stem.en == wording and latest.family.parameters[1].max == 11 and latest.family.approval_status == "draft"
    assert (latest.validation.combinations, latest.validation.valid) == (80, 80) and latest.validation.passed
    assert all(s.values["p"] <= 11 for s in latest.validation.samples)


def test_a_failing_edit_blocks_approval_until_it_is_fixed(monkeypatch):
    draft = drafted(monkeypatch)
    narrow = revise(draft, revision(draft, {"k": {"max": 2}}), demo_families(), NOW)
    assert narrow.status == "failed" and narrow.current.notes == ["k 2–9 → 2–2"]
    assert set(failing(narrow.current.validation)) == {"instances", "answers"}
    refused(409, approve, narrow, 2, demo_families(), NOW)
    fixed = revise(narrow, revision(narrow, {"k": {"max": 9}}), demo_families(), NOW)
    assert fixed.status == "validated" and fixed.current.version == 3 and fixed.current.notes == ["k 2–2 → 2–9"]
    refused(409, approve, fixed, 2, demo_families(), NOW)
    approved, family = approve(fixed, 3, demo_families(), NOW)
    assert (approved.status, approved.approved_version, approved.decided_at, approved.family_record_id) == ("approved", 3, NOW, "family:ai.variation.001:v1")
    assert family.approval_status == "approved" and family.parameters == fixed.current.family.parameters
    assert approve(approved, 3, demo_families(), NOW) == (approved, family)
    refused(409, approve, approved, 2, demo_families(), NOW)


def test_unchanged_stale_and_terminal_edits_add_no_revision(monkeypatch):
    draft = drafted(monkeypatch)
    assert revise(draft, revision(draft), demo_families(), NOW) is draft
    stale = RevisionRequest.model_validate({**edit(draft, {"p": {"max": 12}}), "version": 2})
    refused(409, revise, draft, stale, demo_families(), NOW)
    approved, _ = approve(draft, 1, demo_families(), NOW)
    rejected = reject(draft, NOW)
    assert (rejected.status, rejected.decided_at) == ("rejected", NOW) and reject(rejected, NOW) is rejected
    for terminal in (approved, rejected):
        refused(409, revise, terminal, revision(terminal, {"p": {"max": 12}}), demo_families(), NOW)
    refused(409, approve, rejected, 1, demo_families(), NOW)
    refused(409, reject, approved, NOW)


def test_renamed_parameters_and_invalid_family_language_are_refused(monkeypatch):
    draft = drafted(monkeypatch)
    renamed = edit(draft)
    renamed["parameters"][1]["name"] = "q"
    assert "names cannot change" in refused(422, revise, draft, RevisionRequest.model_validate({**renamed, "version": 1}), demo_families(), NOW).message
    assert "could not be parsed" in refused(422, revise, draft, revision(draft, relation="r = k*"), demo_families(), NOW).message
    assert "p min: Input should be greater than or equal to 0" in refused(422, revise, draft, revision(draft, {"p": {"min": -1}}), demo_families(), NOW).message
    assert "The candidate cannot see p, r" in refused(422, revise, draft, revision(draft, stem_ms="Cari k.", stem_en="Find k."), demo_families(), NOW).message
    assert len(draft.revisions) == 1


def test_preview_resamples_unsaved_edits_without_a_model_call(monkeypatch):
    draft = drafted(monkeypatch)

    def no_model(*args, **kwargs):
        raise AssertionError("Preview must not call the model")
    monkeypatch.setattr(ollama, "chat_model", no_model)
    request = PreviewRequest.model_validate({**edit(draft, {"p": {"max": 12}}), "seed": 1})
    first = preview(draft, request)
    assert (first.combinations, first.checked, first.valid, first.distinct_answers) == (88, 88, 88, 8) and len(first.samples) == 3
    assert all(s.values["p"] <= 12 for s in first.samples) and preview(draft, request) == first
    assert [s.id for s in preview(draft, request.model_copy(update={"seed": 2})).samples] != [s.id for s in first.samples]
    assert len(draft.revisions) == 1


def test_approval_recheck_fails_after_a_sibling_was_approved(monkeypatch):
    draft = drafted(monkeypatch)
    sibling = draft.current.family.model_copy(update={"family_id": "ai.variation.002", "approval_status": "approved"})
    error = refused(422, approve, draft, 1, [*demo_families(), sibling], NOW)
    assert "Same structure and wording as ai.variation.002" in error.message
    assert error.draft.status == "failed" and len(error.draft.revisions) == 1 and error.draft.approved_version is None
    assert "siblings" in failing(error.draft.current.validation) and draft.status == "validated"


def test_preview_returns_the_requested_number_of_instances(monkeypatch):
    draft = drafted(monkeypatch)
    for count in (1, 12):
        request = PreviewRequest.model_validate({**edit(draft), "seed": 3, "count": count})
        samples = preview(draft, request).samples
        assert len(samples) == count and len({s.id for s in samples}) == count
    assert preview(draft, PreviewRequest.model_validate({**edit(draft), "seed": 3, "count": 12})).samples[:3] == \
        preview(draft, PreviewRequest.model_validate({**edit(draft), "seed": 3})).samples
    with pytest.raises(ValidationError):
        PreviewRequest.model_validate({**edit(draft), "seed": 3, "count": 13})


def test_compare_lists_exactly_the_changed_fields_and_checks(monkeypatch):
    draft = drafted(monkeypatch)
    wording = "Beri perhatian. " + draft.current.family.stem.en
    v2 = revise(draft, revision(draft, {"p": {"max": 11}}, stem_en=wording), demo_families(), NOW)
    v3 = revise(v2, revision(v2, {"k": {"max": 2}}), demo_families(), NOW)
    first = compare(v3, 1, 2)
    assert [(c.field, c.before, c.after) for c in first.changes] == [("stem.en", draft.current.family.stem.en, wording), ("parameters.p.max", 20, 11)]
    assert first.checks == [] and (first.base, first.head) == (1, 2)
    second = compare(v3, 2, 3)
    assert [(c.field, c.before, c.after) for c in second.changes] == [("parameters.k.max", 9, 2)]
    assert {(c.name, c.before, c.after) for c in second.checks} == {("instances", True, False), ("answers", True, False), ("concealment", True, False)}
    assert compare(v3, 3, 3).changes == []
    assert "Version 4 does not exist" in refused(404, compare, v3, 1, 4).message


def test_snapshots_identify_the_inventory_the_gates_ran_against(monkeypatch):
    draft = drafted(monkeypatch)
    inventory = snapshot(demo_families())
    assert draft.inventory == inventory and draft.current.inventory_sha256 == inventory.sha256
    assert [(k.family_id, k.version) for k in inventory.families] == sorted((f.family_id, f.version) for f in demo_families())
    assert snapshot(list(reversed(demo_families()))) == inventory
    other = demo_families()[0].model_copy(update={"version": 2})
    larger = snapshot([*demo_families(), other])
    assert larger.sha256 != inventory.sha256
    revised = revise(draft, revision(draft, {"p": {"max": 11}}), [*demo_families(), other], NOW)
    assert revised.current.inventory_sha256 == larger.sha256 and revised.inventory == inventory
    approved, _ = approve(revised, 2, demo_families(), NOW)
    assert approved.approved_inventory_sha256 == inventory.sha256 and approved.current.inventory_sha256 == inventory.sha256
    assert draft.approved_inventory_sha256 is None
