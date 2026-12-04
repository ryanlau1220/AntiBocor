"""Scenario state: seeding and reset, the active deployment view and compilation inputs.

Compilations are immutable. Deployments record which paper each batch will
sit; the active view combines them so every new incident is traced against
the papers actually in use, including activated reserves and replacements.
"""
from __future__ import annotations
from uuid import uuid4

from antibocor.compiler.fixtures import OBJECTIVES, demo_batches, demo_families, demo_request, demo_sites
from antibocor.domain.models import Compilation, CompileRequest, Objective
from antibocor.persistence import artifacts, db, repository
from antibocor.studio import drafts
from antibocor.studio.sources import DEFAULT_SOURCE, summarize

OPEN_STATUSES = {"confirmed", "planned", "resolved"}
epoch = uuid4().hex


def seed(session) -> None:
    repository.add_network(session, demo_sites(), demo_batches())
    source = DEFAULT_SOURCE.model_copy(update={"revision_id": uuid4().hex})
    repository.add_source(session, source)
    for family in demo_families():
        repository.add_family(session, family)
    for draft in drafts.pregenerated(summarize(source)):
        repository.save_draft(session, draft)


def reset(session) -> None:
    """Delete every record and seed the synthetic scenario. Callers hold db.lock."""
    hashes = repository.stored_hashes(session)
    db.truncate(session)
    seed(session)
    session.commit()
    global epoch
    epoch = uuid4().hex
    artifacts.remove(hashes)


def objectives() -> list[Objective]:
    return OBJECTIVES


def objective(objective_id: str) -> Objective | None:
    return next((o for o in OBJECTIVES if o.id == objective_id), None)


def all_forms(session, state: dict) -> dict:
    base = repository.compilation(session, state["compilation_id"])
    forms = {form.id: form for form in base.forms}
    for replacement_id in state["replacement_ids"]:
        forms.update({form.id: form for form in repository.compilation(session, replacement_id).forms})
    return forms


def active_view(session) -> Compilation | None:
    """The base compilation with each batch's active paper and unused reserves."""
    state = repository.current(session)
    if state is None:
        return None
    base = repository.compilation(session, state["compilation_id"])
    forms = all_forms(session, state)
    by_batch = {d["batch_id"]: d for d in repository.deployments(session, base.id)}
    assigned = {d["active_form_id"] for d in by_batch.values()}
    retired = {form_id for d in by_batch.values() for form_id in d["superseded_form_ids"]}
    view = [forms[by_batch[batch.id]["active_form_id"]].model_copy(update={"batch_id": batch.id, "is_reserve": False}) for batch in base.batches]
    view += [form for form in base.forms if form.is_reserve and form.id not in assigned and form.id not in retired]
    return base.model_copy(update={"forms": view})


def active_sittings(session) -> dict:
    """Sitting for each paper in use, including assigned reserves and replacements."""
    current = repository.current(session)
    if current is None:
        return {}
    view = active_view(session)
    form_ids = {form.id for form in view.forms}
    sittings = {}
    for compilation_id in [current["compilation_id"], *current["replacement_ids"]]:
        compilation = repository.compilation(session, compilation_id)
        for form in compilation.forms:
            if form.id in form_ids:
                sittings[form.id] = compilation.blueprint.sitting
    if set(sittings) != form_ids:
        raise ValueError("Missing sitting for an active paper")
    return sittings


def confirmed_exposure(session) -> tuple[set[str], set[str]]:
    return repository.exposure(session, OPEN_STATUSES)


def compile_inputs(session, view: Compilation | None = None) -> CompileRequest:
    """Current approved inventory, distribution and every confirmed exclusion."""
    request = demo_request()
    request.families = repository.latest_families(session)
    request.storage_sites, request.batches = repository.network(session)
    if view is not None:
        request.blueprint, request.batches, request.seed = view.blueprint, view.batches, view.seed
    instances, families = confirmed_exposure(session)
    request.excluded_instance_ids = sorted(instances)
    request.excluded_family_ids = sorted(families)
    return request
