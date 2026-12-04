"""The capture kit and its evaluation runner, exercised without OCR: text captures stand in for photographs."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "evals"))
import capture_kit  # noqa: E402
import forensics_capture  # noqa: E402


@pytest.fixture(scope="module")
def kit(tmp_path_factory):
    out = tmp_path_factory.mktemp("kit")
    capture_kit.prepare(out)
    return out


def test_kit_has_pdfs_ground_truth_manifest_and_checklist(kit):
    rows = json.loads((kit / "manifest.template.json").read_text())
    assert len(rows) >= 20 and all(row["source"] == "real_photo" and not row["file"] and not row["consent_no_personal_data"] for row in rows)
    conditions = {c for row in rows for c in row["conditions"]}
    assert {"angle", "crop_no_qr", "blur", "shadow", "low_light", "messaging_compression", "occlusion", "two_papers", "multi_page_pdf"} <= conditions
    assert {row["material"] for row in rows} == {"printed", "probe", "unrelated"}
    for row in rows:
        assert (kit / row["source_pdf"]).read_bytes().startswith(b"%PDF-")
    truth = json.loads((kit / "kit.json").read_text())
    assert truth["printed_seed"] != truth["unseen_seed"] and set(truth["kits"]) == {"quick", "booklet"}
    assert "CHECKLIST" in (kit / "CHECKLIST.md").read_text().upper() and "SYNTHETIC" in (kit / "CHECKLIST.md").read_text()


def test_runner_scores_current_unseen_and_negative_contexts(kit, tmp_path):
    loaded = capture_kit.json.loads((kit / "kit.json").read_text())
    printed = forensics_capture.load_kit(kit)["printed"]["booklet"]
    form = next(f for f in printed.forms if not f.is_reserve)
    rows = []
    for ident, text, material, shows in (
            ("exact", form.instances[3].stem.en, "printed", [{"form_id": form.id, "questions": [4]}]),
            ("lookalike", "Practice task: A bakery sells 93 rolls for RM279. Find the price for 17 rolls.", "unrelated", [])):
        (tmp_path / f"{ident}.txt").write_text(text)
        rows.append({"id": ident, "kit": "booklet", "material": material, "conditions": [], "file": f"{ident}.txt", "source": "simulated", "consent_no_personal_data": True,
                     "shows": shows, "parts": [], "source_pdf": ""})
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps(rows))
    result = forensics_capture.run(kit, tmp_path, manifest, False)
    assert loaded["kits"] and result["real_photo_captures"] == 0 and result["simulated_captures"] == 2
    exact, lookalike = result["cases"]
    assert exact["contexts"]["current"]["attribution"] == "correct" and exact["contexts"]["current"]["granularity"] == "instance"
    assert exact["contexts"]["unseen"]["attribution"] in {"correct", "abstained"} and exact["contexts"]["unseen"]["historical_hit"]
    assert all(r["outcome"] == "correct_abstention" for r in lookalike["contexts"].values())


def test_real_photo_rows_require_consent(kit, tmp_path):
    (tmp_path / "a.txt").write_text("x")
    row = {"id": "r", "kit": "quick", "material": "unrelated", "conditions": [], "file": "a.txt", "source": "real_photo", "consent_no_personal_data": False, "shows": [], "parts": []}
    (tmp_path / "manifest.json").write_text(json.dumps([row]))
    with pytest.raises(SystemExit, match="consent"):
        forensics_capture.run(kit, tmp_path, tmp_path / "manifest.json", False)
