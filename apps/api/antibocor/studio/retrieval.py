"""Hybrid retrieval of curriculum chunks for one objective.

Chunks tagged with another objective are never candidates. Each candidate is
scored by the mean of RapidFuzz lexical similarity and BGE-M3 cosine
similarity. Chunk vectors are cached in pgvector by model weights and chunk sha256,
so unchanged chunks are embedded once. Retrieved text is untrusted data, and
the context budget bounds the prompt.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence

from rapidfuzz import fuzz

from antibocor.domain.models import Objective
from antibocor.persistence.vectors import chunk_vectors
from antibocor.studio import ollama
from antibocor.studio.sources import Chunk, Source, StrictModel, excerpt

TOP_K = 3
CONTEXT_CHARS = 1800
MARGIN = 0.1


class RetrievedChunk(StrictModel):
    chunk_id: str
    code: str | None
    page: int | None
    heading: str
    excerpt: str
    sha256: str
    lexical: float
    semantic: float
    score: float


def query(objective: Objective) -> str:
    return f"{objective.title.ms} {objective.title.en}"


def candidates(source: Source, objective: Objective) -> list[Chunk]:
    """Chunks untagged or tagged with this objective."""
    return [chunk for chunk in source.chunks if chunk.objective_id in {None, objective.id}]


def embed_candidates(chunks: Sequence[Chunk], query_text: str, model: str, cache_key: str) -> tuple[list[float], int]:
    """Embed the query and only the chunks the cache lacks, in one request.

    Returns the query vector and the number of chunks embedded.
    """
    keys = list(dict.fromkeys(chunk.sha256 for chunk in chunks))
    missing = chunk_vectors.missing(cache_key, keys)
    new = {chunk.sha256: chunk.text for chunk in chunks if chunk.sha256 in missing}
    vectors = ollama.embed(model, [query_text, *new.values()])
    if new:
        chunk_vectors.add(cache_key, dict(zip(new, vectors[1:])))
    return vectors[0], len(new)


def rank(objective: Objective, chunks: Sequence[Chunk], similarities: Mapping[str, float]) -> list[RetrievedChunk]:
    """Top chunks by the mean of lexical and semantic similarity, within the context budget."""
    text = query(objective).casefold()
    scored = []
    for chunk in chunks:
        lexical = fuzz.token_set_ratio(text, chunk.text.casefold()) / 100
        semantic = similarities[chunk.sha256]
        scored.append((round((lexical + semantic) / 2, 3), chunk, lexical, semantic))
    scored.sort(key=lambda item: (-item[0], item[1].id))
    selected, used = [], 0
    for score, chunk, lexical, semantic in scored:
        # Later chunks must score close to the best; never pad the context.
        if selected and (len(selected) >= TOP_K or used + len(chunk.text) > CONTEXT_CHARS or score < scored[0][0] - MARGIN):
            break
        selected.append(RetrievedChunk(chunk_id=chunk.id, code=chunk.code, page=chunk.page, heading=chunk.heading, excerpt=excerpt(chunk.text), sha256=chunk.sha256,
                                       lexical=round(lexical, 3), semantic=round(semantic, 3), score=score))
        used += min(len(chunk.text), CONTEXT_CHARS)
    return selected
