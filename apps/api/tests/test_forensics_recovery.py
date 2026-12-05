from io import BytesIO

import httpx
import pytest
import json
import random
import re
import hashlib
import numpy as np
import qrcode
from PIL import Image, ImageDraw, ImageFont

from antibocor.compiler.fixtures import demo_request
from antibocor.compiler.pdf import render_pdf
from antibocor.compiler.service import compile_exam
from antibocor.forensics import extract, fuse, semantic, semantic_match, synthetic
from antibocor.forensics.fusion import _align, _equation, _level, _operator_conflict, reading
from antibocor.forensics.preprocess import derive, page_outline
from antibocor.recovery.recompile import plan_recompilation, snapshot_hash
from antibocor.recovery.service import exposure, impact, plan
from tests.test_api import REPLACEMENT, RESERVE
from tests.test_studio import fake_embed

SKIPPED = {"status": "skipped", "candidates": []}


@pytest.fixture(scope="module")
def compiled():
    return compile_exam(demo_request())


def primary(compiled, batch):
    return next(f for f in compiled.forms if f.batch_id == batch)


def text_evidence(text, codes=()):
    return {**extract(text.encode(), "text/plain"), "codes": list(codes)}


def demo_fusion(compiled, kind):
    data, mime, _ = synthetic.demo(kind, compiled, lambda form_id: render_pdf(compiled, form_id))
    return fuse(extract(data, mime), compiled, SKIPPED)


def ranked(*instances):
    return {"status": "completed", "candidates": [{"instance_id": i.id, "family_id": i.family_id, "cosine_similarity": 0.9 - n / 10} for n, i in enumerate(instances)]}


def test_single_question_gives_an_instance_lead_with_spans_and_numbers(compiled):
    form = primary(compiled, "batch-sgr")
    item = form.instances[1]
    for result in (fuse(text_evidence(f"soalan bocor!!\n{item.stem.ms}"), compiled, SKIPPED), demo_fusion(compiled, "cropped-question")):
        assert result["lead"] == {"type": "instance", "id": item.id} and result["other_leads"] == [] and result["abstention_reason"] is None
        top = result["instances"][0]
        assert top["instance_id"] == item.id and top["level"] == "instance" and top["spans"] and top["question_numbers"] == {form.id: 2}
        assert top["channels"]["numbers"] == {"expected": 3, "found": 3} and top["channels"]["wording"] >= 85
        assert result["papers"][0]["form_id"] == form.id and result["storage_sites"][0]["storage_site_id"] == "vault-sgr-02"
        assert result["shown"] == [{"type": "instance", "id": item.id}]
    assert fuse(text_evidence(f"soalan bocor!!\n{item.stem.ms}"), compiled, SKIPPED)["instances"][0]["spans"] == [1]


def test_retyped_message_leads_to_question_three_of_the_sabah_paper(compiled):
    item = primary(compiled, "batch-sbh").instances[2]
    result = demo_fusion(compiled, "retyped-message")
    assert result["lead"] == {"type": "instance", "id": item.id}
def test_real_ocr_and_code_on_a_rendered_paper(compiled):
    import pypdfium2 as pdfium
    form = primary(compiled, "batch-prk")
    page = pdfium.PdfDocument(render_pdf(compiled, form.id))[0].render(scale=2).to_pil()
    buffer = BytesIO()
    page.convert("RGB").save(buffer, format="JPEG", quality=60)
    extracted = extract(buffer.getvalue(), "image/jpeg")
    assert extracted["method"] == "rapidocr" and extracted["codes"] == [form.id]
    result = fuse(extracted, compiled, SKIPPED)
    assert result["lead"] == {"type": "batch", "id": "batch-prk"} and "printed code" in result["lead_reason"]
    assert result["papers"][0]["form_id"] == form.id and result["papers"][0]["code"] and len(result["papers"][0]["questions"]) >= 2
    assert {c["instance_id"] for c in result["instances"] if c["level"] == "instance"} <= {i.id for i in form.instances}
    assert {"type": "paper", "id": form.id} in result["shown"] and result["storage_sites"][0]["storage_site_id"] == "vault-prk-01"


