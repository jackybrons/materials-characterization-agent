"""Narrow-spectrum interpretation shared by interactive and batch execution."""
from .selection import representatives
from .evidence import apply_context, claims_for, comparison_gate
from ..xps_fitting import REGIONS, compare_fractions


def companion_rules(study, region):
    """Request discriminating measurements by sample, independently of fit quality."""
    key = region['key']
    required = {}
    context = ' '.join([study.get('question', ''), study.get('scenario', ''),
                        *(s.get('composition') or '' for s in study.get('samples', []))]).lower()
    if key == 'cu2p':
        required['culmm'] = '区分 Cu(0) 与 Cu(I)'
    if key == 'culmm':
        required['cu2p'] = '排查二价铜卫星'
    if key == 'ni2p':
        required['o1s'] = '核对羟基化解释，不能直接推断价态升高'
    if key == 'zn2p':
        required['znlmm'] = '排查局部荷电及峰形重叠'
    if key == 'znlmm':
        required['zn2p'] = '核对同一环境的光电子峰和 Auger 峰'
    if key == 's2p' and ('含氧标记' in context or '氧标记' in context):
        required['o1s'] = '核查标记是否同步分裂，排除差分荷电'
    if key == 'o1s' and any(word in context for word in ('sno₂', 'sno2', '氧化锡')):
        required.update(sn3d='核对膜量和覆盖度', c1s='排查有机残留')
    if key == 'pb4f' and any(w in context for w in ('铅膜', '铅氧化', '氧化铅')):
        required.update(o1s='复核氧化解释', c1s='排查转移残留')
    available = {r['key']:r['spectra'] for r in study['regions']}
    return [{'region':other, 'purpose':reason,
             'missing_roles':[r for r in region['spectra'] if r in ('control', 'target')
                              and r not in available.get(other, {})]}
            for other, reason in required.items()]


def measurement_requests(study, checks):
    return [f"缺少{'、'.join(study['labels'].get(r, r) for r in check['missing_roles'])}的 "
            f"{REGIONS[check['region']]['label']}，需{check['purpose']}。"
            for check in checks if check['missing_roles']]


def selected_id(result):
    return result.get('analysis_id', result.get('recommended_id'))


def interpret(study, region, result, evidence, companions=None, decision=None):
    """Rebuild dependent quantities from one chosen model, never from a prior choice."""
    checks = companion_rules(study, region)
    if 'decision' not in result:
        apply_context(study, result)
        result['warnings'].append('AICc 仅用于本轮同窗候选比较，不能证明化学归属。')
    result['decision'] = decision or {'status':'pending'}
    mode = result['decision']['status']
    analysis_id = result['recommended_id'] if mode == 'pending' else decision.get('candidate_id')
    result['analysis_id'] = analysis_id
    chosen = next((c for c in result['candidates'] if c['id'] == analysis_id), None)
    permitted, reason = comparison_gate(study, region)
    if {'control','target'}.intersection(result.get('blocked_roles', [])):
        permitted, reason = False, '存在未通过窄谱筛查的样品，仅保留通过筛查的单谱结果'
    if mode in ('deferred', 'signal_only'):
        permitted, reason = False, '专家暂缓分峰结论' if mode == 'deferred' else '专家仅保留窗口整体信号'
    result.pop('comparison_limitation', None)
    if not permitted:
        result['comparison_limitation'] = reason
    result['comparisons'] = compare_fractions(result['candidates'], chosen,
        result['model_space'].get('reference_snapshot'), result['identifiable']) if permitted else []
    result['companion_checks'] = checks
    result['claims'] = claims_for(study, result, evidence, companions)
    result['evidence_status'] = 'supported' if (
        mode == 'accepted' and result['claims'] and not result.get('blocked_roles')
        and all(c['status']=='supported' for c in result['claims'])) else 'insufficient'

    result['shortlist'] = [result['recommended_id'], *result['alternative_ids']] if result['recommended_id'] else []
    result['review_ids'] = [] if result['shortlist'] else representatives(
        c for c in result['candidates'] if c['eligibility']=='review_required')
    result['path'] = decision_path(study, region, result)


