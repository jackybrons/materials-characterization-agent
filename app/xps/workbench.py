"""Whole-study ingestion and explicit post-fit reference evaluation."""
import csv
import io
import json
import uuid
from datetime import datetime, timezone

import numpy as np
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import Field

from .. import xps_api as legacy
from ..xps_fitting import REGIONS, parse_spectrum
from .schemas import StrictModel, Sample, Relationship
from .rounds import repo
from .pipeline import companion_rules, measurement_requests
from .planning import route, scan_key, screen_survey
from .diagnostics import measure, weak_signal

router = APIRouter(prefix='/api/xps', tags=['XPS 整组分析'])


class BundleSpectrum(StrictModel):
    role: str
    region: str
    filename: str
    content: str
    acquisition: dict = Field(default_factory=dict)


class BundleInput(StrictModel):
    name: str = Field(min_length=1)
    samples: list[Sample] = Field(min_length=1)
    relationships: list[Relationship] = Field(default_factory=list)
    spectra: list[BundleSpectrum] = Field(min_length=1)


@router.post('/bundles')
def import_bundle(request: BundleInput):
    samples = [s.model_dump() for s in request.samples]
    roles = {s['role']: s for s in samples}
    if len(roles) != len(samples) or len({s['id'] for s in samples}) != len(samples):
        raise HTTPException(422, '样品角色和标识不能重复')
    for relation in request.relationships:
        if relation.control_id != roles.get('control', {}).get('id') or relation.target_id != roles.get('target', {}).get('id'):
            raise HTTPException(422, '请确认对照与处理样品的配对关系')
    regions, surveys, seen = {}, {}, set()
    for item in request.spectra:
        if item.role not in roles or item.region not in {*REGIONS, 'survey'}:
            raise HTTPException(422, f'{item.filename} 的样品或谱区未确认')
        if (item.role, item.region) in seen:
            raise HTTPException(422, f'{item.role} / {item.region} 重复，请选择一份光谱')
        seen.add((item.role, item.region))
        try:
            curve = parse_spectrum(item.content)
        except (ValueError, UnicodeError) as exc:
            raise HTTPException(422, f'{item.filename}：{exc}') from exc
        x = np.asarray(curve['x'])
        descriptor = {'id':uuid.uuid4().hex, 'sample_id':roles[item.role]['id'], 'file':item.filename,
                      'data':curve, 'source_type':'numeric', 'confirmation_status':'confirmed',
                      'acquisition':{**item.acquisition, 'energy_step_eV':float(np.median(np.diff(x)))}}
        if item.region == 'survey':
            surveys[item.role] = descriptor
        else:
            bounds = REGIONS[item.region]['bounds']
            if np.ptp(x) > 90 or x[-1] < bounds[0] or x[0] > bounds[1]:
                raise HTTPException(422, f'{item.filename} 能量范围与所选窄谱不符；全谱请选择全谱概览')
            region = regions.setdefault(item.region, {'key':item.region,'label':REGIONS[item.region]['label'],'spectra':{}})
            region['spectra'][item.role] = descriptor
    study = {'id':uuid.uuid4().hex[:12], 'case_id':None, 'title':request.name, 'samples':samples,
             'relationships':[r.model_dump() for r in request.relationships], 'evidence':[],
             'source_kind':'uploaded', 'scenario':'', 'question':'根据样品化学背景探索全谱中的候选峰组。' if not regions else '联合查看全谱与多窄谱，比较样品并核验分峰依据。',
             'source_note':'用户整组导入；文件映射经过确认，未知条件保留为未知。', 'notes':[],
             'labels':{r:s['name'] for r,s in roles.items()}, 'regions':list(regions.values()),
             'primary_region':next(iter(regions),None), 'surveys':surveys, 'historical_fits':[], 'runs':[],
             'created_at':datetime.now(timezone.utc).isoformat()}
    legacy.save(study)
    return {'id':study['id'], 'region_count':len(regions), 'survey_count':len(surveys)}


class ComparisonInput(StrictModel):
    run_id: str
    candidate_id: str
    role: str
    filename: str
    content: str
    axis_offset_eV: float = 0


