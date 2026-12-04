"""Reads and writes of the core records. Payload columns hold the typed documents the API returns; key, state and edge columns are written from them in the same call."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
import hashlib
import json
from uuid import uuid4

from sqlalchemy import delete, null, select, union, update
from sqlalchemy.dialects.postgresql import distinct_on, insert

from antibocor.domain.models import Batch, Centre, Compilation, CompileRequest, QuestionFamily, StorageSite, parse_family
from antibocor.persistence import schema
from antibocor.studio.drafts import Draft
from antibocor.studio.sources import Source

# Distribution network


def add_network(session, sites: Sequence[StorageSite], batches: Sequence[Batch]) -> None:
    session.execute(insert(schema.StorageSite), [{"id": site.id, "position": i, "name": site.name, "kind": site.kind, "region": site.region} for i, site in enumerate(sites)])
    session.execute(insert(schema.Batch), [{"id": batch.id, "position": i, "name": batch.name, "storage_site_id": batch.storage_site_id} for i, batch in enumerate(batches)])
    session.execute(insert(schema.Centre), [{"id": centre.id, "batch_id": batch.id, "position": j, "name": centre.name, "candidate_count": centre.candidate_count}
                                            for batch in batches for j, centre in enumerate(batch.centres)])


def network(session) -> tuple[list[StorageSite], list[Batch]]:
    site, batch, centre = schema.StorageSite, schema.Batch, schema.Centre
    sites = [StorageSite(id=row.id, name=row.name, kind=row.kind, region=row.region)
             for row in session.execute(select(site.id, site.name, site.kind, site.region).order_by(site.position))]
    centres = defaultdict(list)
    for row in session.execute(select(centre.batch_id, centre.id, centre.name, centre.candidate_count).order_by(centre.position)):
        centres[row.batch_id].append(Centre(id=row.id, name=row.name, candidate_count=row.candidate_count))
    batches = [Batch(id=row.id, name=row.name, storage_site_id=row.storage_site_id, centres=centres[row.id])
               for row in session.execute(select(batch.id, batch.name, batch.storage_site_id).order_by(batch.position))]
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


def add_family(session, family: QuestionFamily) -> None:
    """Store a family version with its source edges. Versions are immutable, so storing one again changes nothing."""
    existing = session.get(schema.FamilyVersion, (family.family_id, family.version))
    if existing is not None and existing.data != family.model_dump(mode="json"):
        raise ValueError("A different family version already uses this identity")
    session.execute(insert(schema.Family).values(id=family.family_id, objective_id=family.objective_id).on_conflict_do_nothing())
    session.execute(insert(schema.FamilyVersion).values(family_id=family.family_id, version=family.version, kind=family.kind, approval_status=family.approval_status,
                                                        data=family.model_dump(mode="json")).on_conflict_do_nothing())
    edges = dict.fromkeys((ref.document_version_id, ref.chunk_id) for ref in family.source_refs)
    session.execute(insert(schema.FamilySource).on_conflict_do_nothing(),
                    [{"family_id": family.family_id, "version": family.version, "source_id": source_id, "chunk_id": chunk_id} for source_id, chunk_id in edges])


def family_records(session) -> list[dict]:
    version = schema.FamilyVersion
    return list(session.scalars(select(version.data).order_by(version.created_at, version.family_id, version.version)))


def latest_families(session) -> list[QuestionFamily]:
    """The latest approved version of every family, sorted by family ID."""
    version = schema.FamilyVersion
    latest = select(version.data).where(version.approval_status == "approved").ext(distinct_on(version.family_id)).order_by(version.family_id, version.version.desc())
    return sorted((parse_family(data) for data in session.scalars(latest)), key=lambda family: family.family_id)


def taken_family_ids(session) -> set[str]:
    return set(session.scalars(union(select(schema.Family.id), select(schema.Draft.family_id))))


def draft(session, draft_id: str) -> dict | None:
    return session.scalar(select(schema.Draft.data).where(schema.Draft.id == draft_id))


def drafts(session) -> list[dict]:
    return list(session.scalars(select(schema.Draft.data).order_by(schema.Draft.created_at, schema.Draft.id)))


def save_draft(session, draft: Draft) -> None:
    statement = insert(schema.Draft).values(id=draft.id, objective_id=draft.objective_id, family_id=draft.family_id, status=draft.status, data=draft.model_dump(mode="json"))
    session.execute(statement.on_conflict_do_update(index_elements=[schema.Draft.id], set_={"status": statement.excluded.status, "data": statement.excluded.data}))


# Compilations and their papers


def _sha256(document) -> str:
    return hashlib.sha256(json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def add_compilation(session, compilation: Compilation, *, request: CompileRequest | None = None, base_compilation_id: str | None = None,
                    supersedes: Mapping[str, str] = {}) -> None:
    """Store an immutable compilation: its blueprint version, manifest, request, questions and papers.

    ``supersedes`` maps a replacement paper to the paper it replaces.
    """
    blueprint = compilation.blueprint.model_dump(mode="json")
    blueprint_sha256 = _sha256(blueprint)
    session.execute(insert(schema.BlueprintVersion).values(sha256=blueprint_sha256, blueprint_id=compilation.blueprint.id, data=blueprint).on_conflict_do_nothing())
    session.execute(insert(schema.Compilation).values(id=compilation.id, mode=compilation.mode, seed=compilation.seed, solver_status=compilation.solver_status,
                                                      blueprint_sha256=blueprint_sha256, manifest=compilation.model_dump(mode="json"),
                                                      request=request.model_dump(mode="json") if request is not None else null(), base_compilation_id=base_compilation_id))
    instances = {item.id: item.family_id for form in compilation.forms for item in form.instances}
    session.execute(insert(schema.Instance).on_conflict_do_nothing(), [{"id": instance_id, "family_id": family_id} for instance_id, family_id in instances.items()])
    session.execute(insert(schema.Form), [{"id": form.id, "compilation_id": compilation.id, "position": i, "batch_id": form.batch_id, "is_reserve": form.is_reserve,
                                           "storage_site_id": form.storage_site_id, "supersedes_form_id": supersedes.get(form.id)} for i, form in enumerate(compilation.forms)])
    session.execute(insert(schema.FormInstance), [{"form_id": form.id, "position": j, "instance_id": item.id} for form in compilation.forms for j, item in enumerate(form.instances)])


def compilation(session, compilation_id: str) -> Compilation | None:
    manifest = session.scalar(select(schema.Compilation.manifest).where(schema.Compilation.id == compilation_id))
    return Compilation.model_validate(manifest) if manifest is not None else None


def compilation_request(session, compilation_id: str) -> dict | None:
    """The request a compilation was made from; recovery replacements have none."""
    return session.scalar(select(schema.Compilation.request).where(schema.Compilation.id == compilation_id))


def compilation_input(session, compilation_id: str) -> dict | None:
    """The stored request, or for a recovery replacement its plan and the papers it replaced."""
    row = session.execute(select(schema.Compilation.request).where(schema.Compilation.id == compilation_id)).first()
    if row is None:
        return None
    if row.request is not None:
        return row.request
    plan_id = session.scalar(select(schema.RecoveryPlan.id).where(schema.RecoveryPlan.replacement_compilation_id == compilation_id))
    form = schema.Form
    replaces = session.scalars(select(form.supersedes_form_id).where(form.compilation_id == compilation_id, form.supersedes_form_id.is_not(None)).order_by(form.position))
    return {"recovery_plan_id": plan_id, "replaces": list(replaces)}


def add_artifact(session, form_id: str, kind: str, sha256: str, size: int) -> None:
    session.execute(insert(schema.Artifact).values(form_id=form_id, kind=kind, sha256=sha256, size=size))


def _artifacts():
    return select(schema.Artifact.form_id, schema.Form.compilation_id, schema.Artifact.kind, schema.Artifact.sha256).join(schema.Form, schema.Form.id == schema.Artifact.form_id)


def artifact(session, form_id: str, kind: str) -> dict | None:
    row = session.execute(_artifacts().where(schema.Artifact.form_id == form_id, schema.Artifact.kind == kind)).first()
    return row._asdict() if row else None


def artifacts(session, compilation_id: str | None = None) -> list[dict]:
    statement = _artifacts().order_by(schema.Artifact.created_at, schema.Form.position, schema.Artifact.kind)
    if compilation_id is not None:
        statement = statement.where(schema.Form.compilation_id == compilation_id)
    return [row._asdict() for row in session.execute(statement)]


def stored_hashes(session) -> set[str]:
    """Hashes of every stored file: sources, papers, marking schemes and evidence."""
    hashes = set(session.scalars(union(select(schema.Artifact.sha256), select(schema.Evidence.sha256))))
    hashes.update(data["original_sha256"] for data in session.scalars(select(schema.Source.data)) if data.get("original_sha256"))
    return hashes


# Papers in use


def start_deployments(session, compilation: Compilation) -> None:
    """Every batch sits its primary paper, and the compilation becomes the one in use at version 1."""
    session.execute(insert(schema.Deployment), [{"compilation_id": compilation.id, "batch_id": form.batch_id, "original_form_id": form.id, "active_form_id": form.id}
                                                for form in compilation.forms if not form.is_reserve])
    statement = insert(schema.ScenarioState).values(id=1, compilation_id=compilation.id, version=1)
    session.execute(statement.on_conflict_do_update(index_elements=[schema.ScenarioState.id],
                                                    set_={"compilation_id": statement.excluded.compilation_id, "version": statement.excluded.version}))


def current(session) -> dict | None:
    state = session.execute(select(schema.ScenarioState.compilation_id, schema.ScenarioState.version)).first()
    if state is None:
        return None
    table = schema.Compilation
    replacements = select(table.id).where(table.base_compilation_id == state.compilation_id).order_by(table.created_at, table.id)
    return {"compilation_id": state.compilation_id, "version": state.version, "replacement_ids": list(session.scalars(replacements))}


def bump_version(session) -> None:
    session.execute(update(schema.ScenarioState).values(version=schema.ScenarioState.version + 1))


def deployments(session, compilation_id: str) -> list[dict]:
    """Each batch's original and active paper with its history of changes, in the compilation's batch order."""
    change, table = schema.DeploymentChange, schema.Deployment
    changes = defaultdict(list)
    for row in session.execute(select(change.batch_id, change.plan_id, change.from_form_id, change.to_form_id, change.at).where(change.compilation_id == compilation_id).order_by(change.id)):
        changes[row.batch_id].append(row)
    rows = session.execute(select(table.batch_id, table.original_form_id, table.active_form_id).join(schema.Form, schema.Form.id == table.original_form_id)
                           .where(table.compilation_id == compilation_id).order_by(schema.Form.position))
    return [{"compilation_id": compilation_id, "batch_id": row.batch_id, "original_form_id": row.original_form_id, "active_form_id": row.active_form_id,
             "superseded_form_ids": [c.from_form_id for c in changes[row.batch_id]],
             "history": [{"plan_id": c.plan_id, "from": c.from_form_id, "to": c.to_form_id, "at": c.at.isoformat()} for c in changes[row.batch_id]]} for row in rows]


def deployment(session, compilation_id: str, batch_id: str) -> dict | None:
    return next((d for d in deployments(session, compilation_id) if d["batch_id"] == batch_id), None)


def reassign(session, compilation_id: str, batch_id: str, form_id: str, plan_id: str, at: datetime) -> None:
    """Make ``form_id`` the batch's active paper and record the change from the previous one."""
    table = schema.Deployment
    key = (table.compilation_id == compilation_id, table.batch_id == batch_id)
    previous = session.scalar(select(table.active_form_id).where(*key))
    session.execute(update(table).where(*key).values(active_form_id=form_id))
    session.execute(insert(schema.DeploymentChange).values(compilation_id=compilation_id, batch_id=batch_id, plan_id=plan_id, from_form_id=previous, to_form_id=form_id, at=at))


