"""End-to-end numerical checks for real tasks, expert steering and image input.

These checks detect data/fit mixups, constraints that only change the screen,
invented fractions for identical templates, and incorrect image axis mapping.
The simulated reference families are development regressions, not held-out tests.
"""
import io
import json
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from tests.report_fixtures import llm_report
from app import main, xps_api
from app.xps_digitize import digitize
from app.xps_fitting import parse_spectrum

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(xps_api, 'DB', tmp_path/'xps.sqlite3')
    monkeypatch.setattr(xps_api, 'IMAGE_DIR', tmp_path/'images')
    return TestClient(main.app)


def open_case(client, identifier):
    response = client.post('/api/xps/studies', json={'case_id': identifier})
    assert response.status_code == 200, response.text
    return response.json()['id']


def test_application_serves_only_xps_workbench(client):
    for path in ('/', '/xps'):
        response = client.get(path)
        assert response.status_code == 200
        assert 'XPS 自动分峰' in response.text
        assert 'SEM' not in response.text
    for path in ('/api/samples', '/api/public-data', '/static/index.html'):
        assert client.get(path).status_code == 404
    assert all(path.startswith('/api/xps/') for path in main.app.openapi()['paths'])


def analyze(client, identifier, region, constraints=None):
    response = client.post(f'/api/xps/studies/{identifier}/analyze', json={'region': region, 'constraints': constraints or {}})
    assert response.status_code == 200, response.text
    return response.json()


def test_automatic_workflow_fits_all_regions_and_exports_saved_results(client, llm_report):
    identifier = open_case(client, 's-chemical-state-overlap-01')
    response = client.post(f'/api/xps/studies/{identifier}/automate')
    assert response.status_code == 200, response.text
    data = response.json()
    workflow, runs = data['workflow'], data['runs']
    study = client.get(f'/api/xps/studies/{identifier}').json()
    assert workflow['status'] == 'completed'
    assert workflow['region_order'][0] == study['primary_region']
    assert {r['request']['region'] for r in runs} == {r['key'] for r in study['regions']}
    assert all(r['workflow_id'] == workflow['id'] for r in runs)
    sulfur = next(r for r in runs if r['request']['region'] == 's2p')
    assert sulfur['result']['comparisons'] == []
    assert any('不能唯一确定' in i['message'] for i in workflow['review_items'])
    assert study['workflows'][-1] == workflow
    assert {r['id'] for r in study['runs']} == set(workflow['run_ids'])
    base = f'/api/xps/studies/{identifier}/workflows/{workflow["id"]}/export'
    exported = client.get(base+'?format=json').json()
    assert exported['runs'] == runs
    report = client.get(base+'?format=md').text
    assert '能量参考' in report and '不可辨识' in report
    assert all(r['result']['region_label'] in report for r in runs)


def test_automatic_workflow_keeps_successes_when_a_region_cannot_be_fitted(client, monkeypatch):
    identifier = open_case(client, 'cu-evidence-limited-10')
    study = xps_api.get_study(identifier)
    region = study['regions'][-1]
    original = xps_api.fit_region
    def fit(descriptor, spectra, hints):
        if descriptor['key'] == region['key']:
            raise ValueError('该谱区拟合失败')
        return original(descriptor, spectra, hints)
    monkeypatch.setattr(xps_api, 'fit_region', fit)
    response = client.post(f'/api/xps/studies/{identifier}/automate')
    assert response.status_code == 200, response.text
    data = response.json()
    assert data['workflow']['status'] == 'partial'
    assert data['workflow']['failures'][0]['region'] == region['key']
    assert data['runs']
    assert any('缺少Cu LMM' in i['message'] for i in data['workflow']['review_items'])


def test_packaged_curves_are_numeric_and_separate_from_historical_fits(client):
    catalog = client.get('/api/xps/catalog').json()
    assert len(catalog['cases']) == 8
    count = 0
    for case in catalog['cases']:
        path = ROOT/'datasets/xps/cases'/case['id']
        config = json.loads((path/'case.json').read_text(encoding='utf-8'))
        for descriptor in list(config['surveys'].values())+[d for r in config['regions'] for d in r['spectra'].values()]:
            curve = parse_spectrum((path/descriptor['file']).read_bytes())
            assert len(curve['x']) >= 30
            count += 1
        for fit in config['historical_fits']:
            assert fit['file'].startswith('fits/')
        serialized = json.dumps(config)
        assert 'second_state_signal_fraction' not in serialized
        assert 'expected_conclusion' not in serialized
    assert count == 82


