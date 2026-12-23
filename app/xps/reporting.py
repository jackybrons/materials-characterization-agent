"""Deterministic fit results followed by task-specific LLM answers."""
import math


def cell(value):
    return str(value).replace('|', '\\|').replace('\n', ' ')


def numeric(value, digits=3):
    return f'{value:.{digits}f}' if isinstance(value, (int, float)) and math.isfinite(value) else '—'


def fitting_section(packet):
    brief = packet['brief']
    lines = ['# XPS 分析报告', '', f'任务：{brief["task_id"]}',
             f'测量类型：{brief["measurement_type"]}', '', '## 一、分峰分析结果', '',
             '本节由程序根据本次报告关联的分析轮次直接生成。', '']
    practice = packet.get('plan',{}).get('practice')
    if practice:
        lines += ['### 全谱筛查与取谱依据', '', practice['reason'], '申请谱区 ' + '、'.join(practice['requested']),
                  '未取得 ' + ('、'.join(practice.get('unavailable',[])) or '无' if practice['collected'] else '尚未取谱'),
                  *practice.get('blocked',[]), *practice.get('cross_checks',[]), '',
                  '两端各 10% 采样点拟合线性背景。信噪比为净峰高除以端点残差标准差，净积分按原始强度 × eV 计算，仅用于筛查。', '',
                  '|谱区|样品|窗口 / eV|净峰顶 / eV|信噪比|净积分|','|---|---|---|---|---|---|']
        for name,roles in practice.get('observations',{}).items():
            for role,item in roles.items():
                for m in item.get('segments',[item]):
                    lines.append(f"|{name}|{role}|{m['window_eV']}|{numeric(m['maximum_eV'])}|{numeric(m['snr'])}|{numeric(m['net_area'])}|")
        lines.append('')
    selection = packet.get('study_selection')
    if selection:
        decision = selection['decision']
        lines += ['### 整组分析方案', '', brief.get('question',''), '']
        if decision['status']=='deferred':
            return '\n'.join(lines+['专家暂缓判断 · '+decision['basis']])
        if decision['status']=='accepted':
            lines += ['专家已采纳 '+decision['proposal_id']+' · '+decision['basis'], '']
        else:
            lines += ['候选方案待专家选择。各方案独立解读，单谱拟合只用于诊断。','']
        for plan in selection['proposals']:
            lines += ['#### '+plan['id']+' · '+plan['title'], '', plan['rationale'], plan['conclusion'], '',
                      '|谱区|能量参考|背景和峰形|指标|样品|结果|窗口 / eV|','|---|---|---|---|---|---|---|']
            for part in plan['regions'].values():
                for role, value in part['values'].items():
                    label = packet['labels'].get(role,role)
                    if isinstance(value,list):
                        text = '、'.join(f"{g['label']} {numeric(g['center_eV'])} eV / {numeric(g['fraction'])}%" for g in value)
                    else:
                        text = f"{numeric(value)} {part['unit']}"
                        if 'ranges' in part:
                            text += '（'+' 至 '.join(map(numeric,part['ranges'][role]))+'）'
                    axis = part['calibration']
                    lines.append('|'+ '|'.join(map(cell,[part['label'],axis['method']+
                        f" {axis['shifts'].get(role,0):+.3f} eV",part['background']+' / '+part['shape'],
                        part['method'],label,text,part['window'].get(role)]))+'|')
            lines.append('')
            for part in plan['regions'].values():
                if part['hypotheses']:
                    lines.append('- '+part['label']+' 待核验解释 · '+' / '.join(part['hypotheses']))
                if part['candidate_id']:
                    diagnostics = '、'.join(f"{packet['labels'].get(r,r)} RMSE {numeric(m['rmse'])}，残差一阶相关 {numeric(m['lag1'])}"
                                             for r,m in part['diagnostics'].items())
                    lines.append(f"- {part['label']} {part['candidate_id']}，同窗 ΔAICc {numeric(part['delta_aicc'])}。{diagnostics}")
            lines += ['',*dict.fromkeys(v['basis'] for v in plan['regions'].values()),'',
                      *['- '+c for c in plan['checks']], '', '证据缺口', '', *['- '+g for g in plan['gaps']], '']
            for row in plan['atomic_percent']:
                lines.append(row['role']+' 所列元素归一原子百分比 · '+'、'.join(
                    f'{e} {x:.2f}%' for e,x in row['percent'].items()))
        if decision['status']=='accepted' or not packet['runs']:
            return '\n'.join(lines)
    if not packet['runs']:
        lines += ['尚无已完成的窄谱分峰结果；当前报告仅能讨论已提供资料和证据缺口。', '']
    statuses = {'eligible': '拟合检查通过', 'review_required': '待复核', 'failed': '拟合失败'}
    samples = {s['role']: s for s in packet['samples']}
    for run in packet['runs']:
        result = run['result']
        selected = next((c for c in run['candidates'] if c['id'] == run['selected_candidate_id']), None)
        lines += [f'### {result["region_label"]}', '', f'分析轮次：{run["id"]}',
                  f'选择候选：{run["selected_candidate_id"] or "无候选"}', '']
        decision = result.get('decision', {})
        status = {'accepted':'采纳候选', 'signal_only':'仅保留整体信号', 'deferred':'暂缓判断'}
        lines += ['专家决策：'+status.get(decision.get('status'), '待选择'), decision.get('basis', ''), '']
        lines += ['- '+step['title']+' · '+step['detail'] for step in result.get('path', [])]
        lines.append('')
        if decision.get('status') == 'signal_only':
            for role, m in result['quality'].items():
                if role in result.get('blocked_roles', []):
                    continue
                lines.append(f"- {packet['labels'].get(role,role)} 原始窗口 {m['window_eV']} eV，"
                             f"表观峰顶 {numeric(m['maximum_eV'])} eV，线性扣背景净积分 {numeric(m['net_area'])} 强度·eV。")
            lines.append('')
            continue
        if decision.get('status') == 'deferred':
            continue
        if selected is None:
            lines += [result.get('no_recommendation_reason') or '本轮未得到可展示的候选。', '']
            continue
        lines += [f'拟合状态：{statuses.get(selected["eligibility"], selected["eligibility"])}。'
                  + (' 当前候选为系统推荐。' if selected['id'] == result.get('recommended_id') else ' 当前候选不是系统自动推荐。'),
                  f'背景：{selected["background"]}；峰型：{selected["shape"]}；'
                  f'参考模板：{result.get("reference_model") or "通用峰组"}。', '',
                  '#### 组分参数', '',
                  '|样品|组分|主峰位 / eV|宽度|宽度含义|窗口面积 / %|分支峰位 / FWHM（eV）|',
                  '|---|---|---:|---:|---|---:|---|']
        for role, fit in selected['fits'].items():
            label = packet['labels'].get(role, role)
            for group in fit['groups']:
                width_kind = '参考宽度倍率' if group.get('width_kind') == 'reference_multiplier' else 'FWHM / eV'
                branches = '；'.join(f'{numeric(b["center_eV"])} / {numeric(b["fwhm_eV"])}'
                                    for b in group.get('branches', [])) or '—'
                fraction = numeric(group['fraction_percent'], 2) if group['fraction_percent'] is not None else '不可辨识'
                lines.append('|'+ '|'.join(map(cell, [label, group['label'], numeric(group['center_eV']),
                             numeric(group['width']), width_kind, fraction, branches]))+'|')
            if not fit['groups']:
                lines.append(f'|{cell(label)}|未获得组分参数|—|—|—|—|—|')
        lines += ['', '#### 拟合指标与残差', '',
                  '|样品|峰组数|R²|RMSE|残差一阶相关|收敛|', '|---|---:|---:|---:|---:|---|']
        for role, fit in selected['fits'].items():
            m = fit['metrics']
            lines.append('|'+ '|'.join(map(cell, [packet['labels'].get(role, role), len(fit['groups']),
                         numeric(m.get('r2'), 5), numeric(m.get('rmse')),
                         numeric(m.get('residual_lag1')), '是' if m.get('converged') else '否']))+'|')
        hints = run['request']['constraints']
        lines += ['', '#### 能量参考、约束与诊断', '']
        for role in selected['fits']:
            if selected['fits'][role].get('hypotheses'):
                lines.append(f"- {packet['labels'].get(role, role)} 候选环境假设 · " + '、'.join(selected['fits'][role]['hypotheses']))
            energy = samples.get(role, {}).get('energy_reference', {})
            window = selected['fits'][role].get('fit_window_eV')
            lines.append(f'- {packet["labels"].get(role, role)}能量参考：'
                         f'{energy.get("value") or "未确认"}；本轮轴校正 ΔE = '
                         f'{numeric(hints.get("energy_shifts", {}).get(role, 0))} eV；实际拟合能区：'
                         + (f'{numeric(window[0])} 至 {numeric(window[1])} eV。' if window else '无可用曲线。'))
        lines += [f'- 拟合窗口：{numeric(hints.get("window_min"))} 至 {numeric(hints.get("window_max"))} eV（— 表示使用输入范围）。',
                  f'- FWHM 约束：{numeric(hints.get("fwhm_min"))} 至 {numeric(hints.get("fwhm_max"))} eV；'
                  f'参考宽度倍率：{numeric(hints.get("reference_width_min"))} 至 {numeric(hints.get("reference_width_max"))}。',
                  f'- 用户指定峰位：{cell(hints.get("centers") or "未指定")}；分样品峰位：{cell(hints.get("centers_by_role") or "未指定")}。',
                  f'- 额外初始峰位（eV，不限制峰位）：{cell(hints.get("initial_centers") or "未指定")}。',
                  f'- 本轮调整依据：{hints.get("note") or "自动分析，无额外调整依据"}。']
        warnings = list(dict.fromkeys([*selected.get('reasons', []), *result.get('warnings', []),
                       *[f'{packet["labels"].get(role, role)}：{w}'
                         for role, fit in selected['fits'].items() for w in fit.get('warnings', [])]]))
        lines += ['- '+w for w in warnings] or ['- 当前候选未触发拟合诊断警告。']
        if result.get('comparison_limitation'):
            lines += ['- 配对比较限制：'+result['comparison_limitation']]
        lines += ['', '#### 配对信号变化', '']
        if selected['id'] == result.get('analysis_id',result.get('recommended_id')) and result.get('comparisons'):
            lines += ['|组分|对照 / %|处理 / %|变化 / 百分点|', '|---|---:|---:|---:|']
            for comparison in result['comparisons']:
                lines.append(f'|{cell(comparison["label"])}|{numeric(comparison["control_percent"], 2)}|'
                             f'{numeric(comparison["target_percent"], 2)}|{numeric(comparison["delta_percentage_points"], 2)}|')
        else:
            lines += ['本候选没有获准的配对比例结论；各样品数值结果已列于组分参数表。']
        lines += ['']
    return '\n'.join(lines).rstrip()


