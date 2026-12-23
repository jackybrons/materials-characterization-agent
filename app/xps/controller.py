"""Executable XPS decision graph. A transition is recorded only when it is taken."""
from copy import deepcopy

import numpy as np

from ..xps_fitting import REGIONS
from .diagnostics import measure, weak_signal
from .planning import route, scan_key, screen_survey
from .pipeline import interpret, companion_rules
from .strategies import (CHEMISTRY, PAIR, atomic_percent, calibration, common_motion,
                         comparable, overall, quantifications, window_options)

NODES = ('', '质量与样品核查', '选择谱区', '能量校正', '重叠、背景与窗口',
         '候选化学态', '峰型与物理约束', '拟合合理性', '定量与比较', '科研结论核验')


class Analysis:
    def __init__(self, study, read_curve, solve, defaults, *, acquire=None, advise=None,
                 progress=None, fixed=None, evidence=None, companions=None, constraints=None):
        self.study = study
        self.read = read_curve
        self.solve = solve
        self.defaults = defaults
        self.acquire = acquire
        self.advise = advise
        self.progress = progress
        self.fixed = fixed
        self.evidence = study.get('evidence',[]) if evidence is None else evidence
        self.companions = companions
        self.constraints = constraints or {}
        self.practice = study.get('charbench',{})
        self.trace, self.failures, self.requests = [], [], []
        self.results, self.metrics, self.signals, self.options, self.axes = {}, {}, {}, {}, {}
        self.attempts, self.priors = {}, {}
        self.pending, self.checked = [], set()
        self.key = self.primary = None
        self.initial = True
        self.survey = {}
        self.advice = {}
        self.next_reason = ''
        self.alerts = []
        self.revisits = set()
        self.merged = set()
        self.finding = None
        self.joint = None

    def run(self):
        handlers = (None, self.quality, self.choose, self.calibrate, self.window,
                    self.states, self.physical, self.judge, self.quantify, self.conclude)
        node = 1
        while node:
            if self.progress:
                self.progress(node, self.key, len(self.trace))
            key = self.key
            try:
                target, reason = handlers[node]()
            except ValueError as error:
                if self.fixed or not self.key or node not in (3,4,5,6):
                    raise
                self.failures.append({'region':self.key,'reason':str(error)})
                self.options[self.key] = []
                target, reason = 9, '该分支不可行，保留其余谱区。'+str(error)
            self.trace.append(dict(node=node, title=NODES[node], region=self.key if node==2 else key,
                                   next=target, detail=reason))
            node = target
        for key, item in self.results.items():
            item['result']['execution_path'] = [t for t in self.trace if t['region'] in (None,key)]
        return self

    def obtain(self, names, reason):
        names = [n for n in names if n not in self.checked]
        if not names:
            return
        self.checked.update(names)
        if self.acquire:
            self.acquire(self.study, names)
        for name in names:
            ok = name in self.practice.get('observations',{}) if self.acquire else any(
                r['key']==scan_key(name) for r in self.study['regions'])
            self.requests.append(dict(name=name, reason=reason, status='ok' if ok else 'unavailable'))
            if not ok:
                continue
            for role, stats in self.practice.get('observations',{}).get(name,{}).items():
                if role in PAIR and 'snr' in stats:
                    self.metrics.setdefault(scan_key(name),{})[role] = stats

    def quality(self):
        if self.initial:
            self.initial = False
            names, self.rationale = route(self.study)
            if self.fixed:
                self.pending = [self.fixed]
            elif self.acquire:
                self.pending = list(self.practice['requested'])
            else:
                offered = [r['key'] for r in self.study['regions']]
                self.pending = list(dict.fromkeys([scan_key(n) for n in names if scan_key(n) in offered]+offered))
            self.primary = scan_key(self.pending[0]) if self.pending else None
            self.survey = self.practice.get('survey',{}) or {
                role:screen_survey(self.read(desc),names) for role,desc in self.study.get('surveys',{}).items()}
            if not self.pending:
                self.requests.extend(dict(name=n,reason=self.rationale,status='unavailable') for n in names)
                self.alerts.append('没有可测窄谱，请按计划补测。'+'、'.join(names))
                return 9, self.alerts[-1]
            self.next_reason = self.rationale
            if self.study.get('digitization',{}).get('confirmation_status')=='awaiting_confirmation':
                raise ValueError('图片曲线尚未确认')
            if self.advise and self.pending:
                self.advice = self.advise(self.study, self.survey, list(self.pending))
                priority = self.advice.get('priority',[])
                self.pending = list(dict.fromkeys([n for n in priority if n in self.pending]+self.pending))
            suspicious = [n for n in self.pending if any(n in s and weak_signal(s[n]) for s in self.survey.values())]
            if suspicious and self.acquire:
                self.observed_weak = suspicious
                self.obtain(suspicious,'全谱预期信号异常，核查原始窄谱')
                return 1, '全谱信号不明确，申请窄谱复核 '+'、'.join(suspicious)
            if not self.fixed:
                if suspicious:
                    self.alerts.append('全谱检出异常，需核对独立窄谱 · '+'、'.join(suspicious))
                if not self.survey:
                    self.alerts.append('未提供全谱，不能核验全元素组成。')
                if not self.study.get('relationships'):
                    self.alerts.append('没有确认的配对关系，仅作单样品分析。')
            return 2, f'核查 {len(self.survey)} 张全谱，保留缺测标记。'+self.rationale
        if self.key is None:
            anomalies = [n for n in self.observed_weak if any(weak_signal(m) for m in self.metrics.get(scan_key(n),{}).values())]
            supplements = [n for n in self.pending if any(t in n for t in ('respot','bare','cap'))]
            if anomalies:
                self.alerts.append('窄谱仍弱，暂停对应测点定量，核查样品覆盖和空间代表性。')
                if set(supplements)-self.checked:
                    self.obtain(supplements,'预期信号异常，核查换点、裸膜与覆盖层')
                    return 1, '复查补测，独立测点不替代原测点'
            return 2, '已复核全谱异常，弱信号仅作记录。'
        weak = '、'.join(self.study['labels'].get(r,r) for r,m in self.metrics[self.key].items() if weak_signal(m))
        self.alerts.append(f"{self.region['label']} {weak} 信号弱，暂停该样品定量，核查原谱和膜层。")
        supplements = [n for n in self.pending if any(t in n for t in ('respot','bare','cap','fresh','repeat'))]
        if self.acquire and set(supplements)-self.checked:
            self.obtain(supplements,'复查异常测点')
            return 1, '补测后重新检查样品，不合并不同测点'
        if not self.signals[self.key]:
            if self.fixed:
                self.result = self.solve(self.region,self.curves,self.hints)
            return 8, '无可信峰，跳过拟合和定量，仅记录疑点'
        return 3, '独立分析通过筛查的样品，禁止配对推断'

    def choose(self):
        name = self.pending.pop(0)
        self.key = scan_key(name)
        self.obtain([name], self.next_reason)
        self.region = next((r for r in self.study['regions'] if r['key']==self.key),None)
        if self.region is None:
            return 9, f'{name} 未取得或为独立补测，仅核对实测记录'
        self.curves = {r:self.read(d) for r,d in self.region['spectra'].items()}
        self.metrics.setdefault(self.key,{}).update({r:measure(c) for r,c in self.curves.items()})
        self.signals[self.key] = overall(self.curves)
        self.hints = deepcopy(self.constraints.get(self.key, self.defaults))
        self.original = deepcopy(self.hints)
        self.tried = set()
        self.result = None
        self.attempts.setdefault(self.key,[])
        if any(weak_signal(m) for m in self.metrics[self.key].values()):
            return 1, f'{name} 窄谱检出异常，返回质量检查'
        return 3, f'选择 {name}，核对 {len(self.curves)} 条测量及配套证据'

    def calibrate(self):
        method, shifts = calibration(self.key, self.original, self.study, self.metrics,
                                     self.practice.get('observations',{}), 'relative' in self.tried)
        if self.fixed or any(self.original.get('energy_shifts',{}).values()):
            shifts = self.original.get('energy_shifts',{})
            method = '保留指定能量轴' if not any(shifts.values()) else '专家指定校正'
        self.hints['energy_shifts'] = shifts
        self.axes[self.key] = dict(method=method, shifts=shifts)
        return 4, method+' · '+str(shifts or '无平移')+'。不以未知碳峰强制对齐。'

    def window(self):
        key = self.key
        crop, uniform, self.grid = window_options(key,self.curves,self.hints)
        self.crop, self.uniform = crop, uniform
        overlap = {'ru3p':'检查 Ru 3d 与 C 1s 重叠，优先独立 Ru 3p',
                   'co2p':'检查换源干扰','s2p':'核对双峰与差分荷电',
                   'pb4f':'检查两支肩峰和损失尾','o1s':'核对基底、吸附及残留'}.get(key,'核对邻峰和窗口端点')
        if 'crop' in self.tried:
            self.hints.update(crop)
        if 'loss' in self.tried:
            self.hints['background'] = 'Tougaard'
        if self.hints['background']=='Tougaard' and not uniform:
            raise ValueError('不等步长不使用有限窗 Tougaard')
        if not self.fixed and key=='o1s' and all('一种氧环境' in d.get('acquisition',{}).get('marker','')
                                                 for d in self.region['spectra'].values()):
            self.priors[key] = ['单一氧标记，用于核对差分荷电']
            return 8, '采集记录指定单一氧标记，不将电势分布拆分为新化学环境'
        if not self.fixed and self.study.get('analysis_goal')=='signal_only':
            return 8, '研究目标只比较整体信号，跳过化学分峰'
        return 5, f"{overlap}。背景 {self.hints['background']}，窗口 {self.hints.get('window_min') or '原下限'} 至 {self.hints.get('window_max') or '原上限'}"

    def states(self):
        key, h = self.key, self.hints
        hypotheses = list(CHEMISTRY.get(key, ('独立局部环境','未分辨的共同信号')))
        if key in self.merged:
            self.priors[key] = ['合并信号，化学环境未分辨']
            return 6, '排除缺乏独立证据的分态解释，仅保留整体包络'
        if h.get('state_priors'):
            hypotheses = [p['name'] for p in h['state_priors']]
        elif self.region.get('reference_model') and h['model']=='auto':
            hypotheses = ['声明的参考包络 '+self.region['reference_model']]
        elif 'simplify' in self.tried:
            h['component_count'] = self.simpler
            h['initial_centers'] = []
            hypotheses = ['合并缺乏独立支撑的邻近峰组']
        elif not self.fixed and not any(h.get(k) for k in ('centers','centers_by_role','initial_centers','component_count','component_counts')):
            starts = self.advice.get('starts',{}).get(key,[])
            lo,hi = REGIONS[key]['bounds']
            split = REGIONS[key]['split']
            valid = [v for v in starts if lo<v<hi and all(
                max(c['x'][0]+h['energy_shifts'].get(r,0),h.get('window_min') or -np.inf)<v and
                v+split<min(c['x'][-1]+h['energy_shifts'].get(r,0),h.get('window_max') or np.inf)
                for r,c in self.curves.items())]
            h['initial_centers'] = sorted(set(valid))[:3]
        self.priors[key] = hypotheses
        return 6, '竞争解释 · '+' / '.join(hypotheses)+f"。额外起点 {h.get('initial_centers',[])}"

    def physical(self):
        h = self.hints
        if self.key in self.merged:
            return 7, '合并信号使用原始窗口和端点基线，不再引入分峰自由度'
        if not self.fixed and not self.region.get('reference_model'):
            h['fwhm_min'] = max(2*self.grid, h['fwhm_min'])
            if h['fwhm_min']>=h['fwhm_max']:
                return 8, '步长不能支持指定峰宽，剪除分峰分支'
        if 'shape' in self.tried:
            h['initial_centers'] = h.get('initial_centers',[])[:min(self.retry_counts.values())]
            h.update(shape='Lorentzian',background=self.retry_background,component_counts=self.retry_counts)
        if self.result and self.attempts[self.key] and self.attempts[self.key][-1]['constraints']==h:
            return 7, '能轴未变，复用同一拟合检验相对能差'
        self.result = self.solve(self.region, self.curves, h)
        s = self.result['model_space'].get('pruning',{})
        self.attempts[self.key].append(dict(constraints=deepcopy(h),space=s, search=self.result['search'],
                                             winner=self.result['recommended_id'],
                                             models=[dict(id=c['id'],counts=c['component_counts'],shape=c['shape'],
                                                          background=c['background'],status=c['eligibility'],
                                                          reasons=c['reasons'],delta=c['delta_aicc'])
                                                     for c in self.result['candidates']],
                                             diagnostic_reasons=list(dict.fromkeys(reason for c in self.result['candidates']
                                                                                  for reason in c['reasons']))))
        return 7, f"先验 {s.get('prior',0)} → 专家约束 {s.get('constrained',0)} → 可行 {s.get('feasible',0)}，实际完成 {self.result['evaluated_models']}"

    def judge(self):
        r, h = self.result, self.hints
        if self.key in self.merged:
            return 8, '保留拟合记录供复核，剔除分态定量'
        chosen = next((c for c in r['candidates'] if c['id']==r['recommended_id']),None)
        best = chosen or next((c for c in r['candidates'] if c['eligibility']=='review_required'),None)
        if not self.fixed and best and not r['search']['uncomputed']:
            motion = common_motion(self.metrics)
            if motion and not h['energy_shifts'] and 'relative' not in self.tried:
                self.tried.add('relative')
                self.alerts.append(motion)
                return 3, motion+'，转用相对能差，禁止按绝对峰位定态'
            reason = self.chemical_limit(self.key)
            if chosen and reason:
                self.merged.add(self.key)
                if not reason.startswith('缺少'):
                    self.alerts.append(reason)
                return 5, reason
            if not chosen:
                reasons = '。'.join(best['reasons'])
                locked = any(self.original.get(k) for k in ('component_count','component_counts','centers','centers_by_role','initial_centers','state_priors'))
                if '相邻' in reasons and best['component_count']>1 and not locked and 'simplify' not in self.tried and 'shape' not in self.tried:
                    self.simpler = max(1,best['component_count']-1)
                    self.tried.add('simplify')
                    return 5, '相邻组分重叠，回退并减少环境数'
                if '残差' in reasons or '边缘' in reasons:
                    if self.crop and 'crop' not in self.tried and all(self.original.get(k) is None for k in ('window_min','window_max')):
                        self.tried.add('crop')
                        return 4, '连续残差或边界触碰，重选包含完整主支和次支的共同窗口'
                    if self.uniform and 'loss' not in self.tried and self.original['background']=='auto' and not r['reference_model']:
                        self.tried.add('loss')
                        return 4, '系统残差仍在，尝试有限窗口 Tougaard 损失背景'
                if not locked and not r['reference_model'] and 'shape' not in self.tried and h['shape']=='auto':
                    self.tried.add('shape')
                    self.retry_background = best['background']
                    self.retry_counts = best['component_counts']
                    return 6, '保留当前峰组数和背景，回查长尾峰型'
        if not chosen:
            return 8, '未通过诊断，停止分态定量，仅保留可检验的整体观测'
        if r['identifiable'] is False:
            return 8, '参考包络不可区分，合并信号'
        return 8, f"诊断通过 {r['search']['eligible']} 个，保留不同结构的近优解"

    def chemical_limit(self, key):
        if self.study.get('relationships') and not all(r in self.signals[key] for r in PAIR):
            return f"{self.region['label']} 缺少有效配对，不报告分态份额"
        if key in ('cu2p','culmm','zn2p','znlmm'):
            for c in companion_rules(self.study,self.region):
                if c['missing_roles'] and not any(scan_key(n)==c['region'] for n in self.pending):
                    return f"缺少{REGIONS[c['region']]['label']}，无法{c['purpose']}"
        if key=='pb4f' and all(r in self.signals[key] for r in PAIR):
            a,b = (self.region['spectra'][r].get('acquisition',{}).get('exposure_start') for r in PAIR)
            if a!=b:
                return '首扫曝光不匹配，撤回分态比较，核对同点复测和新点测量'
        return ''

    def quantify(self):
        key = self.key
        if self.result is not None:
            interpret(self.study,self.region,self.result,self.evidence,self.companions)
            self.results[key] = dict(region=self.region, constraints=deepcopy(self.hints), result=self.result)
        self.options[key] = quantifications(self.region,None if key in self.merged else self.result,self.signals[key],
                                             self.axes.get(key,{}).get('shifts',{}))
        if not comparable(self.region,self.signals[key],self.study):
            self.options[key] = [o for o in self.options[key] if o['method']!='积分宽度']
        return 9, '可报告 '+'、'.join(dict.fromkeys(o['method'] for o in self.options[key])) if self.options[key] else '暂停该谱区定量'

    def conclude(self):
        key = self.key
        missing = [c for c in companion_rules(self.study,self.region) if c['missing_roles']] if key and self.region else []
        if self.acquire:
            for c in missing:
                name = next((n for n in self.practice['requested'] if scan_key(n)==c['region']),
                            REGIONS[c['region']]['label'])
                if name not in self.checked and name not in self.pending:
                    self.pending.append(name)
        if self.pending:
            needed = {c['region'] for c in missing}
            priority = next((n for n in self.pending if scan_key(n) in needed),None)
            if not priority and (not self.options.get(key) or
                                 (key in self.results and not self.results[key]['result']['recommended_id'])):
                priority = next((n for n in self.pending if n in ('VB','Au 4f','Instrument calibration') or 'repeat' in n),None)
            if priority:
                self.pending.remove(priority)
                self.pending.insert(0,priority)
            self.next_reason = '补取判别证据' if priority else '核验竞争解释及配套谱'
            return 2, f"{self.next_reason} · {self.pending[0]}"
        if not self.fixed:
            for region_key in self.axes:
                if region_key in self.revisits or any(self.constraints.get(region_key,{}).get('energy_shifts',{}).values()):
                    continue
                method, shifts = calibration(region_key, self.defaults, self.study, self.metrics, self.practice.get('observations',{}))
                if shifts and shifts != self.axes[region_key]['shifts']:
                    self.revisits.add(region_key)
                    self.pending.append(region_key)
                    self.checked.add(region_key)
                    self.next_reason = f'补测提供 {method}，回查 {region_key} 的能量参考'
                    return 2, self.next_reason
        if self.companions is None:
            self.companions = {}
            for k,item in self.results.items():
                result = item['result']
                claims = result['claims']
                if claims and all(c['status']=='supported' for c in claims):
                    self.companions[k] = dict(evidence_supported=True, roles=list(item['region']['spectra']))
        for k,item in self.results.items():
            interpret(self.study,item['region'],item['result'],self.evidence,self.companions)
            if any(c['missing_roles'] for c in item['result']['companion_checks']) and k in ('cu2p','culmm','zn2p','znlmm'):
                self.options[k] = [o for o in self.options[k] if not o['candidate_id']]
        if not self.fixed and self.study.get('analysis_goal')!='signal_only':
            from .paired import assess
            obs = dict(self.practice.get('observations',{}))
            descriptors = {}
            for region in self.study['regions']:
                k = region['key']
                name = {'ru3p':'Ru 3p3/2','ni2p':'Ni 2p3/2 and satellites','cu2p':'Cu 2p3/2'}.get(k,REGIONS[k]['label'])
                descriptors[name] = region['spectra']
                if name not in obs and k in self.metrics:
                    obs[name] = {r:dict(m,acquisition=region['spectra'][r].get('acquisition',{}))
                                 for r,m in self.metrics[k].items()}
            pairs = {}
            for name in ('S 2p','O 1s','O 1s-repeat','S 2p-repeat','Ru 3p3/2','Ni 2p3/2 and satellites'):
                roles = obs.get(name,{})
                if not all(r in roles and not weak_signal(roles[r]) and
                           'count' in str(roles[r]['acquisition'].get('intensity_unit','')).lower() for r in PAIR):
                    continue
                if name in descriptors:
                    pairs[name] = {r:self.read(descriptors[name][r]) for r in PAIR}
                else:
                    pairs[name] = {r:self.read({'file':'evaluator/'+roles[r]['file']}) for r in PAIR}
            if self.study.get('relationships'):
                if self.primary=='o1s' and 'Sn 3d' in obs and {'substrate','residue'}<=obs.get('O 1s',{}).keys() and 'residue' in obs.get('C 1s',{}):
                    for name in ('O 1s','C 1s','Sn 3d'):
                        pairs[name] = {r:self.read({'file':'evaluator/'+m['file']}) for r,m in obs[name].items()}
                self.finding = assess(obs,pairs,self.axes,self.primary)
                if not self.constraints:
                    from .joint import solve
                    def read_scan(name,role):
                        if role in descriptors.get(name,{}):
                            return self.read(descriptors[name][role])
                        return self.read({'file':'evaluator/'+obs[name][role]['file']})
                    self.joint = solve(self.primary,obs,self.axes,read_scan)
                    if self.primary=='pb4f' and 'Pb 4f fresh' in obs and self.finding:
                        from .joint import exposure_series
                        series = exposure_series(obs,read_scan)
                        if series:
                            self.finding['parameters']['fresh_spots']=series
                            if series['passed']:
                                lo,hi=series['interval']
                                self.finding['checks'].append(f"等曝光新点固定支比双线拟合，低结合能型平均差 {series['delta']:+.2f} 个百分点，逐组去一点范围 {lo:+.2f} 至 {hi:+.2f}。")
                                if lo<=0<=hi:
                                    self.finding['conclusion']+='等曝光新点未分辨出稳定差异。'
                            else:
                                self.alerts.append('新点双线拟合诊断未通过，仅比较整体观测。')
        self.atomic = atomic_percent(self.study['regions'],self.signals)
        self.alerts = list(dict.fromkeys(self.alerts))
        self.proposals = proposals(self)
        if not self.proposals:
            return 0, '无可报告的主谱或辅助观测，暂停结论并记录缺测'
        outcome = '有条件支持材料变化' if any(p['status']=='conditional' for p in self.proposals) else '仅支持观测，列出证据缺口'
        if self.joint and not self.joint['reasons']:
            outcome = self.joint['conclusion']
        elif self.finding:
            outcome = self.finding['conclusion']
        return 0, f'{outcome}，交专家选择 {len(self.proposals)} 套方案'


