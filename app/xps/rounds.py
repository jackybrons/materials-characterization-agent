"""Frozen rounds, bounded background execution, feedback and aligned exports."""
import copy
import csv
import io
import json
import threading
import uuid
from typing import Literal
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import numpy as np
from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import Response
from pydantic import Field

from .. import xps_api as legacy
from ..xps_fitting import REGIONS, fit_region, parse_spectrum
from .evidence import decision_steps
from .pipeline import interpret, selected_id, region_summary
from .repository import Repository
from .schemas import Evidence, Sample, Relationship, SpectrumInput, StrictModel
from .selection import digest
from .solver import Cancelled, cache_context, fit_budget_context
from .rules import evaluate_rules
from .references import reference_index
from .search import SearchConfig, search_context
from . import workflow as xps_workflow
from .controller import NODES

router = APIRouter(prefix='/api/xps', tags=['XPS 分析轮次'])
executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='xps-round')
capacity = threading.BoundedSemaphore(8)
stops = {}
owner = uuid.uuid4().hex
mutation_lock = threading.RLock()


def repo():
    return Repository(legacy.DB)


def now():
    return datetime.now(timezone.utc).isoformat()


def find_round(identifier):
    record = repo().get('round', identifier)
    if record is None:
        raise HTTPException(404, '分析轮次不存在')
    if record['status'] in ('queued', 'running') and record['owner'] != owner:
        record.update(status='interrupted', error='服务已重启；此前计算未完成')
        repo().put('round', identifier, record['study_id'], record)
    return record


def sample_for(study, sample_id):
    sample = next((s for s in study.get('samples', []) if s['id'] == sample_id), None)
    if sample is None:
        raise HTTPException(422, '样品标识不存在；请先创建样品信息')
    return sample


class ContextInput(StrictModel):
    name: str = Field(min_length=1)
    samples: list[Sample] = Field(min_length=1)
    relationships: list[Relationship] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)


@router.put('/studies/{identifier}/context')
def update_context(identifier: str, request: ContextInput):
    with mutation_lock:
        study = legacy.get_study(identifier)
        samples = [s.model_dump() for s in request.samples]
        if len({s['id'] for s in samples}) != len(samples) or len({s['role'] for s in samples}) != len(samples):
            raise HTTPException(422, '样品标识与角色不能重复')
        old = {s['role']:s['id'] for s in study.get('samples', [])}
        new = {s['role']:s['id'] for s in samples}
        for region in study['regions']:
            for role in region['spectra']:
                if role not in new or (role in old and old[role] != new[role]):
                    raise HTTPException(422, '已有光谱的样品标识和角色不能被删除或替换')
        for relationship in request.relationships:
            if new.get('control') != relationship.control_id or new.get('target') != relationship.target_id:
                raise HTTPException(422, '配对关系必须关联对照和处理样品')
        study.update(title=request.name, samples=samples, labels={s['role']:s['name'] for s in samples},
                     relationships=[r.model_dump() for r in request.relationships])
        if request.evidence:
            study['evidence'] = [e.model_dump() for e in request.evidence]
        legacy.save(study)
        return study


def attach_spectrum(study, sample, region, curve, metadata):
    if region not in REGIONS:
        raise HTTPException(422, '当前模型不支持该谱区，请确认新的模型范围')
    x = np.asarray(curve['x'])
    bounds = REGIONS[region]['bounds']
    if np.ptp(x) > 90 or x[-1] < bounds[0] or x[0] > bounds[1]:
        raise HTTPException(422, '能量范围与所选窄谱不匹配；全谱仅用于概览')
    descriptor = next((r for r in study['regions'] if r['key'] == region), None)
    if descriptor is None:
        descriptor = {'key':region, 'label':REGIONS[region]['label'], 'spectra':{}}
        study['regions'].append(descriptor)
    spectrum_id = uuid.uuid4().hex
    item = {'id':spectrum_id, 'sample_id':sample['id'], 'data':curve, **metadata}
    item['content_digest'] = digest(curve)
    descriptor['spectra'][sample['role']] = item
    study['primary_region'] = study.get('primary_region') or region
    repo().put('spectrum', spectrum_id, study['id'], item)
    legacy.save(study)
    return item


