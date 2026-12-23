"""Study orchestration and immutable expert selection of whole-study proposals."""
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException
from pydantic import Field

from . import charbench
from .controller import Analysis
from .pipeline import region_summary
from .schemas import StrictModel


def advise(api_key):
    from .assistant import deepseek_json
    def suggest(study, survey, names):
        prompt = """你负责安排 XPS 实验查谱和拟合起点。仅返回 JSON，priority 是给定可申请名称的优先顺序，
starts 是谱区代码到主支初始结合能 eV 数组的映射（每区最多三个），reason 给出简短物理依据。
不要回答科研问题，不要补造采集数据。优先能排除竞争解释的谱区，双峰只给低结合能分支。"""
        from ..xps_fitting import REGIONS
        try:
            answer, config = deepseek_json(prompt, dict(question=study.get('question',''),
                scenario=study.get('scenario',''), samples=[s.get('composition') for s in study.get('samples',[])],
                survey=survey, available_requests=names, bounds={k:v['bounds'] for k,v in REGIONS.items()}),api_key)
            priority = [n for n in answer['priority'] if n in names]
            starts = {k:[v for v in values if isinstance(v,(float,int)) and REGIONS[k]['bounds'][0]<v<REGIONS[k]['bounds'][1]][:3]
                      for k,values in answer.get('starts',{}).items() if k in REGIONS and isinstance(values,list)}
            return dict(model=config['model'],priority=priority,starts=starts,reason=str(answer['reason']))
        except (HTTPException,KeyError,ValueError,TypeError,AttributeError):
            return dict(reason='外部建议不可用，本次完全使用本地规则。')
    return suggest


def search(study, *, constraints=None, adviser=None, progress=None, goal='auto', solve=None):
    from .. import xps_api as api
    if study.get('charbench'):
        # Each search starts from the public problem, never a previous answer or run.
        original = charbench.start(study['case_id'])
        for field in ('regions','primary_region','surveys','charbench'):
            study[field] = original[field]
    def read(desc):
        return desc.get('data') or api.read_curve(study['case_id'],desc)
    context = {k:study[k] for k in ('question','scenario','samples','labels','relationships','evidence',
                                  'regions','surveys','charbench','digitization','primary_region','title') if k in study}
    if 'charbench' in context:
        for field in ('samples','relationships','evidence','scenario','question','title','labels'):
            context[field] = original[field]
    context['analysis_goal'] = goal
    def acquire(current, names):
        charbench.collect(study,names)
        current['primary_region'] = study.get('primary_region')
    flow = Analysis(context, read, solve or api.fit_region, api.Constraints().model_dump(),
                    acquire=acquire if 'charbench' in context else None,
                    constraints=constraints, advise=adviser, progress=progress).run()
    if flow.primary in flow.signals:
        study['primary_region'] = flow.primary
    else:
        study['primary_region'] = context.get('primary_region')
    return flow


