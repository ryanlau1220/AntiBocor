"""Optional local embedding retrieval, independent of lexical evidence.

This is a ranking channel, not a calibrated classifier and not a decision to
confirm a compromise. Raw uploaded text must be synthetic or authorized. Stem
vectors are cached in pgvector by model weights and the SHA-256 of each stem as
embedded; the evidence text is embedded and never stored.
"""
from collections import defaultdict
import hashlib
from concurrent.futures import ThreadPoolExecutor, TimeoutError
import threading
import time

from antibocor.persistence.vectors import instance_vectors
from antibocor.studio import StudioError
from antibocor.embeddings import provider

MAX_INSTANCES = 100
MAX_QUERY_CHARS = 2000
_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="semantic")
_BUSY = threading.Lock()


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
    embedding = provider()
    base = {"model": embedding.name, "method": "local_embedding_cosine", "score_note": "Cosine similarity is a ranking score, not a probability or verified match.", "limitations": ["Malay and English retrieval quality has not been benchmarked on photographs", "No calibrated relevance threshold; unrelated text can still have a top result", "Semantic rankings cannot confirm an incident"]}
    if len(text.strip()) < 12:
        return {**base, "status": "skipped", "reason": "Not enough text for semantic retrieval.", "candidates": []}
    if len(records) > MAX_INSTANCES:
        return {**base, "status": "skipped", "reason": "Compilation exceeds the 100-instance semantic retrieval limit.", "candidates": []}
    if not records:
        return {**base, "status": "skipped", "reason": "No instances available.", "candidates": []}
    ordered = sorted(records.items())
    stems = {(id, lang): getattr(item.stem, lang)[:2000] for id, item in ordered for lang in ("ms", "en")}
    keys = {stem: hashlib.sha256(value.encode()).hexdigest() for stem, value in stems.items()}
    started = time.monotonic()
    if not _BUSY.acquire(blocking=False):
        return {**base, "status": "unavailable", "reason": "Semantic retrieval is busy.", "candidates": []}

    def work():
        try:
            if not embedding.available():
                raise StudioError("embedding_unavailable", "Embedding provider unavailable")
            fingerprint = embedding.fingerprint
            missing = instance_vectors.missing(fingerprint, keys.values())
            new = {keys[stem]: value for stem, value in stems.items() if keys[stem] in missing}
            vectors = embedding.encode([text.strip(), *new.values()])
            if embedding.fingerprint != fingerprint:
                raise ValueError("Embedding model changed during retrieval")
            instance_vectors.add(fingerprint, dict(zip(new, vectors[1:])))
            scores = instance_vectors.similarities(fingerprint, vectors[0], keys.values())
            candidates = []
            for id, item in ordered:
                best = max(scores[keys[(id, "ms")]], scores[keys[(id, "en")]])
                candidates.append({"instance_id": id, "family_id": item.family_id, "form_ids": sorted(forms[id]), "batch_ids": sorted(batches[id]), "cosine_similarity": round(best, 4)})
            candidates.sort(key=lambda candidate: (-candidate["cosine_similarity"], candidate["instance_id"]))
            return fingerprint, candidates[:20]
        finally:
            _BUSY.release()

    try:
        fingerprint, candidates = _EXECUTOR.submit(work).result(timeout=timeout_seconds)
    except (TimeoutError, ValueError, KeyError, TypeError, OverflowError, StudioError) as exc:
        return {**base, "status": "unavailable", "reason": f"Local embedding retrieval failed ({type(exc).__name__}).", "elapsed_ms": round((time.monotonic() - started) * 1000), "candidates": []}
    return {**base, "model_digest": fingerprint, "status": "completed", "elapsed_ms": round((time.monotonic() - started) * 1000), "candidates": candidates}
