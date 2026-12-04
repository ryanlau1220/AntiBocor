"""Recovery across the 20-question booklet scenario with an additional approved (browser-authored-like) family.

The extra family is stored directly as an approved ``ai.`` family: the recovery logic only sees approved inventory, not
how the draft was authored. Every candidate count is checked against the deployment dependency trace.
"""
from datetime import datetime, timedelta, timezone

from antibocor.compiler.fixtures import demo_families
from antibocor.persistence import repository
from antibocor.persistence.db import Session
from tests.test_api import REPLACEMENT, RESERVE
from tests.test_scenarios import activate, create

RESERVE_SITE = "store-district-reserve"
RESIT = {"paper_code": "MATH-RESIT", "starts_at": "2099-01-05T08:00:00+08:00", "ends_at": "2099-01-05T10:30:00+08:00"}


def booklet(client):
    """A compiled booklet scenario whose inventory also holds an approved family authored outside the demo set."""
    summary = create(client, "booklet", "Booklet recovery")
    activate(client, summary["id"])
    base = next(f for f in demo_families() if f.family_id == "demo.money.002")
    authored = base.model_copy(update={"family_id": "ai.browser.001", "stem": base.stem.model_copy(update={
        "ms": "Sebuah kedai dobi mengenakan RM{p} bagi setiap beg. Kos ditambah cukai perkhidmatan {r}%. Hitung jumlah bayaran.",
        "en": "A laundry charges RM{p} per bag, plus a {r}% service tax. Calculate the total payment."})})
    with Session() as session:
        repository.add_family(session, summary["id"], authored)
        session.commit()
    families = client.get("/api/scenario").json()["families"]
    assert len(families) == 61 and any(f["family_id"] == "ai.browser.001" for f in families)
    compilation = client.post("/api/compile", json={"mode": "isolated"}).json()
    assert compilation["solver_status"] in {"OPTIMAL", "FEASIBLE"}
    return compilation


def scenario(client):
    return client.get("/api/scenario").json()


def batches(client):
    return {b["batch_id"]: b for b in scenario(client)["active_deployments"]["batches"]}


def active_form(client, batch_id):
    forms = {f["id"]: f for f in scenario(client)["active"]["forms"]}
    return forms[batches(client)[batch_id]["active_form_id"]]


def trace(client, *, instance=None, family=None, site=None):
    """Candidates reached according to the deployment trace: batches whose active paper carries the content or sits at the site."""
    view = scenario(client)
    forms = {f["id"]: f for f in view["active"]["forms"]}
    total = 0
    for batch in view["active_deployments"]["batches"]:
        form = forms[batch["active_form_id"]]
        if (instance and any(i["id"] == instance for i in form["instances"])) or (family and any(i["family_id"] == family for i in form["instances"])) \
                or (site and batch["active_form_storage_site_id"] == site):
            total += batch["candidate_count"]
    return total


def leak(client, scope, target, sitting_status="not_yet_sat"):
    incident = client.post("/api/evidence", files={"file": ("leak.txt", b"synthetic report of a leaked booklet question", "text/plain")}).json()
    body = {"scope": scope, "target_id": target, "sitting_status": sitting_status}
    preview = client.post(f"/api/incidents/{incident['id']}/impact-preview", json=body)
    assert preview.status_code == 200, preview.text
    confirmed = client.post(f"/api/incidents/{incident['id']}/confirm", json=body)
    assert confirmed.status_code == 200, confirmed.text
    return incident["id"], preview.json()


def reserve_ids(client):
    return [r["form_id"] for r in scenario(client)["active_deployments"]["reserves"]]


