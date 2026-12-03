"""Small, reproducible candidate engines. All quantitative results derive from input data."""
import base64
import io
import itertools
import math

import numpy as np
from PIL import Image
from scipy import ndimage, optimize


def image_uri(array):
    stream = io.BytesIO()
    Image.fromarray(array.astype('uint8')).save(stream, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(stream.getvalue()).decode()


def profile(x, center, width, shape):
    z = (x - center) / width
    gaussian = np.exp(-4 * np.log(2) * z ** 2)
    lorentz = 1 / (1 + 4 * z ** 2)
    if shape == 'Gaussian':
        return gaussian
    if shape == 'Lorentzian':
        return lorentz
    symmetric = .7 * gaussian + .3 * lorentz
    if shape == 'Asymmetric':
        # Empirical high-binding-energy tail, not a Doniach-Sunjic line shape.
        return .8 * symmetric + .2 / (1 + 4 * ((x - center - .45 * width) / (1.5 * width)) ** 2)
    return symmetric


def xps_candidates(data, plans=None):
    x, y = np.array(data['x']), np.array(data['y'])
    edge = max(3, len(x) // 25)
    linear = np.linspace(np.median(y[:edge]), np.median(y[-edge:]), len(x))
    backgrounds = {'Linear': linear, 'Constant': np.full_like(y, min(np.median(y[:edge]), np.median(y[-edge:])))}
    # Iterative Shirley integral background, with endpoint intensities fixed.
    bg = linear.copy()
    for _ in range(30):
        signal = np.maximum(y - bg, 0)
        integral = np.r_[0, np.cumsum((signal[:-1] + signal[1:]) * np.diff(x) / 2)]
        update = linear[0] + (linear[-1] - linear[0]) * integral / max(integral[-1], 1e-12)
        bg = .5 * bg + .5 * update
    backgrounds['Shirley'] = bg
    candidates = []
    for background, shape, width, count in (plans if plans is not None else itertools.product(backgrounds, ['Gaussian', 'Lorentzian', 'Pseudo-Voigt', 'Asymmetric'], [.8, 1.3], [1, 2, 3])):
        baseline = backgrounds[background]
        centers = [136.8, 138.4, 139.3][:count]
        def basis(shift):
            return np.array([profile(x, c + shift, width, shape) + .75 * profile(x, c + shift + 4.86, width, shape) for c in centers]).T
        def objective(shift):
            matrix = basis(shift)
            amps = optimize.nnls(matrix, y - baseline)[0]
            return np.sum((matrix @ amps + baseline - y) ** 2)
        fit = optimize.minimize_scalar(objective, bounds=(-.55, .55), method='bounded')
        matrix = basis(fit.x)
        amplitudes = optimize.nnls(matrix, y - baseline)[0]
        components = (matrix * amplitudes).T
        prediction = components.sum(axis=0) + baseline
        areas = np.trapezoid(components, x, axis=1)
        fraction = 100 * float(areas[1:].sum() / max(areas.sum(), 1e-12))
        r2 = 1 - float(np.sum((prediction - y) ** 2) / max(np.sum((y - y.mean()) ** 2), 1e-12))
        reasons = []
        if areas.sum() <= 0:
            reasons.append('未检出正峰面积，无法定量')
        if abs(fit.x) > .53:
            reasons.append('峰位偏移达到搜索边界 ±0.55 eV，请核对荷电校正或谱区')
        candidates.append(dict(id=f'P{len(candidates)+1:03}', choices={'背景': background, '峰形': shape, '半高宽': str(width), '组分数': str(count)}, value=round(fraction, 3), quality=round(r2, 5), rules=reasons, parameters={'shift_eV': round(float(fit.x), 4), 'split_eV': 4.86, 'area_ratio': .75}, plot={'fit': prediction.round(5).tolist(), 'background': baseline.round(5).tolist(), 'components': components.round(5).tolist()}))
    return candidates


def sem_regions(data, threshold, minimum, exclude_edge):
    gray = np.array(data['pixels'], dtype=float)
    smooth = ndimage.gaussian_filter(gray, .8)
    mask = smooth > np.percentile(smooth, threshold)
    labels, _ = ndimage.label(mask)
    edge_labels = set(np.r_[labels[0], labels[-1], labels[:, 0], labels[:, -1]]) if exclude_edge else set()
    sizes = np.bincount(labels.ravel())
    valid = [i for i in range(1, len(sizes)) if sizes[i] >= minimum and i not in edge_labels]
    return labels, sizes, valid


def sem_candidates(data, plans=None):
    gray = np.array(data['pixels'], dtype=float)
    candidates = []
    for threshold, minimum, exclude_edge in (plans if plans is not None else itertools.product([35, 50, 65], [16, 48], [False, True])):
        labels, sizes, valid = sem_regions(data, threshold, minimum, exclude_edge)
        diameters = [2 * math.sqrt(sizes[i] / math.pi) * data['nm_per_pixel'] for i in valid]
        reasons = [] if len(valid) >= 5 else ['有效区域少于 5 个，当前视野不足以进行稳定统计']
        if any(sizes[i] > gray.size * .3 for i in valid):
            reasons.append('存在占视野超过 30% 的连通区域，可能发生晶界合并')
        rgb = np.repeat(gray[:, :, None], 3, axis=2)
        kept = np.isin(labels, valid)
        boundary = kept & (ndimage.maximum_filter(labels, 3) != ndimage.minimum_filter(labels, 3))
        rgb[boundary] = [25, 160, 132]
        mean = float(np.mean(diameters)) if diameters else 0
        candidates.append(dict(id=f'P{len(candidates)+1:03}', choices={'阈值分位': str(threshold), '最小像素': str(minimum), '边缘区域': '排除' if exclude_edge else '保留'}, value=round(mean, 2), quality=None, rules=reasons, parameters={'region_count': len(valid), 'diameters_nm': np.round(diameters, 2).tolist()}, plot={'overlay': image_uri(rgb)}))
    return candidates


def matches(candidate, hint):
    if hint['kind'] == 'choice':
        return candidate['choices'].get(hint['field']) == hint['value']
    return candidate['value'] <= float(hint['value'])


def summarize(sample, candidates, hints):
    for c in candidates:
        c['hint_reasons'] = [h['label'] for h in hints if not matches(c, h)]
        c['status'] = 'rule' if c['rules'] else 'hint' if c['hint_reasons'] else 'active'
    active = [c for c in candidates if c['status'] == 'active']
    values = [c['value'] for c in active]
    step = 10 if sample['kind'] == 'XPS' else 100
    def group_index(value):
        return math.floor((min(value,100-1e-9) if sample['kind']=='XPS' else value)/step)
    groups = {}
    for c in active:
        key = group_index(c['value']) * step
        label = f'{key}–{key+step}'
        groups[label] = groups.get(label, 0) + 1
    impacts = []
    questions = []
    fields = candidates[0]['choices'] if candidates else {}
    for field in fields:
        options = sorted({c['choices'][field] for c in candidates})
        means = []
        for option in options:
            subset = [c['value'] for c in active if c['choices'][field] == option]
            means.append({'option': option, 'mean': round(float(np.mean(subset)), 2) if subset else None, 'count': len(subset)})
        populated = [m['mean'] for m in means if m['mean'] is not None]
        spread = max(populated) - min(populated) if populated else 0
        impacts.append({'field': field, 'spread': round(spread, 2), 'options': means})
        # Expected reduction of conclusion-bin entropy, uniform over surviving candidates.
        def entropy(items):
            if not items:
                return 0
            bins = np.array([group_index(c['value']) for c in items])
            probabilities = np.unique(bins, return_counts=True)[1] / len(items)
            return float(-np.sum(probabilities * np.log2(probabilities)))
        gain = entropy(active) - sum(len(subset) / max(len(active), 1) * entropy(subset) for option in options for subset in [[c for c in active if c['choices'][field] == option]])
        if len([m for m in means if m['count']]) > 1 and gain > 1e-9:
            questions.append({'field': field, 'options': [m['option'] for m in means if m['count']], 'gain': round(gain, 4), 'text': f'已有证据是否能限定「{field}」的选择？'})
    return {'counts': {s: sum(c['status'] == s for c in candidates) for s in ['active', 'rule', 'hint']}, 'range': [min(values), max(values)] if values else None, 'groups': groups, 'impacts': sorted(impacts, key=lambda a: -a['spread']), 'questions': sorted(questions, key=lambda a: -a['gain'])}


def diagnosis(sample):
    if sample['kind'] == 'XPS':
        return [{'category': '样品性质', 'title': '样品中存在混合铅化学态', 'evidence': '当前仅有 Pb 4f 窄谱；额外组分也可能补偿峰形误差，尚不能确认化学态。', 'test': '补测全谱及 O 1s / I 3d，与制备信息共同核对。'}, {'category': '测量过程', 'title': 'X 射线照射诱导铅还原', 'evidence': '尚未导入照射时间序列，无法确认或排除此解释。', 'test': '在新位置缩短采集时间，再连续扫描，比较金属态面积的变化。'}, {'category': '校准与模型', 'title': '荷电偏移或峰形不匹配', 'evidence': '系统以固定分裂能、面积比和经验峰形拟合，需核对参考峰及残差。', 'test': '测量能量标准样品，比较其他谱区的同向偏移，并核对不对称峰形。'}]
    return [{'category': '样品性质', 'title': '表面区域尺寸存在真实差异', 'evidence': '连通亮区不一定对应晶体学晶粒，当前无取向或成分证据。', 'test': '补充多个视野，必要时结合 EBSD / EDS 核对区域归属。'}, {'category': '仪器与取样', 'title': '荷电、模糊或晶界对比度改变分割', 'evidence': '阈值分割依赖灰度；亮暗不能直接判定为不同物相。', 'test': '降低束流并调焦，在新位置复测，比较不同加速电压下边界。'}]
