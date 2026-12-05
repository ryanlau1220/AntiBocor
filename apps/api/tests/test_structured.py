from itertools import product

from hypothesis import given, settings, strategies as st
import pytest
from pydantic import ValidationError

from antibocor.compiler.fixtures import demo_families
from antibocor.compiler.pdf import _payload, render_pdf
from antibocor.compiler.service import _build, compile_exam, family_report, generate_instances, siblings, validate_instance
from antibocor.compiler.structured import structured_blueprint, structured_families
from antibocor.domain.models import CompileRequest, StructuredFamily, StructuredInstance
from antibocor.scenarios.presets import PRESETS

FAMILIES = structured_families()


def _request(**policy) -> CompileRequest:
    network = PRESETS["structured"].network()
    blueprint = structured_blueprint().model_copy(update=policy)
    return CompileRequest(blueprint=blueprint.model_dump() | {"version": 1}, families=[*demo_families(), *FAMILIES], batches=network.batches, storage_sites=network.storage_sites,
                          reserve_storage_site_id="store-district-reserve", reserve_count=blueprint.reserve_count)


def test_fixture_families_are_three_part_original_and_independent():
    assert len(FAMILIES) == 9 and all(isinstance(f, StructuredFamily) for f in FAMILIES)
    assert {f.objective_id for f in FAMILIES} == {"relations.variation", "consumer.money", "measurement.motion"}
    assert {f.table.display for f in FAMILIES} == {"table", "bar_chart"}
    for family in FAMILIES:
        assert family.marks == 6 and [p.marks for p in family.parts] == [2, 2, 2]
        assert not siblings(family, [*demo_families(), *FAMILIES])
        report = family_report(family)
        assert report["valid"] >= 80 and report["samples"], family.family_id


def test_every_part_is_solved_independently_and_the_table_shows_the_values_used():
    for family in FAMILIES:
        for item in generate_instances(family, limit=40):
            assert isinstance(item, StructuredInstance) and validate_instance(item)
            assert item.answer == item.parts[-1].answer and sum(p.marks for p in item.parts) == item.marks == 6
            assert "{" not in item.stem.en and all(f"({p.letter})" in item.stem.en for p in item.parts)
            for row in item.table.rows:
                assert all(cell.value == str(item.values[cell.name]) for cell in row.cells)
            for text in (item.table.description.ms, item.table.description.en):  # accessibility text carries every value
                assert all(cell.value in text for row in item.table.rows for cell in row.cells)


@settings(max_examples=60, deadline=None)
@given(st.data())
def test_random_parameter_combinations_validate_or_are_skipped(data):
    family = data.draw(st.sampled_from(FAMILIES))
    values = {p.name: data.draw(st.sampled_from(list(p.values()))) for p in family.parameters}
    item = _build(family, values)
    assert item is None or (validate_instance(item) and item.validation_passed)


def test_tampering_with_a_part_table_or_marks_fails_validation():
    item = generate_instances(FAMILIES[0], limit=1)[0]
    wrong_part = item.model_copy(update={"parts": [item.parts[0].model_copy(update={"answer": str(int(item.parts[0].answer) + 1)}), *item.parts[1:]]})
    assert not validate_instance(wrong_part)
    row = item.table.rows[0].model_copy(update={"cells": [item.table.rows[0].cells[0].model_copy(update={"value": "999"}), *item.table.rows[0].cells[1:]]})
    assert not validate_instance(item.model_copy(update={"table": item.table.model_copy(update={"rows": [row, *item.table.rows[1:]]})}))
    assert not validate_instance(item.model_copy(update={"parts": [item.parts[0].model_copy(update={"marks": 3}), *item.parts[1:]]}))


def test_family_validation_rejects_unsafe_structure():
    data = FAMILIES[0].model_dump()
    with pytest.raises(ValidationError, match="marks"):
        StructuredFamily.model_validate({**data, "marks": 5})
    parts = [dict(p) for p in data["parts"]]
    parts[1]["relation"] = "t = k*zz"
    with pytest.raises(ValidationError, match="undefined|cannot see"):
        StructuredFamily.model_validate({**data, "parts": parts})
    parts = [dict(p) for p in data["parts"]]
    parts[0]["prompt"] = {"ms": "Hitung {k}.", "en": "Calculate {k}."}
    with pytest.raises(ValidationError, match="answers"):
        StructuredFamily.model_validate({**data, "parts": parts})
    with pytest.raises(ValidationError, match="bar chart"):
        StructuredFamily.model_validate({**data, "table": {**data["table"], "display": "bar_chart"}})


