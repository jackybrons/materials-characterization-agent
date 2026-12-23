"""Regression coverage for chemistry-aware search and expert decisions."""
import numpy as np
import pytest

from app.xps.assistant import AssistantInput, evidence_packet
from app.xps.reporting import fitting_section
from app.xps.pipeline import interpret
from app.xps.workbench import plan_for_study
from tests.test_xps_workbench import client, open_case, analyze
from tests.test_xps_contract import study_and_spectrum, completed


def test_state_subsets_pruned_by_role_and_corrected_window(client):
    study = open_case(client, 'wzr-1-sno2-interface')
    priors = [{'name':'A','center_eV':530.8}, {'name':'B','center_eV':532.4,'role':'target'},
              {'name':'C','center_eV':535.5}]
    result = analyze(client, study, 'o1s', {'state_priors':priors, 'shape':'Gaussian',
                     'background':'Linear', 'window_max':534, 'energy_shifts':{'control':.2}})['result']
    space = result['model_space']['pruning']
    assert (space['prior'], space['constrained'], space['feasible']) == (294, 49, 3)
    assert result['search']['single_spectrum_fits'] == 4
    assert len({c['id'] for c in result['candidates']}) == 3
    assert all(c['fits']['control']['hypotheses']==['A'] for c in result['candidates'])
    assert {tuple(c['fits']['target']['hypotheses']) for c in result['candidates']} == {('A',),('B',),('A','B')}
    assert all(c['status'] != 'supported' for c in result['claims'])


def test_missing_companion_is_specific_to_each_role():
    x = np.linspace(929,937,100)
    curve = {'data':{'x':x.tolist(),'y':np.exp(-(x-933)**2).tolist()}}
    study = {'question':'铜膜变化', 'labels':{'control':'原片','target':'改性片'}, 'samples':[],
             'regions':[{'key':'cu2p','label':'Cu 2p','spectra':{'control':curve,'target':curve}},
                        {'key':'culmm','label':'Cu LMM','spectra':{'control':curve}}]}
    plan = plan_for_study(study)
    messages = [s for s in plan['missing_evidence'] if 'Cu LMM' in s]
    assert len(messages)==1 and '改性片' in messages[0] and '原片' not in messages[0]
    study['regions'][1]['spectra']['target'] = curve
    assert not any('Cu LMM' in s for s in plan_for_study(study)['missing_evidence'])


def test_weak_real_spectra_keep_observations_and_skip_affected_fits(client):
    study = open_case(client, 'wzr-1-buried-pvk')
    single = analyze(client, study, 's2s')['result']
    assert single['search']['stop_reason']=='weak_signal'
    assert single['quality'] and not single['shortlist'] and not single['candidates']
    pair = analyze(client, study, 'i3d', {'component_count':1,'shape':'Gaussian','background':'Linear'})['result']
    assert len(pair['blocked_roles']) == 1
    assert pair['blocked_roles'][0] not in pair['candidates'][0]['fits']
    assert pair['comparisons'] == [] and pair['computation_status']=='partial'


def test_expert_choice_recalculates_paired_reference_fractions():
    roles = ('control','target')
    region = {'key':'si2p','label':'Si 2p','spectra':{r:{'acquisition':{'pass_energy_eV':20}} for r in roles}}
    study = {'samples':[{'id':r,'role':r,'energy_reference':{'status':'known','value':'lab'}} for r in roles],
             'regions':[region], 'relationships':[{'control_id':'control','target_id':'target'}],
             'labels':{r:r for r in roles}}

    def candidate(name, delta, fractions):
        fits = {role:{'groups':[{'template_index':i,'fraction_percent':fraction}
                                for i, fraction in enumerate([100-value,value])]}
                for role, value in zip(roles, fractions)}
        return {'id':name,'eligibility':'eligible','delta_aicc':delta,'fits':fits}

    result = {'region':'si2p','candidates':[candidate('first',0,[15,20]),candidate('second',4,[20,12])],
              'recommended_id':'first','alternative_ids':['second'],'identifiable':True,'warnings':[],
              'model_space':{'reference_snapshot':{'states':[{'label':'Si'},{'label':'oxide'}]}},'search':{}}
    interpret(study, region, result, [])
    assert result['comparisons'][1]['delta_percentage_points']==5
    interpret(study, region, result, [], decision={'status':'accepted','candidate_id':'second','basis':'test'})
    assert result['comparisons'][1]['delta_percentage_points']==-8
    assert result['comparisons'][1]['model_sensitivity_range_pp']==[-8,5]


