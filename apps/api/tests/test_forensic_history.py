"""Historical findings are review leads, never implicit current exposure."""
from antibocor.api import state
from antibocor.forensics import extract
from antibocor.forensics.history import MAX_HISTORICAL_FORMS, capture_history, search_history
from antibocor.persistence.db import Session
from tests.test_api import RESERVE
import json


def test_prior_compilation_and_shared_current_content(client):
    old = client.post('/api/compile', json={}).json()
    old_form = next(form for form in old['forms'] if not form['is_reserve'])
    item = old_form['instances'][0]
    # Same blueprint and seed reproduce content under a different immutable form ID.
    new = client.post('/api/compile', json={}).json()
    assert old['id'] != new['id']
    with Session() as session:
        active = state.active_view(session, 'quick')
        history = capture_history(session, 'quick', active)
    result = search_history(extract(item['stem']['en'].encode(), 'text/plain'), active, history)
    match = next(match for match in result['matches'] if match['form_id'] == old_form['id'])
    assert result['complete'] and match['compilation_id'] == old['id']
    assert item['id'] in match['instance_ids']
    assert {'type': 'instance', 'id': item['id']} in match['current_content_matches']
    assert all('scope' not in candidate and 'affected_candidate_count' not in candidate for candidate in result['matches'])


def test_historical_code_does_not_create_current_batch_lead(client):
    old = client.post('/api/compile', json={}).json()
    old_form = next(form for form in old['forms'] if not form['is_reserve'])
    client.post('/api/compile', json={}).raise_for_status()
    with Session() as session:
        active = state.active_view(session, 'quick')
        history = capture_history(session, 'quick', active)
    reading = {**extract(b'Unreadable evidence', 'text/plain'), 'codes': [old_form['id']]}
    result = search_history(reading, active, history)
    match = next(match for match in result['matches'] if match['form_id'] == old_form['id'])
    assert match['code'] and match['batch_id'] == old_form['batch_id']
    assert all(scope['type'] in {'instance', 'family'} for scope in match['current_content_matches'])
    assert 'lead' not in result and 'affected_candidate_count' not in result


def test_history_limit_never_silently_returns_partial_results():
    result = search_history({}, None, {'complete': False, 'status': 'limit_exceeded', 'forms': []})
    assert not result['complete'] and result['searched_forms'] == 0 and result['matches'] == []
    assert str(MAX_HISTORICAL_FORMS) in result['limitations'][-1]


def test_history_capture_flags_an_archive_over_the_limit(client, monkeypatch):
    from antibocor.forensics import history as history_module

    client.post('/api/compile', json={}).raise_for_status()
    client.post('/api/compile', json={}).raise_for_status()
    monkeypatch.setattr(history_module, 'MAX_HISTORICAL_FORMS', 0)
    with Session() as session:
        active = state.active_view(session, 'quick')
        captured = history_module.capture_history(session, 'quick', active)
    assert captured == {'status': 'limit_exceeded', 'complete': False, 'forms': []}


def test_superseded_paper_is_separate_from_current_scope(client):
    initial = client.post('/api/compile', json={}).json()
    form = next(form for form in initial['forms'] if form['batch_id'] == 'batch-prk')
    item = form['instances'][0]
    first = client.post('/api/evidence', files={'file': ('first.txt', b'An incident at the vault', 'text/plain')}).json()
    client.post(f"/api/incidents/{first['id']}/confirm", json={'scope': 'batch', 'target_id': 'batch-prk'}).raise_for_status()
    reserve = next(form for form in initial['forms'] if form['is_reserve'])
    plan = client.post(f"/api/incidents/{first['id']}/plan", json={'reserve_ids': [reserve['id']]}).json()
    client.post(f"/api/recovery-plans/{plan['id']}/apply", json=RESERVE).raise_for_status()
    second = client.post('/api/evidence', files={'file': ('old.txt', item['stem']['en'].encode(), 'text/plain')}).json()
    request = {'threadId': 't', 'runId': 'r', 'state': {}, 'messages': [], 'tools': [], 'context': [], 'forwardedProps': {'incident_id': second['id']}}
    events = [json.loads(line[6:]) for line in client.post('/api/agents/forensics/run', json=request).text.splitlines() if line.startswith('data: ')]
    assert events[-1]['type'] == 'RUN_FINISHED'
    stored = next(incident for incident in client.get('/api/scenario').json()['incidents'] if incident['id'] == second['id'])
    report = stored['report']
    match = next(candidate for candidate in report['historical']['matches'] if candidate['form_id'] == form['id'])
    assert item['id'] in match['instance_ids']
    assert not match['current_content_matches']
    assert report['fusion']['lead'] != {'type': 'batch', 'id': 'batch-prk'}
    assert stored['scope'] is None and stored['impact'] is None