@router.get('/studies/{identifier}/answer-evaluation')
def answer_evaluation(identifier: str, run_id: str, candidate_id: str, role: str,
                      reference_id: str | None = None):
    from .evaluation import compare_manual
    study = legacy.get_study(identifier)
    run = next((r for r in study['runs'] if r['id'] == run_id), None)
    if run is None:
        raise HTTPException(422, '分析轮次不存在')
    candidate = next((c for c in run['result']['candidates'] if c['id'] == candidate_id), None)
    if candidate is None or role not in candidate['fits']:
        raise HTTPException(422, '候选或样品不存在')
    fit = candidate['fits'][role]
    if not fit.get('plot'):
        return {'status': 'unavailable', 'message': '当前候选求解失败，没有可比较的分峰曲线。'}
    region = run['request']['region']
    if study.get('charbench'):
        root = legacy.charbench.BANK/study['case_id']/'evaluator/truth'
        target = legacy.read_json(root/'truth.json')['contract']['target']
        return {'status':'compared','answer_type':'practice','source':'CharBench · 题级参考',
                'target':target, 'rationale':(root/'rationale.md').read_text(encoding='utf8'),
                'message':'参考解析用于复核推理，未经独立签核。通用峰组不自动对应模拟化学态。'}
    if study['source_kind'] == 'simulated':
        case = legacy.read_json(legacy.DATASET/'cases'/study['case_id']/'case.json')
        if region != case['primary_region']:
            return {'status': 'unavailable', 'message': '该辅助谱区没有对应的组分比例答案，请切换至任务主谱区。'}
        truth = legacy.read_json(legacy.DATASET/'evaluation'/study['case_id']/'truth.json')
        expected_identifiable = truth.get('identifiable', True)
        rows = []
        if expected_identifiable:
            if 'second_state_signal_fraction' in truth:
                second = truth['second_state_signal_fraction'][role]*100
                expected = list(zip(truth['states'], [100-second, second]))
            else:
                expected = [(label, value*100) for label, value in truth['samples'][role]['area_fractions'].items()]
            for i, (label, fraction) in enumerate(expected):
                group = next((g for g in fit['groups'] if g['template_index'] == i), None)
                actual = group['fraction_percent'] if group else None
                rows.append({'label': label, 'expected_percent': fraction, 'system_percent': actual,
                             'error_pp': actual-fraction if actual is not None else None})
        return {'status': 'compared', 'answer_type': 'simulated', 'fraction_rows': rows,
                'expected_identifiable': expected_identifiable,
                'system_identifiable': run['result']['identifiable'],
                'source': f'evaluation/{study["case_id"]}/truth.json',
                'message': '模拟答案仅用于拟合完成后的评价；未参与本轮候选选择。'}
    references = legacy.references(identifier, region)['references']
    references = [r for r in references if r['role'] == role]
    reference = next((r for r in references if r['fit_id'] == reference_id), None) if reference_id else next(iter(references), None)
    if reference is None:
        return {'status': 'unavailable', 'message': '当前样品、谱区暂无内置人工答案，可在下方上传参考拟合 CSV。'}
    return compare_manual(fit, reference, run['request']['constraints'].get('energy_shifts', {}).get(role, 0),
                          REGIONS[region]['split'])


@router.post('/studies/{identifier}/comparisons')
def compare_reference(identifier: str, request: ComparisonInput):
    study = legacy.get_study(identifier)
    run = next((r for r in study['runs'] if r['id'] == request.run_id), None)
    if run is None:
        raise HTTPException(422, '请选择当前任务已保存的分析轮次')
    candidate = next((c for c in run['result']['candidates'] if c['id'] == request.candidate_id), None)
    if candidate is None or request.role not in candidate['fits']:
        raise HTTPException(422, '候选或样品不存在')
    plot = candidate['fits'][request.role]['plot']
    if not plot:
        raise HTTPException(422, '当前候选没有可比较的拟合曲线')
    try:
        rows = list(csv.DictReader(io.StringIO(request.content.lstrip('\ufeff'))))
        valid = [r for r in rows if r.get('fit_sum', '').strip()]
        x = np.array([float(r['binding_energy_eV'])-request.axis_offset_eV for r in valid])
        observed = np.array([float(r['observed_intensity']) for r in valid])
        fit = np.array([float(r['fit_sum']) for r in valid])
        if len(x) < 3 or not np.isfinite([x, observed, fit]).all() or len(np.unique(x)) != len(x):
            raise ValueError('参考曲线需要至少三个有限且不重复的结合能点')
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(422, '参考 CSV 需包含 binding_energy_eV、observed_intensity、fit_sum，且数值有效') from exc
    order = np.argsort(x)
    x, observed, fit = x[order], observed[order], fit[order]
    px = np.asarray(plot['x']); po = np.asarray(plot['observed']); pf = np.asarray(plot['fit'])
    # Compare only actual matching measurement points, never interpolate over missing windows.
    pairs = [(i, int(np.argmin(abs(px-v)))) for i,v in enumerate(x) if np.min(abs(px-v)) < 1e-4]
    if len(pairs) < 3:
        raise HTTPException(422, '参考与当前光谱没有足够相同能量点，请核对谱区和明确的轴偏移')
    a, b = np.array(pairs).T
    # Historical exports round counts; tolerate export rounding, not a different sample.
    if np.max(abs(observed[a]-po[b])) > max(.1, float(np.max(abs(po[b])))*1e-5):
        raise HTTPException(422, '参考中的原始强度与当前样品不一致，不能作为同一条谱的答案比较')
    result = {'id':uuid.uuid4().hex, 'study_id':identifier, 'run_id':run['id'],
              'candidate_id':candidate['id'], 'role':request.role, 'region':run['request']['region'],
              'filename':request.filename, 'axis_offset_eV':request.axis_offset_eV,
              'matched_points':len(a), 'reference_points':len(x), 'analysis_points':len(px),
              'reference_rmse':float(np.sqrt(np.mean((observed[a]-fit[a])**2))),
              'analysis_rmse':float(np.sqrt(np.mean((po[b]-pf[b])**2))),
              'fit_difference_rmse':float(np.sqrt(np.mean((fit[a]-pf[b])**2))),
              'candidate_eligibility':candidate['eligibility'],
              'note':'人工分峰作为本次测试答案；在同一观测谱、相同采样点上评价系统曲线与该答案的一致程度。',
              'curves':{'x':x[a].tolist(),'reference':fit[a].tolist(),'analysis':pf[b].tolist()}}
    repo().put('comparison', result['id'], identifier, result)
    return result


