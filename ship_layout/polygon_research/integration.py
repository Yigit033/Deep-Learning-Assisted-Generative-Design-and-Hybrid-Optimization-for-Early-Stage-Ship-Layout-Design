"""Explicit opt-in API, versioned results, no model or real-data fallback."""
import hashlib, json
from time import monotonic
from .advanced_polygon import Compiled, exact_front, nsga2, budget

def run(project, *, backend, seconds=5, compile_seconds=30, seed=7):
    if backend not in ('cp_sat', 'highs_milp', 'reference_nsga2'):
        raise ValueError('unknown polygon backend')
    budget(seconds); budget(compile_seconds)
    if type(seed) is not int or not 0 <= seed <= 2**31-1:
        raise ValueError('invalid seed')
    if not isinstance(project, dict) or project.get('version')!='polygon-access-pilot-v2' or project.get('source_kind')!='declared_synthetic_research':
        raise ValueError('only declared synthetic polygon-access-pilot-v2 supported')
    payload=json.dumps(project, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    if backend=='cp_sat':
        from ortools.sat.python import cp_model
    t=monotonic(); c=Compiled(project, seconds=compile_seconds); compile_s=monotonic()-t
    t=monotonic()
    front, meta=(nsga2(c,seconds=seconds,seed=seed) if backend=='reference_nsga2' else exact_front(c,backend=backend,seconds=seconds))
    search_s=monotonic()-t; t=monotonic()
    designs=[c.certify(g) for _,g in sorted(front.items())]
    complete=meta['complete_finite_quantized_front']
    return {'version':'polygon-research-result-v1','input_sha256':hashlib.sha256(payload).hexdigest(),
            'verified_real_vessel':False,'training_eligible':False,'backend':backend,
            'status':('FINITE_FRONT_COMPLETE' if designs else 'FINITE_INFEASIBLE') if complete else ('PARTIAL_FEASIBLE' if designs else 'NO_FEASIBLE_FOUND'),
            'compile_s':compile_s,'search_s':search_s,'audit_s':monotonic()-t,'search_budget_s':seconds,
            'objective_contract':['weighted_door_route_mm','total_door_to_access_mm'],
            'meta':meta,'designs':designs}
