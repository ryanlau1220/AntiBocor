"""Scenario state: seeding and reset, the active deployment view and compilation inputs.

Compilations are immutable. Deployments record which paper each batch will
sit; the active view combines them so every new incident is traced against
the papers actually in use, including activated reserves and replacements.
"""
from __future__ import annotations
from uuid import uuid4

from antibocor.compiler.booklet import booklet_families
from antibocor.compiler.fixtures import OBJECTIVES, demo_families
from antibocor.compiler.structured import structured_families
from antibocor.domain.models import BlueprintContent, Compilation, CompileRequest, Objective, StorageSite, parse_family
from antibocor.persistence import artifacts, db, repository
from antibocor.recovery import deployments
from antibocor.scenarios.presets import seed_content
from antibocor.studio import drafts
from antibocor.studio.sources import DEFAULT_SOURCE, summarize

OPEN_STATUSES = {"confirmed", "planned", "resolved"}
DEFAULT_SCENARIO = ("quick", "Quick demonstration", "quick")


def _seed_records(session, scenario_id: str, preset: str, params: dict | None) -> None:
    """The preset's network, the demo families, blueprint version 1 and the labelled pre-generated drafts."""
    network, blueprint = seed_content(preset, params)
    repository.add_network(session, scenario_id, network.storage_sites, network.batches)
    for family in [*demo_families(), *(booklet_families() if preset == "booklet" else []), *(structured_families() if preset == "structured" else [])]:
        repository.add_family(session, scenario_id, family)
    repository.add_blueprint(session, scenario_id, blueprint)
    source = repository.source(session, DEFAULT_SOURCE.id)
    for draft in drafts.pregenerated(summarize(source)) if source else []:
        repository.save_draft(session, scenario_id, draft)


def seed_scenario(session, scenario_id: str, name: str, preset: str, params: dict | None = None) -> None:
    repository.add_scenario(session, scenario_id, name, preset, params)
    _seed_records(session, scenario_id, preset, params)


def create_scenario(session, name: str, preset: str, params: dict | None = None) -> str:
    scenario_id = f"scn-{uuid4().hex[:12]}"
    seed_scenario(session, scenario_id, name, preset, params)
    return scenario_id


def duplicate_scenario(session, source_id: str, name: str) -> str:
    """A new scenario with the source's network, blueprint versions and family versions; no papers, drafts or incidents."""
    scenario_id = f"scn-{uuid4().hex[:12]}"
    source = repository.scenario(session, source_id)
    repository.add_scenario(session, scenario_id, name, source["preset"], source["preset_params"])
    repository.add_network(session, scenario_id, *repository.network(session, source_id))
    for blueprint in repository.blueprint_versions(session, source_id):
        repository.add_blueprint(session, scenario_id, BlueprintContent.model_validate(blueprint.model_dump(exclude={"version"})))
    for data in repository.family_records(session, source_id):
        repository.add_family(session, scenario_id, parse_family(data))
    return scenario_id


def reset_scenario(session, scenario_id: str) -> None:
    """Return one scenario to its preset and delete the files only it used. Callers hold db.lock."""
    hashes = repository.stored_hashes(session, scenario_id)
    repository.delete_scenario_records(session, scenario_id)
    record = repository.scenario(session, scenario_id)
    _seed_records(session, scenario_id, record["preset"], record["preset_params"])
    repository.bump_generation(session, scenario_id)
    session.commit()
    artifacts.remove(hashes - repository.stored_hashes(session, None))


def seed_database(session) -> None:
    """The shared source catalog and the quick scenario, made active."""
    repository.add_source(session, DEFAULT_SOURCE.model_copy(update={"revision_id": uuid4().hex}))
    seed_scenario(session, *DEFAULT_SCENARIO)
    repository.activate(session, DEFAULT_SCENARIO[0])


