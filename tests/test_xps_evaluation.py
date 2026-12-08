"""Check answer identity, common-window arithmetic, and post-fit-only evaluation."""
import numpy as np
import pytest

from app.xps.evaluation import compare_manual, curve_components
from tests.test_xps_workbench import client, open_case, analyze


def test_curve_measurements_recover_known_width_and_area():
    x = np.linspace(-8, 8, 1601)
    curve = np.exp(-4*np.log(2)*(x/1.4)**2)
    rows = curve_components(x, [curve, 3*curve])
    assert rows[0]['peak_eV'] == pytest.approx(0)
    assert rows[0]['fwhm_eV'] == pytest.approx(1.4, abs=.001)
    assert rows[0]['fraction_percent'] == pytest.approx(25)
    assert rows[1]['fraction_percent'] == pytest.approx(75)
    assert curve_components(x[x >= 0], [curve[x >= 0]])[0]['fwhm_eV'] is None


def test_manual_comparison_uses_same_points_and_corrected_axis():
    x = np.linspace(526, 538, 121)
    peak = 800*np.exp(-4*np.log(2)*((x-531)/1.4)**2)
    background = np.full(len(x), 100.)
    fit = {'groups': [{'label': 'system peak'}],
           'plot': {'x': (x+.2).tolist(), 'observed': (peak+background).tolist(),
                    'fit': (peak+background+2).tolist(), 'components': [peak.tolist()]}}
    keep = slice(10, 100)
    reference = {'x': x[keep].tolist(), 'observed': (peak+background)[keep].tolist(),
                 'fit': (peak+background)[keep].tolist(), 'components': [peak[keep].tolist()],
                 'file': 'answer.csv', 'fit_id': 'answer', 'notes': ''}
    result = compare_manual(fit, reference, energy_shift=.2)
    assert result['matched_points'] == 90
    assert result['system_rmse'] == pytest.approx(2)
    assert result['answer_rmse'] == 0
    assert result['curve_rmse'] == pytest.approx(2)
    assert result['matches'][0]['peak_error_eV'] == 0
    assert result['matches'][0]['fraction_error_pp'] == 0
    reference['observed'][0] += 100
    assert compare_manual(fit, reference, energy_shift=.2)['status'] == 'not_comparable'


def evaluate(client, identifier, run, role, reference=None):
    params = {'run_id': run['id'], 'candidate_id': run['result']['candidates'][0]['id'], 'role': role}
    if reference:
        params['reference_id'] = reference
    response = client.get(f'/api/xps/studies/{identifier}/answer-evaluation', params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_experimental_answers_report_count_mismatch_and_alternate_window(client):
    identifier = open_case(client, 'wzr-1-sno2-interface')
    run = analyze(client, identifier, 'o1s', {'component_count': 3, 'background': 'Linear'})
    result = evaluate(client, identifier, run, 'control')
    assert result['answer_type'] == 'manual'
    assert result['system_count'] == 3
    assert result['answer_count'] == 2
    assert result['count_matches'] is False
    assert result['matches'] == []
    target = evaluate(client, identifier, run, 'target', 'o1s_target_alternate')
    assert target['status'] == 'compared'
    assert target['matched_points'] == 62
    assert sum(r['fraction_percent'] for r in target['answer_components']) == pytest.approx(100)
    assert target['source'].endswith('o1s_target_alternate.csv')
    # Evaluation does not create a new fit or modify its stored parameters.
    saved = client.get(f'/api/xps/studies/{identifier}').json()
    assert saved['runs'][-1] == run


def test_simulated_answer_reports_fractions_after_fit(client):
    identifier = open_case(client, 'si-oxidation-01')
    run = analyze(client, identifier, 'si2p')
    result = evaluate(client, identifier, run, 'control')
    assert result['answer_type'] == 'simulated'
    assert result['expected_identifiable'] is True
    assert len(result['fraction_rows']) == 2
    assert result['fraction_rows'][1]['expected_percent'] == pytest.approx(75.36934083333162)
    assert abs(result['fraction_rows'][1]['error_pp']) < 5


def test_smoothed_experimental_answer_is_shown_without_mixing_input_curves(client):
    identifier = open_case(client, 'wzr-1-sno2-interface')
    run = analyze(client, identifier, 's2p', {'component_count': 1, 'background': 'Linear'})
    result = evaluate(client, identifier, run, 'control')
    assert result['answer_type'] == 'manual'
    assert result['status'] == 'not_comparable'
    assert result['answer_components']
    assert 'curve_rmse' not in result