def test_covered_digits_give_a_family_lead(compiled):
    item = primary(compiled, "batch-prk").instances[2]
    result = demo_fusion(compiled, "occluded-question")
    assert result["lead"] == {"type": "family", "id": item.family_id}
    top = result["instances"][0]
    assert top["instance_id"] == item.id and top["level"] == "family" and top["channels"]["numbers"]["found"] < top["channels"]["numbers"]["expected"]
    assert result["shown"] == [{"type": "family", "id": item.family_id}]


def test_covered_wording_of_several_families_on_different_papers_lists_each_family(compiled):
    """Regression from the simulated capture evaluation: this used to abstain although each family matched by wording."""
    first, second = primary(compiled, "batch-prk").instances[1], primary(compiled, "batch-sbh").instances[2]
    assert first.family_id != second.family_id and first.math is None and second.math is None
    text = "\n".join(re.sub(r"\d+(?:\.\d+)?", "[covered]", item.stem.en) for item in (first, second))
    result = fuse(text_evidence(text), compiled, SKIPPED)
    leads = [result["lead"], *result["other_leads"]]
    assert {(lead["type"], lead["id"]) for lead in leads} == {("family", first.family_id), ("family", second.family_id)}
    assert result["abstention_reason"] is None and "different papers" in result["lead_reason"]


def test_two_papers_give_a_lead_and_another(compiled):
    perak, sabah = primary(compiled, "batch-prk").instances[1], primary(compiled, "batch-sbh").instances[2]
    result = demo_fusion(compiled, "threads-two-papers")
    assert result["lead"]["type"] == "instance" and len(result["other_leads"]) == 1
    assert {result["lead"]["id"], result["other_leads"][0]["id"]} == {perak.id, sabah.id}
    assert "2 different papers" in result["lead_reason"]


def test_code_from_another_paper_abstains(compiled):
    other = primary(compiled, "batch-sbh")
    image = qrcode.make(other.id).convert("RGB")
    data = BytesIO()
    image.save(data, format="PNG")
    item = primary(compiled, "batch-prk").instances[0]
    result = fuse(text_evidence(item.stem.en, extract(data.getvalue(), "image/png")["codes"]), compiled, SKIPPED)
    assert result["lead"] is None and "conflicts" in result["abstention_reason"] and result["contradictions"]
    assert {"type": "paper", "id": other.id} in result["shown"]


def test_code_conflicting_with_redacted_family_abstains(compiled):
    other = primary(compiled, "batch-prk")
    form = primary(compiled, "batch-sgr")
    item = next(item for item in form.instances if item.math is None)
    redacted = re.sub(r"\d+", "", item.stem.en)
    result = fuse(text_evidence(redacted, [other.id]), compiled, SKIPPED)
    assert result["lead"] is None
    assert "conflicts" in result["abstention_reason"]
    assert {"type": "family", "id": item.family_id} in result["shown"]


def test_reordered_quantities_do_not_identify_instance(compiled):
    item = next(item for form in compiled.forms for item in form.instances
                if item.math is None and len(set(re.findall(r"\d+", item.stem.en))) >= 2)
    numbers = list(re.finditer(r"\d+", item.stem.en))
    first = numbers[0]
    second = next(match for match in numbers[1:] if match.group() != first.group())
    changed = item.stem.en[:first.start()] + second.group() + item.stem.en[first.end():second.start()] + first.group() + item.stem.en[second.end():]
    result = fuse(text_evidence(changed), compiled, SKIPPED)
    assert result["lead"] != {"type": "instance", "id": item.id}
    candidate = next(candidate for candidate in result["instances"] if candidate["instance_id"] == item.id)
    assert "different order" in " ".join(candidate["contradictions"])


