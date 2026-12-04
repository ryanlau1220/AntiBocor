"""Reads and writes of the core records. Payload columns hold the typed documents the API returns; key, state and edge columns are written from them in the same call.

Every scenario-scoped function takes the scenario's ID right after the session; sources are a shared catalog.
"""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
import hashlib
import json
from uuid import uuid4

from sqlalchemy import delete, func, null, select, union, update
from sqlalchemy.dialects.postgresql import distinct_on, insert

from antibocor.domain.models import Batch, Blueprint, BlueprintContent, Centre, Compilation, CompileRequest, QuestionFamily, StorageSite, parse_family
from antibocor.persistence import schema
from antibocor.studio.drafts import Draft
from antibocor.studio.sources import Source

# Scenarios


def add_scenario(session, scenario_id: str, name: str, preset: str, preset_params: dict | None = None) -> None:
    session.execute(insert(schema.Scenario).values(id=scenario_id, name=name, preset=preset, preset_params=preset_params, generation=0))


def _scenarios():
    table = schema.Scenario
    return select(table.id, table.name, table.preset, table.preset_params, table.generation, table.created_at)


def scenario(session, scenario_id: str) -> dict | None:
    row = session.execute(_scenarios().where(schema.Scenario.id == scenario_id)).first()
    return row._asdict() if row else None


def scenarios(session) -> list[dict]:
    return [row._asdict() for row in session.execute(_scenarios().order_by(schema.Scenario.created_at, schema.Scenario.id))]


def active_scenario_id(session) -> str | None:
    return session.scalar(select(schema.ActiveScenario.scenario_id))


def activate(session, scenario_id: str) -> None:
    statement = insert(schema.ActiveScenario).values(id=1, scenario_id=scenario_id)
    session.execute(statement.on_conflict_do_update(index_elements=[schema.ActiveScenario.id], set_={"scenario_id": statement.excluded.scenario_id}))


def bump_generation(session, scenario_id: str) -> None:
    session.execute(update(schema.Scenario).where(schema.Scenario.id == scenario_id).values(generation=schema.Scenario.generation + 1))


def delete_scenario_records(session, scenario_id: str) -> None:
    """Delete every record of the scenario, keeping the scenario itself and the active-scenario pointer."""
    kept = {schema.Scenario.__table__, schema.ActiveScenario.__table__}
    for table in reversed(schema.Base.metadata.sorted_tables):
        if table not in kept and "scenario_id" in table.c:
            session.execute(delete(table).where(table.c.scenario_id == scenario_id))


# Distribution network


def add_network(session, scenario_id: str, sites: Sequence[StorageSite], batches: Sequence[Batch]) -> None:
    session.execute(insert(schema.StorageSite), [{"scenario_id": scenario_id, "id": site.id, "position": i, "name": site.name, "kind": site.kind, "region": site.region}
                                                 for i, site in enumerate(sites)])
    session.execute(insert(schema.Batch), [{"scenario_id": scenario_id, "id": batch.id, "position": i, "name": batch.name, "storage_site_id": batch.storage_site_id}
                                           for i, batch in enumerate(batches)])
    session.execute(insert(schema.Centre), [{"scenario_id": scenario_id, "id": centre.id, "batch_id": batch.id, "position": j, "name": centre.name,
                                             "candidate_count": centre.candidate_count} for batch in batches for j, centre in enumerate(batch.centres)])


def replace_network(session, scenario_id: str, sites: Sequence[StorageSite], batches: Sequence[Batch]) -> None:
    """Replace the scenario's whole network in the caller's transaction."""
    for table in (schema.Centre, schema.Batch, schema.StorageSite):
        session.execute(delete(table).where(table.scenario_id == scenario_id))
    add_network(session, scenario_id, sites, batches)


