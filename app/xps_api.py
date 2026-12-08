"""Local XPS studies, fitting runs, historical references and exports."""
import csv
import io
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal

import numpy as np
from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field, ConfigDict
from .xps.schemas import Sample, Relationship, Evidence
from .xps.selection import digest
from .xps.evidence import claims_for, comparison_gate

from .xps_fitting import REGIONS, fit_region, parse_spectrum
from .xps_digitize import digitize

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT/'datasets/xps'
DB = ROOT/'data/xps.sqlite3'
IMAGE_DIR = ROOT/'data/xps-images'
router = APIRouter(prefix='/api/xps', tags=['XPS 自动分峰'])
page_router = APIRouter()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def connection():
    DB.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB)
    db.execute('CREATE TABLE IF NOT EXISTS studies (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    return db


def save(study):
    with connection() as db:
        db.execute('BEGIN IMMEDIATE')
        current = db.execute('SELECT payload FROM studies WHERE id=?', (study['id'],)).fetchone()
        if current:
            current = json.loads(current[0])
            # Background rounds may finish while a legacy request is in flight.
            # Preserve immutable runs already committed by another request.
            for key in ('runs', 'workflows'):
                existing = current.get(key, [])
                identifiers = {item['id'] for item in existing}
                study[key] = existing+[item for item in study.get(key, []) if item['id'] not in identifiers]
        db.execute('INSERT INTO studies VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload',
                   (study['id'], json.dumps(study, ensure_ascii=False, allow_nan=False)))


def get_study(identifier):
    with connection() as db:
        row = db.execute('SELECT payload FROM studies WHERE id=?', (identifier,)).fetchone()
    if not row: raise HTTPException(404, 'XPS研究记录不存在')
    study = json.loads(row[0])
    if 'samples' not in study:
        # Upgrade identity without inventing legacy composition or calibration.
        roles = list(dict.fromkeys(role for region in study['regions'] for role in region['spectra']))
        study['samples'] = [{'id':identifier+':'+role,'role':role,'name':study.get('labels',{}).get(role,role),
                             'composition':None,'composition_status':'unknown',
                             'energy_reference':{'status':'unknown','value':None}} for role in roles]
        study['relationships'] = []
        study['evidence'] = []
    brief = task_brief(study)
    if brief:
        study['task_brief'] = brief
    return study


def task_brief(study):
    if study.get('task_brief'):
        return study['task_brief']
    default_briefs = {'fe-oxidation-05': 'XPS-FE-05.json', 'cu-evidence-limited-10': 'XPS-CU-10.json'}
    filename = default_briefs.get(study.get('case_id'))
    return read_json(DATASET/'task-briefs'/filename) if filename else None


def read_curve(case_id, descriptor):
    return parse_spectrum((DATASET/'cases'/case_id/descriptor['file']).read_bytes())


@page_router.get('/', include_in_schema=False)
@page_router.get('/xps', include_in_schema=False)
def xps_page():
    return FileResponse(ROOT/'static/xps.html')


@router.get('/catalog')
def catalog():
    return {**read_json(DATASET/'catalog.json'), 'regions': REGIONS}


@router.get('/studies')
def studies():
    with connection() as db:
        records = [json.loads(r[0]) for r in db.execute('SELECT payload FROM studies ORDER BY rowid DESC')]
    return [{'id': s['id'], 'title': s['title'], 'case_id': s.get('case_id'), 'run_count': len(s['runs'])} for s in records]


class NewStudy(BaseModel):
    model_config = ConfigDict(extra='forbid')
    case_id: str | None = None
    name: str | None = None
    samples: list[Sample] = Field(default_factory=list)
    relationships: list[Relationship] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)


