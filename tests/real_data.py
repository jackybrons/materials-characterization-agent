"""Shared fixtures read published measurements; no generated experimental signals."""
import copy
import json

import numpy as np

from app.main import ROOT


def xps_sample():
    manifest = json.loads((ROOT / 'datasets/public/manifest.json').read_text(encoding='utf-8'))
    sample = copy.deepcopy(next(s for s in manifest['samples'] if s['dataset_id'] == 's41467-023-41853-y:Control'))
    order = np.argsort(sample['data']['x'])
    sample['data'] = {key: np.array(sample['data'][key])[order].tolist() for key in ['x', 'y']}
    return sample


def xps_csv():
    return (ROOT / 'datasets/public/s41467-023-41853-y/Control-Pb4f.csv').read_bytes()