def decision_path(study, region, result):
    checks = result['companion_checks']
    missing = measurement_requests(study, checks)
    mode = result['decision']['status']
    chosen = selected_id(result)
    eligible = [c for c in result['candidates'] if c['eligibility']=='eligible']
    stats = result['search']
    space = result['model_space'].get('pruning', {})
    near = sum(c['delta_aicc'] <= 10 for c in eligible)
    steps = []
    def step(stage, detail):
        steps.append({'title':stage, 'detail':detail})

    quality = result.get('quality', {})
    step('数据质量', '、'.join(f"{study['labels'].get(r, r)} S/N {m['snr'] if m['snr'] is not None else '未定'}"
                         for r, m in quality.items()) + ('。弱信号暂停分峰。' if result.get('blocked_roles') else ''))
    step('选谱与补测', ' '.join(missing) or '、'.join(
        f"{REGIONS[c['region']]['label']} 用于{c['purpose']}" for c in checks) or region['label'])
    if not space:
        step('返回核查', result.get('no_recommendation_reason') or '本轮未记录筛选过程')
    else:
        hints = result['model_space']['constraints']
        shifts = hints.get('energy_shifts', {})
        step('能量校正', '、'.join(f"{study['labels'].get(r, r)} {shifts.get(r,0):+.2f} eV"
                             for r in space['compared_roles']) + '。轴偏移本身不能证明校准有效。')
        step('背景与窗口', ' / '.join(result['model_space']['backgrounds']) +
             f" · {hints.get('window_min') if hints.get('window_min') is not None else '原始下限'} 至 "
             f"{hints.get('window_max') if hints.get('window_max') is not None else '原始上限'}")
        step('候选环境', '、'.join(p['name'] for p in hints.get('state_priors', [])) or
             ('参考包络' if result['reference_model'] else '匿名峰组，化学命名需要独立证据'))
        spec = REGIONS[region['key']]
        physical = ('保留参考包络内部约束。' if result['reference_model'] else
                    (f"双峰分裂 {spec['split']} eV，次支系数 {spec['ratio']:.3g}，同宽。" if spec['split'] else ''))
        step('物理与专家约束', physical + f"先验 {space['prior']} → 专家限定 {space['constrained']} → 可求解 {space['feasible']}。"
             + '。'.join(space['excluded']))
        step('拟合诊断', f"已计算 {stats['computed']}，未计算 {stats['uncomputed']}。诊断通过 {len(eligible)}，"
             f"ΔAICc ≤ 10 有 {near}，入围 {len(result['shortlist'])} 个不同解释。")
        if not chosen and mode == 'pending':
            retries = []
            for c in result['candidates']:
                if c['id'] in result['review_ids']:
                    retries.extend(c['reasons'])
            if region['key'] in ('fe2p', 'ni2p', 'co2p') and not result['reference_model']:
                retries.append('回查多重态和卫星约束，通用峰组不能代替材料适用的完整包络')
            if region['key']=='pb4f':
                retries.append('检查双支是否同时支持肩峰，核对不对称尾和损失结构')
            step('返回核查', '。'.join(dict.fromkeys([result['no_recommendation_reason'], *retries, *result['recommendations']])))
    if mode == 'signal_only':
        quant = '仅报告原始窗口净峰顶和线性扣背景净积分，不拆分化学环境。'
    elif mode == 'deferred':
        quant = '暂缓定量，按专家意见补证或重测。'
    elif not chosen:
        quant = '暂不定量。'
    elif result['identifiable'] is False:
        quant = '仅报告合并包络，不能区分环境比例。'
    else:
        quant = '可比较同一参考环境的窗口份额。' if result['comparisons'] else '仅查看单样品窗口信号份额。'
    step('定量边界', quant if mode in ('signal_only','deferred') else quant + (result.get('comparison_limitation') or ''))
    conclusion = ('已记录逐组归属依据，变化方向仍需结合配对条件判断。' if result['evidence_status']=='supported'
                  else '仅保留观测与证据缺口。' + ('等待专家选择。' if mode == 'pending' else ''))
    if mode == 'accepted' and result['evidence_status']!='supported':
        gaps = list(dict.fromkeys(gap for c in result['claims'] for gap in c.get('missing', [])))
        if gaps:
            conclusion += '待核对 ' + '、'.join(gaps) + '。'
    step('结论复核', conclusion)
    return steps


def region_summary(run):
    result = run['result']
    best = next((c for c in result['candidates'] if c['id'] == selected_id(result)), None)
    return {
        'region':result['region_label'], 'run_id':run['id'],
        'recommended':bool(result.get('recommended_id')), 'analysis_id':selected_id(result),
        'decision':result.get('decision'), 'shortlist':result.get('shortlist', []),
        'path':result.get('path', []),
        'reason':(result.get('decision',{}).get('basis') or result.get('no_recommendation_reason')) if best is None else None,
        'samples':{role:{'groups':len(fit['groups']), 'r2':fit['metrics']['r2'],
                          'rmse':fit['metrics']['rmse']} for role,fit in (best or {}).get('fits',{}).items()},
        'comparisons':result.get('comparisons',[]),
        'comparison_limitation':result.get('comparison_limitation'),
        'claims':result.get('claims',[])}
