"""Typed Studio drafts: an immutable authoring record plus a list of revisions.

Every saved examiner edit becomes a new revision whose gates run again, so
evidence always belongs to the version it describes. Approval names the
reviewed version and repeats the gates against the current inventory.
Approved and rejected drafts are terminal. Nothing here calls the model.
"""
from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
import hashlib
import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, JsonValue, ValidationError

from antibocor.compiler.service import family_report, generate_instances
from antibocor.domain.expressions import ExpressionError
from antibocor.domain.models import MultipleChoiceFamily, Parameter, QuestionFamily, QuestionInstance, parse_family
from antibocor.studio.gates import ReviewFlag, Validation, validate
from antibocor.studio.retrieval import RetrievedChunk
from antibocor.studio.sources import SourceSummary, StrictModel


Format = Literal["numeric", "multiple_choice"]
Brief = Annotated[str, Field(min_length=1, max_length=200)]


class Attempt(StrictModel):
    """One model request: the stage it served, the fields it wrote and what the model returned.

    ``proposal`` is the parsed output, or None when it did not parse; ``output`` is the raw text, cut at 4000 characters.
    ``provenance`` says who observed the model: this server (Ollama) or the client that reported it, whose model identity is not attested.
    """
    attempt: int = Field(ge=1)
    kind: Literal["intent", "wording"]
    fields: list[str]
    model: str
    model_digest: str
    temperature: float
    seed: int
    latency_ms: int
    prompt_tokens: int | None
    output_tokens: int | None
    proposal: dict | None
    errors: list[str]
    output: str = Field(max_length=4000)
    provenance: Literal["server_observed", "client_reported"]


class FamilyKey(StrictModel):
    family_id: str
    version: int


class InventorySnapshot(StrictModel):
    """The approved family versions a draft was checked against; ``sha256`` hashes the sorted list."""
    families: list[FamilyKey]
    sha256: str


def snapshot(existing: Sequence[QuestionFamily]) -> InventorySnapshot:
    families = sorted(({"family_id": f.family_id, "version": f.version} for f in existing), key=lambda k: (k["family_id"], k["version"]))
    digest = hashlib.sha256(json.dumps(families, separators=(",", ":")).encode()).hexdigest()
    return InventorySnapshot(families=families, sha256=digest)


class Revision(StrictModel):
    version: int = Field(ge=1)
    author: Literal["model", "examiner"]
    at: datetime
    notes: list[str]
    family: QuestionFamily | None
    validation: Validation
    inventory_sha256: str  # the inventory the validation ran against


class Draft(StrictModel):
    id: str
    objective_id: str
    family_id: str
    format: Format
    brief: Brief | None
    status: Literal["failed", "validated", "approved", "rejected"]
    source: SourceSummary
    inventory: InventorySnapshot
    retrieved: list[RetrievedChunk]
    embedding_model: str
    attempts: list[Attempt]
    revisions: list[Revision] = Field(min_length=1)  # the last is current
    created_at: datetime
    decided_at: datetime | None
    approved_version: int | None
    approved_inventory_sha256: str | None
    family_record_id: str | None
    origin: Literal["live", "pregenerated"] = "live"  # pregenerated: recorded from a real local run and seeded on reset

    @property
    def current(self) -> Revision:
        return self.revisions[-1]


def origin_label(draft: Draft) -> str | None:
    """What a pre-generated draft is, for every surface that shows it; None for live drafts."""
    if draft.origin == "live":
        return None
    model = draft.attempts[0].model if draft.attempts else "an unknown model"
    return f"Pre-generated draft from a recorded local run on {draft.created_at:%-d %B %Y} with {model} (not live inference)"


PREGENERATED = Path(__file__).with_name("pregenerated")


def pregenerated(source: SourceSummary) -> list[Draft]:
    """The recorded drafts in ``pregenerated/``, back in their state before approval and citing the seeded ``source``."""
    drafts = []
    for path in sorted(PREGENERATED.glob("*.json")):
        draft = Draft.model_validate_json(path.read_text(encoding="utf-8"))
        drafts.append(draft.model_copy(update={"origin": "pregenerated", "status": "validated" if draft.current.validation.passed else "failed",
                                               "decided_at": None, "approved_version": None,
                                               "approved_inventory_sha256": None, "family_record_id": None, "source": source}))
    return drafts


