"""Conservative claims from explicit facts; absent facts stay unknown."""
from math import isclose
from .selection import digest


def claims_for(study, result, evidence, companion_results=None):
    claims = []
    selected = next((c for c in result['candidates'] if c['id'] == result.get('analysis_id',result.get('recommended_id'))), None)
    if selected is None:
        return [{'id': 'no-qualified-model', 'status':'insufficient', 'statement':result.get('no_recommendation_reason') or result['decision']['basis'], 'evidence_ids':[]}]
    for role, fit in selected['fits'].items():
        sample = next((s for s in study.get('samples', []) if s.get('role') == role), {})
        for i, group in enumerate(fit['groups']):
            applicable = [e for e in evidence if e.get('confirmed') and e.get('region') == result['region']
                          and e.get('sample_id') == sample.get('id') and e.get('group_index') == i
                          and e.get('kind') == 'assignment' and e.get('source') and e.get('applicability')
                          and (not e.get('candidate_ids') or selected['id'] in e['candidate_ids'])]
            calibrated = sample.get('energy_reference', {}).get('status') == 'known'
            missing_regions = sorted({r for e in applicable for r in e.get('required_regions', [])
                                      if not (companion_results or {}).get(r, {}).get('evidence_supported')
                                      or role not in (companion_results or {}).get(r, {}).get('roles', [role])})
            missing = []
            if not applicable:
                missing.append('适用的归属证据')
            if not calibrated:
                missing.append('已知能量参考')
            if fit.get('eligibility', {}).get('status','eligible') != 'eligible':
                missing.append('通过拟合诊断')
            missing.extend('需质量合格且有支持证据的配套谱区：'+r for r in missing_regions)
            missing.extend('缺少同一样品的 '+check['region']+'，需'+check['purpose']
                           for check in result.get('companion_checks', []) if role in check['missing_roles'])
            supported = not missing and result.get('identifiable') is not False
            claims.append({'id':digest([role, i, selected['id']])[:16], 'sample_id':sample.get('id'),
                           'region':result['region'], 'candidate_ids':[selected['id']],
                           'status':'unidentifiable' if result.get('identifiable') is False else 'supported' if supported else 'insufficient',
                           'statement': applicable[0]['statement'] if supported else f'{role}：匿名谱学组分 {i+1}；化学归属待核验',
                           'evidence_ids':[e['id'] for e in applicable],
                           'missing':missing,
                           'area_fraction_percent':group['fraction_percent']})
    return claims


def oxygen_hypothesis(study):
    context = ' '.join([study.get('title',''),study.get('scenario',''),
                        *(s.get('composition') or '' for s in study.get('samples',[]))]).lower()
    if 'pvk' in context:
        return 'O 1s 三组分候选考虑基底 In–O。核实含铟基底、膜厚及 In 3d，纯膜参考不能替代配对样品证据。'
    if any(k in context for k in ('sno2','sno₂','氧化锡')):
        return 'O 1s 三组分候选考虑少量表面 Sn–OH 缺陷态。联合 Sn 3d、C 1s 排查吸附氧和有机残留，不能仅凭肩峰定性。'
    return ''


def apply_context(study, result):
    hypothesis = oxygen_hypothesis(study)
    if result['region']=='o1s' and hypothesis:
        result['warnings'].insert(0,hypothesis)
        if result.get('oxygen_checks'):
            result['recommendations'].insert(0,'优先复核三组分方案，并用同条件双组分局部残差检验第三峰是否必要。')


def decision_steps(study, runs):
    plan = study.get('charbench')
    if not plan:
        return [{'title':r['result']['region_label']+' · '+step['title'], 'detail':step['detail']}
                for r in runs for step in r['result'].get('path', []) if step['title'] in ('返回核查','结论复核')]
    steps = [{'title':'选谱依据','detail':plan['reason']}]
    steps.extend({'title':'交叉核验','detail':message} for message in plan['cross_checks'])
    for message in plan['blocked']:
        steps.append({'title':'质量核查','detail':message})
    if 'Cu LMM' in plan['unavailable']:
        conclusion = '证据不足。未取得 Cu LMM，Cu 2p 和 O 1s 无法确定一价铜份额变化的方向和幅度。'
    elif any('Pb 4f target 未通过' in s for s in plan['blocked']):
        obs = plan['observations']
        conclusion = '证据不足。Pb 与 I 的弱信号不能证明整膜 Pb 减少或价态改变。'
        if 'Pb 4f respot' in obs:
            conclusion += '需多点复测确认空间代表性。'
        if 'C 1s cap' in obs:
            conclusion += '覆盖层可衰减下层信号，需结合裸膜和覆盖层参考，补测未覆盖位置。'
    else:
        conclusion = '仅报告可复核的谱学观察。未核验配套谱、参考及竞争解释前，化学变化方向和幅度待定。'
    for run in runs:
        result = run['result']
        if result['region_label'] and result.get('analysis_id',result.get('recommended_id')):
            fits = next(c['fits'] for c in result['candidates'] if c['id']==result.get('analysis_id',result['recommended_id']))
            if all(r in fits for r in ('control','target')):
                a,b = (max(fits[r]['groups'],key=lambda g:g['area']) for r in ('control','target'))
                steps.append({'title':result['region_label']+' 最大面积峰组',
                    'detail':f"主支中心 {a['center_eV']:.2f} → {b['center_eV']:.2f} eV，表观差 {b['center_eV']-a['center_eV']:+.2f} eV。未确认两峰同态，不能直接解释为化学位移。"})
    return steps+[{'title':'结论边界','detail':conclusion}]


def comparison_gate(study, region):
    if not {'control','target'}.issubset(region['spectra']):
        return False, '该谱区没有完整的对照与处理样品'
    if not study.get('relationships'):
        return False, '未确认配对关系'
    pair = [s for s in study.get('samples', []) if s.get('role') in ('control', 'target')]
    if len(pair) != 2 or any(s.get('energy_reference', {}).get('status') != 'known' for s in pair):
        return False, '配对样品的能量参考未知'
    settings = [region['spectra'].get(r, {}).get('acquisition', {}) for r in ('control', 'target')]
    for field in ('pass_energy_eV',):
        if any(s.get(field) is None for s in settings) or settings[0][field] != settings[1][field]:
            return False, '采集条件缺失或不一致'
    for field in ('energy_step_eV', 'photon_energy_eV', 'emission_angle_from_normal_deg'):
        a, b = (s.get(field) for s in settings)
        if a is not None and b is not None and a != b and not (
                isinstance(a, (float,int)) and isinstance(b, (float,int)) and isclose(a,b)):
            return False, '采集步长、激发源或出射角不一致'
    return True, None