def network(session, scenario_id: str) -> tuple[list[StorageSite], list[Batch]]:
    site, batch, centre = schema.StorageSite, schema.Batch, schema.Centre
    sites = [StorageSite(id=row.id, name=row.name, kind=row.kind, region=row.region)
             for row in session.execute(select(site.id, site.name, site.kind, site.region).where(site.scenario_id == scenario_id).order_by(site.position))]
    centres = defaultdict(list)
    for row in session.execute(select(centre.batch_id, centre.id, centre.name, centre.candidate_count).where(centre.scenario_id == scenario_id).order_by(centre.position)):
        centres[row.batch_id].append(Centre(id=row.id, name=row.name, candidate_count=row.candidate_count))
    batches = [Batch(id=row.id, name=row.name, storage_site_id=row.storage_site_id, centres=centres[row.id])
               for row in session.execute(select(batch.id, batch.name, batch.storage_site_id).where(batch.scenario_id == scenario_id).order_by(batch.position))]
    return sites, batches


# Public corpus


def add_source(session, source: Source) -> None:
    session.execute(insert(schema.Source).values(id=source.id, sha256=source.sha256, data=source.model_dump(mode="json")))
    session.execute(insert(schema.Chunk), [{"source_id": source.id, "id": chunk.id, "position": i, "sha256": chunk.sha256, "page": chunk.page, "code": chunk.code,
                                            "objective_id": chunk.objective_id} for i, chunk in enumerate(source.chunks)])


def source(session, source_id: str) -> Source | None:
    data = session.scalar(select(schema.Source.data).where(schema.Source.id == source_id))
    return Source.model_validate(data) if data is not None else None


def map_chunks(session, source_id: str, objective_id: str, chunk_ids: Sequence[str]) -> Source:
    """Tag exactly ``chunk_ids`` with the objective, clear it from the source's other chunks and give the source a new revision.

    The caller checks that the source and every chunk exist.
    """
    current = source(session, source_id)
    chosen = set(chunk_ids)
    chunks = []
    for chunk in current.chunks:
        tag = objective_id if chunk.id in chosen else None if chunk.objective_id == objective_id else chunk.objective_id
        if tag != chunk.objective_id:
            session.execute(update(schema.Chunk).where(schema.Chunk.source_id == source_id, schema.Chunk.id == chunk.id).values(objective_id=tag))
        chunks.append(chunk.model_copy(update={"objective_id": tag}))
    mapped = current.model_copy(update={"revision_id": uuid4().hex, "chunks": chunks})
    session.execute(update(schema.Source).where(schema.Source.id == source_id).values(data=mapped.model_dump(mode="json")))
    return mapped


def sources(session) -> list[Source]:
    return [Source.model_validate(data) for data in session.scalars(select(schema.Source.data).order_by(schema.Source.created_at, schema.Source.id))]


# Assessment inventory


def add_family(session, scenario_id: str, family: QuestionFamily) -> None:
    """Store a family version with its source edges. Versions are immutable, so storing one again changes nothing."""
    existing = session.get(schema.FamilyVersion, (scenario_id, family.family_id, family.version))
    if existing is not None and existing.data != family.model_dump(mode="json"):
        raise ValueError("A different family version already uses this identity")
    session.execute(insert(schema.Family).values(scenario_id=scenario_id, id=family.family_id, objective_id=family.objective_id).on_conflict_do_nothing())
    session.execute(insert(schema.FamilyVersion).values(scenario_id=scenario_id, family_id=family.family_id, version=family.version, kind=family.kind,
                                                        approval_status=family.approval_status, data=family.model_dump(mode="json")).on_conflict_do_nothing())
    edges = dict.fromkeys((ref.document_version_id, ref.chunk_id) for ref in family.source_refs)
    session.execute(insert(schema.FamilySource).on_conflict_do_nothing(),
                    [{"scenario_id": scenario_id, "family_id": family.family_id, "version": family.version, "source_id": source_id, "chunk_id": chunk_id}
                     for source_id, chunk_id in edges])


def family_records(session, scenario_id: str) -> list[dict]:
    version = schema.FamilyVersion
    return list(session.scalars(select(version.data).where(version.scenario_id == scenario_id).order_by(version.created_at, version.family_id, version.version)))


def latest_families(session, scenario_id: str) -> list[QuestionFamily]:
    """The latest approved version of every family, sorted by family ID."""
    version = schema.FamilyVersion
    latest = (select(version.data).where(version.scenario_id == scenario_id, version.approval_status == "approved")
              .ext(distinct_on(version.family_id)).order_by(version.family_id, version.version.desc()))
    return sorted((parse_family(data) for data in session.scalars(latest)), key=lambda family: family.family_id)


