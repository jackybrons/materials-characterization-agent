"""Chemical hypotheses and bounded fits on measured survey points only."""
from itertools import combinations, product

import numpy as np
from fastapi import APIRouter, Header, HTTPException
from pydantic import Field, ValidationError, model_validator

from .. import xps_api as legacy
from ..xps_fitting import REGIONS, _fit_one
from .assistant import deepseek_json, literature_for
from .rounds import mutation_lock
from .schemas import StrictModel

router = APIRouter(prefix='/api/xps', tags=['全谱探索分峰'])


class RegionHint(StrictModel):
    region: str
    rationale: str = Field(min_length=1)
    centers: list[float] = Field(min_length=1, max_length=4)
    center_tolerance: float = Field(ge=.1, le=3)
    fwhm_min: float = Field(ge=.1, le=8)
    fwhm_max: float = Field(ge=.2, le=15)

    @model_validator(mode='after')
    def valid_bounds(self):
        if self.region not in REGIONS:
            raise ValueError('不支持的谱区')
        low, high = REGIONS[self.region]['bounds']
        if not all(low <= c <= high for c in self.centers) or len(set(self.centers)) != len(self.centers):
            raise ValueError('候选峰位超出谱区或重复')
        if self.fwhm_min >= self.fwhm_max:
            raise ValueError('峰宽上下限无效')
        return self


class SurveyPlan(StrictModel):
    regions: list[RegionHint]
    limitations: str = Field(min_length=1)

    @model_validator(mode='after')
    def unique_regions(self):
        if len({r.region for r in self.regions}) != len(self.regions):
            raise ValueError('谱区重复')
        return self


SYSTEM = """你是 XPS 全谱探索分峰的参数规划助手。只输出符合 schema 的 JSON。
根据样品组成、化学背景、处理和能量参考，选取有依据的支持谱区。多个样品取合理假设的并集。
每区列出 1–4 个可能化学环境的主峰结合能 centers（eV，必须在 bounds 内），
双峰只列低结合能分支，系统自动生成另一支。给出允许漂移 center_tolerance 和适合全谱的
FWHM 上下限 fwhm_min、fwhm_max（均为 eV）。rationale 说明假设、峰位和依据，
limitations 说明不确定性、未支持元素与缺失证据。无依据时 regions 可为空。
这些提示用于搜索，不得把假设写成观测、已确认物种或拟合结论。"""


def explore(curve, hint):
    spec = REGIONS[hint.region]
    low, high = spec['bounds']
    high += spec['split']
    x, y = np.asarray(curve['x']), np.asarray(curve['y'])
    # Keep enough baseline on either side for typical 0.8–1 eV survey grids.
    mask = (x >= low-8) & (x <= high+8)
    x, y = x[mask], y[mask]
    result = {'region': hint.region, 'points': len(x), 'candidates': [], 'best': None}
    if len(x) < 12 or x[0] >= low or x[-1] <= high:
        return dict(result, reason='采样点不足或未覆盖完整谱区及两侧背景')
    step = float(np.median(np.diff(x)))
    width = max(hint.fwhm_min, 2*step)
    result.update(step_eV=step, fwhm_min=width, window=[float(x[0]), float(x[-1])])
    if np.max(np.diff(x)) > 2*step or width >= hint.fwhm_max:
        return dict(result, reason='窗口有采样缺口或步长过大，无法满足峰宽约束')
    baseline = np.interp(x, [x[0], x[-1]], [np.median(y[:3]), np.median(y[-3:])])
    signal = y-baseline
    noise = np.median(np.abs(np.diff(signal)))
    if np.max(signal[(x >= low) & (x <= high)]) <= 3*noise:
        return dict(result, reason='未见高于局部噪声的明显信号')
    data = {'x': x.tolist(), 'y': y.tolist()}
    width_starts = [width + f*(hint.fwhm_max-width) for f in (.1, .65)]
    review = None
    for count in range(1, len(hint.centers)+1):
        # Two background terms, three parameters per group and estimated variance.
        if len(x) <= 3*count+4:
            break
        for centers in combinations(sorted(hint.centers), count):
            bounds = dict(centers=centers, center_tolerance=hint.center_tolerance,
                          fwhm_min=width, fwhm_max=hint.fwhm_max, width_starts=width_starts)
            for bg, shape in product(['Linear', 'Shirley', 'Constant'], ['Gaussian', 'Pseudo-Voigt', 'Lorentzian']):
                fit = _fit_one(data, hint.region, bg, shape, count, bounds)
                score = fit['metrics']['aicc']
                status = fit['eligibility']['status']
                if count > 1 and np.min(np.diff([g['center_eV'] for g in fit['groups']])) < step:
                    fit['warnings'].append('拟合峰间距小于采样步长')
                    if status == 'eligible':
                        status = 'review_required'
                candidate = dict(background=bg, shape=shape, centers=centers, aicc=score,
                                 status=status, warnings=fit['warnings'])
                result['candidates'].append(candidate)
                if status == 'eligible' and score is not None and (
                        result['best'] is None or score < result['best']['aicc']):
                    result['best'] = dict(candidate, groups=fit['groups'], plot=fit['plot'], metrics=fit['metrics'])
                elif status == 'review_required' and (review is None or score < review['aicc']):
                    review = dict(candidate, plot=fit['plot'])
    if not result['best']:
        result['review'] = review
        result['reason'] = '没有通过数值诊断的候选，请检查残差、能量参考或补测窄谱'
    return result


@router.post('/studies/{identifier}/survey-fit')
def survey_fit(identifier: str, x_deepseek_key: str | None = Header(default=None)):
    study = legacy.get_study(identifier)
    if not study.get('surveys'):
        raise HTTPException(422, '请先导入全谱')
    context = {k: study.get(k) for k in ('samples', 'relationships', 'scenario', 'question', 'notes')}
    if not (context['scenario'] or any(s.get('composition') for s in context['samples'])):
        raise HTTPException(422, '请先填写化学背景或样品组成')
    answer, config = deepseek_json(SYSTEM, dict(context=context, supported=REGIONS,
        literature=literature_for(set(REGIONS)), schema=SurveyPlan.model_json_schema()), x_deepseek_key)
    try:
        plan = SurveyPlan.model_validate(answer)
    except ValidationError as exc:
        raise HTTPException(502, 'DeepSeek 参数无法采用：'+str(exc)) from exc
    results = []
    for role, descriptor in study['surveys'].items():
        curve = descriptor.get('data') or legacy.read_curve(study['case_id'], descriptor)
        for hint in plan.regions:
            results.append(dict(role=role, **explore(curve, hint)))
    report = dict(model=config['model'], reasoning_effort=config['reasoning_effort'],
                  context=context, plan=plan.model_dump(), results=results)
    with mutation_lock:
        current = legacy.get_study(identifier)
        current['survey_fit'] = report
        legacy.save(current)
    return report
