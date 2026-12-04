"""Helpers shared by the API routers."""
from __future__ import annotations

from datetime import datetime, timezone

from ag_ui.core import RunAgentInput
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict

from antibocor.compiler.pdf import render_pdf
from antibocor.domain.models import Compilation
from antibocor.persistence import artifacts, repository
from antibocor.persistence.db import lock  # noqa: F401  (the routers import it from here)



class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def now() -> datetime:
    return datetime.now(timezone.utc)


def require(value, status: int, detail: str):
    if value is None or value is False:
        raise HTTPException(status, detail)
    return value


def forwarded_props(input: RunAgentInput, allowed: set[str]) -> dict:
    props = input.forwarded_props
    if not isinstance(props, dict) or set(props) - allowed or any(not isinstance(v, str) for v in props.values()):
        raise HTTPException(422, f"forwardedProps may contain only {', '.join(sorted(allowed))}")
    if not 1 <= len(input.thread_id) <= 128 or not 1 <= len(input.run_id) <= 128:
        raise HTTPException(422, "Thread and run IDs must contain 1 to 128 characters")
    return props


def active_scenario(session) -> str:
    return require(repository.active_scenario_id(session), 409, "No scenario is active")


def persist_artifacts(session, scenario_id: str, compilation: Compilation) -> None:
    # Render from the immutable snapshot once; preserve exactly what was issued.
    for form in compilation.forms:
        for kind, marking in (("paper", False), ("marking-scheme", True)):
            data = render_pdf(compilation, form.id, marking=marking)
            repository.add_artifact(session, scenario_id, form.id, kind, artifacts.write(data), len(data))