def execute(study, *, adviser=None, progress=None, constraints=None, goal='auto'):
    from .. import xps_api as api
    from .rounds import repo, owner
    from .rules import evaluate_rules
    flow = search(study,adviser=adviser,progress=progress,constraints=constraints,goal=goal)
    workflow_id = uuid.uuid4().hex
    at = datetime.now(timezone.utc).isoformat()
    context = {k:v for k,v in study.items() if k not in ('runs','workflows')}
    context.update(flow.study)
    context['primary_region'] = study['primary_region']
    runs, reviews = [], []
    storage = repo()
    for k, entry in flow.results.items():
        region = entry['region']
        result = entry['result']
        request = dict(region=k,constraints=entry['constraints'])
        snapshot = dict(study=context, region=region, spectra={r:flow.read(d) for r,d in region['spectra'].items()})
        run = dict(id=uuid.uuid4().hex,at=at,workflow_id=workflow_id,request=request,result=result,
                   input_snapshot=snapshot,evidence_snapshot=flow.evidence,parent_id=None)
        runs.append(run)
        reviews.extend(dict(region=k,message=m) for m in result['warnings'])
        if result.get('no_recommendation_reason'):
            reviews.append(dict(region=k,message=result['no_recommendation_reason']))
    reviews.extend(dict(region='整组',message=m) for m in (flow.proposals[0]['gaps'] if flow.proposals else flow.alerts))
    if 'cu2p' in flow.results and 'culmm' not in flow.results and not any('缺少Cu LMM' in i['message'] for i in reviews):
        reviews.append(dict(region='cu2p',message='缺少Cu LMM，不能只凭 Cu 2p 确认 Cu(I) 变化。'))
    partial = flow.failures or any(r['result']['computation_status']!='completed' for r in runs)
    workflow = dict(id=workflow_id,at=at,run_ids=[r['id'] for r in runs],region_order=list(flow.results),
                    goal=goal,steps=flow.trace,requests=flow.requests,prior_reason=flow.rationale,advice=flow.advice,
                    joint=flow.joint,attempts=flow.attempts,proposals=flow.proposals,decision={'status':'pending'},
                    status='partial' if partial or not flow.proposals else 'completed',
                    review_items=reviews,failures=flow.failures,context_snapshot=context,
                    region_results=[region_summary(r) for r in runs],
                    note='所有方案待专家复核。未能区分化学环境时只保留可测观测。')
    for run in runs:
        record = dict(run,study_id=study['id'],owner=owner,created_at=at,finished_at=at,
                      status=run['result']['computation_status'],progress=run['result']['search'],
                      rule_snapshot=evaluate_rules(context,run['input_snapshot']['region'],run['request']['constraints']))
        storage.put('round',run['id'],study['id'],record)
    study['runs'].extend(runs)
    study.setdefault('workflows',[]).append(workflow)
    api.save(study)
    return {'workflow':workflow,'runs':runs}


class Choice(StrictModel):
    proposal_id: str | None = None
    basis: str = Field(min_length=1)


def decide(study, workflow_id, choice):
    from .. import xps_api as api
    source = next((w for w in study.get('workflows',[]) if w['id']==workflow_id),None)
    if not source or 'proposals' not in source:
        raise HTTPException(404,'未找到九步搜索记录')
    proposal = next((p for p in source['proposals'] if p['id']==choice.proposal_id),None)
    if choice.proposal_id is not None and not proposal:
        raise HTTPException(422,'方案不属于本次搜索')
    decision = dict(status='accepted' if proposal else 'deferred',basis=choice.basis,proposal_id=choice.proposal_id)
    revision = dict(source,id=uuid.uuid4().hex,parent_id=source['id'],at=datetime.now(timezone.utc).isoformat(),
                    decision=decision,region_results=[])
    for summary in source['region_results']:
        key = next(r['request']['region'] for r in study['runs'] if r['id']==summary['run_id'])
        value = proposal['regions'].get(key) if proposal else None
        method = value['method'] if value else '暂缓'
        if proposal and proposal.get('joint') and key==proposal['focus']:
            method = '联合差谱' if proposal['joint']['mode']=='contrast' else '联合包络'
        revision['region_results'].append(dict(summary,decision=decision,method=method,
            analysis_id=value['candidate_id'] if value else None, samples={},comparisons=[],claims=[]))
    study['workflows'].append(revision)
    api.save(study)
    return revision


def single(study, region, spectra, hints, solve, evidence=None, companions=None):
    # An explicit narrow-spectrum request fixes the supplied bounds and measurement.
    inputs = {id(desc):spectra[r] for r,desc in region['spectra'].items()}
    scope = dict(study,regions=[region]+[r for r in study['regions'] if r['key']!=region['key']], surveys={})
    flow = Analysis(scope,lambda desc:inputs[id(desc)],solve,hints,fixed=region['key'],
                    evidence=evidence,companions=companions).run()
    return flow.results[region['key']]['result']