def reset_database(session) -> None:
    """Delete every record and file, then seed the shared catalog and the quick scenario. Callers hold db.lock."""
    hashes = repository.stored_hashes(session, None)
    db.truncate(session)
    seed_database(session)
    session.commit()
    artifacts.remove(hashes)


def objectives() -> list[Objective]:
    return OBJECTIVES


def objective(objective_id: str) -> Objective | None:
    return next((o for o in OBJECTIVES if o.id == objective_id), None)


def reserve_storage_site_id(sites: list[StorageSite]) -> str:
    return next(site.id for site in sites if site.kind == "reserve_store")


def all_forms(session, scenario_id: str, state: dict) -> dict:
    base = repository.compilation(session, scenario_id, state["compilation_id"])
    forms = {form.id: form for form in base.forms}
    for replacement_id in state["replacement_ids"]:
        forms.update({form.id: form for form in repository.compilation(session, scenario_id, replacement_id).forms})
    return forms


def active_view(session, scenario_id: str) -> Compilation | None:
    """The base compilation with each batch's active paper and unused reserves."""
    state = repository.current(session, scenario_id)
    if state is None:
        return None
    base = repository.compilation(session, scenario_id, state["compilation_id"])
    forms = all_forms(session, scenario_id, state)
    by_batch = {d["batch_id"]: d for d in repository.deployments(session, scenario_id, base.id)}
    assigned = {d["active_form_id"] for d in by_batch.values()}
    retired = {form_id for d in by_batch.values() for form_id in d["superseded_form_ids"]}
    view = [forms[by_batch[batch.id]["active_form_id"]].model_copy(update={"batch_id": batch.id, "is_reserve": False}) for batch in base.batches]
    view += [form for form in base.forms if form.is_reserve and form.id not in assigned and form.id not in retired]
    return base.model_copy(update={"forms": view})


def active_sittings(session, scenario_id: str) -> dict:
    """Sitting for each paper in use, including assigned reserves and replacements."""
    current = repository.current(session, scenario_id)
    if current is None:
        return {}
    view = active_view(session, scenario_id)
    form_ids = {form.id for form in view.forms}
    sittings = {}
    for compilation_id in [current["compilation_id"], *current["replacement_ids"]]:
        compilation = repository.compilation(session, scenario_id, compilation_id)
        for form in compilation.forms:
            if form.id in form_ids:
                sittings[form.id] = compilation.blueprint.sitting
    if set(sittings) != form_ids:
        raise ValueError("Missing sitting for an active paper")
    return sittings


def active_deployments(session, scenario_id: str) -> dict | None:
    """Original and active paper per batch, reserve states and reach metrics of the papers in use."""
    current = repository.current(session, scenario_id)
    if current is None:
        return None
    base = repository.compilation(session, scenario_id, current["compilation_id"])
    return deployments.active_deployments(base, active_view(session, scenario_id), repository.deployments(session, scenario_id, base.id),
                                          active_sittings(session, scenario_id), version=current["version"],
                                          shared=repository.latest_compilation(session, scenario_id, "shared"))


def confirmed_exposure(session, scenario_id: str) -> tuple[set[str], set[str]]:
    return repository.exposure(session, scenario_id, OPEN_STATUSES)


def compile_inputs(session, scenario_id: str, view: Compilation | None = None) -> CompileRequest:
    """The scenario's approved inventory, network, latest blueprint and every confirmed exclusion; with ``view``, that compilation's blueprint, batches and seed."""
    sites, batches = repository.network(session, scenario_id)
    blueprint, seed = (view.blueprint, view.seed) if view is not None else (repository.blueprint(session, scenario_id), 42)
    instances, families = confirmed_exposure(session, scenario_id)
    return CompileRequest(blueprint=blueprint, families=repository.latest_families(session, scenario_id), batches=view.batches if view is not None else batches,
                          storage_sites=sites, reserve_storage_site_id=reserve_storage_site_id(sites), reserve_count=blueprint.reserve_count, seed=seed,
                          excluded_instance_ids=sorted(instances), excluded_family_ids=sorted(families))
