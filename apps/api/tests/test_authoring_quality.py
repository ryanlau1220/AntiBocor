"""The authoring quality metrics and the browser-report path of evals/studio.py. No model runs; rows come from deterministic fake generators."""
from pathlib import Path
import sys

import pytest

EVALS = Path(__file__).resolve().parents[3] / "evals"
sys.path.insert(0, str(EVALS))
import authoring_quality as aq  # noqa: E402
import studio as studio_eval  # noqa: E402
import staged_executor  # noqa: E402
from antibocor.studio import runs  # noqa: E402
from tests.test_guided_studio import INTENT, WORDING  # noqa: E402
from tests.test_staged_studio import finish, send, start  # noqa: E402
from tests.test_studio import fake_model  # noqa: E402


def test_staged_evaluation_requires_an_explicit_isolated_database():
    for database in (None, "antibocor", "production", "antibocor_e2e_18200"):
        with pytest.raises(SystemExit, match="isolated database"):
            staged_executor.require_evaluation_database(database)
    staged_executor.require_evaluation_database("antibocor_eval_screen")


def row(status="validated", seconds=10.0, kind=None, proposals=(True, True), flags=(), checks=(), **extra):
    attempts = [{"kind": k, "proposal": {} if ok else None, "latency_ms": 2000, "failed": []} for k, ok in zip(("intent", "wording", "wording", "wording"), proposals)]
    return {"id": extra.pop("id", "case"), "status": status, "seconds": seconds, "attempts": attempts, "flags": [{"name": f} for f in flags],
            "checks": [{"name": n, "passed": p, "detail": d} for n, p, d in checks], "family": extra.pop("family", None), **({"kind": kind} if kind else {}), **extra}


def test_metrics_are_separate_and_a_template_fallback_is_never_counted_as_model_wording():
    model = aq.quality(row())
    assert model["schema_pass"] and model["gate_pass"] and model["model_gate_pass"] and not model["fallback_used"] and model["semantic_usable"] is None
    template = aq.quality(row(flags=["deterministic_wording"], proposals=(True, True, True)))
    assert template["gate_pass"] and not template["model_gate_pass"] and template["fallback_used"] and template["model_retries"] == 1
    assert not aq.quality(row(proposals=(True, False)))["schema_pass"] and aq.quality(row(proposals=(True, False)))["first_attempt_schema_pass"]
    assert aq.quality(row(status="failed"))["model_gate_pass"] is False and aq.quality(row(seconds=7))["model_seconds"] == 4.0


def test_cases_are_judged_against_what_they_expect():
    declined = row(status="failed", kind="unsupported", checks=[("schema", False, "It supports only these structures: a, b")])
    assert aq.outcome(declined) == "ok"
    assert aq.outcome(row(kind="unsupported")) == "accepted_unsupported"  # a brief outside the registry that still produced a family was bent
    assert aq.outcome(row(status="failed", kind="unsupported", checks=[("schema", False, "bad json")])) == "failed_without_clarification"
    assert aq.outcome(row(kind="stale_generation", stale=True)) == "ok" and aq.outcome(row(kind="stale_inventory")) == "not_rejected_as_stale"
    assert aq.outcome(row()) == "ok" and aq.outcome(row(status="failed")) == "gate_failed"
    assert aq.outcome(row(status="not_run", kind="unsupported")) == "not_run"
    assert aq.outcome(row(status="error", kind="stale_generation")) == "error"


def test_the_summary_reports_rates_targets_and_what_is_pending_review():
    family = {"stem": {"en": "A hall sells tickets. Calculate the number of tickets."}}
    rows = [row(id="a", family=family, checks=[("novelty", True, "")]), row(id="b", status="failed", seconds=60, checks=[("novelty", True, "")]),
            row(id="c", family={"stem": {"en": "A hall sells tickets. Calculate the number of tickets."}}, checks=[("novelty", True, "")], seconds=20),
            row(id="n", status="failed", kind="unsupported", checks=[("schema", False, "supports only these structures")])]
    summary = aq.summarize_quality(rows)
    assert summary["supported_cases"] == 3 and summary["gate_pass"] == {"passed": 2, "total": 3, "rate": 0.667} and summary["median_seconds"] == 20
    assert summary["targets"]["gate_pass_at_least_80_percent"] is False and summary["targets"]["median_seconds_at_most_45"] is True
    assert summary["negative"] == {"n": "ok"} and summary["semantic_usable"].startswith("pending blinded human review")
    assert summary["distinct_stems"]["pairs_at_or_above_70"] == [["a", "c", 100]]  # identical stems are one question, not two


def test_errors_count_against_pass_rate_and_unrun_cases_do_not_fake_latency_targets():
    summary = aq.summarize_quality([row(id="ok"), row(id="error", status="error", seconds=12), row(id="missing", status="not_run", seconds=0, proposals=())])
    assert summary["gate_pass"] == {"passed": 1, "total": 3, "rate": 0.333}
    assert summary["completed_supported_cases"] == 2 and summary["median_seconds"] == 11
    assert summary["targets"]["gate_pass_at_least_80_percent"] is None
    assert summary["targets"]["median_seconds_at_most_45"] is None
    mock = aq.summarize_quality([row(id="fixture", test_fixture=True)])
    assert mock["targets"]["gate_pass_at_least_80_percent"] is None
    assert mock["targets"]["median_seconds_at_most_45"] is None
    expired_timing = aq.summarize_quality([row(id="timed"), row(id="expired", seconds=None)])
    assert expired_timing["median_seconds"] == 10
    assert expired_timing["targets"]["gate_pass_at_least_80_percent"] is True
    assert expired_timing["targets"]["median_seconds_at_most_45"] is None


def test_the_screen_is_balanced_and_never_touches_the_held_out_split():
    import json
    cases = {c["id"]: c for c in json.loads(studio_eval.CASES.read_text())}
    screen = [cases[i] for i in studio_eval.SCREEN]
    assert len(screen) == 8 and {c["split"] for c in screen} == {"dev"}
    assert {(c["objective_id"], c["format"]) for c in screen} == {(o, f) for o in ("algebra.linear", "relations.variation", "consumer.money", "measurement.motion") for f in ("numeric", "multiple_choice")}


def test_a_report_scores_the_drafts_a_browser_client_made(client, monkeypatch):
    fake_model(monkeypatch, iter([]))
    runs.store.clear()
    brief = "Find the price of one sheet."
    finish(client, brief=brief)
    start(client, brief="A different brief that no draft answers.")
    monkeypatch.setattr(studio_eval.httpx, "Client", lambda **kwargs: type("Session", (), {"__enter__": lambda self: client, "__exit__": lambda self, *a: None})())
    cases = [{"id": "c1", "split": "dev", "objective_id": "relations.variation", "format": "numeric", "brief": brief},
             {"id": "c2", "split": "dev", "objective_id": "relations.variation", "format": "numeric", "brief": "Not run in the browser."}]
    rows = studio_eval.rows_from_api(cases, "http://testserver")
    assert [r["status"] for r in rows] == ["validated", "not_run"]
    assert rows[0]["models"] == ["webllm-webgpu:Qwen3-4B-q4f16_1-MLC"] and rows[0]["quality"]["gate_pass"] and rows[0]["quality"]["model_gate_pass"]
    assert rows[0]["attempts"][0]["provenance"] == "client_reported" and rows[0]["examiner_edits"] == 0 and rows[0]["seconds"] >= 0
    runs.store.clear()
