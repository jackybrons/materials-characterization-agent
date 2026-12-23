"""Run the public XPS practice problems with only on-demand measurements accessible."""
import json
import os
from tempfile import TemporaryDirectory
from pathlib import Path
import sys
from concurrent.futures import ProcessPoolExecutor

os.environ['OPENBLAS_NUM_THREADS'] = '1'
os.environ['MKL_NUM_THREADS'] = '1'
ROOT = Path(__file__).resolve().parents[1]
BANK = ROOT/'参考资料/CharBench/examples/xps-simu'
OUT = ROOT/'tmp/xps-nine'
sys.path.insert(0,str(ROOT))


def run_case(case, folder):
    opened = set()
    base = BANK/case
    def audit(event,args):
        if event!='open' or not isinstance(args[0],(str,bytes)):
            return
        path = Path(os.fsdecode(args[0])).absolute()
        if path.is_relative_to(ROOT/'tmp') and path.suffix in ('.json','.md') and 'w' not in str(args[1]):
            raise PermissionError('禁止回读历史报告 '+str(path))
        if not path.is_relative_to(ROOT/'参考资料'):
            return
        name = path.relative_to(base).as_posix() if path.is_relative_to(base) else ''
        if not (name in ('agent/input.json','agent/data/survey_control.csv','agent/data/survey_target.csv',
                         'evaluator/regions.json','evaluator/scan_info.json') or
                (path.parent==base/'evaluator/spectra' and path.suffix=='.csv')):
            raise PermissionError('访问了非测量资料 '+str(path))
        opened.add(name)
    sys.addaudithook(audit)
    from app.xps import charbench, workflow
    study = dict(charbench.start(case),case_id=case,id=case,runs=[],workflows=[])
    from app import xps_api
    xps_api.DB = Path(folder)/(case+'.sqlite3')
    batch = workflow.execute(study)
    w = batch['workflow']
    assert w['decision']['status']=='pending' and not w['advice']
    assert w['steps'][0]['node']==1 and w['steps'][-1]['next']==0
    assert set(t['node'] for t in w['steps']) == set(range(1,10))
    assert 2<=len(w['proposals'])<=3
    assert all('reference_model' not in r for r in study['regions'])
    if w['joint'] and w['joint']['fractions'] is not None:
        joint=w['joint']
        best=min(joint['models'],key=lambda m:m['rss'])
        assert any(p.get('joint') for p in w['proposals'])
        assert not joint['absolute_reasons'] and joint['validation']['converged']
        assert all(s['rms']<=1.5 and abs(s['lag'])<=.4 for s in best['scans'])
        assert all(s['validation_rms']<=1.5 for s in joint['validation']['scans'])
    if w['joint'] and w['joint']['mode']=='contrast':
        assert w['joint']['fractions'] is None
        assert any(p.get('joint') for p in w['proposals'])
        assert all(s['rms']<=1.5 and abs(s['lag'])<=.4 for m in w['joint']['differential'] for s in m['scans'])
    assert all(p['regions'] and p['checks'] is not None and p['gaps'] for p in w['proposals'])
    assert all(not p['regions']['cu2p']['candidate_id'] for p in w['proposals']
               if 'Cu LMM' in study['charbench']['unavailable'] and 'cu2p' in p['regions'])
    for p in w['proposals']:
        for part in p['regions'].values():
            if len(part['signals'])<2:
                assert not part['candidate_id']
    from app.xps.reporting import fitting_section
    # Local preview uses only generated proposals. Do not submit or select an answer.
    preview = fitting_section(dict(brief=dict(task_id=case,measurement_type='XPS',question=study['question']),
        labels=study['labels'],samples=study['samples'],runs=[],study_selection=w))
    assert all(p['title'] in preview for p in w['proposals'])
    (OUT/(case+'.md')).write_text(preview,encoding='utf8')
    if w['failures'] or not w['proposals'] or w['steps'][-1]['node']!=9:
        raise AssertionError((case,w['failures'],w['steps'][-1]))
    for a,b in zip(w['steps'],w['steps'][1:]):
        assert a['next']==b['node']
    for p in w['proposals']:
        for key, option in p['regions'].items():
            if option['candidate_id']:
                result = next(r['result'] for r in batch['runs'] if r['request']['region']==key)
                assert option['candidate_id'] in result['shortlist']
                assert result['identifiable'] is not False
            assert option['values']
    report = {k:w[k] for k in ('steps','requests','joint','attempts','proposals','status','failures','decision')}
    report['axes'] = {key:part['calibration'] for key,part in w['proposals'][0]['regions'].items()}
    report['question'] = study['question']
    report['opened'] = sorted(opened)
    report['measurements'] = study['charbench']['observations']
    (OUT/(case+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    return dict(case=case,workflow_status=w['status'],scans=sum(n.startswith('evaluator/spectra/') for n in opened),
                joint=w['joint']['mode'] if w['joint'] and not w['joint']['reasons'] else None,
                attempts=sum(map(len,w['attempts'].values())),
                computed=sum(a['search']['computed'] for attempts in w['attempts'].values() for a in attempts),
                regions=len(batch['runs']),nodes=sorted({e['node'] for e in w['steps']}),
                returns=[f"{e['node']}→{e['next']}" for e in w['steps'] if 0<e['next']<=e['node']],
                qualified=sum(bool(r['result']['shortlist']) for r in batch['runs']),
                proposals=[p['title'] for p in w['proposals']],status=w['proposals'][0]['status'],
                failed=w['failures'])


def write_summary(rows):
    from collections import Counter
    count = sum(len(r['proposals']) for r in rows)
    transitions = Counter(step for r in rows for step in r['returns'])
    modes = Counter(r["joint"] for r in rows)
    lines = ['# XPS 九步流程实测', '',
        f"运行 {len(rows)} 道公开输入，生成 {count} 套待选方案。每题均从①开始，在⑨结束，未代专家选案。", '',
        f"共读取 {sum(r['scans'] for r in rows)} 份窄谱和补测文件，另有每题两张初始全谱。"
        f"共执行 {sum(r['attempts'] for r in rows)} 轮单窗求解，计算 {sum(r['computed'] for r in rows)} 个模型组合，包含回溯重算。"
        f"最后保留的 {sum(r['regions'] for r in rows)} 个拟合谱区中，{sum(r['qualified'] for r in rows)} 个有数值合格候选。", '',
        '实际回退次数为 '+ '、'.join(f'{edge} 共 {n} 次' for edge,n in sorted(transitions.items()))+'。⑨→②包括继续查看配套谱和取得新校正信息后重算。', '',
        f"另有 {sum(bool(r['joint']) for r in rows)} 题保留联合方案，其中 {modes['absolute']} 题通过绝对包络与留点预测，{modes['contrast']} 题仅保留差谱。下表拟合状态仅统计单窗，不含联合求解和独立空白检验。", '',
        '流程完成和物种判定分开统计。部分完成表示至少一个谱区没有完成合格分峰，仍可保留合规观测。数值合格与化学归属分开判定。'
        f"其中 {sum(r['status']=='observations_only' for r in rows)} 题的首个方案仅报告观测。运行程序不读取标准答案，另见独立的逐题对照。", '',
        '|题目与方案|测量文件|数值合格 / 拟合谱区|计算组合|拟合状态|主谱候选|运行记录|','|---|---:|---:|---:|---|---|---|']
    for r in rows:
        name = r['case']
        status = '部分完成' if r['workflow_status']=='partial' else '完成'
        titles = '、'.join(t.split(' · ',1)[1] for t in r['proposals'])
        lines.append(f"|[{name}](../tmp/xps-nine/{name}.md)|{r['scans']}|{r['qualified']} / {r['regions']}|"
                     f"{r['computed']}|{status}|{r['proposals'][0].split(' · ')[0]} · {titles}|[轨迹](../tmp/xps-nine/{name}.json)|")
    lines.extend(['','## 复现方法','',
       '在项目根目录运行 \u0060.venv/Scripts/python.exe tools/test_xps_flow.py\u0060。每题使用独立进程和临时数据库，运行本地规则与数值求解，不调用外部模型。'
       '链接指向本地生成的文件。重新运行会更新这份汇总和每题的 Markdown、JSON。','',
       '文件读取审计在导入应用前启用。参考资料目录中只允许打开本题公开输入、两张全谱、取谱目录、采集信息和测量 CSV。'
       '每题记录实际打开的文件、取谱申请、节点转移、参数、剪枝、数值诊断和完整方案。此题集用于开发回归，不是独立盲测。',''])
    (ROOT/'docs/XPS九步流程实测.md').write_text('\n'.join(lines),encoding='utf8')


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    cases = [f'H{i:02d}' for i in range(1,19)]
    rows = []
    with TemporaryDirectory() as folder, ProcessPoolExecutor(max_workers=3,max_tasks_per_child=1) as pool:
        for row in pool.map(run_case,cases,[folder]*len(cases)):
            print(row,flush=True)
            rows.append(row)
    (OUT/'summary.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
    write_summary(rows)
