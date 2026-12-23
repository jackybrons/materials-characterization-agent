"""Constrained multi-region XPS fitting with inspectable expert constraints.

This engine never reads evaluation labels. Generic groups represent spectral
components, not automatically established chemical species. Declared reference
envelopes can support state-template comparisons when they are distinguishable.
"""
import csv
import copy
import io
import json
from pathlib import Path

import numpy as np
from scipy import optimize, signal
from .xps.diagnostics import aicc as compute_aicc, diagnose, measure, weak_signal
from .xps.selection import select, digest
from .xps.solver import fit_cached, Cancelled, fit_budget_context
from .xps.space import build_space
from .xps.search import search_models, BudgetExhausted

ROOT = Path(__file__).resolve().parents[1]
MODELS = json.loads((ROOT/'datasets/xps/reference-models.json').read_text(encoding='utf-8'))
REGIONS = {
    'au4f': {'label':'Au 4f', 'split':3.67, 'ratio':.75, 'centers':[84], 'bounds':[81,87]},
    'ru3p': {'label':'Ru 3p₃/₂', 'split':0, 'ratio':0, 'centers':[461,463], 'bounds':[455,470]},
    'co2p': {'label':'Co 2p 与卫星', 'split':0, 'ratio':0, 'centers':[780,786,796], 'bounds':[775,810]},
    'zn2p': {'label':'Zn 2p₃/₂', 'split':0, 'ratio':0, 'centers':[1021.5,1023], 'bounds':[1017,1028]},
    'znlmm': {'label':'Zn LMM', 'split':0, 'ratio':0, 'centers':[494.5,498], 'bounds':[488,507]},
    'pb4f': {'label': 'Pb 4f', 'split': 4.86, 'ratio': .75, 'centers': [136.8, 138.4, 139.3], 'bounds': [135, 141]},
    'si2p': {'label': 'Si 2p', 'split': .60, 'ratio': .5, 'centers': [99.23, 103.03], 'bounds': [97, 105]},
    'sn3d': {'label': 'Sn 3d', 'split': 8.41, 'ratio': 2/3, 'centers': [486.6, 487.5], 'bounds': [483, 490]},
    'i3d': {'label': 'I 3d', 'split': 11.5, 'ratio': 2/3, 'centers': [619.2, 620.2], 'bounds': [615, 623]},
    's2p': {'label': 'S 2p', 'split': 1.18, 'ratio': .5, 'centers': [162, 164, 168], 'bounds': [158, 171]},
    'p2p': {'label': 'P 2p', 'split': .84, 'ratio': .5, 'centers': [132.5, 134], 'bounds': [128, 137]},
    'o1s': {'label': 'O 1s', 'split': 0, 'ratio': 0, 'centers': [530, 531.5, 533], 'bounds': [526, 537]},
    'c1s': {'label': 'C 1s', 'split': 0, 'ratio': 0, 'centers': [284.8, 286.3, 288.5], 'bounds': [281, 292]},
    'p2s': {'label': 'P 2s', 'split': 0, 'ratio': 0, 'centers': [185, 189], 'bounds': [180, 194]},
    's2s': {'label': 'S 2s', 'split': 0, 'ratio': 0, 'centers': [229, 233], 'bounds': [225, 239]},
    'cu2p': {'label': 'Cu 2p₃/₂', 'split': 0, 'ratio': 0, 'centers': [932.6, 934.5], 'bounds': [929, 937]},
    'culmm': {'label': 'Cu LMM', 'split': 0, 'ratio': 0, 'centers': [568, 573], 'bounds': [560, 579]},
    'fe2p': {'label': 'Fe 2p₃/₂ 与卫星', 'split': 0, 'ratio': 0, 'centers': [709, 711, 719], 'bounds': [705, 723]},
    'ni2p': {'label': 'Ni 2p₃/₂ 与卫星', 'split': 0, 'ratio': 0, 'centers': [854, 856, 862], 'bounds': [850, 868]},
}


