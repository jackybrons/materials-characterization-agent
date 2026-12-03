import json

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app import benchmark, main
from app.analysis import sem_candidates, sem_regions


def test_foreground_metrics_use_overlap_not_region_count():
    metrics = benchmark.foreground_metrics([[1, 1], [0, 0]], [[1, 0], [1, 0]])
    assert metrics['iou'] == pytest.approx(1 / 3)
    assert metrics['dice'] == .5
    assert benchmark.foreground_metrics([[0]], [[0]])['iou'] == 1
    with pytest.raises(ValueError):
        benchmark.foreground_metrics([[1]], [[1, 0]])


def test_fixed_standard_subset_and_search_preserve_expert_work(tmp_path, monkeypatch):
    monkeypatch.setattr(main, 'DB', tmp_path / 'benchmark.sqlite3')
    client = TestClient(main.app)
    manifest = client.get('/api/test-datasets').json()
    assert manifest['source_annotation_count'] == 86
    assert len(manifest['samples']) == 6
    assert len({s['batch'] for s in manifest['samples']}) == 6
    response = client.post('/api/test-datasets/import')
    assert response.status_code == 200, response.text
    result = response.json()
    assert (result['xps_count'], result['sem_count']) == (5, 6)
    sem_id = result['imported'][5]
    hint = client.post(f'/api/samples/{sem_id}/hints', json={
        'kind': 'choice', 'field': '阈值分位', 'value': '50', 'scope': 'sample', 'note': '回归复核'})
    assert hint.status_code == 200
    assert client.post('/api/test-datasets/import').json() == result
    sample = client.get(f'/api/samples/{sem_id}').json()
    assert len(sample['hints']) == 1
    assert sample['provenance']['doi'] == '10.5281/zenodo.21263625'
    assert sample['data']['nm_per_pixel'] == pytest.approx(1000 / 90)
    assert len(sample['candidates']) == 12
    # Dataset has image-level identity only: do not auto-associate XPS evidence.
    assert sample.get('specimen_id') is None
    assert sample.get('evidence', []) == []
    search = client.post(f'/api/samples/{sem_id}/search', json={'budget': 3, 'seed': 42})
    assert search.status_code == 200
    assert all(c['choices']['阈值分位'] == '50' for c in search.json()['candidates'])
    exported = client.get(f'/api/samples/{sem_id}/export').json()
    assert exported['reference_file'] == manifest['samples'][0]['reference_file']
    # A dataset collection is not evidence of a shared experimental batch.
    client.post(f'/api/samples/{sem_id}/hints', json={
        'kind': 'choice', 'field': '最小像素', 'value': '48', 'scope': 'batch', 'note': '批次隔离测试'})
    other = client.get(f"/api/samples/{result['imported'][6]}").json()
    assert other['applied_hints'] == []


def test_reference_grid_and_engine_are_the_same():
    dataset = benchmark.manifest()
    for entry in dataset['samples']:
        data = benchmark.load_image(entry)
        labels = np.array(Image.open(benchmark.ROOT / entry['reference_file']))
        assert labels.shape == np.array(data['pixels']).shape == (512, 512)
        assert set(np.unique(labels)) <= {0, 1, 2, 3}
        assert np.any(labels == 1) and np.any(labels == 2)
        annotation = json.loads((benchmark.ROOT / entry['annotation_file']).read_text(encoding='utf-8'))
        assert annotation['imageWidth'] == 1024
        assert entry['provenance']['crop_bbox_xyxy'] == [0, 0, 512, 512]
    data = benchmark.load_image(dataset['samples'][0])
    labels, _, valid = sem_regions(data, 50, 16, True)
    candidate = sem_candidates(data, [(50, 16, True)])[0]
    assert candidate['parameters']['region_count'] == len(valid)
    assert np.isin(labels, valid).shape == (512, 512)


def test_offline_report_covers_all_fixed_plans():
    report = benchmark.evaluate()
    assert report['sample_count'] == 6
    assert len(report['results']) == 72
    assert len(report['parameters']) == 12
    assert all(p['image_count'] == 6 for p in report['parameters'])
    assert all(0 <= r['iou'] <= 1 and 0 <= r['dice'] <= 1 for r in report['results'])
