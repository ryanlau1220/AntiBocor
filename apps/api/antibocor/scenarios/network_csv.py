"""Network CSV: one row per centre, restating its batch and storage site.

A row with empty batch and centre fields declares a storage site only, which a
site without batches (the reserve store) needs. A centre row may leave the
site's name, kind and region empty when another row declares the site. Every
restatement must agree with the first one.
"""
from __future__ import annotations

import csv
import io

from pydantic import ValidationError

from antibocor.domain.models import Batch, StorageSite, StrictModel
from antibocor.domain.network import Network

MAX_CSV_BYTES = 1024 * 1024
COLUMNS = ["storage_site_id", "storage_site_name", "storage_site_kind", "region", "batch_id", "batch_name", "centre_id", "centre_name", "candidate_count"]
SITE_FIELDS = {"id": "storage_site_id", "name": "storage_site_name", "kind": "storage_site_kind", "region": "region"}
BATCH_COLUMNS = COLUMNS[4:]


class CsvError(StrictModel):
    row: int | None
    field: str | None
    message: str


class NetworkPreview(StrictModel):
    network: Network | None
    errors: list[CsvError]
    storage_sites: int
    batches: int
    centres: int
    candidates: int


def _message(error: dict) -> str:
    return error["msg"].removeprefix("Value error, ")


def _field_errors(row: int, exc: ValidationError, fields: dict[tuple, str]) -> list[CsvError]:
    return [CsvError(row=row, field=fields.get(tuple(error["loc"])), message=_message(error)) for error in exc.errors()]


def _preview(errors: list[CsvError], sites: dict[str, dict] | None = None, batches: dict[str, dict] | None = None, network: Network | None = None) -> NetworkPreview:
    sites, batches = sites or {}, batches or {}
    centres = [centre for batch in batches.values() for centre in batch["centres"]]
    return NetworkPreview(network=None if errors else network, errors=errors, storage_sites=len(sites), batches=len(batches), centres=len(centres),
                          candidates=sum(centre["candidate_count"] for centre in centres))


def _count(value: str) -> int | None:
    try:
        count = int(value)
    except ValueError:
        return None
    return count if count >= 0 else None


def parse_network_csv(data: bytes) -> NetworkPreview:
    """Parse and validate a network CSV; ``network`` is set only when there are no errors."""
    if len(data) > MAX_CSV_BYTES:
        return _preview([CsvError(row=None, field=None, message="A network CSV may be at most 1 MiB")])
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return _preview([CsvError(row=None, field=None, message="A network CSV must be UTF-8 text")])
    rows = list(csv.reader(io.StringIO(text, newline="")))
    if not rows:
        return _preview([CsvError(row=None, field=None, message="The file is empty")])
    if rows[0] != COLUMNS:
        return _preview([CsvError(row=1, field=None, message=f"The header must be exactly: {','.join(COLUMNS)}")])
    errors: list[CsvError] = []
    sites: dict[str, dict] = {}
    site_rows: dict[str, int] = {}
    declared: set[str] = set()
    references: list[tuple[int, str]] = []
    batches: dict[str, dict] = {}
    batch_rows: dict[str, int] = {}
    centre_rows: dict[str, int] = {}
    for number, values in enumerate(rows[1:], 2):
        if values == [] or values == [""]:
            continue
        if len(values) != len(COLUMNS):
            errors.append(CsvError(row=number, field=None, message=f"Expected {len(COLUMNS)} columns, found {len(values)}"))
            continue
        row = dict(zip(COLUMNS, (value.strip() for value in values)))
        site_id = row["storage_site_id"]
        if not site_id:
            errors.append(CsvError(row=number, field="storage_site_id", message="Every row names a storage site"))
            continue
        has_batch = any(row[column] for column in BATCH_COLUMNS)
        declares_site = any(row[column] for column in ("storage_site_name", "storage_site_kind", "region")) or not has_batch
        if declares_site:
            declared.add(site_id)
            site = {key: row[column] for key, column in SITE_FIELDS.items()}
            try:
                StorageSite.model_validate(site)
            except ValidationError as exc:
                errors.extend(_field_errors(number, exc, {(key,): column for key, column in SITE_FIELDS.items()}))
            else:
                if site_id not in sites:
                    sites[site_id], site_rows[site_id] = site, number
                elif sites[site_id] != site:
                    errors.append(CsvError(row=number, field="storage_site_id", message=f"{site_id} differs from its declaration on row {site_rows[site_id]}"))
        if not has_batch:
            continue
        references.append((number, site_id))
        if missing := [column for column in BATCH_COLUMNS if not row[column]]:
            errors.extend(CsvError(row=number, field=column, message="This field is required on a centre row") for column in missing)
            continue
        count = _count(row["candidate_count"])
        if count is None:
            errors.append(CsvError(row=number, field="candidate_count", message="The candidate count must be a whole number of zero or more"))
            continue
        centre = {"id": row["centre_id"], "name": row["centre_name"], "candidate_count": count}
        batch_id = row["batch_id"]
        try:
            Batch.model_validate({"id": batch_id, "name": row["batch_name"], "storage_site_id": site_id, "centres": [centre]})
        except ValidationError as exc:
            errors.extend(_field_errors(number, exc, {("id",): "batch_id", ("name",): "batch_name", ("centres", 0, "id"): "centre_id",
                                                      ("centres", 0, "name"): "centre_name", ("centres", 0, "candidate_count"): "candidate_count"}))
            continue
        if centre["id"] in centre_rows:
            errors.append(CsvError(row=number, field="centre_id", message=f"{centre['id']} is already declared on row {centre_rows[centre['id']]}"))
            continue
        if batch_id not in batches:
            batches[batch_id], batch_rows[batch_id] = {"id": batch_id, "name": row["batch_name"], "storage_site_id": site_id, "centres": []}, number
        elif (batches[batch_id]["name"], batches[batch_id]["storage_site_id"]) != (row["batch_name"], site_id):
            errors.append(CsvError(row=number, field="batch_id", message=f"{batch_id} differs from its declaration on row {batch_rows[batch_id]}"))
            continue
        centre_rows[centre["id"]] = number
        batches[batch_id]["centres"].append(centre)
    errors.extend(CsvError(row=number, field="storage_site_id", message=f"Unknown storage site {site_id}; declare it with its name, kind and region")
                  for number, site_id in references if site_id not in declared)
    if errors:
        return _preview(errors, sites, batches)
    try:
        network = Network.model_validate({"storage_sites": list(sites.values()), "batches": list(batches.values())})
    except ValidationError as exc:
        return _preview([CsvError(row=None, field=None, message=_message(error)) for error in exc.errors()], sites, batches)
    return _preview([], sites, batches, network)


def network_to_csv(network: Network) -> str:
    """Every storage site on its own row, then one row per centre."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    sites = {site.id: site for site in network.storage_sites}
    for site in network.storage_sites:
        writer.writerow([site.id, site.name, site.kind, site.region, "", "", "", "", ""])
    for batch in network.batches:
        site = sites[batch.storage_site_id]
        for centre in batch.centres:
            writer.writerow([site.id, site.name, site.kind, site.region, batch.id, batch.name, centre.id, centre.name, centre.candidate_count])
    return out.getvalue()
