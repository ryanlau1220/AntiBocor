"""Relational schema: core records with their dependency edges as foreign keys.

Every record belongs to one scenario: ``scenario_id`` leads its primary key and
every reference between records includes it, so no edge crosses scenarios. The
shared catalogs are the public corpus (sources, chunks) and the
content-addressed embedding caches (chunk_embeddings, instance_embeddings).

Typed documents the API returns are kept verbatim in JSON payload columns; the
other columns are projections of them. Free text (source text, titles, OCR text,
filenames) stays inside the payloads.
"""
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, MetaData, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention={
        "ix": "ix_%(column_0_label)s",
        "uq": "uq_%(table_name)s_%(column_0_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
        "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
        "pk": "pk_%(table_name)s",
    })


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def _scenario() -> Mapped[str]:
    return mapped_column(ForeignKey("scenarios.id"), primary_key=True)


def _scoped(columns: list[str], target: str, keys: list[str] = ["id"]) -> ForeignKeyConstraint:
    """A reference to ``target`` within the same scenario."""
    return ForeignKeyConstraint([*columns, "scenario_id"], [*(f"{target}.{key}" for key in keys), f"{target}.scenario_id"])


# Scenarios


class Scenario(Base):
    __tablename__ = "scenarios"
    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    preset: Mapped[str]
    # The generator parameters of a generated scenario, so a reset rebuilds the same network.
    preset_params: Mapped[dict | None] = mapped_column(JSON)
    # Incremented on every reset, so work started before one cannot save into the reseeded scenario.
    generation: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = _created_at()


