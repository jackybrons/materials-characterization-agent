'use strict';
let bundleRows=[];
$('#open-bundle').onclick=()=>{if(!busy)$('#bundle-dialog').showModal();};
$('#close-bundle').onclick=()=>$('#bundle-dialog').close();
const roleOptions=()=>Object.entries(names).map(([k,v])=>`<option value="${k}">${esc(v)}</option>`).join('');
const regionOptions=()=>'<option value="">请选择谱区</option><option value="survey">全谱概览</option>'+Object.entries(catalogData?.regions || {}).map(([k,v])=>`<option value="${k}">${esc(v.label)}</option>`).join('');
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
      if(!/\.csv$/i.test(file.name))continue;
      const content=await file.text(),first=content.replace(/^\uFEFF/,'').trim().split(/\r?\n/)[0];
      if(/\/(evaluator|fits)\//i.test(path) || first.split(/[,\t]/).length!==2){skipped.push(file.name);continue;}
      const match=file.name.match(/^(.+)_(control|target|reference)\.csv$/i);
      bundleRows.push({filename:file.name,content,region:match?match[1].toLowerCase():'',role:match?match[2].toLowerCase():'control',acquisition:metadata[file.name] || {}});
    }
    if(!bundleRows.length)throw new Error('未找到两列原始数值谱。请选择 agent/data 或包含原始 CSV 的目录。');
    $('#bundle-mapping').innerHTML=`<p>找到 ${bundleRows.length} 条原始谱${skipped.length?`；跳过 ${skipped.length} 份参考拟合或非两列文件`:''}。请核对映射。</p><table><thead><tr><th>导入</th><th>文件</th><th>样品角色</th><th>谱区</th><th>通能 / eV</th></tr></thead><tbody>${bundleRows.map((r,i)=>`<tr data-bundle-row="${i}"><td><input type="checkbox" class="bundle-include" checked aria-label="导入 ${esc(r.filename)}"></td><td>${esc(r.filename)}</td><td><select class="bundle-role" aria-label="${esc(r.filename)} 样品角色">${roleOptions()}</select></td><td><select class="bundle-region" aria-label="${esc(r.filename)} 谱区">${regionOptions()}</select></td><td><input class="bundle-pass" type="number" min="0" step="any" aria-label="${esc(r.filename)} 通能" value="${r.acquisition.pass_energy_eV ?? ''}"></td></tr>`).join('')}</tbody></table>`;
    document.querySelectorAll('[data-bundle-row]').forEach(row=>{const r=bundleRows[Number(row.dataset.bundleRow)];row.querySelector('.bundle-role').value=r.role;row.querySelector('.bundle-region').value=r.region;});
    $('#bundle-samples').innerHTML=Object.entries(names).map(([role,label])=>`<fieldset><legend>${esc(label)}样品（仅填写已选文件涉及的角色）</legend><label for="bundle-${role}-name">样品名称</label><input id="bundle-${role}-name" value="${esc(labels[role] || '')}"><label for="bundle-${role}-composition">已知组成</label><input id="bundle-${role}-composition" placeholder="例如 SnO2；未知请明确填写未知"><label for="bundle-${role}-energy">能量参考依据（未知留空）</label><input id="bundle-${role}-energy"></fieldset>`).join('');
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
      if(!name || !composition)throw new Error(`请填写${names[role]}的名称和已知组成`);
      return {id:crypto.randomUUID(),role,name,composition,energy_reference:energy?{status:'known',value:energy}:{status:'unknown',value:null}};
    });
    const control=samples.find(s=>s.role==='control'),target=samples.find(s=>s.role==='target'),difference=$('#bundle-treatment').value.trim();
    const relationships=control && target && difference?[{control_id:control.id,target_id:target.id,treatment_difference:difference}]:[];
    const created=await api('/api/xps/bundles',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:$('#bundle-name').value,samples,relationships,spectra})});
    $('#bundle-dialog').close();await openStudy(created.id,false);if(created.region_count)await runWorkflow();
  }catch(error){$('#bundle-error').textContent=error.message;}finally{button.disabled=false;}
};
window.loadAnalysisPlan=async()=>{
  const plan=await api(`/api/xps/studies/${study.id}/plan`);
  $('#plan-count').textContent=`${plan.survey_roles.length} 全谱 · ${plan.regions.length} 窄谱区`;
  $('#plan-content').innerHTML=`<p>${esc(plan.note)}</p><div class="table-wrap"><table><thead><tr><th>谱区</th><th>样品与点数</th><th>分析前待核对</th></tr></thead><tbody>${plan.regions.map(r=>`<tr><td>${esc(r.label)}</td><td>${r.samples.map(role=>`${esc(names[role])} ${r.points[role]} 点`).join(' / ')}</td><td>${r.review.map(esc).join('；') || '配对及能量参考已填写；仍需核验化学归属'}</td></tr>`).join('')}</tbody></table></div>${plan.missing_evidence.map(m=>`<p class="result-alert">${esc(m)}</p>`).join('')}`;
};
window.workflowTable=workflow=>`<div class="table-wrap"><table><thead><tr><th>谱区</th><th>推荐状态</th><th>样品</th><th>峰组数</th><th>R²</th><th>RMSE</th></tr></thead><tbody>${(workflow.region_results || []).map(r=>Object.entries(r.samples).length?Object.entries(r.samples).map(([role,m])=>`<tr><td>${esc(r.region)}</td><td>有合格推荐</td><td>${esc(names[role])}</td><td>${m.groups}</td><td>${number(m.r2,5)}</td><td>${compact(m.rmse)}</td></tr>`).join(''):`<tr><td>${esc(r.region)}</td><td colspan="5">无合格推荐：${esc(r.reason || '请查看候选诊断')}</td></tr>`).join('')}</tbody></table></div><p class="muted">各谱区独立拟合。表内误差描述曲线匹配，化学解释需结合配套谱区和已确认依据。</p>`;
$('#compare-reference').onclick=async()=>{
  $('#comparison-error').textContent='';$('#comparison-result').innerHTML='';
  try{
    if(!activeRun || !currentCandidate())throw new Error('请先完成当前谱区分析');
    const file=$('#comparison-file').files[0];if(!file)throw new Error('请选择同一观测谱的参考拟合 CSV');
    const result=await api(`/api/xps/studies/${study.id}/comparisons`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({run_id:activeRun.id,candidate_id:currentCandidate().id,role:selectedRole,filename:file.name,content:await file.text(),axis_offset_eV:Number($('#comparison-offset').value)})});
    showComparison(result);await window.loadComparisons();
  }catch(error){$('#comparison-error').textContent=error.message;}
};
function showComparison(result){
  $('#comparison-result').innerHTML=`<p><strong>${esc(names[result.role])} · ${esc(result.region)}</strong> · 轮次 ${esc(result.run_id.slice(0,8))} · 候选 ${esc(result.candidate_id.slice(0,8))} · 当前候选${esc(result.candidate_eligibility)} · 匹配 ${result.matched_points}/${result.analysis_points} 个分析点</p><dl class="model-spec"><div><dt>自动拟合 RMSE</dt><dd>${compact(result.analysis_rmse)}</dd></div><div><dt>参考拟合 RMSE</dt><dd>${compact(result.reference_rmse)}</dd></div><div><dt>两条总拟合之间 RMSE</dt><dd>${compact(result.fit_difference_rmse)}</dd></div></dl><p>${esc(result.note)}</p><p><a href="/api/xps/studies/${encodeURIComponent(study.id)}/comparisons/${result.id}/export">导出本次对照记录</a></p>`;
}
$('#accept-next-panel').onclick=async()=>{
  if(!extractedStudyId)return;
  const button=$('#accept-next-panel');button.disabled=true;
  try{
    await api(`/api/xps/digitizations/${extractedStudyId.digitizationId}/confirm`,{method:'POST'});
    study=await api(`/api/xps/studies/${extractedStudyId.studyId}`);$('#append-current').checked=true;$('#import-options').open=true;
    invalidateImagePreview();imagePoints=[];pixelFields.forEach(id=>$('#'+id).value='');drawImageCalibration();
    $('#calibration-status').textContent='已保存。请选择下一个谱区／样品角色，重新标定三点及坐标轴。';
    $('#import-error').textContent='';await loadLibrary();
  }catch(error){$('#import-error').textContent=error.message;}finally{button.disabled=false;}
};
window.loadComparisons=async()=>{
  const records=await api(`/api/xps/studies/${study.id}/comparisons`);
  $('#comparison-history').innerHTML=records.length?records.map((r,i)=>`<button type="button" data-comparison="${i}">${esc(r.region)} · ${esc(names[r.role])} · ${esc(r.filename)}</button>`).join(''):'<p>暂无对照记录。</p>';
  document.querySelectorAll('[data-comparison]').forEach(button=>button.onclick=()=>showComparison(records[Number(button.dataset.comparison)]));
};
$('#detect-panels').onclick=async()=>{
  const button=$('#detect-panels');button.disabled=true;$('#import-error').textContent='';
  try{
    const file=$('#image-file').files[0];if(!file || !sourceImage)throw new Error('请先选择并载入谱图图片');
    const payload=new FormData();payload.set('file',file);
    const result=await api('/api/xps/image-panels',{method:'POST',body:payload});
    $('#panel-proposals').innerHTML=`<p class="muted">${esc(result.note)} 找到 ${result.panels.length} 个框${result.panels.length?'':'，请使用手动标定'}。</p>`+result.panels.map((p,i)=>`<button type="button" data-panel="${i}">子图 ${i+1}</button>`).join('');
    document.querySelectorAll('[data-panel]').forEach(b=>b.onclick=()=>{
      const p=result.panels[Number(b.dataset.panel)];imagePoints=[[p.left,p.bottom],[p.right,p.top]];
      pixelFields.forEach(id=>$('#'+id).value='');
      [p.left,p.bottom,p.right,p.top].forEach((value,i)=>$('#'+pixelFields[i]).value=value);
      invalidateImagePreview();drawImageCalibration();
    });
  }catch(error){$('#import-error').textContent=error.message;}finally{button.disabled=false;}
};
$('#image-file').addEventListener('change',()=>$('#panel-proposals').innerHTML='');
