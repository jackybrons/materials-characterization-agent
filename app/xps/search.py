"""Enumeration and Monte Carlo scheduling over a shared partial-model DAG."""
import math
import random
import time
from contextvars import ContextVar

from pydantic import Field
from typing import Literal
from .schemas import StrictModel
from .solver import Cancelled, BudgetExhausted


class SearchConfig(StrictModel):
    strategy: Literal['enumeration', 'mcts'] = 'enumeration'
    single_fit_budget: int | None = Field(default=None, ge=1, le=100000)
    time_budget_seconds: float | None = Field(default=None, gt=0, le=86400)
    seed: int = 0
    exploration: float = Field(default=1.4, ge=0, le=10)
    reward_scale: float = Field(default=1000, gt=0)


search_context = ContextVar('xps_search', default=None)


def search_models(specifications, evaluate):
    context = search_context.get()
    config, checkpoint = context if context else (SearchConfig(), lambda candidate:None)
    rng = random.Random(config.seed)
    start = time.monotonic()
    remaining = set(range(len(specifications)))
    nodes, edges, results = {}, {}, []
    stop_reason = 'exhausted'
    while remaining:
        if config.time_budget_seconds and time.monotonic()-start >= config.time_budget_seconds:
            stop_reason = 'time_budget'
            break
        path, state = [], ()
        possible = sorted(remaining)
        if config.strategy == 'mcts':
            while len(state) < len(specifications[0]):
                fixed = dict(state)
                actions = sorted({(dimension, value) for i in possible
                                  for dimension,value in enumerate(specifications[i]) if dimension not in fixed})
                unvisited = [action for action in actions if (state,action) not in edges]
                if unvisited:
                    action = rng.choice(unvisited)
                else:
                    visits = nodes.get(state, [0,0])[0]
                    def ucb(action):
                        count,total = edges[(state,action)]
                        return total/count+config.exploration*math.sqrt(math.log(1+visits)/(1+count))
                    action = max(actions,key=ucb)
                child = tuple(sorted((*state,action)))
                path.append((state,action,child))
                state = child
                possible = [i for i in possible if specifications[i][action[0]] == action[1]]
        index = possible[0]
        try:
            candidate = evaluate(index, config.single_fit_budget)
        except BudgetExhausted:
            stop_reason = 'single_fit_budget'
            break
        except Cancelled:
            stop_reason = 'cancelled'
            break
        remaining.remove(index)
        results.append(candidate)
        checkpoint(candidate)
        score = candidate['score']
        valid = score is not None and all(f['eligibility']['status']=='eligible' for r,f in candidate['fits'].items() if r in ('control','target'))
        reward = .5*(1+math.tanh(-score/config.reward_scale)) if valid else 0.
        for parent,action,child in path:
            edge = edges.setdefault((parent,action), [0,0.])
            edge[0] += 1
            edge[1] += reward
            node = nodes.setdefault(parent,[0,0.])
            node[0] += 1
            node[1] += reward
        if path:
            leaf = nodes.setdefault(state,[0,0.])
            leaf[0] += 1
            leaf[1] += reward
    return results, {'strategy':config.strategy,'config':config.model_dump(),'total':len(specifications),
                     'computed':len(results),'uncomputed':len(remaining),'stop_reason':stop_reason,
                     'elapsed_seconds':time.monotonic()-start,'graph_nodes':len(nodes),'graph_edges':len(edges)}