@router.get('/studies/{identifier}/comparisons')
def comparisons(identifier: str):
    legacy.get_study(identifier)
    return repo().list('comparison', identifier)


@router.get('/studies/{identifier}/comparisons/{comparison_id}/export')
def export_comparison(identifier: str, comparison_id: str):
    record = repo().get('comparison', comparison_id)
    if not record or record['study_id'] != identifier:
        raise HTTPException(404, '对照记录不存在')
    return Response(json.dumps(record, ensure_ascii=False, indent=2), media_type='application/json',
                    headers={'Content-Disposition':'attachment; filename="xps-comparison.json"'})

@router.get('/studies/{identifier}/plan')
def analysis_plan(identifier: str):
    return plan_for_study(legacy.get_study(identifier))


def plan_for_study(study):
    items, missing = [], []
    for region in study['regions']:
        reasons = []
        roles = list(region['spectra'])
        if 'control' in roles and 'target' in roles:
            comparable, limitation = legacy.comparison_gate(study, region)
            if not comparable:
                reasons.append(limitation)
        else:
            reasons.append('本谱区没有完整的对照与处理配对；可进行单样品拟合')
        for role in roles:
            sample = next((s for s in study['samples'] if s['role'] == role), {})
            if sample.get('energy_reference', {}).get('status') != 'known':
                reasons.append(f'{study["labels"].get(role, role)}：能量参考未确认')
        checks = companion_rules(study, region)
        missing.extend(measurement_requests(study, checks))
        points = {}
        for role, desc in region['spectra'].items():
            curve = desc.get('data') or legacy.read_curve(study['case_id'], desc)
            points[role] = len(curve['x'])
            if weak_signal(measure(curve)):
                reasons.append(f"{study['labels'].get(role,role)} 窄谱信号弱，核查原谱、测点和覆盖层")
        items.append({'key':region['key'], 'label':region['label'], 'samples':roles,
                      'points':points, 'companion_checks':checks, 'review':list(dict.fromkeys(reasons))})
    keys = {r['key'] for r in study['regions']}
    requested, reason = route(study)
    survey = {}
    if not study.get('charbench'):
        reviewed = {check['region'] for item in items for check in item['companion_checks']}
        for name in requested:
            if scan_key(name) not in keys | reviewed:
                missing.append(f'建议核查或补测 {name}')
        for role, desc in study.get('surveys', {}).items():
            curve = desc.get('data') or legacy.read_curve(study['case_id'], desc)
            scans = screen_survey(curve, requested)
            survey[role] = scans
            for name in requested:
                if scan_key(name) not in REGIONS:
                    continue
                if name not in scans or weak_signal(scans[name]):
                    issue = '窗口覆盖不足' if name not in scans else '信号不明确'
                    missing.append(f"{study['labels'].get(role,role)}全谱 {name} {issue}，需用窄谱核查。")
    priority = [scan_key(n) for n in requested]
    items.sort(key=lambda item:priority.index(item['key']) if item['key'] in priority else len(priority))
    from .evidence import oxygen_hypothesis
    practice = study.get('charbench')
    if practice:
        missing.extend(practice.get('blocked',[]))
        missing.extend('未取得 '+name for name in practice.get('unavailable',[]))
    return {'practice':practice, 'measurement_plan':{'requested':requested, 'reason':reason, 'survey':survey},
            'oxygen':oxygen_hypothesis(study) if 'o1s' in keys else '', 'regions':items, 'survey_roles':list(study.get('surveys', {})), 'missing_evidence':missing,
            'note':'谱区根据导入时确认的映射组织；仅有全谱时可探索分峰，化学态确认需独立窄谱和配套证据。'}