def test_same_number_order_with_changed_units_is_a_conflict():
    stem = "A force of 72 N acts at 3 cm and then at 6 cm."
    altered = "At 72 cm the force is 3 N, and then at 6 cm."
    match = _align(stem, reading([{"text": altered}]))
    assert match["numbers"] == {"expected": 3, "found": 3}
    assert match["number_order_conflict"]


def test_operator_change_abstains(compiled):
    item = next(i for f in compiled.forms for i in f.instances if i.math and " + " in i.stem.en)
    result = fuse(text_evidence(item.stem.en.replace(" + ", " - ", 1)), compiled, SKIPPED)
    top = result["instances"][0]
    assert result["lead"] is None and "contradictions" in result["abstention_reason"]
    assert top["instance_id"] == item.id and top["channels"]["equation"] == "operators_differ" and top["contradictions"]
    exact = fuse(text_evidence(item.stem.en), compiled, SKIPPED)
    assert exact["lead"] == {"type": "instance", "id": item.id} and exact["instances"][0]["channels"]["equation"] == "exact"
    assert not _operator_conflict("3x − 2 = 7", "3x - 2 = 7")
    assert not _operator_conflict("3x + 2 = 7", "3x 2 7")


def test_multiplication_signs_decimals_and_grouped_numbers():
    for typed in ("5 x 3 = 15", "5 X 3 = 15"):
        assert _equation({"text": "5 × 3 = 15"}, [{"text": typed}]) == "exact"
    assert _equation({"text": "5 × 3 = 15"}, [{"text": "5 + 3 = 15"}]) == "operators_differ"
    assert _operator_conflict("5 + 3 = 15", "5 x 3 = 15") and not _operator_conflict("3x² + 2 = 14", "3x2 + 2 = 14")
    assert [value for _, _, value in reading([{"text": "Simpanan RM1,250.50 sahaja"}])["numbers"]] == ["1250.5"]
    grouped = _align("Encik Lim menyimpan RM1,250.50 dalam akaun selama 2 tahun.", reading([{"text": "Encik Lim menyimpan RM1,250.50 dalam akaun selama 2 tahun."}]))
    assert grouped["numbers"] == {"expected": 2, "found": 2} and not grouped["number_order_conflict"]
    spaced = _align("Panjang sisi segi empat itu ialah 2.5 cm dan lebarnya 4 cm.", reading([{"text": "Panjang sisi segi empat itu ialah 2.5cm dan lebarnya 4 cm."}]))
    assert spaced["numbers"] == {"expected": 2, "found": 2} and not spaced["number_order_conflict"]
    changed = _align("Panjang sisi segi empat itu ialah 2.5 cm dan lebarnya 4 cm.", reading([{"text": "Panjang sisi segi empat itu ialah 25 cm dan lebarnya 4 cm."}]))
    assert changed["numbers"] == {"expected": 2, "found": 1}


def test_generic_and_unrelated_text_abstain(compiled):
    for text in ("Selesaikan persamaan linear berikut.", "Cuaca hari ini cerah dan berangin di pantai timur.", "x"):
        result = fuse(text_evidence(text), compiled, SKIPPED)
        assert result["lead"] is None and result["abstention_reason"] and result["shown"] == []
    assert fuse(text_evidence("x"), compiled, SKIPPED)["abstention_reason"] == "No readable text was found."


def test_wording_without_numbers_cannot_prove_exact_instance():
    candidate = {"contradictions": [], "channels": {"wording": 100, "coverage": 1, "numbers": {"expected": 0, "found": 0}, "equation": None, "semantic_rank": None}}
    assert _level(candidate, {"math": False, "span_chars": 50}) == "family"


def test_typed_evidence_text_is_read_by_ocr():
    image = Image.new("RGB", (900, 120), "white")
    ImageDraw.Draw(image).text((20, 40), "Selesaikan persamaan linear berikut. 7x + 3 = 24", fill="black", font=ImageFont.load_default(size=28))
    data = BytesIO()
    image.save(data, format="PNG")
    assert "7x + 3 = 24" in extract(data.getvalue(), "image/png")["text"].replace("  ", " ")


