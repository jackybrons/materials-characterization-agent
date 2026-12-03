let searchIsRunning=false, visibleSearchStep=Infinity, searchTrace=[], replayTimer=null, graphNodeSelection=null;
const phaseNames={selection:'选择',expansion:'展开',rollout:'随机模拟'};
function prefixSummary(candidates){
  const active=candidates.filter(c=>c.status==='active'),values=active.map(c=>c.value),width=sample.kind==='XPS'?10:100,groups={};
  for(const c of active){const low=Math.floor((sample.kind==='XPS'?Math.min(c.value,100-1e-9):c.value)/width)*width,key=`${low}–${low+width}`;groups[key]=(groups[key]||0)+1;}
  return {...sample.summary,counts:Object.fromEntries(['active','rule','hint'].map(s=>[s,candidates.filter(c=>c.status===s).length])),range:values.length?[Math.min(...values),Math.max(...values)]:null,groups};
}

function stopReplay(){ clearInterval(replayTimer);replayTimer=null;$('#replay-play').textContent='播放记录'; }
function resetSearchView(){
  stopReplay();graphNodeSelection=null;
  for(const id of ['plot','plot-legend','parameters']) $('#'+id).hidden=false;
  searchTrace=sample.search?.method==='MCGS-UCT-DAG'?sample.search.trace:[];
  visibleSearchStep=searchTrace.length||Infinity;
  $('#replay-step').max=searchTrace.length;$('#replay-step').value=searchTrace.length;
  $('#replay-total').textContent=`/ ${searchTrace.length}`;
  $('#search-mode').textContent=searchTrace.length?'已保存的真实记录':'等待运行';
  const stale=sample.search?.method==='MCGS-UCT-DAG' && JSON.stringify(sample.search.hint_ids||[])!==JSON.stringify(sample.applied_hints.map(h=>h.id).sort());
  $('#research-status').textContent=stale?'专家提示已变化：图中是上次运行的历史核验记录。点击“开始图搜索”查看当前提示如何剪枝。':searchTrace.length?'以下是上次真实运行的记录。可直接回放，或重新开始图搜索。':'搜索会尝试不同的选择顺序；相同参数状态合并为共享节点。';
  if(searchTrace.length) renderSearchStep(searchTrace.length);
  else {
    $('#search-graph').innerHTML='<div class="graph-empty"><span>○ → ○ → ◇</span><h3>让搜索过程展开在这里</h3><p>点击“开始图搜索”，每算完一个方案，就显示它走过的路径。</p></div>';
    $('#graph-summary').innerHTML='';$('#node-detail').textContent='';$('#replay-number').textContent='0';
    $('#iteration-detail').innerHTML='<h3>看什么？</h3><p>圆点是已确定部分参数的状态。连线代表再做一个选择。不同路径可合并到同一个状态，共享访问统计。</p><p>最终节点会执行真实拟合或图像分割，核验后把奖励沿路径回传。</p>';
    setReplayEnabled(false);
  }
  renderCandidates();
}
function setReplayEnabled(enabled){ for(const id of ['replay-play','replay-back','replay-next','replay-step']) $('#'+id).disabled=!enabled; }
function renderSearchStep(step){
  const event=searchTrace[step-1];visibleSearchStep=step;$('#replay-step').value=step;$('#replay-number').textContent=step;
  setReplayEnabled(!searchIsRunning && searchTrace.length>0);
  for(const id of ['plot','plot-legend','parameters']) $('#'+id).hidden=step===0;
  renderMetrics(prefixSummary(sample.candidates.slice(0,step)),step);
  if(!event){
    $('#search-graph').innerHTML='<div class="graph-empty"><span>○</span><h3>起点：尚未确定任何解析选项</h3><p>点击下一步，查看第一次真实计算。</p></div>';
    $('#iteration-detail').innerHTML='<h3>第 0 步</h3><p>尚未尝试方案，也没有访问奖励。</p>';
    $('#selected-label').textContent='尚未执行方案';
    $('#graph-summary').innerHTML='';renderCandidates();return;
  }
  $('#replay-total').textContent=`/ ${searchTrace.length}`;
  const depth=Math.max(...event.nodes.map(n=>n.depth)), width=940,height=350;
  const positions=new Map();
  let svg=`<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="第${step}步真实蒙特卡洛搜索图，共${event.nodes.length}个状态，${event.merge_count}次路径合并">`;
  for(let level=0;level<=depth;level++){
    const members=event.nodes.filter(n=>n.depth===level);
    const x=55+level*(width-110)/depth;
    svg+=`<text x="${x}" y="25" text-anchor="middle" class="graph-level">${level===0?'起点':level===depth?'完成方案':`确定 ${level} 项`}</text>`;
    members.forEach((node,i)=>positions.set(node.id,{x,y:55+(i+.5)*(height-80)/members.length}));
  }
  for(const edge of event.edges){
    const a=positions.get(edge.source),b=positions.get(edge.target),current=event.path_edges.includes(edge.id);
    svg+=`<path d="M${a.x},${a.y} C${a.x+90},${a.y} ${b.x-90},${b.y} ${b.x},${b.y}" class="graph-edge ${current?'current':''} ${edge.merged_on_creation?'merged':''}"><title>${escapeHTML(edge.field)}=${escapeHTML(edge.value)} · 访问${edge.visits}次</title></path>`;
  }
  for(const node of event.nodes){
    const {x,y}=positions.get(node.id),current=event.path_nodes.includes(node.id),merged=node.incoming_count>1;
    const label=Object.entries(node.choices).map(([k,v])=>`${k}=${v}`).join('，')||'未确定任何参数';
    const classes=`graph-node ${current?'current':''} ${merged?'shared':''} ${node.candidate_id?'terminal':''}`;
    svg+=`<g data-node="${node.id}" tabindex="0" role="button" aria-label="${escapeHTML(label)}，访问${node.visits}次" class="${classes}"><title>${escapeHTML(label)}\n${node.id} · ${node.incoming_count}条入边 · 访问${node.visits}次 · 平均奖励${node.mean_reward}</title>${merged?`<path d="M${x},${y-7} L${x+7},${y} L${x},${y+7} L${x-7},${y} Z"/>`:`<circle cx="${x}" cy="${y}" r="${current?7:5}"/>`}</g>`;
  }
  svg+='</svg>';$('#search-graph').innerHTML=svg;
  $('#graph-summary').innerHTML=`<span><b>${step}</b> 次真实计算</span><span><b>${event.nodes.length}</b> 个状态</span><span><b>${event.merge_count}</b> 次路径合并</span><span><b>${event.elapsed_seconds.toFixed(3)}s</b> 后端累计时间</span>`;
  const passed=event.rule_passed&&event.hint_passed;
  $('#iteration-detail').innerHTML=`<div class="iteration-heading"><h3>第 ${step} 次尝试 · ${event.candidate_id}</h3><span class="state ${passed?'active':'rule'}">${passed?'通过核验':'被排除'}</span></div><ol class="decision-list">${event.decisions.map(d=>`<li><span>${phaseNames[d.phase]}</span><strong>${escapeHTML(d.field)} = ${escapeHTML(d.value)}</strong>${d.merged?'<em>复用已有状态</em>':''}<p>${escapeHTML(d.reason)}</p>${d.alternatives.length?`<details><summary>查看 UCT 比较</summary>${d.alternatives.map(a=>`<p>${escapeHTML(a.field)}=${escapeHTML(a.value)}：${a.mean_reward.toFixed(3)} + ${a.exploration.toFixed(3)} = ${a.uct.toFixed(3)}</p>`).join('')}</details>`:''}</li>`).join('')}</ol><div class="reward-line">执行${sample.kind==='SEM'?'分割':'拟合'} → ${event.value.toFixed(2)} ${unit()}<br>${passed?`${sample.kind==='SEM'?'区域数量启发值':'拟合质量'} ${event.reward_parts.quality.toFixed(3)} + 新结论奖励 ${event.reward_parts.new_group_bonus}`:escapeHTML(event.reasons.join('；'))}<br><strong>回传奖励 ${event.reward.toFixed(3)}</strong></div><details><summary>查看奖励回传和共享统计</summary>${event.backpropagation.map(b=>`<p class="muted">${b.node}：访问 ${b.visits} 次，平均奖励 ${b.mean_reward.toFixed(3)}</p>`).join('')}</details>`;
  const candidate=sample.candidates.find(c=>c.id===event.candidate_id);
  if(candidate){selected=candidate;renderPlot();renderDetail();}
  renderCandidates();
  const showNode=id=>{
    graphNodeSelection=id;const n=event.nodes.find(n=>n.id===id);
    $('#node-detail').textContent=`${id} · ${Object.entries(n.choices).map(([k,v])=>k+'='+v).join('，')||'起点'} · ${n.incoming_count} 条入边 · 访问 ${n.visits} 次 · 平均奖励 ${n.mean_reward.toFixed(3)}`;
  };
  $('#search-graph').querySelectorAll('[data-node]').forEach(n=>{n.onclick=()=>showNode(n.dataset.node);n.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();showNode(n.dataset.node);}};});
  if(graphNodeSelection && event.nodes.some(n=>n.id===graphNodeSelection)) showNode(graphNodeSelection);
  else $('#node-detail').textContent=event.merge_count?'菱形节点有多条入边：相同参数状态被合并，共享访问统计。':'继续探索后，选择顺序不同的路径可能汇合到同一状态。';
}
$('#replay-step').oninput=event=>{stopReplay();$('#search-mode').textContent='历史记录回放';renderSearchStep(Number(event.target.value));};
$('#replay-next').onclick=()=>{stopReplay();$('#search-mode').textContent='历史记录回放';renderSearchStep(Math.min(searchTrace.length,Number($('#replay-step').value)+1));};
$('#replay-back').onclick=()=>{stopReplay();$('#search-mode').textContent='历史记录回放';renderSearchStep(Math.max(0,Number($('#replay-step').value)-1));};
$('#replay-play').onclick=()=>{
  if(replayTimer){stopReplay();return;}
  $('#search-mode').textContent='历史记录回放';
  if(Number($('#replay-step').value)>=searchTrace.length) renderSearchStep(0);
  $('#replay-play').textContent='暂停回放';
  replayTimer=setInterval(()=>{const next=Number($('#replay-step').value)+1;renderSearchStep(Math.min(next,searchTrace.length));if(next>=searchTrace.length)stopReplay();},850);
};
$('#run-search').onclick=async()=>{
  const budget=Number($('#search-budget').value),seed=Number($('#search-seed').value);
  if(!Number.isInteger(budget)||budget<1||budget>Number($('#search-budget').max)||!Number.isInteger(seed)){toast('请填写有效的尝试次数和整数随机种子');return;}
  stopReplay();searchIsRunning=true;searchTrace=[];visibleSearchStep=0;setReplayEnabled(false);
  const sampleId=sample.id;let completed=false;
  for(const selector of ['#run-search','#run-advice','#hint-form button','#public-import','#quick-xps','#quick-sem','#search-budget','#search-seed','#export-md','#export-json']) $(selector).disabled=true;
  $('#search-mode').textContent='实时计算中';$('#research-status').textContent='连接后端，接收每次计算产生的真实事件…';
  try{
    const response=await fetch(`/api/samples/${sampleId}/search/stream`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({budget,seed})});
    if(!response.ok){const body=await response.json();throw new Error(typeof body.detail==='string'?body.detail:'搜索参数无效');}
    const reader=response.body.getReader(),decoder=new TextDecoder();let pending='';
    while(true){
      const {value,done}=await reader.read();pending+=decoder.decode(value||new Uint8Array(),{stream:!done});
      let newline;
      while((newline=pending.indexOf('\n'))>=0){
        const line=pending.slice(0,newline);pending=pending.slice(newline+1);if(!line)continue;
        const message=JSON.parse(line);
        if(message.type==='start'){
          sample.candidates=[];
          $('#research-status').textContent=`搜索空间 ${message.feasible_space} 个方案，最多计算 ${Math.min(budget,message.feasible_space)} 个。${message.pruned.length?'专家提示已剪去：'+message.pruned.map(p=>p.field+' 的 '+p.removed.join('/')).join('；'):''}`;
        }else if(message.type==='iteration'){
          sample.candidates.push(message.candidate);sample.summary=message.summary;searchTrace.push(message.event);
          $('#replay-step').max=searchTrace.length;renderMetrics();renderSearchStep(searchTrace.length);
        }else if(message.type==='complete'){
          completed=true;sample.search=message.search;
        }
      }
      if(done)break;
    }
    if(!completed)throw new Error('连接中断：当前只显示已收到的计算步骤，未收到完成记录');
    searchIsRunning=false;await selectSample(sampleId);
    $('#search-mode').textContent='搜索完成 · 可回放';$('#research-status').textContent=`搜索完成：计算 ${sample.search.evaluated} 个方案，合并 ${sample.search.graph.merge_count} 条等价路径。用下方播放或单步按钮查看细节。`;
  }catch(e){$('#research-status').textContent=e.message;$('#search-mode').textContent='搜索未完成';}
  finally{searchIsRunning=false;for(const selector of ['#run-search','#run-advice','#hint-form button','#public-import','#quick-xps','#quick-sem','#search-budget','#search-seed','#export-md','#export-json']) $(selector).disabled=false;setReplayEnabled(searchTrace.length>0);if(completed && $('#auto-replay').checked)$('#replay-play').click();}
};
for(const button of document.querySelectorAll('[data-kind]')) button.onclick=()=>{sampleFilter=button.dataset.kind;document.querySelectorAll('[data-kind]').forEach(b=>b.setAttribute('aria-pressed',b===button));loadSamples().catch(e=>toast(e.message));};
for(const button of document.querySelectorAll('[data-jump]')) button.onclick=()=>{const element=$('#'+button.dataset.jump);if(element && !element.closest('[hidden]'))element.scrollIntoView({behavior:'smooth',block:'start'});else toast('请先选择一份数据');};
async function quickImport(kind){
  if(searchIsRunning)return;
  const button=kind==='SEM'?$('#quick-sem'):$('#quick-xps');button.disabled=true;$('#guide-status').textContent='正在载入公开测试数据并计算候选…';
  try{
    const result=await api(kind==='SEM'?'/api/test-datasets/sem/import':'/api/public-datasets/import',{method:'POST'});
    sampleFilter=kind;document.querySelectorAll('[data-kind]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.kind===kind));
    await loadSamples(result.imported[0]);$('#guide-status').textContent=kind==='SEM'?'已载入 6 份公开标注 SEM；固定裁剪视野，尺度由原图标尺估计，可离线评测前景覆盖。':'已载入作者公开的 XPS 数值源数据，用于真实谱流程回归。';
    $('#search-workspace').scrollIntoView({behavior:'smooth',block:'start'});
  }catch(e){$('#guide-status').textContent=e.message;}finally{button.disabled=false;}
}
$('#quick-xps').onclick=()=>quickImport('XPS');$('#quick-sem').onclick=()=>quickImport('SEM');
loadSamples().catch(e=>toast('连接失败：'+e.message));
