"""Per-worker cache, keyed by observations, model, bounds and solver version."""
from contextvars import ContextVar
import copy
from .selection import digest

cache_context = ContextVar('xps_fit_cache', default=None)
fit_budget_context = ContextVar('xps_fit_budget', default=None)


class Cancelled(Exception):
    pass


class BudgetExhausted(Exception):
    pass


def fit_cached(solve, *args):
    context = cache_context.get()
    if context is None:
        return solve(*args)
    repository, stop, progress = context
    if stop.is_set():
        raise Cancelled()
    cache_args = list(args)
    # The call already identifies the actual background, shape, count and data.
    # Selection controls and explanatory notes cannot change a single-model fit.
    bounds = {k:v for k,v in args[5].items() if k in (
        'centers', 'initial_centers', 'center_tolerance', 'fwhm_min', 'fwhm_max',
        'reference_width_min', 'reference_width_max')}
    cache_args[5] = bounds
    key = digest({'solver_version': 'bounded-ols-3', 'args': cache_args})
    fit = repository.get('fit_cache', key)
    hit = fit is not None
    if not hit:
        budget = fit_budget_context.get()
        if budget is not None:
            if budget['limit'] is not None and budget['used'] >= budget['limit']:
                raise BudgetExhausted()
            budget['used'] += 1
        fit = solve(*args)
        repository.put('fit_cache', key, None, fit)
    progress(hit)
    result = copy.deepcopy(fit)
    result['execution'] = {'cache_hit':hit,'optimization_starts':0 if hit else len(fit['metrics']['attempts'])}
    return result
