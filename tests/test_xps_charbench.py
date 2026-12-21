"""Use the supplied bank locally, without requiring its distribution."""
import json

import pytest

from app.xps import charbench
from app.xps.assistant import AssistantInput, evidence_packet
from tests.test_xps_workbench import client, open_case, analyze


@pytest.mark.parametrize('case,role,hypothesis', [
    ('wzr-1-sno2-interface','target','Sn–OH'),
    ('wzr-1-buried-pvk','reference','In–O'),
])
def test_oxygen_local_residuals(client, case, role, hypothesis):
    identifier = open_case(client,case)
    run = analyze(client,identifier,'o1s')
    result = run['result']
    check = result['oxygen_checks'][role]
    assert check['local_rmse'][1] < check['local_rmse'][0]
    assert any(hypothesis in w for w in result['warnings'])
    assert [len(m['groups']) for m in check['models']] == [2,3]
    assert result['candidates'][0]['component_counts'][role] == 3
    assert all(526 <= v <= 537 for v in check['window_eV'])
    refs = client.get(f'/api/xps/studies/{identifier}/references?region=o1s').json()['references']
    assert len(next(r for r in refs if r['role']==role)['component_columns']) == 3


bank = pytest.mark.skipif(not charbench.BANK.exists(), reason='local CharBench data not installed')


@bank
def test_all_practice_routes(client):
    cases = client.get('/api/xps/catalog').json()['practice']
    assert len(cases)==18
    for case in cases:
        identifier = open_case(client,case['id'])
        url = '/api/xps/studies/'+identifier
        initial = client.get(url).json()
        assert not initial['regions'] and set(initial['survey_curves'])=={'control','target'}
        plan = client.post(url+'/collect').json()
        assert plan['unavailable'] == (['Cu LMM'] if case['id']=='H06' else [])
        assert plan['observations']
        if case['id'] in ('H15','H16'):
            spectra = client.get(url).json()['curves']
            assert 'target' not in spectra['pb4f'] and 'target' not in spectra['i3d']
        if case['id']=='H11':
            assert client.get(url+'/practice-spectrum',params={'name':'Pb 4f fresh','role':'target_fresh_B'}).json()['x']
        if case['id'] in ('H17','H18'):
            obs = plan['observations']['Zn LMM']
            delta = [b-a for a,b in zip(obs['control']['high_side_percent'],obs['target']['high_side_percent'])]
            assert min(delta)<0<max(delta) if case['id']=='H17' else min(delta)>0


@bank
def test_practice_answer_is_separate(client):
    identifier = open_case(client,'H06')
    url = '/api/xps/studies/'+identifier
    client.post(url+'/collect')
    run = analyze(client, identifier, 'cu2p', {'background':'Linear','shape':'Gaussian','component_count':1})
    response = client.get(url+'/answer-evaluation',params={'run_id':run['id'],
        'candidate_id':run['result']['candidates'][0]['id'],'role':'target'}).json()
    assert response['target']['outcome']=='insufficient'
    assert '推理路径' in response['rationale']
    packet = json.dumps(evidence_packet(identifier, AssistantInput()),ensure_ascii=False)
    assert '推理路径' not in packet and 'expected_claims' not in packet

