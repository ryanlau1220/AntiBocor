from datetime import datetime, timedelta

import pytest

from antibocor.domain.models import MYT
from antibocor.recovery.options import compare
from tests.test_api import REPLACEMENT, active, analyse
from tests.test_recovery_assumptions import unchanged

NOW = datetime(2026, 12, 1, 8, tzinfo=MYT)
SITTING = NOW + timedelta(hours=100)
IMPACT = {"affected_candidate_count": 900, "related_candidate_count": 400, "related": [{"reserve_ids": ["r1"]}], "excluded_family_ids": ["f1", "f2"]}
RESERVE = {**IMPACT, "status": "reserve_selection_required", "reason": "Choose", "eligible_reserve_ids": ["r2"]}
NO_RESERVE = {**IMPACT, "status": "intervention_required", "reason": "Not enough independent reserves", "eligible_reserve_ids": []}
REPLACED = {**IMPACT, "status": "recompilation_available", "reason": "Preview only"}
SHORT = {**IMPACT, "status": "intervention_required", "reason": "Not enough families", "shortages": [{"objective_id": "o", "needed": 2, "available": 1}]}


@pytest.mark.parametrize(("reserve", "replacement", "sitting", "leads", "expected"), [
    (RESERVE, REPLACED, None, (None, None), None),
    (RESERVE, REPLACED, NOW - timedelta(hours=1), (None, None), "reschedule"),
    (RESERVE, SHORT, NOW, (None, None), None),
    (RESERVE, REPLACED, SITTING, (None, None), "reserve"),
    (RESERVE, REPLACED, SITTING, (100, None), "reserve"),
    (NO_RESERVE, REPLACED, SITTING, (None, 99), "replacement"),
    (RESERVE, REPLACED, SITTING, (101, 50), "replacement"),
    (NO_RESERVE, REPLACED, SITTING, (None, 101), "reschedule"),
    (NO_RESERVE, REPLACED, SITTING, (None, None), None),
    (NO_RESERVE, SHORT, SITTING, (None, 10), None),
])
def test_recommendation_rule(reserve, replacement, sitting, leads, expected):
    result = compare(reserve, replacement, sitting, NOW, *leads)
    assert result["recommendation"] == expected and result["recommendation_reason"]
    assert [o["kind"] for o in result["options"] if o["recommended"]] == ([expected] if expected else [])


def test_options_label_where_each_time_comes_from():
    result = compare(NO_RESERVE, SHORT, SITTING, NOW, None, 48)
    reserve, replacement, reschedule = result["options"]
    assert result["hours_until_sitting"] == 100
    assert [(t["label"], t["source"]) for t in reserve["timings"]] == [("Sitting starts", "recorded"), ("Time until the sitting", "computed"), ("Reserve delivery lead time", "not_entered")]
    assert replacement["timings"][-1] == {"label": "Printing and delivery lead time", "at": None, "hours": 48, "source": "user_entered"}
    assert not reserve["available"] and reserve["disabled_reason"] == NO_RESERVE["reason"]
    assert not reschedule["available"] and "needs a fresh paper" in reschedule["disabled_reason"] and reschedule["shortages"] == SHORT["shortages"]
    assert reschedule["exposure"] == {"candidates_switched": 900, "candidates_delayed": 900, "uncertain_related_candidates": 400, "reserves_with_uncertain_overlap": 1, "excluded_family_count": 2}
    assert replacement["exposure"]["candidates_delayed"] == 0 and reschedule["required_assumptions"] == ["printing_feasible", "delivery_feasible"]
    assert compare(RESERVE, REPLACED, None, NOW, None, None)["options"][0]["timings"][0] == {"label": "Sitting starts", "at": None, "hours": None, "source": "undetermined"}


def family_incident(client):
    client.post("/api/compile", json={}).raise_for_status()
    sgr = active(client, "batch-sgr")
    incident = analyse(client, sgr["instances"][0]["stem"]["en"])
    client.post(f"/api/incidents/{incident['id']}/confirm", json={"scope": "family", "target_id": sgr["instances"][0]["family_id"]}).raise_for_status()
    return incident, sgr


def test_options_compare_without_changing_anything(client, monkeypatch):
    from antibocor.api import incidents
    incident, _ = family_incident(client)
    monkeypatch.setattr(incidents, "now", lambda: NOW)
    before, plans = unchanged(client), client.get("/api/scenario").json()["recovery_plans"]
    url = f"/api/incidents/{incident['id']}/options"
    late = client.post(url, json={"reserve_lead_hours": 700, "replacement_lead_hours": 700}).json()
    assert late["hours_until_sitting"] == 312 and late["recommendation"] == "reschedule"
    assert [o["kind"] for o in late["options"]] == ["reserve", "replacement", "reschedule"] and all(o["available"] for o in late["options"])
    assert client.post(url, json={"reserve_lead_hours": 24}).json()["recommendation"] == "reserve"
    assert client.post(url, json={"replacement_lead_hours": 721}).status_code == 422
    assert unchanged(client) == before and client.get("/api/scenario").json()["recovery_plans"] == plans


def test_reschedule_assigns_a_fresh_paper_at_a_later_sitting(client):
    incident, sgr = family_incident(client)
    url = f"/api/incidents/{incident['id']}/recompile"
    earlier = {"paper_code": "MATH-LATER", "starts_at": "2026-12-13T08:00:00+08:00", "ends_at": "2026-12-13T10:30:00+08:00"}
    assert client.post(url, json={"sitting": earlier}).status_code == 422
    later = {**earlier, "starts_at": "2026-12-21T08:00:00+08:00", "ends_at": "2026-12-21T10:30:00+08:00"}
    plan = client.post(url, json={"sitting": later}).json()
    assert plan["kind"] == "reschedule" and plan["status"] == "recompilation_available" and plan["required_assumptions"] == ["printing_feasible", "delivery_feasible"]
    assert plan["preview"] and active(client, "batch-sgr")["id"] == sgr["id"]
    client.post(f"/api/recovery-plans/{plan['id']}/apply", json=REPLACEMENT).raise_for_status()
    form_id = plan["assignments"][0]["replacement_form_id"]
    scenario = client.get("/api/scenario").json()
    assert active(client, "batch-sgr")["id"] == form_id and scenario["active_sittings"][form_id] == later


def test_options_refuse_a_paper_already_sat(client):
    client.post("/api/compile", json={}).raise_for_status()
    item = active(client, "batch-sbh")["instances"][0]
    incident = analyse(client, item["stem"]["en"], "2026-12-03T10:00")
    client.post(f"/api/incidents/{incident['id']}/confirm", json={"scope": "instance", "target_id": item["id"], "sitting_status": "sat"}).raise_for_status()
    assert client.post(f"/api/incidents/{incident['id']}/options", json={}).status_code == 409
