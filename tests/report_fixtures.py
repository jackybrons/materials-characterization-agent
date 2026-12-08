"""Deterministic model responses for report composition and export tests."""
import httpx
import pytest

from app.xps import assistant


def report_client(state):
    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def post(self, url, headers, json):
            state['calls'].append(json)
            packet = __import__('json').loads(json['messages'][1]['content'])['evidence']
            answer = {'summary': '基于本轮分峰结果回答任务。', 'constraints': None,
                      'rationale': '采用当前轮次的数值结果。', 'missing_evidence': [],
                      'question_answer': '模型对研究问题的回答：'+packet['brief']['question'],
                      'submission_answers': [{'index': i, 'answer': f'模型逐项回答 {i}：'+requirement}
                                             for i, requirement in enumerate(packet['brief']['submission'], 1)]}
            if state['transform']:
                answer = state['transform'](answer)
            return httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {
                'content': __import__('json').dumps(answer, ensure_ascii=False)}}]})

    return FakeClient


@pytest.fixture()
def llm_report(monkeypatch):
    state = {'calls': [], 'transform': None}

    monkeypatch.setattr(assistant.httpx, 'Client', report_client(state))
    monkeypatch.setenv('DEEPSEEK_API_KEY', 'report-test-key')
    return state
