"""Offline development regression on supplied XPS tasks; no study writes.

Reference envelopes were derived from these task families, so the result is not
held-out accuracy. Experimental fits are reported without a fictitious true
chemical-state fraction. Evaluation labels are read only by this offline entry.
"""
import argparse
import json
import time
from pathlib import Path

from .xps_fitting import fit_region, parse_spectrum

ROOT = Path(__file__).resolve().parents[1]/'datasets/xps'


def evaluate():
    rows = []
    for entry in json.loads((ROOT/'catalog.json').read_text(encoding='utf-8'))['cases']:
        case_dir = ROOT/'cases'/entry['id']
        case = json.loads((case_dir/'case.json').read_text(encoding='utf-8'))
        primary = 'o1s' if entry['id'] == 'wzr-1-sno2-interface' else case['primary_region']
        region = next(r for r in case['regions'] if r['key'] == primary)
        spectra = {role: parse_spectrum((case_dir/desc['file']).read_bytes()) for role, desc in region['spectra'].items()}
        start = time.perf_counter()
        result = fit_region(region, spectra, {})
        best = result['candidates'][0]
        row = {'case_id': entry['id'], 'split_group': entry['split_group'], 'source_kind': entry['source_kind'],
            'region': primary, 'evaluated_models': result['evaluated_models'],
            'seconds': round(time.perf_counter()-start, 3), 'identifiable': result['identifiable'],
            'chosen_model': {k: best[k] for k in ['background', 'shape', 'component_counts']},
            'fits': {role: {'metrics': fit['metrics'], 'groups': fit['groups'], 'warnings': fit['warnings']} for role, fit in best['fits'].items()},
            'comparisons': result['comparisons'], 'warnings': result['warnings']}
        if entry['source_kind'] == 'simulated':
            truth = json.loads((ROOT/'evaluation'/entry['id']/'truth.json').read_text(encoding='utf-8'))
            expected_identifiable = truth.get('identifiable', True)
            row['expected_identifiable'] = expected_identifiable
            row['identifiability_matches'] = result['identifiable'] == expected_identifiable
            if expected_identifiable and result['comparisons']:
                expected_delta = truth.get('second_state_signal_delta_percentage_points', truth.get('si4_fraction_delta_percentage_points'))
                predicted = result['comparisons'][1]['delta_percentage_points']
                row['reference_delta_pp'] = expected_delta
                row['predicted_delta_pp'] = predicted
                row['delta_absolute_error_pp'] = abs(predicted-expected_delta)
                row['direction_matches'] = predicted*expected_delta > 0
        rows.append(row)
    return {'scope': '供给任务开发回归；参考模型参与开发，不是独立泛化测试。实验历史分峰不是唯一真值。',
            'task_count': len(rows), 'results': rows}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('tmp/xps-benchmark.json'))
    args = parser.parse_args()
    result = evaluate()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(f'Evaluated {result["task_count"]} XPS development tasks: {args.output}')
