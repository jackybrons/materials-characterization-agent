'use strict';
const $ = selector => document.querySelector(selector);
const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
let candidatesExpanded=false, candidateRunId=null;
let runningSearch=null;
let study = null, activeRun = null, regionKey = '', selectedRole = 'control', modelIndex = 0, refs = [], catalogData = null, busy = false;
const colors = ['#699cb8','#bc9863','#879c76','#b77965'];
const names = {control:'对照',target:'处理',reference:'参考样'};
function sampleLabel(role){return (study.labels[role] || names[role] || role).replace(/（历史[^）]*）/g,'').trim();}
const shortTitles = {'wzr-1-sno2-interface':'SnO₂ / 修饰 SnO₂','wzr-1-buried-pvk':'PVK / Buried PVK','si-oxidation-01':'Si · 表面氧化','cu-oxidation-04':'Cu · 关键谱区完整','cu-evidence-limited-10':'Cu · 缺少关键谱区','fe-oxidation-05':'Fe · 氧化物环境','ni-hydroxylation-06':'Ni · 羟基化环境','s-chemical-state-overlap-01':'S · 完全重叠模型'};
function status(text, error=false) { $('#status').textContent=text; $('#status').classList.toggle('error',error); }
async function api(url, options={}) {
  const response=await fetch(url,options);
  const data=await response.json();
  if(!response.ok) throw new Error(Array.isArray(data.detail)?data.detail.map(d=>d.msg).join('；'):data.detail || '请求失败');
  return data;
}
function setBusy(value) { busy=value; document.body.classList.toggle('busy',value); $('#auto-fit').disabled=value; $('#automate').disabled=value; $('#apply-hints').disabled=value; }
function currentRegion() { return study.regions.find(r=>r.key===regionKey); }
function currentCandidate() { return activeRun?.result.candidates[modelIndex]; }
function number(value, decimals=2) { return Number.isFinite(value)?value.toFixed(decimals):'—'; }
function compact(value) { if(!Number.isFinite(value))return '—'; return Math.abs(value)>=100000 ? (value/1000).toFixed(0)+'k' : Math.abs(value)>=1000 ? (value/1000).toFixed(1)+'k' : value.toFixed(Math.abs(value)<10?1:0); }
function curvePath(x, y, px, py, breakGaps=false) {
  const steps=x.slice(1).map((v,i)=>Math.abs(v-x[i])).sort((a,b)=>a-b), step=steps[Math.floor(steps.length/2)] || Infinity;
  return x.map((v,i)=>(i && !(breakGaps && Math.abs(v-x[i-1])>3*step)?'L':'M')+px(v).toFixed(2)+','+py(y[i]).toFixed(2)).join(' ');
}
function spectrumSVG(plot, width, overlay=null, options={}) {
  const height=options.height || (width>500?330:280), left=58,right=18,top=18,bottom=42;
  const x=plot.x,y=plot.observed, ymin=Math.min(0,...y),ymax=Math.max(...y,...(plot.fit || []),...(overlay?.fit || []))*1.07;
  const xmin=Math.min(...x),xmax=Math.max(...x),px=v=>left+(xmax-v)/(xmax-xmin)*(width-left-right),py=v=>top+(ymax-v)/Math.max(ymax-ymin,1e-12)*(height-top-bottom);
  let svg=`<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(options.label || '原始XPS光谱与候选分峰，结合能从左至右递减')}">`;
  for(let i=0;i<=4;i++){const v=ymin+(ymax-ymin)*i/4;svg+=`<line x1="${left}" x2="${width-right}" y1="${py(v)}" y2="${py(v)}" stroke="#edf0eb"/><text x="${left-8}" y="${py(v)+4}" text-anchor="end" font-size="10" fill="#637168">${compact(v)}</text>`;}
  for(let i=0;i<=4;i++){const v=xmin+(xmax-xmin)*i/4;svg+=`<text x="${px(v)}" y="${height-20}" text-anchor="middle" font-size="10" fill="#637168">${v.toFixed(1)}</text>`;}
  const path=values=>curvePath(x,values,px,py,options.breakGaps);
  if(plot.components) plot.components.forEach((component,i)=>{
    const values=component.map((v,j)=>v+plot.background[j]);
    const area=path(values)+[...plot.background].reverse().map((v,j)=>`L${px(x[x.length-1-j]).toFixed(2)},${py(v).toFixed(2)}`).join(' ')+'Z';
    svg+=`<path d="${area}" fill="${colors[i%colors.length]}" fill-opacity=".13"/><path d="${path(values)}" fill="none" stroke="${colors[i%colors.length]}" stroke-width="1.2"/>`;
  });
  svg+=`<path d="${path(y)}" fill="none" stroke="#52675c" stroke-width="1.2" opacity=".8"/>`;
  if(plot.fit) svg+=`<path d="${path(plot.fit)}" fill="none" stroke="#176454" stroke-width="1.8"/>`;
  if(plot.background) svg+=`<path d="${path(plot.background)}" fill="none" stroke="#b39a77" stroke-width="1.3" stroke-dasharray="4 4"/>`;
  if(overlay){const delta=options.overlayAligned?0:activeRun?.request.constraints.energy_shifts?.[selectedRole] || 0;svg+=`<path d="${curvePath(overlay.x.map(v=>v+delta),overlay.fit,px,py)}" fill="none" stroke="#ad624a" stroke-width="1.5" stroke-dasharray="5 3"/>`;}
  svg+=`<text x="${width/2}" y="${height-2}" text-anchor="middle" font-size="11" fill="#637168">结合能 / eV</text><text transform="translate(12 ${height/2}) rotate(-90)" text-anchor="middle" font-size="10" fill="#637168">导出强度</text></svg>`;
  return svg;
}
function residualSVG(plot,width){
  const height=110,left=58,right=18,top=12,bottom=24,x=plot.x,r=plot.residual;
  const max=Math.max(...r.map(Math.abs),1e-12)*1.1,xmin=Math.min(...x),xmax=Math.max(...x),px=v=>left+(xmax-v)/(xmax-xmin)*(width-left-right),py=v=>top+(max-v)/(2*max)*(height-top-bottom);
  return `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="原始谱减拟合曲线的残差"><line x1="${left}" x2="${width-right}" y1="${py(0)}" y2="${py(0)}" stroke="#bac8bc" stroke-dasharray="3 3"/><text x="${left-8}" y="${py(0)+4}" text-anchor="end" font-size="10" fill="#637168">0</text><text x="${left-8}" y="${py(max)+5}" text-anchor="end" font-size="10" fill="#637168">${compact(max)}</text><path d="${curvePath(x,r,px,py)}" fill="none" stroke="#637e70" stroke-width="1.1"/></svg>`;
}
function resetHints() { $('#hint-form').reset(); $('#hint-error').textContent=''; }
function statePriors(){
  const roles={'处理':'target','对照':'control','参考':'reference','参考样':'reference'};
  return $('#state-priors').value.split(/\n/).filter(line=>line.trim()).map(line=>{
    const parts=line.split(/[,，]/).map(v=>v.trim());
    const [name,center,who]=parts;
    if(parts.length>3 || !name || !center || !Number.isFinite(Number(center)) || (who && !roles[who] && !Object.hasOwn(names,who)))
      throw new Error('请逐行填写环境名称、数值峰位，可选样品角色，用逗号分隔。');
    return {name,center_eV:Number(center),role:roles[who] || who || null};
  });
}
function restoreModel(){
  const result=activeRun?.result;
  const whole=associatedDecision();
  if(whole){
    modelIndex=result.candidates.findIndex(c=>c.id===whole.part?.candidate_id);
    return;
  }
  const id=result?.analysis_id || result?.review_ids?.[0];
  modelIndex=['signal_only','deferred'].includes(result?.decision?.status)?-1:
    Math.max(0,result?.candidates.findIndex(c=>c.id===id) ?? 0);
}
const decisions={pending:'待专家选择',accepted:'专家已采纳',signal_only:'仅整体信号',deferred:'暂缓判断'};
function constraintsFromForm() {
  const values={state_priors:statePriors(),background:$('#background').value,shape:$('#shape').value,model:$('#model').value,
    component_count:$('#component-count').value?Number($('#component-count').value):null,
    initial_centers:$('#initial-centers').value.trim().split(/[,，;；\s]+/).filter(Boolean).map(Number),
    centers:$('#centers').value.trim()?$('#centers').value.trim().split(/[,，;；\s]+/).map(Number):[],
    fwhm_min:Number($('#fwhm-min').value),fwhm_max:Number($('#fwhm-max').value),
    reference_width_min:Number($('#reference-width-min').value),reference_width_max:Number($('#reference-width-max').value),
    center_tolerance:Number($('#center-tolerance').value),component_counts:{},centers_by_role:{},
    energy_shifts:{control:Number($('#shift-control').value),target:Number($('#shift-target').value),reference:Number($('#shift-reference').value)},
    note:$('#hint-note').value.trim()};
  for(const [role,id] of [['control','control-count'],['target','target-count']])if($('#'+id).value)values.component_counts[role]=Number($('#'+id).value);
  for(const role of ['control','target','reference'])if($('#centers-'+role).value.trim())values.centers_by_role[role]=$('#centers-'+role).value.trim().split(/[,，;；\s]+/).map(Number);
  for(const name of ['window-min','window-max'])values[name.replace('-','_')]=$('#'+name).value?Number($('#'+name).value):null;
  return values;
}
function fillConstraints(c={}) {
  resetHints();
  for(const [key,id] of Object.entries({background:'background',shape:'shape',model:'model',component_count:'component-count',fwhm_min:'fwhm-min',fwhm_max:'fwhm-max',reference_width_min:'reference-width-min',reference_width_max:'reference-width-max',center_tolerance:'center-tolerance',window_min:'window-min',window_max:'window-max',note:'hint-note'}))if(c[key]!==undefined && c[key]!==null)$('#'+id).value=c[key];
  $('#state-priors').value=(c.state_priors || []).map(p=>[p.name,p.center_eV,names[p.role]].filter(v=>v!==undefined).join(', ')).join('\n');
  $('#centers').value=(c.centers || []).join(', ');
  $('#initial-centers').value=(c.initial_centers || []).join(', ');
  for(const role of ['control','target','reference'])$('#centers-'+role).value=(c.centers_by_role?.[role] || []).join(', ');
  for(const role of ['control','target','reference'])$('#shift-'+role).value=c.energy_shifts?.[role] || 0;
  for(const role of ['control','target'])$('#'+role+'-count').value=c.component_counts?.[role] || '';
}
async function loadLibrary(){
  if(!catalogData)catalogData=await api('/api/xps/catalog');
  $('#experimental-count').textContent=catalogData.cases.filter(c=>c.source_kind==='experimental').length+' 组';
  const examples=[...catalogData.cases,...catalogData.practice];
  $('#simulated-count').textContent=examples.filter(c=>c.source_kind==='simulated').length;
  for(const type of ['experimental','simulated'])$('#'+type+'-list').innerHTML=examples.filter(c=>c.source_kind===type).map(c=>`<button class="case-item" data-case="${esc(c.id)}" aria-current="${study?.case_id===c.id}">${esc(shortTitles[c.id] || c.title)}</button>`).join('');
  const uploaded=(await api('/api/xps/studies')).filter(s=>!s.case_id);
  $('#uploaded-section').hidden=!uploaded.length;
  $('#uploaded-list').innerHTML=uploaded.map(s=>`<button class="case-item" data-study="${esc(s.id)}" aria-current="${study?.id===s.id}">${esc(s.title)}<span>${s.run_count}次分析</span></button>`).join('');
  document.querySelectorAll('[data-case]').forEach(b=>b.onclick=()=>openCase(b.dataset.case));
  document.querySelectorAll('[data-study]').forEach(b=>b.onclick=()=>openStudy(b.dataset.study));
  const importRegion=$('#import-region').value;
  $('#import-region').innerHTML=Object.entries(catalogData.regions).map(([key,value])=>`<option value="${key}">${esc(value.label)}</option>`).join('');
  if(catalogData.regions[importRegion])$('#import-region').value=importRegion;
}
async function openCase(id){
  if(busy)return;
  try{status('正在读取原始谱与采集信息…');const opened=await api('/api/xps/studies',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({case_id:id})});await openStudy(opened.id);}
  catch(error){status(error.message,true);}
}
async function openStudy(id,automatic=true){
  if(busy)return;
  status('正在载入研究记录与原始谱…');
  try{
    if(study?.id!==id){
      $('#flow-hints').checked=false;$('#flow-llm').checked=false;$('#analysis-goal').value='auto';
      $('#test-answers').open=false;$('#reference-panel').open=false;
    }
    study=await api('/api/xps/studies/'+id);regionKey=study.id.includes('sno2-interface')?'o1s':study.primary_region;
    $('#study').hidden=false;$('#study-title').textContent=shortTitles[study.case_id] || study.title;$('#study-title').title=study.title;
    $('#source-kind').textContent=study.source_kind==='experimental'?'真实实验':study.source_kind==='simulated'?'模拟与方法验证':study.source_kind==='digitized' || study.regions.some(r=>Object.values(r.spectra).some(s=>s.source_type==='digitized'))?'含图片数字化':'我的原始光谱';
    $('#study-question').textContent=study.question;$('#study-scenario').textContent=study.scenario;
    $('#study-notes').innerHTML=[...study.notes,study.source_note].map(n=>`<li>${esc(n)}</li>`).join('');
    await loadLibrary();
    for(const selector of ['#narrow-workspace','#region-tabs','.workspace-grid'])$(selector).hidden=!study.regions.length;
    $('#survey-results').hidden=!!study.regions.length;
    $('#flow-controls').hidden=!study.charbench && !study.regions.length;
    $('#flow-hints').disabled=!study.regions.length;
    $('#automate').textContent=study.charbench && !study.charbench.collected?'按计划取谱并分析 ↗':study.regions.length?'分析全部谱区 ↗':'全谱探索分峰 ↗';
    if(!study.regions.length){
      activeRun=null;renderOverview();renderSurvey();renderWorkflow();renderSurveyFit();
      for(const id of ['export-md','export-json','export-csv'])$('#'+id).disabled=true;
      status(study.charbench?'已载入两张全谱，请查看整组分析计划，可直接取谱并分析。':study.survey_fit?'已恢复全谱探索结果':'全谱已导入，可用研究助手中的连接设置配置密钥。');
    }
    else await switchRegion(regionKey);
    if(window.loadAnalysisPlan)await window.loadAnalysisPlan();
    if(window.loadComparisons)await window.loadComparisons();
    if(window.loadResearchAssistant)await window.loadResearchAssistant();
    history.replaceState(null,'','/xps?study='+encodeURIComponent(id));
    if(automatic && study.regions.length && !study.workflows?.at(-1)?.proposals && !activeRun && study.digitization?.confirmation_status!=='awaiting_confirmation')await runFit(true);
  }catch(error){status(error.message,true);}
}
function runUsesCurrentSpectra(run,key){
  const snapshot=run.input_snapshot;
  if(!snapshot)return true;
  const old=snapshot.region || (snapshot.study || snapshot).regions?.find(r=>r.key===key);
  const current=study.regions.find(r=>r.key===key);
  if(!old)return true;
  return Object.keys(current.spectra).length===Object.keys(old.spectra).length && Object.entries(current.spectra).every(([role,s])=>old.spectra[role] && (s.id || s.file)===(old.spectra[role].id || old.spectra[role].file));
}
async function switchRegion(key){
  if(busy)return;
  regionKey=key;modelIndex=0;
  const w=study.workflows?.at(-1);
  activeRun=[...study.runs].reverse().find(r=>r.request.region===key && runUsesCurrentSpectra(r,key) &&
    (!w?.proposals || w.run_ids.includes(r.id) || r.at>w.at)) || null;
  if(!study.curves[key][selectedRole])selectedRole=Object.keys(study.curves[key])[0];
  restoreModel();fillConstraints(activeRun?.request.constraints);
  $('#evidence-regions').innerHTML=Object.entries(catalogData.regions).filter(([k])=>k!==key).map(([k,v])=>`<option value="${k}">${esc(v.label)}</option>`).join('');
  $('#region-tabs').innerHTML=study.regions.map(r=>`<button aria-selected="${r.key===key}" data-region="${esc(r.key)}">${esc(r.label)}</button>`).join('');
  document.querySelectorAll('[data-region]').forEach(b=>b.onclick=async()=>{await switchRegion(b.dataset.region);if(!activeRun && !study.workflows?.at(-1)?.proposals)await runFit(true);});
  refs=[];$('#show-reference').checked=false;
  $('#reference-count').textContent='展开查看';
  if($('#test-answers').open || $('#reference-panel').open)await loadReferences();
  render();status(activeRun?'已恢复该谱区的分析记录':'原始谱已载入，可自动分峰或先填写专家提示。');
}
async function runFit(automatic=false){
  if(busy || !study)return;
  setBusy(true);$('#hint-error').textContent='';
  status(automatic?'正在自动比较背景、峰形与组分数…':'正在根据专家约束重新拟合…');
  try{
    if(automatic)resetHints();
    const run=await submitRound(regionKey,constraintsFromForm(),!automatic?activeRun:null);
    study.runs.push(run);activeRun=run;restoreModel();render();
    await reviseWorkflow(run);
    status(`分析已保存 · ${run.result.evaluated_models} 个方案`);
  }catch(error){$('#hint-error').textContent=error.message;status(error.message,true);}
  finally{setBusy(false);}
}
function render(){renderOverview();renderRoles();renderPlot();renderCandidates();renderInterpretation();renderHistory();renderWorkflow();for(const id of ['export-md','export-json'])$('#'+id).disabled=!activeRun;
  if(associatedDecision() && !currentCandidate())$('#export-md').disabled=true;renderSurvey();}
