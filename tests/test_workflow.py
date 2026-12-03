import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import benchmark, main
from app.analysis import xps_candidates
from tests.real_data import xps_csv, xps_sample


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'DB', tmp_path / 'test.sqlite3')
    return TestClient(main.app)


def test_fitting_uses_published_signal():
    data = xps_sample()['data']
    candidates = xps_candidates(data)
    assert len(candidates) == 72
    y = np.array(data['y'])
    for candidate in candidates:
        prediction = np.array(candidate['plot']['fit'])
        assert prediction.shape == y.shape
        assert np.isfinite(prediction).all()
        expected_r2 = 1 - np.sum((prediction-y)**2) / np.sum((y-y.mean())**2)
        assert candidate['quality'] == pytest.approx(expected_r2, abs=1e-5)
        assert 0 <= candidate['value'] <= 100


def test_batch_hint_undo_export_and_persistence(client):
    # Two imports of the same published measurement have known shared identity.
    samples = []
    for index in [1, 2]:
        response = client.post('/api/import', data={
            'kind': 'XPS', 'name': f'同一公开源谱 · 导入 {index}',
            'batch': '同一公开源谱重复导入',
            'notes': '10.1038/s41467-023-41853-y Control Pb4f；同一数值源文件。'},
            files={'file': ('Control-Pb4f.csv', xps_csv())})
        assert response.status_code == 200
        samples.append(response.json())
    before = [client.get(f"/api/samples/{s['id']}").json() for s in samples]
    response = client.post(f"/api/samples/{samples[0]['id']}/hints", json={
        'kind': 'choice', 'field': '峰形', 'value': 'Asymmetric',
        'scope': 'batch', 'note': '同一源谱的参数限定测试'})
    assert response.status_code == 200
    assert len(response.json()['affected']) == 2
    after = [client.get(f"/api/samples/{s['id']}").json() for s in samples]
    for original, updated in zip(before, after):
        assert updated['summary']['counts']['active'] < original['summary']['counts']['active']
        assert all(c['choices']['峰形'] == 'Asymmetric' for c in updated['candidates'] if c['status'] == 'active')
    identifier = samples[0]['id']
    assert len(client.get(f'/api/samples/{identifier}/export').json()['applied_hints']) == 1
    assert '同一源谱的参数限定测试' in client.get(f'/api/samples/{identifier}/export?format=md').text
    hint = after[0]['applied_hints'][0]
    assert client.delete(f"/api/samples/{identifier}/hints/{hint['id']}").status_code == 200
    for original, entry in zip(before, samples):
        restored = client.get(f"/api/samples/{entry['id']}").json()
        assert restored['summary']['counts'] == original['summary']['counts']
    assert len(TestClient(main.app).get('/api/samples').json()) == 2


def test_real_import_and_invalid_inputs(client):
    content = xps_csv()
    metadata = {'kind': 'XPS', 'name': '公开源谱导入测试', 'batch': 'Control-Pb4f'}
    response = client.post('/api/import', data=metadata, files={'file': ('Control-Pb4f.csv', content)})
    assert response.status_code == 200, response.text
    result = client.get('/api/samples/' + response.json()['id']).json()
    assert len(result['candidates']) == 72
    assert result['data'] == xps_sample()['data']
    # Malformed submissions exercise rejection, not alternate experimental data.
    bad_inputs = [b'x,y\n1,2', content.replace(b'31774.1', b'nan'), content+b'\nmalformed,entry']
    for bad in bad_inputs:
        assert client.post('/api/import', data=metadata, files={'file': ('bad.csv', bad)}).status_code == 422
    entry = benchmark.manifest()['samples'][0]
    image = (benchmark.ROOT / entry['image_file']).read_bytes()
    metadata = {'kind': 'SEM', 'name': 'Zenodo 01 导入测试', 'batch': entry['batch'],
                'nm_per_pixel': str(entry['nm_per_pixel'])}
    response = client.post('/api/import', data=metadata, files={'file': ('01.png', image)})
    assert response.status_code == 200
    result = client.get('/api/samples/' + response.json()['id']).json()
    assert len(result['candidates']) == 12
    assert result['data']['pixels'] == benchmark.load_image(entry)['pixels']
    assert result['data']['nm_per_pixel'] == entry['nm_per_pixel']
    metadata['nm_per_pixel'] = '0'
    assert client.post('/api/import', data=metadata, files={'file': ('01.png', image)}).status_code == 422


def test_empty_survivors_is_explicit(client):
    response = client.post('/api/public-datasets/import')
    identifier = response.json()['imported'][0]
    for shape in ['Gaussian', 'Asymmetric']:
        assert client.post(f'/api/samples/{identifier}/hints', json={
            'kind': 'choice', 'field': '峰形', 'value': shape}).status_code == 200
    result = client.get(f'/api/samples/{identifier}').json()
    assert result['summary']['range'] is None
    assert result['summary']['counts']['active'] == 0
    assert result['summary']['groups'] == {}


def test_generated_demo_endpoint_is_removed(client):
    assert client.post('/api/demo').status_code == 404
    assert client.get('/api/samples').json() == []
