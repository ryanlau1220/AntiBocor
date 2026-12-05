"""Local synthetic-data API. Model and CPU work run in worker threads."""
from __future__ import annotations

from pathlib import Path
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from scalar_fastapi import get_scalar_api_reference

from antibocor.api import incidents, resilience, scenarios, staged, state, studio
from antibocor.api.common import Strict, active_scenario, lock
from antibocor.api.contracts import ActiveDeployments, Deployment, Incident, Plan, ScenarioState, ScenarioSummary
from antibocor.api.compiler_routes import router as compiler_router
from antibocor.domain.models import Batch, Blueprint, Compilation, Objective, QuestionFamily, Sitting, StorageSite
from antibocor.persistence import db, repository
from antibocor.persistence.db import Session
from antibocor.studio import StudioError, ollama
from antibocor.embeddings import provider
from antibocor.studio.drafts import Draft
from antibocor.studio.sources import SourceSummary, summarize


class WorkspaceNetwork(Strict):
    storage_sites: list[StorageSite]
    batches: list[Batch]
    reserve_storage_site_id: str


class ScenarioResponse(Strict):
    scenario: ScenarioSummary
    blueprint: Blueprint
    objectives: list[Objective]
    network: WorkspaceNetwork
    sources: list[SourceSummary]
    families: list[QuestionFamily]
    drafts: list[Draft]
    compilation: Compilation | None
    active: Compilation | None
    active_sittings: dict[str, Sitting]
    state: ScenarioState | None
    deployments: list[Deployment]
    active_deployments: ActiveDeployments | None
    incidents: list[Incident]
    recovery_plans: list[Plan]
    artifacts: list[dict]


app = FastAPI(title="AntiBocor", version="0.2.0", docs_url=None, redoc_url=None)
@app.get("/docs", include_in_schema=False)
def api_reference():
    return get_scalar_api_reference(openapi_url=app.openapi_url, title=app.title, telemetry=False, scalar_favicon_url="", scalar_js_url="/docs/scalar/standalone.js")
app.mount("/docs/scalar", StaticFiles(directory=Path(__file__).parent / "scalar"), name="scalar")
app.include_router(incidents.router)
app.include_router(resilience.router)
app.include_router(studio.router)
app.include_router(staged.router)
app.include_router(compiler_router)
app.include_router(scenarios.router)


@app.get("/api/health")
def health():
    """Service status, including which configured local models Ollama can serve."""
    import httpx
    wanted = {"authoring": ollama.authoring_model(), "embedding": ollama.embedding_model()}
    try:
        tags = httpx.get(ollama.endpoint() + "/api/tags", timeout=2, trust_env=False).json()
        installed = {m["name"] for m in tags.get("models", [])} | {m["name"].removesuffix(":latest") for m in tags.get("models", [])}
        models = {role: {"name": name, "available": name in installed} for role, name in wanted.items()}
        reachable = True
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError, StudioError):
        models, reachable = {role: {"name": name, "available": False} for role, name in wanted.items()}, False
    embedding = provider()
    database = db.status()
    return {"status": "ok" if database["reachable"] and database["migrated"] else "degraded", "data": "synthetic demo only", "ollama": {"reachable": reachable, "models": models}, "embeddings": {"name": embedding.name, "available": embedding.available()}, "database": database}


@app.get("/api/scenario", response_model=ScenarioResponse, response_model_exclude_unset=True)
def scenario():
    """The active scenario's workspace."""
    with Session() as session:
        scenario_id = active_scenario(session)
        current = repository.current(session, scenario_id)
        base = repository.compilation(session, scenario_id, current["compilation_id"]) if current else None
        storage_sites, batches = repository.network(session, scenario_id)
        return {
            "scenario": scenarios.summary(session, scenario_id),
            "blueprint": repository.blueprint(session, scenario_id),
            "objectives": state.objectives(),
            "network": {"storage_sites": storage_sites, "batches": batches, "reserve_storage_site_id": state.reserve_storage_site_id(storage_sites)},
            "sources": [summarize(s) for s in repository.sources(session)], "families": repository.family_records(session, scenario_id),
            "drafts": repository.drafts(session, scenario_id), "compilation": base, "active": state.active_view(session, scenario_id),
            "active_sittings": state.active_sittings(session, scenario_id), "state": current,
            "deployments": repository.deployments(session, scenario_id, base.id) if base else [],
            "active_deployments": state.active_deployments(session, scenario_id),
            "incidents": repository.incidents(session, scenario_id), "recovery_plans": repository.plans(session, scenario_id),
            "artifacts": repository.artifacts(session, scenario_id),
        }


@app.get("/api/active-deployments", response_model=ActiveDeployments | None, response_model_exclude_unset=True)
def active_deployments():
    """The active scenario's papers in use per batch, reserve states and reach metrics; null before the first compilation."""
    with Session() as session:
        return state.active_deployments(session, active_scenario(session))


@app.post("/api/reset")
def reset():
    """Return the active scenario to its preset."""
    with lock, Session() as session:
        state.reset_scenario(session, active_scenario(session))
    return {"status": "reset"}