@router.post('/studies')
def open_case(request: NewStudy):
    if request.case_id is None:
        if not (request.name or '').strip() or not request.samples:
            raise HTTPException(422, '请填写任务名称和样品名称、已知组成')
        samples = [sample.model_dump() for sample in request.samples]
        if len({s['id'] for s in samples}) != len(samples) or len({s['role'] for s in samples}) != len(samples):
            raise HTTPException(422, '样品标识与角色不能重复')
        mapping = {s['id']:s['role'] for s in samples}
        for relationship in request.relationships:
            if mapping.get(relationship.control_id) != 'control' or mapping.get(relationship.target_id) != 'target':
                raise HTTPException(422, '配对关系必须关联明确的对照和处理样品')
        study = {'id':uuid.uuid4().hex[:12], 'case_id':None, 'title':request.name.strip(),
                 'samples':samples, 'relationships':[r.model_dump() for r in request.relationships],
                 'evidence':[e.model_dump() for e in request.evidence], 'source_kind':'uploaded',
                 'scenario':'', 'question':'比较约束拟合候选与证据支持的解释', 'notes':[],
                 'source_note':'用户提供光谱；未知条件保留为未知。', 'labels':{s['role']:s['name'] for s in samples},
                 'regions':[], 'primary_region':None, 'historical_fits':[], 'surveys':{}, 'runs':[],
                 'created_at':datetime.now(timezone.utc).isoformat()}
        save(study)
        return study
    allowed = {c['id'] for c in catalog()['cases']}
    if request.case_id not in allowed: raise HTTPException(404, '示例任务不存在')
    identifier = 'case-'+request.case_id
    with connection() as db:
        row = db.execute('SELECT payload FROM studies WHERE id=?', (identifier,)).fetchone()
    if row: return json.loads(row[0])
    study = {**read_json(DATASET/'cases'/request.case_id/'case.json'), 'id': identifier,
             'case_id': request.case_id, 'runs': [], 'created_at': datetime.now(timezone.utc).isoformat()}
    save(study)
    return study


@router.get('/studies/{identifier}')
def detail(identifier: str):
    study = get_study(identifier)
    curves = {}
    for region in study['regions']:
        curves[region['key']] = {role: descriptor.get('data') or read_curve(study['case_id'], descriptor)
                                 for role, descriptor in region['spectra'].items()}
    surveys = {role: desc.get('data') or read_curve(study['case_id'], desc) for role, desc in study.get('surveys', {}).items()}
    return {**study, 'curves': curves, 'survey_curves': surveys}


@router.post('/import')
async def import_curves(control: UploadFile = File(...), target: UploadFile | None = File(None),
                        name: str = Form(...), region: str = Form(...),
                        notes: str = Form(''), pass_energy_control: float | None = Form(None),
                        pass_energy_target: float | None = Form(None)):
    if region not in REGIONS: raise HTTPException(422, '请选择支持的元素谱区；全谱不能直接作为窄谱拟合')
    if not name.strip(): raise HTTPException(422, '请填写研究名称')
    spectra = {}
    for role, upload, pass_energy in [('control', control, pass_energy_control), ('target', target, pass_energy_target)]:
        if upload is None or not upload.filename: continue
        try: curve = parse_spectrum(await upload.read())
        except (ValueError, UnicodeDecodeError) as exc: raise HTTPException(422, str(exc)) from exc
        # Explicitly selected narrow region must include a substantial portion of
        # its main envelope; broad survey files must be cropped before import.
        x = np.array(curve['x'])
        spec = REGIONS[region]
        if np.ptp(x) > 90 or x[-1] < spec['bounds'][0] or x[0] > spec['bounds'][1]:
            raise HTTPException(422, f'{role} 的能量范围与{spec["label"]}窄谱不匹配，请先裁剪或选择正确谱区')
        metadata = {'energy_step_eV': float(np.median(np.diff(x))), 'pass_energy_eV': pass_energy}
        spectra[role] = {'file': upload.filename, 'data': curve, 'acquisition': metadata}
    reference_model = {'si2p': 'si2p', 'fe2p': 'fe2p', 'ni2p': 'ni2p', 'culmm': 'culmm', 'cu2p': 'cu2p-overlap'}.get(region)
    descriptor = {'key': region, 'label': REGIONS[region]['label'], 'spectra': spectra}
    # User imports do not infer chemical templates from the chosen element.
    study = {'id': uuid.uuid4().hex[:12], 'case_id': None, 'title': name.strip(), 'source_kind': 'uploaded',
        'scenario': notes, 'question': '比较分峰候选，并依据专家提示核验峰模型。', 'notes': [notes] if notes else [],
        'source_note': '用户导入数值谱；强度单位由原始数据定义。', 'labels': {'control': '样品 / 对照', 'target': '处理样品'},
        'regions': [descriptor], 'primary_region': region, 'historical_fits': [], 'surveys': {}, 'runs': [],
        'created_at': datetime.now(timezone.utc).isoformat()}
    save(study)
    return {'id': study['id']}


