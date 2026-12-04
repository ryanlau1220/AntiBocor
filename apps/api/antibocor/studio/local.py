"""The Ollama executor: runs the guided pipeline's requests on the local model and yields progress events.

The pipeline owns every prompt, schema, check and gate (``pipeline.Authoring``);
this module only performs each request with Pydantic AI's native structured
output and reports what the model returned. The browser executor in ``runs``
drives the same pipeline.
"""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Sequence
import time
import uuid

import anyio
from pydantic import BaseModel
from pydantic_ai import Agent, NativeOutput
from pydantic_ai.exceptions import ModelAPIError, UnexpectedModelBehavior
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models import Model
from pydantic_ai.settings import ModelSettings

from antibocor.domain.models import Objective, QuestionFamily
from antibocor.studio import StudioError, ollama
from antibocor.studio.drafts import Format
from antibocor.studio.pipeline import Authoring, ClientGenerationRequest, ClientGenerationResult, ModelDescriptor, prepare
from antibocor.studio.sources import Source

# One request per attempt: the output type comes per request, and code, not the agent, decides what to retry.
AGENT = Agent(retries=0)


async def _request(model: Model, request: ClientGenerationRequest, output_type: type[BaseModel]) -> ModelResponse | None:
    """The model's response to ``request``; None when the model produced none. Output outside the schema is returned as text for the pipeline to reject."""
    settings: ModelSettings = {"temperature": request.temperature, "max_retries": 0, "seed": request.seed, "max_tokens": request.max_tokens,
                               "openai_reasoning_effort": "none"}  # Ollama's /v1 ignores `think` but honours this
    response = None
    try:
        async with AGENT.iter(request.prompt, output_type=NativeOutput(output_type), model=model, model_settings=settings) as run:
            async for node in run:
                if Agent.is_call_tools_node(node):
                    response = node.model_response
    except UnexpectedModelBehavior:  # output outside the schema or cut off
        pass
    return response


def _text(response: ModelResponse | None) -> str:
    return "".join(p.content for p in response.parts if isinstance(p, TextPart)) if response else ""


async def author(objective: Objective, source: Source, existing: Sequence[QuestionFamily], *, family_id: str, marks: int,
                 format: Format = "numeric", brief: str | None = None, model: str | None = None) -> AsyncIterator[dict]:
    """Yield progress events, then {"type": "result", "draft": Draft}.

    ``existing`` is every approved family (for the sibling and novelty gates).
    The model's weights load while retrieval runs. Blocking work runs in worker threads.
    """
    ollama.endpoint()
    model = model or ollama.authoring_model()
    digest = await anyio.to_thread.run_sync(ollama.model_digest, model)
    warming = asyncio.create_task(anyio.to_thread.run_sync(ollama.warm, model))
    yield {"type": "step", "name": "retrieve_sources", "status": "started"}
    plan = await anyio.to_thread.run_sync(lambda: prepare(objective, source, existing, family_id=family_id, marks=marks, format=format, brief=brief))
    yield {"type": "step", "name": "retrieve_sources", "status": "finished", "chunks": [f"{c.code} (p. {c.page})" if c.code else c.chunk_id for c in plan.retrieved]}
    authoring = Authoring(plan, uuid.uuid4().hex)
    await warming
    try:
        async with ollama.chat_client() as client:
            chat = ollama.chat_model(model, client)
            while authoring.request:
                request = authoring.request
                yield {"type": "step", "name": authoring.step_name(), "status": "started"}
                started = time.monotonic()
                response = await _request(chat, request, authoring.output_type)
                latency = round((time.monotonic() - started) * 1000)
                usage = response.usage if response else None
                result = ClientGenerationResult(run_id=request.run_id, stage=request.stage, attempt=request.attempt, text=_text(response)[:4000],
                                                model=ModelDescriptor(id=model, runtime="ollama", revision=digest), latency_ms=latency,
                                                prompt_tokens=usage.input_tokens if usage else None, output_tokens=usage.output_tokens if usage else None, error=None)
                yield {"type": "step", "name": authoring.step_name(), "status": "finished", "errors": []}
                for event in await anyio.to_thread.run_sync(lambda: authoring.submit(result, provenance="server_observed")):
                    yield event
    except ModelAPIError as exc:
        raise StudioError("model_request_failed", f"The local model request failed ({type(exc).__name__})") from exc
    yield {"type": "result", "draft": authoring.draft}
