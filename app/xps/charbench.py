"""Local CharBench practice. Select scans from the public problem before looking up availability."""
import json

import numpy as np

from .diagnostics import measure, weak_signal
from .planning import route, scan_key, screen_survey
from ..xps_fitting import REGIONS, ROOT, parse_spectrum

BANK = ROOT/'参考资料/CharBench/examples/xps-simu'


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def catalog():
    return [{'id':p.parent.parent.name, 'title':p.parent.parent.name+' · '+read(p)['question'].split('？')[0]+'？',
             'source_kind':'simulated'} for p in sorted(BANK.glob('H*/agent/input.json'))]


def start(case):
    problem = read(BANK/case/'agent/input.json')
    names, reason = route(problem)
    labels = {'control':'对照', 'target':'处理'}
    survey = {}
    for role,file in problem['initial_files'].items():
        curve = parse_spectrum((BANK/case/'agent'/file).read_bytes())
        survey[role] = screen_survey(curve, names)
    return dict(title=case+' · '+problem['question'], source_kind='simulated', **problem,
                labels=labels, samples=[dict(role=r, id=case+r, name=n, composition=problem['scenario'],
                    energy_reference={'status':'unknown','value':None}) for r,n in labels.items()],
                relationships=[dict(control_id=case+'control',target_id=case+'target',treatment_difference=problem['scenario'])],
                evidence=[], regions=[], primary_region=None, historical_fits=[],
                surveys={r:{'file':'agent/'+f} for r,f in problem['initial_files'].items()},
                notes=[reason,'拟申请 '+'、'.join(names)], source_note='CharBench 全流程练习 · 原始能量轴，未自动校正。',
                charbench={'survey':survey,'requested':names,'reason':reason,'collected':False})


def cross_checks(obs):
    notes = []
    def shift(name):
        return obs[name]['target']['maximum_eV']-obs[name]['control']['maximum_eV']

    if {'Pb 4f', 'Pb 4f fresh', 'Pb 4f repeat'} <= obs.keys():
        for role in ('control','target'):
            first = obs['Pb 4f'][role]
            repeat = obs['Pb 4f repeat'][role+'_repeat']
            fresh = [m['low_side_percent'] for r,m in obs['Pb 4f fresh'].items() if r.startswith(role)]
            notes.append(f"{role} · Pb 4f 以 134、141 eV 附近 ±0.2 eV 均值连线扣背景，134–137.5 eV 占 134–141 eV 的净积分份额，"
                         f"起始曝光 {first['acquisition']['exposure_start']} → {repeat['acquisition']['exposure_start']} 时为 "
                         f"{first['low_side_percent']:.1f}% → {repeat['low_side_percent']:.1f}%。三个新点为 "
                         f"{min(fresh):.1f}%–{max(fresh):.1f}%。低能侧含主峰尾部，不能直接作为还原态含量。")
        if obs['Pb 4f']['target']['acquisition'].get('exposure_start')!=obs['Pb 4f']['control']['acquisition'].get('exposure_start'):
            notes.append('两片首扫曝光不匹配。比较同曝光新点仍受测点差异和有限曝光影响，不能反推零剂量状态。')
    if 'Zn LMM' in obs and 'Zn 2p3/2' in obs and 'VB' in obs:
        edges = [obs['VB'][r]['edge_eV'] for r in ('control','target')]
        be, auger = shift('Zn 2p3/2'),shift('Zn LMM')
        a,b = (np.array(obs['Zn LMM'][r]['high_side_percent']) for r in ('control','target'))
        notes.append(f'价带零点附近半高边 {edges[0]:.2f} → {edges[1]:.2f} eV。Zn 2p 与 LMM 表观结合能峰顶分别移动 {be:+.2f}、{auger:+.2f} eV，'
                     f'两者差值变化 {be-auger:+.2f} eV。同步移动需考虑局部荷电，峰顶未配态时不能充当同态修正俄歇参数。')
        notes.append(f'以各自 LMM 净峰顶为零，−2.5 至 +6 eV 内以两端各五点均值连线扣背景，+1.8 eV 以上净积分占全窗 '
                     f'{a[1]:.1f}% → {b[1]:.1f}%，差 {b[1]-a[1]:+.1f} 个百分点。上限取 +5.5、+6、+6.5 eV 时差值范围 '
                     f'{min(b-a):+.1f} 至 {max(b-a):+.1f} 个百分点。含损失尾，不能直接换算为氧化物份额。')
    if 'Au 4f' in obs and 'Ru 3p3/2' in obs:
        notes.append(f"Au 4f 表观峰顶漂移 {shift('Au 4f'):+.2f} eV，Ru 3p 相对 Au 的峰顶差变化 "
                     f"{shift('Ru 3p3/2')-shift('Au 4f'):+.2f} eV。需再核对包络及碳重叠。")
    if 'Instrument calibration' in obs:
        a,b = (obs['Instrument calibration'][r]['segments'] for r in ('control','target'))
        diffs = [y['maximum_eV']-x['maximum_eV'] for x,y in zip(a,b)]
        notes.append('校准各段峰顶差依次为 '+'、'.join(f'{v:+.2f}' for v in diffs)+' eV。跨实验室须核查分段偏移，不统一套用碳峰校正。')
    for suffix in ('',' angle'):
        if 'Sn 3d'+suffix in obs and 'Si 2p'+suffix in obs:
            ratios = [obs[k+suffix]['target']['net_area']/obs[k+suffix]['control']['net_area'] for k in ('Sn 3d','Si 2p')]
            notes.append(('变角' if suffix else '原角度')+f'同轨道处理/对照净积分比，Sn 3d 为 {ratios[0]:.2f}，Si 2p 为 {ratios[1]:.2f}。'
                         '在采集尺度可比的条件下，反向变化提示膜量或覆盖度可能改变，O 1s 须排除基底与残留。')
    if 'Pb 4f respot' in obs and 'I 3d respot' in obs:
        notes.append('目标片换点后 Pb 4f、I 3d 的峰高信噪比分别为 '+
                     '、'.join(str(obs[k+' respot']['target_respot']['snr']) for k in ('Pb 4f','I 3d'))+'，对照原测点核查局部露底。')
    for name in ('S 2p','O 1s'):
        if name in obs and name+'-repeat' in obs:
            a,b = (obs[name+suffix]['target'] for suffix in ('','-repeat'))
            notes.append(f"{name} 处理中和条件 {a['acquisition'].get('neutralizer')} → {b['acquisition'].get('neutralizer')}，"
                         f"净峰顶 {a['maximum_eV']:.2f} → {b['maximum_eV']:.2f} eV。需检验偏移肩峰是否随中和同步变化。")
    for name in ('Co 2p','Fe 2p'):
        if name in obs and 'target_mg' in obs[name]:
            a,b = (obs[name][r] for r in ('target','target_mg'))
            notes.append(f"{name} 处理样换源前后净峰顶为 {a['maximum_eV']:.2f} 和 {b['maximum_eV']:.2f} eV。"
                         "峰顶一致仍需排查只在单一激发源下出现的叠加结构。")
    for name in ('Pb 4f bare','I 3d bare','C 1s cap'):
        if name in obs:
            m = obs[name]['reference']
            notes.append(f"{name} 独立参考峰顶 {m['maximum_eV']:.2f} eV，信噪比 {m['snr']}，不可替代处理片。")
    return notes


