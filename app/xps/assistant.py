"""Task briefs, curated expert rules and evidence-bound DeepSeek assistance."""
import json
import os
import uuid
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import Response
from pydantic import Field, ValidationError

from .. import xps_api as legacy
from ..xps_fitting import REGIONS, ROOT
from .rounds import mutation_lock, repo
from .schemas import StrictModel
from . import discovery
from .workbench import plan_for_study
from .pipeline import selected_id
from .reporting import assemble_report, fitting_section

router = APIRouter(prefix='/api/xps', tags=['XPS 专家与推理'])
LITERATURE = json.loads((ROOT / 'datasets/xps/literature.json').read_text(encoding='utf-8'))


@router.post('/literature/search')
def search_literature(request: discovery.SearchRequest, x_deepseek_key: str | None = Header(default=None)):
    if request.region not in REGIONS:
        raise HTTPException(422, '请选择支持的窄谱区')
    result = discovery.search(request, literature_for({request.region}))
    if request.extract and result['sources']:
        try:
            answer, _ = deepseek_json(discovery.PROMPT, {
                'query': result['query'], 'sources': result['sources']}, x_deepseek_key)
            discovery.add_drafts(result, answer)
        except HTTPException as exc:
            result['warnings'].append(exc.detail)
    return result


@router.get('/literature')
def literature():
    return LITERATURE


def literature_for(regions):
    rules = [r for r in LITERATURE['rules'] if '*' in r['regions'] or regions.intersection(r['regions'])]
    values = [v for v in LITERATURE['values'] if v['region'] in regions]
    cited = {s for r in rules for s in r['sources']} | {v['source'] for v in values}
    return {**LITERATURE, 'rules': rules, 'values': values,
            'sources': {k: v for k, v in LITERATURE['sources'].items() if k in cited}}


class TaskBrief(StrictModel):
    task_id: str = Field(min_length=1)
    measurement_type: str = 'XPS'
    scenario: str = ''
    question: str = Field(min_length=1)
    measurement_notes: list[str] = Field(default_factory=list)
    initial_files: dict[str, str] = Field(default_factory=dict)
    on_demand: str = ''
    submission: list[str] = Field(default_factory=list)


@router.put('/studies/{identifier}/brief')
def save_brief(identifier: str, request: TaskBrief):
    with mutation_lock:
        study = legacy.get_study(identifier)
        study.update(task_brief=request.model_dump(), scenario=request.scenario,
                     question=request.question, notes=request.measurement_notes)
        legacy.save(study)
    return {'brief': request.model_dump(), 'note': '任务中的路径仅作为资料清单保存；请另行上传实际光谱。'}


def validate_constraints(value):
    constraints = legacy.Constraints.model_validate(value)
    if constraints.fwhm_min >= constraints.fwhm_max:
        raise ValueError('FWHM 下限必须小于上限')
    if constraints.reference_width_min >= constraints.reference_width_max:
        raise ValueError('参考宽度下限必须小于上限')
    if constraints.window_min is not None and constraints.window_max is not None and constraints.window_min >= constraints.window_max:
        raise ValueError('拟合窗口下限必须小于上限')
    return constraints


class ExpertRule(StrictModel):
    title: str = Field(min_length=1)
    region: str
    applicability: str = Field(min_length=1)
    source: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    constraints: dict = Field(default_factory=dict)


@router.get('/expert-rules')
def list_rules(region: str | None = None):
    return [r for r in repo().list('expert-rule') if region is None or r['region'] == region]


