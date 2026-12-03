import csv
import io
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, Field

from .analysis import diagnosis, image_uri, sem_candidates, summarize, xps_candidates
from .search import mcts, graph_search, search_space, display
from .evidence import Evidence, cross_checks
from .llm import advise, settings
from . import benchmark

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
DATA.mkdir(exist_ok=True)
DB = DATA / 'workspace.sqlite3'
app = FastAPI(title='材料表征协同解析')
app.mount('/static', StaticFiles(directory=ROOT / 'static'), name='static')


def connection():
    db = sqlite3.connect(DB)
    db.execute('CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    return db


def save(record):
    with connection() as db:
        db.execute('INSERT INTO records VALUES (?, ?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload', (record['id'], json.dumps(record, ensure_ascii=False)))


def records():
    with connection() as db:
        return [json.loads(row[0]) for row in db.execute('SELECT payload FROM records ORDER BY rowid')]


def get_record(identifier):
    with connection() as db:
        row = db.execute('SELECT payload FROM records WHERE id=?', (identifier,)).fetchone()
    if not row:
        raise HTTPException(404, '样品不存在')
    return json.loads(row[0])


def applicable(sample):
    return [h for r in records() for h in r.get('hints', []) if r['id'] == sample['id'] or (h['scope'] == 'batch' and r['batch'] == sample['batch'] and r['kind'] == sample['kind'])]


def view(sample):
    candidates = json.loads(json.dumps(sample['candidates']))
    hints = applicable(sample)
    summary = summarize(sample, candidates, hints)
    result = {**sample, 'candidates': candidates, 'applied_hints': hints, 'summary': summary, 'diagnosis': diagnosis(sample), 'cross_checks':cross_checks(sample)}
    fields,domains=search_space(sample['kind'])
    result['choice_options']={f:[display(f,v) for v in d] for f,d in zip(fields,domains)}
    if sample.get('advice') and sample['advice'].get('based_on_hint_ids',[]) != sorted(h['id'] for h in hints):
        result.pop('advice',None)
    return result


def create_sample(name, kind, batch, notes, data, source):
    record = dict(id=uuid.uuid4().hex[:12], name=name, kind=kind, batch=batch, notes=notes, source=source, created_at=datetime.now(timezone.utc).isoformat(), data=data, hints=[], events=[])
    record['candidates'] = xps_candidates(data) if kind == 'XPS' else sem_candidates(data)
    save(record)
    return record


@app.get('/')
def index():
    return FileResponse(ROOT / 'static/index.html')


@app.get('/api/samples')
def list_samples():
    return [{k: r[k] for k in ['id', 'name', 'kind', 'batch', 'source']} for r in records()]


@app.get('/api/samples/{identifier}')
def sample_detail(identifier: str):
    return view(get_record(identifier))


@app.post('/api/import')
async def import_sample(file: UploadFile = File(...), kind: str = Form(...), name: str = Form(...), batch: str = Form(...), notes: str = Form(''), nm_per_pixel: float = Form(1)):
    if kind not in ['XPS', 'SEM']:
        raise HTTPException(422, '类型必须为 XPS 或 SEM')
    if not name.strip() or not batch.strip():
        raise HTTPException(422, '请填写样品名称和批次')
    content = await file.read()
    if kind == 'XPS':
        try:
            text = content.decode('utf-8-sig')
            rows = list(csv.reader(io.StringIO(text), delimiter='\t' if '\t' in text.splitlines()[0] else ','))
            points = []
            for index, row in enumerate(rows):
                if not row or not any(v.strip() for v in row):
                    continue
                try:
                    if len(row) != 2:
                        raise ValueError()
                    pair = [float(v) for v in row]
                except ValueError:
                    if index == 0 and len(row) == 2:
                        continue
                    raise ValueError(f'第 {index+1} 行需要两列数值')
                points.append(pair)
            array = np.array(points, dtype=float)
            if len(points) < 30 or not np.isfinite(array).all():
                raise ValueError('至少需要 30 个有限数值采样点')
            array = array[np.argsort(array[:, 0])]
            if np.any(np.diff(array[:, 0]) <= 0):
                raise ValueError('结合能不能重复')
            if array[0, 0] > 136 or array[-1, 0] < 146:
                raise ValueError('支持 Pb 4f，谱区须覆盖 136–146 eV')
            if np.ptp(array[:, 1]) <= 0:
                raise ValueError('强度没有变化，无法拟合')
            data = {'x': array[:, 0].tolist(), 'y': array[:, 1].tolist()}
        except (UnicodeDecodeError, ValueError, IndexError) as exc:
            raise HTTPException(422, f'CSV 读取失败：{exc}') from exc
    else:
        if not np.isfinite(nm_per_pixel) or nm_per_pixel <= 0:
            raise HTTPException(422, '每像素尺寸必须大于 0')
        try:
            image = Image.open(io.BytesIO(content)).convert('L')
            if min(image.size) < 32:
                raise ValueError('图像至少为 32 × 32 像素')
            original_width = image.width
            image.thumbnail((640, 640))
            pixels = np.array(image)
            if np.ptp(pixels) == 0:
                raise ValueError('图像没有灰度变化')
            data = {'pixels': pixels.tolist(), 'image': image_uri(pixels), 'nm_per_pixel': nm_per_pixel * original_width / image.width, 'width': image.width, 'height': image.height}
        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise HTTPException(422, f'图像读取失败：{exc}') from exc
    record = create_sample(name.strip(), kind, batch.strip(), notes, data, file.filename)
    return {'id': record['id']}


class Hint(BaseModel):
    kind: str
    field: str = ''
    value: str
    scope: str = 'sample'
    note: str = ''


@app.post('/api/samples/{identifier}/hints')
def add_hint(identifier: str, hint: Hint):
    sample = get_record(identifier)
    if hint.scope not in ['sample', 'batch'] or hint.kind not in ['choice', 'maximum']:
        raise HTTPException(422, '不支持的提示类型或范围')
    if hint.kind == 'choice':
        fields,domains=search_space(sample['kind'])
        if hint.field not in fields or hint.value not in [display(hint.field,v) for v in domains[fields.index(hint.field)]]:
            raise HTTPException(422, '所选参数不存在')
        label = f'{hint.field} = {hint.value}'
    else:
        try:
            value = float(hint.value)
            if not np.isfinite(value) or value < 0:
                raise ValueError()
        except ValueError:
            raise HTTPException(422, '结论上限必须为非负有限数值')
        label = f'结论 ≤ {value:g} ' + ('%' if sample['kind'] == 'XPS' else 'nm')
    h = {**hint.model_dump(), 'id': uuid.uuid4().hex[:12], 'label': label, 'owner': identifier, 'created_at': datetime.now(timezone.utc).isoformat()}
    sample['hints'].append(h)
    sample.pop('advice',None)
    sample['events'].append({'action': '添加提示', 'label': label, 'at': h['created_at']})
    save(sample)
    affected = []
    for other in records():
        if other['id'] == identifier or (hint.scope == 'batch' and other['batch'] == sample['batch'] and other['kind'] == sample['kind']):
            affected.append({'id': other['id'], 'name': other['name'], 'summary': view(other)['summary']})
    return {'affected': affected}


@app.delete('/api/samples/{identifier}/hints/{hint_id}')
def delete_hint(identifier: str, hint_id: str):
    sample = get_record(identifier)
    found = next((h for h in sample['hints'] if h['id'] == hint_id), None)
    if not found:
        raise HTTPException(404, '提示不存在')
    sample['hints'] = [h for h in sample['hints'] if h['id'] != hint_id]
    sample.pop('advice',None)
    sample['events'].append({'action': '撤销提示', 'label': found['label'], 'at': datetime.now(timezone.utc).isoformat()})
    save(sample)
    return {'ok': True}


@app.get('/api/samples/{identifier}/export')
def export(identifier: str, format: str = 'json'):
    sample = view(get_record(identifier))
    if format == 'json':
        return Response(json.dumps(sample, ensure_ascii=False, indent=2), media_type='application/json', headers={'Content-Disposition': 'attachment; filename="analysis.json"'})
    if format != 'md':
        raise HTTPException(422, '支持 json 或 md')
    s = sample['summary']
    lines = [f"# {sample['name']} · 解析记录", '', f"类型：{sample['kind']}；批次：{sample['batch']}；来源：{sample['source']}", '', sample['notes'], '', f"候选 {len(sample['candidates'])} 个，保留 {s['counts']['active']} 个，规则排除 {s['counts']['rule']} 个，提示排除 {s['counts']['hint']} 个。", f"结论范围：{s['range']}；单位：{'%' if sample['kind'] == 'XPS' else 'nm'}。候选范围不是统计置信区间。", '', '## 专家提示']
    lines += [f"- {h['label']}（{h['scope']}）：{h['note']}" for h in sample['applied_hints']]
    lines += ['', '## 候选依据', '', '| 方案 | 参数 | 结论 | 状态 | 依据 |', '|---|---|---|---|---|']
    lines += [f"| {c['id']} | {c['choices']} | {c['value']} | {c['status']} | {'；'.join(c['rules'] + c['hint_reasons']) or '通过已实现规则'} |" for c in sample['candidates']]
    lines += ['', '## 待检验解释']
    lines += [f"- {d['title']}：{d['evidence']} 补测建议：{d['test']}" for d in sample['diagnosis']]
    if sample.get('provenance'):
        p = sample['provenance']
        lines += ['', '## 数据出处与处理',
                  f"{p.get('authors', '')} · {p.get('title', '')}",
                  f"来源：{p.get('url', '')}；许可：{p.get('license', '')}（{p.get('license_url', '')}）。",
                  p.get('import_transformation', '')]
        if sample.get('reference_file'):
            lines += [f"参考标注：{sample['reference_file']}；原始标注：{sample['annotation_file']}。",
                      f"裁剪：{p['crop_bbox_xyxy']}；尺度：{sample['data']['nm_per_pixel']:.6g} nm/px。{p['scale_method']}"]
    lines += ['', '## 搜索记录', json.dumps(sample.get('search', {'method':'exhaustive'}), ensure_ascii=False), '', '## 跨表征核验']
    lines += [f"- {c['title']}（{c['status']}）：{c['detail']} 来源：{', '.join(c['sources'])}" for c in sample['cross_checks']]
    lines += ['', '## DeepSeek 建议（未验证）', json.dumps(sample.get('advice',{}), ensure_ascii=False), '', '## 方法范围', 'MCGS-UCT-DAG 或枚举；固定 Pb 4f 双峰约束；亮区连通域分割。跨表征按明确身份与单位核验；LLM 建议需专家确认。']
    return Response('\n'.join(lines), media_type='text/markdown; charset=utf-8', headers={'Content-Disposition': 'attachment; filename="analysis.md"'})


class SearchRequest(BaseModel):
    budget: int = Field(default=24, ge=1, le=72)
    seed: int = 42


@app.post('/api/samples/{identifier}/search')
def search(identifier: str, request: SearchRequest):
    sample = get_record(identifier)
    try:
        candidates, metadata = mcts(sample, request.budget, request.seed, applicable(sample))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    sample['candidates'], sample['search'] = candidates, metadata
    sample.pop('advice', None)
    sample['events'].append({'action':'蒙特卡洛图搜索', 'label':f"计算 {metadata['evaluated']} / {metadata['feasible_space']}，seed={request.seed}", 'at':datetime.now(timezone.utc).isoformat()})
    save(sample)
    return view(sample)


@app.post('/api/samples/{identifier}/search/stream')
def stream_search(identifier: str, request: SearchRequest):
    sample=get_record(identifier)
    hints=applicable(sample)
    generator=graph_search(sample,request.budget,request.seed,hints)
    try:
        first=next(generator)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
    def stream():
        yield json.dumps(first,ensure_ascii=False)+'\n'
        working=[]
        for event in generator:
            if event['type']=='iteration':
                working.append(event['candidate'])
                event['summary']=summarize(sample,working,hints)
            elif event['type']=='complete':
                # Save onto the latest record so concurrent notes/hints are retained.
                latest=get_record(identifier)
                latest['candidates'],latest['search']=event['candidates'],event['search']
                latest.pop('advice',None)
                latest['events'].append({'action':'蒙特卡洛图搜索','label':f"计算 {len(working)} 个方案，合并 {event['search']['graph']['merge_count']} 条等价状态路径",'at':datetime.now(timezone.utc).isoformat()})
                save(latest)
            yield json.dumps(event,ensure_ascii=False)+'\n'
    return StreamingResponse(stream(),media_type='application/x-ndjson',headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})