# Incidents and recovery


def save_incident(session, incident: dict) -> None:
    """Upsert the incident and replace its exposure edges with those of ``incident["exposure"]``."""
    statement = insert(schema.Incident).values(id=incident["id"], compilation_id=incident["compilation_id"], status=incident["status"], data=incident)
    session.execute(statement.on_conflict_do_update(index_elements=[schema.Incident.id], set_={"status": statement.excluded.status, "data": statement.excluded.data}))
    session.execute(delete(schema.ExposedInstance).where(schema.ExposedInstance.incident_id == incident["id"]))
    session.execute(delete(schema.ExposedFamily).where(schema.ExposedFamily.incident_id == incident["id"]))
    exposure = incident.get("exposure") or {}
    if exposure.get("instance_ids"):
        session.execute(insert(schema.ExposedInstance), [{"incident_id": incident["id"], "instance_id": instance_id} for instance_id in exposure["instance_ids"]])
    if exposure.get("family_ids"):
        session.execute(insert(schema.ExposedFamily), [{"incident_id": incident["id"], "family_id": family_id} for family_id in exposure["family_ids"]])


def incident(session, incident_id: str) -> dict | None:
    return session.scalar(select(schema.Incident.data).where(schema.Incident.id == incident_id))


def incidents(session) -> list[dict]:
    return list(session.scalars(select(schema.Incident.data).order_by(schema.Incident.created_at, schema.Incident.id)))