def taken_family_ids(session, scenario_id: str) -> set[str]:
    return set(session.scalars(union(select(schema.Family.id).where(schema.Family.scenario_id == scenario_id),
                                     select(schema.Draft.family_id).where(schema.Draft.scenario_id == scenario_id))))


def draft(session, scenario_id: str, draft_id: str) -> dict | None:
    return session.scalar(select(schema.Draft.data).where(schema.Draft.scenario_id == scenario_id, schema.Draft.id == draft_id))


def drafts(session, scenario_id: str) -> list[dict]:
    return list(session.scalars(select(schema.Draft.data).where(schema.Draft.scenario_id == scenario_id).order_by(schema.Draft.created_at, schema.Draft.id)))


def save_draft(session, scenario_id: str, draft: Draft) -> None:
    statement = insert(schema.Draft).values(scenario_id=scenario_id, id=draft.id, objective_id=draft.objective_id, family_id=draft.family_id, status=draft.status,
                                            data=draft.model_dump(mode="json"))
    session.execute(statement.on_conflict_do_update(index_elements=[schema.Draft.scenario_id, schema.Draft.id],
                                                    set_={"status": statement.excluded.status, "data": statement.excluded.data}))


# Blueprints


def add_blueprint(session, scenario_id: str, content: BlueprintContent) -> Blueprint:
    """Store ``content`` as the scenario's next blueprint version; earlier versions never change."""
    table = schema.BlueprintVersion
    latest = session.scalar(select(func.max(table.version)).where(table.scenario_id == scenario_id)) or 0
    blueprint = Blueprint.model_validate({**content.model_dump(), "version": latest + 1})
    session.execute(insert(table).values(scenario_id=scenario_id, version=blueprint.version, blueprint_id=blueprint.id, data=blueprint.model_dump(mode="json")))
    return blueprint


def blueprint(session, scenario_id: str) -> Blueprint | None:
    """The scenario's latest blueprint version."""
    table = schema.BlueprintVersion
    data = session.scalar(select(table.data).where(table.scenario_id == scenario_id).order_by(table.version.desc()).limit(1))
    return Blueprint.model_validate(data) if data is not None else None


def blueprint_versions(session, scenario_id: str) -> list[Blueprint]:
    table = schema.BlueprintVersion
    return [Blueprint.model_validate(data) for data in session.scalars(select(table.data).where(table.scenario_id == scenario_id).order_by(table.version))]


# Compilations and their papers


def add_compilation(session, scenario_id: str, compilation: Compilation, *, request: CompileRequest | None = None, base_compilation_id: str | None = None,
                    supersedes: Mapping[str, str] = {}) -> None:
    """Store an immutable compilation: its manifest, request, questions and papers, linked to the blueprint version it was made from.

    ``supersedes`` maps a replacement paper to the paper it replaces.
    """
    session.execute(insert(schema.Compilation).values(scenario_id=scenario_id, id=compilation.id, mode=compilation.mode, seed=compilation.seed,
                                                      solver_status=compilation.solver_status, blueprint_version=compilation.blueprint.version,
                                                      manifest=compilation.model_dump(mode="json"),
                                                      request=request.model_dump(mode="json") if request is not None else null(), base_compilation_id=base_compilation_id))
    instances = {item.id: item.family_id for form in compilation.forms for item in form.instances}
    session.execute(insert(schema.Instance).on_conflict_do_nothing(),
                    [{"scenario_id": scenario_id, "id": instance_id, "family_id": family_id} for instance_id, family_id in instances.items()])
    session.execute(insert(schema.Form), [{"scenario_id": scenario_id, "id": form.id, "compilation_id": compilation.id, "position": i, "batch_id": form.batch_id,
                                           "is_reserve": form.is_reserve, "storage_site_id": form.storage_site_id, "supersedes_form_id": supersedes.get(form.id)}
                                          for i, form in enumerate(compilation.forms)])
    session.execute(insert(schema.FormInstance), [{"scenario_id": scenario_id, "form_id": form.id, "position": j, "instance_id": item.id}
                                                  for form in compilation.forms for j, item in enumerate(form.instances)])


