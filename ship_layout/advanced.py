"""Classical comparators for the civilian finite-grid benchmark.

Both methods use the same candidate domain and independent validator as R0.
Optional dependencies are imported only when their solver is requested.
"""
from dataclasses import dataclass
from math import floor, isfinite
from time import perf_counter

from .model import distances
from .search import _domain, insert
from .validator import objectives


@dataclass(frozen=True)
class AdvancedResult:
    method: str
    status: str
    elapsed_s: float
    budget: dict
    work: dict
    archive: tuple
    first_feasible_s: float | None = None


def domains(s):
    return {r.id: list(_domain(s, r)) for r in s.rooms}


def compatible(s, p, mask, border, q, qmask):
    if mask & qmask:
        return False
    edge = tuple(sorted((p.room_id, q.room_id)))
    touches = bool(border & qmask)
    return not ((edge in s.required and not touches) or
                (edge in s.forbidden and touches))


def solve_cp_sat(s, seconds=10.0, seed=0, *, fixed=(), scalar=False, constraints=None,on_incumbent=None):
    """Enumerate the discrete Pareto front via lexicographic epsilon cuts.

    COMPLETE certifies the front only for this finite model. Timeout/unknown
    returns a validated partial archive, never an infeasibility certificate.
    """
    from ortools.sat.python import cp_model

    if not isfinite(seconds) or seconds <= 0:
        raise ValueError("seconds must be finite and positive")
    if type(seed) is not int or not 0 <= seed <= 2**31-1:
        raise ValueError("seed must be a nonnegative signed 32-bit integer")
    if constraints is not None and constraints.scenario!=s:
        raise ValueError('engineering constraints/scenario mismatch')
    fixed=tuple(fixed)
    fixed_by_id={p.room_id:p for p in fixed}
    if len(fixed_by_id)!=len(fixed) or not set(fixed_by_id)<={r.id for r in s.rooms}:
        raise ValueError('invalid fixed room identifiers')
    start = perf_counter()
    ds = {}
    archive = {}
    first = None
    solves = branches = conflicts = incumbents = 0

    def result(status):
        return AdvancedResult("cp_sat", status, perf_counter()-start,
                              {"seconds": seconds, "seed": seed, "workers": 1, "scalar":scalar, "fixed_count":len(fixed)},
                              {"solver_calls": solves, "branches": branches,
                               "conflicts": conflicts, "validated_incumbents": incumbents},
                              tuple(sorted(archive.items())),first)

    for r in s.rooms:
        d=[]
        for item in _domain(s,r):
            if perf_counter()-start>=seconds:
                return result('TIME_LIMIT')
            if (r.id not in fixed_by_id or item[0]==fixed_by_id[r.id]) and (constraints is None or constraints.accepts(item[0])):
                d.append(item)
        ds[r.id]=d
        if perf_counter()-start>=seconds:
            return result('TIME_LIMIT')
    if not all(ds.values()):
        return result("COMPLETE")
    model = cp_model.CpModel()
    idx, xs, ys, xe, ye, areas, doors = {}, {}, {}, {}, {}, {}, {}
    xi, yi = [], []
    corridor = sorted(s.corridor)
    cell_id = {c: i for i, c in enumerate(corridor)}
    n = len(corridor)
    area_bound = s.width*s.height
    max_access = sum(w for _, _, w in s.relations)*(n-1)
    if max_access*(area_bound+1)+(max_access+1)*area_bound >= 2**61:
        raise ValueError("objective exceeds safe CP-SAT integer range")

    for rid, d in ds.items():
        if perf_counter()-start >= seconds:
            return result("TIME_LIMIT")
        ps = [p for p, _, _ in d]
        idx[rid] = model.new_int_var(0, len(ps)-1, f"choice_{rid}")
        def element(values, label):
            v = model.new_int_var(min(values), max(values), f"{label}_{rid}")
            model.add_element(idx[rid], values, v)
            return v
        xs[rid] = element([p.x for p in ps], "x")
        ys[rid] = element([p.y for p in ps], "y")
        w = element([p.w for p in ps], "w")
        h = element([p.h for p in ps], "h")
        xe[rid] = element([p.x+p.w for p in ps], "xe")
        ye[rid] = element([p.y+p.h for p in ps], "ye")
        areas[rid] = element([p.w*p.h for p in ps], "area")
        doors[rid] = element([cell_id[p.access] for p in ps], "door")
        xi.append(model.new_interval_var(xs[rid], w, xe[rid], f"ix_{rid}"))
        yi.append(model.new_interval_var(ys[rid], h, ye[rid], f"iy_{rid}"))
    model.add_no_overlap_2d(xi, yi)

    for a,b in sorted(s.required|s.forbidden):
        allowed = []
        for i,(p,mask,border) in enumerate(ds[a]):
            if perf_counter()-start >= seconds:
                return result("TIME_LIMIT")
            for j,(q,qmask,_) in enumerate(ds[b]):
                if compatible(s,p,mask,border,q,qmask):
                    allowed.append((i,j))
        if not allowed:
            return result("COMPLETE")
        model.add_allowed_assignments([idx[a],idx[b]], allowed)

    # Distances are corridor paths, not straight-line approximations.
    distance_table = []
    if any(w for _,_,w in s.relations):
        for source in corridor:
            if perf_counter()-start >= seconds:
                return result("TIME_LIMIT")
            dist = distances(s.corridor,source)
            distance_table.extend(dist[target] for target in corridor)
    terms=[]
    for a,b,w in s.relations:
        if w == 0:
            continue
        pair_index=model.new_int_var(0,n*n-1,f"pair_{a}_{b}")
        model.add(pair_index == n*doors[a]+doors[b])
        length=model.new_int_var(0,n-1,f"distance_{a}_{b}")
        model.add_element(pair_index,distance_table,length)
        terms.append(w*length)
    access=model.new_int_var(0,max_access,"access")
    model.add(access==sum(terms))
    xmin=model.new_int_var(0,s.width,"xmin")
    xmax=model.new_int_var(0,s.width,"xmax")
    ymin=model.new_int_var(0,s.height,"ymin")
    ymax=model.new_int_var(0,s.height,"ymax")
    model.add_min_equality(xmin,list(xs.values()))
    model.add_max_equality(xmax,list(xe.values()))
    model.add_min_equality(ymin,list(ys.values()))
    model.add_max_equality(ymax,list(ye.values()))
    bw=model.new_int_var(1,s.width,"bbox_width")
    bh=model.new_int_var(1,s.height,"bbox_height")
    box=model.new_int_var(1,area_bound,"bbox_area")
    gap=model.new_int_var(0,area_bound,"gap")
    model.add(bw==xmax-xmin)
    model.add(bh==ymax-ymin)
    model.add_multiplication_equality(box,[bw,bh])
    model.add(gap==box-sum(areas.values()))
    # Lexicographic objective; the multiplier exceeds the full range of gap.
    model.minimize((area_bound+1)*access+((max_access+1) if scalar else 1)*gap)

    class Observe(cp_model.CpSolverSolutionCallback):
        def on_solution_callback(self):
            nonlocal first,incumbents
            layout=tuple(sorted(ds[rid][self.value(var)][0] for rid,var in idx.items()))
            score=objectives(s,layout)
            if constraints is not None:
                constraints.validate(layout)
            if score!=(self.value(access),self.value(gap)):
                raise RuntimeError('CP-SAT callback and evaluator disagree')
            incumbents+=1
            if first is None:
                first=perf_counter()-start
            insert(archive,score,layout)
            if on_incumbent is not None and archive.get(score) is layout:
                on_incumbent(perf_counter()-start,score,layout)

    while True:
        remaining=seconds-(perf_counter()-start)
        if remaining<=0:
            return result("TIME_LIMIT")
        solver=cp_model.CpSolver()
        solver.parameters.max_time_in_seconds=remaining
        solver.parameters.num_search_workers=1
        solver.parameters.random_seed=seed
        status=solver.solve(model,Observe())
        solves+=1
        branches+=solver.num_branches
        conflicts+=solver.num_conflicts
        if status==cp_model.INFEASIBLE:
            return result("COMPLETE")
        if status==cp_model.MODEL_INVALID:
            raise RuntimeError("CP-SAT rejected model: "+model.validate())
        if status not in (cp_model.OPTIMAL,cp_model.FEASIBLE):
            return result("TIME_LIMIT")
        layout=tuple(sorted(ds[rid][solver.value(var)][0] for rid,var in idx.items()))
        score=objectives(s,layout)
        if constraints is not None:
            constraints.validate(layout)
        if score!=(solver.value(access),solver.value(gap)):
            raise RuntimeError("CP-SAT and independent evaluator disagree")
        if first is None:
            first=perf_counter()-start
            incumbents+=1
        insert(archive,score,layout)
        if on_incumbent is not None and archive.get(score) is layout:
            on_incumbent(perf_counter()-start,score,layout)
        if status!=cp_model.OPTIMAL:
            return result("TIME_LIMIT")
        if scalar or score[1]==0:
            return result("COMPLETE")
        model.add(gap<score[1])