def add_evidence(session, incident_id: str, sha256: str, mime_type: str, size: int) -> None:
    session.execute(insert(schema.Evidence).values(incident_id=incident_id, sha256=sha256, mime_type=mime_type, size=size))


def evidence(session, incident_id: str) -> dict | None:
    row = session.execute(select(schema.Evidence.sha256, schema.Evidence.mime_type, schema.Evidence.size).where(schema.Evidence.incident_id == incident_id)).first()
    return row._asdict() if row else None


def exposure(session, statuses: Iterable[str], *, exclude: str | None = None) -> tuple[set[str], set[str]]:
    """Instances and families exposed by the incidents in ``statuses``, leaving out ``exclude``."""
    selected = select(schema.Incident.id).where(schema.Incident.status.in_(sorted(statuses)))
    if exclude is not None:
        selected = selected.where(schema.Incident.id != exclude)
    instances = set(session.scalars(select(schema.ExposedInstance.instance_id).where(schema.ExposedInstance.incident_id.in_(selected))))
    families = set(session.scalars(select(schema.ExposedFamily.family_id).where(schema.ExposedFamily.incident_id.in_(selected))))
    return instances, families


def save_plan(session, plan: dict) -> None:
    replacement = plan.get("replacement_compilation") if plan["applied"] else None
    statement = insert(schema.RecoveryPlan).values(id=plan["id"], incident_id=plan["incident_id"], kind=plan["kind"], status=plan["status"], applied=plan["applied"],
                                                   replacement_compilation_id=replacement["id"] if replacement else None, data=plan)
    updated = ("kind", "status", "applied", "replacement_compilation_id", "data")
    session.execute(statement.on_conflict_do_update(index_elements=[schema.RecoveryPlan.id], set_={name: statement.excluded[name] for name in updated}))


def plan(session, plan_id: str) -> dict | None:
    return session.scalar(select(schema.RecoveryPlan.data).where(schema.RecoveryPlan.id == plan_id))


def plans(session) -> list[dict]:
    return list(session.scalars(select(schema.RecoveryPlan.data).order_by(schema.RecoveryPlan.created_at, schema.RecoveryPlan.id)))
