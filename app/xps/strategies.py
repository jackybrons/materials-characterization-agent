"""Search operators. Only measured spectra and explicit preparation facts enter here."""
from math import isclose

import numpy as np

from ..xps_fitting import REGIONS
from .diagnostics import measure, weak_signal

PAIR = ('control', 'target')
CHEMISTRY = {
    'cu2p': ('Cu(II) 卫星与低价铜共同包络', '金属与一价铜需独立 Auger 证据'),
    'culmm': ('不同局部环境的 Auger 包络', '损失尾和未分辨的低价铜'),
    'pb4f': ('第二种 Pb 环境的成对分支', '金属不对称尾、损失或束照分解'),
    'fe2p': ('铁氧化物多重态及卫星', '单一环境的多重分裂'),
    'ni2p': ('不同 Ni 配位与卫星', '充电、清洗残留或标尺漂移'),
    'ru3p': ('独立 Ru 光电子包络', '整体漂移，Ru 3d 与 C 1s 可重叠'),
    'co2p': ('钴主峰和卫星', '换源后移动的 Auger 干扰'),
    's2p': ('不同硫环境的双峰组', '差分荷电产生的复制峰'),
    'o1s': ('不同含氧环境', '基底、残留、吸附或膜量改变'),
    'zn2p': ('锌主峰环境变化', '颗粒局部荷电'),
    'znlmm': ('锌 Auger 包络变化', '局部荷电和损失尾'),
}


def common_motion(measurements):
    shifts = {}
    for key, pair in measurements.items():
        if all(r in pair and not weak_signal(pair[r]) for r in PAIR):
            shifts[key] = pair['target']['maximum_eV']-pair['control']['maximum_eV']
    for key, shift in shifts.items():
        matches = [k for k,v in shifts.items() if abs(v-shift) <= .25]
        if len(matches) >= 2 and abs(shift) > .25:
            return f"{'、'.join(matches)} 同向移动约 {shift:+.2f} eV，需排查共同漂移"
    return ''


def calibration(key, hints, study, measurements, observations, relative=False):
    shifts = hints.get('energy_shifts', {})
    if any(shifts.values()):
        return '专家指定校正', shifts
    if relative:
        return '同样品相对能差，保留原轴', {}
    if 'Instrument calibration' in observations:
        pairs = observations['Instrument calibration']
        a, b = (np.array([m['maximum_eV'] for m in pairs[r]['segments']]) for r in PAIR)
        energy = np.mean(REGIONS[key]['bounds'])
        if a[0] <= energy <= a[-1]:
            return '分段标尺相对对照插值', {'target':float(np.interp(energy, b, a-b))}
    if 'VB' in observations and all(r in observations['VB'] for r in PAIR):
        return '费米边校正基底，颗粒局部荷电待查', {r:-observations['VB'][r]['edge_eV'] for r in PAIR}
    context = study.get('scenario','')+' '+' '.join(s.get('composition') or '' for s in study.get('samples',[]))
    for anchor, required, method in [('au4f','接地','接地 Au 内标'),('c1s','惰性碳标记','惰性 C 1s 标记')]:
        data = measurements.get(anchor,{})
        if required in context and all(r in data and not weak_signal(data[r]) for r in PAIR):
            return method+'相对对照', {'target':data['control']['maximum_eV']-data['target']['maximum_eV']}
    return '原始能量轴', {}


def window_options(key, curves, hints):
    """An alternate crop retains the declared primary and its partner in every role."""
    spec = REGIONS[key]
    low, high = spec['bounds']
    high += spec['split']
    axes = [np.array(c['x'])+hints.get('energy_shifts',{}).get(r,0) for r,c in curves.items()]
    grid = max(float(np.median(np.diff(x))) for x in axes)
    a = max(low-2, max(x[0] for x in axes))
    b = min(high+2, min(x[-1] for x in axes))
    crop = None
    if (a <= low and b >= high and all(np.sum((x>=a)&(x<=b)) >= 30 for x in axes)
            and any(a-x[0]>1 or x[-1]-b>1 for x in axes)):
        crop = {'window_min':float(a),'window_max':float(b)}
    uniform = all(np.allclose(np.diff(x),np.median(np.diff(x)),atol=1e-4) for x in axes)
    return crop, uniform, grid


