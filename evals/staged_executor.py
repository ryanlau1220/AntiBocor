"""Run one case through the staged authoring contract, with a local Ollama model standing in for the browser worker.

This exercises the server side of the staged protocol (``antibocor.api.staged``: snapshot, request, raw result,
validation, save) with real model output. It is NOT a WebGPU measurement: the stand-in sends the request's prompt and
JSON schema to Ollama's /api/chat and returns the raw text, exactly the two shapes a browser adapter must handle. Run
the same cases in the browser with ``studio.py plan`` and ``studio.py report`` for the WebGPU numbers.
Needs a database of its own (see studio_screen.py) with the quick scenario seeded.
"""
from __future__ import annotations

import time

import httpx
from fastapi import HTTPException

from antibocor.api import staged
from antibocor.api.studio import StudioRunProps
from antibocor.compiler.fixtures import demo_families
from antibocor.persistence import db, repository
from antibocor.studio import ollama
from antibocor.studio.pipeline import MAX_OUTPUT_CHARS, ClientGenerationRequest, ClientGenerationResult, ModelDescriptor


def require_evaluation_database(database: str | None) -> None:
    """Never save evaluation drafts or simulate stale runs in the owner's database."""
    if not database or not database.startswith("antibocor_eval_"):
        raise SystemExit("Staged evaluation writes drafts and changes scenario state. Set POSTGRES_DB to an isolated database named antibocor_eval_... and seed it first.")


def chat_raw(request: ClientGenerationRequest, model: str) -> tuple[str, int, int | None, int | None]:
    """The raw text Ollama returns for the request under its JSON schema, with latency and token counts."""
    body = {"model": model, "messages": [{"role": "user", "content": request.prompt}], "stream": False, "think": False, "keep_alive": "30m",
            "format": request.json_schema, "options": {"temperature": request.temperature, "seed": request.seed, "num_predict": request.max_tokens}}
    started = time.monotonic()
    with httpx.Client(timeout=httpx.Timeout(600.0, connect=3.0), trust_env=False) as client:
        response = client.post(ollama.endpoint() + "/api/chat", json=body)
        response.raise_for_status()
        data = response.json()
    return data["message"]["content"], round((time.monotonic() - started) * 1000), data.get("prompt_eval_count"), data.get("eval_count")


def _change(kind: str) -> None:
    """Change the scenario or the approved inventory while the run waits for the client."""
    with db.lock, db.Session() as session:
        scenario_id = repository.active_scenario_id(session)
        if kind == "stale_generation":
            repository.bump_generation(session, scenario_id)
        else:
            repository.add_family(session, scenario_id, demo_families()[0].model_copy(update={"family_id": "eval.stale.001", "version": 1}))
        session.commit()


def run_case(case: dict, model: str, digest: str) -> tuple[list[dict], dict | None]:
    """The server's step trace ending in the draft, or (trace, {"stale": reason}) when the server rejected the run as stale."""
    require_evaluation_database(db.engine.url.database)
    public, events, draft = staged.start_turn(StudioRunProps(objective_id=case["objective_id"], format=case["format"], brief=case["brief"]))
    trace = list(events)
    changed = False
    while public.status == "awaiting_client":
        request = public.request
        if case.get("kind", "").startswith("stale") and request.stage == "wording" and not changed:
            _change(case["kind"])
            changed = True
        text, latency, prompt_tokens, output_tokens = chat_raw(request, model)
        too_large = len(text) > MAX_OUTPUT_CHARS
        result = ClientGenerationResult(run_id=request.run_id, stage=request.stage, attempt=request.attempt, text="" if too_large else text, model=ModelDescriptor(id=model, runtime="ollama-standin", revision=digest),
                                        latency_ms=latency, prompt_tokens=prompt_tokens, output_tokens=output_tokens,
                                        error="Model output exceeds the permitted size." if too_large else None)
        try:
            public, events, draft = staged.result_turn(public.run_id, result)
        except HTTPException as exc:
            detail = exc.detail if isinstance(exc.detail, dict) else {"code": str(exc.status_code), "message": str(exc.detail)}
            return trace, {"stale": detail["message"], "code": detail["code"]}
        trace += events
    return [*trace, {"type": "result", "draft": draft}], None
