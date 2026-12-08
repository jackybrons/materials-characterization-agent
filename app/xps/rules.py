"""Small inspectable rules with explicit unknown outcomes."""
from .selection import digest


def evaluate_rules(study, region, constraints):
    rules = []
    for role, descriptor in region['spectra'].items():
        sample = next((s for s in study.get('samples', []) if s.get('role') == role), {})
        known = sample.get('energy_reference', {}).get('status') == 'known'
        rule = {'id':'energy-reference:'+role, 'scope':{'region':region['key'],'sample_id':sample.get('id')},
                'requires':['sample.energy_reference'], 'predicate':'status == known',
                'action':'allow conditional absolute-position assignment', 'source_ids':['input-contract:2026-12-08'],
                'confirmed':True,'outcome':'satisfied' if known else 'unknown'}
        rules.append(rule)
    rules.append({'id':'fwhm-bounds','scope':{'region':region['key']},
                  'requires':['fwhm_min','fwhm_max'],'predicate':'0 < lower < upper',
                  'action':'bounded optimization','source_ids':['expert-structured-constraints'],
                  'confirmed':True,'outcome':'satisfied' if 0 < constraints['fwhm_min'] < constraints['fwhm_max'] else 'violated'})
    return {'rules':rules, 'digest':digest(rules), 'conflicts':[r['id'] for r in rules if r['outcome']=='violated']}
