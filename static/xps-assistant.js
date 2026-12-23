'use strict';
let expertRules=[], assistantRecords=[], shownAssistant=null;
const assistantPanel=$('#research-assistant');
$('#assistant-report-pane').prepend($('#assistant-ai-controls'));
const assistantShortcut=document.createElement('button');
assistantShortcut.type='button';assistantShortcut.textContent='研究助手';
$('.actions').prepend(assistantShortcut);
assistantShortcut.onclick=()=>{assistantPanel.open=true;assistantPanel.scrollIntoView({behavior:'smooth',block:'start'});};
function selectAssistantTab(name){
  for(const tab of document.querySelectorAll('[data-assistant-tab]'))tab.setAttribute('aria-pressed',String(tab.dataset.assistantTab===name));
  for(const key of ['context','rules','report'])$('#assistant-'+key+'-pane').hidden=key!==name;
}
for(const tab of document.querySelectorAll('[data-assistant-tab]'))tab.onclick=()=>selectAssistantTab(tab.dataset.assistantTab);
for(const pane of ['context','rules'])for(const label of [...$('#assistant-'+pane+'-pane').children].filter(el=>el.tagName==='LABEL')){
  const control=label.nextElementSibling;
  const field=document.createElement('div');field.className='assistant-field';
  if(control.tagName==='TEXTAREA' || control.id==='expert-rule-select')field.classList.add('wide');
  label.before(field);field.append(label,control);
}
function assistantMessage(text){$('#assistant-message').textContent=text;}
function syncBriefFields(){
  try{const value=JSON.parse($('#task-brief').value);$('#task-question-input').value=value.question || '';$('#task-scenario-input').value=value.scenario || '';$('#task-submission-input').value=(value.submission || []).join('\n');}catch(error){/* Leave fields intact while JSON is being edited. */}
}
$('#task-brief').addEventListener('input',syncBriefFields);
for(const [id,field] of [['task-question-input','question'],['task-scenario-input','scenario']])$('#'+id).addEventListener('input',()=>{
  try{const value=JSON.parse($('#task-brief').value);value[field]=$('#'+id).value;$('#task-brief').value=JSON.stringify(value,null,2);}catch(error){assistantMessage('请先修正完整任务 JSON 的格式，再编辑背景。');}
});
$('#task-submission-input').addEventListener('input',()=>{
  try{const value=JSON.parse($('#task-brief').value);value.submission=$('#task-submission-input').value.split('\n').map(s=>s.trim()).filter(Boolean);$('#task-brief').value=JSON.stringify(value,null,2);}catch(error){assistantMessage('请先修正完整任务 JSON 的格式，再编辑报告要求。');}
});
function showAssistant(record){
  selectAssistantTab('report');
  shownAssistant=record;
  $('#assistant-report').textContent=record.answer.report_markdown;
  $('#assistant-report-meta').textContent=`待专家复核 · ${record.model} · 推理 ${record.reasoning_effort} · ${record.region || '整组'} · ${new Date(record.at).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'})}。报告对应生成时的资料与轮次。`;
  $('#assistant-export').hidden=false;
  $('#assistant-export').href=`/api/xps/studies/${encodeURIComponent(record.study_id)}/assistant/${record.id}/export`;
  if(record.answer.constraints){
    $('#assistant-constraints').value=JSON.stringify(record.answer.constraints,null,2);
    $('#expert-rule-reason').value=record.answer.rationale || record.answer.summary;
    $('#expert-rule-source').value=`DeepSeek 建议 ${record.id}；待专家核对`;
    $('#expert-rule-select').value='';
    $('#expert-rule-title').value='';$('#expert-rule-scope').value='';
    if(record.region)$('#expert-rule-region').value=record.region;
  }
}
let literatureData;
function renderLiterature(){
  const key=$('#literature-region').value;
  const {rules,values,sources,usage}=literatureData;
  const link=id=>`<a target="_blank" rel="noopener" href="${esc(sources[id].url)}" title="${esc(sources[id].location)}">${esc(sources[id].title)}</a>`;
  const items=rules.filter(r=>r.regions.includes(key)||r.regions.includes('*'));
  const refs=values.filter(v=>v.region===key);
  $('#literature-content').innerHTML=`<p class="muted">${esc(usage)}</p>
    <strong>复核建议 · ${items.length} 条（含通用规则）</strong>
    ${items.map(r=>`<p><b>${esc(r.stage)} · ${esc(r.when)}</b><br>${esc(r.action)}<br>${r.sources.map(link).join(' · ')}</p>`).join('')}
    ${refs.length?'<strong>参考值 · '+refs.length+' 条</strong>':''}
    ${refs.map(v=>`<p>${esc(v.quantity)} · <b>${v.eV} eV</b> · ${esc(v.scope)}<br>${v.reference?'能量参考 '+esc(v.reference)+' · ':''}${link(v.source)}</p>`).join('')}`;
}
const searchResults=$('#search-results');
$('#literature-region').onchange=()=>{searchResults.replaceChildren();renderLiterature();};
$('#search-material').oninput=()=>searchResults.replaceChildren();
function showDiscovery(result,extract){
  const {sources,drafts,warnings,region}=result;
  const link=s=>`<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title)}</a>`;
  const labels={center:'初始主峰位',fwhm:'半高宽参考',split:'分裂间距参考',rule:'判断规则'};
  const reasons=d=>[d.action,d.value===null?'':labels[d.quantity]+' '+d.value+' eV',
    '能量参考 '+d.reference,'原文 “'+d.quote+'”'].filter(Boolean).join('\n');
  searchResults.innerHTML=`<p><b>${esc(result.query)}</b> · ${sources.length} 份资料
    ${extract?' · '+drafts.length+' 条候选':''}</p>
    ${warnings.map(w=>`<p>${esc(w)}</p>`).join('')}
    ${drafts.length?'<p>请核对归属和能量校准。只有主峰位会作为额外初值，其他参数仅供参考。填入草稿会替换下方未保存的编辑。</p>':''}
    ${drafts.map((d,i)=>`<article><b>${esc(d.title)}</b> · ${esc(d.applicability)}
      <p>${esc(reasons(d))}</p>${link(sources[d.source])}
      <button type="button" data-draft="${i}">填入规则草稿</button></article>`).join('')}
    ${sources.map(s=>`<details><summary>${esc(s.kind)} · ${esc(s.title)}</summary><p>${esc(s.text)}</p>${link(s)}</details>`).join('')}`;
  for(const button of searchResults.querySelectorAll('[data-draft]'))button.onclick=()=>{
    const d=drafts[button.dataset.draft],s=sources[d.source];
    $('#expert-rule-select').value='';
    $('#expert-rule-title').value=d.title;
    $('#expert-rule-region').value=region;
    $('#expert-rule-scope').value=d.applicability;
    $('#expert-rule-source').value=s.title+' '+s.url;
    $('#expert-rule-reason').value=reasons(d);
    $('#assistant-constraints').value=JSON.stringify(d.constraints,null,2);
    $('#expert-rule-title').focus();
    assistantMessage('草稿待核对，尚未保存或应用。');
  };
}
async function discoverLiterature(extract){
  const material=$('#search-material').value.trim(),region=$('#literature-region').value;
  if(!material){searchResults.textContent='请先输入材料或化学态。';return;}
  const headers={'Content-Type':'application/json'};
  const key=$('#deepseek-key').value.trim();
  if(extract && key)headers['X-Deepseek-Key']=key;
  const controls=['#search-papers','#extract-papers','#search-material','#literature-region'].map(id=>$(id));
  controls.forEach(el=>el.disabled=true);
  searchResults.textContent=extract?'正在检索并提取，可能需要几分钟…':'正在检索…';
  try{
    const result=await api('/api/xps/literature/search',{method:'POST',headers,body:JSON.stringify({material,region,extract})});
    if(region===$('#literature-region').value)showDiscovery(result,extract);
    else searchResults.replaceChildren();
  }catch(error){searchResults.textContent=error.message;}
  finally{controls.forEach(el=>el.disabled=false);}
}
$('#search-papers').onclick=()=>discoverLiterature(false);
$('#extract-papers').onclick=()=>discoverLiterature(true);
window.loadResearchAssistant=async()=>{
  const id=study.id;
  const [config,rules,records,library]=await Promise.all([api('/api/xps/assistant/status'),api('/api/xps/expert-rules'),api(`/api/xps/studies/${id}/assistant`),literatureData || api('/api/xps/literature')]);
  if(study.id!==id)return;
  $('#task-brief').value=JSON.stringify(study.task_brief || {task_id:study.case_id || study.id,measurement_type:'XPS',scenario:study.scenario || '',question:study.question || '',measurement_notes:study.notes || [],initial_files:{},on_demand:'',submission:[]},null,2);
  syncBriefFields();
  $('#deepseek-status').dataset.configured=String(config.configured);
  $('#deepseek-status').textContent=`${config.model} · ${config.reasoning_effort} · ${config.configured?'服务端密钥已配置':'输入密钥后可调用；未配置时仍可使用本地数值分峰'}`;
  expertRules=rules;assistantRecords=records;
  $('#expert-rule-region').innerHTML=Object.entries(catalogData.regions).map(([k,v])=>`<option value="${k}">${esc(v.label)}</option>`).join('');
  $('#expert-rule-region').value=regionKey || Object.keys(catalogData.regions)[0];
  literatureData=library;
  $('#literature-region').innerHTML=$('#expert-rule-region').innerHTML;
  $('#literature-region').value=$('#expert-rule-region').value;
  renderLiterature();
  $('#expert-rule-select').innerHTML='<option value="">新建规则</option>'+rules.map(r=>`<option value="${r.id}">${esc(r.title)} · ${esc(r.region)} · v${r.revision}</option>`).join('');
  $('#assistant-history').innerHTML='<option value="">请选择报告</option>'+records.map(r=>`<option value="${r.id}">${esc(r.region || '整组')} · ${esc(new Date(r.at).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'}))}</option>`).join('');
  shownAssistant=null;$('#assistant-report').textContent='';$('#assistant-report-meta').textContent='';$('#assistant-export').hidden=true;
  $('#assistant-constraints').value='{}';
  for(const field of ['title','scope','source','reason'])$('#expert-rule-'+field).value='';
  assistantMessage('');
};
$('#task-brief-file').onchange=async event=>{
  try{const file=event.target.files[0];if(file){$('#task-brief').value=JSON.stringify(JSON.parse(await file.text()),null,2);syncBriefFields();}}catch(error){assistantMessage('任务文件不是有效 JSON：'+error.message);}
};
$('#save-task-brief').onclick=async()=>{
  if(busy)return assistantMessage('请等待当前分析完成后更新任务。');
  try{const value=JSON.parse($('#task-brief').value);const result=await api(`/api/xps/studies/${study.id}/brief`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(value)});await openStudy(study.id,false);assistantMessage('任务已保存。'+result.note);}catch(error){assistantMessage(error.message);}
};
$('#expert-rule-select').onchange=()=>{
  const rule=expertRules.find(r=>r.id===$('#expert-rule-select').value);
  if(!rule){for(const field of ['title','scope','source','reason'])$('#expert-rule-'+field).value='';return;}
  for(const [field,key] of Object.entries({title:'title',region:'region',scope:'applicability',source:'source',reason:'rationale'}))$('#expert-rule-'+field).value=rule[key];
  $('#assistant-constraints').value=JSON.stringify(rule.constraints,null,2);
};
$('#capture-constraints').onclick=()=>{
  $('#assistant-constraints').value=JSON.stringify(constraintsFromForm(),null,2);$('#expert-rule-region').value=regionKey;
};
$('#save-expert-rule').onclick=async()=>{
  try{
    const id=$('#expert-rule-select').value || crypto.randomUUID();
    const rule={title:$('#expert-rule-title').value,region:$('#expert-rule-region').value,applicability:$('#expert-rule-scope').value,source:$('#expert-rule-source').value,rationale:$('#expert-rule-reason').value,constraints:JSON.parse($('#assistant-constraints').value)};
    const saved=await api('/api/xps/expert-rules/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(rule)});
    const index=expertRules.findIndex(r=>r.id===id);if(index>=0)expertRules[index]=saved;else expertRules.push(saved);
    $('#expert-rule-select').innerHTML='<option value="">新建规则</option>'+expertRules.map(r=>`<option value="${r.id}">${esc(r.title)} · ${esc(r.region)} · v${r.revision}</option>`).join('');$('#expert-rule-select').value=id;
    assistantMessage(`规则已保存为 v${saved.revision}；可继续填入专家表单。`);
  }catch(error){assistantMessage(error.message);}
};
$('#use-assistant-constraints').onclick=()=>{
  if(busy)return assistantMessage('请等待当前拟合完成。');
  try{
    if(!regionKey)throw new Error('请先上传窄谱。');
    if($('#expert-rule-region').value!==regionKey)throw new Error('规则谱区与当前谱区不一致，请切换谱区并核对适用范围。');
    const edits=JSON.parse($('#assistant-constraints').value);
    const rule=expertRules.find(r=>r.id===$('#expert-rule-select').value);
    fillConstraints({...constraintsFromForm(),...edits,note:rule?`专家规则 ${rule.id} v${rule.revision}；${rule.applicability}；来源：${rule.source}；依据：${rule.rationale}`:`AI/专家修改：${$('#assistant-instruction').value}；建议 ${shownAssistant?.id || '手动编辑'}；${$('#expert-rule-reason').value}`});
    $('#expert-options').open=true;$('#advanced').open=true;$('#hint-form').scrollIntoView({block:'center',behavior:'smooth'});
    assistantMessage('已填入参数；核对后点击“应用并重新拟合”。');
  }catch(error){assistantMessage(error.message);}
};
$('#assistant-history').onchange=()=>{const record=assistantRecords.find(r=>r.id===$('#assistant-history').value);if(record)showAssistant(record);};
async function askDeepSeek(whole, options={}){
  if(busy)return assistantMessage('请等待数值拟合完成后生成报告。');
  const id=study.id,key=regionKey,run=activeRun?.id;
  $('#ask-current').disabled=true;$('#ask-study').disabled=true;
  $('#export-md').disabled=true;
  assistantMessage('DeepSeek 正在以 max 推理分析实际数据与专家意见，可能需要数分钟…');
  try{
    const headers={'Content-Type':'application/json'};if($('#deepseek-key').value)headers['X-Deepseek-Key']=$('#deepseek-key').value.trim();
    const record=await api(`/api/xps/studies/${id}/assistant`,{method:'POST',headers,body:JSON.stringify({region:whole?null:key,run_id:whole?null:run,candidate_id:whole?null:activeRun?.result.decision && activeRun.result.decision.status!=='pending'?activeRun.result.analysis_id:currentCandidate()?.id,workflow_id:options.workflowId || (whole && study.workflows?.at(-1)?.proposals?study.workflows.at(-1).id:null),instruction:$('#assistant-instruction').value})});
    if(study.id!==id)return;
    assistantRecords.push(record);$('#assistant-history').add(new Option(`${record.region || '整组'} · ${new Date(record.at).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'})}`,record.id));$('#assistant-history').value=record.id;
    showAssistant(record);assistantMessage(record.answer.summary+' 建议与报告已保存，待专家复核。');
    if(options.download)location.href=$('#assistant-export').href;
  }catch(error){if(study.id===id)assistantMessage(error.message);}finally{$('#ask-current').disabled=false;$('#ask-study').disabled=false;$('#export-md').disabled=!activeRun;}
}
$('#ask-current').onclick=()=>askDeepSeek(false);
$('#ask-study').onclick=()=>askDeepSeek(true);
window.generateStudyReport=options=>{
  assistantPanel.open=true;selectAssistantTab('report');
  assistantPanel.scrollIntoView({behavior:'smooth',block:'start'});
  return askDeepSeek(Boolean(options?.workflowId),options);
};
$('#export-md').onclick=()=>window.generateStudyReport({download:true});
