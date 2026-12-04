"""The only client of the local Ollama server used by the Studio: the chat model, embeddings and model digests.

Every request goes to localhost without proxies; cloud inference is not enabled.
"""
from __future__ import annotations

import math
import os
import re
from urllib.parse import urlparse

import httpx
import httpx2
from pydantic_ai.models import Model
from pydantic_ai.models.ollama import OllamaModel
from pydantic_ai.providers.ollama import OllamaProvider

from antibocor.studio import StudioError


def endpoint() -> str:
    url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"} or parsed.username or parsed.password:
        raise StudioError("cloud_disabled", "Ollama URL must use localhost; cloud inference is not enabled")
    return url


def authoring_model() -> str:
    return os.environ.get("OLLAMA_MODEL", "qwen3:8b")


def embedding_model() -> str:
    return os.environ.get("EMBEDDING_MODEL", "bge-m3")


def _client(timeout: float) -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(timeout, connect=3.0), trust_env=False)


def chat_client() -> httpx2.AsyncClient:
    return httpx2.AsyncClient(timeout=httpx2.Timeout(300.0, connect=3.0), trust_env=False)


def chat_model(model: str, client: httpx2.AsyncClient) -> Model:
    """The authoring model for Pydantic AI, through Ollama's OpenAI-compatible endpoint.

    Self-hosted Ollama enforces NativeOutput's JSON schema with grammar-constrained decoding.
    """
    return OllamaModel(model, provider=OllamaProvider(base_url=endpoint() + "/v1", http_client=client))


def warm(model: str, keep_alive: str = "30m") -> None:
    """Load the model's weights without generating, so the first draft request does not wait for them.

    A failure is not reported here: the draft request that follows reports an unavailable model.
    """
    try:
        with _client(180.0) as client:
            client.post(endpoint() + "/api/generate", json={"model": model, "keep_alive": keep_alive}).raise_for_status()
    except httpx.HTTPError:
        pass


def embed(model: str, texts: list[str]) -> list[list[float]]:
    """One finite vector per input text, in order."""
    unavailable = StudioError("embedding_unavailable", f"The local embedding model {model} is unavailable. Start Ollama and run `ollama pull {model}`.")
    try:
        with _client(120.0) as client:
            response = client.post(endpoint() + "/api/embed", json={"model": model, "input": texts, "truncate": False})
            response.raise_for_status()
            vectors = response.json()["embeddings"]
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise unavailable from exc
    if not isinstance(vectors, list) or len(vectors) != len(texts):
        raise unavailable
    for vector in vectors:
        if not isinstance(vector, list) or not vector or not all(isinstance(x, (int, float)) and math.isfinite(x) for x in vector):
            raise unavailable
    return [[float(x) for x in vector] for vector in vectors]


def model_digest(model: str) -> str:
    """The sha256 digest of the model's weights blob, from the FROM line of /api/show.

    Ollama 0.17.7 returns no digest field in /api/show.
    """
    try:
        with _client(30.0) as client:
            response = client.post(endpoint() + "/api/show", json={"model": model})
            if response.status_code == 404:
                raise StudioError("model_missing", f"The local model {model} is not installed. Run `ollama pull {model}`.")
            response.raise_for_status()
            modelfile = response.json().get("modelfile", "")
    except (httpx.HTTPError, ValueError, AttributeError) as exc:
        raise StudioError("model_unavailable", f"Ollama did not answer for {model} ({type(exc).__name__}). Start Ollama and run `ollama pull {model}`.") from exc
    match = re.search(r"^FROM\s+\S*sha256-([0-9a-f]{64})\s*$", modelfile if isinstance(modelfile, str) else "", re.MULTILINE)
    if not match:
        raise StudioError("model_digest_unknown", f"Ollama did not report the weights of {model}.")
    return f"sha256:{match.group(1)}"
