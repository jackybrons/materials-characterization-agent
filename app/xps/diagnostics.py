"""Numerical eligibility is independent from chemical evidence."""
import math


def aicc(rss, n, model_parameters):
    # The estimated Gaussian noise variance is an additional parameter.
    p = model_parameters + 1
    if n <= p + 1:
        return None, 'AICc要求 n > p + 1（p包含估计的噪声方差）'
    if not math.isfinite(rss) or rss < 0:
        return None, '残差平方和无效'
    value = n * math.log(max(rss / n, 1e-300)) + 2*p + 2*p*(p+1)/(n-p-1)
    return value, None


def diagnose(fit):
    metrics = fit['metrics']
    reasons = []
    if not metrics['converged']:
        reasons.append('所有初值均未收敛')
    if metrics['aicc'] is None:
        reasons.append(metrics.get('score_error') or '不可评分')
    if not all(math.isfinite(metrics[k]) for k in ('r2', 'rmse')):
        reasons.append('计算结果不是有限值')
    if reasons:
        return {'status': 'failed', 'reasons': reasons}
    review = list(fit['warnings'])
    return {'status': 'review_required' if review else 'eligible', 'reasons': review}
