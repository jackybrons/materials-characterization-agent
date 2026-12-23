'use strict';

function answerTable(title, rows) {
  return `<h4>${title}</h4><div class="table-wrap"><table><thead><tr><th>组分</th><th>曲线峰顶 / eV</th><th>曲线 FWHM / eV</th><th>窗口面积 / %</th></tr></thead><tbody>${rows.map(r=>`<tr><td>${esc(r.label)}</td><td>${number(r.peak_eV,3)}</td><td>${number(r.fwhm_eV,3)}</td><td>${number(r.fraction_percent,2)}</td></tr>`).join('')}</tbody></table></div>`;
}

window.renderAnswerEvaluation=async()=>{
  if(!$('#test-answers').open)return;
  const area=$('#answer-result'), select=$('#answer-reference'), candidate=currentCandidate();
  const available=refs.filter(r=>r.role===selectedRole);
  const optionsKey=JSON.stringify([study?.id,regionKey,selectedRole,available.map(r=>r.fit_id)]);
  if(select.dataset.options!==optionsKey){
    select.dataset.options=optionsKey;
    select.innerHTML=available.map(r=>`<option value="${esc(r.fit_id)}">${esc(r.fit_id)} · ${r.fitted_points} 个拟合点</option>`).join('');
  }
  select.hidden=!available.length;
  document.querySelector('label[for="answer-reference"]').hidden=!available.length;
  const key=JSON.stringify([study?.id,regionKey,selectedRole,activeRun?.id,candidate?.id,select.value]);
  if(area.dataset.selection===key)return;
  area.dataset.selection=key;
  if(!activeRun || !candidate?.fits[selectedRole]?.plot){area.innerHTML='<p class="muted">请先运行分峰。</p>';return;}
  area.innerHTML='<p class="muted">正在读取对应答案…</p>';
  const params=new URLSearchParams({run_id:activeRun.id,candidate_id:candidate.id,role:selectedRole});
  if(select.value)params.set('reference_id',select.value);
  try{
    const result=await api(`/api/xps/studies/${study.id}/answer-evaluation?${params}`);
    if(area.dataset.selection!==key)return;
    if(result.status==='unavailable'){area.innerHTML=`<p class="muted">${esc(result.message)}</p>`;return;}
    let html=`<p class="answer-source">${result.answer_type==='manual'?'实验人工答案':'模拟标准答案'} · ${esc(result.source)}</p>`;
    if(result.answer_type==='practice'){
      const t=result.target;
      area.innerHTML=html+`<p>${esc(result.message)}</p><details><summary>查看题级参考结论及判断逻辑</summary>
        <p>${esc(t.metric)} · ${esc(t.outcome)} · ${esc(t.basis)}</p>
        ${t.delta==null?'<p>无可直接比较的差值</p>':`<p>对照 ${number(t.control,3)} → 处理 ${number(t.target,3)}，差值 ${number(t.delta,3)} ${esc(t.unit)}</p>`}
        <div style="white-space:pre-wrap;overflow-wrap:anywhere">${esc(result.rationale)}</div></details>`;
      return;
    }
    if(result.answer_type==='simulated'){
      const same=result.expected_identifiable===result.system_identifiable;
      html+=`<p class="answer-verdict">可辨识性判断：${same?'与答案一致':'与答案不一致'}</p><p>答案：${result.expected_identifiable?'可区分组分':'组分不可区分'} · 系统：${result.system_identifiable===true?'可区分组分':result.system_identifiable===false?'组分不可区分':'未作判断'}</p>`;
      if(result.fraction_rows.length)html+=`<div class="table-wrap"><table><thead><tr><th>组分</th><th>系统 / %</th><th>答案 / %</th><th>差值 / 百分点</th></tr></thead><tbody>${result.fraction_rows.map(r=>`<tr><td>${esc(r.label)}</td><td>${number(r.system_percent,2)}</td><td>${number(r.expected_percent,2)}</td><td>${number(r.error_pp,2)}</td></tr>`).join('')}</tbody></table></div>`;
      else html+='<p>该任务的答案要求报告不可辨识，不按强行分出的组分比例评分。</p>';
    }else if(result.status==='compared'){
      html+=`<p class="answer-verdict">峰组数量${result.count_matches?'一致':'不一致'}：系统 ${result.system_count} / 人工 ${result.answer_count}</p><p class="muted">共同评价点：${result.matched_points} / 当前 ${result.analysis_points} 个点</p>`;
      html+=`<div class="answer-metrics"><div><span>系统拟合 RMSE</span><strong>${compact(result.system_rmse)}</strong></div><div><span>人工答案 RMSE</span><strong>${compact(result.answer_rmse)}</strong></div><div><span>系统与答案曲线 RMSE</span><strong>${compact(result.curve_rmse)}</strong></div></div>`;
      const width=Math.max(260,area.clientWidth-8);
      html+=`<div class="answer-plot">${spectrumSVG(result.curves,width,{x:result.curves.x,fit:result.curves.answer},{height:240,overlayAligned:true,label:'系统总拟合与人工答案在共同采样点的比较'})}</div><div class="plot-legend"><span style="--line:#52675c">原始谱</span><span style="--line:#176454">系统总拟合</span><span style="--line:#ad624a">人工答案（虚线）</span></div>`;
      html+=answerTable('系统曲线参数 · 共同窗口',result.system_components);
      html+=answerTable('人工答案参数 · 共同窗口',result.answer_components);
      if(result.matches.length)html+=`<h4>逐峰差异 · 系统减答案</h4><div class="table-wrap"><table><thead><tr><th>匹配组分</th><th>峰顶差 / eV</th><th>宽度差 / eV</th><th>面积差 / 百分点</th></tr></thead><tbody>${result.matches.map(r=>`<tr><td>${esc(r.system_label)} ↔ ${esc(r.answer_label)}</td><td>${number(r.peak_error_eV,3)}</td><td>${number(r.fwhm_error_eV,3)}</td><td>${number(r.fraction_error_pp,2)}</td></tr>`).join('')}</tbody></table></div>`;
    }else{
      html+=answerTable('人工答案参数',result.answer_components);
    }
    html+=`<p class="answer-note">${esc(result.message)} 曲线 FWHM 的“—”表示窗口内无法测得完整单峰半高宽。</p>`;
    if(result.notes)html+=`<p class="answer-note">答案说明：${esc(result.notes)}</p>`;
    area.innerHTML=html;
  }catch(error){
    if(area.dataset.selection===key){
      area.innerHTML=`<p class="error">答案对比失败：${esc(error.message)}</p><button type="button" id="retry-answer">重新读取答案</button>`;
      $('#retry-answer').onclick=()=>{delete area.dataset.selection;window.renderAnswerEvaluation();};
    }
  }
};
$('#answer-reference').onchange=()=>window.renderAnswerEvaluation();
if(study && activeRun)window.renderAnswerEvaluation();

$('#test-answers').ontoggle=async event=>{
  if(!event.target.open)return;
  try{await loadReferences();window.renderAnswerEvaluation();}
  catch(error){$('#answer-result').textContent=error.message;}
};
