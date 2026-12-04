"""Integrity checks for offline authoring evaluation and a known concealment limitation."""
from argparse import Namespace
import hashlib
import json
from pathlib import Path
import sys
import pytest

EVALS = Path(__file__).resolve().parents[3] / 'evals'
sys.path.insert(0, str(EVALS))
import studio_review  # noqa: E402
import studio as studio_eval  # noqa: E402


def write(path, value):
    path.write_text(json.dumps(value), encoding='utf-8')
    return path


def review_item(review_id='r-1'):
    return {'review_id': review_id, 'format': 'numeric', 'brief': None, 'matches_brief': None, 'target_correct': True, 'meaning_clear': True,
            'bm_en_equivalent': True, 'relevant_to_objective': True, 'mathematically_correct': True,
            'distractors_plausible': None, 'usable_as_written': 'yes', 'notes': ''}


def test_case_selection_rejects_missing_or_ambiguous_cases():
    cases = [{'id': 'dev-1', 'split': 'dev'}, {'id': 'held-1', 'split': 'held_out'}]
    assert studio_eval.select_cases(cases, 'dev', ['dev-1']) == [cases[0]]
    with pytest.raises(ValueError, match='Unknown case IDs'):
        studio_eval.select_cases(cases, 'dev', ['dev-1', 'held-1'])
    with pytest.raises(ValueError, match='No cases selected'):
        studio_eval.select_cases([], 'dev', None)
    with pytest.raises(ValueError, match='unique'):
        studio_eval.select_cases([cases[0], cases[0]], 'dev', None)


def test_evaluation_keeps_step_trace_when_authoring_stops_with_error():
    from antibocor.studio import StudioError

    async def failed_run():
        yield {'type': 'step', 'name': 'retrieve_sources', 'status': 'finished', 'chunks': ['section-1']}
        raise StudioError('model_unavailable', 'The model is unavailable.')

    events, error = studio_eval.drain_with_trace(failed_run())
    assert events == [{'type': 'step', 'name': 'retrieve_sources', 'status': 'finished', 'chunks': ['section-1']}]
    assert error is not None and error.code == 'model_unavailable'


def test_attempt_failures_preserves_staged_freeform_and_unclassified_details():
    from types import SimpleNamespace
    intent = SimpleNamespace(kind='intent', attempt=1, errors=['The requested intent is unsupported.'])
    wording = SimpleNamespace(kind='wording', attempt=2, errors=['Units disagree.', 'Target is ambiguous.'])
    legacy = SimpleNamespace(kind='repair', attempt=2, errors=['Wording differs.'])
    events = [
        {'type': 'step', 'name': 'validate_intent', 'status': 'finished', 'errors': intent.errors, 'failed_checks': ['unsupported_intent']},
        {'type': 'step', 'name': 'validate_wording_1', 'status': 'finished', 'errors': wording.errors, 'failed_checks': ['units']},
        {'type': 'step', 'name': 'validate_attempt_2', 'status': 'finished', 'errors': legacy.errors, 'failed_checks': ['consistency']},
    ]
    assert studio_eval.attempt_failures(intent, events) == [{'check': 'unsupported_intent', 'detail': intent.errors[0]}]
    assert studio_eval.attempt_failures(wording, events) == [{'check': 'units', 'detail': wording.errors[0]}, {'check': 'unclassified', 'detail': wording.errors[1]}]
    assert studio_eval.attempt_failures(legacy, events) == [{'check': 'consistency', 'detail': legacy.errors[0]}]
    assert studio_eval.attempt_failures(legacy, []) == [{'check': 'unclassified', 'detail': legacy.errors[0]}]