@router.post('/import-image')
async def import_image(file: UploadFile = File(...), name: str = Form(...), region: str = Form(...),
                       calibration: str = Form(...), notes: str = Form('')):
    if region not in REGIONS: raise HTTPException(422, '请选择支持的元素谱区')
    if not name.strip(): raise HTTPException(422, '请填写研究名称')
    content = await file.read()
    try:
        curve, metadata = digitize(content, json.loads(calibration))
        curve = parse_spectrum('\n'.join(f'{x},{y}' for x, y in zip(curve['x'], curve['y'])))
    except (ValueError, TypeError) as exc: raise HTTPException(422, str(exc)) from exc
    spec = REGIONS[region]
    if np.ptp(curve['x']) > 90 or max(curve['x']) < spec['bounds'][0] or min(curve['x']) > spec['bounds'][1]:
        raise HTTPException(422, '标定后的能量范围与所选元素窄谱不匹配')
    identifier = uuid.uuid4().hex[:12]
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    (IMAGE_DIR/(identifier+'.image')).write_bytes(content)
    metadata['source_filename'] = file.filename
    metadata['confirmation_status'] = 'awaiting_confirmation'
    reference_model = {'si2p':'si2p', 'fe2p':'fe2p', 'ni2p':'ni2p', 'culmm':'culmm', 'cu2p':'cu2p-overlap'}.get(region)
    descriptor = {'key': region, 'label': spec['label'], 'spectra': {'control': {
        'file': file.filename, 'data': curve, 'acquisition': {'energy_step_eV': metadata['energy_per_pixel_eV']}}}}
    # User imports do not infer chemical templates from the chosen element.
    study = {'id': identifier, 'case_id': None, 'title': name.strip(), 'source_kind': 'digitized',
        'scenario': notes, 'question': '核对图片提取曲线，再依据峰模型和专家提示进行分峰。',
        'notes': [metadata['method'], metadata['limitations']], 'source_note': 'PNG/JPG谱图数字化；不是仪器原始计数数据。',
        'labels': {'control':'图片提取光谱'}, 'regions':[descriptor], 'primary_region':region,
        'historical_fits':[], 'surveys':{}, 'runs':[], 'digitization': metadata,
        'created_at':datetime.now(timezone.utc).isoformat()}
    save(study)
    return {'id':identifier, 'curve':curve, 'digitization':metadata}


@router.get('/studies/{identifier}/image')
def original_image(identifier: str):
    study = get_study(identifier)
    if study['source_kind'] != 'digitized': raise HTTPException(404, '该记录没有原始谱图图片')
    return FileResponse(IMAGE_DIR/(identifier+'.image'), media_type=study['digitization']['image_media_type'])


class Constraints(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra='forbid')
    background: Literal['auto', 'Linear', 'Shirley', 'Constant'] = 'auto'
    shape: Literal['auto', 'Gaussian', 'Pseudo-Voigt', 'Lorentzian'] = 'auto'
    model: Literal['auto', 'generic'] = 'auto'
    component_count: int | None = Field(default=None, ge=1, le=4)
    component_counts: dict[Literal['control', 'target', 'reference'], Annotated[int, Field(ge=1, le=4)]] = Field(default_factory=dict)
    centers: list[float] = Field(default_factory=list, max_length=4)
    centers_by_role: dict[Literal['control', 'target', 'reference'], Annotated[list[float], Field(max_length=4)]] = Field(default_factory=dict)
    center_tolerance: float = Field(default=.25, ge=.01, le=3)
    fwhm_min: float = Field(default=.45, ge=.1, le=8)
    fwhm_max: float = Field(default=3.5, ge=.2, le=15)
    reference_width_min: float = Field(default=.75, ge=.2, le=3)
    reference_width_max: float = Field(default=1.8, ge=.3, le=5)
    window_min: float | None = None
    window_max: float | None = None
    energy_shifts: dict[Literal['control', 'target', 'reference'], float] = Field(default_factory=dict)
    note: str = ''


