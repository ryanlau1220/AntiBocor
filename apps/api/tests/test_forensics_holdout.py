"""The holdout must record false leads and run the real text/fusion path."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'evals'))
from forensics_holdout import SEMANTIC_DISABLED, case_set, outcome  # noqa: E402
from antibocor.compiler.fixtures import demo_request  # noqa: E402
from antibocor.compiler.service import compile_exam  # noqa: E402
from antibocor.forensics.pipeline import analyse  # noqa: E402


def test_evaluator_does_not_hide_an_extra_wrong_lead():
    case = {'expected': {'kind': 'instance', 'id': 'wanted'}}
    report = {'fusion': {'lead': {'type': 'instance', 'id': 'wanted'},
                         'other_leads': [{'type': 'instance', 'id': 'wrong'}]}}
    assert outcome(case, report) == 'false_attribution'
    report['fusion']['lead'] = None
    assert outcome(case, report) == 'abstained'


def test_holdout_exact_and_negative_run_the_real_pipeline():
    request = demo_request()
    current = compile_exam(request.model_copy(update={'seed': 17}))
    old = compile_exam(request.model_copy(update={'seed': 211}))
    cases = list(case_set(current, old))
    for name, expected in [('exact-retyped', 'correct'), ('unrelated-1', 'correct_abstention')]:
        case = next(case for case in cases if case['name'] == name)
        events = analyse(case['text'].encode(), 'text/plain', current, semantic=lambda *_: SEMANTIC_DISABLED)
        report = next(event['report'] for event in events if event['type'] == 'result')
        assert outcome(case, report) == expected
