"""The matched question on its generated paper page, with verified highlights only."""
import re

import pytest

from antibocor.compiler.fixtures import demo_request
from antibocor.compiler.pdf import render_pdf
from antibocor.compiler.service import compile_exam
from antibocor.forensics import extract, fuse
from antibocor.forensics.fusion import _normalize
from antibocor.forensics.source import locate
from tests.test_api import AGENT, active, sse

SKIPPED = {"status": "skipped", "candidates": []}


@pytest.fixture(scope="module")
def compiled():
    return compile_exam(demo_request())


def perak(compiled):
    return next(f for f in compiled.forms if f.batch_id == "batch-prk")


def located(compiled, form, item, text):
    extraction = extract(text.encode(), "text/plain")
    candidate = next(c for c in fuse(extraction, compiled, SKIPPED)["instances"] if c["instance_id"] == item.id)
    result = locate(render_pdf(compiled, form.id), item, candidate["language"], extraction["lines"], candidate["spans"],
                    candidate["channels"]["equation"] == "exact", (item.math or {}).get("text"))
    return result, extraction


def test_stem_words_are_boxed_on_the_page_only_when_the_evidence_has_them(compiled):
    form = perak(compiled)
    item = form.instances[1]
    result, extraction = located(compiled, form, item, f"soalan bocor!!\n{item.stem.ms}")
    assert result["located"] and result["page"] == 0 and result["page_count"] == 2
    evidence = set(_normalize(" ".join(line["text"] for line in extraction["lines"])).split())
    assert {"word", "number"} <= {w["kind"] for w in result["words"]}
    for word in result["words"]:
        x0, y0, x1, y1 = word["box"]
        assert 0 <= x0 < x1 <= result["page_width"] and 0 <= y0 < y1 <= result["page_height"]
        assert word["text"] in evidence and word["lines"] == [1]
    assert {"72", "3", "6"} == {w["text"] for w in result["words"] if w["kind"] == "number"}


def test_changed_numbers_are_never_highlighted(compiled):
    form = perak(compiled)
    item = form.instances[1]
    result, _ = located(compiled, form, item, re.sub(r"\d+", lambda m: str(int(m.group()) + 7), item.stem.ms))
    assert result["located"] and result["words"] and not [w for w in result["words"] if w["kind"] == "number"]


def test_question_on_the_second_page_and_a_displayed_equation(compiled):
    form = perak(compiled)
    last = form.instances[3]
    result, _ = located(compiled, form, last, last.stem.en)
    assert result["located"] and result["page"] == 1
    first = form.instances[0]
    result, _ = located(compiled, form, first, first.stem.en)
    [equation] = [w for w in result["words"] if w["kind"] == "equation"]
    assert result["page"] == 0 and equation["text"] == first.math["text"] and equation["lines"] == [0]
    assert 0 <= equation["box"][0] < equation["box"][2] <= result["page_width"]


def test_text_the_paper_does_not_print_is_not_located(compiled):
    form = perak(compiled)
    item = form.instances[1].model_copy(update={"stem": form.instances[1].stem.model_copy(update={"ms": "Teks ini tidak dicetak pada mana-mana kertas."})})
    result = locate(render_pdf(compiled, form.id), item, "ms", [{"text": "Teks ini tidak dicetak"}], [0], False, None)
    assert result == {"located": False, "page": None, "page_count": 2, "page_width": None, "page_height": None, "words": []}


def test_source_routes(client):
    client.post("/api/compile", json={}).raise_for_status()
    form = active(client, "batch-prk")
    item = form["instances"][1]
    incident = client.post("/api/evidence", files={"file": ("leak.txt", item["stem"]["ms"].encode(), "text/plain")}).json()
    url = f"/api/incidents/{incident['id']}"
    assert client.get(f"{url}/source-match", params={"instance_id": item["id"], "form_id": form["id"]}).status_code == 409
    events = sse(client.post("/api/agents/forensics/run", json={**AGENT, "threadId": "t", "runId": "r", "forwardedProps": {"incident_id": incident["id"]}}))
    assert events[-1]["type"] == "RUN_FINISHED"
    match = client.get(f"{url}/source-match", params={"instance_id": item["id"], "form_id": form["id"]})
    assert match.status_code == 200, match.text
    body = match.json()
    assert body["located"] and body["page"] == 0 and body["form_id"] == form["id"] and body["language"] == "ms" and body["words"]
    assert client.get(f"{url}/source-match", params={"instance_id": item["id"], "form_id": "unknown-form"}).status_code == 404
    assert client.get(f"{url}/source-match", params={"instance_id": "unknown", "form_id": form["id"]}).status_code == 404
    page = client.get(f"{url}/source/{form['id']}/pages/0")
    assert page.status_code == 200 and page.headers["content-type"] == "image/jpeg" and page.content[:2] == b"\xff\xd8"
    assert client.get(f"{url}/source/{form['id']}/pages/{body['page_count']}").status_code == 404
    assert client.get(f"{url}/source/unknown-form/pages/0").status_code == 404
