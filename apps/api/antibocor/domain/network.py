"""A scenario's distribution network: storage sites and the batches of centres they supply."""
from __future__ import annotations

from collections import Counter

from pydantic import Field, model_validator

from antibocor.domain.models import Batch, StorageSite, StrictModel


def _duplicates(ids) -> list[str]:
    return sorted(value for value, count in Counter(ids).items() if count > 1)


class Network(StrictModel):
    storage_sites: list[StorageSite] = Field(min_length=1, max_length=40)
    batches: list[Batch] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def consistent(self):
        for label, ids in (("storage site", [site.id for site in self.storage_sites]), ("batch", [batch.id for batch in self.batches]),
                           ("centre", [centre.id for batch in self.batches for centre in batch.centres])):
            if duplicates := _duplicates(ids):
                raise ValueError(f"Duplicate {label} ID: {', '.join(duplicates)}")
        reserves = [site.id for site in self.storage_sites if site.kind == "reserve_store"]
        if len(reserves) != 1:
            raise ValueError(f"A network needs exactly one reserve store, found {len(reserves)}")
        kinds = {site.id: site.kind for site in self.storage_sites}
        for batch in self.batches:
            if batch.storage_site_id not in kinds:
                raise ValueError(f"{batch.id}: unknown storage site {batch.storage_site_id}")
            if kinds[batch.storage_site_id] != "vault":
                raise ValueError(f"{batch.id}: batches are stored at a vault, not at {batch.storage_site_id}")
            if batch.candidate_count == 0:
                raise ValueError(f"{batch.id}: a batch needs at least one candidate")
        return self

    @property
    def reserve_storage_site_id(self) -> str:
        return next(site.id for site in self.storage_sites if site.kind == "reserve_store")
