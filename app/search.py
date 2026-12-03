"""Monte Carlo DAG search: canonical states, edge-local UCT, shared node statistics."""
import math
import random
import time
from .analysis import xps_candidates, sem_candidates, matches


def search_space(kind):
    if kind == 'XPS':
        return ['背景','峰形','半高宽','组分数'], [['Linear','Constant','Shirley'],['Gaussian','Lorentzian','Pseudo-Voigt','Asymmetric'],[.8,1.3],[1,2,3]]
    return ['阈值分位','最小像素','边缘区域'], [[35,50,65],[16,48],[False,True]]


def display(field, value):
    return ('排除' if value else '保留') if field == '边缘区域' else str(value)


def graph_search(sample, budget=24, seed=42, hints=()):
    rng=random.Random(seed)
    fields,domains=search_space(sample['kind'])
    pruned=[]
    for h in hints:
        if h['kind']=='choice' and h['field'] in fields:
            i=fields.index(h['field'])
            removed=[display(fields[i],v) for v in domains[i] if display(fields[i],v)!=h['value']]
            domains[i]=[v for v in domains[i] if display(fields[i],v)==h['value']]
            pruned.append({'field':h['field'],'removed':removed,'reason':h.get('label',f"{h['field']}={h['value']}")})
    total=math.prod(map(len,domains))
    if not total:
        raise ValueError('专家提示互相冲突，请先撤销冲突提示再搜索')
    engine=xps_candidates if sample['kind']=='XPS' else sem_candidates
    started=time.perf_counter()
    nodes,edges,evaluated,candidates,trace,bins={},{},{},[],[],set()
    merges=0

    def node_for(state,iteration):
        if state not in nodes:
            nodes[state]={'id':f'N{len(nodes):03}','state':state,'depth':sum(v is not None for v in state),'visits':0,'reward_sum':0.,'first_iteration':iteration,'incoming':set()}
        return nodes[state]

    def exhausted(state):
        count=sum(all(v is None or plan[i]==v for i,v in enumerate(state)) for plan in evaluated)
        return count==math.prod(len(domains[i]) for i,v in enumerate(state) if v is None)

    def node_json(n):
        return {k:v for k,v in n.items() if k not in ['state','incoming']} | {'choices':{fields[i]:display(fields[i],v) for i,v in enumerate(n['state']) if v is not None},'incoming_count':len(n['incoming']),'mean_reward':round(n['reward_sum']/n['visits'],5) if n['visits'] else 0,'candidate_id':evaluated.get(n['state'])}

    root=node_for((None,)*len(fields),0)
    yield {'type':'start','method':'MCGS-UCT-DAG','seed':seed,'budget':budget,'feasible_space':total,'fields':fields,'domains':{f:[display(f,v) for v in d] for f,d in zip(fields,domains)},'pruned':pruned}
    for iteration in range(1,min(budget,total)+1):
        state=(None,)*len(fields)
        route_nodes,route_edges,decisions=[root],[],[]
        rollout=False
        for _ in fields:
            parent=nodes[state]
            available=[]
            for i,v in enumerate(state):
                if v is not None:
                    continue
                for value in domains[i]:
                    target=list(state);target[i]=value;target=tuple(target)
                    if not exhausted(target):
                        available.append((i,value,target))
            unseen=[a for a in available if (state,a[0],a[1]) not in edges]
            scores=[]
            if rollout:
                action=rng.choice(available)
                phase,reason='rollout','随机补齐未确定的选择，得到可执行方案'
            elif unseen:
                action=rng.choice(unseen)
                phase,reason='expansion','展开尚未尝试的动作；选择顺序不同也可到达相同状态'
                rollout=True
            else:
                for a in available:
                    e=edges[(state,a[0],a[1])]
                    mean=e['reward_sum']/e['visits']
                    exploration=math.sqrt(2*math.log(parent['visits']+1)/e['visits'])
                    scores.append({'field':fields[a[0]],'value':display(fields[a[0]],a[1]),'mean_reward':mean,'exploration':exploration,'uct':mean+exploration})
                action=available[max(range(len(available)),key=lambda j:scores[j]['uct'])]
                phase,reason='selection','选择平均奖励 + 探索项（UCT）最大的未耗尽动作'
            i,value,target=action
            key=(state,i,value)
            reused=target in nodes and key not in edges
            child=node_for(target,iteration)
            if key not in edges:
                edges[key]={'id':f'E{len(edges):03}','source':parent['id'],'target':child['id'],'field':fields[i],'value':display(fields[i],value),'visits':0,'reward_sum':0.,'first_iteration':iteration,'merged_on_creation':reused}
                child['incoming'].add(parent['id'])
                merges+=int(reused)
            edge=edges[key]
            decisions.append({'phase':phase,'reason':reason,'field':fields[i],'value':display(fields[i],value),'source':parent['id'],'target':child['id'],'merged':reused,'alternatives':scores})
            route_edges.append(edge);route_nodes.append(child);state=target
        candidate=engine(sample['data'],[state])[0]
        candidate['id']=f'P{iteration:03}'
        passed_rules=not candidate['rules']
        passed_hints=all(matches(candidate,h) for h in hints)
        width=10 if sample['kind']=='XPS' else 100
        conclusion_bin=math.floor((min(candidate['value'],100-1e-9) if sample['kind']=='XPS' else candidate['value'])/width)
        novelty=conclusion_bin not in bins
        if passed_rules and passed_hints:
            bins.add(conclusion_bin)
        quality=max(0,min(1,candidate['quality'])) if candidate['quality'] is not None else min(1,candidate['parameters']['region_count']/30)
        reward=quality+.3*novelty if passed_rules and passed_hints else -.8
        for item in route_nodes+route_edges:
            item['visits']+=1;item['reward_sum']+=reward
        evaluated[state]=candidate['id'];candidates.append(candidate)
        event={'iteration':iteration,'candidate_id':candidate['id'],'choices':candidate['choices'],'value':candidate['value'],'quality':candidate['quality'],'reward':round(reward,5),'reward_parts':{'quality':round(quality,5),'new_group_bonus':.3 if novelty and passed_rules and passed_hints else 0,'rejection':-.8 if not(passed_rules and passed_hints) else None},'rule_passed':passed_rules,'hint_passed':passed_hints,'reasons':candidate['rules']+[h.get('label','专家约束') for h in hints if not matches(candidate,h)],'decisions':decisions,'path_nodes':[n['id'] for n in route_nodes],'path_edges':[e['id'] for e in route_edges],'backpropagation':[{'node':n['id'],'visits':n['visits'],'mean_reward':round(n['reward_sum']/n['visits'],5)} for n in reversed(route_nodes)],'elapsed_seconds':round(time.perf_counter()-started,4),'nodes':[node_json(n) for n in nodes.values()],'edges':[dict(e) for e in edges.values()],'merge_count':merges}
        trace.append(event)
        yield {'type':'iteration','event':event,'candidate':candidate}
    metadata={'method':'MCGS-UCT-DAG','seed':seed,'budget':budget,'evaluated':len(candidates),'feasible_space':total,'coverage':round(len(candidates)/total,4),'elapsed_seconds':round(time.perf_counter()-started,3),'fields':fields,'pruned':pruned,'trace':trace,'graph':{'nodes':trace[-1]['nodes'],'edges':trace[-1]['edges'],'merge_count':merges},'reward':'quality + 0.3 * new conclusion bin; rejected leaf = -0.8','statistics':'shared state visits; edge-local UCT; backup on traversed route only'}
    metadata['hint_ids']=sorted(h['id'] for h in hints if h.get('id'))
    metadata['quality_metric']='clipped R²' if sample['kind']=='XPS' else 'min(region_count / 30, 1); heuristic, not segmentation accuracy'
    yield {'type':'complete','candidates':candidates,'search':metadata}


def mcts(sample,budget=24,seed=42,hints=()):
    for event in graph_search(sample,budget,seed,hints):
        if event['type']=='complete':
            return event['candidates'],event['search']
