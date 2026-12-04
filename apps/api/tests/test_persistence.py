import hashlib
import math

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext

from antibocor.api import state
from antibocor.persistence import artifacts, db, schema
from antibocor.persistence.dependencies import trace
from antibocor.persistence.vectors import VectorCache, chunk_vectors
from antibocor.recovery.service import impact
from tests.test_api import REPLACEMENT, RESERVE, active, analyse


def test_migration_matches_the_models():
    with db.engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), schema.Base.metadata) == []


def test_artifact_round_trip():
    data = b"%PDF-1.7 paper"
    sha256 = artifacts.write(data)
    assert sha256 == hashlib.sha256(data).hexdigest()
    assert artifacts.read(sha256) == data
    assert artifacts.intact(sha256)


def test_same_bytes_are_stored_once():
    data = b"same bytes"
    first = artifacts.write(data)
    files = sorted(artifacts.path(first).parent.iterdir())
    assert artifacts.write(data) == first
    assert sorted(artifacts.path(first).parent.iterdir()) == files


def test_altered_artifact_is_rejected():
    sha256 = artifacts.write(b"original evidence")
    artifacts.path(sha256).write_bytes(b"altered evidence")
    with pytest.raises(artifacts.ArtifactError):
        artifacts.read(sha256)
    assert not artifacts.intact(sha256)


def test_missing_artifact_is_rejected():
    sha256 = artifacts.write(b"deleted paper")
    artifacts.path(sha256).unlink()
    with pytest.raises(artifacts.ArtifactError):
        artifacts.read(sha256)
    assert not artifacts.intact(sha256)


def test_remove_ignores_missing_files():
    kept, removed = artifacts.write(b"kept"), artifacts.write(b"removed")
    absent = hashlib.sha256(b"never written").hexdigest()
    artifacts.remove([removed, absent])
    assert not artifacts.path(removed).exists()
    assert artifacts.intact(kept)


@pytest.mark.parametrize("sha256", ["../x", hashlib.sha256(b"x").hexdigest().upper()])
def test_path_rejects_anything_but_a_lowercase_hash(sha256):
    with pytest.raises(ValueError):
        artifacts.path(sha256)


def _cosine(a, b):
    return sum(x * y for x, y in zip(a, b)) / math.sqrt(sum(x * x for x in a) * sum(y * y for y in b))


def test_vector_cache_stores_and_ranks(clean):
    vectors = {"a": [1.0, 0.0, 0.5], "b": [0.2, 0.9, 0.1], "c": [-1.0, 0.3, 0.0]}
    assert chunk_vectors.missing("fake", vectors) == set(vectors)
    chunk_vectors.add("fake", vectors)
    chunk_vectors.add("fake", vectors)
    assert chunk_vectors.missing("fake", vectors) == set()
    query = [0.9, 0.1, 0.4]
    scores = chunk_vectors.similarities("fake", query, vectors)
    expected = {key: _cosine(query, vector) for key, vector in vectors.items()}
    assert scores == pytest.approx(expected, abs=1e-6)
    assert sorted(scores, key=scores.get, reverse=True) == sorted(expected, key=expected.get, reverse=True)


def test_vector_cache_keys_include_the_model(clean):
    chunk_vectors.add("fake", {"a": [1.0, 0.0]})
    assert chunk_vectors.missing("other", ["a"]) == {"a"}
    assert VectorCache(schema.InstanceEmbedding).missing("fake", ["a"]) == {"a"}


def test_zero_vector_scores_zero(clean):
    chunk_vectors.add("fake", {"zero": [0.0, 0.0], "unit": [1.0, 0.0]})
    assert chunk_vectors.similarities("fake", [1.0, 0.0], ["zero", "unit"]) == {"zero": 0.0, "unit": pytest.approx(1.0)}


def test_health_reports_the_database(client):
    assert client.get("/api/health").json()["database"] == {"reachable": True, "migrated": True}


def test_stored_files_are_checked_on_every_read(client):
    form_id = client.post("/api/compile", json={}).json()["forms"][0]["id"]
    paper = client.get(f"/api/forms/{form_id}/paper")
    assert paper.status_code == 200
    artifacts.path(paper.headers["x-artifact-sha256"]).write_bytes(b"altered paper")
    assert client.get(f"/api/forms/{form_id}/paper").status_code == 500
    report = client.get(f"/api/forms/{form_id}/validation-report").json()
    assert not report["passed"] and [(a["kind"], a["intact"]) for a in report["artifacts"]] == [("paper", False), ("marking-scheme", True)]
    incident = client.post("/api/evidence", files={"file": ("leak.txt", b"Synthetic evidence that is altered on disk.", "text/plain")}).json()
    sha256 = incident["evidence"][0]["sha256"]
    assert client.get(f"/api/incidents/{incident['id']}/evidence/{sha256}").status_code == 200
    artifacts.path(sha256).write_bytes(b"altered evidence")
    assert client.get(f"/api/incidents/{incident['id']}/evidence/{sha256}").status_code == 500


FIELDS = ("affected_form_ids", "affected_batch_ids", "affected_centres", "compromised_reserve_ids", "affected_candidate_count",
          "total_candidate_count", "excluded_instance_ids", "excluded_family_ids", "matched")


def _compare_traces() -> int:
    """Compare the SQL trace with the recovery impact for every scope of every paper in use; return the number of comparisons."""
    with db.Session() as session:
        view = state.active_view(session, "quick")
        calls = []
        for form in view.forms:
            first = form.instances[0]
            calls += [(("instance", first.id), ()), (("family", first.family_id), ()), (("paper", form.id), ()), (("storage_site", form.storage_site_id), ())]
            if form.batch_id is not None:
                calls.append((("batch", form.batch_id), ()))
        first, last, second_to_last = view.forms[0], view.forms[-1], view.forms[-2]
        calls.append((("instance", first.instances[0].id), (("family", last.instances[-1].family_id), ("paper", second_to_last.id))))
        calls.append((("instance", "item-unknown"), ()))
        for scope, also in calls:
            expected = impact(view, *scope, also=also)
            assert trace(session, "quick", *scope, also=also) == {key: expected[key] for key in FIELDS}, (scope, also)
        return len(calls)


def test_sql_trace_equals_the_recovery_impact(client):
    assert client.post("/api/compile", json={}).status_code == 200
    counts = [_compare_traces()]

    incident = analyse(client, active(client, "batch-prk")["instances"][0]["stem"]["en"])
    url = f"/api/incidents/{incident['id']}"
    client.post(f"{url}/confirm", json={"scope": "storage_site", "target_id": "vault-prk-01"})
    reserves = client.post(f"{url}/plan", json={}).json()["eligible_reserve_ids"]
    plan = client.post(f"{url}/plan", json={"reserve_ids": reserves}).json()
    assert client.post(f"/api/recovery-plans/{plan['id']}/apply", json=RESERVE).json()["applied"]
    counts.append(_compare_traces())

    sgr = active(client, "batch-sgr")
    incident = analyse(client, sgr["instances"][0]["stem"]["ms"])
    url = f"/api/incidents/{incident['id']}"
    client.post(f"{url}/confirm", json={"scope": "family", "target_id": sgr["instances"][0]["family_id"]})
    plan = client.post(f"{url}/recompile").json()
    assert client.post(f"/api/recovery-plans/{plan['id']}/apply", json=REPLACEMENT).json()["applied"]
    counts.append(_compare_traces())

    assert client.post("/api/compile", json={"mode": "shared"}).status_code == 200
    counts.append(_compare_traces())
    assert counts == [25, 21, 21, 25]