@router.post('/studies/{identifier}/spectra')
def add_spectrum(identifier: str, request: SpectrumInput):
    with mutation_lock:
        study = legacy.get_study(identifier)
        sample = sample_for(study, request.sample_id)
        try:
            curve = parse_spectrum(request.content)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        return attach_spectrum(study, sample, request.region, curve,
                               {'file':request.filename, 'original_content':request.content,
                                'energy_unit':'eV', 'intensity_unit':request.intensity_unit.model_dump(),
                                'source_type':'numeric', 'confirmation_status':'confirmed',
                                'acquisition':request.acquisition})


class RoundInput(StrictModel):
    region: str
    constraints: legacy.Constraints = Field(default_factory=legacy.Constraints)
    parent_id: str | None = None
    search: SearchConfig = Field(default_factory=SearchConfig)


def execute_round(record, repository, stop):
    identifier, study_id = record['id'], record['study_id']
    def persist():
        repository.put('round', identifier, study_id, record)
    def progress(hit):
        record['progress']['cache_hits' if hit else 'single_spectrum_fits'] += 1
        record['progress']['completed_single_models'] += 1
        persist()
    token = cache_context.set((repository, stop, progress))
    def checkpoint(candidate):
        # Commit each completed candidate before attempting the next model.
        from .selection import select
        select([candidate])
        repository.put('candidate', identifier+':'+candidate['id'], study_id, candidate)
        record['progress']['completed_candidates'] = record['progress'].get('completed_candidates',0)+1
        persist()
    search_token = search_context.set((SearchConfig(**record.get('search_config', {})),checkpoint))
    budget_token = fit_budget_context.set({'limit':record.get('search_config',{}).get('single_fit_budget'),'used':0})
    try:
        if stop.is_set():
            raise Cancelled()
        record['status'] = 'running'
        persist()
        snapshot = record['input_snapshot']
        if record.get('reuse_result') is not None:
            result = record.pop('reuse_result')
            record['progress']['interpretation_only'] = True
            result['reused_search_snapshot'] = copy.deepcopy(result.get('search',{}))
            result['search'] = {**result.get('search',{}),'single_spectrum_fits':0,'optimization_starts':0,
                                'reuse_parent_id':record['parent_id']}
            interpret(snapshot['study'], snapshot['region'], result, record['evidence_snapshot'],
                      record.get('companion_snapshot'), (record.get('feedback') or {}).get('decision'))
        else:
            result = xps_workflow.single(snapshot['study'],snapshot['region'],snapshot['spectra'],
                record['request']['constraints'],fit_region,record['evidence_snapshot'],record.get('companion_snapshot'))
        record['model_space_digest'] = digest(result['model_space'])
        record['result'] = result
        record['status'] = 'partial' if stop.is_set() else result['computation_status']
        record['finished_at'] = now()
        run = {'id':identifier, 'at':record['created_at'], 'request':record['request'], 'result':result,
               'input_snapshot':snapshot, 'parent_id':record['parent_id'], 'evidence_snapshot':record['evidence_snapshot'],
               'feedback':record.get('feedback')}
        repository.append_run(study_id, run)
        for candidate in result['candidates']:
            repository.put('candidate', identifier+':'+candidate['id'], study_id, candidate)
        persist()
    except Cancelled:
        record.update(status='interrupted', error='用户中断；已完成单谱模型保留在缓存中', finished_at=now())
        persist()
    except Exception as exc:
        record.update(status='failed', error=str(exc), finished_at=now())
        persist()
    finally:
        cache_context.reset(token)
        search_context.reset(search_token)
        fit_budget_context.reset(budget_token)
        stops.pop(identifier, None)
        capacity.release()