@app.get('/api/llm/status')
def llm_status():
    config = settings()
    return {'configured':bool(config['DEEPSEEK_API_KEY']),'model':config['DEEPSEEK_MODEL']}


@app.post('/api/samples/{identifier}/advice')
def llm_advice(identifier: str):
    sample = get_record(identifier)
    try:
        result = advise(view(sample))
    except ValueError as exc:
        raise HTTPException(502, str(exc)) from exc
    sample['advice'] = result
    result['based_on_hint_ids'] = sorted(h['id'] for h in applicable(sample))
    save(sample)
    return result


class EvidenceRequest(BaseModel):
    specimen_id: str = Field(min_length=1)
    evidence: list[Evidence]


@app.post('/api/samples/{identifier}/evidence')
def attach_evidence(identifier: str, request: EvidenceRequest):
    sample = get_record(identifier)
    sample['specimen_id'] = request.specimen_id
    sample['evidence'] = [e.model_dump() for e in request.evidence]
    sample.pop('advice',None)
    save(sample)
    return {'cross_checks':cross_checks(sample)}


@app.get('/api/public-datasets')
def public_datasets():
    path = ROOT / 'datasets/public/manifest.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'papers':[], 'samples':[]}


@app.post('/api/public-datasets/import')
def import_public_datasets():
    manifest = public_datasets()
    imported = []
    for entry in manifest.get('samples',[]):
        key = entry['dataset_id']
        existing = next((r for r in records() if r.get('dataset_id')==key),None)
        if existing:
            imported.append(existing['id'])
            continue
        sample = dict(id=uuid.uuid4().hex[:12], created_at=datetime.now(timezone.utc).isoformat(), hints=[], events=[], **entry)
        raw = np.array([entry['data']['x'],entry['data']['y']],dtype=float).T
        energies, inverse = np.unique(raw[:,0],return_inverse=True)
        intensities = np.bincount(inverse,weights=raw[:,1])/np.bincount(inverse)
        sample['data'] = {'x':energies.tolist(),'y':intensities.tolist()}
        sample['provenance'] = {**entry.get('provenance',{}),'import_transformation':f'结合能升序；{len(raw)-len(energies)} 个重复能量点按原始强度均值合并。原文件保留。'}
        sample['evidence'] = [Evidence(**e).model_dump() for e in entry.get('evidence',[])]
        sample['candidates'],sample['search'] = mcts(sample,24)
        save(sample)
        imported.append(sample['id'])
    return {'imported':imported}


