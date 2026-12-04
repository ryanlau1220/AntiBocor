import pytest

from antibocor.scenarios.network_csv import COLUMNS, MAX_CSV_BYTES
from antibocor.scenarios.presets import PRESETS

HEADER = ",".join(COLUMNS)
SITES = ["vault-a,Vault A,vault,Perak", "store-r,Reserve store,reserve_store,Putrajaya,,,,,"]


def preview(client, data: bytes, scenario_id="quick"):
    response = client.post(f"/api/scenarios/{scenario_id}/network/csv-preview", files={"file": ("network.csv", data, "text/csv")})
    response.raise_for_status()
    return response.json()


def network(client, scenario_id="quick"):
    return client.get(f"/api/scenarios/{scenario_id}/network").json()


def csv(*rows: str, header=HEADER) -> bytes:
    return "\n".join([header, *rows]).encode() + b"\n"


def test_the_sample_downloads_and_previews_as_the_quick_network(client):
    response = client.get("/api/network-csv/sample")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.headers["content-disposition"] == 'attachment; filename="sample-network.csv"'
    result = preview(client, response.content)
    quick = PRESETS["quick"].network()
    assert result["errors"] == []
    assert result["network"] == quick.model_dump()
    assert (result["storage_sites"], result["batches"], result["centres"], result["candidates"]) == (4, 3, 6, 3560)


@pytest.mark.parametrize("data, field", [
    (csv("vault-a,Vault A,vault,Perak,b1,Batch 1,c1,Centre 1,100", header=HEADER.replace("region", "state")), None),
    (csv("vault-a,Vault A,vault,Perak,b1,Batch 1,c1,Centre 1,-5", SITES[1]), "candidate_count"),
    (csv("vault-a,Vault A,vault,Perak,b1,Batch 1,c1,Centre 1,many", SITES[1]), "candidate_count"),
    (csv("vault-nowhere,,,,b1,Batch 1,c1,Centre 1,100", SITES[1]), "storage_site_id"),
    (csv("vault-a,Vault A,vault,Perak,b1,Batch 1,c1,Centre 1,100", "vault-a,Vault A,vault,Perak,b2,Batch 2,c1,Centre 1 again,50", SITES[1]), "centre_id"),
    (csv("vault-a,Vault A,vault,Perak,b1,Batch 1,c1,Centre 1,100", "vault-a,Vault A,vault,Kedah,b1,Batch 1,c2,Centre 2,50", SITES[1]), "storage_site_id"),
    (csv("vault-a,Vault A,vault,Perak,b1,Batch 1,c1,Centre 1,100", "vault-a,Vault A,vault,Perak,b1,Other name,c2,Centre 2,50", SITES[1]), "batch_id"),
    (csv("vault-a,Vault A,cellar,Perak,b1,Batch 1,c1,Centre 1,100", SITES[1]), "storage_site_kind"),
    ("storage_site_id\nvault-é".encode("latin-1"), None),
    (b"", None),
    (b"x" * (MAX_CSV_BYTES + 1), None),
])


def test_invalid_csv_reports_errors_without_a_network(client, data, field):
    result = preview(client, data)
    assert result["network"] is None
    assert result["errors"]
    assert field in {error["field"] for error in result["errors"]}


def test_network_rules_are_reported_after_the_rows_parse(client):
    result = preview(client, csv("vault-a,Vault A,vault,Perak,b1,Batch 1,c1,Centre 1,100"))
    assert result["network"] is None
    assert result["errors"] == [{"row": None, "field": None, "message": "A network needs exactly one reserve store, found 0"}]


def test_preview_never_changes_the_stored_network(client):
    before = network(client)
    result = preview(client, csv("vault-a,Vault A,vault,Perak,b1,Batch 1,c1,Centre 1,100", SITES[1]))
    assert result["network"] is not None and result["network"] != before
    assert network(client) == before
    assert client.post("/api/scenarios/unknown/network/csv-preview", files={"file": ("n.csv", b"", "text/csv")}).status_code == 404


def test_a_committed_preview_replaces_the_network(client):
    result = preview(client, b"\xef\xbb\xbf" + csv("vault-a,Vault A,vault,Perak,b1,Batch 1,c1,Centre 1,100",
                                                   "vault-a,,,,b2,Batch 2,c2,Centre 2,80", "vault-a,Vault A,vault,Perak,b2,Batch 2,c3,Centre 3,70", SITES[1]))
    assert result["errors"] == []
    assert [(b["id"], b["storage_site_id"], [c["id"] for c in b["centres"]]) for b in result["network"]["batches"]] == [
        ("b1", "vault-a", ["c1"]), ("b2", "vault-a", ["c2", "c3"])]
    assert client.put("/api/scenarios/quick/network", json=result["network"]).json() == result["network"]
    assert network(client) == result["network"]
    assert client.get("/api/scenario").json()["network"]["batches"] == result["network"]["batches"]
