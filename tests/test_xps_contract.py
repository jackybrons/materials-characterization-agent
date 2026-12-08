"""Acceptance checks for the December input/output contract."""
import copy
import json
import time
from types import SimpleNamespace

import numpy as np
import pytest

from app import xps_fitting
from app.xps.diagnostics import aicc
from app.xps.selection import select
from tests.report_fixtures import llm_report
from tests.test_xps_workbench import client, plotted_trace_fixture


def completed(client, identifier):
    deadline = time.monotonic()+30
    while time.monotonic() < deadline:
        response = client.get('/api/xps/rounds/'+identifier)
        assert response.status_code == 200, response.text
        record = response.json()
        if record['status'] not in ('queued', 'running'):
            assert record['status'] in ('completed', 'partial'), record
            return record
        time.sleep(.03)
    pytest.fail('Background round did not finish within 30 seconds')


def study_and_spectrum(client):
    study = client.post('/api/xps/studies', json={'name':'single oxide', 'samples':[
        {'id':'s1','name':'oxide','composition':'SnO2'}]}).json()
    x = np.linspace(526,537,100)
    y = 100+900*np.exp(-4*np.log(2)*((x-531)/1.4)**2)
    content = '\n'.join(f'{a},{b}' for a,b in zip(x,y))
    response = client.post(f'/api/xps/studies/{study["id"]}/spectra', json={
        'sample_id':'s1','region':'o1s','content':content})
    assert response.status_code == 200, response.text
    return study


def start(client, study):
    response = client.post(f'/api/xps/studies/{study["id"]}/rounds',json={
        'region':'o1s','constraints':{'background':'Linear','shape':'Gaussian','component_count':1}})
    assert response.status_code == 202, response.text
    return completed(client,response.json()['id'])


def test_aicc_rejects_invalid_sample_size_and_counts_variance():
    assert aicc(1, 6, 4)[0] is None
    score, reason = aicc(1, 10, 4)
    assert reason is None
    assert score == pytest.approx(10*np.log(.1)+10+60/4)


def test_converged_start_wins_over_lower_unconverged_rss(monkeypatch):
    calls = []
    def solve(fun, initial, **kwargs):
        success = not calls
        calls.append(success)
        return SimpleNamespace(x=initial,fun=fun(initial) if success else np.zeros(100),
                               success=success,status=1 if success else 0,nfev=1,message='test')
    monkeypatch.setattr(xps_fitting.optimize,'least_squares',solve)
    x = np.linspace(526,537,100)
    y = 100+900*np.exp(-4*np.log(2)*((x-531)/1.4)**2)
    result = xps_fitting._fit_one({'x':x.tolist(),'y':y.tolist()},'o1s','Linear','Gaussian',1,{})
    assert calls == [True,False]
    assert result['metrics']['converged']
    assert len(result['metrics']['attempts']) == 2
    assert result['metrics']['aicc'] is not None


def test_ineligible_models_never_recommended_and_ids_survive_reranking():
    def candidate(score,status):
        return {'background':'Linear','shape':'Gaussian','component_counts':{'control':1},'score':score,
                'fits':{'control':{'groups':[{'template_index':None}], 'eligibility':{'status':status,'reasons':[]}}}}
    failed = candidate(-100,'failed')
    good = candidate(0,'eligible')
    good['background'] = 'Constant'
    best,_ = select([failed,good])
    assert best is good
    identifier = good['id']
    good['score'] = 1000
    select([good])
    assert good['id'] == identifier
    assert select([failed])[0] is None


