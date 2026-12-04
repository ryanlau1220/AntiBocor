"""Seeded synthetic networks: the same parameters always give the same network."""
from __future__ import annotations

import random

from pydantic import Field, model_validator

from antibocor.domain.models import Batch, Centre, StorageSite, StrictModel
from antibocor.domain.network import Network


class NetworkGenerator(StrictModel):
    seed: int = Field(ge=0, le=2**31 - 1)
    storage_sites: int = Field(ge=1, le=20)
    batches_per_site: int = Field(ge=1, le=5)
    centres_per_batch: int = Field(ge=1, le=20)
    min_candidates: int = Field(ge=1, le=5000)
    max_candidates: int = Field(ge=1, le=5000)

    @model_validator(mode="after")
    def ordered(self):
        if self.max_candidates < self.min_candidates:
            raise ValueError("max_candidates must be at least min_candidates")
        return self


def generate_network(params: NetworkGenerator) -> Network:
    """Vaults, their batches and centres with candidate counts drawn from ``random.Random(seed)``, plus one reserve store."""
    rng = random.Random(params.seed)
    sites = [StorageSite(id=f"gen-vault-{s:02}", name=f"Synthetic vault {s:02}", kind="vault", region=f"Synthetic region {s:02}")
             for s in range(1, params.storage_sites + 1)]
    sites.append(StorageSite(id="gen-reserve", name="Synthetic reserve store", kind="reserve_store", region="Synthetic capital"))
    batches = [Batch(id=f"gen-batch-{s:02}-{b:02}", name=f"Synthetic batch {s:02}-{b:02}", storage_site_id=f"gen-vault-{s:02}",
                     centres=[Centre(id=f"gen-centre-{s:02}-{b:02}-{c:02}", name=f"Synthetic centre {s:02}-{b:02}-{c:02}",
                                     candidate_count=rng.randint(params.min_candidates, params.max_candidates))
                              for c in range(1, params.centres_per_batch + 1)])
               for s in range(1, params.storage_sites + 1) for b in range(1, params.batches_per_site + 1)]
    return Network(storage_sites=sites, batches=batches)