def compilation(session, scenario_id: str, compilation_id: str) -> Compilation | None:
    table = schema.Compilation
    manifest = session.scalar(select(table.manifest).where(table.scenario_id == scenario_id, table.id == compilation_id))
    return Compilation.model_validate(manifest) if manifest is not None else None


def latest_compilation(session, scenario_id: str, mode: str) -> Compilation | None:
    """The scenario's most recently issued compilation in ``mode``; recovery replacements are not issues."""
    table = schema.Compilation
    manifest = session.scalar(select(table.manifest).where(table.scenario_id == scenario_id, table.mode == mode, table.base_compilation_id.is_(None))
                              .order_by(table.created_at.desc(), table.id.desc()).limit(1))
    return Compilation.model_validate(manifest) if manifest is not None else None


def issued(session, scenario_id: str) -> bool:
    """Whether the scenario has any compilation."""
    return session.scalar(select(select(schema.Compilation.id).where(schema.Compilation.scenario_id == scenario_id).exists()))


def compilation_request(session, scenario_id: str, compilation_id: str) -> dict | None:
    """The request a compilation was made from; recovery replacements have none."""
    table = schema.Compilation
    return session.scalar(select(table.request).where(table.scenario_id == scenario_id, table.id == compilation_id))


def compilation_input(session, scenario_id: str, compilation_id: str) -> dict | None:
    """The stored request, or for a recovery replacement its plan and the papers it replaced."""
    table, plan, form = schema.Compilation, schema.RecoveryPlan, schema.Form
    row = session.execute(select(table.request).where(table.scenario_id == scenario_id, table.id == compilation_id)).first()
    if row is None:
        return None
    if row.request is not None:
        return row.request
    plan_id = session.scalar(select(plan.id).where(plan.scenario_id == scenario_id, plan.replacement_compilation_id == compilation_id))
    replaces = session.scalars(select(form.supersedes_form_id).where(form.scenario_id == scenario_id, form.compilation_id == compilation_id,
                                                                     form.supersedes_form_id.is_not(None)).order_by(form.position))
    return {"recovery_plan_id": plan_id, "replaces": list(replaces)}


def add_artifact(session, scenario_id: str, form_id: str, kind: str, sha256: str, size: int) -> None:
    session.execute(insert(schema.Artifact).values(scenario_id=scenario_id, form_id=form_id, kind=kind, sha256=sha256, size=size))


def _artifacts(scenario_id: str):
    artifact, form = schema.Artifact, schema.Form
    return (select(artifact.form_id, form.compilation_id, artifact.kind, artifact.sha256)
            .join(form, (form.scenario_id == artifact.scenario_id) & (form.id == artifact.form_id)).where(artifact.scenario_id == scenario_id))


def artifact(session, scenario_id: str, form_id: str, kind: str) -> dict | None:
    row = session.execute(_artifacts(scenario_id).where(schema.Artifact.form_id == form_id, schema.Artifact.kind == kind)).first()
    return row._asdict() if row else None


def artifacts(session, scenario_id: str, compilation_id: str | None = None) -> list[dict]:
    statement = _artifacts(scenario_id).order_by(schema.Artifact.created_at, schema.Form.position, schema.Artifact.kind)
    if compilation_id is not None:
        statement = statement.where(schema.Form.compilation_id == compilation_id)
    return [row._asdict() for row in session.execute(statement)]


def stored_hashes(session, scenario_id: str | None) -> set[str]:
    """Hashes of the files a scenario's papers, marking schemes and evidence use; with ``None``, of every stored file, source originals included."""
    papers, evidence = select(schema.Artifact.sha256), select(schema.Evidence.sha256)
    if scenario_id is not None:
        return set(session.scalars(union(papers.where(schema.Artifact.scenario_id == scenario_id), evidence.where(schema.Evidence.scenario_id == scenario_id))))
    hashes = set(session.scalars(union(papers, evidence)))
    hashes.update(data["original_sha256"] for data in session.scalars(select(schema.Source.data)) if data.get("original_sha256"))
    return hashes


# Papers in use