def test_frozen_round_feedback_cache_and_exports(client, llm_report):
    study = study_and_spectrum(client)
    first = start(client,study)
    assert first['result']['recommended_id']
    assert first['progress']['single_spectrum_fits'] == 1
    assert first['result']['claims'][0]['status'] == 'insufficient'
    before = client.get(f'/api/xps/rounds/{first["id"]}/export').content
    again = start(client,study)
    assert again['progress']['cache_hits'] == 1
    response = client.post(f'/api/xps/rounds/{first["id"]}/feedback',json={
        'confirmed':True,'basis':'new experimental note','evidence':[{
            'id':'e1','kind':'experimental','source':'lab notebook','statement':'sample composition',
            'applicability':'this sample','sample_id':'s1','region':'o1s','confirmed':True}]})
    assert response.status_code == 202, response.text
    child = completed(client,response.json()['id'])
    assert child['parent_id'] == first['id']
    assert child['progress']['interpretation_only']
    assert child['progress']['single_spectrum_fits'] == 0
    assert client.get(f'/api/xps/rounds/{first["id"]}/export').content == before
    for format in ('json','md','csv'):
        assert client.get(f'/api/xps/rounds/{first["id"]}/export?format={format}').status_code == 200
    record = client.get(f'/api/xps/studies/{study["id"]}').json()
    record['samples'][0]['name'] = 'renamed'
    response = client.put(f'/api/xps/studies/{study["id"]}/context',json={
        'name':'new title','samples':record['samples']})
    assert response.status_code == 200, response.text
    assert client.get(f'/api/xps/rounds/{first["id"]}/export').content == before


def test_image_preview_requires_confirmation_and_can_join_pair(client):
    study = study_and_spectrum(client)
    response = client.put(f'/api/xps/studies/{study["id"]}/context',json={'name':'paired oxide','samples':[
        {'id':'s1','name':'control','composition':'SnO2'},
        {'id':'s2','name':'treated','composition':'modified SnO2','role':'target'}],
        'relationships':[{'control_id':'s1','target_id':'s2','treatment_difference':'modifier'}]})
    assert response.status_code == 200, response.text
    image, calibration = plotted_trace_fixture()
    response = client.post(f'/api/xps/studies/{study["id"]}/digitizations',
        data={'sample_id':'s2','region':'o1s','calibration':json.dumps(calibration)},files={'file':('trace.png',image,'image/png')})
    assert response.status_code == 200, response.text
    preview = response.json()
    assert preview['status'] == 'awaiting_confirmation'
    current = client.get(f'/api/xps/studies/{study["id"]}').json()
    assert 'target' not in current['curves']['o1s']
    assert client.get('/api/xps/digitizations/'+preview['id']+'/image').content == image
    assert client.post('/api/xps/digitizations/'+preview['id']+'/confirm').status_code == 200
    record = start(client,study)
    assert set(record['result']['candidates'][0]['fits']) == {'control','target'}
    assert not record['result']['comparisons']
    assert record['result']['comparison_limitation']


def test_legacy_image_cannot_bypass_confirmation(client):
    image, calibration = plotted_trace_fixture()
    response = client.post('/api/xps/import-image',data={'name':'image','region':'o1s','calibration':json.dumps(calibration)},
                           files={'file':('trace.png',image,'image/png')})
    identifier = response.json()['id']
    assert client.post(f'/api/xps/studies/{identifier}/analyze',json={'region':'o1s'}).status_code == 422
    assert client.post(f'/api/xps/studies/{identifier}/confirm-image').status_code == 200


def test_invalid_metadata_and_unconfirmed_feedback_are_rejected(client):
    assert client.post('/api/xps/studies',json={'name':'empty','samples':[]}).status_code == 422
    assert client.post('/api/xps/studies',json={'name':'x','samples':[{'id':'x','name':'x','composition':'SnO2',
        'energy_reference':{'status':'known','value':None}}]}).status_code == 422
    study = study_and_spectrum(client)
    record = start(client,study)
    assert client.post(f'/api/xps/rounds/{record["id"]}/feedback',json={'basis':'draft only'}).status_code == 422