def test_expert_choice_changes_interpretation_reports_workflow_and_csv_without_refit(client):
    study = study_and_spectrum(client)['id']
    base = '/api/xps/studies/'+study
    parent = completed(client, client.post(base+'/rounds', json={'region':'o1s',
        'constraints':{'component_count':1,'shape':'Gaussian'}}).json()['id'])
    result = parent['result']
    assert result['decision']['status']=='pending'
    assert result['shortlist'] == [result['recommended_id']]
    alternate = next(c for c in result['candidates'] if c['eligibility']=='eligible' and c['id']!=result['recommended_id'])
    url = '/api/xps/rounds/'+parent['id']+'/feedback'
    payload = {'confirmed':True,'basis':'实测背景支持该模型','decision':{'status':'accepted','candidate_id':'unknown'}}
    assert client.post(url,json=payload).status_code==422
    payload['decision']['candidate_id'] = alternate['id']
    payload['evidence'] = [{'id':'obs','kind':'assignment','source':'lab','applicability':'sample',
                            'statement':'待校准','sample_id':'s1','region':'o1s','group_index':0,
                            'candidate_ids':[alternate['id']],'confirmed':True}]
    child = completed(client,client.post(url,json=payload).json()['id'])
    selected = child['result']
    assert selected['analysis_id']==alternate['id'] and selected['recommended_id']==result['recommended_id']
    assert selected['claims'][0]['evidence_ids']==['obs']
    assert selected['claims'][0]['status']=='insufficient'
    assert child['progress']['single_spectrum_fits']==0
    assert client.get('/api/xps/rounds/'+parent['id']).json()['result']==result
    export = '/api/xps/rounds/'+child['id']+'/export?format=csv'
    assert client.get(export).text==client.get(export+'&candidate_id='+alternate['id']).text
    workflow = client.post(base+'/workflows', json={'run_ids':[child['id']]}).json()['workflow']
    assert workflow['region_results'][0]['analysis_id']==alternate['id']
    packet = evidence_packet(study,AssistantInput(workflow_id=workflow['id']))
    assert packet['runs'][0]['selected_candidate_id']==alternate['id']
    assert payload['basis'] in fitting_section(packet)


@pytest.mark.parametrize('mode', ['signal_only','deferred'])
def test_opt_out_never_falls_back_to_numeric_winner(client, mode):
    study = study_and_spectrum(client)['id']
    parent = completed(client, client.post(f'/api/xps/studies/{study}/rounds', json={
        'region':'o1s','constraints':{'component_count':1,'shape':'Gaussian','background':'Linear'}}).json()['id'])
    child = completed(client,client.post('/api/xps/rounds/'+parent['id']+'/feedback', json={
        'confirmed':True,'basis':'需独立测点','decision':{'status':mode}}).json()['id'])
    assert child['result']['analysis_id'] is None and not child['result']['comparisons']
    packet = evidence_packet(study,AssistantInput())
    assert packet['runs'][0]['selected_candidate_id'] is None and packet['runs'][0]['candidates']==[]
    section = fitting_section(packet)
    assert '需独立测点' in section and '组分参数' not in section
    assert ('线性扣背景净积分' in section) == (mode=='signal_only')


def test_signal_only_bypasses_solver_and_revision_freezes_the_report(client, monkeypatch):
    from app import xps_api
    from app.xps import workflow
    identifier = study_and_spectrum(client)['id']
    study = xps_api.get_study(identifier)
    def unexpected(*args):
        pytest.fail('④→⑧ must not start a numerical search')
    monkeypatch.setattr(xps_api, 'fit_region', unexpected)
    batch = workflow.execute(study,goal='signal_only')
    w = batch['workflow']
    assert [t['node'] for t in w['steps']]==[1,2,3,4,8,9]
    assert not batch['runs']
    assert [v['regions']['o1s']['method'] for v in w['proposals']]==['峰位','净面积']
    url = f"/api/xps/studies/{identifier}/workflows/{w['id']}/decision"
    assert client.post(url,json={'proposal_id':'P3','basis':'无此方案'}).status_code==422
    done = client.post(url,json={'proposal_id':'P2','basis':'仅采纳端点积分'}).json()
    assert done['parent_id']==w['id']
    old = xps_api.get_study(identifier)['workflows'][0]
    assert old['decision']['status']=='pending'
    packet = evidence_packet(identifier,AssistantInput(workflow_id=done['id']))
    md = fitting_section(packet)
    assert not packet['runs'] and '仅采纳端点积分' in md and '净面积' in md and 'P1' not in md
    deferred = client.post(url,json={'basis':'需重新采集'}).json()
    packet = evidence_packet(identifier,AssistantInput(workflow_id=deferred['id']))
    assert not packet['study_selection']['proposals']
    assert '需重新采集' in fitting_section(packet)