function renderOverview(){
  const purposes={'wzr-1-sno2-interface':'比较普通 SnO₂ 与修饰 SnO₂，检查处理后哪些表面信号发生变化。','wzr-1-buried-pvk':'比较 PVK 对照与 Buried PVK，检查两份样品的表面信号有何不同。'};
  $('#task-purpose').textContent=purposes[study.case_id] || study.question || '对输入光谱提出分峰方案，并根据实验依据核对结果。';
  const roles=[...new Set([...Object.keys(study.survey_curves),...study.regions.flatMap(r=>Object.keys(r.spectra))])];
  $('#sample-overview').innerHTML=roles.map(role=>{
    const regions=study.regions.filter(r=>r.spectra[role]);
    return `<div class="sample-card"><span class="sample-index">${role==='control'?'A':role==='target'?'B':'R'}</span><div><span class="sample-role">${esc(names[role])}</span><strong title="${esc(study.labels[role])}">${esc(sampleLabel(role))}</strong></div><span class="sample-count">${study.survey_curves?.[role]?'全谱 · ':''}${regions.length} 窄谱</span></div>`;
  }).join('');
  $('#data-source-note').textContent=study.source_kind==='simulated'?'模拟任务：已知设定作为标准答案，分峰完成后在“答案对比”中显示评价。':study.source_kind==='experimental'?'实验数据：对应的人工分峰作为测试答案，可在“答案对比”中切换版本、核对参数和误差。':'导入数据：系统根据原始光谱拟合，可在拟合完成后上传人工答案进行比较。';
}
function chosenPlan(w){
  return w?.proposals?.find(p=>p.id===w.decision?.proposal_id);
}
function associatedDecision(){
  const w=study.workflows?.at(-1);
  if(!w?.proposals || w.decision.status==='pending' || !activeRun || !w.run_ids.includes(activeRun.id))return null;
  const plan=chosenPlan(w);
  return {decision:w.decision,part:plan?.regions[regionKey],joint:plan?.focus===regionKey && plan.joint};
}
function traceView(steps){
  return `<details><summary>实际执行路径 · ${steps.length} 步</summary><ol>${steps.map(s=>`<li><b>${s.node} → ${s.next || '结束'} · ${esc(s.region)} ${esc(s.title)}</b> · ${esc(s.detail)}</li>`).join('')}</ol></details>`;
}
function planView(plan,selected){
  const rows=Object.values(plan.regions).map(part=>{
    const values=Object.entries(part.values).map(([r,v])=>{
      const measured=Array.isArray(v)?v.map(g=>number(g.center_eV)+' eV / '+number(g.fraction)+'%').join('、'):number(v)+' '+part.unit;
      return esc(sampleLabel(r)+' '+measured);
    });
    return `<tr><td>${esc(part.label)}</td><td>${esc(part.calibration.method)}<br>${esc(part.background)} · ${esc(part.shape)}</td><td>${esc(part.method)}<br>${values.join('<br>')}</td><td>${esc(part.basis)}<br>${esc(part.hypotheses.join(' / '))}</td></tr>`;
  });
  return `<details class="plan-detail" ${selected?'open':''}><summary>${selected?'已选 · ':''}${esc(plan.id+'　'+plan.title)}</summary>
    <p>${esc(plan.conclusion)}</p>
    ${plan.joint?'<p>下表列出各窗口的辅助观测。联合检验和变化范围见表下方。</p>':''}
    <div class="table-wrap"><table><thead><tr><th>谱区</th><th>能量轴与模型</th><th>定量结果</th><th>依据及候选解释</th></tr></thead><tbody>${rows.join('')}</tbody></table></div>
    <ul>${plan.checks.map(c=>'<li>'+esc(c)+'</li>').join('')}</ul>
    <details><summary>证据缺口 · ${plan.gaps.length}</summary><ul>${plan.gaps.map(c=>'<li>'+esc(c)+'</li>').join('')}</ul></details>
    <details><summary>窗口、参数与敏感范围</summary><pre>${esc(JSON.stringify({joint:plan.joint,regions:plan.regions,atomic_percent:plan.atomic_percent},null,2))}</pre></details></details>`;
}
function renderWorkflow(){
  const w=study.workflows?.at(-1);
  $('#workflow-panel').hidden=!w;
  if(!w)return;
  const base=`/api/xps/studies/${study.id}/workflows/${w.id}`;
  const chosen=chosenPlan(w);
  const plans=w.proposals?`<p>${esc(w.prior_reason)}</p>
    ${w.advice?.reason?'<p>模型建议 · '+esc(w.advice.reason)+'</p>':''}
    <p><b>${esc(decisions[w.decision.status])} ${esc(chosen?.id)}</b>　${esc(w.decision.basis)}</p>
    ${w.proposals.map(p=>planView(p,p===chosen)).join('')}
    <form id="plan-form" class="flow-line">
      <select id="plan-choice" aria-label="整组分析方案" required><option value="">选择整组方案</option>${w.proposals.map(p=>`<option value="${esc(p.id)}">${esc(p.id+' · '+p.title)}</option>`).join('')}<option value="defer">暂缓结论</option></select>
      <input id="plan-basis" aria-label="整组选择依据" placeholder="记录采纳或暂缓的依据" required><button>保存整组决策</button>
    </form>${traceView(w.steps)}`:'';
  $('#workflow-summary').innerHTML=`<p>拟合 ${w.run_ids.length} 个谱区 · 失败 ${w.failures.length} 个 · 复核 ${w.review_items.length} 项</p>${plans}
    <details><summary>各谱区数值诊断与核验记录</summary>${window.workflowTable?window.workflowTable(w):''}<ul>${w.review_items.map(i=>`<li>${esc(i.region)} · ${esc(i.message)}</li>`).join('')}</ul></details>
    <p class="workflow-exports"><button type="button" id="export-workflow-report">生成并导出整组报告</button><a href="${base}/export?format=json">导出整组数据</a></p>`;
  $('#export-workflow-report').onclick=()=>window.generateStudyReport({workflowId:w.id,download:true});
  if(!w.proposals)return;
  $('#plan-form').onsubmit=async e=>{
    e.preventDefault();
    if(busy)return;
    const id=$('#plan-choice').value,basis=$('#plan-basis').value.trim();
    if(!basis)return status('请填写选择依据。',true);
    setBusy(true);
    try{
      const revision=await api(base+'/decision',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({proposal_id:id==='defer'?null:id,basis})});
      study.workflows.push(revision);
      restoreModel();
      if(study.regions.length)render();else renderWorkflow();
      status('整组决策已保存，原始搜索记录保留。');
    }catch(error){status(error.message,true);}finally{setBusy(false);}
  };
}
async function runWorkflow(){
  if(busy || !study)return;
  if(!study.regions.length && !study.charbench)return runSurveyFit();
  setBusy(true);
  const id=study.id;
  try{
    const use_llm=$('#flow-llm').checked;
    const headers={'Content-Type':'application/json'};
    if(use_llm && $('#deepseek-key').value.trim())headers['X-Deepseek-Key']=$('#deepseek-key').value.trim();
    $('#test-answers').open=false;
    $('#reference-panel').open=false;
    const constraints=$('#flow-hints').checked && currentRegion()?{[regionKey]:constraintsFromForm()}:{};
    status('正在启动九步分析…');
    const task=await api(`/api/xps/studies/${id}/search`,{method:'POST',headers,body:JSON.stringify({goal:$('#analysis-goal').value,use_llm,constraints})});
    runningSearch=task.id;
    $('#cancel-round').hidden=false;
    for(;;){
      const job=await api('/api/xps/search/'+task.id);
      if(job.status==='completed')break;
      if(job.status==='cancelled')return status('已停止整组分析。');
      if(job.status!=='running' && job.status!=='queued')throw new Error(job.error || '整组分析中断，请核查测量输入。');
      status(job.status==='queued'?'整组分析排队中…':`第 ${job.node}/9 节点 · ${job.title} ${job.region || ''} · 已执行 ${job.steps} 步`);
      await new Promise(resolve=>setTimeout(resolve,400));
    }
    setBusy(false);
    await openStudy(id,false);
    const w=study.workflows.at(-1);
    $('#workflow-panel').open=true;
    status(`自动流程结束 · ${w.proposals.length} 套整组方案 · ${w.failures.length} 个谱区失败。请查看执行路径并复核。`);
  }catch(error){status(error.message,true);}
  finally{runningSearch=null;$('#cancel-round').hidden=true;setBusy(false);}
}
function renderRoles(){
  $('#role-tabs').innerHTML=Object.keys(study.curves[regionKey]).map(role=>`<button data-role="${role}" aria-pressed="${role===selectedRole}">${esc(sampleLabel(role))}</button>`).join('');
  document.querySelectorAll('[data-role]').forEach(b=>b.onclick=()=>{selectedRole=b.dataset.role;renderRoles();renderPlot();renderInterpretation();renderSurvey();});
}
function renderPlot(){
  if(!study.regions.length)return;
  if(!study)return;
  const comparisonKey=`${study.id}:${regionKey}:${selectedRole}:${activeRun?.id}:${modelIndex}`;
  if($('#comparison-result').dataset.selection!==comparisonKey){$('#comparison-result').innerHTML='';$('#comparison-result').dataset.selection=comparisonKey;}
  const desc=currentRegion(),candidate=currentCandidate(),fit=candidate?.fits[selectedRole],raw=study.curves[regionKey][selectedRole];
  const plot=fit?.plot || {x:raw.x,observed:raw.y};
  const acceptable=candidate?.eligibility==='eligible';
  $('#plot-context').innerHTML=`<span class="plot-state ${fit && !acceptable?'review':''}">${fit?(acceptable?'候选拟合':'待复核'):'原始谱'}</span><span>${esc(names[selectedRole])} · ${esc(desc.label)}</span>`;
  const metadata=desc.spectra[selectedRole].acquisition || {};
  $('#acquisition').textContent=`${desc.label} · ${raw.x.length}个点 · 步长${number(metadata.energy_step_eV ?? (raw.x[1]-raw.x[0]),3)} eV · 通能${metadata.pass_energy_eV ?? '未记录'}${metadata.pass_energy_eV?' eV':''} · ${study.source_kind==='digitized'?'图片数字化强度':'导出强度'}`;
  $('#spectrum-heading').textContent=desc.label+' · 分峰曲线';
  const width=Math.max(260,$('#spectrum-plot').clientWidth-24),ref=refs.find(r=>r.fit_id===$('#reference-select').value);
  $('#history-legend').hidden=!($('#show-reference').checked && ref?.role===selectedRole);
  $('#spectrum-plot').innerHTML=spectrumSVG(plot,width,$('#show-reference').checked && ref?.role===selectedRole?ref:null);
  $('#residual-plot').innerHTML=fit?.plot?residualSVG(plot,width):'<p class="empty-chart">分峰后显示残差</p>';
  $('#fit-metrics').innerHTML=fit?`<span title="${esc(candidate.id)}">方案 <strong>${modelIndex+1}</strong></span><span>R² <strong>${number(fit.metrics.r2,5)}</strong></span><span>RMSE <strong>${compact(fit.metrics.rmse)}</strong></span><span>背景 <strong>${esc(candidate.background)}</strong></span>`:'<span>当前为原始导出曲线</span>';
  $('#width-title').textContent=activeRun?.result.reference_model?'参考宽度倍率':'FWHM / eV';
  const blocked=activeRun?.result.blocked_roles?.includes(selectedRole);
  $('#component-summary').textContent=blocked?'该样品信号弱，暂停分峰。请核查原谱、测点和覆盖层。':fit?`${sampleLabel(selectedRole)} · ${desc.label} · 方案 ${modelIndex+1} · ${fit.groups.length} 个峰组${activeRun?.result.reference_model?' · 宽度列为参考包络倍率，分支峰位见末列':''}。`:'尚未运行分峰。';
  $('#component-rows').innerHTML=fit?fit.groups.map((g,i)=>`<tr><td><span style="color:${colors[i%colors.length]}">●</span> ${esc(g.label)}</td><td>${number(g.center_eV,3)}</td><td>${number(g.width,3)}</td><td>${g.fraction_percent===null?'不可辨识':number(g.fraction_percent,2)}</td><td>${(g.branches || []).map(b=>number(b.center_eV,3)+' / '+number(b.fwhm_eV,3)).join('<br>') || '—'}</td></tr>`).join(''):'<tr><td colspan="5">自动分峰后显示组分参数</td></tr>';
  $('#group-legend').innerHTML=fit?fit.groups.map((g,i)=>`<span style="--line:${colors[i%colors.length]}">${esc(g.label)}</span>`).join(''):'';
  $('#export-csv').disabled=!fit?.plot;
  if(window.renderAnswerEvaluation)window.renderAnswerEvaluation();
}
function renderCandidates(){
  const result=activeRun?.result,toggle=$('#toggle-candidates');
  const decision=result?.decision, current=currentCandidate();
  if(candidateRunId!==activeRun?.id){
    candidatesExpanded=false;candidateRunId=activeRun?.id;
    $('#decision-form').reset();delete $('#decision-mode').dataset.model;$('#decision-message').textContent='';
    $('#search-path').innerHTML=result?.path?(result.execution_path?traceView(result.execution_path):'')+`<details><summary>查看筛选过程 · ${result.model_space.pruning?.prior ?? 0} 个先验组合 → ${result.shortlist.length} 个候选</summary><ol>${result.path.map(s=>`<li><strong>${esc(s.title)}</strong> · ${esc(s.detail)}</li>`).join('')}</ol></details>`:'';
  }
  $('#decision-form').hidden=!activeRun?.input_snapshot?.study;
  $('#decision-mode').options[0].disabled=current?.eligibility!=='eligible';
  $('#decision-mode').options[1].disabled=!result || !Object.keys(result.quality || {}).some(r=>!result.blocked_roles?.includes(r));
  if($('#decision-mode').dataset.model!==current?.id || !current){
    $('#decision-mode').dataset.model=current?.id || '';
    $('#decision-mode').value=current?.eligibility==='eligible'?'accepted':decision?.status==='signal_only'?'signal_only':'deferred';
  }
  $('#decision-mode').options[0].textContent=current?`采纳方案 ${modelIndex+1}`:'没有可采纳的方案';
  $('#decision-record').textContent=[decisions[decision?.status] || '待专家选择',decision?.basis].filter(Boolean).join(' · ');
  if(!result){$('#model-count').textContent='';$('#candidate-list').innerHTML='<p class="panel-note">分析后显示方案。</p>';toggle.hidden=true;return;}
  const ids=result.shortlist?.length?result.shortlist:result.review_ids?.length?result.review_ids:[result.recommended_id,...(result.alternative_ids || [])];
  const important=new Set(ids.map(id=>result.candidates.findIndex(c=>c.id===id)).filter(i=>i>=0));
  if(current)important.add(modelIndex);
  if(result.decision?.candidate_id)important.add(result.candidates.findIndex(c=>c.id===result.decision.candidate_id));
  const shown=result.candidates.map((c,i)=>({c,i})).filter(({i})=>candidatesExpanded || important.has(i));
  $('#model-count').textContent=`计算 ${result.evaluated_models} · 入围 ${result.shortlist?.length ?? important.size}`;
  $('#candidate-list').innerHTML=(!result.recommended_id?`<p class="panel-note">${esc(result.no_recommendation_reason)}。下列计算记录仅供诊断。</p>`:'')+shown.map(({c,i})=>{
    const badge=decision?.candidate_id===c.id?'已采纳':c.id===result.recommended_id?'数值首选':c.eligibility==='eligible'?'可选':c.eligibility==='review_required'?'待复核':'未通过';
    return `<button class="model-choice ${i===modelIndex?'selected':''}" data-model="${i}" aria-pressed="${i===modelIndex}" title="${esc(c.id)}"><strong>方案 ${i+1}<small>${badge}</small></strong><span>${esc(c.background)} · ${esc(c.shape)}<small>${Object.entries(c.component_counts).map(([r,n])=>`${names[r] || r} ${c.fits[r].groups.length}峰组 ${esc(c.fits[r].hypotheses?.join(' + '))}`).join(' / ')}</small></span><span>ΔAICc ${number(c.delta_aicc,1)}</span></button>`;
  }).join('');
  toggle.hidden=result.candidates.length<=important.size;
  toggle.textContent=candidatesExpanded?'收起方案':`查看全部 ${result.candidates.length} 个方案`;
  toggle.setAttribute('aria-expanded',String(candidatesExpanded));
  document.querySelectorAll('[data-model]').forEach(b=>b.onclick=()=>{modelIndex=Number(b.dataset.model);renderCandidates();renderPlot();renderInterpretation();});
}
$('#toggle-candidates').onclick=()=>{candidatesExpanded=!candidatesExpanded;renderCandidates();};
function renderInterpretation(){
  const area=$('#interpretation');
  if(!activeRun){
    const w=study.workflows?.at(-1);
    area.textContent=w?.proposals?.some(p=>p.regions[regionKey])?'本次整组分析保留整体信号，详见上方方案。':'选择光谱后开始分析。';
    return;
  }
  const result=activeRun.result,candidate=currentCandidate();
  if(!candidate){
    const choice=associatedDecision();
    if(choice){
      if(choice.joint){area.textContent=choice.joint.conclusion;return;}
      area.textContent=choice.part?'整组方案采用'+choice.part.method+'，请查看上方整组方案。':'整组暂缓判断 · '+choice.decision.basis;
      return;
    }
    const m=result.quality?.[selectedRole],d=result.decision;
    area.textContent=d?.status==='signal_only' && m && !result.blocked_roles?.includes(selectedRole)?
      `仅整体信号 · 原始窗口 ${m.window_eV.map(v=>number(v)).join('–')} eV，表观峰顶 ${number(m.maximum_eV)} eV，净积分 ${compact(m.net_area)} 强度·eV。`:
      d?.status==='deferred'?'暂缓判断 · '+d.basis:result.no_recommendation_reason || '未通过筛查，核查原始测点。';
    return;
  }
  const recommended=candidate.id===result.recommended_id;
  const label=associatedDecision()?.part?.candidate_id===candidate.id?'整组已采纳':result.decision?.candidate_id===candidate.id?'专家已采纳':recommended?'数值首选':candidate.eligibility==='eligible'?'可选方案':candidate.eligibility==='failed'?'拟合失败':'需要复核';
  let html=`<div class="result-heading"><span class="result-badge ${candidate.eligibility==='eligible'?'':'review'}">${label}</span><span>方案 ${modelIndex+1}</span></div>`;
  html+=`<p class="result-lead">${candidate.fits[selectedRole]?.groups.length || 0} 个峰组 · ${esc(names[selectedRole])}</p><p class="result-caption">${result.decision?.status && result.decision.status!=='pending'?esc(decisions[result.decision.status]+' · '+result.decision.basis):!result.recommended_id?'已显示当前候选数值结果；自动检查未全部通过，需复核。':recommended?'按本轮 AICc 排序，等待专家复核。':'当前为替代拟合方案。'}</p>`;
  html+=`<dl class="model-spec"><div><dt>背景</dt><dd>${esc(candidate.background)}</dd></div><div><dt>峰形</dt><dd>${esc(candidate.shape)}</dd></div>${Object.entries(candidate.component_counts).map(([r,n])=>`<div><dt>${esc(names[r] || r)}</dt><dd>${n} 峰组</dd></div>`).join('')}</dl>`;
  const check=result.oxygen_checks?.[selectedRole];
  if(check){
    const hypothesis=result.warnings.find(w=>w.startsWith('O 1s 三组分候选'));
    html+=`<div class="comparison">双组分 / 三组分局部 RMSE<strong>${number(check.local_rmse[0],1)} / ${number(check.local_rmse[1],1)}</strong><span>${check.window_eV.map(v=>number(v,2)).join('–')} eV · ${esc(check.background)} / ${esc(check.shape)}</span></div>`;
    if(hypothesis)html+=`<p class="result-caption">${esc(hypothesis)}</p>`;
  }
  if(result.identifiable===false)html+='<p class="result-alert">组分不可辨识</p>';
  const claims=(result.claims || []).filter(c=>c.candidate_ids?.includes(candidate.id));
  const supported=claims.filter(c=>c.status==='supported');
  html+=supported.length?supported.slice(0,2).map(c=>`<p class="result-claim">${esc(c.statement)}</p>`).join(''):'<p class="result-caption"><span class="small-dot"></span>化学归属待核验</p>';
  if(result.companion_checks?.some(c=>c.missing_roles.includes(selectedRole)))html+=`<p class="result-alert">${esc(result.path.find(s=>s.title==='选谱与补测').detail)}</p>`;
  if(candidate.id===(result.analysis_id ?? result.recommended_id) && result.comparisons?.length)html+=result.comparisons.map(c=>`<div class="comparison">${esc(c.label)}<strong>${number(c.control_percent,1)}% → ${number(c.target_percent,1)}%</strong><span>差值 ${number(c.delta_percentage_points,1)} 个百分点</span></div>`).join('');
  const warnings=[...new Set([...(result.warnings || []),...Object.entries(candidate.fits).flatMap(([r,f])=>(f.warnings || []).map(w=>`${names[r] || r}：${w}`))])];
  const stats=result.quality?.[selectedRole];
  if(stats && (result.decision?.status==='signal_only' || result.blocked_roles?.includes(selectedRole)))
    html+=`<p>原始窗 ${stats.window_eV.map(v=>number(v)).join('–')} eV · 表观峰顶 ${number(stats.maximum_eV)} eV · 净积分 ${compact(stats.net_area)} 强度·eV</p>`;
  if(result.path)html+=result.path.filter(s=>['定量边界','返回核查','结论复核'].includes(s.title)).map(s=>`<p class="result-caption">${esc(s.detail)}</p>`).join('');
  html+=`<div class="next-step"><button type="button" id="result-next">查看候选与决策 <span aria-hidden="true">↗</span></button></div>`;
  html+=`<details class="result-details"><summary>诊断与依据 <span>${warnings.length} 项</span></summary>`;
  html+=`<p>${candidate.eligibility!=='eligible'?'当前方案未通过全部检查，不能作为最终化学结论。':'拟合检查通过，化学归属仍需实验依据。'}</p>`;
  html+=`<p>本方案模型：${esc(candidate.background)} / ${esc(candidate.shape)}。R² 与 RMSE 描述曲线误差，不表示化学归属正确率。</p>`;
  if(result.no_recommendation_reason)html+=`<p>${esc(result.no_recommendation_reason)}</p>`;
  if(result.comparison_limitation)html+=`<p>配对解释限制：${esc(result.comparison_limitation)}</p>`;
  html+=warnings.map(w=>`<p>${esc(w)}</p>`).join('');
  html+=claims.map(c=>`<p>${esc(c.statement)}${c.evidence_ids?.length?' · 证据 '+c.evidence_ids.map(esc).join('、'):''}</p>`).join('');
  if(result.reference_source)html+=`<p>${esc(result.reference_source)}</p>`;
  html+=(result.recommendations || []).map(r=>`<p>${esc(r)}</p>`).join('');
  if(result.search)html+=`<p>完成 ${result.search.computed}/${result.search.total} 个候选；单谱求解 ${result.search.single_spectrum_fits} 次。</p>`;
  if(activeRun.feedback)html+=`<p>本轮依据：${esc(activeRun.feedback.basis)}</p>`;
  if(study.source_kind==='simulated')html+='<p>模拟任务用于开发回归。</p>';
  html+='</details>';area.innerHTML=html;
  $('#result-next').onclick=()=>{const target=$('#candidates');target.scrollIntoView({block:'center',behavior:'smooth'});};
}
async function loadReferences(){
  const id=study.id,key=regionKey;
  const data=await api(`/api/xps/studies/${id}/references?region=${encodeURIComponent(key)}`);
  if(study.id!==id || regionKey!==key)return;
  refs=data.references;
  renderReferences();
}
$('#reference-panel').ontoggle=async event=>{
  if(event.target.open){
    try{await loadReferences();}catch(error){status(error.message,true);}
  }
};
function renderReferences(){
  $('#reference-count').textContent=refs.length?`${refs.length} 个版本`:'暂无参考';
  $('#reference-select').innerHTML=refs.length?refs.map(r=>`<option value="${esc(r.fit_id)}">${names[r.role]} · ${esc(r.fit_id)} · ${r.fitted_points}拟合点</option>`).join(''):'<option value="">本谱区没有历史分峰</option>';
  $('#show-reference').checked=false;referenceChanged(false);
  $('#show-reference').disabled=!refs.length;$('#reference-controls').hidden=!refs.length;
  $('#reference-availability').textContent=refs.length?'人工分峰作为本次测试的参考答案；数值对比见上方“答案对比”。':study.source_kind==='simulated'?'模拟答案在分峰完成后显示于“答案对比”。':'本谱区暂无人工答案。';
  const others=study.regions.filter(r=>r.key!==regionKey && study.historical_fits.some(f=>f.region===r.label));
  $('#reference-other-regions').innerHTML=!refs.length && others.length?`<p>可对比谱区：</p>${others.map(r=>`<button type="button" data-reference-region="${esc(r.key)}">查看 ${esc(r.label)}</button>`).join('')}`:'';
  document.querySelectorAll('[data-reference-region]').forEach(b=>b.onclick=async()=>{if(busy)return;await switchRegion(b.dataset.referenceRegion);$('#reference-panel').open=true;});
}
function referenceChanged(selectRole=true){
  const ref=refs.find(r=>r.fit_id===$('#reference-select').value);
  $('#reference-note').textContent=ref?ref.notes+' '+ref.alignment_note:'';
  if(ref && selectRole && study.curves[regionKey][ref.role]){selectedRole=ref.role;renderRoles();}
  renderPlot();
  if(activeRun)renderInterpretation();
}
function renderHistory(){
  const runs=study.runs.filter(r=>r.request.region===regionKey);$('#history-count').textContent=`本谱区${runs.length}次`;
  $('#history-list').innerHTML=runs.length?[...runs].reverse().map((r,i)=>`<button class="history-row ${r.id===activeRun?.id?'selected':''}" data-run="${r.id}"><span><strong>第${runs.length-i}次 · ${esc(r.result.region_label)}</strong><small>${esc(r.result.decision?.basis || r.request.constraints.note || '自动分析')}</small></span><span>${new Date(r.at).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'})}</span></button>`).join(''):'<p class="muted">每次拟合均保存参数、提示依据和候选曲线。</p>';
  document.querySelectorAll('[data-run]').forEach(b=>b.onclick=()=>{activeRun=study.runs.find(r=>r.id===b.dataset.run);restoreModel();fillConstraints(activeRun.request.constraints);render();status('正在查看已保存的分析结果；修改提示后可再次拟合。');});
}
function renderSurvey(){
  const curves=study.survey_curves;$('#survey-section').hidden=!Object.keys(curves).length;
  if(!Object.keys(curves).length)return;
  const curve=curves[selectedRole] || Object.values(curves)[0],width=Math.max(260,$('#survey-plot').clientWidth || 700);
  const surveyRole=curves[selectedRole]?selectedRole:Object.keys(curves)[0];
  $('#survey-sample').textContent='全谱样品：'+(study.labels[surveyRole] || names[surveyRole]);
  $('#survey-plot').innerHTML=spectrumSVG({x:curve.x,observed:curve.y},width,null,{height:230,breakGaps:true,label:'全谱原始数据；缺失能区保留空白'});
}
$('#auto-fit').onclick=()=>runFit(true);
$('#open-guide').onclick=()=>$('#guide-dialog').showModal();
for(const id of ['close-guide','guide-done'])$('#'+id).onclick=()=>$('#guide-dialog').close();
$('#automate').onclick=runWorkflow;
$('#hint-form').onsubmit=event=>{event.preventDefault();runFit(false);};
$('#reset-hints').onclick=()=>{resetHints();status('提示已重置；当前图仍为已保存结果，应用后重新拟合。');};
$('#reference-select').onchange=()=>referenceChanged();$('#show-reference').onchange=()=>referenceChanged();
$('#survey-section').ontoggle=()=>{if($('#survey-section').open)renderSurvey();};
$('#open-import').onclick=()=>$('#import-dialog').showModal();
$('#import-target').onchange=()=>{if($('#import-target').files.length)$('#import-options').open=true;};
$('#import-role').onchange=()=>{if($('#import-role').value==='target')$('#import-options').open=true;};$('#close-import').onclick=()=>$('#import-dialog').close();
$('#import-form').onsubmit=async event=>{
  event.preventDefault();
  const button=event.submitter;button.disabled=true;$('#import-error').textContent='';
  try{const payload=new FormData(event.target);for(const key of ['pass_energy_control','pass_energy_target','target'])if(!payload.get(key) || (payload.get(key) instanceof File && !payload.get(key).name))payload.delete(key);
    const created=await prepareImportStudy(Boolean(payload.get('target')));
    for(const [field,role] of [['control',$('#import-role').value],['target','target']]){const file=payload.get(field);if(!(file instanceof File) || !file.name)continue;const sample=created.samples.find(s=>s.role===role);const pass=payload.get(role==='target'?'pass_energy_target':'pass_energy_control');await api(`/api/xps/studies/${created.id}/spectra`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sample_id:sample.id,region:payload.get('region'),content:await file.text(),filename:file.name,acquisition:{pass_energy_eV:pass?Number(pass):null}})});}$('#import-dialog').close();event.target.reset();await openStudy(created.id);
  }catch(error){$('#import-error').textContent=error.message;}finally{button.disabled=false;}
};
for(const format of ['json','csv'])$('#export-'+format).onclick=()=>{if(activeRun){const base=activeRun.input_snapshot?.study?`/api/xps/rounds/${activeRun.id}/export`:`/api/xps/studies/${study.id}/export`;location.href=`${base}?format=${format}&run_id=${activeRun.id}&candidate_id=${currentCandidate()?.id || ''}&role=${selectedRole}`;}};
window.addEventListener('resize',()=>{if(study){renderPlot();if($('#survey-section').open)renderSurvey();}});
let runningRoundId=null;
async function submitRound(region,constraints,parent=null,feedback=null){
  const parentIsRound=parent?.input_snapshot?.study;
  const url=parentIsRound?`/api/xps/rounds/${parent.id}/feedback`:`/api/xps/studies/${study.id}/rounds`;
  const search={strategy:$('#search-strategy').value,single_fit_budget:$('#fit-budget').value?Number($('#fit-budget').value):null};
  const payload=feedback || (parentIsRound?{confirmed:true,basis:constraints.note || '用户在结构化表单中确认参数',constraints,search}:{region,constraints,search});
  let round=await api(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  runningRoundId=round.id;$('#cancel-round').hidden=false;
  try{
    while(['queued','running'].includes(round.status)){
      await new Promise(resolve=>setTimeout(resolve,500));
      round=await api(`/api/xps/rounds/${round.id}`);
      status(`分析${round.status==='queued'?'排队中':'进行中'} · 完成 ${round.progress.completed_single_models} 个单谱模型 · 复用 ${round.progress.cache_hits} 个`);
    }
    if(!round.result)throw new Error(round.error || '分析未完成');
    return {id:round.id,at:round.created_at,request:round.request,result:round.result,input_snapshot:round.input_snapshot,parent_id:round.parent_id,feedback:round.feedback};
  }finally{runningRoundId=null;$('#cancel-round').hidden=true;}
}
$('#cancel-round').onclick=async()=>{if(runningSearch){await api('/api/xps/search/'+runningSearch+'/cancel',{method:'POST'});status('正在停止整组分析…');return;}if(runningRoundId){await api(`/api/xps/rounds/${runningRoundId}/cancel`,{method:'POST'});status('已请求停止；整组流程不会继续启动后续谱区。');}};
async function reviseWorkflow(run){
  const workflow=study.workflows?.at(-1);
  if(workflow?.proposals || !workflow?.run_ids.includes(run.parent_id))return;
  const run_ids=workflow.run_ids.map(id=>id===run.parent_id?run.id:id);
  const data=await api(`/api/xps/studies/${study.id}/workflows`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({run_ids})});
  study.workflows.push(data.workflow);renderWorkflow();
}
async function saveReview(feedback){
  const parent=activeRun;
  setBusy(true);
  try{
    activeRun=await submitRound(regionKey,null,parent,{confirmed:true,...feedback});
    study.runs.push(activeRun);restoreModel();render();
    await reviseWorkflow(activeRun);
    status('复核意见已保存为新轮次，沿用原始拟合。');
  }finally{setBusy(false);}
}
$('#decision-form').onsubmit=async event=>{
  event.preventDefault();if(busy)return;
  const mode=$('#decision-mode').value;
  try{
    await saveReview({basis:$('#decision-basis').value,decision:{status:mode,candidate_id:mode==='accepted'?currentCandidate().id:null}});
    $('#decision-message').textContent='已保存，原轮次保留在分析历史中。';
  }catch(error){$('#decision-message').textContent=error.message;status(error.message,true);}
};
$('#evidence-form').onsubmit=async event=>{
  event.preventDefault();if(busy || !activeRun?.input_snapshot?.study)return status('请先完成一次当前谱区分析',true);
  const sample=activeRun.input_snapshot.study.samples.find(s=>s.role===selectedRole),candidate=currentCandidate();
  if(!sample || !candidate?.fits[selectedRole])return status('请选择有效样品和候选',true);
  if(candidate.id!==(activeRun.result.analysis_id ?? activeRun.result.recommended_id) || ['deferred','signal_only'].includes(activeRun.result.decision?.status))return status('请先采纳当前候选，再补充归属证据。',true);
  const group=Number($('#evidence-group').value)-1;
  if(group>=candidate.fits[selectedRole].groups.length)return status('所填组分序号不存在',true);
  try{
    await saveReview({basis:$('#evidence-scope').value,evidence:[{id:crypto.randomUUID(),kind:'assignment',source:$('#evidence-source').value,statement:$('#evidence-statement').value,applicability:$('#evidence-scope').value,sample_id:sample.id,region:regionKey,group_index:group,candidate_ids:[candidate.id],required_regions:Array.from($('#evidence-regions').selectedOptions,o=>o.value),confirmed:true}]});
  }catch(error){status(error.message,true);}
};
async function prepareImportStudy(paired=false){
  const role=$('#import-role').value,energy=$('#sample-energy-reference').value.trim();
  const sample={id:crypto.randomUUID(),role,name:$('#sample-name').value.trim(),composition:$('#sample-composition').value.trim(),energy_reference:energy?{status:'known',value:energy}:{status:'unknown',value:null}};
  if(!sample.name || !sample.composition)throw new Error('请填写样品名称和已知组成');
  let samples=[sample],relationships=[];
  if($('#append-current').checked){
    if(!study)throw new Error('请先打开任务');
    const existing=await api(`/api/xps/studies/${study.id}`);
    samples=(existing.samples || []).filter(s=>s.role!==role);samples.push({...sample,id:existing.samples?.find(s=>s.role===role)?.id || sample.id});
    relationships=existing.relationships || [];
  }
  if(paired){
    if(role!=='control')throw new Error('上传两条配对数值谱时，请将第一条设为样品 / 对照');
    if(!$('#target-name').value.trim() || !$('#target-composition').value.trim())throw new Error('请填写配对处理样品名称和已知组成');
    samples=samples.filter(s=>s.role!=='target');samples.push({id:crypto.randomUUID(),role:'target',name:$('#target-name').value.trim(),composition:$('#target-composition').value.trim()});
  }
  const control=samples.find(s=>s.role==='control'),target=samples.find(s=>s.role==='target');
  if(control && target){
    const difference=$('#treatment-difference').value.trim();
    if(!difference && !relationships.length)throw new Error('请填写对照与处理样品的处理差异');
    if(difference)relationships=[{control_id:control.id,target_id:target.id,treatment_difference:difference}];
  }
  const append=$('#append-current').checked;
  return api(append?`/api/xps/studies/${study.id}/context`:'/api/xps/studies',{method:append?'PUT':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:$('#import-name').value.trim(),samples,relationships})});
}
(async()=>{try{await loadLibrary();const id=new URLSearchParams(location.search).get('study');if(id)await openStudy(id);else await openCase('wzr-1-sno2-interface');}catch(error){status(error.message,true);}})();
