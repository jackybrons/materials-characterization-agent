import httpx
import numpy as np

from app.xps import assistant, discovery
from app.xps_fitting import _solve_one
from tests.test_xps_workbench import client


def test_search_and_extract(client, monkeypatch):
    quote = 'Sn 3d5/2 at 486.6 eV'

    def get(self, url, **kwargs):
        request = httpx.Request('GET', url)
        if 'openalex' in url:
            assert kwargs['params']['search'] == 'SnO2 XPS "Sn 3d"'
            index = {word: [i] for i, word in enumerate(quote.split())}
            return httpx.Response(200, request=request, json={'results': [
                dict(id='https://openalex.org/W1', title='SnO2', abstract_inverted_index=index)]})
        if 'thermofisher' in url:
            raise httpx.ReadTimeout('timeout')
        return httpx.Response(200, request=request, text=f'<main>{quote}</main>')

    def extract(system, packet, key):
        assert key == 'test' and packet['sources'][0]['text'] == quote
        row = dict(source=0, quote=quote, title='Sn', applicability='SnO2', action='尝试主峰',
                   reference='未知', quantity='center', value=486.6)
        return {'drafts': [row, dict(row, value=487), dict(row, source=9),
                           dict(row, quote='unverified 486.6 eV')]}, {}

    monkeypatch.setattr(httpx.Client, 'get', get)
    monkeypatch.setattr(assistant, 'deepseek_json', extract)
    response = client.post('/api/xps/literature/search', headers={'X-Deepseek-Key': 'test'},
                           json=dict(material='SnO2', region='sn3d', extract=True))
    assert response.status_code == 200
    result = response.json()
    assert len(result['sources']) == 2 and len(result['warnings']) == 2
    assert [d['constraints'] for d in result['drafts']] == [
        {'model': 'generic', 'initial_centers': [486.6]}]


def test_initial_center_adds_start_without_locking_peak():
    x = np.linspace(526, 537, 120)
    data = dict(x=x, y=1+np.exp(-((x-530)/.6)**2))
    args = (data, 'o1s', 'Constant', 'Gaussian', 1)
    baseline = _solve_one(*args, {})
    trial = _solve_one(*args, {'initial_centers': [532.0]})
    attempts = trial['metrics']['attempts']
    assert len(attempts) == 2*len(baseline['metrics']['attempts'])
    assert attempts[-1]['initial'][1] == 532
    assert trial['metrics']['rmse'] < .001