def solve_nsga2(s, population=32, generations=20, seed=1, *, seconds=None, constraints=None,on_incumbent=None):
    """NSGA-II with continuous random-key encoding and greedy decoder.

    No optimality certificate. A failed decoder is not proof of infeasibility.
    Archives all valid evaluated candidates, not only the final population.
    """
    import numpy as np
    from pymoo.algorithms.moo.nsga2 import NSGA2
    from pymoo.core.problem import ElementwiseProblem
    from pymoo.optimize import minimize

    if type(population) is not int or population<4:
        raise ValueError("population must be integer >=4")
    if type(generations) is not int or generations<1:
        raise ValueError("generations must be positive integer")
    if type(seed) is not int or not 0 <= seed <= 2**32-1:
        raise ValueError("seed must be a nonnegative unsigned 32-bit integer")
    if seconds is not None and (not isfinite(seconds) or seconds<=0):
        raise ValueError('seconds must be finite and positive')
    if constraints is not None and constraints.scenario!=s:
        raise ValueError('engineering constraints/scenario mismatch')
    start=perf_counter()
    deadline=None if seconds is None else start+seconds
    def timed_out():
        return deadline is not None and perf_counter()>=deadline
    ds={}
    archive={}
    first=None
    evaluations=valid=failed=checks=0
    def result(status):
        return AdvancedResult("nsga2",status,perf_counter()-start,
                              {"population":population,"generations":generations,"seed":seed,"seconds":seconds},
                              {"evaluations":evaluations,"valid_decodes":valid,
                               "failed_decodes":failed,"placement_checks":checks},
                              tuple(sorted(archive.items())),first)
    class SetupDeadline(Exception):pass
    def setup_check():
        if timed_out():raise SetupDeadline
    for r in s.rooms:
        d=[]
        try:
            for item in _domain(s,r,setup_check):
                if timed_out():raise SetupDeadline
                if constraints is None or constraints.accepts(item[0]):d.append(item)
        except SetupDeadline:return result("TIME_LIMIT")
        # Domain generation above includes cooperative checks even for empty domains.
        ds[r.id]=d
        if timed_out():
            return result("TIME_LIMIT")
    order=sorted(ds,key=lambda rid:(len(ds[rid]),rid))
    if not all(ds.values()):
        return result("EMPTY_DOMAIN")
    penalty=(1+sum(w for _,_,w in s.relations)*(len(s.corridor)-1),1+s.width*s.height)

    class DeadlineReached(Exception):
        pass

    class LayoutProblem(ElementwiseProblem):
        def __init__(self):
            super().__init__(n_var=len(order),n_obj=2,n_ieq_constr=1,
                             xl=0.0,xu=1.0)
        def _evaluate(self,x,out,*args,**kwargs):
            nonlocal evaluations,valid,failed,checks,first
            if timed_out():
                raise DeadlineReached
            evaluations+=1
            chosen=[]
            for key,rid in zip(x,order):
                domain=ds[rid]
                offset=min(len(domain)-1,max(0,floor(float(key)*len(domain))))
                for step in range(len(domain)):
                    if step%256==0 and timed_out():raise DeadlineReached
                    p,mask,border=domain[(offset+step)%len(domain)]
                    checks+=1
                    if all(compatible(s,p,mask,border,q,qmask)
                           for q,qmask,_ in chosen):
                        chosen.append((p,mask,border))
                        break
                else:
                    failed+=1
                    out["F"]=np.asarray(penalty,dtype=float)
                    out["G"]=np.asarray([len(order)-len(chosen)],dtype=float)
                    return
            layout=tuple(sorted(p for p,_,_ in chosen))
            score=objectives(s,layout)
            if constraints is not None:
                constraints.validate(layout)
            valid+=1
            if first is None:
                first=perf_counter()-start
            insert(archive,score,layout)
            if on_incumbent is not None and archive.get(score) is layout:
                on_incumbent(perf_counter()-start,score,layout)
            out["F"]=np.asarray(score,dtype=float)
            out["G"]=np.asarray([0.0])
    algorithm=NSGA2(pop_size=population,eliminate_duplicates=False)
    try:
        minimize(LayoutProblem(),algorithm,("n_gen",generations),seed=seed,verbose=False)
    except DeadlineReached:
        return result("TIME_LIMIT")
    return result("GENERATION_LIMIT")
