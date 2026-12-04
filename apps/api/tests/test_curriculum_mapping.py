"""Curriculum mapping, retrieval, provenance and stale-source invalidation on a SYNTHETIC DSKP-like PDF.

No official DSKP file exists in this repository or its artifacts, so these tests build a small synthetic document that mimics
the KSSM layout (a stroked table of content standards and learning standards) with invented wording. Nothing here is official
curriculum text or an official learning-standard link; real-document results are in evals/dskp-retrieval-results.json.
"""
import typst
import pytest

from antibocor.compiler.fixtures import OBJECTIVES
from antibocor.studio import runs
from antibocor.studio.retrieval import candidates, query, rank
from antibocor.studio.sources import make_pdf_source
from tests.test_guided_studio import INTENT, WORDING
from tests.test_staged_studio import send, start
from tests.test_studio import fake_embed, fake_model

CONSUMER, LINEAR, VARIATION = OBJECTIVES[2], OBJECTIVES[0], OBJECTIVES[1]
HEAD = "[*STANDARD KANDUNGAN*], [*STANDARD PEMBELAJARAN*], [*CATATAN*],"
ROWS = [
    ("1.1 Pemodelan Matematik", "1.1.1 Menerangkan langkah dalam proses pemodelan matematik. \\ 1.1.2 Membina model bagi situasi sebenar."),
    ("2.1 Matriks", "2.1.1 Mewakilkan maklumat dalam bentuk matriks. \\ 2.1.2 Menambah dan menolak matriks."),
    ("3.1 Pengurusan Kewangan", "3.1.1 Menerangkan simpanan, pelaburan, faedah, kredit dan hutang dalam ringgit. \\ 3.1.2 Merancang pengurusan kewangan peribadi."),
    ("3.2 Insurans", "3.2.1 Menerangkan premium, deduktibel dan perlindungan insurans. \\ 3.2.2 Menyelesaikan masalah yang melibatkan insurans."),
    ("3.3 Percukaian", "3.3.1 Menerangkan cukai pendapatan dan cukai jualan. \\ 3.3.2 Mengira cukai dalam ringgit."),
    ("4.1 Ubahan Langsung", "4.1.1 Menentukan pemalar ubahan langsung daripada satu pasangan nilai."),
]


def synthetic_dskp(directory) -> bytes:
    path = directory / "dskp.typ"
    cells = "\n".join(f"  [{heading}], [{standards}], []," for heading, standards in ROWS)
    path.write_text(f"#set page(width: 210mm, height: 297mm, margin: 15mm)\n#set text(size: 10pt)\n#table(columns: (1fr, 2fr, 1fr), stroke: 0.5pt, {HEAD}\n{cells}\n)\n", encoding="utf-8")
    return typst.compile(str(path), root=str(directory), timestamp=0)


@pytest.fixture(autouse=True)
def empty_store():
    runs.store.clear()
    yield
    runs.store.clear()


@pytest.fixture
def dskp(tmp_path):
    return make_pdf_source("synthetic-dskp", "Synthetic DSKP-like test document", synthetic_dskp(tmp_path), "Synthetic test document", "Synthetic test document, not official")


def top(source, text, objective=CONSUMER, count=3):
    pool, _ = candidates(source, objective)
    q, *vectors = fake_embed("test", [text, *(c.text for c in pool)])
    similarity = {c.sha256: sum(a * b for a, b in zip(q, v)) for c, v in zip(pool, vectors)}
    from antibocor.studio.retrieval import score
    return [item.code for item in score(text, pool, similarity)[:count]]


def test_consumer_mathematics_names_financial_management_insurance_and_taxation_in_the_query():
    keywords = {k.casefold() for k in CONSUMER.keywords_ms}
    assert {"pengurusan kewangan", "insurans", "percukaian", "cukai", "faedah"} <= keywords
    text = query(CONSUMER).casefold()
    assert all(term in text for term in ("financial", "insurance", "taxation", "kewangan", "insurans", "percukaian"))
    assert {s.title for s in CONSUMER.standards} == {"Financial Planning and Management", "Risk and insurance coverage", "Taxation"}


def test_the_expanded_query_finds_the_subject_titled_consumer_topics_the_title_alone_missed(dskp):
    assert [c.code for c in dskp.chunks if c.code][:2] == ["1.1.1", "1.1.2"]
    titles_only = top(dskp, f"{CONSUMER.title.ms} {CONSUMER.title.en}")
    expanded = top(dskp, query(CONSUMER))
    consumer = {"3.1.1", "3.1.2", "3.2.1", "3.2.2", "3.3.1", "3.3.2"}
    assert len(set(expanded) & consumer) == 3 and len(set(titles_only) & consumer) < len(set(expanded) & consumer)