def start_deployments(session, scenario_id: str, compilation: Compilation) -> None:
    """Every batch sits its primary paper, and the compilation becomes the one in use at version 1."""
    session.execute(insert(schema.Deployment), [{"scenario_id": scenario_id, "compilation_id": compilation.id, "batch_id": form.batch_id, "original_form_id": form.id,
                                                 "active_form_id": form.id} for form in compilation.forms if not form.is_reserve])
    statement = insert(schema.ScenarioState).values(scenario_id=scenario_id, compilation_id=compilation.id, version=1)
    session.execute(statement.on_conflict_do_update(index_elements=[schema.ScenarioState.scenario_id],
                                                    set_={"compilation_id": statement.excluded.compilation_id, "version": statement.excluded.version}))


def current(session, scenario_id: str) -> dict | None:
    state = session.execute(select(schema.ScenarioState.compilation_id, schema.ScenarioState.version).where(schema.ScenarioState.scenario_id == scenario_id)).first()
    if state is None:
        return None
    table = schema.Compilation
    replacements = select(table.id).where(table.scenario_id == scenario_id, table.base_compilation_id == state.compilation_id).order_by(table.created_at, table.id)
    return {"compilation_id": state.compilation_id, "version": state.version, "replacement_ids": list(session.scalars(replacements))}


def bump_version(session, scenario_id: str) -> None:
    table = schema.ScenarioState
    session.execute(update(table).where(table.scenario_id == scenario_id).values(version=table.version + 1))


def deployments(session, scenario_id: str, compilation_id: str) -> list[dict]:
    """Each batch's original and active paper with its history of changes, in the compilation's batch order."""
    change, table, form = schema.DeploymentChange, schema.Deployment, schema.Form
    changes = defaultdict(list)
    for row in session.execute(select(change.batch_id, change.plan_id, change.from_form_id, change.to_form_id, change.at)
                               .where(change.scenario_id == scenario_id, change.compilation_id == compilation_id).order_by(change.id)):
        changes[row.batch_id].append(row)
    rows = session.execute(select(table.batch_id, table.original_form_id, table.active_form_id)
                           .join(form, (form.scenario_id == table.scenario_id) & (form.id == table.original_form_id))
                           .where(table.scenario_id == scenario_id, table.compilation_id == compilation_id).order_by(form.position))
    return [{"compilation_id": compilation_id, "batch_id": row.batch_id, "original_form_id": row.original_form_id, "active_form_id": row.active_form_id,
             "superseded_form_ids": [c.from_form_id for c in changes[row.batch_id]],
             "history": [{"plan_id": c.plan_id, "from": c.from_form_id, "to": c.to_form_id, "at": c.at.isoformat()} for c in changes[row.batch_id]]} for row in rows]


def deployment(session, scenario_id: str, compilation_id: str, batch_id: str) -> dict | None:
    return next((d for d in deployments(session, scenario_id, compilation_id) if d["batch_id"] == batch_id), None)


def reassign(session, scenario_id: str, compilation_id: str, batch_id: str, form_id: str, plan_id: str, at: datetime) -> None:
    """Make ``form_id`` the batch's active paper and record the change from the previous one."""
    table = schema.Deployment
    key = (table.scenario_id == scenario_id, table.compilation_id == compilation_id, table.batch_id == batch_id)
    previous = session.scalar(select(table.active_form_id).where(*key))
    session.execute(update(table).where(*key).values(active_form_id=form_id))
    session.execute(insert(schema.DeploymentChange).values(scenario_id=scenario_id, compilation_id=compilation_id, batch_id=batch_id, plan_id=plan_id,
                                                           from_form_id=previous, to_form_id=form_id, at=at))


# Incidents and recovery