def test_agent_actions_are_bounded_and_cannot_supply_evidence(client, monkeypatch):
    from app import xps_api
    from app.xps import assistant, workflow
    study = xps_api.get_study(study_and_spectrum(client)['id'])
    study['runs'].append({'previous':'do not send'})
    study['historical_fits'] = ['do not send']
    def mock(system, data, key):
        assert 'do not send' not in str(data) and 'runs' not in data
        assert key=='local-test'
        return {'priority':['unmeasured','o1s'],'reason':'test','starts':{'o1s':[1,531,9999]},
                'conclusion':'forbidden','evidence':['forbidden']}, {'model':'mock'}
    monkeypatch.setattr(assistant,'deepseek_json',mock)
    flow = workflow.search(study,adviser=workflow.advise('local-test'))
    assert flow.advice['priority']==['o1s']
    assert flow.attempts['o1s'][0]['constraints']['initial_centers']==[531]
    assert flow.proposals and 'forbidden' not in str(flow.proposals)
    assert all(p['status']=='observations_only' for p in flow.proposals)


def test_backtrack_changes_solver_arguments_and_selected_report(client):
    from app import xps_api
    from app.xps import workflow
    study = xps_api.get_study(study_and_spectrum(client)['id'])
    calls = []
    def solve(region,curves,hints):
        calls.append((hints['background'],hints['shape']))
        result = xps_api.fit_region(region,curves,hints)
        if len(calls)==1:
            result['recommended_id'] = None
            for c in result['candidates']:
                c.update(eligibility='review_required',reasons=['残差有结构'])
        return result
    flow = workflow.search(study,solve=solve)
    assert calls[:2]==[('auto','auto'),('Tougaard','auto')]
    assert (7,4) in [(t['node'],t['next']) for t in flow.trace]
    batch = workflow.execute(study)
    w = batch['workflow']
    proposal = next(p for p in w['proposals'] if p['regions']['o1s']['candidate_id'])
    revision = workflow.decide(study,w['id'],workflow.Choice(proposal_id=proposal['id'],basis='有实验依据'))
    packet = evidence_packet(study['id'],AssistantInput(workflow_id=revision['id']))
    assert not packet['runs'] and packet['study_selection']['proposals']==[proposal]
    assert '组分份额' in fitting_section(packet) and '有实验依据' in fitting_section(packet)


def test_rsf_and_scale_are_required_for_atomic_percent():
    from app.xps.strategies import atomic_percent
    regions = [{'key':key,'spectra':{'control':{'acquisition':{'rsf':factor,'quant_scale':'same'}}}}
               for key,factor in [('o1s',2.),('c1s',1.)]]
    signals = {d['key']:{'control':{'area_range':[9,11],'area':10}} for d in regions}
    rows = atomic_percent(regions,signals)
    assert rows[0]['percent']==pytest.approx({'O':100/3,'C':200/3})
    regions[1]['spectra']['control']['acquisition'].pop('rsf')
    assert not atomic_percent(regions,signals)


