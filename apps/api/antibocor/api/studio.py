"""Studio routes: curriculum sources, the authoring and review agent runs, and examiner revisions and decisions."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib

from ag_ui.core import RunAgentInput
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, ValidationError
from starlette.concurrency import run_in_threadpool

from antibocor.agent_ui.studio import stream_review, stream_studio
from antibocor.api import state
from antibocor.api.common import lock, now, require
from antibocor.compiler.fixtures import MARKS
from antibocor.domain.models import QuestionFamily
from antibocor.persistence import repository
from antibocor.persistence.db import Session
from antibocor.studio import drafts
from antibocor.studio.drafts import Approval, Draft, DraftError, Preview, PreviewRequest, RevisionRequest
from antibocor.studio.service import author
from antibocor.studio.sources import DEFAULT_SOURCE, SourceSummary, make_pdf_source, make_source, summarize

router = APIRouter()
MAX_SOURCE_BYTES = 10 * 1024 * 1024


class StudioRunProps(BaseModel):
    model_config = ConfigDict(extra="forbid")
    objective_id: str
    source_id: str = DEFAULT_SOURCE.id


class ReviewRunProps(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft_id: str


def _run_ids(input: RunAgentInput) -> None:
    if not 1 <= len(input.thread_id) <= 128 or not 1 <= len(input.run_id) <= 128:
        raise HTTPException(422, "Thread and run IDs must contain 1 to 128 characters")


def _draft(session, draft_id: str) -> Draft:
    return Draft.model_validate(require(repository.draft(session, draft_id), 404, "Draft not found"))


@contextmanager
def _http_errors():
    try:
        yield
    except DraftError as exc:
        raise HTTPException(exc.status, exc.message) from exc


@router.post("/api/sources/import", response_model=SourceSummary)
async def import_source(file: UploadFile = File(...), attribution: str = Form(..., min_length=2, max_length=200)):
    data = await file.read(MAX_SOURCE_BYTES + 1)
    if not data or len(data) > MAX_SOURCE_BYTES:
        raise HTTPException(422, "Sources must contain 1 byte to 10 MiB")
    digest = hashlib.sha256(data).hexdigest()
    title = (file.filename or "Imported source")[:200]
    license = "Supplied by the operator; authorization and licence must be verified"
    try:
        if file.content_type == "application/pdf" and data.startswith(b"%PDF-"):
            source = await run_in_threadpool(make_pdf_source, f"source-{digest[:20]}", title, data, license, attribution)
        elif file.content_type == "text/plain":
            source = make_source(f"source-{digest[:20]}", title, data.decode("utf-8"), license, attribution)
        else:
            raise HTTPException(422, "Import a UTF-8 text file or a PDF")
    except (UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(422, f"Source could not be read: {exc}") from exc
    with lock, Session() as session:
        if repository.source(session, source.id) is None:
            repository.add_source(session, source)
            session.commit()
    return summarize(source)


@router.post("/api/agents/studio/run")
def studio_agent_run(input: RunAgentInput):
    try:
        props = StudioRunProps.model_validate(input.forwarded_props)
    except ValidationError as exc:
        raise HTTPException(422, "forwardedProps must contain objective_id and may contain source_id") from exc
    _run_ids(input)
    objective = require(state.objective(props.objective_id), 422, "Choose a known objective")
    with Session() as session:
        source = require(repository.source(session, props.source_id), 404, "Source not found")
        existing = repository.latest_families(session)
        prefix = objective.id.split(".")[1]
        taken = repository.taken_family_ids(session)
        family_id = next(f"ai.{prefix}.{n:03d}" for n in range(1, 1000) if f"ai.{prefix}.{n:03d}" not in taken)

    def save(draft: Draft):
        with lock, Session() as session:
            repository.save_draft(session, draft)
            session.commit()

    run = lambda: author(objective, source, existing, family_id=family_id, marks=MARKS.get(objective.id, 3))  # noqa: E731
    return StreamingResponse(stream_studio(run, input.thread_id, input.run_id, save), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.post("/api/agents/studio/review")
def studio_review_run(input: RunAgentInput):
    """A short AG-UI run that delivers the review surface for a draft's current revision."""
    try:
        props = ReviewRunProps.model_validate(input.forwarded_props)
    except ValidationError as exc:
        raise HTTPException(422, "forwardedProps must contain draft_id") from exc
    _run_ids(input)
    with Session() as session:
        draft = _draft(session, props.draft_id)
    return StreamingResponse(stream_review(draft, input.thread_id, input.run_id), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.post("/api/drafts/{draft_id}/revisions", response_model=Draft)
def revise_draft(draft_id: str, request: RevisionRequest):
    """Save an examiner edit as a new revision; every gate runs again."""
    with lock, Session() as session, _http_errors():
        draft = drafts.revise(_draft(session, draft_id), request, repository.latest_families(session), now())
        repository.save_draft(session, draft)
        session.commit()
        return draft


@router.post("/api/drafts/{draft_id}/preview", response_model=Preview)
def preview_draft(draft_id: str, request: PreviewRequest):
    """Sample instances from unsaved edits. Read-only; no model call."""
    with Session() as session:
        draft = _draft(session, draft_id)
    with _http_errors():
        return drafts.preview(draft, request)


@router.post("/api/drafts/{draft_id}/approve", response_model=QuestionFamily)
def approve_draft(draft_id: str, approval: Approval):
    """Approve the named current version after a passing re-check against the approved inventory."""
    with lock, Session() as session:
        draft = _draft(session, draft_id)
        try:
            draft, family = drafts.approve(draft, approval.version, repository.latest_families(session), now())
        except DraftError as exc:
            if exc.draft is not None:
                repository.save_draft(session, exc.draft)
                session.commit()
            raise HTTPException(exc.status, exc.message) from exc
        repository.add_family(session, family)
        repository.save_draft(session, draft)
        session.commit()
        return family


@router.post("/api/drafts/{draft_id}/reject", response_model=Draft)
def reject_draft(draft_id: str):
    with lock, Session() as session, _http_errors():
        draft = drafts.reject(_draft(session, draft_id), now())
        repository.save_draft(session, draft)
        session.commit()
        return draft