class AnalyzeRequest(BaseModel):
    region: str
    constraints: Constraints = Field(default_factory=Constraints)


@router.post('/studies/{identifier}/analyze')
def analyze(identifier: str, request: AnalyzeRequest):
    study = get_study(identifier)
    run = analyze_region(study, request)
    study['runs'].append(run)
    save(study)
    return run


def analyze_region(study, request):
    """Compute one run without saving, shared by guided and automatic analysis."""
    region = next((r for r in study['regions'] if r['key'] == request.region), None)
    if not region: raise HTTPException(422, '该任务没有所选谱区')
    spectra = {role: descriptor.get('data') or read_curve(study['case_id'], descriptor) for role, descriptor in region['spectra'].items()}
    if study.get('digitization', {}).get('confirmation_status') == 'awaiting_confirmation':
        raise HTTPException(422, '请先核对并确认图片提取曲线')
    hints = request.constraints.model_dump()
    if any(v < 1 or v > 4 for v in hints['component_counts'].values()):
        raise HTTPException(422, '每个样品的组分数需在1到4之间')
    if any(len(values) > 4 for values in hints['centers_by_role'].values()):
        raise HTTPException(422, '每个样品最多填写4个化学环境/峰组的主支峰中心')
    # Pydantic's float parser accepts NaN/Infinity, which cannot define bounds.
    numeric = [v for v in [hints['window_min'], hints['window_max'], *hints['centers'],
        *[c for values in hints['centers_by_role'].values() for c in values], *hints['energy_shifts'].values()] if v is not None]
    if not np.isfinite(numeric).all(): raise HTTPException(422, '峰位、拟合窗口和能量校正必须是有限数值')
    try: result = fit_region(region, spectra, hints)
    except ValueError as exc: raise HTTPException(422, str(exc)) from exc
    comparable, reason = comparison_gate(study, region)
    if not comparable:
        result['comparisons'] = []
        result['comparison_limitation'] = reason
    result['claims'] = claims_for(study, result, study.get('evidence', []))
    if study['source_kind'] == 'experimental':
        result['warnings'].insert(0, '本组实验采用人工分峰作为测试答案；答案版本及数值差异见“答案对比”。')
    if study['source_kind'] == 'digitized':
        result['warnings'].insert(0, '输入来自图片数字化，请核对原图和提取曲线；像素点不代表独立计数，AICc仅用于该曲线的候选比较。')
    if request.region == 'cu2p' and not any(r['key'] == 'culmm' for r in study['regions']):
        result['recommendations'].insert(0, '本任务没有Cu LMM窄谱，不能由现有Cu 2p和O 1s确认Cu(I)增加。')
    if request.region == 'ni2p' and any(r['key'] == 'o1s' for r in study['regions']):
        result['recommendations'].insert(0, '继续分析O 1s，检查是否与氢氧化物型环境的解释一致。')
    run = {'id': uuid.uuid4().hex[:12], 'at': datetime.now(timezone.utc).isoformat(),
           'request': request.model_dump(), 'result': result,
           'input_snapshot': {k:v for k,v in study.items() if k not in ('runs','workflows')},
           'input_digest': digest(spectra)}
    return run


