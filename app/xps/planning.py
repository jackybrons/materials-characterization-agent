"""Measurement planning from the research question, samples and survey, without an answer bank."""
import re

import numpy as np

from ..xps_fitting import REGIONS
from .diagnostics import measure

SYMBOLS = {'铁':'Fe', '钌':'Ru', '铜':'Cu', '镍':'Ni', '钴':'Co', '锌':'Zn'}
# Primary, discriminating and supporting scans, in order of use.
PATHS = {
    '铅膜': ('Pb 4f|O 1s|C 1s', '核对 Pb 双支的不对称尾和损失结构，再用 O、C 排查吸附与封装残留。'),
    '铁': ('Fe 2p|O 1s|C 1s', '联合检查两支多重态和卫星，通用峰组不能代替完整价态包络。'),
    '钌': ('Ru 3p3/2|Au 4f|Ru 3d + C 1s|O 1s', '用接地 Au 检查漂移，独立 Ru 3p 复核 Ru 3d 与碳重叠，氧增强不能单独证明氧化。'),
    '铜': ('Cu LMM|Cu 2p3/2|O 1s|C 1s', 'Cu 2p 检查卫星，区分金属与一价铜需 Cu LMM 线形和可区分的参考包络。'),
    '镍': ('Ni 2p3/2 and satellites|O 1s|C 1s', '比较 Ni 主峰与卫星、O 1s 和含碳残留。羟基化不等于价态升高。'),
    '硫': ('S 2p|O 1s|C 1s', '约束硫双峰，比较氧标记是否同步出现偏移副峰，排除差分荷电后再判断新环境。'),
    '还原态铅': ('Pb 4f|Pb 4f repeat|Pb 4f fresh', '同点复测检查束流损伤，新点检查空间离散性。实测差别不能直接归因于工艺。'),
    '钴': ('Co 2p|Fe 2p', '对照两种激发源，区分结合能固定的光电子峰与动能固定的 Auger 干扰，并核对铁信号。'),
    '氧化锡': ('O 1s|Sn 3d|Si 2p|C 1s', '结合 Sn、Si 的相对衰减和裸基底、残留参考，区分膜量与表面含氧环境变化。'),
    'Pb': ('Pb 4f|I 3d', '先检验 Pb 与 I 是否共同衰减。未检出时暂停价态定量，核对测点、覆盖层和基底。'),
    '锌': ('Zn LMM|Zn 2p3/2|VB|C 1s', '用费米边核对基底零点，核验颗粒独立荷电。同态 Zn 2p 结合能与 LMM 动能之和用于归属，份额需可区分的 LMM 包络。'),
}
KEYS = {spec['label']: key for key, spec in REGIONS.items()}
KEYS.update({'Cu 2p3/2':'cu2p', 'Ni 2p3/2 and satellites':'ni2p', 'Ru 3p3/2':'ru3p', 'Zn 2p3/2':'zn2p'})


def scan_key(name):
    return KEYS.get(name, name.lower().replace(' ',''))


def screen_survey(curve, names):
    x = np.asarray(curve['x'])
    observations = {}
    for name in names:
        spec = REGIONS.get(scan_key(name))
        if not spec:
            continue
        lo, hi = spec['bounds']
        mask = (x>=lo-5) & (x<=hi+spec['split']+5)
        window = x[mask]
        if len(window) < 10 or window[0] >= lo or window[-1] <= hi+spec['split']:
            continue
        if np.max(np.diff(window)) > 2*np.median(np.diff(window)):
            continue
        observations[name] = measure({k:np.asarray(v)[mask] for k,v in curve.items()})
    return observations


def route(problem):
    context = ' '.join([problem.get('scenario', ''), *(s.get('composition') or '' for s in problem.get('samples', []))])
    question = problem.get('question','')
    names, reasons = [], []
    for material, (scans, reason) in PATHS.items():
        if material == 'Pb':
            applies = 'Pb' in question and any(k in context for k in ('PbI','钙钛矿','铅碘'))
        elif material == '氧化锡':
            applies = material in question or (not ('Pb' in question or '钙钛矿' in context)
                      and any(k in context for k in ('SnO2','SnO₂','氧化锡')))
        else:
            symbol = SYMBOLS.get(material)
            applies = material in question or material in context or (symbol and re.search(
                rf'{symbol}(?![a-z])', question+' '+context))
        if applies:
            names.extend(scans.split('|'))
            reasons.append(reason)
    if 'Si 2p' in names and not any(k in context+question for k in ('Si','硅')):
        names.remove('Si 2p')
        reasons.remove(PATHS['氧化锡'][1])
        reasons.append('以 Sn 3d 核对膜层信号，用 C 1s 排查残留，复核 O 1s 肩峰。')
    if not names and ('Si' in context or '硅' in context):
        names.extend(['Si 2p', 'O 1s', 'C 1s'])
        reasons.append('用 Si 2p 双峰核验硅环境，结合 O 1s 与 C 1s 排查残留。')
    if not names and 'Pb' in context:
        names.extend(['Pb 4f', 'I 3d'] if 'PbI' in context else ['Pb 4f', 'O 1s', 'C 1s'])
        reasons.append('核查 Pb 双峰形状、伴随信号与膜层衰减。')
    if not names:
        names = [region['label'] for region in problem.get('regions', [])]
        reasons.append('按已确认的谱区映射复核，补充材料组成及判别目标后再确定补测。')
    for clue, primary, extra in [
            ('校准记录', None, ['Instrument calibration']),
            ('电荷中和', 'S 2p', ['S 2p-repeat','O 1s-repeat']),
            ('出射角', 'Sn 3d', ['Sn 3d angle','Si 2p angle']),
            ('另一位置', 'Pb 4f', ['Sn 3d','Pb 4f respot','I 3d respot']),
            ('厚有机层', 'Pb 4f', ['C 1s','Pb 4f bare','I 3d bare','C 1s cap'])]:
        if clue in context and (not primary or primary in names):
            names.extend(extra)
    return list(dict.fromkeys(names)), ' '.join(reasons)
