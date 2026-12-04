"""Optional local embedding retrieval, independent of lexical evidence.

This is a ranking channel, not a calibrated classifier and not a decision to
confirm a compromise. Raw uploaded text must be synthetic or authorized. Stem
vectors are cached in pgvector by model weights and the SHA-256 of each stem as
embedded; the evidence text is embedded and never stored.
"""
from collections import defaultdict
import hashlib
import math
import os
from urllib.parse import urlparse
import time

import httpx

from antibocor.persistence.vectors import instance_vectors
from antibocor.studio import StudioError, ollama

MODEL = os.environ.get("EMBEDDING_MODEL", "bge-m3")
MAX_INSTANCES = 100
MAX_QUERY_CHARS = 2000


def _check(vectors: list) -> None:
    """Every vector must be a non-empty list of finite numbers of one shared dimension, with a non-zero norm."""
    dimension = len(vectors[0]) if isinstance(vectors[0], list) else 0
    for vector in vectors:
        if not isinstance(vector, list) or not vector or len(vector) != dimension:
            raise ValueError("Embedding dimensions do not match")
        if any(not isinstance(value, (int, float)) or not math.isfinite(value) for value in vector):
            raise ValueError("Embedding contains invalid values")
        if not math.hypot(*vector):
            raise ValueError("Embedding has zero magnitude")


def semantic_match(text: str, compilation, *, timeout_seconds: float = 30.0) -> dict:
    """Rank generated instances by local embedding cosine similarity.

    Malay and English stems are both embedded with the multilingual BGE-M3
    model; each instance takes its better language. No threshold is used;
    callers keep this channel separate from confirmation and abstention.
    """
    if not isinstance(text, str) or len(text) > MAX_QUERY_CHARS:
        raise ValueError("Semantic query must be at most 2000 characters")
    if not 0 < timeout_seconds <= 60:
        raise ValueError("Timeout must be between 0 and 60 seconds")
    records = {}
    forms = defaultdict(set)
    batches = defaultdict(set)
    for form in compilation.forms:
        for instance in form.instances:
            records[instance.id] = instance
            forms[instance.id].add(form.id)
            if form.batch_id is not None:
                batches[instance.id].add(form.batch_id)
    base = {"model": MODEL, "method": "local_embedding_cosine", "score_note": "Cosine similarity is a ranking score, not a probability or verified match.", "limitations": ["Malay and English retrieval quality has not been benchmarked on photographs", "No calibrated relevance threshold; unrelated text can still have a top result", "Semantic rankings cannot confirm an incident"]}
    if len(text.strip()) < 12:
        return {**base, "status": "skipped", "reason": "Not enough text for semantic retrieval.", "candidates": []}
    if len(records) > MAX_INSTANCES:
        return {**base, "status": "skipped", "reason": "Compilation exceeds the 100-instance semantic retrieval limit.", "candidates": []}
    if not records:
        return {**base, "status": "skipped", "reason": "No instances available.", "candidates": []}
    endpoint = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    parsed = urlparse(endpoint)
    if parsed.scheme != "http" or parsed.hostname not in {"localhost", "127.0.0.1", "::1"} or parsed.username or parsed.password:
        return {**base, "status": "unavailable", "reason": "Ollama URL must use localhost; cloud inference is not enabled.", "candidates": []}
    ordered = sorted(records.items())
    stems = {(id, lang): getattr(item.stem, lang)[:2000] for id, item in ordered for lang in ("ms", "en")}
    keys = {stem: hashlib.sha256(value.encode()).hexdigest() for stem, value in stems.items()}
    started = time.monotonic()
    try:
        digest = ollama.model_digest(MODEL)
        cache_key = f"{MODEL}@{digest}"
        missing = instance_vectors.missing(cache_key, keys.values())
        new = {keys[stem]: value for stem, value in stems.items() if keys[stem] in missing}
        response = httpx.post(endpoint + "/api/embed", json={"model": MODEL, "input": [text.strip(), *new.values()], "truncate": False},
                              timeout=httpx.Timeout(timeout_seconds, connect=min(2.0, timeout_seconds)), trust_env=False)
        response.raise_for_status()
        vectors = response.json()["embeddings"]
        if not isinstance(vectors, list) or len(vectors) != 1 + len(new):
            raise ValueError("Unexpected number of embeddings")
        _check(vectors)
        instance_vectors.add(cache_key, dict(zip(new, vectors[1:])))
        scores = instance_vectors.similarities(cache_key, vectors[0], keys.values())
        candidates = []
        for id, item in ordered:
            best = max(scores[keys[(id, "ms")]], scores[keys[(id, "en")]])
            candidates.append({"instance_id": id, "family_id": item.family_id, "form_ids": sorted(forms[id]), "batch_ids": sorted(batches[id]), "cosine_similarity": round(best, 4)})
    except (httpx.HTTPError, ValueError, KeyError, TypeError, OverflowError, StudioError) as exc:
        return {**base, "status": "unavailable", "reason": f"Local embedding retrieval failed ({type(exc).__name__}).", "elapsed_ms": round((time.monotonic() - started) * 1000), "candidates": []}
    candidates.sort(key=lambda candidate: (-candidate["cosine_similarity"], candidate["instance_id"]))
    return {**base, "model_digest": digest, "status": "completed", "elapsed_ms": round((time.monotonic() - started) * 1000), "candidates": candidates[:20]}