def test_structured_paper_compiles_without_sharing_and_renders_pdfs_with_separated_answers():
    compilation = compile_exam(_request())
    assert compilation.solver_status == "OPTIMAL"
    families = [{i.family_id for i in form.instances} for form in compilation.forms]
    assert all(not a & b for a in families for b in families if a is not b)
    form = compilation.forms[0]
    assert sum(i.kind == "structured" for i in form.instances) == 3 and form.total_marks == 29
    candidate = _payload(compilation, form, marking=False)
    structured = [q for q in candidate["questions"] if q["kind"] == "structured"]
    assert len(structured) == 3
    blob = str(structured)
    assert "answer" not in blob and "working" not in blob and "name" not in blob
    scheme = [q for q in _payload(compilation, form, marking=True)["questions"] if q["kind"] == "structured"]
    assert all(p["answer"] and p["working"]["value"] for q in scheme for p in q["parts"])
    for marking in (False, True):
        assert render_pdf(compilation, form.id, marking).startswith(b"%PDF")


def test_structured_slot_is_only_filled_by_structured_families():
    request = _request()
    request = request.model_copy(update={"families": [f for f in request.families if f.kind != "structured"]})
    from antibocor.compiler.service import CompilationError
    with pytest.raises(CompilationError) as error:
        compile_exam(request)
    assert error.value.code == "infeasible" and any(s["kind"] == "structured" for s in error.value.shortages)


def test_api_serves_structured_papers_with_answers_only_in_the_marking_scheme(client):
    import pypdfium2 as pdfium
    summary = client.post("/api/scenarios", json={"name": "Structured", "preset": "structured"}).json()
    client.post(f"/api/scenarios/{summary['id']}/activate").raise_for_status()
    workspace = client.get("/api/scenario").json()
    assert len(workspace["families"]) == 24 + 9
    compilation = client.post("/api/compile", json={"structural_balance": True}).json()
    assert compilation["solver_settings"]["structural_balance"] is True
    form = compilation["forms"][0]
    for kind in ("paper", "marking-scheme"):
        response = client.get(f"/api/forms/{form['id']}/{kind}")
        document = pdfium.PdfDocument(response.content)
        try:
            text = "\n".join(document[i].get_textpage().get_text_range() for i in range(len(document)))
        finally:
            document.close()
        assert "Bahagian B: Berstruktur / Section B: Structured" in text and "(a)" in text and "(c)" in text
        assert ("Jawapan / Answer:" in text) == (kind == "marking-scheme")
    report = client.get(f"/api/forms/{form['id']}/validation-report").json()
    assert report["checks"] if "checks" in report else report


def test_forensics_and_recovery_work_on_a_structured_question(client):
    from tests.test_forensic_evidence import run, stored, upload
    summary = client.post("/api/scenarios", json={"name": "Structured", "preset": "structured"}).json()
    client.post(f"/api/scenarios/{summary['id']}/activate").raise_for_status()
    compilation = client.post("/api/compile", json={}).json()
    form = compilation["forms"][0]
    leaked = next(i for i in form["instances"] if i["kind"] == "structured")
    # A forwarded message that retypes the whole question: context, table values and every part.
    incident = upload(client, leaked["stem"]["en"])
    assert run(client, incident["id"])[-1]["type"] == "RUN_FINISHED"
    assert stored(client, incident["id"])["report"]["fusion"]["lead"] == {"type": "instance", "id": leaked["id"]}
    client.post(f"/api/incidents/{incident['id']}/confirm", json={"scope": "family", "target_id": leaked["family_id"]}).raise_for_status()
    plan = client.post(f"/api/incidents/{incident['id']}/recompile", json={}).json()
    assert plan["status"] in {"recompilation_available", "intervention_required"}
    if plan["status"] == "recompilation_available":
        replaced = [i for f in plan["replacement_compilation"]["forms"] for i in f["instances"]]
        assert all(i["family_id"] != leaked["family_id"] for i in replaced)
