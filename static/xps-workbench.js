'use strict';
let bundleRows=[];
$('#open-bundle').onclick=()=>{if(!busy)$('#bundle-dialog').showModal();};
$('#close-bundle').onclick=()=>$('#bundle-dialog').close();
const roleOptions=()=>Object.entries(names).map(([k,v])=>`<option value="${k}">${esc(v)}</option>`).join('');
const regionOptions=()=>'<option value="">请选择谱区</option><option value="survey">全谱</option>'+Object.entries(catalogData?.regions || {}).map(([k,v])=>`<option value="${k}">${esc(v.label)}</option>`).join('');
async function previewBundle(files){
  $('#bundle-error').textContent='';bundleRows=[];
  try{
    let metadata={},labels={};
    const caseFile=files.find(f=>f.name==='case.json'),scanFile=files.find(f=>f.name==='scan_info.json');
    if(caseFile){const data=JSON.parse(await caseFile.text());labels=data.labels || {};if(!$('#bundle-name').value)$('#bundle-name').value=data.title || '';for(const r of data.regions || [])for(const [role,d] of Object.entries(r.spectra))metadata[`${r.key}_${role}.csv`]=d.acquisition;}
    if(scanFile){for(const [path,d] of Object.entries(JSON.parse(await scanFile.text())))metadata[path.split('/').pop()]=d;}
    const skipped=[];
    for(const file of files){
      const path=file.webkitRelativePath || file.name;
      if(!/\.(?:csv|tsv)$/i.test(file.name))continue;
      const content=await file.text(),first=content.replace(/^\uFEFF/,'').trim().split(/\r?\n/)[0];
      if(/\/(evaluator|fits)\//i.test(path) || first.split(/[,\t]/).length!==2){skipped.push(file.name);continue;}
      const match=file.name.match(/^(.+)_(control|target|reference)\.(?:csv|tsv)$/i);
      let region=match?.[1].toLowerCase() || '';
      if(!catalogData.regions[region]){
        const lines=content.trim().split(/\r?\n/);
        const energy=line=>Number(line.split(/[,\t]/)[0]);
        const span=Math.abs(energy(lines.at(-1))-energy(lines[1]));
        region=span>90 || /survey|全谱/i.test(file.name)?'survey':'';
      }
      bundleRows.push({filename:file.name,content,region,role:match?match[2].toLowerCase():'control',acquisition:metadata[file.name] || {}});
    }
    if(!bundleRows.length)throw new Error('未找到两列原始数值谱。请选择 agent/data 或包含原始 CSV / TSV 的目录。');
    $('#survey-settings').open=bundleRows.every(r=>r.region==='survey' || !r.region);
    $('#bundle-mapping').innerHTML=`<p>找到 ${bundleRows.length} 条原始谱${skipped.length?`；跳过 ${skipped.length} 份参考拟合或非两列文件`:''}。请核对映射。</p><table><thead><tr><th>导入</th><th>文件</th><th>样品角色</th><th>谱区</th><th>通能 / eV</th></tr></thead><tbody>${bundleRows.map((r,i)=>`<tr data-bundle-row="${i}"><td><input type="checkbox" class="bundle-include" checked aria-label="导入 ${esc(r.filename)}"></td><td>${esc(r.filename)}</td><td><select class="bundle-role" aria-label="${esc(r.filename)} 样品角色">${roleOptions()}</select></td><td><select class="bundle-region" aria-label="${esc(r.filename)} 谱区">${regionOptions()}</select></td><td><input class="bundle-pass" type="number" min="0" step="any" aria-label="${esc(r.filename)} 通能" value="${r.acquisition.pass_energy_eV ?? ''}"></td></tr>`).join('')}</tbody></table>`;
    document.querySelectorAll('[data-bundle-row]').forEach(row=>{const r=bundleRows[Number(row.dataset.bundleRow)];row.querySelector('.bundle-role').value=r.role;row.querySelector('.bundle-region').value=r.region;});
    $('#bundle-samples').innerHTML=Object.entries(names).map(([role,label])=>`<fieldset><legend>${esc(label)}样品（仅填写已选文件涉及的角色）</legend><label for="bundle-${role}-name">样品名称（可选）</label><input id="bundle-${role}-name" value="${esc(labels[role] || '')}"><label for="bundle-${role}-composition">化学背景与已知组成</label><input id="bundle-${role}-composition" placeholder="例如 SnO2；未知请明确填写未知"><label for="bundle-${role}-energy">能量参考依据（未知留空）</label><input id="bundle-${role}-energy"></fieldset>`).join('');
  }catch(error){$('#bundle-error').textContent=error.message;}
}
for(const id of ['bundle-files','bundle-folder'])$('#'+id).onchange=event=>previewBundle([...event.target.files]);
$('#bundle-form').onsubmit=async event=>{
  event.preventDefault();const button=$('#bundle-submit');button.disabled=true;$('#bundle-error').textContent='';
  try{
    const spectra=[...document.querySelectorAll('[data-bundle-row]')].filter(row=>row.querySelector('.bundle-include').checked).map(row=>{
      const original=bundleRows[Number(row.dataset.bundleRow)],pass=row.querySelector('.bundle-pass').value;
      return {...original,role:row.querySelector('.bundle-role').value,region:row.querySelector('.bundle-region').value,acquisition:{...original.acquisition,pass_energy_eV:pass===''?null:Number(pass)}};
    });
    if(!spectra.length)throw new Error('请至少选择一条原始谱');
    if(spectra.some(s=>!s.region))throw new Error('请为每条光谱选择谱区');
    const samples=[...new Set(spectra.map(s=>s.role))].map(role=>{
      const name=$(`#bundle-${role}-name`).value.trim(),composition=$(`#bundle-${role}-composition`).value.trim(),energy=$(`#bundle-${role}-energy`).value.trim();
      if(!composition)throw new Error(`请填写${names[role]}的化学背景`);
      return {id:crypto.randomUUID(),role,name:name || spectra.find(s=>s.role===role).filename,composition,energy_reference:energy?{status:'known',value:energy}:{status:'unknown',value:null}};
    });
    const control=samples.find(s=>s.role==='control'),target=samples.find(s=>s.role==='target'),difference=$('#bundle-treatment').value.trim();
    const relationships=control && target && difference?[{control_id:control.id,target_id:target.id,treatment_difference:difference}]:[];
    const created=await api('/api/xps/bundles',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:$('#bundle-name').value.trim() || spectra[0].filename,samples,relationships,spectra})});
    $('#bundle-dialog').close();await openStudy(created.id,false);if(study?.id!==created.id)return;
    if(!created.region_count && $('#survey-key').value.trim())$('#deepseek-key').value=$('#survey-key').value.trim();
    $('#survey-key').value='';
    if(!created.region_count && !$('#deepseek-key').value.trim() && $('#deepseek-status').dataset.configured!=='true'){
      status('已完成本地全谱筛查。查看整组分析计划，核查建议补测的窄谱。');
      return;
    }
    await runWorkflow();
  }catch(error){$('#bundle-error').textContent=error.message;}finally{button.disabled=false;}
};
window.loadAnalysisPlan=async()=>{
  const plan=await api(`/api/xps/studies/${study.id}/plan`);
  $('#analysis-plan').open=Boolean(plan.practice || !study.regions.length);
  $('#plan-count').textContent=`${plan.survey_roles.length} 全谱 · ${plan.regions.length} 窄谱区`;
  const p=plan.practice || plan.measurement_plan;
  const preview=p?`<p>${esc(p.reason)}</p><p>${plan.practice?'申请':'建议核查'}谱区 · ${esc(p.requested.join('、') || '请确认材料组成')}</p>
    ${Object.entries(p.survey).map(([role,scans])=>`<p>${esc(names[role])}全谱峰高信噪比 · ${esc(Object.entries(scans).map(([name,m])=>name+' '+(m.snr??'—')).join(' / '))}</p>`).join('')}
    <p>以窗口两端各 10% 的采样点拟合线性背景。净峰高除以端点残差标准差低于 5 时需复核。该阈值仅用于筛查。</p>
    ${p.collected?`<details><summary>窄谱与补测记录 · 含窗口、信噪比、净积分和采集条件</summary><label>查看原谱<select id="practice-scan"><option value="">选择测量</option>${Object.entries(p.observations).flatMap(([name,roles])=>Object.keys(roles).map(role=>`<option value="${esc(new URLSearchParams({name,role}).toString())}">${esc(name)} · ${esc(names[role] || role)}</option>`)).join('')}</select></label><div id="practice-plot"></div><pre id="practice-info"></pre></details>`:''}`:'';
  $('#plan-content').innerHTML=`${preview}<p>${esc(plan.oxygen || '')}</p><p>${esc(plan.practice?'补测单独核验，不并入主测点拟合。':plan.note)}</p><div class="table-wrap"><table><thead><tr><th>谱区</th><th>样品与点数</th><th>分析前待核对</th></tr></thead><tbody>${plan.regions.map(r=>`<tr><td>${esc(r.label)}</td><td>${r.samples.map(role=>`${esc(names[role])} ${r.points[role]} 点`).join(' / ')}</td><td>${r.review.map(esc).join('；') || '配对及能量参考已填写；仍需核验化学归属'}</td></tr>`).join('')}</tbody></table></div>${plan.missing_evidence.map(m=>`<p class="result-alert">${esc(m)}</p>`).join('')}`;
  if(p?.collected)$('#practice-scan').onchange=async event=>{
    const query=event.target.value, plot=$('#practice-plot'), info=$('#practice-info');
    plot.innerHTML='';info.textContent='';
    if(!query)return;
    const params=new URLSearchParams(query);
    try{
      const raw=await api(`/api/xps/studies/${study.id}/practice-spectrum?${query}`);
      if(query!==event.target.value)return;
      plot.innerHTML=spectrumSVG({x:raw.x,observed:raw.y},Math.max(300,plot.clientWidth),null,{height:240,breakGaps:true});
      info.textContent=JSON.stringify(p.observations[params.get('name')][params.get('role')],null,2);
    }catch(error){info.textContent=error.message;}
  };
};
window.workflowTable=workflow=>`<div class="table-wrap"><table><thead><tr><th>谱区</th><th>推荐状态</th><th>样品</th><th>峰组数</th><th>R²</th><th>RMSE</th></tr></thead><tbody>${(workflow.region_results || []).map(r=>Object.entries(r.samples).length?Object.entries(r.samples).map(([role,m])=>`<tr><td>${esc(r.region)}</td><td>${esc(decisions[r.decision?.status] || '有合格推荐')}</td><td>${esc(names[role])}</td><td>${m.groups}</td><td>${number(m.r2,5)}</td><td>${compact(m.rmse)}</td></tr>`).join(''):`<tr><td>${esc(r.region)}</td><td colspan="5">${esc(decisions[r.decision?.status] && r.decision.status!=='pending'?decisions[r.decision.status]:'无合格推荐')} · ${esc(r.reason || '请查看候选诊断')}</td></tr>`).join('')}</tbody></table></div><p class="muted">各谱区独立拟合。表内误差描述曲线匹配，化学解释需结合配套谱区和已确认依据。</p>`;
$('#compare-reference').onclick=async()=>{
  $('#comparison-error').textContent='';$('#comparison-result').innerHTML='';
  try{
    if(!activeRun)throw new Error('请先完成当前谱区分析');
    if(!currentCandidate()?.fits[selectedRole]?.plot)throw new Error('请先在候选列表选一条当前样品的拟合曲线。查看对照不会改变整组决策。');
    const file=$('#comparison-file').files[0];if(!file)throw new Error('请选择同一观测谱的参考拟合 CSV');
    const result=await api(`/api/xps/studies/${study.id}/comparisons`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({run_id:activeRun.id,candidate_id:currentCandidate().id,role:selectedRole,filename:file.name,content:await file.text(),axis_offset_eV:Number($('#comparison-offset').value)})});
    showComparison(result);await window.loadComparisons();
  }catch(error){$('#comparison-error').textContent=error.message;}
};
function showComparison(result){
  $('#comparison-result').innerHTML=`<p><strong>${esc(names[result.role])} · ${esc(result.region)}</strong> · 轮次 ${esc(result.run_id.slice(0,8))} · 候选 ${esc(result.candidate_id.slice(0,8))} · 当前候选${esc(result.candidate_eligibility)} · 匹配 ${result.matched_points}/${result.analysis_points} 个分析点</p><dl class="model-spec"><div><dt>自动拟合 RMSE</dt><dd>${compact(result.analysis_rmse)}</dd></div><div><dt>参考拟合 RMSE</dt><dd>${compact(result.reference_rmse)}</dd></div><div><dt>两条总拟合之间 RMSE</dt><dd>${compact(result.fit_difference_rmse)}</dd></div></dl><p>${esc(result.note)}</p><p><a href="/api/xps/studies/${encodeURIComponent(study.id)}/comparisons/${result.id}/export">导出本次对照记录</a></p>`;
}
window.loadComparisons=async()=>{
  const records=await api(`/api/xps/studies/${study.id}/comparisons`);
  $('#comparison-history').innerHTML=records.length?records.map((r,i)=>`<button type="button" data-comparison="${i}">${esc(r.region)} · ${esc(names[r.role])} · ${esc(r.filename)}</button>`).join(''):'<p>暂无对照记录。</p>';
  document.querySelectorAll('[data-comparison]').forEach(button=>button.onclick=()=>showComparison(records[Number(button.dataset.comparison)]));
};