@app.post('/api/public-sem/import')
def import_public_sem():
    manifest=json.loads((ROOT/'datasets/public/sem/sem-manifest.json').read_text(encoding='utf-8'))
    imported=[]
    for entry in manifest['samples']:
        existing=next((r for r in records() if r.get('dataset_id')==entry['dataset_id']),None)
        if existing:
            imported.append(existing['id']);continue
        pixels=np.array(Image.open(ROOT/'datasets/public'/entry['image_file']).convert('L'))
        sample={**entry,'id':uuid.uuid4().hex[:12],'created_at':datetime.now(timezone.utc).isoformat(),'hints':[],'events':[],'data':{'pixels':pixels.tolist(),'image':image_uri(pixels),'nm_per_pixel':entry['nm_per_pixel'],'width':pixels.shape[1],'height':pixels.shape[0]}}
        sample['candidates'],sample['search']=mcts(sample,12)
        save(sample);imported.append(sample['id'])
    return {'imported':imported}


@app.get('/api/test-datasets')
def test_datasets():
    return benchmark.manifest()


@app.post('/api/test-datasets/sem/import')
def import_test_sem():
    imported = []
    for entry in benchmark.manifest()['samples']:
        existing = next((r for r in records() if r.get('dataset_id') == entry['dataset_id']), None)
        if existing:
            imported.append(existing['id'])
            continue
        data = benchmark.load_image(entry)
        data['image'] = image_uri(np.array(data['pixels'], dtype='uint8'))
        sample = {**entry, 'id': uuid.uuid4().hex[:12],
                  'created_at': datetime.now(timezone.utc).isoformat(),
                  'hints': [], 'events': [], 'data': data}
        sample['candidates'], sample['search'] = mcts(sample, 12)
        save(sample)
        imported.append(sample['id'])
    return {'imported': imported}


@app.post('/api/test-datasets/import')
def import_test_datasets():
    xps = import_public_datasets()['imported']
    sem = import_test_sem()['imported']
    return {'imported': xps + sem, 'xps_count': len(xps), 'sem_count': len(sem)}