def queue_round(study, request, evidence=None, reuse=None, feedback=None, previous_runs=None):
    region = next((r for r in study['regions'] if r['key'] == request.region), None)
    if region is None or not region['spectra']:
        raise HTTPException(422, '请先导入并确认该谱区光谱')
    for descriptor in region['spectra'].values():
        if descriptor.get('confirmation_status') == 'awaiting_confirmation':
            raise HTTPException(422, '图片曲线尚未确认')
    if study.get('digitization', {}).get('confirmation_status') == 'awaiting_confirmation':
        raise HTTPException(422, '图片曲线尚未确认')
    hints = request.constraints.model_dump()
    # Validate conflicting bounds before enqueueing CPU work.
    if hints['fwhm_min'] >= hints['fwhm_max'] or hints['reference_width_min'] >= hints['reference_width_max']:
        raise HTTPException(422, '宽度下限必须小于上限')
    if hints['window_min'] is not None and hints['window_max'] is not None and hints['window_min'] >= hints['window_max']:
        raise HTTPException(422, '拟合窗口下限必须小于上限')
    if request.parent_id:
        parent = find_round(request.parent_id)
        if parent['study_id'] != study['id']:
            raise HTTPException(422, '父轮次必须属于同一任务')
    spectra = {role: d.get('data') or legacy.read_curve(study['case_id'], d) for role,d in region['spectra'].items()}
    snapshot = copy.deepcopy({'study':{k:v for k,v in study.items() if k not in ('runs','workflows')},
                              'region':region, 'spectra':spectra})
    identifier = uuid.uuid4().hex
    rule_log = evaluate_rules(study, region, hints)
    record = {'id':identifier,'study_id':study['id'],'parent_id':request.parent_id,'owner':owner,
              'status':'queued','created_at':now(),'request':{'region':request.region,'constraints':hints},
              'input_snapshot':snapshot,'input_digest':digest(snapshot),'model_space_digest':digest(hints),
              'evidence_snapshot':copy.deepcopy(evidence or study.get('evidence', [])),
              'progress':{'single_spectrum_fits':0,'cache_hits':0,'completed_single_models':0},
              'feedback':feedback,'result':None,'rule_snapshot':rule_log,'search_config':request.search.model_dump()}
    if reuse is not None:
        record['reuse_result'] = copy.deepcopy(reuse)
    repository = repo()
    companion = {}
    # The study already contains committed results. Only inspect the latest
    # matching round per companion, without loading all candidate plots again.
    history = previous_runs if previous_runs is not None else study.get('runs', [])
    for previous in reversed(history):
        key = previous['request']['region']
        if key in companion or key == request.region:
            continue
        current_region = next((r for r in study['regions'] if r['key']==key),None)
        if not current_region or 'spectra' not in previous.get('input_snapshot', {}):
            continue
        current_curves = {r:d.get('data') or legacy.read_curve(study['case_id'],d) for r,d in current_region['spectra'].items()}
        if current_curves == previous['input_snapshot']['spectra']:
            old_result = previous['result']
            companion[key] = {'round_id':previous['id'], 'evidence_supported':old_result.get('evidence_status')=='supported',
                              'candidate_id':selected_id(old_result), 'roles':list(current_curves)}
    record['companion_snapshot'] = companion
    if not capacity.acquire(blocking=False):
        raise HTTPException(429, '分析队列已满，请稍后重试')
    stop = threading.Event()
    stops[identifier] = stop
    try:
        repository.put('round',identifier,study['id'],record)
        executor.submit(execute_round, copy.deepcopy(record), repository, stop)
    except Exception:
        stops.pop(identifier, None)
        capacity.release()
        raise
    return record


@router.post('/studies/{identifier}/rounds', status_code=202)
def start_round(identifier: str, request: RoundInput):
    return queue_round(legacy.get_study(identifier), request)


@router.get('/studies/{identifier}/rounds')
def list_rounds(identifier: str):
    legacy.get_study(identifier)
    return [find_round(r['id']) for r in repo().list('round', identifier)]


@router.get('/rounds/{identifier}')
def get_round(identifier: str):
    return find_round(identifier)


@router.post('/rounds/{identifier}/cancel')
def cancel_round(identifier: str):
    record = find_round(identifier)
    if identifier in stops:
        stops[identifier].set()
    return {'id':identifier,'status':record['status'],'cancellation_requested':identifier in stops}


class Decision(StrictModel):
    status: Literal['accepted', 'signal_only', 'deferred']
    candidate_id: str | None = None


class FeedbackInput(StrictModel):
    decision: Decision | None = None
    confirmed: bool = False
    basis: str = Field(min_length=1)
    constraints: legacy.Constraints | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    note: str = ''
    search: SearchConfig | None = None


