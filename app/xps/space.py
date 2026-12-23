"""Discrete hypotheses are resolved before continuous least-squares fitting."""
from itertools import combinations, product
from math import prod


def build_space(spec, reference, prepared, hints):
    priors = hints.get('state_priors', [])
    if priors:
        if reference or hints.get('centers') or hints.get('initial_centers') or any(hints.get('centers_by_role', {}).values()):
            raise ValueError('可选环境先验仅用于通用峰组，请清空固定峰位和额外初值')
        if len({p['name'] for p in priors}) != len(priors):
            raise ValueError('候选环境名称不能重复')
    roles = [r for r in prepared if r in ('control', 'target')] or list(prepared)
    states = reference['states'] if reference else priors
    shapes = [reference['shape']] if reference else ['Pseudo-Voigt', 'Gaussian']
    if hints.get('shape', 'auto') != 'auto':
        if reference:
            raise ValueError('参考包络保留来源声明的峰形；更换峰形请切换通用峰组模型')
        if hints['shape'] not in shapes:
            shapes.append(hints['shape'])
    backgrounds = ['Linear', 'Shirley', 'Constant']
    if hints.get('background') == 'Tougaard':
        backgrounds.append('Tougaard')
    centers, choices, fixed_counts, removed = {}, {}, {}, []
    for role, data in prepared.items():
        centers[role] = hints.get('centers_by_role', {}).get(role) or hints.get('centers') or []
        fixed = hints.get('component_counts', {}).get(role) or len(centers[role]) or hints.get('component_count')
        fixed_counts[role] = fixed
        if centers[role] and fixed != len(centers[role]):
            raise ValueError('自定义峰位数量需要与该样品的组分数一致')
        if fixed and states and fixed > len(states):
            raise ValueError('组分数超过所选模型的候选环境数量')
        counts = range(1, (len(states) if states else max(3, fixed or 0))+1)
        choices[role] = [(n, subset) for n in counts
                         for subset in (combinations(range(len(states)), n) if states else [None])]
    def size():
        return len(backgrounds)*len(shapes)*prod(len(choices[r]) for r in roles)

    prior_count = size()
    if hints.get('background', 'auto') != 'auto':
        backgrounds = [hints['background']]
    if hints.get('shape', 'auto') != 'auto':
        shapes = [hints['shape']]
    for role, fixed in fixed_counts.items():
        if fixed:
            choices[role] = [option for option in choices[role] if option[0] == fixed]
        if len(hints.get('initial_centers', [])) > max(n for n, _ in choices[role]):
            raise ValueError(f'{role} 的初始峰位数量超过可搜索的峰组数')
    constrained = size()
    for role, data in prepared.items():
        if priors:
            lo = max(data['x'][0], spec['bounds'][0])
            hi = min(data['x'][-1]-spec['split'], spec['bounds'][1])
            tolerance = hints.get('center_tolerance', .25)
            allowed = set()
            for i, state in enumerate(priors):
                center = state['center_eV']
                if state.get('role') and state['role'] != role:
                    removed.append(f"{role} · {state['name']} 不适用于该样品")
                elif max(lo, center-tolerance) >= min(hi, center+tolerance):
                    removed.append(f"{role} · {state['name']} 峰位与有效主支窗口无交集")
                else:
                    allowed.add(i)
            choices[role] = [(n, s) for n, s in choices[role] if allowed.issuperset(s)]
            if not choices[role]:
                raise ValueError(f'{role} 无可行的环境组合，请核对适用样品、峰组数、能量校正和窗口')
        if reference:
            # Equal envelopes at a fixed count define the same numerical problem.
            unique = {}
            for n, subset in choices[role]:
                peaks = tuple(tuple(map(tuple, states[i]['peaks'])) for i in subset)
                if peaks in unique:
                    removed.append(f'{role} · 合并峰形参数完全相同的 {n} 组分参考组合')
                else:
                    unique[peaks] = (n, subset)
            choices[role] = list(unique.values())
    specifications = list(product(range(len(backgrounds)), range(len(shapes)),
                                  *(range(len(choices[r])) for r in roles)))
    trace = {'prior': prior_count, 'constrained': constrained, 'feasible': size(),
             'excluded': removed, 'compared_roles': roles}
    return backgrounds, shapes, centers, choices, specifications, trace