def test_evidence_validation():
    for data, mime in [(b"", "text/plain"), (b"not a pdf", "application/pdf"), (b"x", "image/gif"), (b"\xff\xfe", "text/plain"), (b"plain", "image/png")]:
        with pytest.raises(ValueError):
            extract(data, mime)


def test_oversized_pdf_page_is_rejected_before_render():
    from antibocor.forensics.extract import render_pdf_page
    import pypdfium2 as pdfium

    class OversizedPage:
        def get_size(self):
            return 10_000, 10_000

        def render(self, **kwargs):
            pytest.fail("The oversized PDF must not be rasterized")

    with pytest.raises(ValueError, match="pixel limit"):
        render_pdf_page(OversizedPage())
    pdf = pdfium.PdfDocument.new()
    pdf.new_page(10_000, 10_000)
    data = BytesIO()
    pdf.save(data)
    pdf.close()
    with pytest.raises(ValueError, match="pixel limit"):
        extract(data.getvalue(), "application/pdf")


class FakeEmbedding:
    name = "test embedding"
    fingerprint = "test-model-v1"
    def __init__(self):
        self.sent = []
        self.fail = False
    def available(self):
        return True
    def encode(self, texts):
        if self.fail:
            raise ValueError("offline")
        self.sent.append(texts)
        return fake_embed("test", texts)


def test_semantic_rank_alone_never_leads(compiled, clean, monkeypatch):
    embedding = FakeEmbedding()
    monkeypatch.setattr(semantic, "provider", lambda: embedding)
    result = semantic_match("Find the matching equation", compiled)
    assert result["status"] == "completed" and "lead" not in result
    assert fuse(text_evidence("Find the matching equation"), compiled, result)["lead"] is None
    item = primary(compiled, "batch-sgr").instances[2]
    fused = fuse(text_evidence("Soalan kertas esok tentang faedah simpanan di bank."), compiled, ranked(item))
    assert fused["lead"] is None and fused["instances"][0]["instance_id"] == item.id and fused["instances"][0]["channels"]["semantic_rank"] == 1
    embedding.fail = True
    assert semantic_match("Find the matching equation", compiled)["status"] == "unavailable"


def test_instance_embeddings_are_cached_by_stem_hash(compiled, clean, monkeypatch):
    embedding = FakeEmbedding()
    monkeypatch.setattr(semantic, "provider", lambda: embedding)
    first = semantic_match("Hitung harga pen yang dibeli oleh Siti", compiled)
    second = semantic_match("Hitung harga pen yang dibeli oleh Siti", compiled)
    instances = {item.id for form in compiled.forms for item in form.instances}
    assert [len(texts) for texts in embedding.sent] == [1 + 2 * len(instances), 1]
    assert first["status"] == second["status"] == "completed" and first["candidates"] == second["candidates"]
    embedding.fingerprint = "test-model-v2"
    assert semantic_match("Hitung harga pen yang dibeli oleh Siti", compiled)["status"] == "completed"
    assert len(embedding.sent[-1]) == 1 + 2 * len(instances)


def test_changed_embedding_model_is_not_cached(compiled, clean, monkeypatch):
    class Replaced(FakeEmbedding):
        def encode(self, texts):
            vectors = super().encode(texts)
            self.fingerprint = "test-model-v2"
            return vectors
    embedding = Replaced()
    monkeypatch.setattr(semantic, "provider", lambda: embedding)
    monkeypatch.setattr(semantic.instance_vectors, "add", lambda *args: pytest.fail("Changed weights must not be cached"))
    result = semantic_match("Find the matching equation", compiled)
    assert result["status"] == "unavailable" and not result["candidates"]