def overall(curves):
    """Endpoint sensitivity uses exactly the measured grid, never a fitted component."""
    rows = {}
    for r, curve in curves.items():
        m = measure(curve)
        if weak_signal(m):
            continue
        x,y = np.asarray(curve['x']), np.asarray(curve['y'])
        areas = [m['net_area']]
        widths = [m['net_area']/m['net_height']]
        for part in (.075,.125):
            n = max(3, int(part*len(x)))
            idx = np.r_[:n,len(x)-n:len(x)]
            net = y-np.polyval(np.polyfit(x[idx],y[idx],1),x)
            areas.append(float(np.trapezoid(net,x)))
            widths.append(areas[-1]/float(max(net)))
        rows[r] = dict(peak_eV=m['maximum_eV'], area=m['net_area'], window_eV=m['window_eV'],
                       area_range=[min(areas),max(areas)], integral_breadth_eV=widths[0],
                       breadth_range=[min(widths),max(widths)])
    return rows


def quantifications(region, result, signals, shifts):
    """Generate observables separately so a failed fit can never furnish a fraction."""
    options = []
    if signals:
        positions = {r:m['peak_eV']+shifts.get(r,0) for r,m in signals.items()}
        options.append(dict(method='峰位', unit='eV', values=positions, candidate_id=None,
                            basis='原始窗口净峰顶加所列校正，未证明同态'))
        if all(m['area_range'][0]>0 for m in signals.values()):
            options.append(dict(method='净面积',unit='强度·eV',values={r:m['area'] for r,m in signals.items()},
                                ranges={r:m['area_range'] for r,m in signals.items()}, candidate_id=None,
                                basis='原轴线性扣底，端点各取 7.5%、10%、12.5% 做敏感性检查'))
            if all(r in signals for r in PAIR):
                options.append(dict(method='积分宽度', unit='eV',candidate_id=None,
                                    values={r:m['integral_breadth_eV'] for r,m in signals.items()},
                                    ranges={r:m['breadth_range'] for r,m in signals.items()},
                                    basis='线性扣底净面积除以净峰高。对强度倍数不敏感，重叠、损失和展宽均可改变结果。'))
    if not result or result['identifiable'] is False:
        return options
    components = []
    for c in result['candidates']:
        if c['id'] not in result['shortlist']:
            continue
        values = {r:[dict(center_eV=g['center_eV'],fraction=g['fraction_percent'],label=g['label'])
                     for g in f['groups']] for r,f in c['fits'].items() if f['eligibility']['status']=='eligible'}
        components.append(dict(method='组分份额',unit='窗口面积 %',values=values,candidate_id=c['id'],
                               basis='同一样品同一拟合窗内归一，匿名峰组不能直接跨样品配态',
                               background=c['background'],shape=c['shape'],delta_aicc=c['delta_aicc']))
    return components+options


def atomic_percent(regions, signals):
    # Require an explicit common corrected intensity scale and one line per element.
    rows = {}
    for region in regions:
        key = region['key']
        if key not in signals or key.endswith('lmm'):
            continue
        element = REGIONS[key]['label'].split()[0]
        for role, m in signals[key].items():
            acq = region['spectra'][role].get('acquisition',{})
            rsf, scale = acq.get('rsf'), acq.get('quant_scale')
            if not isinstance(rsf,(float,int)) or rsf<=0 or not scale or m['area_range'][0]<=0:
                continue
            bucket = rows.setdefault((role,scale),{})
            if element in bucket:
                bucket[element] = None
            else:
                bucket[element] = m['area']/rsf
    return [{'role':role,'scale':scale,'percent':{e:100*a/sum(values.values()) for e,a in values.items()}}
            for (role,scale),values in rows.items() if len(values)>=2 and all(values.values())]


def comparable(region, signals, study):
    if not study.get('relationships') or not all(r in signals for r in PAIR):
        return False
    if not np.allclose(*(signals[r]['window_eV'] for r in PAIR),rtol=0,atol=1e-4):
        return False
    settings = [region['spectra'][r].get('acquisition',{}) for r in PAIR]
    for field in ('pass_energy_eV','energy_step_eV','photon_energy_eV','emission_angle_from_normal_deg','exposure_start'):
        a,b = [s.get(field) for s in settings]
        if a == b:
            continue
        if not (isinstance(a,(int,float)) and isinstance(b,(int,float)) and isclose(a,b)):
            return False
    return all(s.get('pass_energy_eV') is not None for s in settings)