def test_summary_counts_model_requests_and_guided_wording_retries():
    def attempt(kind, failed=()):
        return {'kind': kind, 'failed': [{'check': check, 'detail': check} for check in failed]}
    def row(name, status, attempts):
        return {'id': name, 'split': 'dev', 'objective_id': 'o', 'format': 'numeric', 'status': status, 'seconds': 1, 'attempts': attempts}
    rows = [row('guided-first', 'validated', [attempt('intent'), attempt('wording')]),
            row('guided-retry', 'validated', [attempt('intent'), attempt('wording', ['units']), attempt('wording')]),
            row('freeform-retry', 'validated', [attempt('draft', ['target']), attempt('repair')]),
            row('failed', 'failed', [attempt('intent', ['unsupported_intent'])])]
    summary = studio_eval.summarize(rows)
    assert summary['passed'] == 3 and summary['total'] == 4
    assert summary['passes_by_attempt'] == {'1': 0, '2': 2, '3': 1, '4': 0}
    assert summary['repairs'] == 2 and summary['passed_after_repair'] == 2
    assert summary['failures_by_check'] == {'units': 1, 'target': 1, 'unsupported_intent': 1}


def test_real_guided_events_keep_failed_check_names_in_evaluation(clean, monkeypatch):
    from antibocor.compiler.fixtures import OBJECTIVES, demo_families
    from antibocor.studio.service import author
    from antibocor.studio.sources import DEFAULT_SOURCE
    from tests.test_guided_studio import INTENT, WORDING
    from tests.test_studio import fake_model

    bad = {'context_ms': 'Jumlah helaian ialah {p}.', 'context_en': 'The number of sheets is {p}.'}
    fake_model(monkeypatch, iter([INTENT, bad, WORDING]))
    events = studio_eval.drain(author(OBJECTIVES[1], DEFAULT_SOURCE, demo_families(), family_id='ai.variation.001', marks=3))
    case = {'id': 'case', 'split': 'dev', 'objective_id': 'relations.variation', 'format': 'numeric'}
    row = studio_eval.case_row(case, events, 1.0)
    assert row['status'] == 'validated' and len(row['attempts']) == 3
    assert row['attempts'][0]['kind'] == 'intent' and row['attempts'][0]['proposal'] == INTENT
    assert row['attempts'][1]['failed'][0]['check'] == 'language'
    assert 'placeholders' in row['attempts'][1]['failed'][0]['detail']
    assert row['attempts'][2]['failed'] == []
    summary = studio_eval.summarize([row])
    assert summary['passes_by_attempt']['3'] == 1 and summary['passed_after_repair'] == 1


def test_real_guided_abstention_is_recorded_not_counted_as_pass(clean, monkeypatch):
    from antibocor.compiler.fixtures import OBJECTIVES, demo_families
    from antibocor.studio.service import author
    from antibocor.studio.sources import DEFAULT_SOURCE
    from tests.test_guided_studio import INTENT
    from tests.test_studio import fake_model

    fake_model(monkeypatch, iter([{**INTENT, 'pattern': 'unsupported'}]))
    events = studio_eval.drain(author(OBJECTIVES[1], DEFAULT_SOURCE, demo_families(), family_id='ai.variation.001', marks=3,
                                      brief='Find the total for a different quantity.'))
    case = {'id': 'case', 'split': 'dev', 'objective_id': 'relations.variation', 'format': 'numeric'}
    row = studio_eval.case_row(case, events, 1.0)
    assert row['status'] == 'failed' and row['family'] is None
    assert len(row['attempts']) == 1 and row['attempts'][0]['proposal']['pattern'] == 'unsupported'
    assert row['attempts'][0]['failed'][0]['check'] == 'unsupported_intent'
    assert studio_eval.summarize([row])['passed'] == 0


def test_guided_intent_and_wording_retries_preserve_attempt_diagnostics(clean, monkeypatch):
    from antibocor.compiler.fixtures import OBJECTIVES, demo_families
    from antibocor.studio.service import author
    from antibocor.studio.sources import DEFAULT_SOURCE
    from tests.test_guided_studio import INTENT, WORDING
    from tests.test_studio import fake_model

    invalid_intent = {**INTENT, 'item_en': 'quantity'}
    bad_wording = {'context_ms': 'Jumlah helaian ialah {p}.', 'context_en': 'The number of sheets is {p}.'}
    fake_model(monkeypatch, iter([invalid_intent, INTENT, bad_wording, WORDING]))
    events = studio_eval.drain(author(OBJECTIVES[1], DEFAULT_SOURCE, demo_families(), family_id='ai.variation.001', marks=3))
    case = {'id': 'case', 'split': 'dev', 'objective_id': 'relations.variation', 'format': 'numeric'}
    row = studio_eval.case_row(case, events, 1.0)
    assert row['status'] == 'validated'
    assert [a['kind'] for a in row['attempts']] == ['intent', 'intent', 'wording', 'wording']
    assert [a['failed'][0]['check'] if a['failed'] else None for a in row['attempts']] == ['invalid_item', None, 'language', None]
    summary = studio_eval.summarize([row])
    assert summary['passes_by_attempt']['4'] == 1
    assert summary['repairs'] == 2 and summary['passed_after_repair'] == 1
    assert summary['failures_by_check'] == {'invalid_item': 1, 'language': 1}


