"""Embedding caches in pgvector, keyed by model and the SHA-256 of the embedded text."""
import math
from collections.abc import Iterable, Mapping, Sequence

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from antibocor.persistence import schema
from antibocor.persistence.db import Session


class VectorCache:
    def __init__(self, table):
        self.table = table

    def missing(self, model: str, keys: Iterable[str]) -> set[str]:
        keys = set(keys)
        if not keys:
            return set()
        with Session() as session:
            found = session.scalars(select(self.table.sha256).where(self.table.model == model, self.table.sha256.in_(keys)))
            return keys - set(found)

    def add(self, model: str, vectors: Mapping[str, Sequence[float]]) -> None:
        if not vectors:
            return
        rows = [{"model": model, "sha256": key, "embedding": list(vector)} for key, vector in vectors.items()]
        with Session() as session:
            session.execute(insert(self.table).values(rows).on_conflict_do_nothing())
            session.commit()

    def similarities(self, model: str, query: Sequence[float], keys: Iterable[str]) -> dict[str, float]:
        keys = set(keys)
        if not keys:
            return {}
        statement = select(self.table.sha256, 1 - self.table.embedding.cosine_distance(list(query))).where(self.table.model == model, self.table.sha256.in_(keys))
        with Session() as session:
            # A zero vector has no direction; pgvector returns NaN where the old cosine returned 0.
            return {key: 0.0 if math.isnan(score) else float(score) for key, score in session.execute(statement)}


chunk_vectors = VectorCache(schema.ChunkEmbedding)
instance_vectors = VectorCache(schema.InstanceEmbedding)