def test_expert_hints_refit_real_data_and_history_can_restore(client, llm_report):
    identifier = open_case(client, 'wzr-1-sno2-interface')
    baseline = analyze(client, identifier, 'o1s')
    guided = analyze(client, identifier, 'o1s', {'background': 'Linear', 'shape': 'Gaussian',
        'component_count': 2, 'centers': [530.8, 532.5], 'center_tolerance': .4,
        'energy_shifts': {'control': .2}, 'note': '独立参考样支持两个主要环境，核验峰位附近的候选。'})
    assert baseline['result']['evaluated_models'] > guided['result']['evaluated_models'] == 1
    fits = guided['result']['candidates'][0]['fits']
    for fit in fits.values():
        assert len(fit['groups']) == 2
        assert np.allclose([g['center_eV'] for g in fit['groups']], [530.8, 532.5], atol=.401)
        plot = fit['plot']
        assert np.allclose(np.sum(plot['components'], axis=0)+plot['background'], plot['fit'])
        assert np.allclose(np.array(plot['observed'])-plot['fit'], plot['residual'])
    study = client.get(f'/api/xps/studies/{identifier}').json()
    assert fits['control']['plot']['x'][0] == pytest.approx(study['curves']['o1s']['control']['x'][0]+.2)
    assert len(study['runs']) == 2
    assert open_case(client, 'wzr-1-sno2-interface') == identifier
    assert client.get(f'/api/xps/studies/{identifier}').json()['runs'][0] == baseline
    exported = client.get(f'/api/xps/studies/{identifier}/export?format=json&run_id={guided["id"]}').json()
    assert exported['run']['request']['constraints']['centers'] == [530.8, 532.5]
    assert '独立参考样' in client.get(f'/api/xps/studies/{identifier}/export?format=md').text
    curve_export = client.get(f'/api/xps/studies/{identifier}/export?format=csv&role=target').text
    assert 'residual,component_1,component_2' in curve_export.splitlines()[0]


def test_control_and_target_can_use_different_expert_component_counts(client):
    identifier = open_case(client, 'wzr-1-sno2-interface')
    run = analyze(client, identifier, 'o1s', {'background':'Shirley', 'shape':'Pseudo-Voigt',
        'component_counts': {'control':2, 'target':3}})
    candidate = run['result']['candidates'][0]
    assert candidate['component_counts'] == {'control':2, 'target':3}
    assert len(candidate['fits']['target']['groups']) == 3


def test_historical_peak_guidance_is_scoped_to_its_sample(client):
    identifier = open_case(client,'wzr-1-sno2-interface')
    run = analyze(client, identifier,'o1s',{'background':'Linear','shape':'Gaussian',
        'centers_by_role':{'control':[530.8,532.4],'target':[530.6,531.5,533.5]},
        'center_tolerance':.3})
    best = run['result']['candidates'][0]
    assert best['component_counts'] == {'control':2,'target':3}
    for role, centers in [('control',[530.8,532.4]),('target',[530.6,531.5,533.5])]:
        assert np.allclose([g['center_eV'] for g in best['fits'][role]['groups']],centers,atol=.301)


@pytest.mark.parametrize('case,region', [('cu-evidence-limited-10','cu2p'),('s-chemical-state-overlap-01','s2p')])
def test_identical_environment_envelopes_do_not_produce_false_fractions(client, case, region):
    run = analyze(client, open_case(client, case), region)
    result = run['result']
    assert result['identifiable'] is False
    assert result['comparisons'] == []
    for candidate in result['candidates']:
        for fit in candidate['fits'].values():
            assert len(fit['groups']) == 1
            assert fit['groups'][0]['fraction_percent'] is None
            assert '不可区分' in fit['groups'][0]['label']


@pytest.mark.parametrize('case,region,expected_delta', [('si-oxidation-01','si2p',5.0585),
    ('cu-oxidation-04','culmm',15), ('fe-oxidation-05','fe2p',13), ('ni-hydroxylation-06','ni2p',13)])
def test_reference_family_development_regression_recovers_direction(client, case, region, expected_delta):
    run = analyze(client, open_case(client, case), region)
    result = run['result']
    assert result['identifiable'] is True
    if not result['comparisons']:
        assert result.get('comparison_limitation') or result['recommended_id'] is None
        if result['recommended_id'] is None:
            assert all(c['eligibility'] != 'eligible' for c in result['candidates'])
        # Numerical recovery remains testable even when diagnostics require review.
        fit = result['candidates'][0]['fits']
        fraction = lambda role: next((g['fraction_percent'] for g in fit[role]['groups'] if g['template_index']==1),0)
        assert fraction('target')-fraction('control') == pytest.approx(expected_delta,abs=5)
    else:
        assert result['comparisons'][1]['delta_percentage_points'] == pytest.approx(expected_delta, abs=5)
    for fit in result['candidates'][0]['fits'].values():
        assert fit['metrics']['converged']
        assert fit['metrics']['r2'] > .98