def merge_input(tmp_path, items, key):
    return Namespace(review=write(tmp_path / 'blind-test.json', {'reviewer': 'examiner', 'items': items}),
                     key=write(tmp_path / 'key-test.json', key))


def test_review_export_never_overwrites_the_blind_file(tmp_path):
    with pytest.raises(SystemExit, match='must start with blind-'):
        studio_review.export(Namespace(results=[], output=tmp_path / 'review.json'))
    with pytest.raises(SystemExit, match='No gate-passing drafts'):
        studio_review.export(Namespace(results=[], output=tmp_path / 'blind-empty.json'))
    assert not (tmp_path / 'review.json').exists()
    assert not (tmp_path / 'blind-empty.json').exists()


def test_review_merge_requires_all_unique_items_and_real_boolean_answers(tmp_path):
    origin = {'model': 'model-a', 'results_file': 'results.json'}
    with pytest.raises(SystemExit, match='match every key entry exactly once'):
        studio_review.merge(merge_input(tmp_path, [review_item()], {'r-1': origin, 'r-2': origin}))
    with pytest.raises(SystemExit, match='match every key entry exactly once'):
        studio_review.merge(merge_input(tmp_path, [review_item(), review_item()], {'r-1': origin}))
    with pytest.raises(SystemExit, match='incomplete or invalid'):
        studio_review.merge(merge_input(tmp_path, [{**review_item(), 'target_correct': 'false'}], {'r-1': origin}))
    with pytest.raises(SystemExit, match='incomplete or invalid'):
        studio_review.merge(merge_input(tmp_path, [{**review_item(), 'format': 'multiple_choice', 'distractors_plausible': 'true'}], {'r-1': origin}))
    with pytest.raises(SystemExit, match='incomplete or invalid'):
        studio_review.merge(merge_input(tmp_path, [{**review_item(), 'brief': 'Find the price', 'matches_brief': None}], {'r-1': origin}))
    with pytest.raises(SystemExit, match='one results file per model'):
        studio_review.merge(merge_input(tmp_path, [review_item(), review_item('r-2')], {'r-1': origin, 'r-2': {**origin, 'results_file': 'other.json'}}))
    with pytest.raises(SystemExit, match='content changed'):
        studio_review.merge(merge_input(tmp_path, [{**review_item(), 'sample': 'modified'}], {'r-1': {**origin, 'content_sha256': studio_review.item_digest(review_item())}}))


def test_review_merge_reports_validated_and_examiner_reviewed_separately(tmp_path, monkeypatch):
    monkeypatch.setattr(studio_review, 'ROOT', tmp_path)
    result = {'model': 'model-a', 'model_digest': 'sha256:test', 'commit': 'test', 'rows': [
        {'id': 'c1', 'split': 'dev', 'objective_id': 'a', 'format': 'numeric', 'status': 'validated'},
        {'id': 'c2', 'split': 'held_out', 'objective_id': 'a', 'format': 'numeric', 'status': 'failed'},
    ]}
    path = write(tmp_path / 'results.json', result)
    origin = {'model': 'model-a', 'results_file': 'results.json', 'results_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
              'case': 'c1', 'split': 'dev', 'content_sha256': studio_review.item_digest(review_item())}
    args = merge_input(tmp_path, [review_item()], {'r-1': origin})
    studio_review.merge(args)
    report = json.loads((tmp_path / 'summary-test.json').read_text())
    assert report['summary']['model-a']['all'] == {'cases': 2, 'gate_passed': 1, 'reviewed': 1, 'usable_yes': 1, 'usable_minor_edit': 0, 'usable_no': 0}


