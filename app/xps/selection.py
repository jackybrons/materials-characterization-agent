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
        if any('hypotheses' in f for f in candidate['fits'].values()):
            structure['hypotheses'] = {r: f['hypotheses'] for r, f in candidate['fits'].items()}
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
    return best, representatives(c for c in qualified if c['delta_aicc'] <= 10)[1:]


def representatives(candidates):
    # Keep one representative per chemical/structural interpretation.
    selected, seen = [], set()
    for c in candidates:
        signature = tuple(
            (role, tuple(fit.get('hypotheses', [])), tuple(g['template_index'] for g in fit['groups']))
            for role, fit in sorted(c['fits'].items()) if role != 'reference' or len(c['fits']) == 1)
        if signature not in seen:
            selected.append(c['id'])
            seen.add(signature)
        if len(selected) == 3:
            break
    return selected