def proposals(flow):
    """Construct distinct, internally consistent bundles. No cross-window AICc ranking."""
    records = {r['key']:r for r in flow.study['regions']}
    unavailable = flow.practice.get('unavailable',[])
    gaps = []
    gaps.extend(flow.alerts)
    gaps.extend(f"{f['region']} · {f['reason']}" for f in flow.failures)
    checks = list(flow.practice.get('cross_checks',[]))
    motion = common_motion(flow.metrics)
    if motion:
        gaps.append(motion)
    for key, item in flow.results.items():
        result = item['result']
        if not result['recommended_id']:
            gaps.append(f"{item['region']['label']} 分峰诊断未通过，仅报告整体观测")
        elif result['identifiable'] is False:
            gaps.append(f"{item['region']['label']} 参考环境不可区分")
        for c in result.get('companion_checks',[]):
            if c['missing_roles']:
                labels = '、'.join(flow.study['labels'].get(role,role) for role in c['missing_roles'])
                gaps.append(f"缺少{REGIONS[c['region']]['label']}（{labels}），需{c['purpose']}")
        if result.get('comparison_limitation'):
            gaps.append(result['comparison_limitation'])
    gaps.extend(f'缺少{n}，不能用其他谱区替代判别证据' for n in unavailable if not any(g.startswith('缺少'+n) for g in gaps))
    if flow.study.get('analysis_goal')!='signal_only' and not flow.results:
        gaps.append('没有可报告的分态模型')
    if not flow.atomic:
        gaps.append('未提供同尺度、逐元素灵敏度因子，跳过原子百分比')
    available = {k:v for k,v in flow.options.items() if v}
    if not available:
        return []
    focus = flow.primary if flow.primary in available else next(iter(available))
    if focus != flow.primary:
        gaps.append('目标主谱缺失，仅核对辅助测量')
    if flow.primary in flow.signals and not all(r in flow.signals[flow.primary] for r in PAIR):
        gaps.append('主谱未形成有效配对，不能从单侧推断变化方向')
    # A component interpretation is offered only for a numerically qualified fit.
    alternatives = [v for v in available[focus] if v['candidate_id']]
    signals = [v for v in available[focus] if not v['candidate_id']]
    choices = (alternatives[:2] + signals)[:3]
    bundles = []
    for i, primary in enumerate(choices):
        plan, evidence = {}, list(checks)
        for k, opts in available.items():
            region = records[k]
            if k==focus:
                value = primary
            elif primary['candidate_id']:
                value = opts[0]
            else:
                value = next((v for v in opts if v['method']==primary['method']),
                             next(v for v in opts if not v['candidate_id']))
            selected = deepcopy(value)
            if value['method'] in ('净面积','积分宽度'):
                selected['basis'] += '。窗口范围使用原始能量轴'
            args = flow.results.get(k,{}).get('constraints',{})
            selected.update(label=region['label'], calibration=flow.axes.get(k,{}),
                            hypotheses=flow.priors.get(k,[]), signals=flow.signals[k])
            if value['candidate_id']:
                model = next(c for c in flow.results[k]['result']['candidates'] if c['id']==value['candidate_id'])
                selected.update(constraints=args, window={r:[f['plot']['x'][0],f['plot']['x'][-1]]
                                for r,f in model['fits'].items() if f['plot']},
                                diagnostics={r:{'rmse':f['metrics']['rmse'],'lag1':f['metrics']['residual_lag1']}
                                             for r,f in model['fits'].items()})
            else:
                selected.update(background='线性端点', shape='不分峰',
                                window={r:s['window_eV'] for r,s in flow.signals[k].items()})
            plan[k] = selected
        for k, item in plan.items():
            if item['method']=='峰位' and comparable(records[k],flow.signals[k],flow.study):
                delta = item['values']['target']-item['values']['control']
                evidence.append(f"{item['label']} 表观峰顶差 {delta:+.3f} eV，未证明同态")
            if item['method']=='积分宽度':
                a,b = (item['ranges'][r] for r in PAIR)
                delta = item['values']['target']-item['values']['control']
                evidence.append(f"{item['label']} 整体积分宽度变化 {delta:+.3f} eV，端点敏感范围 {b[0]-a[1]:+.3f} 至 {b[1]-a[0]:+.3f} eV")
            if item['method']=='净面积' and comparable(records[k],flow.signals[k],flow.study):
                scales = [records[k]['spectra'][r]['acquisition'].get('quant_scale') for r in PAIR]
                if scales[0] and scales[0]==scales[1]:
                    a,b = (item['ranges'][r] for r in PAIR)
                    evidence.append(f"{item['label']} 净积分差的端点敏感范围 {b[0]-a[1]:+.3g} 至 {b[1]-a[0]:+.3g} 强度·eV")
        # Relative differences cancel a common translation, not local charging.
        if primary['method']=='峰位' and comparable(records[focus],flow.signals[focus],flow.study):
            for k, item in plan.items():
                if k==focus or item['method']!='峰位' or not comparable(records[k],flow.signals[k],flow.study):
                    continue
                a,b = [primary['values'][r]-item['values'][r] for r in PAIR]
                evidence.append(f"{plan[focus]['label']} 相对 {item['label']} 峰顶间距变化 {b-a:+.3f} eV")
        state = 'observations_only'
        result = flow.results.get(focus,{}).get('result',{})
        if primary['candidate_id'] and comparable(records[focus],flow.signals[focus],flow.study) and not any(c['missing_roles'] for c in result['companion_checks']) and result.get('identifiable') and not result.get('comparison_limitation') and not motion and not flow.failures:
            from .evidence import claims_for
            from ..xps_fitting import compare_fractions
            claims = claims_for(flow.study,dict(result,analysis_id=primary['candidate_id']),flow.evidence,flow.companions)
            if claims and all(c['status']=='supported' for c in claims):
                model = next(c for c in result['candidates'] if c['id']==primary['candidate_id'])
                rows = compare_fractions(result['candidates'],model,result['model_space']['reference_snapshot'],True)
                stable = [row for row in rows if np.prod(row['model_sensitivity_range_pp'])>0]
                if stable:
                    state = 'conditional'
                    conclusion = '在已确认归属及可比采集条件下，参考环境的窗口信号变化方向稳定。'
                    evidence.extend(f"{r['label']} {r['delta_percentage_points']:+.2f} 个百分点，模型敏感范围 "
                                    f"{r['model_sensitivity_range_pp'][0]:+.2f} 至 {r['model_sensitivity_range_pp'][1]:+.2f}"
                                    for r in stable)
        if primary['method']=='净面积':
            evidence.append('净积分范围反映端点选择敏感性。无共同强度尺度时只列单样品观测。')
        if primary['candidate_id']:
            evidence.append('核查峰组的背景依赖性及竞争解释，低误差不能证明物种存在。')
        title = f"{records[focus]['label']} · {primary['method']}"
        if primary['candidate_id']:
            title += ' · '+' / '.join(f'{dict(control="对照",target="处理",reference="参考").get(r,r)} {len(v)} 组' for r,v in primary['values'].items())
        if state=='observations_only':
            observation = next((note for note in evidence if note.startswith(records[focus]['label'])),None)
            observed = observation or f"{records[focus]['label']} 可报告{primary['method']}"
            conclusion = observed.rstrip('。')+'。化学变化方向与幅度尚缺独立证据。'
        if flow.finding and state=='observations_only':
            state = flow.finding['status']
            conclusion = flow.finding['conclusion']
            evidence.extend(flow.finding['checks'])
            if flow.finding.get('parameters',{}).get('rounds'):
                evidence.append('匿名峰组只描述未校正原谱。荷电复制检验另用对照整包络，不按原谱峰数判定物种。')
        bundles.append(dict(paired_test=flow.finding,id=f'P{i+1}', title=title, focus=focus, rationale=flow.rationale, regions=plan, status=state,
                            conclusion=conclusion, checks=evidence, gaps=list(dict.fromkeys(gaps)),
                            atomic_percent=flow.atomic))
    if flow.joint:
        joint = flow.joint
        if joint['reasons']:
            for plan in bundles:
                plan['gaps'].append(joint['conclusion'])
        else:
            base = deepcopy(next(p for p in bundles if not p['regions'][focus]['candidate_id']))
            method='联合差谱' if joint['mode']=='contrast' else '联合包络'
            base.update(title=records[focus]['label']+' · '+method,joint=joint,
                        status=joint['status'],conclusion=joint['conclusion'],checks=checks+joint['checks'])
            if flow.finding and focus=='co2p':
                base['checks'].extend(flow.finding['checks'])
                base['checks'].append('换源后目标仍有铁窗信号，需复查外来铁及背景干扰。')
            base['checks'].append('下列单窗指标供核对。联合模型在原始计数谱上独立计算，物种指认仍需独立证据。')
            if joint['mode']=='absolute':
                base['checks'].append(f"{joint['labels'][1]} · 对照 {joint['fractions'][0]:.2f}% → 处理 {joint['fractions'][1]:.2f}%")
            base['gaps']=[s for s in base['gaps'] if '分峰诊断未通过' not in s or not s.startswith(records[focus]['label'])]
            if joint['mode']=='contrast':
                base['gaps'].append('绝对拟合未通过，差谱投影依赖近似参考线形。不能把误差传播范围当作系统误差上限。')
            bundles = [base]+bundles[:2]
            for i,plan in enumerate(bundles):
                plan['id']=f'P{i+1}'
    return bundles
