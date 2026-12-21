"""Verify task evidence gaps, reusable constraints and the high-reasoning API contract."""
import json

import httpx

from tests.test_xps_workbench import client, open_case
from app.xps import assistant
from tests.report_fixtures import llm_report


def test_literature_scope_and_sources(client):
    library = client.get('/api/xps/literature').json()
    assert {k for r in library['rules'] for k in r['regions']} == set(assistant.REGIONS) | {'*'}
    assert len({r['id'] for r in library['rules']}) == len(library['rules'])
    assert all(v['region'] in assistant.REGIONS for v in library['values'])
    cited = {s for r in library['rules'] for s in r['sources']} | {v['source'] for v in library['values']}
    assert cited == set(library['sources'])
    assert all(s['url'].startswith('https://') for s in library['sources'].values())
    identifier = open_case(client, 'wzr-1-sno2-interface')
    packet = assistant.evidence_packet(identifier, assistant.AssistantInput(region='o1s'))
    refs = packet['literature']
    assert {v['region'] for v in refs['values']} == {'o1s'}
    assert {'oxygen-vacancy', 'charge-adc'} <= {r['id'] for r in refs['rules']}
    assert 'tfSn' not in refs['sources']
    assert not packet['expert_rules']


def test_brief_preserves_requested_spectra_without_inventing_data(client):
    identifier = open_case(client, 'cu-evidence-limited-10')
    brief = {'task_id': 'XPS-CU-10', 'question': '空气暴露后是否出现更多一价铜？',
             'scenario': '同批铜薄膜配对，target 短时空气暴露',
             'initial_files': {'control': 'data/survey_control.csv'},
             'measurement_notes': ['全谱在 550–590 eV 缺失'], 'submission': ['报告证据边界']}
    before = client.get(f'/api/xps/studies/{identifier}').json()
    result = client.put(f'/api/xps/studies/{identifier}/brief', json=brief)
    assert result.status_code == 200, result.text
    after = client.get(f'/api/xps/studies/{identifier}').json()
    assert after['curves'] == before['curves']
    assert after['task_brief']['task_id'] == 'XPS-CU-10'
    plan = client.get(f'/api/xps/studies/{identifier}/plan').json()
    assert any('Cu LMM' in text for text in plan['missing_evidence'])


def test_expert_rule_roundtrip_revision_and_invalid_bounds(client):
    rule = {'title': '铜窄谱背景比较', 'region': 'cu2p', 'applicability': '铜薄膜 Cu 2p',
            'source': '专家甲', 'rationale': '保留背景比较', 'constraints': {'background': 'auto'}}
    response = client.put('/api/xps/expert-rules/copper', json=rule)
    assert response.status_code == 200, response.text
    rule['constraints'] = {'background': 'Shirley'}
    assert client.put('/api/xps/expert-rules/copper', json=rule).json()['revision'] == 2
    assert client.get('/api/xps/expert-rules?region=o1s').json() == []
    assert client.get('/api/xps/expert-rules?region=cu2p').json()[0]['constraints']['background'] == 'Shirley'
    rule['constraints'] = {'fwhm_min': 4, 'fwhm_max': 2}
    assert client.put('/api/xps/expert-rules/copper', json=rule).status_code == 422


def test_deepseek_high_reasoning_snapshot_and_export(client, monkeypatch):
    identifier = open_case(client, 'cu-evidence-limited-10')
    captured = {}
    class FakeClient:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def post(self, url, headers, json):
            captured.update(json)
            answer = {'summary': '不能确认 Cu(I) 增加', 'constraints': {'background': 'Shirley'},
                      'rationale': '比较背景影响', 'missing_evidence': ['Cu LMM'],
                      'question_answer': '缺少 Cu LMM，不能区分 Cu(0)/Cu(I)。',
                      'submission_answers': [{'index': i, 'answer': '缺少 Cu LMM，现有证据不能区分 Cu(0)/Cu(I)。'}
                          for i, _ in enumerate(__import__('json').loads(json['messages'][1]['content'])['evidence']['brief']['submission'], 1)]}
            return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': __import__('json').dumps(answer)}}]})
    monkeypatch.setattr(assistant.httpx, 'Client', FakeClient)
    response = client.post(f'/api/xps/studies/{identifier}/assistant', json={'instruction': '检查证据'},
                           headers={'X-Deepseek-Key': 'test-key'})
    assert response.status_code == 200, response.text
    record = response.json()
    assert captured['reasoning_effort'] == 'max'
    assert captured['thinking'] == {'type': 'enabled'}
    packet = json.loads(captured['messages'][1]['content'])['evidence']
    assert any('Cu LMM' in text for text in packet['plan']['missing_evidence'])
    assert 'truth' not in json.dumps(packet)
    assert 'test-key' not in json.dumps(record)
    records = client.get(f'/api/xps/studies/{identifier}/assistant').json()
    assert records[0]['id'] == record['id']
    exported = client.get(f'/api/xps/studies/{identifier}/assistant/{record["id"]}/export')
    assert '待专家复核' in exported.text and 'Cu LMM' in exported.text


def test_missing_key_does_not_generate_a_report(client, monkeypatch):
    monkeypatch.delenv('DEEPSEEK_API_KEY', raising=False)
    identifier = open_case(client, 'cu-evidence-limited-10')
    response = client.post(f'/api/xps/studies/{identifier}/assistant', json={})
    assert response.status_code == 503
    assert client.get(f'/api/xps/studies/{identifier}/assistant').json() == []


