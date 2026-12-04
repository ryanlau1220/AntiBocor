"""Simulations use recovery impact without changing live incident or deployment state."""
from copy import deepcopy


def state(client):
    return deepcopy(client.get('/api/scenario').json())


def test_site_simulation_and_enumeration_are_read_only(client):
    client.post('/api/compile', json={}).raise_for_status()
    before = state(client)
    result = client.post('/api/resilience/simulate', json={'scopes': [{'type': 'storage_site', 'id': 'vault-sgr-02'}], 'check_replacement': True})
    assert result.status_code == 200, result.text
    body = result.json()
    assert body['current']['affected_candidate_count'] == 1640
    assert body['current']['outside_recorded_exposure'] == 1920
    assert body['current']['required_reserves'] == 1
    assert body['current']['reserve_capacity_sufficient']
    assert body['replacement']['status'] == 'recompilation_available'
    assert body['shared_baseline'] is None and body['shared_baseline_reason']
    sites = client.get('/api/resilience/sites').json()
    assert sites['complete'] and sites['sites'][0]['impact']['affected_candidate_count'] == 1640
    assert state(client) == before


def test_combined_sites_and_shared_baseline(client):
    client.post('/api/compile', json={'mode': 'shared'}).raise_for_status()
    client.post('/api/compile', json={'mode': 'isolated'}).raise_for_status()
    before = state(client)
    payload = {'scopes': [{'type': 'storage_site', 'id': 'vault-sgr-02'}, {'type': 'storage_site', 'id': 'vault-prk-01'}]}
    response = client.post('/api/resilience/simulate', json=payload)
    assert response.status_code == 200, response.text
    data = response.json()
    assert data['current']['affected_candidate_count'] == 2800
    assert data['shared_baseline']['affected_candidate_count'] == 3560
    assert data['current']['required_reserves'] == 2
    assert state(client) == before


def test_invalid_scope_rejected_instead_of_partial_count(client):
    assert client.get('/api/resilience/sites').status_code == 409
    client.post('/api/compile', json={}).raise_for_status()
    response = client.post('/api/resilience/simulate', json={'scopes': [{'type': 'batch', 'id': 'batch-sgr'}, {'type': 'batch', 'id': 'missing'}]})
    assert response.status_code == 422 and 'missing' in response.text
    assert client.post('/api/resilience/simulate', json={'scopes': [{'type': 'batch', 'id': 'batch-sgr'}] * 2}).status_code == 422


def test_site_limit_is_explicit_and_never_returns_a_partial_ranking(client, monkeypatch):
    from antibocor.api import resilience
    client.post('/api/compile', json={}).raise_for_status()
    monkeypatch.setattr(resilience, 'MAX_SITE_ANALYSIS', 1)
    result = client.get('/api/resilience/sites').json()
    assert not result['complete'] and result['site_limit'] == 1 and result['sites'] == []


def test_reserve_site_compromise_never_recommends_the_same_reserve_store(client):
    client.post('/api/compile', json={}).raise_for_status()
    scenario = state(client)
    reserve_site = next(site['id'] for site in scenario['network']['storage_sites'] if site['kind'] == 'reserve_store')
    result = client.post('/api/resilience/simulate', json={'scopes': [{'type': 'storage_site', 'id': 'vault-sgr-02'}, {'type': 'storage_site', 'id': reserve_site}]}).json()
    assert result['current']['required_reserves'] == 1
    assert not result['current']['eligible_reserve_ids'] and not result['current']['reserve_capacity_sufficient']
    assert result['current']['compromised_reserve_ids']


def test_policy_comparison_solves_without_changing_scenario(client):
    before = state(client)
    policies = [
        {'mode': 'isolated', 'reserve_count': 2, 'max_shared_families': 0, 'max_shared_instances': 0},
        {'mode': 'shared', 'reserve_count': 2, 'max_shared_families': 0, 'max_shared_instances': 0},
        {'mode': 'isolated', 'reserve_count': 10, 'max_shared_families': 0, 'max_shared_instances': 0},
    ]
    response = client.post('/api/resilience/compare-policies', json={'policies': policies, 'deterministic_time_limit': 2})
    assert response.status_code == 200, response.text
    isolated, shared, impossible = response.json()['results']
    assert isolated['status'] == shared['status'] == 'feasible'
    assert isolated['worst_site_candidates'] == 1640 and shared['worst_site_candidates'] == 3560
    assert isolated['worst_sites'][0]['reserve_capacity_sufficient']
    assert impossible['status'] == 'infeasible' and impossible['shortages']
    assert response.json()['solver_wall_limit_seconds'] == 60
    assert state(client) == before
    assert client.post('/api/resilience/compare-policies', json={'policies': policies * 2}).status_code == 422
    assert client.post('/api/resilience/compare-policies', json={'policies': [policies[0]], 'deterministic_time_limit': 2.1}).status_code == 422


def test_policy_timeout_is_unknown_not_infeasible(client, monkeypatch):
    from antibocor.compiler import service

    def stopped(_request):
        raise service.CompilationError('solver_unknown', 'No solution within the limit.')

    monkeypatch.setattr(service, 'compile_exam', stopped)
    policy = {'mode': 'isolated', 'reserve_count': 2, 'max_shared_families': 0, 'max_shared_instances': 0}
    result = client.post('/api/resilience/compare-policies', json={'policies': [policy]}).json()['results'][0]
    assert result['status'] == 'unknown' and result['compiler_code'] == 'solver_unknown'
    assert result['worst_site_candidates'] is None and result['worst_sites'] == []
