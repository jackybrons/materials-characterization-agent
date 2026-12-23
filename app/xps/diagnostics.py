"""Numerical eligibility is independent from chemical evidence."""
import math

import numpy as np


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


def measure(curve):
    x, y = (np.asarray(curve[k]) for k in ('x','y'))
    n = max(3,len(x)//10)
    edges = np.r_[0:n,len(x)-n:len(x)]
    net = y - np.polyval(np.polyfit(x[edges], y[edges], 1), x)
    noise = np.std(net[edges], ddof=1)
    peak = int(np.argmax(net))
    return {'window_eV':[float(x[0]),float(x[-1])], 'maximum_eV':float(x[peak]),
            'net_height':float(net[peak]), 'snr':round(float(net[peak]/noise),2) if noise else None,
            'net_area':float(np.trapezoid(net,x))}


def weak_signal(stats):
    if stats['snr'] is None:
        return stats['net_height'] <= 0
    return stats['snr'] < 5
