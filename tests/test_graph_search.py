import json
import numpy as np
from fastapi.testclient import TestClient
from app import main, search
from tests.test_research import sample


def test_canonical_graph_merges_and_edge_backups():
    candidates,meta=search.mcts(sample(),40,42)
    graph=meta['graph']
    assert meta['method']=='MCGS-UCT-DAG'
    assert graph['merge_count']>0
    keys=[tuple(sorted(n['choices'].items())) for n in graph['nodes']]
    assert len(keys)==len(set(keys))
    merged=[n for n in graph['nodes'] if n['incoming_count']>1]
    assert merged
    for n in merged:
        incoming=[e for e in graph['edges'] if e['target']==n['id']]
        assert n['visits']==sum(e['visits'] for e in incoming)
    root=next(n for n in graph['nodes'] if n['depth']==0)
    assert root['visits']==40
    assert sum(e['visits'] for e in graph['edges'] if e['source']==root['id'])==40
    assert any(d['phase']=='selection' and d['alternatives'] for t in meta['trace'] for d in t['decisions'])
    assert any(d['merged'] for t in meta['trace'] for d in t['decisions'])
    assert len({tuple(c['choices'].items()) for c in candidates})==40


def test_events_are_emitted_before_next_computation(monkeypatch):
    calls=[]
    engine=search.xps_candidates
    def counted(data,plans):
        calls.append(plans)
        return engine(data,plans)
    monkeypatch.setattr(search,'xps_candidates',counted)
    stream=search.graph_search(sample(),3)
    assert next(stream)['type']=='start' and len(calls)==0
    first=next(stream)
    assert first['type']=='iteration' and len(calls)==1
    assert first['event']['nodes'][0]['visits']==1
    second=next(stream)
    assert len(calls)==2
    # Earlier snapshots must not change when later states/visits are updated.
    assert first['event']['nodes'][0]['visits']==1
    assert second['event']['nodes'][0]['visits']==2


def test_sem_source_stream_and_persistence(tmp_path,monkeypatch):
    monkeypatch.setattr(main,'DB',tmp_path/'graph.sqlite3')
    client=TestClient(main.app)
    response=client.post('/api/public-sem/import')
    assert response.status_code==200,response.text
    ids=response.json()['imported']
    assert len(ids)==2
    assert client.post('/api/public-sem/import').json()['imported']==ids
    record=client.get('/api/samples/'+ids[0]).json()
    assert record['kind']=='SEM' and record['provenance']['license']=='CC BY 4.0'
    assert record['data']['nm_per_pixel']==1000/114
    assert len(record['candidates'])==12
    response=client.post(f'/api/samples/{ids[0]}/search/stream',json={'budget':5,'seed':4})
    assert response.status_code==200
    events=[json.loads(line) for line in response.text.splitlines()]
    assert [e['type'] for e in events]==['start']+['iteration']*5+['complete']
    result=client.get('/api/samples/'+ids[0]).json()
    assert result['search']['trace']==events[-1]['search']['trace']
    assert result['search']['evaluated']==len(result['candidates'])==5
    assert [e['event']['candidate_id'] for e in events[1:-1]]==[c['id'] for c in result['candidates']]


def test_graph_pruning_is_recorded():
    hint={'kind':'choice','field':'峰形','value':'Asymmetric','label':'金属峰形证据'}
    candidates,meta=search.mcts(sample(),24,42,[hint])
    assert len(candidates)==18
    assert meta['pruned'][0]['removed']==['Gaussian','Lorentzian','Pseudo-Voigt']
    assert all(c['choices']['峰形']=='Asymmetric' for c in candidates)


def test_hint_can_guide_search_into_unvisited_options(tmp_path,monkeypatch):
    monkeypatch.setattr(main,'DB',tmp_path/'hints.sqlite3')
    client=TestClient(main.app)
    record=main.create_sample('test','XPS','test','',sample()['data'],'test')
    identifier=record['id']
    result=client.post(f'/api/samples/{identifier}/search',json={'budget':1,'seed':42}).json()
    visited=result['candidates'][0]['choices']['峰形']
    other=next(v for v in result['choice_options']['峰形'] if v!=visited)
    assert client.post(f'/api/samples/{identifier}/hints',json={'kind':'choice','field':'峰形','value':other}).status_code==200
    result=client.post(f'/api/samples/{identifier}/search',json={'budget':3,'seed':42}).json()
    assert all(c['choices']['峰形']==other for c in result['candidates'])