def test_an_objective_the_document_lacks_abstains_instead_of_grounding_in_a_neighbour(dskp):
    pool, mapped = candidates(dskp, LINEAR)
    low = rank(LINEAR, dskp, pool, {c.sha256: 0.3 for c in pool}, mapped=mapped)  # stubbed similarities below the measured threshold
    assert low.abstained and "is not covered by Synthetic DSKP-like test document" in low.reason and low.chunks == []
    # Explicit mapping always wins: the examiner's tags are the only candidates and no threshold applies.
    tagged = dskp.model_copy(update={"chunks": [c.model_copy(update={"objective_id": LINEAR.id}) if c.code == "2.1.1" else c for c in dskp.chunks]})
    pool, mapped = candidates(tagged, LINEAR)
    assert mapped and [c.code for c in pool] == ["2.1.1"]
    assert not rank(LINEAR, tagged, pool, {c.sha256: 0.3 for c in pool}, mapped=True).abstained


def test_imported_pdf_provenance_is_recorded_on_the_source_and_every_retrieved_chunk(client, dskp, monkeypatch):
    from antibocor.persistence import db, repository
    fake_model(monkeypatch, iter([]))
    with db.lock, db.Session() as session:
        repository.add_source(session, dskp.model_copy(update={"original_sha256": "0" * 64, "revision_id": "rev-1"}))
        repository.map_chunks(session, dskp.id, CONSUMER.id, [c.id for c in dskp.chunks if c.code and c.code.startswith("3.")])
        session.commit()
    run = start(client, objective_id="consumer.money", source_id=dskp.id)
    assert run["source_id"] == dskp.id and len(run["retrieved_chunk_ids"]) >= 1
    stored = runs.store.get(run["run_id"]).authoring.plan
    assert stored.source.sha256 == dskp.sha256 and not stored.source.attribution.startswith("Synthetic DSKP") and "not official" in stored.source.attribution
    by_id = {c.id: c for c in dskp.chunks}
    assert all(item.code.startswith("3.") and item.page == 1 and item.sha256 == by_id[item.chunk_id].sha256 and len(item.excerpt) <= 200 for item in stored.retrieved)
    assert [e["id"] for e in stored.excerpts] == [c.chunk_id for c in stored.retrieved[:2]]
    assert dskp.chunks[0].text not in {e["text"] for e in stored.excerpts}


def test_a_staged_run_on_an_imported_source_stops_when_the_objective_is_absent(client, dskp, monkeypatch):
    from antibocor.persistence import db, repository
    from antibocor.studio import pipeline
    fake_model(monkeypatch, iter([]))
    with db.lock, db.Session() as session:
        repository.add_source(session, dskp.model_copy(update={"original_sha256": "0" * 64, "revision_id": "rev-1"}))
        session.commit()

    def absent(source, objective, model, cache_key):  # the real model's similarities are stubbed below the threshold
        pool, mapped = candidates(source, objective)
        return rank(objective, source, pool, {c.sha256: 0.3 for c in pool}, mapped=mapped)
    monkeypatch.setattr(pipeline, "retrieve", absent)
    response = client.post("/api/studio/runs", json={"objective_id": "algebra.linear", "source_id": dskp.id})
    assert response.status_code == 422 and "is not covered by Synthetic DSKP-like test document" in response.json()["detail"]
    assert client.get("/api/studio/runs").json() == []
    assert client.post("/api/studio/runs", json={"objective_id": "relations.variation", "source_id": "missing"}).status_code == 404


def test_changing_the_source_mapping_invalidates_a_run_in_flight(client, dskp, monkeypatch):
    from antibocor.persistence import db, repository
    fake_model(monkeypatch, iter([]))
    with db.lock, db.Session() as session:
        repository.add_source(session, dskp.model_copy(update={"original_sha256": "0" * 64, "revision_id": "rev-1"}))
        repository.map_chunks(session, dskp.id, VARIATION.id, [c.id for c in dskp.chunks if c.code == "4.1.1"])
        session.commit()
    run = start(client, objective_id="relations.variation", source_id=dskp.id)
    run = send(client, run, INTENT).json()
    mapped = client.put(f"/api/sources/{dskp.id}/mapping", json={"objective_id": "relations.variation", "chunk_ids": []})
    assert mapped.status_code == 200
    stale = send(client, run, WORDING)
    assert stale.status_code == 409 and stale.json()["detail"]["code"] == "stale_run"
    assert client.get(f"/api/studio/runs/{run['run_id']}").json()["status"] == "stale" and client.get("/api/drafts").json() == []