def test_paraphrase_with_all_numbers_needs_semantic_rank_one(compiled):
    item = primary(compiled, "batch-sgr").instances[2]
    other = primary(compiled, "batch-prk").instances[0]
    evidence = text_evidence(f"weh soalan esok pasal kipas. harga dia RM{item.values['p']} tapi kena tambah cukai jualan {item.values['r']}%. kena bayar berapa semua?")
    assert fuse(evidence, compiled, ranked(item, other))["lead"] == {"type": "instance", "id": item.id}
    assert fuse(evidence, compiled, ranked(other, item))["lead"] is None
    assert fuse(evidence, compiled, SKIPPED)["lead"] is None


def test_impact_by_scope(compiled):
    prk = primary(compiled, "batch-prk")
    item = prk.instances[0]
    assert impact(compiled, "instance", item.id)["affected_candidate_count"] == 1160
    assert impact(compiled, "family", item.family_id)["affected_batch_ids"] == ["batch-prk"]
    site = impact(compiled, "storage_site", "vault-prk-01")
    assert site["affected_centres"][0]["name"] == "Ipoh centre" and site["total_candidate_count"] == 3560
    assert set(site["excluded_family_ids"]) == {i.family_id for i in prk.instances}
    store = impact(compiled, "storage_site", "store-reserve")
    assert store["affected_candidate_count"] == 0 and len(store["compromised_reserve_ids"]) == 2
    with pytest.raises(ValueError):
        exposure(compiled, "centre", "x")


def test_reserves_need_selection_independence_and_capacity(compiled):
    reserves = [f.id for f in compiled.forms if f.is_reserve]
    assert plan(compiled, "storage_site", "vault-prk-01")["status"] == "reserve_selection_required"
    ok = plan(compiled, "storage_site", "vault-prk-01", reserves[:1])
    assert ok["status"] == "reserve_available" and ok["assignments"][0]["reserve_form_id"] == reserves[0]
    assert plan(compiled, "storage_site", "store-reserve", reserves)["status"] == "no_primary_affected"
    blocked = plan(compiled, "family", primary(compiled, "batch-sgr").instances[0].family_id, reserves, extra_families={i.family_id for f in compiled.forms if f.is_reserve for i in f.instances})
    assert blocked["status"] == "intervention_required" and blocked["eligible_reserve_ids"] == []


def test_recompilation_replaces_and_reports_shortage(compiled):
    request = demo_request()
    family = primary(compiled, "batch-prk").instances[0].family_id
    result = plan_recompilation(compiled, "family", family, request)
    assert result["status"] == "recompilation_available"
    replacement = result["replacement_compilation"]["forms"][0]
    assert family not in {i["family_id"] for i in replacement["instances"]}
    others = {i.family_id for f in compiled.forms if f.batch_id != "batch-prk" for i in f.instances}
    assert not others & {i["family_id"] for i in replacement["instances"]}
    used = {i.family_id for f in compiled.forms for i in f.instances}
    request.excluded_family_ids = [f.family_id for f in request.families if f.family_id not in used and f.objective_id == "algebra.linear"]
    short = plan_recompilation(compiled, "family", family, request)
    assert short["status"] == "intervention_required" and short["shortages"][0]["objective_id"] == "algebra.linear"


def related(result, reason):
    return [entry for entry in result["related"] if entry["reason"] == reason]


def test_same_structure_and_same_site_are_related_but_not_counted(compiled):
    reserve_1, reserve_2 = [f for f in compiled.forms if f.is_reserve]
    family = primary(compiled, "batch-prk").instances[1].family_id
    result = impact(compiled, "family", family)
    assert family == "demo.variation.006" and result["affected_candidate_count"] == 1160 and result["affected_batch_ids"] == ["batch-prk"]
    [entry] = related(result, "same_structure")
    assert (entry["type"], entry["id"], entry["reserve_ids"], entry["candidate_count"]) == ("family", "demo.variation.002", [reserve_1.id], 0)
    assert entry["related_to"] == {"type": "family", "id": family} and result["related_candidate_count"] == 0
    assert reserve_1.id not in result["affected_form_ids"] and result["included"] == []
    paper = impact(compiled, "paper", reserve_1.id)
    assert paper["affected_form_ids"] == [reserve_1.id] and paper["affected_candidate_count"] == 0
    [site] = related(paper, "same_storage_site")
    assert (site["type"], site["id"], site["related_to"]) == ("paper", reserve_2.id, {"type": "storage_site", "id": "store-reserve"})
    assert related(paper, "same_structure")[0]["batch_ids"] == ["batch-prk"] and paper["related_candidate_count"] == 1160


