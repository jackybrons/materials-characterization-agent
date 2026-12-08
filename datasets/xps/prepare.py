"""Package the user's XPS curves, historical fits and declared reference models.

Run from the repository root. Reference templates are development priors from
these supplied tasks, not an independent validation set. No target fractions,
sample-specific energy offsets or noise parameters enter the model library.
"""
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / '参考资料/examples'
DEST = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def prepare():
    cases, templates = [], {}
    keys = {'Si 2p': 'si2p', 'Cu LMM': 'culmm', 'Cu 2p3/2': 'cu2p',
            'Fe 2p3/2 and satellites': 'fe2p', 'Ni 2p3/2 and satellites': 'ni2p',
            'S 2p': 's2p', 'Sn 3d': 'sn3d', 'Pb 4f': 'pb4f', 'I 3d': 'i3d',
            'P 2p': 'p2p', 'P 2s': 'p2s', 'S 2s': 's2s', 'O 1s': 'o1s', 'C 1s': 'c1s'}
    for input_path in sorted(SOURCE.glob('*/*/agent/input.json')):
        task = input_path.parent.parent
        config = read(input_path)
        truth = read(task/'evaluator/truth.json')
        case_dir = DEST/'cases'/task.name
        case_dir.mkdir(parents=True, exist_ok=True)
        for path in (task/'agent/data').glob('*.csv'):
            shutil.copyfile(path, case_dir/path.name)
        scans = read(task/'agent/scan_info.json') if (task/'agent/scan_info.json').exists() else {}
        regions = []
        survey_files = dict(config['initial_files'])
        region_mapping = read(task/'agent/regions.json')
        supplement = task/'agent/supplemental_regions.json'
        if supplement.exists():
            for name, files in read(supplement)['regions'].items():
                if name == '全谱':
                    survey_files.update(files)
                    continue
                region_mapping.setdefault(name, {}).update(files)
        for name, files in region_mapping.items():
            if not isinstance(files, dict): continue
            key = keys.get(name, name.lower().replace(' ', ''))
            spectra = {}
            for role, rel in files.items():
                if role not in ['control', 'target', 'reference']: continue
                spectra[role] = {'file': Path(rel).name, 'acquisition': scans.get(rel, {})}
            if spectra: regions.append({'key': key, 'label': name, 'spectra': spectra})
        source_kind = 'experimental' if task.parent.name == 'xps-exp' else 'simulated'
        title = (task/'README.md').read_text(encoding='utf-8').splitlines()[0].lstrip('# ')
        historical = []
        (case_dir/'fits').mkdir(exist_ok=True)
        for ref in truth.get('historical_fits', []):
            path = task/'evaluator'/ref['path']
            shutil.copyfile(path, case_dir/'fits'/path.name)
            historical.append({k: ref[k] for k in ['fit_id', 'role', 'region', 'notes', 'comparison_basis', 'alignment', 'component_columns']})
            historical[-1]['file'] = 'fits/'+path.name
        case = {'id': task.name, 'title': title, 'source_kind': source_kind,
                'scenario': config['scenario'], 'question': config['question'],
                'notes': config.get('measurement_notes', []),
                'labels': config.get('sample_labels', {'control': 'Control', 'target': 'Target'}),
                'regions': regions, 'surveys': {role: {'file': Path(rel).name,
                    'acquisition': scans.get(rel, {})} for role, rel in survey_files.items()},
                'historical_fits': historical,
                'split_group': truth.get('split_group', task.name),
                'source_note': '用户提供实验导出；历史拟合未经独立化学归属验证。' if source_kind == 'experimental'
                    else '用户提供模拟任务；参考模型参与了本系统开发，不能作为独立泛化测试。'}
        primary = next((k for k in ['si2p', 'culmm', 'fe2p', 'ni2p', 'pb4f', 'sn3d', 's2p', 'cu2p']
                        if any(r['key'] == k for r in regions)), regions[0]['key'])
        case['primary_region'] = primary
        for region in regions:
            key = region['key']
            if key in ['culmm', 'fe2p', 'ni2p']:
                rt = truth.get('region_truth', {}).get(region['label'])
                if rt:
                    peaks = rt['nuisance']['control']['state_peaks']
                    states = []
                    for label, state_peaks in zip(truth['states'], peaks):
                        total = sum(p['fraction_of_total_zero_loss_area'] for p in state_peaks)
                        states.append({'label': label, 'peaks': [
                            [p['nominal_center_eV'], p['reference_width_parameter_eV'],
                             p['fraction_of_total_zero_loss_area']/total, p['gl_fraction']] for p in state_peaks]})
                    templates[key] = {'states': states, 'shape': 'GL-product',
                        'source': '供给模拟任务声明的文献参考模型；只提取名义峰位、峰宽及态内相对权重。',
                        'references': truth['references']}
                    region['reference_model'] = key
            if key == 'si2p': region['reference_model'] = 'si2p'
            if key == 'cu2p': region['reference_model'] = 'cu2p-overlap'
            if task.name == 's-chemical-state-overlap-01' and key == 's2p':
                region['reference_model'] = 's2p-overlap'
        write(case_dir/'case.json', case)
        evaluation = DEST/'evaluation'/task.name
        evaluation.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(task/'evaluator/truth.json', evaluation/'truth.json')
        cases.append({k: case[k] for k in ['id', 'title', 'source_kind', 'primary_region', 'split_group', 'source_note']})
    templates['si2p'] = {'shape': 'Lorentzian', 'source': '供给 SiO₂/Si 两态任务；分裂约0.60 eV，支峰面积比0.5。',
        'states': [{'label': 'Si(0) 型参考', 'peaks': [[99.229, .84, 2/3, 0], [99.829, .84, 1/3, 0]]},
                   {'label': 'Si(IV) 型参考', 'peaks': [[103.029, 1.3, 2/3, 0], [103.629, 1.3, 1/3, 0]]}]}
    for key, center, split, labels in [('cu2p-overlap', 932.6, 0, ['Cu(0) 型', 'Cu(I) 型']),
                                      ('s2p-overlap', 162.526, 1.099, ['示意环境 A', '示意环境 B'])]:
        peaks = [[center, 1.1, 1 if not split else 2/3, .8 if not split else 1]]
        if split: peaks.append([center+split, 1.1, 1/3, 1])
        templates[key] = {'shape': 'GL-product', 'source': '供给任务的完全重叠示意模型；不得推广为所有同元素化学态都重叠。',
                          'states': [{'label': label, 'peaks': peaks} for label in labels]}
    write(DEST/'reference-models.json', templates)
    write(DEST/'catalog.json', {'version': '2026-12-05', 'cases': cases})
    print(f'Packaged {len(cases)} XPS tasks and {len(templates)} reference models into {DEST}')


if __name__ == '__main__': prepare()
