"""Stable model identity and eligibility-aware selection."""
import hashlib
import json


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False).encode('utf-8')).hexdigest()


def select(candidates):
    for candidate in candidates:
        structure = {k: candidate[k] for k in ('background', 'shape', 'component_counts')}
        structure['templates'] = {r: [g['template_index'] for g in f['groups']]
                                  for r, f in candidate['fits'].items()}
        candidate['id'] = 'M-' + digest(structure)[:12]
        # An independently fitted reference does not affect paired selection.
        roles = [r for r in candidate['fits'] if r in ('control', 'target')] or list(candidate['fits'])
        statuses = [candidate['fits'][r]['eligibility']['status'] for r in roles]
        candidate['eligibility'] = ('failed' if 'failed' in statuses else
                                    'review_required' if 'review_required' in statuses else 'eligible')
        candidate['reasons'] = list(dict.fromkeys(reason for r in roles
                                    for reason in candidate['fits'][r]['eligibility']['reasons']))
    candidates.sort(key=lambda c: (c['eligibility'] != 'eligible', c['score'] is None,
                                   c['score'] if c['score'] is not None else 0, c['id']))
    qualified = [c for c in candidates if c['eligibility'] == 'eligible']
    best = qualified[0] if qualified else None
    for candidate in candidates:
        candidate['delta_aicc'] = (candidate['score'] - best['score']
                                  if best and candidate['score'] is not None else None)
    alternatives, seen = [], set()
    for c in qualified[1:]:
        signature = digest({'counts':c['component_counts'],
                            'states':{r:[g['template_index'] for g in f['groups']] for r,f in c['fits'].items()}})
        if c['delta_aicc'] <= 10 and signature not in seen:
            alternatives.append(c['id'])
            seen.add(signature)
    return best, alternatives