def test_feedback_uses_updated_brief_and_keeps_parent_frozen(client):
    from tests.test_xps_contract import study_and_spectrum, start, completed
    study = study_and_spectrum(client)
    parent = start(client, study)
    brief = {'task_id': 'updated', 'question': '专家更新后的研究问题', 'scenario': '新增化学背景'}
    assert client.put(f'/api/xps/studies/{study["id"]}/brief', json=brief).status_code == 200
    response = client.post(f'/api/xps/rounds/{parent["id"]}/feedback', json={
        'confirmed': True, 'basis': '根据新增背景核验',
        'constraints': {**parent['request']['constraints'], 'background': 'Shirley'}})
    assert response.status_code == 202, response.text
    child = completed(client, response.json()['id'])
    assert child['input_snapshot']['study']['question'] == brief['question']
    unchanged = client.get(f'/api/xps/rounds/{parent["id"]}').json()
    assert unchanged['input_snapshot']['study']['question'] == parent['input_snapshot']['study']['question']


def test_fe_report_keeps_fixed_results_and_answers_each_original_requirement(client, llm_report):
    from tests.test_xps_workbench import analyze
    identifier = open_case(client, 'fe-oxidation-05')
    brief = client.get(f'/api/xps/studies/{identifier}').json()['task_brief']
    assert brief['task_id'] == 'XPS-FE-05'
    assert len(brief['submission']) == 4
    run = analyze(client, identifier, 'fe2p')
    candidate = run['result']['candidates'][-1]
    response = client.post(f'/api/xps/studies/{identifier}/assistant', json={
        'region': 'fe2p', 'run_id': run['id'], 'candidate_id': candidate['id']})
    assert response.status_code == 200, response.text
    record = response.json()
    report = record['answer']['report_markdown']
    assert report.index('## 一、分峰分析结果') < report.index('## 二、研究问题与回答') < report.index('## 三、任务要求逐项回答')
    assert candidate['id'] in report
    group = candidate['fits']['control']['groups'][0]
    assert f'{group["center_eV"]:.3f}' in report
    assert f'{group["fraction_percent"]:.2f}' in report
    assert '实际拟合能区' in report
    assert brief['question'] in report
    for i, requirement in enumerate(brief['submission'], 1):
        assert f'### 要求 {i}\n\n{requirement}\n\n模型逐项回答 {i}' in report
    payload = json.loads(llm_report['calls'][0]['messages'][1]['content'])
    assert payload['evidence']['runs'][0]['selected_candidate_id'] == candidate['id']
    assert len(payload['evidence']['runs'][0]['candidates']) <= 8
    assert 'plot' not in payload['evidence']['runs'][0]['candidates'][0]['fits']['control']
    assert 'truth.json' not in json.dumps(payload)
    assert report.startswith(payload['fixed_fitting_results'])
    exported = client.get(f'/api/xps/studies/{identifier}/assistant/{record["id"]}/export')
    assert exported.text.startswith(report)
    before = exported.content
    brief['question'] = '修改后的另一个问题'
    client.put(f'/api/xps/studies/{identifier}/brief', json=brief)
    assert client.get(f'/api/xps/studies/{identifier}/assistant/{record["id"]}/export').content == before


def test_incomplete_submission_answers_are_rejected_and_not_saved(client, llm_report):
    identifier = open_case(client, 'fe-oxidation-05')
    llm_report['transform'] = lambda answer: {**answer, 'submission_answers': answer['submission_answers'][:-1]}
    response = client.post(f'/api/xps/studies/{identifier}/assistant', json={})
    assert response.status_code == 502
    assert 'submission' in response.json()['detail']
    assert client.get(f'/api/xps/studies/{identifier}/assistant').json() == []


def test_custom_task_requirements_replace_fe_defaults(client, llm_report):
    identifier = open_case(client, 'fe-oxidation-05')
    brief = {'task_id': 'CUSTOM', 'question': '自定义问题', 'submission': ['讨论观测范围', '解释缺少的谱区']}
    assert client.put(f'/api/xps/studies/{identifier}/brief', json=brief).status_code == 200
    record = client.post(f'/api/xps/studies/{identifier}/assistant', json={}).json()
    report = record['answer']['report_markdown']
    assert '尚无已完成的窄谱分峰结果' in report
    assert '自定义问题' in report and '解释缺少的谱区' in report
    assert '### 要求 3' not in report


def test_markdown_export_requires_model_but_numeric_exports_remain_available(client, monkeypatch):
    from tests.test_xps_workbench import analyze
    monkeypatch.delenv('DEEPSEEK_API_KEY', raising=False)
    identifier = open_case(client, 'wzr-1-sno2-interface')
    analyze(client, identifier, 'o1s', {'component_count': 1, 'background': 'Linear', 'shape': 'Gaussian'})
    response = client.get(f'/api/xps/studies/{identifier}/export?format=md')
    assert response.status_code == 503
    assert client.get(f'/api/xps/studies/{identifier}/assistant').json() == []
    assert client.get(f'/api/xps/studies/{identifier}/export?format=json').status_code == 200
    assert client.get(f'/api/xps/studies/{identifier}/export?format=csv').status_code == 200