def save_incident(session, scenario_id: str, incident: dict) -> None:
    """Upsert the incident and replace its exposure edges with those of ``incident["exposure"]``."""
    table, instances, families = schema.Incident, schema.ExposedInstance, schema.ExposedFamily
    statement = insert(table).values(scenario_id=scenario_id, id=incident["id"], compilation_id=incident["compilation_id"], status=incident["status"], data=incident)
    session.execute(statement.on_conflict_do_update(index_elements=[table.scenario_id, table.id], set_={"status": statement.excluded.status, "data": statement.excluded.data}))
    session.execute(delete(instances).where(instances.scenario_id == scenario_id, instances.incident_id == incident["id"]))
    session.execute(delete(families).where(families.scenario_id == scenario_id, families.incident_id == incident["id"]))
    exposure = incident.get("exposure") or {}
    if exposure.get("instance_ids"):
        session.execute(insert(instances), [{"scenario_id": scenario_id, "incident_id": incident["id"], "instance_id": instance_id} for instance_id in exposure["instance_ids"]])
    if exposure.get("family_ids"):
        session.execute(insert(families), [{"scenario_id": scenario_id, "incident_id": incident["id"], "family_id": family_id} for family_id in exposure["family_ids"]])


def incident(session, scenario_id: str, incident_id: str) -> dict | None:
    return session.scalar(select(schema.Incident.data).where(schema.Incident.scenario_id == scenario_id, schema.Incident.id == incident_id))


def incidents(session, scenario_id: str) -> list[dict]:
    table = schema.Incident
    return list(session.scalars(select(table.data).where(table.scenario_id == scenario_id).order_by(table.created_at, table.id)))


def add_evidence(session, scenario_id: str, incident_id: str, sha256: str, mime_type: str, size: int, position: int) -> None:
    session.execute(insert(schema.Evidence).values(scenario_id=scenario_id, incident_id=incident_id, sha256=sha256, mime_type=mime_type, size=size, position=position))


def _evidence(scenario_id: str, incident_id: str):
    table = schema.Evidence
    return select(table.sha256, table.mime_type, table.size, table.position).where(table.scenario_id == scenario_id, table.incident_id == incident_id)


def evidence(session, scenario_id: str, incident_id: str, sha256: str) -> dict | None:
    row = session.execute(_evidence(scenario_id, incident_id).where(schema.Evidence.sha256 == sha256)).first()
    return row._asdict() if row else None


def evidence_files(session, scenario_id: str, incident_id: str) -> list[dict]:
    """An incident's stored evidence files in upload order."""
    return [row._asdict() for row in session.execute(_evidence(scenario_id, incident_id).order_by(schema.Evidence.position))]


def exposure(session, scenario_id: str, statuses: Iterable[str], *, exclude: str | None = None) -> tuple[set[str], set[str]]:
    """Instances and families exposed by the incidents in ``statuses``, leaving out ``exclude``."""
    selected = select(schema.Incident.id).where(schema.Incident.scenario_id == scenario_id, schema.Incident.status.in_(sorted(statuses)))
    if exclude is not None:
        selected = selected.where(schema.Incident.id != exclude)
    instance, family = schema.ExposedInstance, schema.ExposedFamily
    instances = set(session.scalars(select(instance.instance_id).where(instance.scenario_id == scenario_id, instance.incident_id.in_(selected))))
    families = set(session.scalars(select(family.family_id).where(family.scenario_id == scenario_id, family.incident_id.in_(selected))))
    return instances, families


def save_plan(session, scenario_id: str, plan: dict) -> None:
    table = schema.RecoveryPlan
    replacement = plan.get("replacement_compilation") if plan["applied"] else None
    statement = insert(table).values(scenario_id=scenario_id, id=plan["id"], incident_id=plan["incident_id"], kind=plan["kind"], status=plan["status"],
                                     applied=plan["applied"], replacement_compilation_id=replacement["id"] if replacement else None, data=plan)
    updated = ("kind", "status", "applied", "replacement_compilation_id", "data")
    session.execute(statement.on_conflict_do_update(index_elements=[table.scenario_id, table.id], set_={name: statement.excluded[name] for name in updated}))


def plan(session, scenario_id: str, plan_id: str) -> dict | None:
    return session.scalar(select(schema.RecoveryPlan.data).where(schema.RecoveryPlan.scenario_id == scenario_id, schema.RecoveryPlan.id == plan_id))


def plans(session, scenario_id: str) -> list[dict]:
    table = schema.RecoveryPlan
    return list(session.scalars(select(table.data).where(table.scenario_id == scenario_id).order_by(table.created_at, table.id)))