def test_reference_alignment_blank_windows_and_spectrum_identity(client):
    identifier = open_case(client, 'wzr-1-sno2-interface')
    references = client.get(f'/api/xps/studies/{identifier}/references?region=o1s').json()['references']
    assert len(references) == 3
    alternate = next(r for r in references if r['fit_id'] == 'o1s_target_alternate')
    assert len(alternate['x']) == alternate['fitted_points'] == 62
    assert alternate['x'][0] == pytest.approx(527.7206)
    for ref in references:
        assert np.max(np.abs(np.sum(ref['components'], axis=0)+ref['background']-ref['fit'])) < .11
    study = client.get(f'/api/xps/studies/{identifier}').json()
    assert len(study['curves']['o1s']['control']['x']) == 121
    assert len(study['curves']['s2p']['target']['x']) == 201


def plotted_trace_fixture(format='PNG'):
    # A known analytic trace tests coordinate conversion, not experimental accuracy.
    image = Image.new('RGB', (480, 300), 'white')
    draw = ImageDraw.Draw(image)
    draw.line([(55,25),(55,265),(445,265)], fill='black', width=2)
    coords = []
    for col in range(58,443):
        energy = 538-(col-55)/390*12
        intensity = 100+900*np.exp(-4*np.log(2)*((energy-531)/1.4)**2)
        coords.append((col,round(265-intensity/1200*240)))
    draw.line(coords, fill=(35,96,145), width=2)
    stream = io.BytesIO(); image.save(stream, format=format)
    calibration = {'bottom_left':[55,265], 'top_right':[445,25], 'trace_point':[283,65],
                   'energy_left':538, 'energy_right':526, 'intensity_bottom':0, 'intensity_top':1200}
    return stream.getvalue(), calibration


@pytest.mark.parametrize('format', ['PNG','JPEG'])
def test_image_digitization_preserves_axis_direction_and_trace(format):
    image, calibration = plotted_trace_fixture(format)
    curve, metadata = digitize(image, calibration)
    x, y = np.array(curve['x']), np.array(curve['y'])
    expected = 100+900*np.exp(-4*np.log(2)*((x-531)/1.4)**2)
    assert np.all(np.diff(x)>0)
    assert np.mean(np.abs(y-expected)) < 10
    assert metadata['column_coverage'] > .98
    assert metadata['energy_per_pixel_eV'] == pytest.approx(12/390)


def test_image_upload_preview_refit_original_and_export(client):
    image, calibration = plotted_trace_fixture()
    response = client.post('/api/xps/import-image', data={'name':'图片坐标转换测试', 'region':'o1s',
        'calibration':json.dumps(calibration)}, files={'file':('trace.png',image,'image/png')})
    assert response.status_code == 200, response.text
    identifier = response.json()['id']
    assert client.get(f'/api/xps/studies/{identifier}/image').content == image
    assert client.post(f'/api/xps/studies/{identifier}/confirm-image').status_code == 200
    run = analyze(client, identifier, 'o1s', {'component_count':1,'background':'Linear','shape':'Gaussian'})
    group = run['result']['candidates'][0]['fits']['control']['groups'][0]
    assert group['center_eV'] == pytest.approx(531,abs=.05)
    assert group['width'] == pytest.approx(1.4,abs=.08)
    exported = client.get(f'/api/xps/studies/{identifier}/export').json()
    assert exported['study']['digitization']['calibration'] == calibration
    assert any('图片数字化' in w for w in run['result']['warnings'])


def test_import_requires_region_and_rejects_survey_or_invalid_guidance(client):
    content = (ROOT/'datasets/xps/cases/wzr-1-sno2-interface/survey_control.csv').read_bytes()
    response = client.post('/api/xps/import', data={'name':'不能将全谱直接分峰','region':'pb4f'}, files={'control':('survey.csv',content)})
    assert response.status_code == 422
    identifier = open_case(client,'wzr-1-sno2-interface')
    for constraints in [{'fwhm_min':2,'fwhm_max':1}, {'component_counts':{'control':8}},
                        {'centers':[530,532],'component_count':3}, {'window_min':538,'window_max':530}]:
        response = client.post(f'/api/xps/studies/{identifier}/analyze', json={'region':'o1s','constraints':constraints})
        assert response.status_code == 422, response.text
    assert client.get(f'/api/xps/studies/{identifier}').json()['runs'] == []
