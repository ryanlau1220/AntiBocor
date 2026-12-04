"""Scenario management: presets, create, duplicate, activate and the editable network."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, File, HTTPException, Response, UploadFile
from pydantic import Field, model_validator

from antibocor.api import state
from antibocor.api.common import Strict, lock, require
from antibocor.api.contracts import ScenarioSummary
from antibocor.domain.network import Network
from antibocor.persistence import repository
from antibocor.persistence.db import Session
from antibocor.scenarios.generator import NetworkGenerator
from antibocor.scenarios.network_csv import MAX_CSV_BYTES, NetworkPreview, network_to_csv, parse_network_csv
from antibocor.scenarios.presets import PRESETS, PresetId

router = APIRouter(prefix="/api")


class PresetSummary(Strict):
    id: PresetId
    name: str
    description: str


class NewScenario(Strict):
    name: str = Field(min_length=1, max_length=80)
    preset: PresetId | Literal["generated"]
    generator: NetworkGenerator | None = None

    @model_validator(mode="after")
    def generator_only_when_generated(self):
        if (self.preset == "generated") != (self.generator is not None):
            raise ValueError("A generated scenario needs generator parameters; other presets take none")
        return self


class ScenarioName(Strict):
    name: str = Field(min_length=1, max_length=80)


def summary(session, scenario_id: str) -> dict:
    record = require(repository.scenario(session, scenario_id), 404, "Scenario not found")
    return {**{key: record[key] for key in ("id", "name", "preset")}, "created_at": record["created_at"].isoformat(),
            "issued": repository.issued(session, scenario_id), "active": repository.active_scenario_id(session) == scenario_id}


@router.get("/presets", response_model=list[PresetSummary])
def presets():
    return [{"id": key, "name": preset.name, "description": preset.description} for key, preset in PRESETS.items()]


@router.get("/scenarios", response_model=list[ScenarioSummary])
def scenarios():
    with Session() as session:
        return [summary(session, record["id"]) for record in repository.scenarios(session)]


@router.post("/scenarios", response_model=ScenarioSummary)
def create_scenario(body: NewScenario):
    """Create a scenario from a preset or from generator parameters; the active scenario does not change."""
    with lock, Session() as session:
        scenario_id = state.create_scenario(session, body.name, body.preset, body.generator.model_dump() if body.generator else None)
        session.commit()
        return summary(session, scenario_id)


@router.post("/scenarios/{scenario_id}/duplicate", response_model=ScenarioSummary)
def duplicate_scenario(scenario_id: str, body: ScenarioName):
    """Copy the network, blueprint versions and families into a new, unissued scenario."""
    with lock, Session() as session:
        require(repository.scenario(session, scenario_id), 404, "Scenario not found")
        copy_id = state.duplicate_scenario(session, scenario_id, body.name)
        session.commit()
        return summary(session, copy_id)


@router.post("/scenarios/{scenario_id}/activate", response_model=ScenarioSummary)
def activate_scenario(scenario_id: str):
    with lock, Session() as session:
        require(repository.scenario(session, scenario_id), 404, "Scenario not found")
        repository.activate(session, scenario_id)
        session.commit()
        return summary(session, scenario_id)


@router.get("/scenarios/{scenario_id}/network", response_model=Network)
def scenario_network(scenario_id: str):
    with Session() as session:
        require(repository.scenario(session, scenario_id), 404, "Scenario not found")
        storage_sites, batches = repository.network(session, scenario_id)
        return Network(storage_sites=storage_sites, batches=batches)


@router.put("/scenarios/{scenario_id}/network", response_model=Network)
def replace_network(scenario_id: str, network: Network):
    """Replace the whole network. Issued papers name its batches and centres, so it is fixed after the first compilation."""
    with lock, Session() as session:
        require(repository.scenario(session, scenario_id), 404, "Scenario not found")
        if repository.issued(session, scenario_id):
            raise HTTPException(409, "This scenario has issued papers; duplicate it to change its network")
        repository.replace_network(session, scenario_id, network.storage_sites, network.batches)
        session.commit()
        return network


@router.post("/scenarios/{scenario_id}/network/csv-preview", response_model=NetworkPreview)
def preview_network_csv(scenario_id: str, file: UploadFile = File(...)):
    """Parse a network CSV without saving it; commit the previewed network with PUT /network."""
    with Session() as session:
        require(repository.scenario(session, scenario_id), 404, "Scenario not found")
    return parse_network_csv(file.file.read(MAX_CSV_BYTES + 1))


@router.get("/network-csv/sample")
def sample_network_csv():
    return Response(network_to_csv(PRESETS["quick"].network()), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="sample-network.csv"'})