async function runSurveyFit(){
  setBusy(true);
  status('DeepSeek 正在整理化学背景，本机将逐区搜索候选峰组…');
  try{
    const headers={};
    const key=$('#deepseek-key').value.trim();
    if(key)headers['X-Deepseek-Key']=key;
    study.survey_fit=await api(`/api/xps/studies/${study.id}/survey-fit`,{method:'POST',headers});
    renderSurveyFit();
    const results=study.survey_fit.results;
    status(`全谱探索完成 · ${results.filter(r=>r.best).length} / ${results.length} 个窗口有合格候选`);
  }catch(error){
    status(error.message,true);
    $('#research-assistant').open=true;
    $('.assistant-connection').open=true;
  }finally{setBusy(false);}
}

function surveyWindow(result,plan){
  const hint=plan.regions.find(h=>h.region===result.region);
  const {best,candidates,review}=result;
  const plot=(best || review)?.plot;
  const curves=plot?spectrumSVG(plot,760,null,{height:270})+residualSVG(plot,760):'';
  const rows=[...candidates].sort((a,b)=>a.aicc-b.aicc).map(c=>
    `<tr><td>${esc(c.centers.join(' / '))}</td><td>${esc(c.background)} · ${esc(c.shape)}</td>
    <td>${number(c.aicc)}</td><td>${esc(c.warnings.join('；') || c.status)}</td></tr>`).join('');
  return `<section><h3>${esc(sampleLabel(result.role))} · ${esc(catalogData.regions[result.region].label)} · ${result.points} 点</h3>
    <p>${esc(hint.rationale)}</p>
    <p class="muted">候选主峰 ${esc(hint.centers.join(' / '))} ± ${hint.center_tolerance} eV · FWHM ${number(result.fwhm_min ?? hint.fwhm_min)}–${hint.fwhm_max} eV${result.step_eV?' · 步长 '+number(result.step_eV,3)+' eV':''}</p>
    ${best?`<p><strong>合格候选中 AICc 最低</strong> · ${esc(best.background)} · ${esc(best.shape)} · AICc ${number(best.aicc)} · R² ${number(best.metrics.r2,4)}</p>
      ${curves}
      <p>${best.groups.map(g=>`主峰 ${number(g.center_eV)} eV，FWHM ${number(g.width)} eV，窗口面积占比 ${number(g.fraction_percent,1)}%`).join('；')}</p>`:
      `<p class="result-alert">${esc(result.reason)}</p>
       ${review?`<details><summary>仅供复核 · ${esc(review.warnings.join('；'))}</summary>${curves}</details>`:''}`}
    ${rows?`<details><summary>查看 ${candidates.length} 个候选及诊断</summary><div class="table-wrap"><table><thead><tr><th>初始峰位 / eV</th><th>背景与峰形</th><th>AICc</th><th>诊断</th></tr></thead><tbody>${rows}</tbody></table></div></details>`:''}</section>`;
}

function renderSurveyFit(){
  const report=study.survey_fit;
  $('#survey-results').innerHTML=report?`<h2>全谱探索分峰</h2>
    <p class="muted">${esc(report.model)} · ${esc(report.reasoning_effort)} · 保留原始采样，仅供探索。化学态和组分比例需用高分辨窄谱核实。</p>
    <p>${esc(report.plan.limitations)}</p>
    <details><summary>查看本次化学背景与结构化参数</summary><pre>${esc(JSON.stringify({context:report.context,plan:report.plan},null,2))}</pre></details>
    ${report.results.map(r=>surveyWindow(r,report.plan)).join('')}`:
    '<p>全谱探索会将研究背景和样品信息发送给 DeepSeek，使用原始采样点在本机分峰。</p>';
}