def test_conditional_direction_requires_independent_assignments_and_calibration(monkeypatch):
    from app import xps_api, xps_fitting
    from app.xps import workflow
    monkeypatch.setitem(xps_fitting.MODELS,'two-lines',dict(shape='Gaussian',source='lab',
        states=[dict(label=label,peaks=[[energy,1.,1.,0.]]) for label,energy in [('A',530),('B',533)]]))
    x = np.linspace(524,540,321)
    roles = ('control','target')
    study = dict(samples=[],relationships=[{'control_id':'control','target_id':'target'}],
                 evidence=[],labels={r:r for r in roles},regions=[])
    spectra = {}
    rng = np.random.default_rng(1)
    for role,b in zip(roles,(.2,.5)):
        study['samples'].append(dict(id=role,role=role,energy_reference={'status':'known','value':'standard'}))
        y = 100+rng.normal(0,.3,len(x))
        for j,(position,weight) in enumerate([(530,1-b),(533,b)]):
            y += weight*1000*xps_fitting.area_peak(x,position,1.,'Gaussian',0.)
            study['evidence'].append(dict(id=f'{role}{j}',kind='assignment',source='independent test',
                applicability='test',region='o1s',sample_id=role,group_index=j,statement='confirmed',confirmed=True))
        spectra[role] = dict(data=dict(x=x.tolist(),y=y.tolist()),acquisition={'pass_energy_eV':20})
    study['regions'] = [dict(key='o1s',label='O 1s',spectra=spectra,reference_model='two-lines')]
    args = {'o1s':xps_api.Constraints(component_count=2,background='Linear').model_dump()}
    flow = workflow.search(study,constraints=args)
    assert flow.proposals[0]['status']=='conditional'
    assert any('模型敏感范围' in note for note in flow.proposals[0]['checks'])
    study['samples'][1]['energy_reference']['status']='unknown'
    limited = workflow.search(study,constraints=args)
    assert all(p['status']=='observations_only' for p in limited.proposals)


def test_marker_transfer_prunes_boundary_copy_and_checks_repeated_signal():
    from app.xps.paired import assess
    x = np.linspace(0,20,401)
    def profile(center):
        return 4000*np.exp(-((x-center)/.6)**2)
    def pair(center,weight,extra):
        y = profile(center)
        target = (1-weight)*y+weight*profile(center+1.4)
        if extra:
            target = .92*target+.08*((1-weight)*profile(center+2)+weight*profile(center+3.4))
        return {r:dict(x=x,y=v+120) for r,v in [('control',y),('target',target)]}
    obs = {'O 1s':{r:dict(acquisition=dict(marker='一种氧环境')) for r in ('control','target')}}
    pairs = {'O 1s':pair(8,.2,False),'S 2p':pair(7,.2,False)}
    assert assess(obs,pairs,{})['status']=='unresolved'
    for suffix,w in [('',.2),('-repeat',.1)]:
        pairs['O 1s'+suffix] = pair(8,w,False)
        pairs['S 2p'+suffix] = pair(7,w,True)
    result = assess(obs,pairs,{})
    assert result['status']=='conditional_signal'
    assert all(row['extra']['copy'][0]==pytest.approx(.08,abs=.005) for row in result['parameters']['rounds'])


def test_no_charge_inference_from_missing_marker_or_missing_pair():
    from app.xps.paired import assess
    assert assess({'Pb 4f':{'control':{}},'I 3d':{'target':{}}},{},{}) is None
    assert assess({'Cu 2p3/2':{}},{},{})['status']=='insufficient'


def test_joint_multiplet_change_and_null_share_the_same_spectral_basis():
    from app.xps.joint import fit,channel,envelope,contrast
    from app.xps.envelopes import FAMILIES
    x=np.linspace(700,740,401)
    f=FAMILIES['fe2p']
    a,b=[envelope(x,f,g,None,0.,1.,.25,0.,.1,0.) for g in [0,1]]
    rng=np.random.default_rng(88)
    for change in (.16,0.):
        curves={}
        for role,q in [('control',.32),('target',.32+change)]:
            counts=250+40000*((1-q)*a+q*b)
            curves[role]=dict(x=x,y=rng.poisson(counts))
        scans=[channel('fe2p',curves,{},None)]
        model=fit(scans,3.)
        null=fit(scans,3.,equal=True)
        trial=contrast(scans,model)
        assert model['delta']==pytest.approx(100*change,abs=2.)
        assert trial['delta']==pytest.approx(100*change,abs=3.)
        assert null['delta']==0
        if change:
            assert null['rss']>model['rss'] and trial['gain']>0
        else:
            assert abs(trial['delta'])<3*trial['se']


def test_joint_skips_mismatched_exposure_and_missing_auger():
    from app.xps.joint import solve
    def forbidden(*_):
        pytest.fail('Blocked scans must not reach solver')
    obs={'Pb 4f':{r:dict(snr=20,acquisition=dict(intensity_unit='counts',exposure_start=i))
                  for i,r in enumerate(('control','target'))}}
    assert solve('pb4f',obs,{},forbidden) is None
    assert solve('culmm',obs,{},forbidden) is None