@router.put('/expert-rules/{identifier}')
def save_rule(identifier: str, request: ExpertRule):
    if request.region not in REGIONS:
        raise HTTPException(422, '请选择支持的窄谱区')
    try:
        validate_constraints(request.constraints)
    except (ValidationError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc
    old = repo().get('expert-rule', identifier)
    value = {**request.model_dump(), 'id': identifier, 'revision': (old or {}).get('revision', 0)+1,
             'updated_at': datetime.now(timezone.utc).isoformat()}
    repo().put('expert-rule', identifier, '', value)
    return value


@router.get('/assistant/status')
def assistant_status():
    return {'configured': bool(os.environ.get('DEEPSEEK_API_KEY')),
            'model': os.environ.get('DEEPSEEK_MODEL', 'deepseek-v4-pro'), 'reasoning_effort': 'max'}


class AssistantInput(StrictModel):
    region: str | None = None
    run_id: str | None = None
    candidate_id: str | None = None
    workflow_id: str | None = None
    instruction: str = ''


def evidence_packet(identifier, request, *, study=None, runs=None):
    study = study if study is not None else legacy.get_study(identifier)
    runs = runs if runs is not None else study.get('runs', [])
    selection = None
    if not request.workflow_id and not request.region and not request.run_id and study.get('workflows'):
        latest = study['workflows'][-1]
        if latest.get('decision',{}).get('status') in ('accepted','deferred'):
            request = request.model_copy(update={'workflow_id':latest['id']})
    if request.workflow_id:
        workflow = next((w for w in study.get('workflows', []) if w['id'] == request.workflow_id), None)
        if workflow is None:
            raise HTTPException(422, '整组分析记录不存在')
        runs = [r for r in runs if r['id'] in workflow['run_ids']]
        study = workflow.get('context_snapshot', study)
        if 'proposals' in workflow:
            decision = workflow['decision']
            selection = dict(workflow_id=workflow['id'],decision=decision,
                             proposals=workflow['proposals'] if decision['status']=='pending' else
                             [p for p in workflow['proposals'] if p['id']==decision['proposal_id']])
            if decision['status']!='pending':
                if request.region or request.run_id or request.candidate_id:
                    raise HTTPException(422,'整组决策和单轮候选需分别生成报告')
                # The selected bundle already contains its parameters and observed quantities.
                runs = []
    if request.candidate_id and not request.run_id:
        raise HTTPException(422, '指定候选时必须指定分析轮次')
    if request.run_id:
        runs = [r for r in runs if r['id'] == request.run_id]
        if not runs:
            raise HTTPException(422, '该轮次不属于当前任务')
    else:
        # Latest result for each region; never mix successive expert revisions.
        runs = list({r['request']['region']: r for r in runs}.values())
    if request.region:
        if request.region not in {r['key'] for r in study['regions']}:
            raise HTTPException(422, '当前任务未提供该窄谱区')
        runs = [r for r in runs if r['request']['region'] == request.region]
    summaries = []
    for run in runs:
        result = run['result']
        decision = result.get('decision', {}).get('status', 'pending')
        if decision != 'pending' and request.candidate_id and request.candidate_id != selected_id(result):
            raise HTTPException(422, '本轮已有专家决策，请在新轮次重新选择后生成报告')
        chosen_id = request.candidate_id or selected_id(result)
        selected = next((c for c in result['candidates'] if c['id'] == chosen_id), None)
        if request.candidate_id and selected is None:
            raise HTTPException(422, '该候选不属于所选轮次')
        if not selected and decision == 'pending':
            review = result.get('review_ids', [])
            selected = next((c for c in result['candidates'] if c['id'] in review), next(iter(result['candidates']), None))
        chosen = result['candidates'][:8] if selected else []
        if selected and selected not in chosen:
            chosen = [*chosen[:7], selected]
        if not selected or selected['id'] != selected_id(result):
            result = {**result, 'claims':[], 'comparisons':[], 'evidence_status':'insufficient'}
        if decision in ('signal_only','deferred'):
            result = {**result, 'oxygen_checks':{}, 'recommended_id':None, 'shortlist':[], 'alternative_ids':[]}
        candidates = [{k: v for k, v in c.items() if k != 'fits'} | {
            'fits': {role: {k: v for k, v in f.items() if k != 'plot'} | {
                'fit_window_eV': [min(f['plot']['x']), max(f['plot']['x'])] if f.get('plot') else None
            } for role, f in c['fits'].items()}
        } for c in chosen]
        summaries.append({'id': run['id'], 'request': run['request'],
                          'result': {k: v for k, v in result.items() if k not in ('candidates', 'model_overview')},
                          'candidates': candidates, 'selected_candidate_id': selected['id'] if selected else None})
    brief = legacy.task_brief(study) or TaskBrief(task_id=study.get('case_id') or study['id'],
        scenario=study.get('scenario', ''), question=study['question'],
        measurement_notes=study.get('notes', [])).model_dump()
    return {'study_id': identifier, 'brief': brief, 'scenario': brief['scenario'],
            'question': brief['question'], 'samples': study.get('samples', []), 'labels': study.get('labels', {}),
            'spectra_metadata': [{'region': r['key'], 'samples': {
                role: {k: v for k, v in desc.items() if k not in ('data', 'original_content')}
                for role, desc in r['spectra'].items()}} for r in study['regions']],
            'relationships': study.get('relationships', []), 'evidence': study.get('evidence', []),
            'plan': plan_for_study(study), 'runs': summaries, 'study_selection':selection,
            'literature': literature_for({request.region} if request.region else {r['key'] for r in study['regions']}),
            'expert_rules': list_rules(request.region), 'instruction': request.instruction}


SYSTEM = '''你是 XPS 分析助手。仅依据输入中实际存在的谱区、数值拟合和证据作答。
study_selection 为整组方案。只按已采纳方案中的指标和范围作答，暂缓时只写疑点与核查建议。
待选时分列各方案，禁止把分开的方案拼成一项结论。observations_only 不能给出化学归属或变化方向。insufficient 表示判别证据不足，unresolved 表示所检指标未分辨出稳定变化。
conditional_signal 限于结论明示的指标，禁止将信号指标改写为物种含量。joint.mode 为 contrast 时仅报告差谱变化，models 和 null 中的绝对份额不得作为结果。rejected_blank 和触界候选只供排错，禁止用于定量。
按 plan.practice 的取谱目的、全谱筛查、实际取得的窄谱和补测联合判断。未取得的证据不得补造。
observations 为两端各10%点线性背景下的初筛，snr 为净峰高除以端点残差标准差。net_area 是净积分，不能当作原子百分比。
先处理测点、膜层与检出异常，再核验能量参考和多峰同步错位。检查背景、双峰关系、峰宽与残差，比较可行的竞争解释。
oxygen_checks 的局部区间按双组分残差选定，仅用于诊断。第三峰需独立物理依据。
回答区分直接观察、模型解释与证据缺口。写明分母与单位，处理减对照，份额差用百分点。区分未分辨变化和证据不足，不能判方向时不填差值。
literature 是按谱区检索的外部资料。先核对 when 中的材料和条件，未知时只提示复核。
引用时注明资料标题和对应 URL。文献值不能充当样品实测值、专家确认或默认拟合约束。
不能虚构峰位、分数、精度、文献来源或未采集的窄谱。全谱不能代替高分辨窄谱。
Cu 2p 及 O 1s 不能单独区分 Cu(0)/Cu(I)；缺 Cu LMM 时明确不能确认一价铜增加。
专家经验仅在其适用范围内作为候选约束，不是化学真值。未知能量参考不能自动设为 C 1s 284.8。
比较同谱区的配对条件，不跨独立计数尺度比较绝对强度。图片数字化不能恢复计数噪声。
尊重 decision。pending 时仅作候选分析，accepted 以专家选定模型为准，专家选型不自动确认化学归属。
signal_only 仅报告 quality 的原始窗口峰顶及净积分，deferred 只记录疑点和补测建议，两者禁止输出分峰比例。
hypotheses 是候选环境先验。遵守 path 记录的定量边界和 companion_checks 的缺谱限制。
数值引擎的 recommended_id 是拟合推荐；不能把低误差当作化学归属证据；无合格模型时明确写出。
用中文输出 JSON 对象，字段：summary（简短结论）、constraints（可选的拟合约束对象）、
rationale（建议依据）、missing_evidence（字符串列表）、question_answer（对 brief.question 的自然语言回答）、
submission_answers（按 brief.submission 的顺序逐条回答的数组，每项为 {"index": 从1开始的整数, "answer": 自然语言回答}）。
question 和 submission 以本次输入的 brief 为准，不用固定通用提纲替代任务要求，不能遗漏任何一条。
每个 answer 用连贯中文解释结果、依据与局限，不输出 JSON 参数清单作为回答。没有 submission 时返回空数组。
固定格式的分峰数值结果由程序生成，你只负责基于这些结果回答任务，不要重建或改写固定结果表。
以 selected_candidate_id 对应的候选作答，其他候选仅用于讨论背景或模型敏感性；未验证的敏感性明确写尚未验证。
constraints 只允许给出的 schema 中字段，不确定的字段不要输出。建议需经用户核对后重拟合。
按当前任务每条 submission 的实际内容组织回答，说明结果与依据；证据缺失时在对应条目明确指出。
没有实际进行的敏感性检验不能写成已验证，不能把没有提供的谱区写成已采集。'''


@router.post('/studies/{identifier}/assistant')
def ask_assistant(identifier: str, request: AssistantInput, x_deepseek_key: str | None = Header(default=None)):
    return generate_report(identifier, request, x_deepseek_key)


def generate_report(identifier, request, api_key=None, *, study=None, runs=None):
    packet = evidence_packet(identifier, request, study=study, runs=runs)
    answer, config = deepseek_json(SYSTEM, {
        'evidence': packet, 'fixed_fitting_results': fitting_section(packet),
        'constraint_schema': legacy.Constraints.model_json_schema()}, api_key)
    try:
        if not isinstance(answer, dict) or not isinstance(answer.get('summary'), str):
            raise ValueError('模型未返回要求的报告格式')
        constraints = answer.get('constraints')
        if constraints:
            validate_constraints(constraints)
        report = assemble_report(packet, answer)
        answer = {k: answer.get(k) for k in ('summary', 'constraints', 'rationale', 'missing_evidence',
                                          'question_answer', 'submission_answers')}
        answer['report_markdown'] = report
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        raise HTTPException(502, 'DeepSeek 输出无法采用：'+str(exc)) from exc
    record = {'id': uuid.uuid4().hex, 'study_id': identifier, 'region': request.region,
              'at': datetime.now(timezone.utc).isoformat(), 'model': config['model'], 'reasoning_effort': config['reasoning_effort'],
              'input_snapshot': packet, 'answer': answer, 'status': 'awaiting_expert_review'}
    repo().put('assistant', record['id'], identifier, record)
    return record


@router.get('/studies/{identifier}/assistant')
def assistant_history(identifier: str):
    legacy.get_study(identifier)
    return [{k: v for k, v in r.items() if k != 'input_snapshot'} for r in repo().list('assistant', identifier)]


@router.get('/studies/{identifier}/assistant/{record_id}/export')
def export_assistant(identifier: str, record_id: str):
    record = repo().get('assistant', record_id)
    if not record or record['study_id'] != identifier:
        raise HTTPException(404, '报告不存在')
    content = (record['answer']['report_markdown']+'\n\n## 报告记录（待专家复核）\n\n'
               +f'模型：{record["model"]}；推理：{record["reasoning_effort"]}；时间：{record["at"]}\n\n关联轮次：'
               +'、'.join(r['id'] for r in record['input_snapshot']['runs']))
    return Response(content, media_type='text/markdown; charset=utf-8',
                    headers={'Content-Disposition': 'attachment; filename="xps-ai-report.md"'})


def deepseek_json(system, content, api_key):
    key = api_key or os.environ.get('DEEPSEEK_API_KEY')
    if not key:
        raise HTTPException(503, '请设置服务端 DEEPSEEK_API_KEY，或在界面输入本次会话的密钥')
    config = assistant_status()
    model = config['model']
    payload = {'model': model, 'thinking': {'type': 'enabled'}, 'reasoning_effort': config['reasoning_effort'],
               'max_tokens': 16000, 'response_format': {'type': 'json_object'},
               'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': json.dumps(
                   content, ensure_ascii=False)}]}
    try:
        with httpx.Client(timeout=240) as client:
            response = client.post(os.environ.get('DEEPSEEK_BASE_URL', 'https://api.deepseek.com').rstrip('/')+'/chat/completions',
                                   headers={'Authorization': 'Bearer '+key}, json=payload)
        if response.status_code != 200:
            raise HTTPException(502, f'DeepSeek 请求失败（HTTP {response.status_code}）；请检查密钥、模型和额度')
        message = response.json()['choices'][0]
        if message.get('finish_reason') != 'stop':
            raise ValueError('模型输出未完整结束，请重试')
        answer = json.loads(message['message']['content'])
        return answer, config
    except httpx.RequestError as exc:
        raise HTTPException(502, 'DeepSeek 连接失败或超时；本地拟合结果已保留') from exc
    except (ValueError, KeyError, TypeError, IndexError) as exc:
        raise HTTPException(502, 'DeepSeek 输出无法采用：'+str(exc)) from exc