def test_same_family_with_other_numbers_is_related(compiled):
    from antibocor.compiler.service import generate_instances
    item = primary(compiled, "batch-prk").instances[0]
    family = next(f for f in demo_request().families if f.family_id == item.family_id)
    other = next(i for i in generate_instances(family) if i.id != item.id)
    reserve = next(f for f in compiled.forms if f.is_reserve)
    view = compiled.model_copy(update={"forms": [f.model_copy(update={"instances": [other, *f.instances[1:]]}) if f.id == reserve.id else f for f in compiled.forms]})
    result = impact(view, "instance", item.id)
    [entry] = related(result, "same_family")
    assert (entry["type"], entry["id"], entry["reserve_ids"], entry["related_to"]) == ("family", item.family_id, [reserve.id], {"type": "instance", "id": item.id})
    assert result["affected_candidate_count"] == 1160 and reserve.id not in result["affected_form_ids"]


def test_other_items_in_the_evidence_are_related(compiled):
    perak, sabah = primary(compiled, "batch-prk").instances[1], primary(compiled, "batch-sbh").instances[2]
    shown = [(s["type"], s["id"]) for s in demo_fusion(compiled, "threads-two-papers")["shown"]]
    assert ("instance", sabah.id) in shown
    result = impact(compiled, "instance", perak.id, shown=shown)
    entry = next(e for e in related(result, "same_evidence") if e["id"] == sabah.id)
    assert entry["type"] == "instance" and entry["batch_ids"] == ["batch-sbh"] and entry["candidate_count"] == 760
    assert result["affected_candidate_count"] == 1160 and result["related_candidate_count"] >= 760
    assert not any(e["id"] == perak.id for e in result["related"])


def test_included_items_widen_plans(compiled):
    reserve_1, reserve_2 = [f.id for f in compiled.forms if f.is_reserve]
    family = primary(compiled, "batch-prk").instances[1].family_id
    assert plan(compiled, "family", family, [reserve_1, reserve_2])["eligible_reserve_ids"] == [reserve_1, reserve_2]
    widened = plan(compiled, "family", family, [reserve_1, reserve_2], also=[("family", "demo.variation.002")])
    assert widened["eligible_reserve_ids"] == [reserve_2] and widened["assignments"][0]["reserve_form_id"] == reserve_2
    assert reserve_1 in widened["compromised_reserve_ids"] and widened["included"] == [{"type": "family", "id": "demo.variation.002"}]
    request = demo_request()
    also = [("family", "demo.variation.002")]
    result = plan_recompilation(compiled, "batch", "batch-prk", request, also=also)
    assert result["status"] == "recompilation_available" and "demo.variation.002" in result["excluded_family_ids"]
    assert "demo.variation.002" not in {i["family_id"] for f in result["replacement_compilation"]["forms"] for i in f["instances"]}
    assert result["snapshot_hash"] != snapshot_hash(compiled, request, "batch", "batch-prk")


def test_photograph_outline_is_found(compiled):
    page = synthetic.render_page(render_pdf(compiled, primary(compiled, "batch-sbh").id))
    photo, corners = synthetic.photograph(page, random.Random(1))
    found = page_outline(photo)
    assert found is not None
    assert all(abs(a - b) <= 0.02 * max(photo.size) for corner, truth in zip(found, corners) for a, b in zip(corner, truth))


