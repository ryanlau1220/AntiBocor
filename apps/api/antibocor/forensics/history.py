"""Search preserved historical papers without changing the current impact view."""
from sqlalchemy import select

from antibocor.domain.models import Compilation
from antibocor.forensics.fusion import fuse
from antibocor.persistence import repository, schema

# The channel is deliberately bounded; do not silently present a partial search
# as complete. More extensive archives require an indexed/paginated search.
MAX_HISTORICAL_FORMS = 25


def capture_history(session, scenario_id: str, active: Compilation) -> dict:
    """Capture the scenario's non-active immutable papers while the caller holds the state lock."""
    active_ids = {form.id for form in active.forms}
    rows = list(session.execute(
        select(schema.Form.id, schema.Form.compilation_id)
        .join(schema.Compilation, (schema.Compilation.scenario_id == schema.Form.scenario_id) & (schema.Compilation.id == schema.Form.compilation_id))
        .where(schema.Form.scenario_id == scenario_id, schema.Form.id.not_in(active_ids))
        .order_by(schema.Compilation.created_at, schema.Form.position, schema.Form.id)
        .limit(MAX_HISTORICAL_FORMS + 1)
    ))
    if len(rows) > MAX_HISTORICAL_FORMS:
        return {"status": "limit_exceeded", "complete": False, "forms": []}
    compilations = {}
    forms = []
    for form_id, compilation_id in rows:
        if compilation_id not in compilations:
            compilations[compilation_id] = repository.compilation(session, scenario_id, compilation_id)
        compilation = compilations[compilation_id]
        form = next(form for form in compilation.forms if form.id == form_id)
        forms.append((compilation, form))
    return {"status": "ready", "complete": True, "forms": forms}


def search_history(extraction: dict, active: Compilation, history: dict) -> dict:
    """Find evidence-backed historical papers; never infer a current impact.

    Matching is done per paper, so later wording revisions sharing an instance ID
    cannot hide earlier text. No semantic model or candidate counts are used.
    """
    limitations = [
        "Historical results are leads for review, not proof of exposure or current impact.",
        "Historical matching uses printed codes, wording, numbers and equations; semantic ranking is not used.",
        "Current content references only identify matching instance or family IDs; the examiner must preview and confirm scope.",
    ]
    if not history["complete"]:
        return {"status": "limit_exceeded", "complete": False, "searched_forms": 0, "matches": [], "limitations": limitations + [f"More than {MAX_HISTORICAL_FORMS} historical papers exist; no historical papers were searched."]}
    active_instances = {item.id for form in active.forms for item in form.instances}
    active_families = {item.family_id for form in active.forms for item in form.instances}
    matches = []
    for compilation, form in history["forms"]:
        # Historic batch IDs may now identify entirely different active papers.
        # Remove their operational meaning inside fusion and never expose the
        # resulting lead as a confirmable current scope.
        view = compilation.model_copy(update={"forms": [form.model_copy(update={"batch_id": None, "is_reserve": True})]})
        result = fuse(extraction, view, {"status": "skipped", "candidates": []})
        paper = next((item for item in result["papers"] if item["form_id"] == form.id), None)
        if paper is None or not (paper["code"] or paper["questions"] or paper["families"]):
            continue
        # A decoded code identifies a copy, not which item was exposed. Its
        # dependencies are included only as possible current matches for review.
        questions = {item.id for item in form.instances} if paper["code"] else set(paper["questions"])
        families = ({item.family_id for item in form.instances} if paper["code"] else
                    set(paper["families"]) | {item.family_id for item in form.instances if item.id in questions})
        current = ([{"type": "instance", "id": item} for item in sorted(questions & active_instances)]
                   + [{"type": "family", "id": item} for item in sorted(families & active_families)])
        matches.append({"compilation_id": compilation.id, "form_id": form.id, "batch_id": form.batch_id,
                        "storage_site_id": form.storage_site_id, "is_reserve": form.is_reserve,
                        "code": paper["code"], "instance_ids": paper["questions"], "family_ids": paper["families"],
                        "current_content_matches": current, "contradictions": result["contradictions"]})
    return {"status": "completed", "complete": True, "searched_forms": len(history["forms"]), "matches": matches, "limitations": limitations}
