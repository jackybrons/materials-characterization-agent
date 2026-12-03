const $ = s => document.querySelector(s);
const escapeHTML = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let samples = [], sample = null, selected = null, tab = 'evidence', sampleFilter='all';
let showOriginalImage=false;
const stateNames = {active:'通过当前核验', rule:'被规则排除', hint:'被专家提示排除'};
async function api(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    let message = `请求失败（${response.status}）`;
    try { const error = await response.json(); message = typeof error.detail === 'string' ? error.detail : '请检查输入是否完整、格式是否正确'; } catch {}
    throw new Error(message);
  }
  return response.json();
}
function toast(message) {
  $('#toast').textContent = message; $('#toast').hidden = false;
  clearTimeout(toast.timer); toast.timer = setTimeout(() => $('#toast').hidden = true, 5000);
}
async function loadSamples(id) {
  samples = await api('/api/samples');
  $('#sample-count').textContent = samples.length;
  $('#sample-list').innerHTML = samples.filter(s=>sampleFilter==='all'||s.kind===sampleFilter).map(s => `<button class="sample-item ${sample?.id === s.id ? 'selected' : ''}" data-id="${s.id}"><span class="sample-icon">${s.kind==='SEM'?'▦':'∿'}</span><span><strong>${escapeHTML(s.name)}</strong><small>${s.kind==='SEM'?'图像分割':'光谱拟合'} · ${escapeHTML(s.source==='合成演示'?'合成演示':s.batch)}</small></span></button>`).join('');
  $('#sample-list').querySelectorAll('button').forEach(b => b.onclick = () => selectSample(b.dataset.id).catch(e => toast(e.message)));
  if (id || (!sample && samples.length)) await selectSample(id || (samples.find(s=>s.kind==='SEM'&&s.source!=='合成演示')||samples[0]).id);
}
async function selectSample(id, keepSelected = false) {
  if(typeof searchIsRunning!=='undefined' && searchIsRunning) { toast('搜索正在运行，请完成后切换样品'); return; }
  const changedSample = sample?.id !== id;
  sample = await api(`/api/samples/${id}`);
  selected = (keepSelected && sample.candidates.find(c => c.id === selected?.id)) || sample.candidates.find(c => c.status === 'active') || sample.candidates[0];
  $('#empty').hidden = true; $('#analysis').hidden = false;
  $('#export-md').disabled = false; $('#export-json').disabled = false;
  $('#sample-name').textContent = sample.name; $('#kind-tag').textContent = sample.kind;
  $('#source-tag').textContent = sample.source; $('#batch-label').textContent = sample.batch;
  $('#sample-notes').textContent = sample.notes;
  document.querySelectorAll('.sample-item').forEach(b => b.classList.toggle('selected', b.dataset.id === id));
  $('#affected').textContent = ''; $('#hint-error').textContent = '';
  if (changedSample) {
    showOriginalImage=false;
    $('#hint-note').value = ''; $('#hint-scope').value = 'sample';
    $('#hint-type').value = 'choice'; $('#hint-type').onchange();
  }
  renderMetrics(); renderCandidates(); renderPlot(); renderHintForm(); renderDetail();
  $('#search-status').textContent = sample.search ? `${sample.search.method} · 已计算 ${sample.search.evaluated}/${sample.search.feasible_space} · seed ${sample.search.seed} · ${sample.search.elapsed_seconds}s` : '枚举基线 · 可按预算重新搜索';
  if(typeof resetSearchView==='function') resetSearchView();
  $('#search-budget').max=sample.kind==='SEM'?12:72;
  if(changedSample) $('#search-budget').value=sample.kind==='SEM'?12:24;
  if(Number($('#search-budget').value)>Number($('#search-budget').max)) $('#search-budget').value=$('#search-budget').max;
}
function unit() { return sample.kind === 'XPS' ? '%' : 'nm'; }
function renderMetrics(summary=sample.summary,total=sample.candidates.length) {
  const {counts, range, groups} = summary;
  const items = [
    ['保留候选', `${counts.active}<small>/ ${total}</small>`, `${counts.rule} 个规则排除 · ${counts.hint} 个提示排除`],
    [sample.kind === 'XPS' ? '氧化态铅占比范围' : '区域平均等效直径范围', range ? `${range[0].toFixed(1)}–${range[1].toFixed(1)}<small>${unit()}</small>` : total?'无保留候选':'尚未计算', range ? '基于当前可见步骤的保留方案' : total?'请检查并撤销冲突提示':'点击下一步查看计算结果'],
    ['结论分组', `${Object.keys(groups).length}<small>组</small>`, `按 ${sample.kind === 'XPS' ? '10%' : '100 nm'} 区间归组`],
    ['已应用提示', `${sample.applied_hints.length}<small>条</small>`, sample.applied_hints.some(h => h.owner !== sample.id) ? '包含同批样品推广的提示' : '专家判断可随时撤销']
  ];
  $('#metrics').innerHTML = items.map(([label,value,note]) => `<div class="metric"><div class="metric-label">${label}</div><div class="metric-value">${value}</div><div class="metric-note">${note}</div></div>`).join('');
}
function renderCandidates() {
  $('#unit-label').textContent = sample.kind === 'XPS' ? '氧化态铅占比（%）' : '平均等效直径（nm）';
  const through=typeof visibleSearchStep==='number'?visibleSearchStep:sample.candidates.length;
  const scoped=sample.candidates.slice(0,through);
  $('#candidate-total').textContent = `· ${scoped.length}`;
  const visible = scoped.filter(c => $('#show-excluded').checked || c.status === 'active');
  $('#candidate-grid').innerHTML = visible.map(c => `<button class="candidate-cell ${c.status} ${selected.id === c.id ? 'selected' : ''}" data-id="${c.id}" title="${c.id} · ${stateNames[c.status]} · ${c.value.toFixed(1)} ${unit()}" aria-label="方案 ${c.id}，${c.value.toFixed(1)} ${unit()}，${stateNames[c.status]}" aria-pressed="${selected.id === c.id}"><small>${c.id}</small>${c.value.toFixed(1)}</button>`).join('') || `<p class="muted">${scoped.length?'没有符合筛选条件的候选。':'尚未生成方案，请运行搜索或点击下一步。'}</p>`;
  $('#candidate-grid').querySelectorAll('button').forEach(b => b.onclick = () => { selected = sample.candidates.find(c => c.id === b.dataset.id); renderCandidates(); renderPlot(); renderDetail(); });
  const groups = Object.entries(prefixSummary(scoped).groups).sort((a,b)=>parseFloat(a[0])-parseFloat(b[0])), maximum = Math.max(1, ...groups.map(g => g[1]));
  $('#distribution').innerHTML = groups.map(([label,count]) => `<div class="dist-bin">${count}<div style="height:${5 + count / maximum * 35}px"></div>${escapeHTML(label)} ${unit()}</div>`).join('') || '<p class="muted">没有保留候选，请在提示记录中撤销冲突约束。</p>';
}
function renderPlot() {
  const c = selected;
  $('#selected-label').textContent = `${c.id} · ${stateNames[c.status]}`;
  $('#image-toggle').hidden=sample.kind!=='SEM';
  if (sample.kind === 'SEM') {
    $('#image-toggle').textContent=showOriginalImage?'查看分割边界':'查看原图';
    $('#plot').innerHTML = `<img class="sem-image" src="${showOriginalImage?sample.data.image:c.plot.overlay}" alt="${showOriginalImage?'输入显微图像':'输入图像与所选方案的亮区边界叠加'}">`;
    $('#plot-legend').innerHTML = showOriginalImage?'<span>输入显微图像</span>':'<span style="--swatch:#19a084">绿色线条：所选连通区域边界</span>';
  } else {
    const x = sample.data.x, y = sample.data.y, p = c.plot;
    const width = Math.max(260,Math.min(760,$('#plot').clientWidth-32)), height = 300, left = 62, right = 20, top = 18, bottom = 60;
    const xmin = Math.min(...x), xmax = Math.max(...x), ymax = Math.max(...y, ...p.fit) * 1.08, ymin = Math.min(0, ...y);
    const px = v => left + (xmax - v) / (xmax - xmin) * (width-left-right);
    const py = v => top + (ymax-v) / (ymax-ymin) * (height-top-bottom);
    const path = values => values.map((v,i) => `${i ? 'L' : 'M'}${px(x[i]).toFixed(2)},${py(v).toFixed(2)}`).join(' ');
    const colors = ['#73a9b1','#bd9560','#93988a'];
    let svg = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Pb 4f 原始光谱与拟合曲线，结合能从左至右递减">`;
    for (let i = 0; i <= 4; i++) {
      const value = ymin + (ymax-ymin) * i/4, yy = py(value);
      svg += `<line x1="${left}" x2="${width-right}" y1="${yy}" y2="${yy}" stroke="#edf0ec"/><text x="${left-10}" y="${yy+4}" text-anchor="end" font-size="11" fill="#738078">${value.toFixed(0)}</text>`;
    }
    for (let i = 0; i <= 5; i++) {
      const value = xmin + (xmax-xmin) * i/5;
      svg += `<text x="${px(value)}" y="${height-bottom+22}" text-anchor="middle" font-size="11" fill="#738078">${value.toFixed(1)}</text>`;
    }
    p.components.forEach((component,i) => {
      const values = component.map((v,j) => v + p.background[j]);
      const area = path(values) + [...p.background].reverse().map((v,j) => ` L${px(x[x.length-1-j]).toFixed(2)},${py(v).toFixed(2)}`).join('') + ' Z';
      svg += `<path d="${area}" fill="${colors[i]}" fill-opacity=".12"/><path d="${path(values)}" fill="none" stroke="${colors[i]}" stroke-width="1.2"/>`;
    });
    svg += `<path d="${path(y)}" fill="none" stroke="#394b40" stroke-width="1.25" opacity=".7"/><path d="${path(p.fit)}" fill="none" stroke="#176454" stroke-width="2"/><path d="${path(p.background)}" fill="none" stroke="#a79c8a" stroke-dasharray="4 4"/><text x="${width/2}" y="${height-12}" text-anchor="middle" font-size="12" fill="#65726f">结合能（eV）</text><text transform="translate(15 ${height/2-20}) rotate(-90)" text-anchor="middle" font-size="12" fill="#65726f">强度（a.u.）</text></svg>`;
    $('#plot').innerHTML = svg;
    $('#plot-legend').innerHTML = '<span style="--swatch:#394b40">原始数据</span><span style="--swatch:#176454">拟合曲线</span><span style="--swatch:#73a9b1">化学态组分</span><span style="--swatch:#a79c8a">背景</span>';
  }
  $('#parameters').innerHTML = Object.entries(c.choices).map(([k,v]) => `<span>${escapeHTML(k)} <strong>${escapeHTML(v)}</strong></span>`).join('') + (sample.kind === 'XPS' ? `<span>R² <strong>${c.quality.toFixed(4)}</strong></span>` : `<span>有效区域 <strong>${c.parameters.region_count}</strong></span><span>尺度 <strong>${sample.data.nm_per_pixel.toFixed(3)} nm/px</strong></span>`);
}
function renderHintForm() {
  const question = sample.summary.questions[0];
  $('#question').textContent = question?.text || (Object.keys(sample.summary.groups).length === 1 ? '当前候选已落在同一结论分组' : '当前候选是否符合已有样品证据？');
  $('#question-detail').textContent = question ? `按结论分组的信息增益排序（${question.gain.toFixed(3)} bit）。请依据实际证据选择；缺少证据时可保留分歧。` : '可记录新的选择约束；若没有保留候选，请先撤销冲突提示。';
  const fields = Object.keys(sample.choice_options);
  $('#hint-field').innerHTML = fields.map(f => `<option value="${escapeHTML(f)}">${escapeHTML(f)}</option>`).join('');
  if (question) $('#hint-field').value = question.field;
  updateHintValues(); $('#max-unit').textContent = `（${unit()}）`;
}
function updateHintValues() {
  const field = $('#hint-field').value;
  $('#hint-value').innerHTML = sample.choice_options[field].map(v => `<option value="${escapeHTML(v)}">${escapeHTML(v)}</option>`).join('');
}
function renderDetail() {
  const target = $('#detail-content'), c = selected;
  target.setAttribute('aria-labelledby', `tab-${tab}`);
  if (tab === 'evidence') {
    const passes = sample.kind === 'XPS' ? ['Pb 4f 双峰分裂能固定为 4.86 eV，4f 5/2 与 4f 7/2 面积比固定为 0.75。', '峰强度由非负最小二乘求解；搜索半高宽为 0.8 / 1.3 eV。'] : ['仅统计达到最小像素数的亮区连通域；尺寸由面积换算等效圆直径。', '至少需要 5 个有效区域，单区域面积不得超过视野的 30%。'];
    target.innerHTML = `<div class="evidence-header"><h3>方案 ${c.id}</h3><span class="state ${c.status}">${stateNames[c.status]}</span><span class="muted">结论 ${c.value.toFixed(2)} ${unit()}</span></div>${passes.map(t => `<p class="evidence-line">${t}</p>`).join('')}${[...c.rules, ...c.hint_reasons.map(r => `不符合专家提示：${r}`)].map(t => `<p class="evidence-line failed">${escapeHTML(t)}</p>`).join('')}<p class="detail-caption">${sample.kind === 'XPS' ? '当前假设：Pb⁰ + 最多两个高结合能组分；组分数包含金属态。正面积不构成化学态存在的充分证据。峰位整体偏移：' + c.parameters.shift_eV + ' eV。' : '连通区域不是已确认的晶体学晶粒；请结合原图判断晶界合并与分割遗漏。'} ${c.status === 'active' ? '通过已实现规则，仍需专家确认。' : ''}</p>`;
  } else if (tab === 'impact') {
    target.innerHTML = '<p class="detail-caption">比较保留候选在不同选项下的结论均值；组间差异受其他参数共同影响，不代表因果效应。</p>' + sample.summary.impacts.map(i => `<div class="impact-row"><strong>${escapeHTML(i.field)}</strong><div class="impact-options">${i.options.map(o => `<div class="impact-option">${escapeHTML(o.option)} · ${o.count} 个<strong>${o.mean === null ? '—' : o.mean.toFixed(1) + ' ' + unit()}</strong></div>`).join('')}</div><span class="muted">均值差 ${i.spread.toFixed(1)} ${unit()}</span></div>`).join('');
  } else if (tab === 'diagnosis') {
    target.innerHTML = '<p class="detail-caption">以下为待检验解释。根据表征类型提供知识条目，时间序列仍需专家核验；关联数据请在跨表征核验面板查看。</p><div class="diagnoses">' + sample.diagnosis.map(d => `<article class="diagnosis"><span class="small-tag">${escapeHTML(d.category)}</span><h4>${escapeHTML(d.title)}</h4><p>${escapeHTML(d.evidence)}</p><p class="test"><strong>建议补测</strong><br>${escapeHTML(d.test)}</p></article>`).join('') + '</div>';
  } else if (tab === 'cross') {
    target.innerHTML = '<p class="detail-caption">按明确样品身份与单位核验。处理组关联与同一物理试片分开记录；互补观察不用于直接剪枝。</p>' + sample.cross_checks.map(c => `<article class="cross-item"><h4>${escapeHTML(c.title)} <span class="small-tag">${escapeHTML(c.status)}</span></h4><p class="detail-caption">${escapeHTML(c.detail)}</p><p class="muted">${c.sources.map(escapeHTML).join(' · ')}</p></article>`).join('') + '<label for="evidence-json">导入关联证据 JSON（替换当前关联证据）</label><input type="file" id="evidence-json" accept=".json"><p class="muted">结构和单位见 README；证据与当前样品使用相同 specimen_id。</p>';
    $('#evidence-json').onchange = async event => {
      try { const payload = JSON.parse(await event.target.files[0].text()); await api(`/api/samples/${sample.id}/evidence`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}); await selectSample(sample.id,true); toast('关联证据已保存并核验'); } catch(e) { toast(e.message); }
    };
  } else if (tab === 'llm') {
    const advice = sample.advice;
    target.innerHTML = advice ? `<p class="detail-caption">模型 ${escapeHTML(advice.model)} · 以下为待核验建议，尚未自动应用。</p><h4>${escapeHTML(advice.summary)}</h4>${advice.hypotheses.map(h => `<p class="detail-caption">${escapeHTML(h)}</p>`).join('')}<h4>提示建议</h4>${advice.suggested_hints.map((h,i) => `<div class="hint-row"><div><strong>${escapeHTML(h.field)} = ${escapeHTML(h.value)}</strong><p>${escapeHTML(h.reason)}</p></div><button data-suggestion="${i}">填入专家面板</button></div>`).join('') || '<p class="muted">没有可用的参数提示。</p>'}<h4 style="margin-top:20px">补测建议</h4>${advice.measurements.map(h => `<p class="detail-caption">${escapeHTML(h)}</p>`).join('')}` : '<p class="muted">点击上方“DeepSeek 建议”，根据当前样品与证据生成分析。尚未调用模型。</p>';
    target.querySelectorAll('[data-suggestion]').forEach(b => b.onclick = () => { const h = advice.suggested_hints[Number(b.dataset.suggestion)]; $('#hint-type').value='choice'; $('#hint-type').onchange(); $('#hint-field').value=h.field; updateHintValues(); $('#hint-value').value=h.value; $('#hint-note').value='DeepSeek 待核验建议：'+h.reason; $('#hint-form').scrollIntoView({behavior:'smooth',block:'center'}); });
  } else {
    target.innerHTML = (sample.applied_hints.map(h => `<div class="hint-row"><div><strong>${escapeHTML(h.label)}</strong><p>${h.scope === 'batch' ? '同批同类样品' : '当前样品'} · ${h.owner === sample.id ? '本样品创建' : '从同批样品推广'}<br>${escapeHTML(h.note || '未填写判断依据')}</p></div><button data-owner="${h.owner}" data-hint="${h.id}">撤销提示</button></div>`).join('') || '<p class="muted">尚未应用专家提示。</p>') + '<h4 style="font-size:14px;margin-top:24px">操作记录</h4>' + sample.events.map(e => `<p class="event">${escapeHTML(new Date(e.at).toLocaleString('zh-CN'))} · ${escapeHTML(e.action)} · ${escapeHTML(e.label)}</p>`).join('');
    target.querySelectorAll('[data-hint]').forEach(b => b.onclick = async () => {
      try { await api(`/api/samples/${b.dataset.owner}/hints/${b.dataset.hint}`, {method:'DELETE'}); await selectSample(sample.id, true); toast('提示已撤销，相关样品已同步恢复'); } catch(e) { toast(e.message); }
    });
  }
}
$('#hint-field').onchange = updateHintValues;
$('#image-toggle').onclick=()=>{showOriginalImage=!showOriginalImage;renderPlot();};
$('#hint-type').onchange = () => { const maximum = $('#hint-type').value === 'maximum'; $('#choice-fields').hidden = maximum; $('#maximum-field').hidden = !maximum; };
$('#show-excluded').onchange = renderCandidates;
document.querySelectorAll('[data-tab]').forEach(b => b.onclick = () => { tab = b.dataset.tab; document.querySelectorAll('[data-tab]').forEach(t => t.setAttribute('aria-selected', t === b)); renderDetail(); });
$('#hint-form').onsubmit = async event => {
  event.preventDefault(); const button = event.submitter; button.disabled = true;
  $('#hint-error').textContent = '';
  try {
    const kind = $('#hint-type').value;
    const result = await api(`/api/samples/${sample.id}/hints`, {method:'POST',headers:{'Content-Type':'application/json'}, body:JSON.stringify({kind, field:$('#hint-field').value, value:kind === 'maximum' ? $('#hint-max').value : $('#hint-value').value, scope:$('#hint-scope').value, note:$('#hint-note').value})});
    await selectSample(sample.id, true);
    $('#affected').textContent = '已应用：' + result.affected.map(r => `${r.name} 保留 ${r.summary.counts.active} 个`).join('；');
    toast('提示已保存，候选结论已更新');
  } catch (e) { $('#hint-error').textContent = e.message; }
  finally { button.disabled = false; }
};
$('#demo').onclick = async () => {
  const button = $('#demo'); button.disabled = true; button.textContent = '正在计算演示候选…';
  try { await api('/api/demo', {method:'POST'}); await loadSamples(); toast('合成演示数据已载入'); } catch(e) { toast(e.message); }
  finally { button.disabled = false; button.textContent = '载入合成演示数据 ↗'; }
};
document.querySelectorAll('.import-open').forEach(b => b.onclick = () => $('#import-dialog').showModal());
$('#close-dialog').onclick = () => $('#import-dialog').close();
$('#import-kind').onchange = () => {
  const sem = $('#import-kind').value === 'SEM'; $('#scale-field').hidden = !sem;
  $('#import-file').accept = sem ? '.png,.jpg,.jpeg,.tif,.tiff' : '.csv,.tsv';
  $('#import-file').value = '';
  $('#file-help').textContent = sem ? '支持 PNG、JPEG、TIFF 灰度或彩色图像。' : 'UTF-8 CSV / TSV，两列：结合能（eV）、强度；可含表头，覆盖 136–146 eV。';
};
$('#import-form').onsubmit = async event => {
  event.preventDefault(); const button = event.submitter; button.disabled = true; button.textContent = '正在计算候选…'; $('#import-error').textContent = '';
  try { const result = await api('/api/import', {method:'POST', body:new FormData(event.target)}); await loadSamples(result.id); $('#import-dialog').close(); event.target.reset(); $('#import-kind').onchange(); toast('导入成功，候选方案已生成'); }
  catch(e) { $('#import-error').textContent = e.message; }
  finally { button.disabled = false; button.textContent = '导入并生成候选'; }
};
for (const format of ['md','json']) $(`#export-${format}`).onclick = () => { if(sample) location.href = `/api/samples/${sample.id}/export?format=${format}`; };
window.addEventListener('resize',()=>{ if(sample) renderPlot(); });

$('#public-import').onclick = async () => {
  const button = $('#public-import'); button.disabled=true;
  try { const result=await api('/api/public-datasets/import',{method:'POST'}); if(!result.imported.length) throw new Error('尚未准备公开论文数据，请先运行数据整理脚本'); await loadSamples(result.imported[0]); toast(`已载入 ${result.imported.length} 份真实论文样品`); } catch(e) { toast(e.message); } finally { button.disabled=false; }
};
$('#run-advice').onclick = async () => {
  const button=$('#run-advice'); button.disabled=true; $('#research-status').textContent='正在请求 DeepSeek…';
  try { await api(`/api/samples/${sample.id}/advice`,{method:'POST'}); await selectSample(sample.id,true); tab='llm'; document.querySelectorAll('[data-tab]').forEach(t=>t.setAttribute('aria-selected',t.dataset.tab===tab)); renderDetail(); $('#research-status').textContent='建议已生成，尚未应用；可填入专家面板核验。'; } catch(e) { $('#research-status').textContent=e.message; } finally { button.disabled=false; }
};