def test_export_and_merge_preserve_reviewed_question(tmp_path, monkeypatch):
    from antibocor.compiler.fixtures import demo_families
    monkeypatch.setattr(studio_review, 'ROOT', tmp_path)
    family = next(f for f in demo_families() if f.kind == 'numeric')
    result = {'model': 'local-model', 'model_digest': 'sha256:weights', 'commit': 'test', 'rows': [
        {'id': 'c1', 'split': 'held_out', 'objective_id': family.objective_id, 'format': 'numeric', 'brief': 'Find the price per item.', 'status': 'validated', 'family': family.model_dump(mode='json')},
    ]}
    result_path = write(tmp_path / 'result.json', result)
    review_path = tmp_path / 'blind-real.json'
    studio_review.export(Namespace(results=[result_path], output=review_path))
    review = json.loads(review_path.read_text())
    key_path = tmp_path / 'key-real.json'
    key = json.loads(key_path.read_text())
    item = review['items'][0]
    assert item['samples'] and item['brief'] == 'Find the price per item.' and studio_review.item_digest(item) == key[item['review_id']]['content_sha256']
    review['reviewer'] = 'examiner'
    for q in ('target_correct', 'meaning_clear', 'bm_en_equivalent', 'relevant_to_objective', 'mathematically_correct'):
        item[q] = True
    item['usable_as_written'] = 'minor_edit'
    item['matches_brief'] = False
    item['notes'] = 'Check wording.'
    write(review_path, review)
    studio_review.merge(Namespace(review=review_path, key=key_path))
    summary = json.loads((tmp_path / 'summary-real.json').read_text())
    assert summary['summary']['local-model']['all']['usable_minor_edit'] == 1
    assert summary['criteria_true']['matches_brief']['local-model'] == 0 and summary['criteria_reviewed']['matches_brief']['local-model'] == 1
    item['samples'][0]['answer'] = '999999'
    write(review_path, review)
    with pytest.raises(SystemExit, match='content changed'):
        studio_review.merge(Namespace(review=review_path, key=key_path))
    # A new export locks both the rendered item and the underlying evaluation report.
    studio_review.export(Namespace(results=[result_path], output=review_path))
    review = json.loads(review_path.read_text())
    review['reviewer'] = 'examiner'
    for q in ('target_correct', 'meaning_clear', 'bm_en_equivalent', 'relevant_to_objective', 'mathematically_correct'):
        review['items'][0][q] = True
    review['items'][0]['usable_as_written'] = 'yes'
    review['items'][0]['matches_brief'] = True
    write(review_path, review)
    result['rows'][0]['status'] = 'failed'
    write(result_path, result)
    with pytest.raises(SystemExit, match='Evaluation results changed'):
        studio_review.merge(Namespace(review=review_path, key=key_path))


def test_concealment_does_not_treat_an_unshown_derived_value_as_a_leak():
    from antibocor.compiler.service import generate_instances
    from antibocor.domain.models import parse_family
    from antibocor.studio.gates import _concealment
    from tests.test_studio import GOOD, assessed

    family, _, _ = assessed(GOOD)
    data = family.model_dump(mode='json')
    data['derived'].append({'name': 'hidden_copy', 'expression': family.unknown})
    data['quantities'].append({'name': 'hidden_copy', 'role': 'intermediate', 'unit': family.target.unit,
                               'label': {'ms': 'nilai dalaman', 'en': 'internal value'}})
    with_hidden = parse_family(data)
    assert 'hidden_copy' not in with_hidden.shown_names()
    samples = generate_instances(with_hidden, seed=0, limit=3)
    assert len(samples) == 3
    assert all(item.values['hidden_copy'] == int(item.answer) for item in samples)
    assert all(int(item.answer) not in {item.values[name] for name in with_hidden.shown_names()} for item in samples)
    assert _concealment(with_hidden, samples).passed
