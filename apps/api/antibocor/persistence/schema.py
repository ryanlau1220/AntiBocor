"""Relational schema: core records with their dependency edges as foreign keys.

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
    id: Mapped[str] = mapped_column(primary_key=True)
    objective_id: Mapped[str]


class FamilyVersion(Base):
    __tablename__ = "family_versions"
    family_id: Mapped[str] = mapped_column(ForeignKey("families.id"), primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    kind: Mapped[str]
    approval_status: Mapped[str]
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = _created_at()


class FamilySource(Base):
    __tablename__ = "family_sources"
    __table_args__ = (
        ForeignKeyConstraint(["family_id", "version"], ["family_versions.family_id", "family_versions.version"]),
        ForeignKeyConstraint(["source_id", "chunk_id"], ["chunks.source_id", "chunks.id"]),
    )
    family_id: Mapped[str] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    source_id: Mapped[str] = mapped_column(primary_key=True)
    chunk_id: Mapped[str] = mapped_column(primary_key=True)


class Instance(Base):
    __tablename__ = "instances"
    id: Mapped[str] = mapped_column(primary_key=True)
    family_id: Mapped[str] = mapped_column(ForeignKey("families.id"))


class InstanceEmbedding(Base):
    __tablename__ = "instance_embeddings"
    model: Mapped[str] = mapped_column(primary_key=True)
    sha256: Mapped[str] = mapped_column(primary_key=True)
    embedding: Mapped[list[float]] = mapped_column(Vector())


class Draft(Base):
    __tablename__ = "drafts"
    id: Mapped[str] = mapped_column(primary_key=True)
    objective_id: Mapped[str]
    family_id: Mapped[str]
    status: Mapped[str]
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = _created_at()


# Distribution network


class StorageSite(Base):
    __tablename__ = "storage_sites"
    id: Mapped[str] = mapped_column(primary_key=True)
    position: Mapped[int]
    name: Mapped[str]
    kind: Mapped[str]
    region: Mapped[str]


class Batch(Base):
    __tablename__ = "batches"
    id: Mapped[str] = mapped_column(primary_key=True)
    position: Mapped[int]
    name: Mapped[str]
    storage_site_id: Mapped[str] = mapped_column(ForeignKey("storage_sites.id"))


class Centre(Base):
    __tablename__ = "centres"
    id: Mapped[str] = mapped_column(primary_key=True)
    batch_id: Mapped[str] = mapped_column(ForeignKey("batches.id"))
    position: Mapped[int]
    name: Mapped[str]
    candidate_count: Mapped[int]


# Compilation and papers in use


class BlueprintVersion(Base):
    __tablename__ = "blueprint_versions"
    sha256: Mapped[str] = mapped_column(primary_key=True)
    blueprint_id: Mapped[str]
    data: Mapped[dict] = mapped_column(JSON)


class Compilation(Base):
    __tablename__ = "compilations"
    id: Mapped[str] = mapped_column(primary_key=True)
    mode: Mapped[str]
    seed: Mapped[int]
    solver_status: Mapped[str]
    blueprint_sha256: Mapped[str] = mapped_column(ForeignKey("blueprint_versions.sha256"))
    manifest: Mapped[dict] = mapped_column(JSON)
    request: Mapped[dict | None] = mapped_column(JSON)
    base_compilation_id: Mapped[str | None] = mapped_column(ForeignKey("compilations.id"))
    created_at: Mapped[datetime] = _created_at()


class Form(Base):
    __tablename__ = "forms"
    id: Mapped[str] = mapped_column(primary_key=True)
    compilation_id: Mapped[str] = mapped_column(ForeignKey("compilations.id"))
    position: Mapped[int]
    batch_id: Mapped[str | None] = mapped_column(ForeignKey("batches.id"))
    is_reserve: Mapped[bool]
    storage_site_id: Mapped[str] = mapped_column(ForeignKey("storage_sites.id"))
    supersedes_form_id: Mapped[str | None] = mapped_column(ForeignKey("forms.id"))


class FormInstance(Base):
    __tablename__ = "form_instances"
    form_id: Mapped[str] = mapped_column(ForeignKey("forms.id"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    instance_id: Mapped[str] = mapped_column(ForeignKey("instances.id"))


class Artifact(Base):
    __tablename__ = "artifacts"
    form_id: Mapped[str] = mapped_column(ForeignKey("forms.id"), primary_key=True)
    kind: Mapped[str] = mapped_column(primary_key=True)
    sha256: Mapped[str]
    size: Mapped[int]
    created_at: Mapped[datetime] = _created_at()


class Deployment(Base):
    __tablename__ = "deployments"
    compilation_id: Mapped[str] = mapped_column(ForeignKey("compilations.id"), primary_key=True)
    batch_id: Mapped[str] = mapped_column(ForeignKey("batches.id"), primary_key=True)
    original_form_id: Mapped[str] = mapped_column(ForeignKey("forms.id"))
    active_form_id: Mapped[str] = mapped_column(ForeignKey("forms.id"))


class DeploymentChange(Base):
    __tablename__ = "deployment_changes"
    __table_args__ = (ForeignKeyConstraint(["compilation_id", "batch_id"], ["deployments.compilation_id", "deployments.batch_id"]),)
    id: Mapped[int] = mapped_column(primary_key=True)
    compilation_id: Mapped[str]
    batch_id: Mapped[str]
    plan_id: Mapped[str] = mapped_column(ForeignKey("recovery_plans.id"))
    from_form_id: Mapped[str] = mapped_column(ForeignKey("forms.id"))
    to_form_id: Mapped[str] = mapped_column(ForeignKey("forms.id"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ScenarioState(Base):
    __tablename__ = "scenario_state"
    __table_args__ = (CheckConstraint("id = 1", name="single"),)
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    compilation_id: Mapped[str] = mapped_column(ForeignKey("compilations.id"))
    version: Mapped[int]


# Incidents and recovery


class Incident(Base):
    __tablename__ = "incidents"
    id: Mapped[str] = mapped_column(primary_key=True)
    compilation_id: Mapped[str] = mapped_column(ForeignKey("compilations.id"))
    status: Mapped[str]
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = _created_at()


class Evidence(Base):
    __tablename__ = "evidence"
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), primary_key=True)
    sha256: Mapped[str]
    mime_type: Mapped[str]
    size: Mapped[int]
    created_at: Mapped[datetime] = _created_at()


class ExposedInstance(Base):
    __tablename__ = "exposed_instances"
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), primary_key=True)
    instance_id: Mapped[str] = mapped_column(ForeignKey("instances.id"), primary_key=True)


class ExposedFamily(Base):
    __tablename__ = "exposed_families"
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), primary_key=True)
    family_id: Mapped[str] = mapped_column(ForeignKey("families.id"), primary_key=True)


class RecoveryPlan(Base):
    __tablename__ = "recovery_plans"
    id: Mapped[str] = mapped_column(primary_key=True)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"))
    kind: Mapped[str]
    status: Mapped[str]
    applied: Mapped[bool]
    replacement_compilation_id: Mapped[str | None] = mapped_column(ForeignKey("compilations.id"))
    data: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = _created_at()
