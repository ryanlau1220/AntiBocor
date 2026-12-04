"""Local synthetic-data API. Model and CPU work run in worker threads."""
from __future__ import annotations

from fastapi import FastAPI

from antibocor.api import incidents, state, studio
from antibocor.api.common import Strict, lock
from antibocor.api.contracts import Deployment, Incident, Plan, ScenarioState
from antibocor.api.compiler_routes import router as compiler_router
from antibocor.domain.models import Batch, Compilation, Objective, QuestionFamily, Sitting, StorageSite
from antibocor.persistence import db, repository
from antibocor.persistence.db import Session
from antibocor.studio import ollama
from antibocor.studio.drafts import Draft
from antibocor.studio.sources import SourceSummary, summarize


class Network(Strict):
    storage_sites: list[StorageSite]
    batches: list[Batch]
    reserve_storage_site_id: str


class ScenarioResponse(Strict):
    objectives: list[Objective]
    network: Network
    sources: list[SourceSummary]
    families: list[QuestionFamily]
    drafts: list[Draft]
    compilation: Compilation | None
    active: Compilation | None
    active_sittings: dict[str, Sitting]
    state: ScenarioState | None
    deployments: list[Deployment]
    incidents: list[Incident]
    recovery_plans: list[Plan]
    artifacts: list[dict]


app = FastAPI(title="AntiBocor", version="0.2.0")
app.include_router(incidents.router)
app.include_router(studio.router)
app.include_router(compiler_router)


@app.get("/api/health")
def health():
    """Service status, including which configured local models Ollama can serve."""
    import os
    import httpx
    wanted = {"authoring": ollama.authoring_model(), "embedding": ollama.embedding_model()}
    try:
        tags = httpx.get(os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/") + "/api/tags", timeout=2, trust_env=False).json()
        installed = {m["name"] for m in tags.get("models", [])} | {m["name"].removesuffix(":latest") for m in tags.get("models", [])}
        models = {role: {"name": name, "available": name in installed} for role, name in wanted.items()}
        reachable = True
    except (httpx.HTTPError, ValueError, KeyError):
        models, reachable = {role: {"name": name, "available": False} for role, name in wanted.items()}, False
    return {"status": "ok", "data": "synthetic demo only", "ollama": {"reachable": reachable, "models": models}, "database": db.status()}


@app.get("/api/scenario", response_model=ScenarioResponse, response_model_exclude_unset=True)
def scenario():
    with Session() as session:
        current = repository.current(session)
        base = repository.compilation(session, current["compilation_id"]) if current else None
        storage_sites, batches = repository.network(session)
        return {
            "objectives": state.objectives(), "network": {"storage_sites": storage_sites, "batches": batches, "reserve_storage_site_id": "store-reserve"},
            "sources": [summarize(s) for s in repository.sources(session)], "families": repository.family_records(session), "drafts": repository.drafts(session),
            "compilation": base, "active": state.active_view(session), "active_sittings": state.active_sittings(session), "state": current,
            "deployments": repository.deployments(session, base.id) if base else [],
            "incidents": repository.incidents(session), "recovery_plans": repository.plans(session),
            "artifacts": repository.artifacts(session),
        }


@app.post("/api/reset")
def reset():
    with lock, Session() as session:
        state.reset(session)
    return {"status": "reset"}