def test_structural_feedback_reuses_unaffected_fits_and_bounds_refit(client):
    study = study_and_spectrum(client)
    initial = client.post(f'/api/xps/studies/{study["id"]}/rounds',json={
        'region':'o1s','constraints':{'component_count':1,'shape':'Gaussian'}})
    parent = completed(client,initial.json()['id'])
    response = client.post(f'/api/xps/rounds/{parent["id"]}/feedback',json={
        'confirmed':True,'basis':'select linear background','constraints':{'component_count':1,'shape':'Gaussian','background':'Linear'}})
    child = completed(client,response.json()['id'])
    assert child['progress']['cache_hits'] == 1
    assert child['progress']['single_spectrum_fits'] == 0
    response = client.post(f'/api/xps/rounds/{child["id"]}/feedback',json={
        'confirmed':True,'basis':'narrow allowed widths','constraints':{'component_count':1,'shape':'Gaussian','background':'Linear','fwhm_max':2}})
    grandchild = completed(client,response.json()['id'])
    assert grandchild['progress']['single_spectrum_fits'] == 1
    assert grandchild['progress']['cache_hits'] == 0


def test_search_budget_and_complete_graph_match_enumeration(client):
    study = study_and_spectrum(client)
    def run(search):
        response = client.post(f'/api/xps/studies/{study["id"]}/rounds',json={
            'region':'o1s','constraints':{'component_count':1},'search':search})
        assert response.status_code == 202, response.text
        return completed(client,response.json()['id'])['result']
    bounded = run({'strategy':'mcts','single_fit_budget':1,'seed':7})
    assert bounded['search']['single_spectrum_fits'] <= 1
    assert bounded['search']['uncomputed'] == 5
    assert bounded['computation_status'] == 'partial'
    enumerated = run({})
    graph = run({'strategy':'mcts','seed':7})
    assert graph['recommended_id'] == enumerated['recommended_id']
    assert graph['search']['computed'] == enumerated['search']['total'] == 6
    assert graph['search']['graph_nodes'] > 0


def test_solver_failure_keeps_diagnostics_without_recommendation(client,monkeypatch):
    study = study_and_spectrum(client)
    def fail(*args, **kwargs):
        raise RuntimeError('test numerical failure')
    monkeypatch.setattr(xps_fitting,'_fit_one',fail)
    result = start(client,study)['result']
    assert result['recommended_id'] is None
    assert result['candidates'][0]['eligibility'] == 'failed'
    assert result['search']['failed'] == 1
    assert 'test numerical failure' in result['candidates'][0]['reasons']


def test_unknown_rules_and_saved_workflow_exports(client):
    study = study_and_spectrum(client)
    record = start(client,study)
    calibration_rule = next(r for r in record['rule_snapshot']['rules'] if r['id'].startswith('energy-reference'))
    assert calibration_rule['outcome'] == 'unknown'
    response = client.post(f'/api/xps/studies/{study["id"]}/workflows',json={'run_ids':[record['id']]})
    assert response.status_code == 200, response.text
    workflow = response.json()['workflow']
    exported = client.get(f'/api/xps/studies/{study["id"]}/workflows/{workflow["id"]}/export?format=json').json()
    assert exported['runs'][0]['id'] == record['id']
    assert client.get('/api/xps/reference-index?region=si2p').json()['references']


def test_restart_marks_old_running_round_interrupted(client):
    from app.xps.rounds import repo
    repo().put('round','orphan','study',{'id':'orphan','study_id':'study','owner':'old-process','status':'running'})
    record = client.get('/api/xps/rounds/orphan').json()
    assert record['status'] == 'interrupted'


def test_cross_region_requirement_cannot_be_satisfied_by_presence_alone():
    from app.xps.evidence import claims_for
    study = {'samples':[{'id':'s','role':'control','energy_reference':{'status':'known','value':'instrument reference'}}]}
    result = {'region':'o1s','identifiable':True,'recommended_id':'m',
              'candidates':[{'id':'m','fits':{'control':{'groups':[{'fraction_percent':100}]}}}]}
    evidence = [{'id':'e','kind':'assignment','region':'o1s','sample_id':'s','group_index':0,'confirmed':True,
                 'source':'lab','applicability':'sample','statement':'conditional assignment','required_regions':['sn3d']}]
    assert claims_for(study,result,evidence,{'sn3d':{'evidence_supported':False}})[0]['status'] == 'insufficient'
    assert claims_for(study,result,evidence,{'sn3d':{'evidence_supported':True}})[0]['status'] == 'supported'
