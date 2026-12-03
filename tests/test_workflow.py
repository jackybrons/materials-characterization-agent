import io

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import main
from app.analysis import xps_candidates, profile


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'DB', tmp_path / 'test.sqlite3')
    return TestClient(main.app)


def test_fitting_uses_input_signal():
    x = np.linspace(132, 148, 200)
    def spectrum(oxidized):
        y = np.full_like(x, 50)
        for center, amplitude in [(136.8, 1000 * (1 - oxidized)), (138.4, 1000 * oxidized)]:
            y += amplitude * (profile(x, center, .8, 'Gaussian') + .75 * profile(x, center + 4.86, .8, 'Gaussian'))
        return xps_candidates({'x': x.tolist(), 'y': y.tolist()})
    pure, mixed = spectrum(0), spectrum(.3)
    def target(candidates):
        return next(c for c in candidates if c['choices'] == {'背景':'Constant', '峰形':'Gaussian', '半高宽':'0.8', '组分数':'2'})
    assert target(pure)['value'] < .1
    assert target(mixed)['value'] == pytest.approx(30, abs=.2)
    assert target(mixed)['quality'] > .999
    assert len(mixed) == 72


def test_batch_hint_undo_export_and_persistence(client):
    assert client.post('/api/demo').status_code == 200
    samples = client.get('/api/samples').json()
    assert len(samples) == 3
    # Demo loading is idempotent, so existing review work remains intact.
    client.post('/api/demo')
    assert len(client.get('/api/samples').json()) == 3
    xps = [s for s in samples if s['kind'] == 'XPS']
    before = [client.get(f"/api/samples/{s['id']}").json() for s in xps]
    response = client.post(f"/api/samples/{xps[0]['id']}/hints", json={'kind':'choice','field':'峰形','value':'Asymmetric','scope':'batch','note':'金属样品经验'})
    assert response.status_code == 200
    assert len(response.json()['affected']) == 2
    after = [client.get(f"/api/samples/{s['id']}").json() for s in xps]
    for original, updated in zip(before, after):
        assert updated['summary']['counts']['active'] < original['summary']['counts']['active']
        assert all(c['choices']['峰形'] == 'Asymmetric' for c in updated['candidates'] if c['status'] == 'active')
    identifier = xps[0]['id']
    payload = client.get(f'/api/samples/{identifier}/export').json()
    assert len(payload['applied_hints']) == 1
    assert '金属样品经验' in client.get(f'/api/samples/{identifier}/export?format=md').text
    hint = after[0]['applied_hints'][0]
    assert client.delete(f"/api/samples/{identifier}/hints/{hint['id']}").status_code == 200
    for original, s in zip(before, xps):
        restored = client.get(f"/api/samples/{s['id']}").json()
        assert restored['summary']['counts'] == original['summary']['counts']
    # A new client reads the same SQLite state.
    assert TestClient(main.app).get('/api/samples').json() == samples


def test_real_import_and_invalid_inputs(client):
    x = np.linspace(132, 148, 160)
    y = 50 + 1000 * (profile(x, 136.8, 1, 'Gaussian') + .75 * profile(x, 141.66, 1, 'Gaussian'))
    csv = 'energy,intensity\n' + '\n'.join(f'{a},{b}' for a,b in zip(x[::-1],y[::-1]))
    metadata = {'kind':'XPS','name':'实测导入测试','batch':'test'}
    response = client.post('/api/import', data=metadata, files={'file':('lead.csv',csv.encode())})
    assert response.status_code == 200, response.text
    result = client.get('/api/samples/' + response.json()['id']).json()
    assert len(result['candidates']) == 72
    assert result['data']['x'] == sorted(result['data']['x'])
    for bad in ['x,y\n1,2', 'x,y\n' + '\n'.join(f'{a},nan' for a in x), csv + '\nmalformed,entry']:
        assert client.post('/api/import', data=metadata, files={'file':('bad.csv',bad.encode())}).status_code == 422
    image = np.zeros((64,64),dtype='uint8')
    for row in [6,24,42]:
        for column in [6,24,42]:
            image[row:row+10,column:column+10] = 200
    stream = io.BytesIO(); Image.fromarray(image).save(stream, format='PNG')
    metadata = {'kind':'SEM','name':'区域测试','batch':'images','nm_per_pixel':'2'}
    response = client.post('/api/import', data=metadata, files={'file':('regions.png',stream.getvalue())})
    assert response.status_code == 200
    result = client.get('/api/samples/' + response.json()['id']).json()
    assert len(result['candidates']) == 12
    assert any(c['parameters']['region_count'] == 9 for c in result['candidates'])
    assert result['data']['nm_per_pixel'] == 2
    metadata['nm_per_pixel'] = '0'
    assert client.post('/api/import', data=metadata, files={'file':('regions.png',stream.getvalue())}).status_code == 422


def test_empty_survivors_is_explicit(client):
    client.post('/api/demo')
    identifier = client.get('/api/samples').json()[0]['id']
    for shape in ['Gaussian','Asymmetric']:
        assert client.post(f'/api/samples/{identifier}/hints', json={'kind':'choice','field':'峰形','value':shape}).status_code == 200
    result = client.get(f'/api/samples/{identifier}').json()
    assert result['summary']['range'] is None
    assert result['summary']['counts']['active'] == 0
    assert result['summary']['groups'] == {}
