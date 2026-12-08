"""Whole-study acceptance: real input, atomic import and independent reference comparison."""
import json
from pathlib import Path

from tests.report_fixtures import llm_report
from tests.test_xps_workbench import client
from tests.test_xps_contract import completed

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT/'datasets/xps/cases/wzr-1-sno2-interface'


def bundle():
    case = json.loads((CASE/'case.json').read_text(encoding='utf-8'))
    spectra = []
    for region in case['regions']:
        for role, item in region['spectra'].items():
            spectra.append({'role':role, 'region':region['key'], 'filename':item['file'],
                            'content':(CASE/item['file']).read_text(), 'acquisition':item['acquisition']})
    for role,item in case['surveys'].items():
        spectra.append({'role':role,'region':'survey','filename':item['file'],
                        'content':(CASE/item['file']).read_text(),'acquisition':item['acquisition']})
    return {'name':'whole experimental study', 'samples':[
        {'id':'a','role':'control','name':'SnO2','composition':'SnO2'},
        {'id':'b','role':'target','name':'modified SnO2','composition':'SnO2 + CB-1'}],
        'relationships':[{'control_id':'a','target_id':'b','treatment_difference':'CB-1 modification'}],
        'spectra':spectra}


def test_real_whole_study_has_surveys_six_regions_and_plan(client):
    response = client.post('/api/xps/bundles', json=bundle())
    assert response.status_code == 200, response.text
    identifier = response.json()['id']
    study = client.get(f'/api/xps/studies/{identifier}').json()
    assert study['case_id'] is None
    assert len(study['regions']) == 6
    assert len(study['survey_curves']) == 2
    assert len(study['curves']['o1s']['control']['x']) == 121
    assert study['historical_fits'] == []
    plan = client.get(f'/api/xps/studies/{identifier}/plan').json()
    assert len(plan['regions']) == 6
    assert any('能量参考' in message for message in plan['regions'][0]['review'])


def test_invalid_bundle_is_atomic_and_rejects_duplicate_and_wrong_windows(client):
    original = client.get('/api/xps/studies').json()
    request = bundle()
    request['spectra'][-1]['content'] = 'bad csv'
    assert client.post('/api/xps/bundles', json=request).status_code == 422
    assert client.get('/api/xps/studies').json() == original
    request = bundle()
    request['spectra'].append(request['spectra'][0])
    assert client.post('/api/xps/bundles', json=request).status_code == 422
    request = bundle()
    request['spectra'][-1]['region'] = 'o1s'
    request['spectra'] = [request['spectra'][-1]]
    assert client.post('/api/xps/bundles', json=request).status_code == 422


def test_survey_only_never_becomes_high_resolution_fit(client):
    request = bundle()
    request['spectra'] = [s for s in request['spectra'] if s['region'] == 'survey']
    response = client.post('/api/xps/bundles', json=request)
    assert response.status_code == 200, response.text
    identifier = response.json()['id']
    assert client.get(f'/api/xps/studies/{identifier}').json()['regions'] == []
    assert client.post(f'/api/xps/studies/{identifier}/rounds',json={'region':'o1s'}).status_code == 422


def test_reference_comparison_uses_frozen_candidate_and_rejects_other_sample(client, llm_report):
    request = bundle()
    request['spectra'] = [s for s in request['spectra'] if s['region'] == 'o1s']
    identifier = client.post('/api/xps/bundles', json=request).json()['id']
    response = client.post(f'/api/xps/studies/{identifier}/rounds', json={
        'region':'o1s','constraints':{'background':'Linear','shape':'Gaussian','component_count':2}})
    record = completed(client,response.json()['id'])
    candidate = record['result']['candidates'][0]
    reference = (CASE/'fits/o1s_control.csv').read_text()
    payload = {'run_id':record['id'],'candidate_id':candidate['id'],'role':'control',
               'filename':'historical.csv','content':reference}
    url = f'/api/xps/studies/{identifier}/comparisons'
    result = client.post(url,json=payload)
    assert result.status_code == 200, result.text
    result = result.json()
    assert result['matched_points'] == 121
    assert result['analysis_rmse'] >= 0
    assert result['reference_rmse'] >= 0
    assert client.get(f'{url}/{result["id"]}/export').json() == result
    assert len(client.get(url).json()) == 1
    payload['role'] = 'target'
    assert client.post(url,json=payload).status_code == 422
    payload['content'] = reference.replace('62515,','162515,',1)
    payload['role'] = 'control'
    assert client.post(url,json=payload).status_code == 422
    saved = client.get('/api/xps/rounds/'+record['id']).json()
    assert saved['result'] == record['result']
    workflow = client.post(f'/api/xps/studies/{identifier}/workflows',json={'run_ids':[record['id']]}).json()['workflow']
    assert workflow['region_results'][0]['region'] == 'O 1s'
    report = client.get(f'/api/xps/studies/{identifier}/workflows/{workflow["id"]}/export?format=md')
    assert report.status_code == 200
    assert '## 一、分峰分析结果' in report.text and '## 三、任务要求逐项回答' in report.text

def test_image_panel_proposals_match_supplied_six_panel_and_survey_figures(client):
    directory = ROOT/'参考资料/examples/xps-exp/wzr-1-sno2-interface/figures'
    for filename, count in [('narrow_overlay.png',6),('survey_overlay.png',1)]:
        result = client.post('/api/xps/image-panels',files={'file':(filename,(directory/filename).read_bytes(),'image/png')})
        assert result.status_code == 200, result.text
        data = result.json()
        assert len(data['panels']) == count
        for p in data['panels']:
            assert 0 <= p['left'] < p['right'] < data['width']
            assert 0 <= p['top'] < p['bottom'] < data['height']