def assemble_report(packet, answer):
    """Keep the numerical section immutable and preserve every original task item."""
    question_answer = answer.get('question_answer')
    if not isinstance(question_answer, str) or not question_answer.strip():
        raise ValueError('模型缺少对 question 的自然语言回答')
    submissions = packet['brief']['submission']
    responses = answer.get('submission_answers')
    if not isinstance(responses, list) or len(responses) != len(submissions):
        raise ValueError('模型未逐条回答全部 submission 要求')
    indexed = {}
    for response in responses:
        if (not isinstance(response, dict) or type(response.get('index')) is not int
                or response['index'] in indexed or not isinstance(response.get('answer'), str)
                or not response['answer'].strip()):
            raise ValueError('submission 回答的编号或正文无效')
        indexed[response['index']] = response['answer'].strip()
    if set(indexed) != set(range(1, len(submissions)+1)):
        raise ValueError('submission 回答编号与任务要求不一致')
    lines = [fitting_section(packet), '', '## 二、研究问题与回答', '',
             packet['brief']['question'], '', question_answer.strip(), '', '## 三、任务要求逐项回答', '']
    for i, requirement in enumerate(submissions, 1):
        lines += [f'### 要求 {i}', '', requirement, '', indexed[i], '']
    if not submissions:
        lines += ['本任务未另外指定 submission 条目。', '']
    return '\n'.join(lines).rstrip()+'\n'