@router.post('/studies/{identifier}/automate')
def automate(identifier: str):
    """Execute the supplied narrow regions; never read evaluator labels or old fits."""
    study = get_study(identifier)
    workflow_id = uuid.uuid4().hex[:12]
    keys = [r['key'] for r in study['regions']]
    # Main region first, then the supported companion evidence, then other scans.
    priority = [study['primary_region']]
    if 'cu2p' in keys: priority += ['cu2p', 'culmm']
    if 'ni2p' in keys: priority += ['ni2p', 'o1s']
    order = list(dict.fromkeys(k for k in priority + keys if k in keys))
    steps = [
        {'title': '整理输入', 'detail': f'使用已提供的{len(order)}个窄谱区；全谱保留作概览，不直接分峰。'},
        {'title': '能量参考', 'detail': '保留输入能量轴，不自动将C 1s移到固定峰位；荷电参考由实验依据确认。'},
        {'title': '选择模型', 'detail': '使用谱区声明的参考包络或元素峰组约束，比较背景、峰形与组分数。'},
    ]
    runs, reviews, failures = [], [], []
    for key in order:
        try:
            run = analyze_region(study, AnalyzeRequest(region=key))
        except HTTPException as exc:
            if exc.status_code != 422: raise
            failures.append({'region': key, 'reason': str(exc.detail)})
            steps.append({'title': key, 'detail': f'未完成：{exc.detail}'})
            continue
        run['workflow_id'] = workflow_id
        result = run['result']
        best = next((c for c in result['candidates'] if c['id'] == result.get('recommended_id')),None)
        if best is None:
            reviews.append({'region':key,'message':result['no_recommendation_reason']})
            runs.append(run)
            steps.append({'title':result['region_label'],'detail':'数值计算已记录，当前没有可正式推荐的模型','run_id':run['id']})
            continue
        issues = list(result['warnings'])
        for role, fit in best['fits'].items():
            issues.extend(f'{study["labels"].get(role, role)}：{w}' for w in fit['warnings'])
            if abs(fit['metrics']['residual_lag1']) > .4:
                issues.append(f'{study["labels"].get(role, role)}：残差有连续结构，需检查背景、卫星峰或参考峰形。')
        alternatives = [c for c in result['model_overview'] if c['delta_aicc'] is not None and c['delta_aicc'] <= 10]
        if result['identifiable'] is not False and any(c['component_counts'] != best['component_counts'] for c in alternatives):
            issues.append('相近候选给出不同组分数，需要独立化学证据帮助选择。')
        reviews.extend({'region': key, 'message': w} for w in dict.fromkeys(issues))
        steps.append({'title': result['region_label'],
                      'detail': f'比较{result["evaluated_models"]}个候选，首选{best["background"]}背景、{best["shape"]}峰形。',
                      'run_id': run['id']})
        runs.append(run)
    if 'cu2p' in keys and 'culmm' not in keys:
        reviews.append({'region': 'cu2p', 'message': '缺少Cu LMM窄谱，不能确认Cu(I)增加。'})
    if 'ni2p' in keys:
        reviews.append({'region': 'ni2p', 'message': 'NiO和Ni(OH)₂中的Ni均为+2价；结合O 1s核对环境变化，不自动判定价态升高。'})
    steps.append({'title': '结果复核', 'detail': '保留候选、残差与约束；逐谱区报告窗口面积份额，不跨元素直接换算含量。'})
    workflow = {'id': workflow_id, 'at': datetime.now(timezone.utc).isoformat(),
                'status': ('partial' if runs else 'failed') if failures else 'completed', 'region_order': order,
                'run_ids': [r['id'] for r in runs], 'steps': steps,
                'review_items': reviews, 'failures': failures,
                'note': '自动执行分峰流程已结束；完成不等于化学归属已验证。能量参考与化学态归属仍需实验依据。'}
    study['runs'].extend(runs)
    study.setdefault('workflows', []).append(workflow)
    save(study)
    return {'workflow': workflow, 'runs': runs}


@router.get('/studies/{identifier}/workflows/{workflow_id}/export')
def export_workflow(identifier: str, workflow_id: str, format: Literal['json', 'md'] = 'md',
                    x_deepseek_key: str | None = Header(default=None)):
    study = get_study(identifier)
    workflow = next((w for w in study.get('workflows', []) if w['id'] == workflow_id), None)
    if workflow is None: raise HTTPException(404, '自动流程记录不存在')
    runs = [r for r in study['runs'] if r['id'] in workflow['run_ids']]
    if format == 'json':
        content = json.dumps({'workflow': workflow, 'runs': runs}, ensure_ascii=False, indent=2)
        media_type = 'application/json'
    else:
        from .xps.assistant import AssistantInput, generate_report, export_assistant
        record = generate_report(identifier, AssistantInput(workflow_id=workflow_id), x_deepseek_key)
        return export_assistant(identifier, record['id'])
    return Response(content, media_type=media_type,
                    headers={'Content-Disposition': f'attachment; filename="xps-workflow.{format}"'})