def test_second_leak_after_reserve_activation_and_multiple_batches(client):
    compilation = booklet(client)
    started = datetime.now(timezone.utc) - timedelta(seconds=5)
    assert {b["batch_id"] for b in scenario(client)["active_deployments"]["batches"]} == {"batch-north-wing", "batch-south-wing"}
    north, south = active_form(client, "batch-north-wing"), active_form(client, "batch-south-wing")
    assert north["id"] != south["id"] and len(north["instances"]) == 20

    # First leak: one question of the north paper. The trace says exactly the batches carrying that instance.
    leaked = north["instances"][2]
    first, preview = leak(client, "instance", leaked["id"])
    assert preview["affected_candidate_count"] == trace(client, instance=leaked["id"]) == 205 and preview["total_candidate_count"] == 420
    reserve = reserve_ids(client)
    assert len(reserve) == 1
    plan = client.post(f"/api/incidents/{first}/plan", json={"reserve_ids": reserve}).json()
    assert plan["status"] == "reserve_available" and plan["affected_candidate_count"] == 205
    [change] = plan["preview"]
    assert change["before_form_id"] == north["id"] and change["after_form_id"] == reserve[0]
    assert any(q["exposed"] and q["change"] == "replaced" and q["before_instance_id"] == leaked["id"] for q in change["questions"])
    assert client.post(f"/api/recovery-plans/{plan['id']}/apply", json=RESERVE).json()["applied"]
    assert batches(client)["batch-north-wing"]["active_form_source"] == "reserve" and batches(client)["batch-south-wing"]["active_form_id"] == south["id"]
    [move] = [h for h in batches(client)["batch-north-wing"]["history"] if h["to"] == reserve[0]]
    assert move["from"] == north["id"] and started <= datetime.fromisoformat(move["at"]) <= datetime.now(timezone.utc) + timedelta(seconds=5)

    # Second leak after the reserve is in use: a question now printed on the activated reserve.
    live = active_form(client, "batch-north-wing")
    second_item = live["instances"][5]
    second, preview = leak(client, "instance", second_item["id"])
    assert preview["affected_candidate_count"] == trace(client, instance=second_item["id"]) == 205
    exposure = client.get("/api/recovery/exposure").json()
    assert {i["incident_id"] for i in exposure["incidents"]} == {first, second}
    assert {leaked["id"], second_item["id"]} <= set(exposure["instance_ids"])
    assert exposure["affected_batch_ids"] == ["batch-north-wing"] and exposure["affected_candidate_count"] == 205
    assert exposure["allocated_reserve_ids"] == reserve
    # The only reserve is used, so a second reserve plan cannot be made available.
    again = client.post(f"/api/incidents/{second}/plan", json={}).json()
    assert again["status"] != "reserve_available" and not again["eligible_reserve_ids"]
    replacement = client.post(f"/api/incidents/{second}/recompile").json()
    assert replacement["status"] == "recompilation_available"
    [after] = replacement["preview"]
    assert after["before_form_id"] == reserve[0]
    exposed_before = {q["before_instance_id"] for q in after["questions"] if q["exposed"]}
    assert second_item["id"] in exposed_before and all(q["change"] != "retained" for q in after["questions"] if q["exposed"])
    kept = [q for q in after["questions"] if q["change"] == "retained"]
    assert kept and all(q["before_instance_id"] == q["after_instance_id"] and not q["exposed"] for q in kept)
    exposed_ids = set(exposure["instance_ids"]) | exposed_before
    assert not exposed_ids & {q["after_instance_id"] for q in after["questions"]}
    duplicate = client.post(f"/api/incidents/{second}/recompile").json()
    assert client.post(f"/api/recovery-plans/{replacement['id']}/apply", json=REPLACEMENT).json()["applied"]
    assert client.post(f"/api/recovery-plans/{duplicate['id']}/apply", json=REPLACEMENT).status_code in {409}
    assert batches(client)["batch-north-wing"]["active_form_source"] == "replacement"
    history = batches(client)["batch-north-wing"]["history"]
    assert [h["from"] for h in history][-2:] == [north["id"], reserve[0]] and len(history) >= 2
    assert datetime.fromisoformat(history[-1]["at"]) >= datetime.fromisoformat(history[-2]["at"])

    # Both batches in one incident: the whole school strongroom.
    third, preview = leak(client, "storage_site", "vault-school")
    assert preview["affected_candidate_count"] == trace(client, site="vault-school") == 420
    assert set(preview["affected_batch_ids"]) == {"batch-north-wing", "batch-south-wing"}
    blocked = client.post(f"/api/incidents/{third}/plan", json={}).json()
    assert blocked["status"] != "reserve_available"
    wide = client.post(f"/api/incidents/{third}/recompile").json()
    assert wide["status"] in {"recompilation_available", "intervention_required"}
    if wide["status"] == "recompilation_available":
        assert {a["batch_id"] for a in wide["assignments"]} == {"batch-north-wing", "batch-south-wing"}
        assert wide["affected_candidate_count"] == 420
    cumulative = client.get("/api/recovery/exposure").json()
    assert cumulative["affected_candidate_count"] == 420 and set(cumulative["affected_batch_ids"]) == {"batch-north-wing", "batch-south-wing"}
    # Applying an already applied plan again returns it unchanged and does not move any paper.
    stale = client.post(f"/api/recovery-plans/{replacement['id']}/apply", json=REPLACEMENT).json()
    assert stale["applied"]
    report = client.get(f"/api/incidents/{second}/report")
    assert report.status_code == 200 and reserve[0] in report.text and "Deployment changes" in report.text