def parse_spectrum(content):
    text = content.decode('utf-8-sig') if isinstance(content, bytes) else content
    rows = list(csv.reader(io.StringIO(text), delimiter='\t' if '\t' in text.splitlines()[0] else ',')) if text.strip() else []
    points = []
    for index, row in enumerate(rows):
        if not row or not any(v.strip() for v in row): continue
        if len(row) != 2: raise ValueError(f'第 {index+1} 行需要结合能和强度两列')
        try: pair = [float(v) for v in row]
        except ValueError:
            if index == 0: continue
            raise ValueError(f'第 {index+1} 行不是有效数值') from None
        points.append(pair)
    data = np.asarray(points, dtype=float)
    if len(points) < 30 or not np.isfinite(data).all(): raise ValueError('需要至少30个有限数值采样点')
    data = data[np.argsort(data[:, 0])]
    if np.any(np.diff(data[:, 0]) <= 0): raise ValueError('结合能不能重复')
    if np.ptp(data[:, 1]) <= 0: raise ValueError('强度没有变化，无法分峰')
    return {'x': data[:, 0].tolist(), 'y': data[:, 1].tolist()}


def peak(x, center, width, shape, mix=.3):
    z = (x-center)/width
    g, l = np.exp(-4*np.log(2)*z*z), 1/(1+4*z*z)
    if shape == 'Gaussian': return g
    if shape == 'Lorentzian': return l
    if shape == 'GL-product': return np.exp(-4*np.log(2)*(1-mix)*z*z)/(1+4*mix*z*z)
    return .7*g+.3*l


def area_peak(x, center, width, shape, mix):
    values = peak(x, center, width, shape, mix)
    return values/max(float(np.trapezoid(values, x)), 1e-15)


