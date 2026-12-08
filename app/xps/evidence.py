"""Conservative claims from explicit facts; absent facts stay unknown."""
from .selection import digest


def claims_for(study, result, evidence, companion_results=None):
    claims = []
    selected = next((c for c in result['candidates'] if c['id'] == result.get('recommended_id')), None)
    if selected is None:
        return [{'id': 'no-qualified-model', 'status':'insufficient', 'statement':result['no_recommendation_reason'], 'evidence_ids':[]}]
    for role, fit in selected['fits'].items():
        sample = next((s for s in study.get('samples', []) if s.get('role') == role), {})
        for i, group in enumerate(fit['groups']):
            applicable = [e for e in evidence if e.get('confirmed') and e.get('region') == result['region']
                          and e.get('sample_id') == sample.get('id') and e.get('group_index') == i
                          and e.get('kind') == 'assignment' and e.get('source') and e.get('applicability')
                          and (not e.get('candidate_ids') or selected['id'] in e['candidate_ids'])]
            calibrated = sample.get('energy_reference', {}).get('status') == 'known'
            missing_regions = sorted({r for e in applicable for r in e.get('required_regions', [])
                                      if not (companion_results or {}).get(r, {}).get('evidence_supported')})
            supported = bool(applicable and calibrated and not missing_regions and result.get('identifiable') is not False)
            claims.append({'id':digest([role, i, selected['id']])[:16], 'sample_id':sample.get('id'),
                           'region':result['region'], 'candidate_ids':[selected['id']],
                           'status':'unidentifiable' if result.get('identifiable') is False else 'supported' if supported else 'insufficient',
                           'statement': applicable[0]['statement'] if supported else f'{role}：匿名谱学组分 {i+1}；化学归属待核验',
                           'evidence_ids':[e['id'] for e in applicable],
                           'missing':[] if supported else ['适用的归属证据和已知能量参考']+['需质量合格且有支持证据的配套谱区：'+r for r in missing_regions],
                           'area_fraction_percent':group['fraction_percent']})
    return claims


def comparison_gate(study, region):
    if not study.get('relationships'):
        return False, '未确认配对关系'
    pair = [s for s in study.get('samples', []) if s.get('role') in ('control', 'target')]
    if len(pair) != 2 or any(s.get('energy_reference', {}).get('status') != 'known' for s in pair):
        return False, '配对样品的能量参考未知'
    settings = [region['spectra'].get(r, {}).get('acquisition', {}) for r in ('control', 'target')]
    for field in ('pass_energy_eV',):
        if any(s.get(field) is None for s in settings) or settings[0][field] != settings[1][field]:
            return False, '采集条件缺失或不一致'
    return True, None