class ActiveScenario(Base):
    __tablename__ = "active_scenario"
    __table_args__ = (CheckConstraint("id = 1", name="single"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    scenario_id: Mapped[str] = mapped_column(ForeignKey("scenarios.id"))


# Public corpus


class Source(Base):
    __tablename__ = "sources"
    id: Mapped[str] = mapped_column(primary_key=True)
    sha256: Mapped[str]
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = _created_at()


class Chunk(Base):
    __tablename__ = "chunks"
    source_id: Mapped[str] = mapped_column(ForeignKey("sources.id"), primary_key=True)
    id: Mapped[str] = mapped_column(primary_key=True)
    position: Mapped[int]
    sha256: Mapped[str]
    page: Mapped[int | None]
    code: Mapped[str | None]
    objective_id: Mapped[str | None]


class ChunkEmbedding(Base):
    __tablename__ = "chunk_embeddings"
    model: Mapped[str] = mapped_column(primary_key=True)
    sha256: Mapped[str] = mapped_column(primary_key=True)
    embedding: Mapped[list[float]] = mapped_column(Vector())


# Assessment inventory


class Family(Base):
    __tablename__ = "families"
    scenario_id: Mapped[str] = _scenario()
    id: Mapped[str] = mapped_column(primary_key=True)
    objective_id: Mapped[str]


class FamilyVersion(Base):
    __tablename__ = "family_versions"
    __table_args__ = (_scoped(["family_id"], "families"),)
    scenario_id: Mapped[str] = _scenario()
    family_id: Mapped[str] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    kind: Mapped[str]
    approval_status: Mapped[str]
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = _created_at()


class FamilySource(Base):
    __tablename__ = "family_sources"
    __table_args__ = (
        _scoped(["family_id", "version"], "family_versions", ["family_id", "version"]),
        ForeignKeyConstraint(["source_id", "chunk_id"], ["chunks.source_id", "chunks.id"]),
    )
    scenario_id: Mapped[str] = _scenario()
    family_id: Mapped[str] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    source_id: Mapped[str] = mapped_column(primary_key=True)
    chunk_id: Mapped[str] = mapped_column(primary_key=True)


class Instance(Base):
    __tablename__ = "instances"
    __table_args__ = (_scoped(["family_id"], "families"),)
    scenario_id: Mapped[str] = _scenario()
    id: Mapped[str] = mapped_column(primary_key=True)
    family_id: Mapped[str]


class InstanceEmbedding(Base):
    __tablename__ = "instance_embeddings"
    model: Mapped[str] = mapped_column(primary_key=True)
    sha256: Mapped[str] = mapped_column(primary_key=True)
    embedding: Mapped[list[float]] = mapped_column(Vector())


class Draft(Base):
    __tablename__ = "drafts"
    scenario_id: Mapped[str] = _scenario()
    id: Mapped[str] = mapped_column(primary_key=True)
    objective_id: Mapped[str]
    family_id: Mapped[str]
    status: Mapped[str]
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = _created_at()


# Distribution network


class StorageSite(Base):
    __tablename__ = "storage_sites"
    scenario_id: Mapped[str] = _scenario()
    id: Mapped[str] = mapped_column(primary_key=True)
    position: Mapped[int]
    name: Mapped[str]
    kind: Mapped[str]
    region: Mapped[str]


class Batch(Base):
    __tablename__ = "batches"
    __table_args__ = (_scoped(["storage_site_id"], "storage_sites"),)
    scenario_id: Mapped[str] = _scenario()
    id: Mapped[str] = mapped_column(primary_key=True)
    position: Mapped[int]
    name: Mapped[str]
    storage_site_id: Mapped[str]


class Centre(Base):
    __tablename__ = "centres"
    __table_args__ = (_scoped(["batch_id"], "batches"),)
    scenario_id: Mapped[str] = _scenario()
    id: Mapped[str] = mapped_column(primary_key=True)
    batch_id: Mapped[str]
    position: Mapped[int]
    name: Mapped[str]
    candidate_count: Mapped[int]


# Compilation and papers in use


class BlueprintVersion(Base):
    __tablename__ = "blueprint_versions"
    scenario_id: Mapped[str] = _scenario()
    version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    blueprint_id: Mapped[str]
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = _created_at()


class Compilation(Base):
    __tablename__ = "compilations"
    __table_args__ = (_scoped(["blueprint_version"], "blueprint_versions", ["version"]), _scoped(["base_compilation_id"], "compilations"))
    scenario_id: Mapped[str] = _scenario()
    id: Mapped[str] = mapped_column(primary_key=True)
    mode: Mapped[str]
    seed: Mapped[int]
    solver_status: Mapped[str]
    blueprint_version: Mapped[int]
    manifest: Mapped[dict] = mapped_column(JSON)
    request: Mapped[dict | None] = mapped_column(JSON)
    base_compilation_id: Mapped[str | None]
    created_at: Mapped[datetime] = _created_at()


class Form(Base):
    __tablename__ = "forms"
    __table_args__ = (_scoped(["compilation_id"], "compilations"), _scoped(["batch_id"], "batches"), _scoped(["storage_site_id"], "storage_sites"),
                      _scoped(["supersedes_form_id"], "forms"))
    scenario_id: Mapped[str] = _scenario()
    id: Mapped[str] = mapped_column(primary_key=True)
    compilation_id: Mapped[str]
    position: Mapped[int]
    batch_id: Mapped[str | None]
    is_reserve: Mapped[bool]
    storage_site_id: Mapped[str]
    supersedes_form_id: Mapped[str | None]


class FormInstance(Base):
    __tablename__ = "form_instances"
    __table_args__ = (_scoped(["form_id"], "forms"), _scoped(["instance_id"], "instances"))
    scenario_id: Mapped[str] = _scenario()
    form_id: Mapped[str] = mapped_column(primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    instance_id: Mapped[str]


class Artifact(Base):
    __tablename__ = "artifacts"
    __table_args__ = (_scoped(["form_id"], "forms"),)
    scenario_id: Mapped[str] = _scenario()
    form_id: Mapped[str] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(primary_key=True)
    sha256: Mapped[str]
    size: Mapped[int]
    created_at: Mapped[datetime] = _created_at()


class Deployment(Base):
    __tablename__ = "deployments"
    __table_args__ = (_scoped(["compilation_id"], "compilations"), _scoped(["batch_id"], "batches"), _scoped(["original_form_id"], "forms"),
                      _scoped(["active_form_id"], "forms"))
    scenario_id: Mapped[str] = _scenario()
    compilation_id: Mapped[str] = mapped_column(primary_key=True)
    batch_id: Mapped[str] = mapped_column(primary_key=True)
    original_form_id: Mapped[str]
    active_form_id: Mapped[str]


class DeploymentChange(Base):
    __tablename__ = "deployment_changes"
    __table_args__ = (_scoped(["compilation_id", "batch_id"], "deployments", ["compilation_id", "batch_id"]), _scoped(["plan_id"], "recovery_plans"),
                      _scoped(["from_form_id"], "forms"), _scoped(["to_form_id"], "forms"))
    id: Mapped[int] = mapped_column(primary_key=True)
    scenario_id: Mapped[str] = mapped_column(ForeignKey("scenarios.id"))
    compilation_id: Mapped[str]
    batch_id: Mapped[str]
    plan_id: Mapped[str]
    from_form_id: Mapped[str]
    to_form_id: Mapped[str]
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ScenarioState(Base):
    __tablename__ = "scenario_state"
    __table_args__ = (_scoped(["compilation_id"], "compilations"),)
    scenario_id: Mapped[str] = _scenario()
    compilation_id: Mapped[str]
    version: Mapped[int]


# Incidents and recovery


class Incident(Base):
    __tablename__ = "incidents"
    __table_args__ = (_scoped(["compilation_id"], "compilations"),)
    scenario_id: Mapped[str] = _scenario()
    id: Mapped[str] = mapped_column(primary_key=True)
    compilation_id: Mapped[str]
    status: Mapped[str]
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = _created_at()


class Evidence(Base):
    __tablename__ = "evidence"
    __table_args__ = (_scoped(["incident_id"], "incidents"),)
    scenario_id: Mapped[str] = _scenario()
    incident_id: Mapped[str] = mapped_column(primary_key=True)
    sha256: Mapped[str] = mapped_column(primary_key=True)
    mime_type: Mapped[str]
    size: Mapped[int]
    position: Mapped[int]
    created_at: Mapped[datetime] = _created_at()


class ExposedInstance(Base):
    __tablename__ = "exposed_instances"
    __table_args__ = (_scoped(["incident_id"], "incidents"), _scoped(["instance_id"], "instances"))
    scenario_id: Mapped[str] = _scenario()
    incident_id: Mapped[str] = mapped_column(primary_key=True)
    instance_id: Mapped[str] = mapped_column(primary_key=True)


class ExposedFamily(Base):
    __tablename__ = "exposed_families"
    __table_args__ = (_scoped(["incident_id"], "incidents"), _scoped(["family_id"], "families"))
    scenario_id: Mapped[str] = _scenario()
    incident_id: Mapped[str] = mapped_column(primary_key=True)
    family_id: Mapped[str] = mapped_column(primary_key=True)


class RecoveryPlan(Base):
    __tablename__ = "recovery_plans"
    __table_args__ = (_scoped(["incident_id"], "incidents"), _scoped(["replacement_compilation_id"], "compilations"))
    scenario_id: Mapped[str] = _scenario()
    id: Mapped[str] = mapped_column(primary_key=True)
    incident_id: Mapped[str]
    kind: Mapped[str]
    status: Mapped[str]
    applied: Mapped[bool]
    replacement_compilation_id: Mapped[str | None]
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = _created_at()