def test_reserve_store_breach_makes_the_reserve_unavailable_and_stale_plans_are_rejected(client):
    booklet(client)
    north, south = active_form(client, "batch-north-wing"), active_form(client, "batch-south-wing")
    reserve = reserve_ids(client)
    # A plan is made first, then the independently protected reserve is itself exposed.
    early, _ = leak(client, "instance", south["instances"][1]["id"])
    early_plan = client.post(f"/api/incidents/{early}/plan", json={"reserve_ids": reserve}).json()
    assert early_plan["status"] == "reserve_available"
    breach, preview = leak(client, "storage_site", RESERVE_SITE)
    assert preview["affected_candidate_count"] == 0 and set(preview["compromised_reserve_ids"]) == set(reserve)
    unavailable = client.post(f"/api/incidents/{early}/plan", json={"reserve_ids": reserve}).json()
    assert unavailable["status"] != "reserve_available"
    assert client.get("/api/recovery/exposure").json()["compromised_reserve_ids"] == reserve
    # The earlier plan was saved before the breach: applying it must not activate a compromised reserve.
    response = client.post(f"/api/recovery-plans/{early_plan['id']}/apply", json=RESERVE)
    assert response.status_code == 409
    assert batches(client)["batch-south-wing"]["active_form_id"] == south["id"] and batches(client)["batch-north-wing"]["active_form_id"] == north["id"]


def test_whole_paper_breach_after_the_sitting_returns_a_shortage_and_applies_nothing(client):
    booklet(client)
    south = active_form(client, "batch-south-wing")
    # Every family is allocated (north, south and the reserve), so exposing a whole paper cannot be replaced from inventory.
    wide, preview = leak(client, "batch", "batch-south-wing", "sat")
    assert preview["affected_candidate_count"] == trace(client, instance=south["instances"][0]["id"]) == 215
    short = client.post(f"/api/incidents/{wide}/recompile", json={"sitting": RESIT}).json()
    assert short["kind"] == "resit" and short["status"] == "intervention_required" and short["shortages"] and not short["assignments"]
    assert all(s["available"] < s["needed"] for s in short["shortages"])
    assert client.post(f"/api/recovery-plans/{short['id']}/apply", json=REPLACEMENT).status_code == 409
    assert batches(client)["batch-south-wing"]["active_form_id"] == south["id"]


def test_resit_for_one_exposed_question_replaces_only_what_is_needed(client):
    booklet(client)
    north = active_form(client, "batch-north-wing")
    single, preview = leak(client, "instance", north["instances"][3]["id"], "sat")
    assert preview["affected_candidate_count"] == trace(client, instance=north["instances"][3]["id"]) == 205
    plan = client.post(f"/api/incidents/{single}/plan", json={}).json()
    assert plan["status"] == "resit_scope" and plan["affected_candidate_count"] == 205 and not plan["assignments"]
    assert client.post(f"/api/incidents/{single}/options", json={}).status_code == 409
    assert client.post(f"/api/incidents/{single}/recompile").status_code == 422
    resit = client.post(f"/api/incidents/{single}/recompile", json={"sitting": RESIT}).json()
    assert resit["kind"] == "resit" and resit["status"] == "recompilation_available"
    assert resit["replacement_compilation"]["blueprint"]["sitting"]["paper_code"] == "MATH-RESIT"
    [change] = resit["preview"]
    assert sum(q["change"] != "retained" for q in change["questions"]) >= 1 and sum(q["change"] == "retained" for q in change["questions"]) >= 1
    assert client.post(f"/api/recovery-plans/{resit['id']}/apply", json=REPLACEMENT).json()["applied"]
    assert batches(client)["batch-north-wing"]["active_form_source"] == "replacement"
    assert batches(client)["batch-north-wing"]["sitting"]["paper_code"] == "MATH-RESIT"
    assert batches(client)["batch-south-wing"]["sitting"]["paper_code"] == "MATH-BOOKLET-1"