@router.get('/studies/{identifier}/references')
def references(identifier: str, region: str):
    study = get_study(identifier)
    descriptor = next((r for r in study['regions'] if r['key'] == region), None)
    if not descriptor: raise HTTPException(422, '谱区不存在')
    refs = []
    for ref in study['historical_fits']:
        if ref['region'] != descriptor['label']: continue
        with (DATASET/'cases'/study['case_id']/ref['file']).open(encoding='utf-8', newline='') as stream:
            rows = list(csv.DictReader(stream))
        valid = [r for r in rows if r['fit_sum'].strip()]
        axis_offset = ref['alignment']['fit_axis_minus_comparison_axis_eV']
        x = [float(r['binding_energy_eV'])-axis_offset for r in valid]
        bg = np.array([float(r['background']) for r in valid])
        components = np.array([[float(r[c])-bg[i] for i, r in enumerate(valid)] for c in ref['component_columns']])
        centers = [x[int(np.argmax(c))] for c in components]
        refs.append({**ref, 'x': x, 'fit': [float(r['fit_sum']) for r in valid],
                     'observed': [float(r['observed_intensity']) for r in valid],
                     'background': bg.tolist(), 'components': components.tolist(), 'peak_centers_eV': centers,
                     'fitted_points': len(x), 'alignment_note': '已移除该拟合相对输入导出轴的额外偏移；未自动进行荷电参考。'})
    return {'references': refs, 'note': '这些人工分峰版本作为本次测试答案；未拟合边缘不补零。'}



@router.get('/studies/{identifier}/export')
def export(identifier: str, format: Literal['json', 'md', 'csv'] = 'json', run_id: str | None = None,
           candidate_id: str | None = None, role: str = 'control',
           x_deepseek_key: str | None = Header(default=None)):
    study = get_study(identifier)
    run = next((r for r in study['runs'] if r['id'] == run_id), None) if run_id else study['runs'][-1] if study['runs'] else None
    if not run: raise HTTPException(422, '请先完成一次分峰分析')
    if format == 'md':
        from .xps.assistant import AssistantInput, generate_report, export_assistant
        record = generate_report(identifier, AssistantInput(run_id=run['id'], candidate_id=candidate_id),
                                 x_deepseek_key, study=study, runs=[run])
        return export_assistant(identifier, record['id'])
    if format == 'csv':
        candidate = next((c for c in run['result']['candidates'] if c['id'] == candidate_id), None) if candidate_id else run['result']['candidates'][0]
        if candidate is None or role not in candidate['fits']: raise HTTPException(422, '候选或样品不存在')
        plot = candidate['fits'][role]['plot']
        out = io.StringIO(); writer = csv.writer(out)
        writer.writerow(['binding_energy_eV', 'observed_intensity', 'fit_sum', 'background', 'residual']+
                        [f'component_{i+1}' for i in range(len(plot['components']))])
        writer.writerows(zip(plot['x'], plot['observed'], plot['fit'], plot['background'], plot['residual'], *plot['components']))
        return Response(out.getvalue(), media_type='text/csv; charset=utf-8', headers={'Content-Disposition': 'attachment; filename="xps-fit.csv"'})
    return Response(json.dumps({'study': run.get('input_snapshot', {k: v for k, v in study.items() if k != 'runs'}), 'run': run}, ensure_ascii=False, indent=2),
                    media_type='application/json', headers={'Content-Disposition': 'attachment; filename="xps-analysis.json"'})


@router.post('/studies/{identifier}/confirm-image')
def confirm_legacy_image(identifier: str):
    study = get_study(identifier)
    if not study.get('digitization'):
        raise HTTPException(422, '该任务没有待确认的图片提取')
    study['digitization']['confirmation_status'] = 'confirmed'
    study['digitization']['confirmed_at'] = datetime.now(timezone.utc).isoformat()
    save(study)
    return {'id':identifier,'status':'confirmed'}