def test_upside_down_photo_reads_best_from_the_corrected_copy(compiled):
    form = primary(compiled, "batch-sbh")
    photo, _ = synthetic.photograph(synthetic.render_page(render_pdf(compiled, form.id)), random.Random(2), upside_down=True)
    extracted = extract(synthetic.jpeg(photo, 55), "image/jpeg")
    passes = {p["name"]: p for p in extracted["passes"]}
    assert extracted["chosen_pass"] == "corrected" and sum(p["chosen"] for p in extracted["passes"]) == 1
    assert any(step.startswith("Rotated") for step in passes["corrected"]["steps"])
    assert passes["corrected"]["quality"] > passes["original"]["quality"]
    text = " ".join(extracted["text"].split())
    assert sum(" ".join(i.prompt.en.split()[:4]) in text for i in form.instances) >= 3


def test_tilted_crop_is_deskewed():
    image = Image.new("RGB", (1100, 260), "white")
    draw = ImageDraw.Draw(image)
    for y, line in enumerate(["Selesaikan persamaan linear berikut dengan teliti.", "Tunjukkan semua langkah kerja anda di ruang jawapan."]):
        draw.text((40, 60 + 70 * y), line, fill="black", font=ImageFont.load_default(size=34))
    tilted = image.rotate(8, expand=True, fillcolor="white")
    extracted = extract(synthetic.jpeg(tilted, 80), "image/jpeg")
    corrected = next(p for p in extracted["passes"] if p["name"] == "corrected")
    assert any(step.startswith("Deskewed") for step in corrected["steps"])
    assert sum(p["chosen"] for p in extracted["passes"]) == 1


def test_screenshots_and_crops_have_no_page_outline(compiled):
    pdf = render_pdf(compiled, primary(compiled, "batch-prk").id)
    page = synthetic.render_page(pdf)
    rows = synthetic.question_box(pdf, primary(compiled, "batch-prk"), 0)
    crop = page.crop((0, rows[0], page.width, rows[1]))
    assert page_outline(synthetic.whatsapp(crop, "Soalan esok", random.Random(3))) is None
    assert page_outline(crop) is None


def test_normalising_reduces_shading():
    shaded = synthetic.shade(Image.new("RGB", (800, 500), (245, 245, 240)), random.Random(4))
    flat = derive(shaded, {"corners": None, "rotation": 0, "flip": False})
    assert np.asarray(flat.convert("L")).std() < np.asarray(shaded.convert("L")).std() / 2


def test_demo_evidence_and_derived_copies(client):
    assert client.post("/api/compile", json={}).status_code == 200
    for kind in synthetic.DEMO_KINDS:
        response = client.get(f"/api/demo-evidence/{kind}")
        assert response.status_code == 200 and response.headers["content-type"].startswith("text/plain" if kind == "retyped-message" else "image/jpeg")
    photo = client.get("/api/demo-evidence/page-photo")
    incident = client.post("/api/evidence", files={"file": (photo.headers["x-filename"], photo.content, "image/jpeg")}).json()
    agent = {"state": {}, "messages": [], "tools": [], "context": [], "threadId": "t", "runId": "r", "forwardedProps": {"incident_id": incident["id"]}}
    events = [json.loads(line[6:]) for line in client.post("/api/agents/forensics/run", json=agent).text.splitlines() if line.startswith("data: ")]
    assert events[-1]["type"] == "RUN_FINISHED"
    assert any(e["type"] == "CUSTOM" and e["value"]["step"] == "derive_copy" and "Perspective corrected" in e["value"]["summary"] for e in events)
    assert events[-1]["result"]["lead"] == {"type": "batch", "id": "batch-sbh"}
    assert any(e["type"] == "CUSTOM" and e["value"] == {"step": "fuse_evidence", "summary": "The whole Sabah paper"} for e in events)
    stored = next(i for i in client.get("/api/scenario").json()["incidents"] if i["id"] == incident["id"])
    fused = stored["report"]["fusion"]
    assert fused["lead"] == {"type": "batch", "id": "batch-sbh"} and fused["score_note"] and fused["papers"] and fused["storage_sites"]
    assert fused["instances"] and all({"channels", "spans", "contradictions", "level"} <= set(c) for c in fused["instances"])
    assert not any("probab" in key for key in re.findall(r'"([^"]+)":', json.dumps(fused)))
    passes = stored["report"]["extraction"]["passes"]
    assert len(passes) <= 3 and sum(p["chosen"] for p in passes) == 1
    corrected = next(p for p in passes if p["name"] == "corrected")
    assert "Perspective corrected from the page outline" in corrected["steps"] and any(s.startswith("Rotated") for s in corrected["steps"])
    url = f"/api/incidents/{incident['id']}/evidence/{stored['evidence'][0]['sha256']}"
    derived = client.get(f"{url}/derived/corrected")
    assert derived.status_code == 200 and derived.headers["content-type"] == "image/jpeg" and derived.content[:2] == b"\xff\xd8"
    original = client.get(url)
    assert hashlib.sha256(original.content).hexdigest() == stored["evidence"][0]["sha256"] == hashlib.sha256(photo.content).hexdigest()
    assert client.get(f"{url}/derived/original").status_code == 404
    assert client.get(f"{url}/derived/unknown").status_code == 404
    assert client.get(f"{url}/pages/0").status_code == 404