@router.post('/rounds/{identifier}/feedback', status_code=202)
def feedback_round(identifier: str, request: FeedbackInput):
    parent = find_round(identifier)
    if not request.confirmed:
        raise HTTPException(422, '反馈尚未确认；自然语言记录不能直接成为执行约束')
    if not parent['result']:
        raise HTTPException(409, '请等待父轮次完成')
    study = copy.deepcopy(parent['input_snapshot']['study'])
    current = legacy.get_study(parent['study_id'])
    if current.get('task_brief'):
        for key in ('task_brief', 'scenario', 'question', 'notes'):
            study[key] = copy.deepcopy(current[key])
    evidence = parent['evidence_snapshot']+[e.model_dump() for e in request.evidence]
    constraints = request.constraints or legacy.Constraints(**parent['request']['constraints'])
    unchanged = constraints == legacy.Constraints(**parent['request']['constraints'])
    search_changed = request.search is not None and request.search.model_dump() != parent.get('search_config',SearchConfig().model_dump())
    decision = None
    if request.decision:
        if not unchanged or search_changed:
            raise HTTPException(422, '重新搜索后再选择本轮候选')
        decision = {**request.decision.model_dump(), 'basis':request.basis}
        if decision['status'] == 'accepted':
            chosen = next((c for c in parent['result']['candidates'] if c['id']==decision['candidate_id']), None)
            if not chosen or chosen['eligibility'] != 'eligible':
                raise HTTPException(422, '只能采纳本轮通过拟合诊断的候选')
        elif decision['status'] == 'signal_only' and not (
                set(parent['result'].get('quality', {}))-set(parent['result'].get('blocked_roles', []))):
            raise HTTPException(422, '没有通过初筛的窗口，不能报告整体信号')
        elif decision['candidate_id']:
            raise HTTPException(422, '暂缓或仅保留整体信号时不能指定分峰候选')
    elif unchanged and not search_changed:
        decision = parent['result'].get('decision')
    feedback = {**request.model_dump(), 'decision':decision, 'id':uuid.uuid4().hex, 'parent_id':identifier,
                'impact':'interpretation_only' if unchanged and not search_changed else 'rerun_search_using_cache' if search_changed else 'refit_changed_models_using_cache',
                'before':parent['request']['constraints'],'after':constraints.model_dump(),
                'affected_candidate_ids':[c['id'] for c in parent['result']['candidates']]}
    return queue_round(study, RoundInput(region=parent['request']['region'],constraints=constraints,parent_id=identifier,
                                        search=request.search or SearchConfig(**parent.get('search_config', {}))),
                       previous_runs=current['runs'],evidence=evidence,reuse=parent['result'] if unchanged and not search_changed else None,feedback=feedback)