class ParameterEdit(StrictModel):
    name: str
    min: int
    max: int
    step: int


class DerivedEdit(StrictModel):
    name: str
    expression: str


class QuantityEdit(StrictModel):
    name: str
    unit: str | None = None
    label_ms: str = Field(max_length=80)
    label_en: str = Field(max_length=80)


class DistractorEdit(StrictModel):
    expression: str = Field(max_length=120)
    rationale_ms: str = Field(max_length=200)
    rationale_en: str = Field(max_length=200)


class FamilyEdit(StrictModel):
    """What an examiner may change. Plain field types: the family language, not the request schema, phrases errors."""
    stem_ms: str = Field(max_length=600)
    stem_en: str = Field(max_length=600)
    relation: str = Field(max_length=120)
    parameters: list[ParameterEdit] = Field(min_length=1, max_length=5)
    derived: list[DerivedEdit] = Field(max_length=4)
    quantities: list[QuantityEdit] | None = None
    distractors: list[DistractorEdit] | None = None


class RevisionRequest(FamilyEdit):
    version: int


class PreviewRequest(FamilyEdit):
    seed: int = Field(ge=0, le=2**31 - 1)
    count: int = Field(3, ge=1, le=12)


class Preview(StrictModel):
    samples: list[QuestionInstance]
    combinations: int
    checked: int
    valid: int
    distinct_answers: int


class Approval(StrictModel):
    version: int


class FieldChange(StrictModel):
    field: str
    before: JsonValue
    after: JsonValue


class CheckChange(StrictModel):
    name: str
    before: bool | None
    after: bool | None


class RevisionDiff(StrictModel):
    base: int
    head: int
    changes: list[FieldChange]
    checks: list[CheckChange]
    flags_before: list[ReviewFlag]
    flags_after: list[ReviewFlag]