def test_including_related_exposure_makes_earlier_plans_stale(client):
    client.post("/api/compile", json={})
    reserves = [f["id"] for f in client.get("/api/scenario").json()["active"]["forms"] if f["is_reserve"]]
    incident = client.post("/api/evidence", files={"file": ("leak.txt", b"Synthetic excerpt reported by a teacher.", "text/plain")}).json()
    url = f"/api/incidents/{incident['id']}"
    assert client.post(f"{url}/include", json={"items": [{"type": "family", "id": "demo.variation.002"}]}).status_code == 409
    confirmed = client.post(f"{url}/confirm", json={"scope": "batch", "target_id": "batch-prk"}).json()
    assert confirmed["included"] == [] and confirmed["decisions"][0]["action"] == "confirmed"
    [twin] = [e for e in confirmed["impact"]["related"] if e["reason"] == "same_structure"]
    assert (twin["id"], twin["reserve_ids"]) == ("demo.variation.002", [reserves[0]])
    reserve_plan = client.post(f"{url}/plan", json={"reserve_ids": reserves}).json()
    replacement = client.post(f"{url}/recompile").json()
    assert reserve_plan["status"] == "reserve_available" and replacement["status"] == "recompilation_available"
    assert client.post(f"{url}/include", json={"items": [{"type": "family", "id": "demo.variation.003"}]}).status_code == 422
    included = client.post(f"{url}/include", json={"items": [{"type": "family", "id": "demo.variation.002"}]}).json()
    assert included["status"] == "confirmed" and included["included"][0]["reason"] == "same_structure"
    assert "demo.variation.002" in included["exposure"]["family_ids"] and reserves[0] in included["impact"]["compromised_reserve_ids"]
    assert included["impact"]["affected_candidate_count"] == 1160 and included["decisions"][-1]["action"] == "included"
    again = client.post(f"{url}/include", json={"items": [{"type": "family", "id": "demo.variation.002"}]}).json()
    assert again == included
    for stale in (reserve_plan, replacement):
        response = client.post(f"/api/recovery-plans/{stale['id']}/apply", json=RESERVE if stale["kind"] == "reserve" else REPLACEMENT)
        assert response.status_code == 409 and response.json()["detail"] == "The confirmed scope changed; create a new plan"
    fresh = client.post(f"{url}/recompile").json()
    assert fresh["status"] == "recompilation_available" and fresh["included"] == included["included"]
    assert "demo.variation.002" not in {i["family_id"] for f in fresh["replacement_compilation"]["forms"] for i in f["instances"]}
    assert client.post(f"/api/recovery-plans/{fresh['id']}/apply", json=REPLACEMENT).json()["applied"]
    assert client.post(f"{url}/include", json={"items": [{"type": "family", "id": "demo.variation.002"}]}).status_code == 409