@router.get('/rounds/{identifier}/export')
def export_round(identifier: str, format: str = 'json', candidate_id: str | None = None, role: str = 'control',
                 x_deepseek_key: str | None = Header(default=None)):
    record = find_round(identifier)
    if not record['result']:
        raise HTTPException(409, '该轮次尚无完整结果')
    run = {'id':identifier,'at':record['created_at'],'request':record['request'],'result':record['result']}
    if format == 'json':
        return Response(json.dumps(record, ensure_ascii=False, indent=2),media_type='application/json',
                        headers={'Content-Disposition':'attachment; filename="xps-round.json"'})
    if format == 'md':
        from .assistant import AssistantInput, generate_report, export_assistant
        report = generate_report(record['study_id'], AssistantInput(run_id=identifier, candidate_id=candidate_id),
                                 x_deepseek_key, study=record['input_snapshot']['study'], runs=[run])
        return export_assistant(record['study_id'], report['id'])
    if format == 'csv':
        selected = candidate_id or selected_id(record['result'])
        candidate = next((c for c in record['result']['candidates'] if c['id']==selected),None)
        if candidate is None or not candidate['fits'].get(role, {}).get('plot'):
            raise HTTPException(422, '请选择有效候选和样品；本轮可能没有合格推荐')
        plot = candidate['fits'][role]['plot']
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(['binding_energy_eV','observed_intensity','fit_sum','background','residual']+[f'component_{i+1}' for i in range(len(plot['components']))])
        writer.writerows(zip(plot['x'],plot['observed'],plot['fit'],plot['background'],plot['residual'],*plot['components']))
        return Response(out.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename="xps-round.csv"'})
    raise HTTPException(422, '支持json、md、csv导出')


@router.get('/reference-index')
def search_references(region: str | None = None, q: str = ''):
    return {'references':reference_index(region, q), 'note':'本地开发参考索引；未自动接入或审阅NIST/BAM条目。'}


class WorkflowInput(StrictModel):
    run_ids: list[str] = Field(min_length=1)


@router.post('/studies/{identifier}/workflows')
def save_workflow(identifier: str, request: WorkflowInput):
    with mutation_lock:
        study = legacy.get_study(identifier)
        runs, reviews = [], []
        for round_id in dict.fromkeys(request.run_ids):
            record = find_round(round_id)
            if record['study_id'] != identifier or record['result'] is None:
                raise HTTPException(422, '流程只能引用当前任务中已有结果的轮次')
            run = next((r for r in study['runs'] if r['id']==round_id),None)
            if run is None:
                raise HTTPException(409, '轮次保存尚未完成，请重试')
            runs.append(run)
            reviews.extend({'region':record['request']['region'],'message':message}
                           for message in record['result']['warnings'])
            reviews.extend({'region':record['request']['region'], 'message':item['detail']}
                           for item in record['result'].get('path', []) if item['title']=='返回核查')
            if record['result'].get('comparison_limitation'):
                reviews.append({'region':record['request']['region'],'message':record['result']['comparison_limitation']})
        keys = {r['request']['region'] for r in runs}
        failures = [{'region':r['key'],'reason':'本次流程未完成该谱区'} for r in study['regions'] if r['key'] not in keys]
        workflow = {'id':uuid.uuid4().hex,'at':now(),'run_ids':[r['id'] for r in runs],
                    'status':'partial' if failures or any(r['result']['computation_status']!='completed' for r in runs) else 'completed',
                    'region_order':[r['request']['region'] for r in runs], 'review_items':reviews,'failures':failures,
                    'steps':[{'title':r['result']['region_label'],'detail':f"计算 {r['result']['evaluated_models']} 个候选",'run_id':r['id']} for r in runs],
                    'note':'各谱区独立搜索；化学解释需满足各自证据条件。',
                    'context_snapshot':{k:v for k,v in study.items() if k not in ('runs','workflows')}}
        workflow['steps'].extend(decision_steps(study, runs))
        workflow['region_results'] = [region_summary(run) for run in runs]
        study.setdefault('workflows',[]).append(workflow)
        legacy.save(study)
        return {'workflow':workflow,'runs':runs}


class StudySearch(StrictModel):
    goal: Literal['auto','signal_only'] = 'auto'
    constraints: dict[str,legacy.Constraints] = Field(default_factory=dict)
    use_llm: bool = False


@router.post('/studies/{identifier}/search')
def start_search(identifier: str, request: StudySearch, x_deepseek_key: str | None = Header(default=None)):
    study = legacy.get_study(identifier)
    job = uuid.uuid4().hex
    record = dict(id=job, study_id=identifier, owner=owner, status='queued')
    storage = repo()
    stop = threading.Event()

    def check_stop(_=None):
        if stop.is_set():
            raise Cancelled()

    def progress(node, key, steps):
        check_stop()
        record.update(status='running', node=node, title=NODES[node], region=key, steps=steps)
        storage.put('study-search',job,identifier,record)

    def work():
        token = search_context.set((SearchConfig(),check_stop))
        try:
            batch = xps_workflow.execute(study, goal=request.goal, progress=progress,
                adviser=xps_workflow.advise(x_deepseek_key) if request.use_llm else None,
                constraints={k:v.model_dump() for k,v in request.constraints.items()})
            record.update(status='completed', workflow_id=batch['workflow']['id'])
        except Cancelled:
            record.update(status='cancelled')
        except Exception as exc:
            record.update(status='failed',error=str(exc))
        finally:
            search_context.reset(token)
            stops.pop(job,None)
            capacity.release()
            storage.put('study-search',job,identifier,record)

    if not capacity.acquire(blocking=False):
        raise HTTPException(429,'分析队列已满')
    stops[job] = stop
    try:
        storage.put('study-search',job,identifier,record)
        executor.submit(work)
    except Exception:
        capacity.release()
        stops.pop(job,None)
        raise
    return {'id':job}


@router.get('/search/{job}')
def search_status(job: str):
    record = repo().get('study-search',job)
    if not record:
        raise HTTPException(404,'整组分析不存在')
    if record['status'] in ('queued','running') and record['owner']!=owner:
        record.update(status='interrupted',error='服务重启，请重新分析')
    return record


@router.post('/search/{job}/cancel')
def cancel_search(job: str):
    state = search_status(job)
    if job in stops:
        stops[job].set()
    return state