def collect(study, names=None):
    plan = study['charbench']
    names = plan['requested'] if names is None else names
    observations = plan.setdefault('observations', {})
    missing = plan.setdefault('unavailable', [])
    blocked = plan.setdefault('blocked', [])
    pending = [n for n in names if n not in observations and n not in missing]
    if not pending:
        return
    root = BANK/study['case_id']/'evaluator'
    available = read(root/'regions.json')
    info = read(root/'scan_info.json')
    if not observations and not missing:
        for role, scans in plan['survey'].items():
            for name, stats in scans.items():
                if weak_signal(stats):
                    blocked.append(f'全谱 {role} 的 {name} 信号不明确，须用窄谱核查，不据此判定缺失。')
    for name in pending:
        if name not in available:
            missing.append(name)
            continue
        key = scan_key(name)
        spectra = {}
        observations[name] = {}
        for role,file in available[name].items():
            if not file.startswith('spectra/') or not file.endswith('.csv'):
                raise ValueError('只允许领取测量谱')
            data = parse_spectrum((root/file).read_bytes())
            meta = info.get(file,{})
            acq = {k:meta[k] for k in ('pass_energy_eV','energy_step_eV','photon_energy_eV',
                'emission_angle_from_normal_deg','source','intensity_unit','device','neutralizer','spot','exposure_start',
                'exposure_end','exposure_units','marker') if k in meta}
            stats = measure(data)
            if name.startswith('Pb 4f') and 'Pb 4f fresh' in plan['requested']:
                x,y = (np.asarray(data[k]) for k in ('x','y'))
                branch = (x>=134)&(x<=141)
                low = branch & (x<=137.5)
                baseline = np.interp(x,[134,141],[np.mean(y[abs(x-134)<.2]),np.mean(y[abs(x-141)<.2])])
                stats['low_side_percent'] = float(100*np.trapezoid((y-baseline)[low],x[low])/
                                                  np.trapezoid((y-baseline)[branch],x[branch]))
            if name == 'VB':
                x,y = (np.asarray(data[k]) for k in ('x','y'))
                half = (np.median(y[x<-.5])+np.median(y[(x>.5)&(x<1)]))/2
                stats['edge_eV'] = float(x[np.argmin(abs(y-half)+np.where(abs(x)<.5,0,np.inf))])
            if name == 'Instrument calibration':
                cuts = np.flatnonzero(np.diff(data['x']) > 1)+1
                stats = {'segments':[measure(dict(x=x,y=y)) for x,y in zip(
                    np.split(np.asarray(data['x']),cuts),np.split(np.asarray(data['y']),cuts))]}
            if name == 'Zn LMM':
                x,y = (np.asarray(data[k]) for k in ('x','y'))
                # Compare a moving two-lobe window rather than a fixed cut on a charging sample.
                dx = x-stats['maximum_eV']
                fractions = []
                for end in (5.5,6,6.5):
                    use = (dx>=-2.5)&(dx<=end)
                    band = dx[use]
                    net = y[use]-np.interp(band, [band[0],band[-1]],
                                          [y[use][:5].mean(),y[use][-5:].mean()])
                    high = band>=1.8
                    fractions.append(float(100*np.trapezoid(net[high],band[high])/np.trapezoid(net,band)))
                stats['high_side_percent'] = fractions
            observations[name][role] = {**stats,'acquisition':acq,'file':file}
            if key in REGIONS and role in ('control','target'):
                if weak_signal(stats):
                    blocked.append(f'{name} {role} 未通过检出筛查，暂停配对分峰与价态定量，核查测点与覆盖层。')
                    continue
                spectra[role] = {'file':'evaluator/'+file,'acquisition':acq}
        if spectra:
            study['regions'].append({'key':key,'label':REGIONS[key]['label'],'spectra':spectra})
    study['primary_region'] = next((r['key'] for r in study['regions']), None)
    plan['cross_checks'] = cross_checks(observations)
    plan['collected'] = all(n in observations or n in missing for n in plan['requested'])