def background_coordinate(x, y, name):
    linear = (x-x[0])/(x[-1]-x[0])
    if name == 'Tougaard':
        # Finite-window 2-PIESCS, ascending binding energy, C in eV².
        # Normalize the loss integral so its amplitude can be fitted.
        step = np.median(np.diff(x))
        if not np.allclose(np.diff(x), step, atol=1e-4):
            raise ValueError('有限窗 Tougaard 需要等步长采样')
        loss = x-x[0]
        kernel = loss/(1643+loss**2)**2
        integral = signal.fftconvolve(np.maximum(y,0), kernel)[:len(y)]
        return np.maximum(integral,0)/max(float(integral[-1]),1e-15)
    if name != 'Shirley': return linear
    edge = max(3, len(y)//25)
    start, end = np.median(y[:edge]), np.median(y[-edge:])
    bg = start+(end-start)*linear
    for _ in range(25):
        s = np.maximum(y-bg, 0)
        integ = np.r_[0, np.cumsum((s[1:]+s[:-1])*np.diff(x)/2)]
        coordinate = integ/max(integ[-1], 1e-12)
        bg = .5*bg+.5*(start+(end-start)*coordinate)
    return coordinate


def _fit_one(data, key, background, shape, count, hints, reference=None, subset=None):
    return fit_cached(_solve_one, data, key, background, shape, count, hints, reference, subset)


def _solve_one(data, key, background, shape, count, hints, reference=None, subset=None):
    spec = REGIONS[key]
    x, original = np.asarray(data['x']), np.asarray(data['y'])
    scale = max(float(np.max(np.abs(original))), 1)
    y = original/scale
    coord = background_coordinate(x, y, background)
    edge = max(3, len(x)//25)
    bstart, bend = max(0, float(np.median(y[:edge]))), max(0, float(np.median(y[-edge:])))
    base = bstart+(bend-bstart)*coord
    height = max(float(np.max(y-base)), .01)
    bounded_background = [bstart] if background == 'Constant' else [bstart, bend]
    if background == 'Tougaard':
        bounded_background[1] = max(0, bend-bstart)
    bcount = len(bounded_background)
    def baseline_at(p, start):
        if bcount == 1:
            return np.full_like(x, p[start])
        amplitude = p[start+1] if background == 'Tougaard' else p[start+1]-p[start]
        return p[start]+amplitude*coord
    if reference:
        states = [reference['states'][i] for i in subset]
        def columns(shift, widths):
            return np.array([sum(weight*area_peak(x, center+shift, width*widths[j], shape, mix)
                for center, width, weight, mix in state['peaks']) for j, state in enumerate(states)])
        initial_cols = columns(0, np.ones(count))
        amps = optimize.nnls(initial_cols.T, np.maximum(y-base, 0))[0]
        initial = list(amps)+[0]+[1]*count+bounded_background+[.1, 4]
        lo = [0]*count+[-2]+[hints.get('reference_width_min', .75)]*count+[0]*bcount+[0, 2]
        hi = [20]*count+[2]+[hints.get('reference_width_max', 1.8)]*count+[2]*bcount+[.5, 8]
        def unpack(p):
            cols = columns(p[count], p[count+1:2*count+1])
            components = cols*p[:count, None]
            start = 2*count+1
            baseline = baseline_at(p,start)
            alpha = np.exp(-float(np.median(np.diff(x)))/p[-1])
            tail = p[-2]*signal.lfilter([1-alpha], [1, -alpha], components.sum(axis=0))
            return components, baseline+tail
        seeds = [initial]
        for offset in [-.5, .5]:
            alternative = initial.copy(); alternative[count] = offset; seeds.append(alternative)
    else:
        center_lo = max(x[0], spec['bounds'][0])
        center_hi = min(x[-1]-spec['split'], spec['bounds'][1])
        if center_hi <= center_lo: raise ValueError('该谱的能量范围与所选谱区不匹配；请检查谱区或能量校正')
        anchors = hints.get('centers') or []
        if anchors:
            c_lo = np.maximum(center_lo, np.array(anchors)-hints.get('center_tolerance', .25))
            c_hi = np.minimum(center_hi, np.array(anchors)+hints.get('center_tolerance', .25))
            if np.any(c_lo >= c_hi): raise ValueError('专家峰位不在该谱区的有效拟合范围内')
            centers = np.clip(anchors, c_lo+1e-6, c_hi-1e-6)
        else:
            c_lo, c_hi = np.full(count, center_lo), np.full(count, center_hi)
            smooth = signal.savgol_filter(np.maximum(y-base, 0), min(9, len(x)//2*2-1), 2)
            peaks, properties = signal.find_peaks(smooth, prominence=max(np.ptp(smooth)*.035, 1e-6))
            peaks = [i for i in sorted(peaks, key=lambda i: -smooth[i]) if center_lo < x[i] < center_hi]
            starts = []
            for i in peaks:
                if all(abs(x[i]-v) > .6 for v in starts): starts.append(float(x[i]))
                if len(starts) == count: break
            for c in spec['centers']+np.linspace(center_lo+.1, center_hi-.1, count+2).tolist():
                if len(starts) == count: break
                if center_lo < c < center_hi and all(abs(c-v) > .4 for v in starts): starts.append(c)
            centers = np.array(sorted(starts[:count]))
            if len(centers) < count: centers = np.linspace(center_lo+.1, center_hi-.1, count)
        width_min, width_max = hints.get('fwhm_min', .45), hints.get('fwhm_max', 3.5)
        lo = [0]*count+list(c_lo)+[width_min]*count+[0]*bcount
        hi = [5]*count+list(c_hi)+[width_max]*count+[2]*bcount
        def unpack(p):
            components = np.array([p[i]*(peak(x, p[count+i], p[2*count+i], shape)+
                 spec['ratio']*peak(x, p[count+i]+spec['split'], p[2*count+i], shape)) for i in range(count)])
            start = 3*count
            baseline = baseline_at(p,start)
            return components, baseline
        seeds = [[height/count]*count+list(centers)+[w]*count+bounded_background
                 for w in hints.get('width_starts', [max(width_min+.01, min(1, width_max-.01)),
                                                     max(width_min+.01, min(1.8, width_max-.01))])]
        proposed = hints.get('initial_centers') or []
        if proposed and len(proposed) <= count:
            if any(not center_lo < v < center_hi for v in proposed):
                raise ValueError('初始峰位超出当前谱区或拟合窗口')
            extra = sorted(centers, key=lambda c: min(abs(c-v) for v in proposed), reverse=True)
            trial = sorted(proposed + extra[:count-len(proposed)])
            seeds += [seed[:count]+trial+seed[2*count:] for seed in seeds]
    lower, upper = np.asarray(lo, float), np.asarray(hi, float)
    best = None
    attempts = []
    for seed in seeds:
        initial = np.clip(seed, lower+1e-7, upper-1e-7)
        def residual(p):
            components, baseline = unpack(p)
            return components.sum(axis=0)+baseline-y
        fitted = optimize.least_squares(residual, initial, bounds=(lower, upper), max_nfev=200,
                                        ftol=2e-7, xtol=2e-7, gtol=2e-7)
        attempts.append({'initial': initial.tolist(), 'converged': bool(fitted.success),
                         'status': int(fitted.status), 'message': str(fitted.message),
                         'nfev': int(fitted.nfev), 'rss_normalized': float(np.sum(fitted.fun**2))})
        if best is None or (bool(fitted.success), -np.sum(fitted.fun**2)) > (bool(best.success), -np.sum(best.fun**2)):
            best = fitted
    components, baseline = unpack(best.x)
    prediction = components.sum(axis=0)+baseline
    rss = float(np.sum((prediction-y)**2))
    n, k = len(y), len(best.x)
    aicc, score_error = compute_aicc(rss*scale**2, n, k)
    areas = np.trapezoid(components, x, axis=1)*scale
    if reference:
        labels = [state['label'] for state in states]
        centers_out = [min(p[0] for p in state['peaks'])+float(best.x[count]) for state in states]
        widths_out = [float(v) for v in best.x[count+1:2*count+1]]
        order = np.arange(count)
    else:
        centers_out, widths_out = best.x[count:2*count], best.x[2*count:3*count]
        order = np.argsort(centers_out)
        labels = [f'谱学组分 {i+1}' for i in range(count)]
    metrics = {'r2': 1-rss/max(float(np.sum((y-y.mean())**2)), 1e-18),
               'rmse': float(np.sqrt(rss/n)*scale), 'aicc': aicc, 'parameters': k+1,
               'model_parameters': k, 'score_error': score_error, 'intensity_scale': scale,
               'attempts': attempts, 'observations': n,
               'converged': bool(best.success), 'residual_lag1': float(np.corrcoef((prediction-y)[:-1], (prediction-y)[1:])[0, 1])
                    if np.std(prediction-y) > 1e-12 else 0.}
    warnings = []
    if abs(metrics['residual_lag1']) > .4 and metrics['rmse'] > scale*1e-6:
        warnings.append('残差存在连续结构，需要复核背景或峰组模型')
    if not best.success: warnings.append('优化达到计算上限，参数尚未充分收敛')
    if not reference and count > 1 and np.min(np.diff(np.sort(centers_out))) < .25:
        warnings.append('相邻组分中心接近，分量面积可能不稳定')
    center_slice = slice(count, count+1) if reference else slice(count, 2*count)
    if np.any(np.minimum(best.x[center_slice]-lower[center_slice], upper[center_slice]-best.x[center_slice]) < .015):
        warnings.append('峰位达到允许范围边缘，请检查能量参考或专家峰位范围')
    def branches(j):
        if reference:
            return [{'center_eV':float(c+best.x[count]),'fwhm_eV':float(w*best.x[count+1+j]),
                     'window_area':float(best.x[j]*weight*scale)} for c,w,weight,mix in states[j]['peaks']]
        locations = [(centers_out[j],1.)]
        if spec['split']:
            locations.append((centers_out[j]+spec['split'],spec['ratio']))
        return [{'center_eV':float(c),'fwhm_eV':float(widths_out[j]),
                 'window_area':float(np.trapezoid(best.x[j]*weight*peak(x,c,widths_out[j],shape),x)*scale)}
                for c,weight in locations]
    result = {'metrics': metrics, 'warnings': warnings,
            'groups': [{'label': labels[j] if reference else labels[pos], 'center_eV': float(centers_out[j]),
                        'width': float(widths_out[j]), 'area': float(areas[j]),
                        'width_kind':'reference_multiplier' if reference else 'fwhm_eV',
                        'branches':branches(j),
                        'fraction_percent': float(100*areas[j]/max(float(areas.sum()), 1e-18)),
                        'template_index': int(subset[j]) if reference else None} for pos, j in enumerate(order)],
            'plot': {'x': x.tolist(), 'observed': original.tolist(), 'fit': (prediction*scale).tolist(),
                     'background': (baseline*scale).tolist(), 'components': (components[order]*scale).tolist(),
                     'residual': ((y-prediction)*scale).tolist()}}
    result['eligibility'] = diagnose(result)
    return result


def fit_region(region, spectra, hints):
    key = region['key']
    if key not in REGIONS: raise ValueError('暂不支持该谱区的约束模型')
    if hints.get('window_min') is not None and hints.get('window_max') is not None and hints['window_min'] >= hints['window_max']:
        raise ValueError('拟合窗口下限必须小于上限')
    if hints.get('fwhm_min', .45) >= hints.get('fwhm_max', 3.5): raise ValueError('峰宽下限必须小于上限')
    if hints.get('reference_width_min', .75) >= hints.get('reference_width_max', 1.8): raise ValueError('参考宽度倍率下限必须小于上限')
    reference = MODELS.get(region.get('reference_model')) if hints.get('model', 'auto') != 'generic' else None
    if hints.get('initial_centers'):
        if reference or hints.get('centers') or any(hints.get('centers_by_role', {}).values()):
            raise ValueError('文献初值需使用通用峰组，并清空已限定的峰位')
    if (hints.get('centers') or any(hints.get('centers_by_role', {}).values())) and reference:
        raise ValueError('自定义峰位请先选择通用峰组模型；参考包络使用共同能量偏移')
    if hints.get('centers') and hints.get('component_count') and len(hints['centers']) != hints['component_count']:
        raise ValueError('专家峰位数量需要与组分数一致')
    quality = {r: measure(data) for r, data in spectra.items()}
    blocked = [r for r, stats in quality.items() if weak_signal(stats)]
    warnings = [f'{r} 窄谱信号未通过初筛，暂停该样品分峰，核查原谱、测点和覆盖层。' for r in blocked]
    prepared = {}
    for role, data in spectra.items():
        if role in blocked:
            continue
        x, y = np.array(data['x'])+hints.get('energy_shifts', {}).get(role, 0), np.array(data['y'])
        selected = np.ones(len(x), dtype=bool)
        if hints.get('window_min') is not None: selected &= x >= hints['window_min']
        if hints.get('window_max') is not None: selected &= x <= hints['window_max']
        if selected.sum() < 30: raise ValueError(f'{role} 的拟合窗口内不足30个点')
        prepared[role] = {'x': x[selected].tolist(), 'y': y[selected].tolist()}
    if not prepared:
        return {'region':key, 'region_label':region['label'], 'quality':quality, 'blocked_roles':blocked,
                'reference_model':None, 'reference_source':None, 'identifiable':None,
                'evaluated_models':0, 'candidates':[], 'recommended_id':None, 'alternative_ids':[],
                'computation_status':'partial', 'evidence_status':'insufficient',
                'no_recommendation_reason':'窄谱信号未通过初筛，暂停分峰，建议核对原谱或复测。',
                'model_space':{'constraints':hints}, 'model_overview':[],
                'search':{'total':0,'computed':0,'uncomputed':0,'single_spectrum_fits':0,
                          'optimization_starts':0,'stop_reason':'weak_signal'},
                'warnings':warnings, 'comparisons':[], 'recommendations':['复测并检查测点与覆盖层'],
                'selection_note':'仅保留原始观测'}
    backgrounds, shapes, role_centers, options, specifications, space = build_space(
        REGIONS[key], reference, prepared, hints)
    compared_roles = space['compared_roles']
    role_counts = {r: sorted({n for n, _ in choices}) for r, choices in options.items()}
    priors = hints.get('state_priors', [])
    memo = {}
    single_fit_count = 0
    optimization_starts = 0
    def evaluate(index, budget):
        nonlocal single_fit_count, optimization_starts
        specification = specifications[index]
        bg, shape = backgrounds[specification[0]], shapes[specification[1]]
        selected = dict(zip(compared_roles, specification[2:]))
        needed = [(r, j) for r in prepared for j in ([selected[r]] if r in selected else range(len(options[r])))
                  if (bg,shape,r,j) not in memo]
        if fit_budget_context.get() is None and budget is not None and single_fit_count+len(needed) > budget:
            raise BudgetExhausted()
        for role,j in needed:
            count, subset = options[role][j]
            centers = role_centers[role]
            if priors:
                centers = sorted(priors[i]['center_eV'] for i in subset)
            try:
                fit = _fit_one(prepared[role], key, bg, shape, count, {**hints, 'centers':centers},
                               reference, subset if reference else None)
            except (RuntimeError, FloatingPointError) as exc:
                fit = {'metrics':{'aicc':None,'rmse':None,'r2':None,'attempts':[],'converged':False,'residual_lag1':0},
                       'eligibility':{'status':'failed','reasons':[str(exc)]},'warnings':[str(exc)],'groups':[],'plot':None}
            if priors:
                fit['hypotheses'] = [priors[i]['name'] for i in sorted(subset, key=lambda i: priors[i]['center_eV'])]
            memo[(bg,shape,role,j)] = fit
            single_fit_count += int(not fit.get('execution',{}).get('cache_hit',False))
            optimization_starts += fit.get('execution',{}).get('optimization_starts',len(fit['metrics']['attempts']))
        fits = {role:copy.deepcopy(memo[(bg,shape,role,j)]) for role,j in selected.items()}
        for role in prepared:
            if role not in fits:
                independent = [memo[(bg,shape,role,j)] for j in range(len(options[role]))]
                fits[role] = copy.deepcopy(min(independent,key=lambda f:(f['eligibility']['status']!='eligible',f['metrics']['aicc'] is None,f['metrics']['aicc'] or 0)))
        counts_by_role = {role:(options[role][selected[role]][0] if role in selected else len(fit['groups'])) for role,fit in fits.items()}
        return {'background':bg,'shape':shape,'component_count':max(counts_by_role.values()),
                'component_counts':counts_by_role,'fits':fits,
                'score':float(sum(fits[r]['metrics']['aicc'] for r in compared_roles))
                        if all(fits[r]['metrics']['aicc'] is not None for r in compared_roles) else None}
    candidate_models, search_statistics = search_models(specifications, evaluate)
    if not candidate_models:
        return {'quality':quality,'blocked_roles':blocked,'region':key,'region_label':region['label'],'reference_model':region.get('reference_model'),
                'reference_source':None,'identifiable':None,'evaluated_models':0,'candidates':[],
                'recommended_id':None,'alternative_ids':[],'computation_status':'partial','evidence_status':'insufficient',
                'no_recommendation_reason':'预算或中断发生在首个完整候选完成之前','model_overview':[],
                'model_space':{'pruning':space,'backgrounds':backgrounds,'shapes':shapes,'counts':role_counts,'constraints':hints,'reference_snapshot':reference},
                'search':{**search_statistics,'single_spectrum_fits':single_fit_count,'optimization_starts':optimization_starts},
                'warnings':warnings,'comparisons':[],'recommendations':['增加计算预算或缩小本轮范围'],
                'selection_note':'尚无可推荐候选'}
    recommended, alternative_ids = select(candidate_models)
    identifiable = None
    if reference:
        data = prepared.get('control', next(iter(prepared.values())))
        x = np.array(data['x'])
        columns = np.array([sum(weight*peak(x, c, w, reference['shape'], mix) for c, w, weight, mix in state['peaks']) for state in reference['states']])
        normalized = columns/np.maximum(np.linalg.norm(columns, axis=1)[:, None], 1e-12)
        identifiable = bool(np.linalg.matrix_rank(normalized, tol=1e-6) == len(reference['states']))
        if not identifiable:
            alternative_ids = []
            for candidate in candidate_models:
                for fit in candidate['fits'].values():
                    # The common signal is measurable; allocating it between
                    # identical environments is not. Do not expose arbitrary
                    # component areas from a numerically degenerate solution.
                    if not fit['groups']: continue
                    first = fit['groups'][0]
                    fit['groups'] = [{**first, 'label': '共同包络（环境不可区分）',
                        'area': sum(g['area'] for g in fit['groups']), 'width': None,
                        'branches':[],
                        'fraction_percent': None, 'template_index': None}]
                    fit['plot']['components'] = [np.sum(fit['plot']['components'], axis=0).tolist()]
    best = candidate_models[0]
    oxygen_checks = {}
    if key == 'o1s' and not reference and not priors:
        # Compare on the same grid, background and shape, including independent references.
        for role, choices in options.items():
            pair = [memo.get((best['background'], best['shape'], role, choices.index((n, None))))
                    if (n, None) in choices else None for n in (2, 3)]
            if not all(f and f['plot'] and f['metrics']['converged'] for f in pair):
                continue
            x = np.asarray(pair[0]['plot']['x'])
            width = min(len(x), max(3, round(1 / np.median(np.diff(x)))))
            residuals = [np.asarray(f['plot']['residual']) for f in pair]
            bias = abs(np.convolve(residuals[0], np.ones(width), 'valid'))
            lo, hi = REGIONS[key]['bounds']
            inside = (x[:len(bias)] >= lo) & (x[width-1:] <= hi)
            if not inside.any():
                continue
            edge = int(np.argmax(bias))
            if not inside[edge]:
                warnings.append(f'{role} · 双组分最大连续偏差位于 {x[edge]:.2f}–{x[edge+width-1]:.2f} eV，超出 O 1s 峰位范围，先复核背景端点与窗口。')
            start = int(np.argmax(np.where(inside,bias,-1)))
            interval = [float(x[start]), float(x[start+width-1])]
            errors = [float(np.sqrt(np.mean(r[start:start+width]**2))) for r in residuals]
            oxygen_checks[role] = {'window_eV':interval, 'local_rmse':errors,
                'background':best['background'], 'shape':best['shape'],
                'models':[{'groups':f['groups'], 'aicc':f['metrics']['aicc'], 'eligibility':f['eligibility']} for f in pair]}
            warnings.append(f"{role} · {best['background']} / {best['shape']}，O 1s 峰区内双组分连续偏差最大区间 "
                            f"{interval[0]:.2f}–{interval[1]:.2f} eV，双 / 三组分局部 RMSE "
                            f"{errors[0]:.3g} / {errors[1]:.3g}。需结合峰宽、背景和独立证据判断。")
    if identifiable is False: warnings.append('参考环境的谱形完全重叠，当前数据不能唯一确定各环境比例；不输出环境比例或变化方向。')
    if reference is None: warnings.append('通用峰组只描述谱形；峰位和面积本身不构成化学态归属的证明。')
    settings = [region['spectra'][r].get('acquisition', {}) for r in ['control', 'target'] if r in region['spectra']]
    if len(settings) == 2 and any(settings[0].get(k) != settings[1].get(k) for k in ['pass_energy_eV', 'energy_step_eV']):
        warnings.append('对照与处理样品的通能或步长不同；峰高、绝对面积及分辨率不能直接比较。')
    if key == 'cu2p': warnings.append('Cu 2p₃/₂ 单独不能可靠区分铜金属与Cu(I)，需要 Cu LMM 或其他独立证据。')
    if key == 'ni2p': warnings.append('NiO与Ni(OH)₂参考中的Ni均为+2价；环境变化不能表述为Ni价态升高。')
    comparisons = compare_fractions(candidate_models, recommended, reference, identifiable)
    recommendations = []
    if reference is None:
        recommendations.append('若已有独立依据，优先限定化学环境数量或一个可靠峰位，再检查残差与组分稳定性。')
    if len({c['component_count'] for c in candidate_models[:3]}) > 1:
        recommendations.append('前列候选的组分数不同；请核验是否有第二种环境的独立证据。')
    if any(abs(f['metrics']['residual_lag1']) > .4 for f in best['fits'].values()):
        recommendations.append('残差存在连续结构，建议检查背景、卫星峰或参考峰形，而非仅增加组分。')
    if not recommendations: recommendations.append('检查参考方式与残差；可限定背景模型，比较结论是否保持。')
    return {'quality':quality, 'blocked_roles':blocked, 'region': key, 'region_label': region['label'], 'reference_model': region.get('reference_model') if reference else None,
        'oxygen_checks':oxygen_checks, 'reference_source': reference.get('source') if reference else None, 'identifiable': identifiable,
        'evaluated_models': len(candidate_models), 'candidates': candidate_models,
        'recommended_id': recommended['id'] if recommended else None, 'alternative_ids': alternative_ids,
        'computation_status': 'completed' if recommended and not blocked and search_statistics['uncomputed']==0 else 'partial',
        'evidence_status': 'insufficient',
        'no_recommendation_reason': None if recommended else '没有通过收敛、评分及复核检查的候选',
        'search': {**search_statistics,
                   'eligible':sum(c['eligibility']=='eligible' for c in candidate_models),
                   'failed':sum(c['eligibility']=='failed' for c in candidate_models),
                   'review_required':sum(c['eligibility']=='review_required' for c in candidate_models),
                   'single_spectrum_fits':single_fit_count, 'optimization_starts':optimization_starts},
        'model_space': {'pruning':space,'region_model':REGIONS[key], 'backgrounds':backgrounds,'shapes':shapes,'counts':role_counts,
                        'constraints':hints,'reference_snapshot':reference,
                        'solver':{'method':'trf','max_nfev':200,'loss':'linear','noise':'estimated Gaussian variance'},
                        'observation_digest':digest(prepared),
                        'scoring':'sum of independent per-sample AICc; original intensity scale',
                        'statistical_interpretation':'heuristic; data-dependent Shirley approximation; no chemical probabilities'},
        'model_overview': [{k: c[k] for k in ['id', 'background', 'shape', 'component_count', 'component_counts', 'score', 'delta_aicc', 'eligibility', 'reasons']} for c in candidate_models],
        'warnings': warnings, 'comparisons': comparisons, 'recommendations': recommendations,
        'selection_note': '按配对样品AICc之和排序；不同拟合窗口的分数不能直接比较。面积是当前窗口扣背景后的谱学信号份额；模型敏感性范围不是置信区间。'}


def compare_fractions(candidate_models, best, reference, identifiable):
    plausible = [c for c in candidate_models if c['eligibility'] == 'eligible' and c['delta_aicc'] is not None
                 and (c['delta_aicc'] <= 10 or c is best)]
    comparisons = []
    if best and reference and identifiable and 'control' in best['fits'] and 'target' in best['fits']:
        for index, state in enumerate(reference['states']):
            def fraction(candidate, role):
                return next((g['fraction_percent'] for g in candidate['fits'][role]['groups'] if g['template_index'] == index), 0.)
            deltas = [fraction(c, 'target')-fraction(c, 'control') for c in plausible]
            comparisons.append({'label': state['label'], 'control_percent': fraction(best, 'control'),
                'target_percent': fraction(best, 'target'), 'delta_percentage_points': fraction(best, 'target')-fraction(best, 'control'),
                'model_sensitivity_range_pp': [min(deltas), max(deltas)]})
    return comparisons
