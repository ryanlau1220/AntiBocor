"""Hybrid retrieval of curriculum chunks for one objective.

An explicit mapping wins: when chunks of the source are tagged with the
objective, they are the only candidates and no threshold applies. Otherwise
the untagged chunks are ranked by the mean of RapidFuzz lexical similarity and
BGE-M3 cosine similarity to the objective's titles, description and Malay
keywords, and retrieval abstains when no chunk's semantic similarity reaches
ABSTAIN_SEMANTIC instead of grounding a draft in an unrelated standard. The
lexical score orders chunks but does not decide coverage: an absent topic's
neighbour (linear inequalities for linear equations) shares many words with
the query. Chunk and query vectors
are cached in pgvector by model weights and text sha256, so unchanged chunks
and repeated objectives are embedded once. Retrieved text is untrusted data,
and the context budget bounds the prompt.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
import hashlib

from rapidfuzz import fuzz

from antibocor.domain.models import Objective
from antibocor.embeddings import EmbeddingProvider, OllamaBgeM3, provider
from antibocor.persistence.vectors import chunk_vectors
from antibocor.studio import StudioError
from antibocor.studio.sources import Chunk, Source, StrictModel, excerpt

TOP_K = 3
CONTEXT_CHARS = 1800
MARGIN = 0.1
ABSTAIN_SEMANTIC = 0.66  # between absent and covered topics measured with BGE-M3: evals/dskp-retrieval-results.json
CALIBRATED_OLLAMA_DIGEST = "sha256:daec91ffb5dd0c27411bd71f29932917c49cf529a641d0168496c3a501e3062c"


class RetrievedChunk(StrictModel):
    chunk_id: str
    code: str | None
    page: int | None
    heading: str
    excerpt: str
    sha256: str
    lexical: float
    semantic: float | None
    score: float


class Retrieval(StrictModel):
    """The chunks that ground a draft, or an abstention with its reason.

    ``mapped`` means an examiner tagged the candidates; ``best_semantic`` is the
    highest BGE-M3 similarity among them, the value compared with ABSTAIN_SEMANTIC.
    """
    chunks: list[RetrievedChunk]
    mapped: bool
    abstained: bool
    reason: str | None
    best_semantic: float | None
    mode: str


def query(objective: Objective) -> str:
    return " ".join([objective.title.ms, objective.title.en, objective.description.ms, objective.description.en, *objective.keywords_ms])


def candidates(source: Source, objective: Objective) -> tuple[list[Chunk], bool]:
    """The chunks tagged with this objective and True when there are any, otherwise the untagged chunks and False."""
    mapped = [chunk for chunk in source.chunks if chunk.objective_id == objective.id]
    return (mapped, True) if mapped else ([chunk for chunk in source.chunks if chunk.objective_id is None], False)


def embed_candidates(chunks: Sequence[Chunk], query_text: str, embedding: EmbeddingProvider) -> tuple[list[float], int]:
    """Embed only the query and chunks the cache lacks, in at most one request.

    The query vector is cached like a chunk's, by the sha256 of its text.
    Returns the query vector and the number of chunks embedded.
    """
    cache_key = embedding.fingerprint
    query_key = hashlib.sha256(query_text.encode()).hexdigest()
    keys = list(dict.fromkeys(chunk.sha256 for chunk in chunks))
    missing = chunk_vectors.missing(cache_key, [query_key, *keys])
    new = {chunk.sha256: chunk.text for chunk in chunks if chunk.sha256 in missing}
    texts = {**({query_key: query_text} if query_key in missing else {}), **new}
    vectors = dict(zip(texts, embedding.encode(list(texts.values())))) if texts else {}
    if embedding.fingerprint != cache_key:
        raise ValueError("Embedding model changed during retrieval")
    chunk_vectors.add(cache_key, vectors)
    return vectors[query_key] if query_key in vectors else chunk_vectors.vector(cache_key, query_key), len(new)


def score(query_text: str, chunks: Sequence[Chunk], similarities: Mapping[str, float] | None) -> list[RetrievedChunk]:
    """Every chunk scored by the mean of lexical and semantic similarity, best first."""
    text = query_text.casefold()
    scored = []
    for chunk in chunks:
        lexical = fuzz.token_set_ratio(text, chunk.text.casefold()) / 100
        semantic = similarities[chunk.sha256] if similarities is not None else None
        scored.append(RetrievedChunk(chunk_id=chunk.id, code=chunk.code, page=chunk.page, heading=chunk.heading, excerpt=excerpt(chunk.text), sha256=chunk.sha256,
                                     lexical=round(lexical, 3), semantic=round(semantic, 3) if semantic is not None else None,
                                     score=round((lexical + semantic) / 2, 3) if semantic is not None else round(lexical, 3)))
    return sorted(scored, key=lambda item: (-item.score, item.chunk_id))


def rank(objective: Objective, source: Source, chunks: Sequence[Chunk], similarities: Mapping[str, float] | None, *, mapped: bool, calibrated: bool = True) -> Retrieval:
    """The top chunks within the context budget, or an abstention when the candidates are unmapped and none reaches ABSTAIN_SEMANTIC."""
    scored = score(query(objective), chunks, similarities)
    semantic = max((item.semantic for item in scored if item.semantic is not None), default=None)
    if not scored or (not mapped and (semantic is None or not calibrated or semantic < ABSTAIN_SEMANTIC)):
        if semantic is None or not calibrated:
            reason = f"Coverage of {objective.title.en} in {source.title} could not be determined; map standards explicitly or choose the synthetic curriculum (labelled synthetic)."
        else:
            reason = f"{objective.title.en} is not covered by {source.title}; map standards explicitly or choose the synthetic curriculum (labelled synthetic)."
        if semantic is not None and calibrated:
            reason += f" The closest section has semantic similarity {semantic:.2f}, below {ABSTAIN_SEMANTIC:.2f}."
        elif not mapped and not calibrated:
            reason += " The selected embedding provider has not been calibrated for automatic coverage; map standards explicitly."
        elif semantic is None:
            reason += " Semantic retrieval is unavailable."
        return Retrieval(chunks=[], mapped=mapped, abstained=True, reason=reason, best_semantic=semantic, mode="hybrid" if similarities is not None else "lexical")
    best = scored[0].score
    lengths = {chunk.id: len(chunk.text) for chunk in chunks}
    selected, used = [], 0
    for item in scored:
        # Later chunks must score close to the best; never pad the context.
        if selected and (len(selected) >= TOP_K or used + lengths[item.chunk_id] > CONTEXT_CHARS or item.score < best - MARGIN):
            break
        selected.append(item)
        used += min(lengths[item.chunk_id], CONTEXT_CHARS)
    return Retrieval(chunks=selected, mapped=mapped, abstained=False,
                     reason="Semantic retrieval is unavailable; explicitly mapped standards are ranked lexically." if similarities is None else None,
                     best_semantic=semantic, mode="hybrid" if similarities is not None else "lexical")


def retrieve(source: Source, objective: Objective) -> Retrieval:
    """Rank mapped chunks when embeddings are unavailable; never infer unmapped coverage without calibrated semantics."""
    chunks, mapped = candidates(source, objective)
    if not chunks:
        return rank(objective, source, [], None, mapped=False)
    embedding = provider()
    if not embedding.available():
        return rank(objective, source, chunks, None, mapped=mapped)
    try:
        fingerprint = embedding.fingerprint
        calibrated = (isinstance(embedding, OllamaBgeM3) and embedding.name in {"bge-m3", "bge-m3:latest"}
                      and fingerprint == f"ollama:{embedding.name}@{CALIBRATED_OLLAMA_DIGEST}:l2:{embedding.dimension}")
        if not mapped and not calibrated:
            return rank(objective, source, chunks, None, mapped=False, calibrated=False)
        vector, _ = embed_candidates(chunks, query(objective), embedding)
        if embedding.fingerprint != fingerprint:
            raise ValueError("Embedding model changed during retrieval")
        return rank(objective, source, chunks, chunk_vectors.similarities(fingerprint, vector, [c.sha256 for c in chunks]), mapped=mapped, calibrated=calibrated)
    except (StudioError, ValueError, TypeError):
        return rank(objective, source, chunks, None, mapped=mapped)
