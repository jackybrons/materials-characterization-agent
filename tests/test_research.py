import numpy as np
import pytest
from fastapi.testclient import TestClient
from app import main, llm, search
from app.evidence import cross_checks
from app.analysis import profile
from app.analysis import summarize


def sample():
    x=np.linspace(132,148,120)
    y=50+1000*(profile(x,136.8,1,'Gaussian')+.75*profile(x,141.66,1,'Gaussian'))
    return {'kind':'XPS','data':{'x':x.tolist(),'y':y.tolist()}}


def test_mcts_budget_reproducibility_and_exhaustion(monkeypatch):
    calls=[]
    engine=search.xps_candidates
    def counted(data,plans):
        calls.append(plans)
        return engine(data,plans)
    monkeypatch.setattr(search,'xps_candidates',counted)
    first,metadata=search.mcts(sample(),12,7)
    assert len(calls)==12
    assert metadata['evaluated']==12 and metadata['coverage']==pytest.approx(12/72,abs=.0001)
    second,_=search.mcts(sample(),12,7)
    assert [c['choices'] for c in first]==[c['choices'] for c in second]
    full,_=search.mcts(sample(),72,7)
    assert len({tuple(c['choices'].items()) for c in full})==72
    limited,meta=search.mcts(sample(),72,7,[{'kind':'choice','field':'峰形','value':'Asymmetric'}])
    assert len(limited)==meta['feasible_space']==18
    assert all(c['choices']['峰形']=='Asymmetric' for c in limited)


def test_cross_checks_identity_and_numerical_disagreement():
    record={'specimen_id':'A','evidence':[
        {'technique':'PL','x_unit':'nm','x':[750,775,800],'y':[1,10,1],'specimen_id':'A','source':'PL.csv'},
        {'technique':'UVvis-gap','value':2.2,'unit':'eV','specimen_id':'A','source':'gap.xlsx'},
        {'technique':'UVvis-gap','value':1.6,'unit':'eV','specimen_id':'other','source':'wrong.xlsx'}]}
    checks=cross_checks(record)
    assert any(c['status']=='unmatched' for c in checks)
    assert next(c for c in checks if c['title'].startswith('吸收带隙'))['status']=='review'
    record['evidence'][1]['value']=1.65
    assert next(c for c in cross_checks(record) if c['title'].startswith('吸收带隙'))['status']=='consistent'
    summary=summarize({'kind':'XPS'},[{'id':'P','value':100.,'choices':{},'rules':[]}],[])
    assert summary['groups']=={'90–100':1}


def test_missing_key_and_model_suggestions(monkeypatch):
    monkeypatch.setattr(llm,'settings',lambda:{'DEEPSEEK_API_KEY':'','DEEPSEEK_MODEL':'deepseek-flash'})
    with pytest.raises(ValueError,match='DEEPSEEK_API_KEY'):
        llm.advise({})
    monkeypatch.setattr(llm,'settings',lambda:{'DEEPSEEK_API_KEY':'test-key','DEEPSEEK_MODEL':'deepseek-flash'})
    class Reply:
        def raise_for_status(self): pass
        def json(self):
            import json
            return {'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'summary':'待核验','hypotheses':['假设'],'measurements':['补测'],'suggested_hints':[{'field':'峰形','value':'Invented','reason':'不允许'},{'field':'峰形','value':'Gaussian','reason':'需确认'}]})}}]}
    monkeypatch.setattr(llm.httpx,'post',lambda *a,**k:Reply())
    result=llm.advise({'candidates':[{'id':'P001','choices':{'峰形':'Gaussian'},'value':0,'quality':1,'status':'active','rules':[]}]})
    assert len(result['suggested_hints'])==1
    assert result['validated'] is False


def test_public_source_import_is_idempotent_and_sorted(tmp_path,monkeypatch):
    monkeypatch.setattr(main,'DB',tmp_path/'test.sqlite3')
    client=TestClient(main.app)
    first=client.post('/api/public-datasets/import')
    assert first.status_code==200,first.text
    ids=first.json()['imported']
    assert len(ids)>=5
    assert client.post('/api/public-datasets/import').json()['imported']==ids
    for identifier in ids:
        record=client.get('/api/samples/'+identifier).json()
        assert np.all(np.diff(record['data']['x'])>0)
        assert len(record['candidates'])==24
        assert record['provenance']['license']=='CC BY 4.0'
        assert record['cross_checks']
        assert all(e['identity_level']=='treatment_group' for e in record['evidence'])