class DraftError(Exception):
    """A request the draft's state forbids (409) or an edit the family language rejects (422).

    ``draft`` is state to persist even though the request fails: a failed
    approval re-check records its validation.
    """

    def __init__(self, status: int, message: str, draft: Draft | None = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.draft = draft


def _open(draft: Draft) -> None:
    if draft.status in {"approved", "rejected"}:
        raise DraftError(409, f"This draft is {draft.status}; approved and rejected drafts cannot change.")


def _where(loc: tuple, edit: FamilyEdit) -> str:
    # parse_family is a discriminated union, so the error location may start with the variant tag.
    if loc and loc[0] in {"numeric", "multiple_choice"}:
        loc = loc[1:]
    if len(loc) == 3 and loc[0] in {"parameters", "derived"} and isinstance(loc[1], int):
        name = getattr(edit, loc[0])[loc[1]].name
        return f"{name} {loc[2]}" if loc[0] == "parameters" else name
    return {("stem", "ms"): "Malay stem", ("stem", "en"): "English stem"}.get(tuple(loc), "")


def _messages(exc: ValidationError, edit: FamilyEdit) -> str:
    messages = []
    for error in exc.errors()[:4]:
        message, where = str(error["msg"]).removeprefix("Value error, "), _where(error["loc"], edit)
        messages.append(f"{where}: {message}" if where else message)
    return "; ".join(messages)


def candidate(draft: Draft, edit: FamilyEdit) -> QuestionFamily:
    """The current family with the edited wording, ranges, derived expressions, relation, labels and distractors."""
    family = draft.current.family
    if family is None:
        raise DraftError(409, "This draft has no family to edit; draft a new family instead.")
    if [p.name for p in edit.parameters] != [p.name for p in family.parameters] or [d.name for d in edit.derived] != [d.name for d in family.derived]:
        raise DraftError(422, "Parameter and derived names cannot change.")
    quantities = [q.model_dump() for q in family.quantities]
    if edit.quantities is not None:
        if [q.name for q in edit.quantities] != [q["name"] for q in quantities]:
            raise DraftError(422, "Quantity names cannot change.")
        quantities = [{**current, "unit": new.unit, "label": {"ms": new.label_ms, "en": new.label_en}} for current, new in zip(quantities, edit.quantities)]
    data = {**family.model_dump(), "stem": {"ms": edit.stem_ms, "en": edit.stem_en}, "relation": edit.relation, "quantities": quantities,
            "parameters": [p.model_dump() for p in edit.parameters], "derived": [d.model_dump() for d in edit.derived], "approval_status": "draft"}
    if edit.distractors is not None:
        if not isinstance(family, MultipleChoiceFamily):
            raise DraftError(422, "This family has no distractors to edit.")
        data["distractors"] = [{"expression": d.expression, "rationale": {"ms": d.rationale_ms, "en": d.rationale_en}} for d in edit.distractors]
    try:
        return parse_family(data)
    except ValidationError as exc:
        raise DraftError(422, _messages(exc, edit)) from exc
    except ExpressionError as exc:
        raise DraftError(422, str(exc)) from exc


def _range(p: Parameter) -> str:
    return f"{p.min}–{p.max}" + (f" step {p.step}" if p.step != 1 else "")


def _changes(old: QuestionFamily, new: QuestionFamily) -> list[str]:
    notes = [label for label, a, b in (("Malay stem", old.stem.ms, new.stem.ms), ("English stem", old.stem.en, new.stem.en)) if a != b]
    notes += [f"{a.name} {_range(a)} → {_range(b)}" for a, b in zip(old.parameters, new.parameters) if a != b]
    notes += [f"{a.name} = {a.expression} → {b.expression}" for a, b in zip(old.derived, new.derived) if a != b]
    if old.relation != new.relation:
        notes.append(f"relation {old.relation} → {new.relation}")
    for a, b in zip(old.quantities, new.quantities):
        if a.unit != b.unit:
            notes.append(f"{a.name} unit {a.unit or '—'} → {b.unit or '—'}")
        if a.label != b.label:
            notes.append(f"{a.name} label “{a.label.en}” → “{b.label.en}”")
    if isinstance(old, MultipleChoiceFamily) and isinstance(new, MultipleChoiceFamily):
        for a, b in zip(old.distractors, new.distractors):
            if a != b:
                notes.append(f"distractor {a.expression} → {b.expression}")
    return notes


def _retrieved_ids(draft: Draft) -> list[str]:
    return [c.chunk_id for c in draft.retrieved]


def guided_review(validation: Validation) -> Validation:
    """Keep the examiner's brief and bilingual review visible on every recheck, and say when the structure is not new."""
    flag = ReviewFlag(name="guided_interpretation", detail="Confirm the selected structure and both languages match the examiner's brief; automated checks do not establish semantic equivalence.")
    shared = next((c.detail for c in validation.checks if c.name == "siblings" and c.detail.startswith("Shares its arithmetic structure")), None)
    flags = [flag, *(f for f in validation.flags if f.name not in {flag.name, "shared_structure"})]
    if shared:
        flags.append(ReviewFlag(name="shared_structure", detail=f"{shared}. It adds a wording, not a new independent structure."))
    return validation.model_copy(update={"flags": flags})


def _review_draft(draft: Draft, validation: Validation) -> Validation:
    return guided_review(validation) if any(attempt.kind == "intent" for attempt in draft.attempts) else validation


def revise(draft: Draft, request: RevisionRequest, existing: Sequence[QuestionFamily], now: datetime) -> Draft:
    """Append an examiner revision and re-run every gate; an identical edit changes nothing."""
    _open(draft)
    current = draft.current
    if request.version != current.version:
        raise DraftError(409, f"Version {request.version} is no longer current; the draft is at version {current.version}.")
    family = candidate(draft, request)
    if family == current.family:
        return draft
    validation = _review_draft(draft, validate(family, retrieved_ids=_retrieved_ids(draft), existing=existing))
    revision = Revision(version=current.version + 1, author="examiner", at=now, notes=_changes(current.family, family), family=family, validation=validation,
                        inventory_sha256=snapshot(existing).sha256)
    return draft.model_copy(update={"revisions": [*draft.revisions, revision], "status": "validated" if validation.passed else "failed"})


def preview(draft: Draft, request: PreviewRequest) -> Preview:
    """``count`` seeded sample instances and the counts for unsaved edits; a new seed resamples.
    No samples when the bounded report found no valid combination (see gates.samples).
    """
    family = candidate(draft, request)
    report = family_report(family)
    instances = generate_instances(family, seed=request.seed, limit=request.count) if report["valid"] else []
    return Preview(samples=instances, combinations=report["combinations"], checked=report["checked"], valid=report["valid"],
                   distinct_answers=report["distinct_answers"])


def _flatten(value, path: str = "") -> dict[str, JsonValue]:
    """Leaf values by dotted path; list items with a ``name`` are keyed by it, others by position."""
    if isinstance(value, dict):
        return {k: v for key, item in value.items() for k, v in _flatten(item, f"{path}{key}.").items()}
    if isinstance(value, list) and value:
        return {k: v for i, item in enumerate(value)
                for k, v in _flatten(item, f"{path}{item['name'] if isinstance(item, dict) and 'name' in item else i}.").items()}
    return {path.removesuffix("."): value}


def _revision(draft: Draft, version: int) -> Revision:
    found = next((r for r in draft.revisions if r.version == version), None)
    if found is None:
        raise DraftError(404, f"Version {version} does not exist; the draft has versions 1 to {draft.current.version}.")
    return found


def compare(draft: Draft, base: int, head: int) -> RevisionDiff:
    """Field, check and flag differences from version ``base`` to version ``head``."""
    old, new = _revision(draft, base), _revision(draft, head)
    before = _flatten(old.family.model_dump(mode="json")) if old.family else {}
    after = _flatten(new.family.model_dump(mode="json")) if new.family else {}
    changes = [FieldChange(field=f, before=before.get(f), after=after.get(f)) for f in dict.fromkeys([*before, *after]) if before.get(f) != after.get(f)]
    old_checks, new_checks = ({c.name: c.passed for c in r.validation.checks} for r in (old, new))
    checks = [CheckChange(name=n, before=old_checks.get(n), after=new_checks.get(n)) for n in dict.fromkeys([*old_checks, *new_checks])
              if old_checks.get(n) != new_checks.get(n)]
    return RevisionDiff(base=base, head=head, changes=changes, checks=checks, flags_before=old.validation.flags, flags_after=new.validation.flags)


def approve(draft: Draft, version: int, existing: Sequence[QuestionFamily], now: datetime) -> tuple[Draft, QuestionFamily]:
    """Approve the named current version after its gates pass again against ``existing``."""
    current = draft.current
    if draft.status == "approved" and draft.approved_version == version:
        return draft, current.family.model_copy(update={"approval_status": "approved"})
    _open(draft)
    if draft.status != "validated":
        raise DraftError(409, "The current version fails a check; save a version that passes before approving.")
    if version != current.version:
        raise DraftError(409, f"Version {version} is not the current version {current.version}; review the current version before approving.")
    validation = _review_draft(draft, validate(current.family, retrieved_ids=_retrieved_ids(draft), existing=existing))
    inventory_sha256 = snapshot(existing).sha256
    rechecked = current.model_copy(update={"validation": validation, "inventory_sha256": inventory_sha256})
    revisions = [*draft.revisions[:-1], rechecked]
    if not validation.passed:
        raise DraftError(422, "; ".join(c.detail for c in validation.checks if not c.passed),
                         draft=draft.model_copy(update={"status": "failed", "revisions": revisions}))
    family = current.family.model_copy(update={"approval_status": "approved"})
    return draft.model_copy(update={"status": "approved", "approved_version": version, "decided_at": now, "revisions": revisions,
                                    "approved_inventory_sha256": inventory_sha256, "family_record_id": f"family:{family.family_id}:v{family.version}"}), family


def reject(draft: Draft, now: datetime) -> Draft:
    if draft.status == "approved":
        raise DraftError(409, "Approved families cannot be rejected here.")
    if draft.status == "rejected":
        return draft
    return draft.model_copy(update={"status": "rejected", "decided_at": now})
