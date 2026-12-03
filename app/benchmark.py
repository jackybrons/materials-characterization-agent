"""Offline evaluation on the fixed public SEM subset; never writes workspace records."""
import argparse
import itertools
import json
from pathlib import Path

import numpy as np
from PIL import Image

from .analysis import sem_regions


ROOT = Path(__file__).resolve().parent.parent / 'datasets/benchmarks'


def manifest():
    return json.loads((ROOT / 'perovskite/manifest.json').read_text(encoding='utf-8'))


def load_image(entry):
    pixels = np.array(Image.open(ROOT / entry['image_file']).convert('L'))
    return {'pixels': pixels.tolist(), 'width': pixels.shape[1],
            'height': pixels.shape[0], 'nm_per_pixel': entry['nm_per_pixel']}


def foreground_metrics(prediction, reference):
    prediction, reference = np.asarray(prediction, dtype=bool), np.asarray(reference, dtype=bool)
    if prediction.shape != reference.shape:
        raise ValueError('Prediction and reference must have the same pixel grid')
    intersection = int(np.count_nonzero(prediction & reference))
    union = int(np.count_nonzero(prediction | reference))
    total = int(prediction.sum() + reference.sum())
    return {'iou': intersection / union if union else 1.0,
            'dice': 2 * intersection / total if total else 1.0,
            'predicted_foreground_pixels': int(prediction.sum()),
            'reference_foreground_pixels': int(reference.sum())}


def evaluate():
    dataset = manifest()
    rows = []
    for entry in dataset['samples']:
        data = load_image(entry)
        reference = np.isin(np.array(Image.open(ROOT / entry['reference_file'])), dataset['evaluation_foreground_values'])
        for threshold, minimum, exclude_edge in itertools.product([35, 50, 65], [16, 48], [False, True]):
            labels, _, valid = sem_regions(data, threshold, minimum, exclude_edge)
            rows.append({
                'dataset_id': entry['dataset_id'], 'threshold_percentile': threshold,
                'minimum_pixels': minimum, 'exclude_edge': exclude_edge,
                'region_count': len(valid),
                **foreground_metrics(np.isin(labels, valid), reference),
            })
    summaries = []
    for threshold, minimum, edge in itertools.product([35, 50, 65], [16, 48], [False, True]):
        selected = [r for r in rows if (r['threshold_percentile'], r['minimum_pixels'], r['exclude_edge']) == (threshold, minimum, edge)]
        summaries.append({'threshold_percentile': threshold, 'minimum_pixels': minimum,
                          'exclude_edge': edge, 'image_count': len(selected),
                          'mean_iou': float(np.mean([r['iou'] for r in selected])),
                          'mean_dice': float(np.mean([r['dice'] for r in selected]))})
    return {'dataset': dataset['version'], 'sample_count': len(dataset['samples']),
            'target': '原始 ABO₃ / PbI₂ 标注（值 1 / 2）并集的材料前景覆盖；不是物相识别或逐晶粒准确率。',
            'scope': dataset['purpose'],
            'aggregation': '逐图计算后按固定参数取宏平均；报告全部参数，不按参考掩膜逐图挑最优。',
            'parameters': summaries, 'results': rows}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('tmp/benchmark-results.json'))
    args = parser.parse_args()
    report = evaluate()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f"Evaluated {report['sample_count']} SEM images / {len(report['results'])} plans: {args.output}")
