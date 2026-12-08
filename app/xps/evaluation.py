"""Post-fit answer comparisons; these answers never enter candidate search."""
import numpy as np
from scipy.optimize import linear_sum_assignment


def curve_components(x, components, labels=None):
    """Measure background-subtracted curves over the supplied evaluation window."""
    x = np.asarray(x)
    order = np.argsort(x)
    x = x[order]
    curves = [np.asarray(c)[order] for c in components]
    areas = [float(np.trapezoid(c, x)) for c in curves]
    total = sum(areas)
    rows = []
    for i, (curve, area) in enumerate(zip(curves, areas)):
        peak = int(np.argmax(curve))
        half = curve[peak] / 2
        above = np.flatnonzero(curve >= half)
        width = None
        # A cropped peak or a multi-branch envelope has no single measured FWHM.
        if (len(above) and curve[peak] > 0 and above[0] > 0 and above[-1] < len(x)-1
                and np.all(np.diff(above) == 1)):
            lo, hi = above[0], above[-1]
            left = np.interp(half, curve[lo-1:lo+1], x[lo-1:lo+1])
            right = np.interp(half, curve[hi:hi+2][::-1], x[hi:hi+2][::-1])
            width = float(right-left)
        rows.append({'label': labels[i] if labels else f'人工峰 {i+1}',
                     'peak_eV': float(x[peak]), 'fwhm_eV': width, 'area': area,
                     'fraction_percent': 100*area/total if total > 0 else None})
    return rows


def compare_manual(fit, reference, energy_shift=0, split=0):
    plot = fit['plot']
    x = np.asarray(reference['x']) + energy_shift
    px = np.asarray(plot['x'])
    pairs = [(i, int(np.argmin(abs(px-v)))) for i, v in enumerate(x)
             if np.min(abs(px-v)) < 1e-4]
    answer = {'answer_type': 'manual', 'source': reference['file'],
              'reference_id': reference['fit_id'], 'notes': reference['notes'],
              'answer_components': curve_components(x, reference['components']),
              'answer_count': len(reference['components'])}
    if len(pairs) < 3:
        return {**answer, 'status': 'not_comparable', 'message': '答案与当前拟合没有足够的相同采样点。'}
    a, b = np.asarray(pairs).T
    observed = np.asarray(reference['observed'])[a]
    original = np.asarray(plot['observed'])[b]
    if np.max(abs(observed-original)) > max(.1, float(np.max(abs(original)))*1e-5):
        return {**answer, 'status': 'not_comparable',
                'message': '该人工答案使用的观测曲线与当前原始谱不同（例如历史平滑曲线），仅展示答案参数，不混算误差。'}
    common_x = x[a]
    predicted = np.asarray(plot['fit'])[b]
    expected = np.asarray(reference['fit'])[a]
    system = curve_components(common_x, [np.asarray(c)[b] for c in plot['components']],
                              [g['label'] for g in fit['groups']])
    manual = curve_components(common_x, [np.asarray(c)[a] for c in reference['components']])
    matches = []
    if len(system) == len(manual) and not split:
        cost = np.abs(np.subtract.outer([r['peak_eV'] for r in system], [r['peak_eV'] for r in manual]))
        si, mi = linear_sum_assignment(cost)
        for s, m in zip(si, mi):
            actual, target = system[s], manual[m]
            matches.append({'system_label': actual['label'], 'answer_label': target['label'],
                            'peak_error_eV': actual['peak_eV']-target['peak_eV'],
                            'fraction_error_pp': actual['fraction_percent']-target['fraction_percent']
                            if actual['fraction_percent'] is not None and target['fraction_percent'] is not None else None,
                            'fwhm_error_eV': actual['fwhm_eV']-target['fwhm_eV']
                            if actual['fwhm_eV'] is not None and target['fwhm_eV'] is not None else None})
    return {**answer, 'status': 'compared', 'matched_points': len(a), 'analysis_points': len(px),
            'system_count': len(system), 'count_matches': len(system) == len(manual),
            'system_rmse': float(np.sqrt(np.mean((original-predicted)**2))),
            'answer_rmse': float(np.sqrt(np.mean((original-expected)**2))),
            'curve_rmse': float(np.sqrt(np.mean((predicted-expected)**2))),
            'system_components': system, 'answer_components': manual, 'matches': matches,
            'curves': {'x': common_x.tolist(), 'observed': original.tolist(),
                       'fit': predicted.tolist(), 'answer': expected.tolist()},
            'message': '人工分峰作为本次测试答案。参数由共同采样窗口内的扣背景曲线计算；峰顶按采样点取值，面积在该窗口内归一化。'
                       + (' 按峰顶位置一对一匹配，差值为系统减答案。' if matches else
                          ' 峰数不同或包含双峰组，分别列出参数，不强行进行组分配对。')}
