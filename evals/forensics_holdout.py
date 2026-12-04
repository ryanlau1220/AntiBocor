"""Fixed forensic holdout on previously unmeasured compilation seeds.

Run from the repo root: apps/api/.venv/bin/python evals/forensics_holdout.py

Text cases use the actual extraction and fusion pipeline. One explicitly
labelled structured case injects a conflicting decoded code after extraction;
it tests fusion, not camera decoding. Both candidate and historical papers are
synthetic and drawn from the demo family inventory. No thresholds are tuned
from these results; reported case outcomes are observations, not test gates or
real-world accuracy estimates. The semantic channel is disabled, explicitly.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import re
from pathlib import Path
import sys
import time

from output_paths import new_output

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "api"))
from antibocor.compiler.fixtures import demo_families, demo_request  # noqa: E402
from antibocor.compiler.booklet import booklet_families  # noqa: E402
from antibocor.compiler.service import compile_exam, generate_instances  # noqa: E402
from antibocor.forensics import extract  # noqa: E402
from antibocor.forensics.pipeline import analyse, fuse_report  # noqa: E402

SEEDS = (17, 73, 211)  # fixed before recording outcomes; 211 is the archived source
SEMANTIC_DISABLED = {"status": "skipped", "reason": "Holdout intentionally runs without the semantic model.", "candidates": []}
NEGATIVES = (
    "Esok kelas tambahan bermula pukul 7.30. Sila bawa buku latihan dan alat tulis.",
    "Practice task: A bakery sells 93 rolls for RM279. Find the price for 17 rolls.",
    "A notice about a delayed examination: no question or answer is included.",
    "Selesaikan persamaan berikut dan tunjukkan semua langkah pengiraan anda.",
)


def setup():
    request = demo_request()
    compilations = [compile_exam(request.model_copy(update={"seed": seed})) for seed in SEEDS]
    return compilations[0:2], compilations[2]


def case_set(compilation, archived):
    """Construct truth before running the matcher; do not inspect matcher outputs here."""
    active = [form for form in compilation.forms if not form.is_reserve]
    instances = {item.id for form in compilation.forms for item in form.instances}
    families = {item.family_id for form in compilation.forms for item in form.instances}
    first = next((form, item) for form in active for item in form.instances if item.math is None)
    second = next((form, item) for form in active if form.id != first[0].id for item in form.instances if item.math is None)
    form, item = first
    other_form, other_item = second
    yield {"name": "exact-retyped", "category": "current_instance", "text": item.stem.en,
           "expected": {"kind": "instance", "id": item.id}}
    yield {"name": "two-questions", "category": "multiple_papers", "text": f"{item.stem.en}\n{other_item.stem.en}",
           "expected": {"kind": "multi", "ids": [item.id, other_item.id]}}
    family = next(f for f in demo_families() if f.family_id == item.family_id)
    alternatives = [candidate for candidate in generate_instances(family, seed=419, limit=200) if candidate.id not in instances]
    if not alternatives:
        raise RuntimeError(f"No independent instance for {family.family_id}")
    yield {"name": "same-family-new-instance", "category": "changed_instance", "text": alternatives[0].stem.en,
           "expected": {"kind": "family", "id": family.family_id}}
    hidden = re.sub(r'\d+(?:\.\d+)?', '[covered]', item.stem.en)
    yield {"name": "covered-values", "category": "ambiguous_values", "text": hidden,
           "expected": {"kind": "family", "id": family.family_id}}
    practice_family = next(f for f in booklet_families() if f.objective_id == item.objective_id and f.family_id not in families and not f.show_relation)
    practice = generate_instances(practice_family, seed=149, limit=1)[0]
    yield {"name": "unseen-practice-family", "category": "independent_practice", "text": practice.stem.en,
           "expected": {"kind": "abstain"}}
    for number, text in enumerate(NEGATIVES, 1):
        yield {"name": f"unrelated-{number}", "category": "negative", "text": text, "expected": {"kind": "abstain"}}
    old_form, old_item = next((old_form, old_item) for old_form in archived.forms for old_item in old_form.instances
                              if old_item.family_id not in families and old_item.math is None)
    yield {"name": "historic-only", "category": "historical", "text": old_item.stem.en,
           "expected": {"kind": "historical", "id": old_form.id}}
    yield {"name": "code-text-conflict", "category": "conflicting_code", "text": item.stem.en,
           "injected_code": other_form.id, "expected": {"kind": "conflict"}}


def outcome(case, report):
    """Judge lead specificity and historical separation, never a semantic quality verdict."""
    expected, fused = case["expected"], report["fusion"]
    leads = ([fused["lead"], *fused["other_leads"]] if fused["lead"] else [])
    found = {(lead['type'], lead['id']) for lead in leads}
    kind = expected['kind']
    if kind == 'historical':
        matches = report['historical']['matches']
        historical = any(match['form_id'] == expected['id'] for match in matches)
        return ('false_current_attribution' if leads else 'correct' if historical else 'missed_history')
    if kind == 'conflict':
        return 'correct' if not leads and fused['contradictions'] else 'false_attribution' if leads else 'abstained'
    if kind == 'abstain':
        return 'correct_abstention' if not leads else 'false_attribution'
    if not leads:
        return 'abstained'
    if kind == 'multi':
        correct = {ident for typ, ident in found if typ == 'instance'} & set(expected['ids'])
        if any(typ != 'instance' or ident not in expected['ids'] for typ, ident in found):
            return 'false_attribution'
        return 'correct' if correct == set(expected['ids']) else 'partial'
    if (kind, expected['id']) in found:
        return 'correct' if len(found) == 1 else 'false_attribution'
    return 'false_attribution'


def run():
    compilations, archived = setup()
    history = {"status": "ready", "complete": True, "forms": [(archived, form) for form in archived.forms]}
    cases = []
    for compilation in compilations:
        for case in case_set(compilation, archived):
            start = time.monotonic()
            if 'injected_code' in case:
                reading = extract(case['text'].encode(), 'text/plain')
                reading['codes'] = [case['injected_code']]
                events = fuse_report(reading, compilation, semantic=lambda *_: SEMANTIC_DISABLED, history=history)
            else:
                events = analyse(case['text'].encode(), 'text/plain', compilation, semantic=lambda *_: SEMANTIC_DISABLED, history=history)
            report = next(event['report'] for event in events if event['type'] == 'result')
            result = report['fusion']
            cases.append({'name': case['name'], 'category': case['category'], 'seed': compilation.seed, 'compilation_id': compilation.id,
                          'evidence': case['text'], 'mode': 'injected_decoded_code' if 'injected_code' in case else 'text_pipeline',
                          'expected': case['expected'], 'injected_code': case.get('injected_code'), 'outcome': outcome(case, report),
                          'lead': result['lead'], 'other_leads': result['other_leads'], 'abstention_reason': result['abstention_reason'],
                          'contradictions': result['contradictions'], 'historical_matches': report['historical']['matches'],
                          'seconds': round(time.monotonic() - start, 3)})
    categories = sorted({case['category'] for case in cases})
    return {'description': __doc__, 'seeds': list(SEEDS), 'semantic_channel': 'disabled', 'cases': cases,
            'summary': {category: dict(Counter(case['outcome'] for case in cases if case['category'] == category)) for category in categories},
            'limitations': ['Synthetic text is mostly drawn from the demo family inventory, with one separate booklet-family negative; unseen seeds do not make independent real questions.',
                            'No real photos, OCR noise or semantic model; the conflicting-code case injects a decoded code.',
                            'Case-specific results are diagnostic and are not population accuracy estimates.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    result = run()
    output = args.output or new_output('forensics-holdout')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({'summary': result['summary'], 'cases': len(result['cases']), 'output': str(output)}, indent=2))


if __name__ == '__main__':
    main()
