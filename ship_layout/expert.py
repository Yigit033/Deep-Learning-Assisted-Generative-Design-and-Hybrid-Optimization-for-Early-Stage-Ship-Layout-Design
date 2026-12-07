"""Deterministic forward-checking teacher for the civilian concept grid."""
from .advanced import compatible
from .metrics import reference_point
from .model import distances
from .validator import objectives

TEACHER_VERSION="mrv-forward-v1"


def rollout(s,ds,order,prefix,budget,*,constraints=None):
    """Budget counts attempted branches, not propagation checks.

    A COMPLETE result exhausts the remaining search. No feasible branch is
    discarded by heuristic ordering; an empty remaining domain is a sound cut.
    """
    if type(budget) is not int or budget<1:
        raise ValueError("budget must be a positive integer")
    if constraints is not None:
        if constraints.scenario!=s:
            raise ValueError('engineering constraints/scenario mismatch')
        ds={rid:[v for v in domain if constraints.accepts(v[0])] for rid,domain in ds.items()}
    attempts=valid=checks=cuts=0
    exhausted=False
    best=best_layout=None
    ref=reference_point(s)
    placed={v[0].room_id:v for v in prefix}
    if len(placed)!=len(prefix) or not set(placed)<=set(ds):
        raise ValueError("invalid prefix")
    degree={rid:sum(rid in edge for edge in s.required|s.forbidden) for rid in ds}
    weights={(a,b):w for a,b,w in s.relations}
    path={c:distances(s.corridor,c) for c in s.corridor}
    def cost(q):
        return q[0]*ref[1]+q[1]*ref[0]
    def allows(a,b):
        nonlocal checks
        checks+=1
        p,m,f=a; q,n,_=b
        return compatible(s,p,m,f,q,n)
    def filter_domain(values,item):
        return [v for v in values if allows(v,item)]
    fixed=list(prefix)
    if any(v not in ds[v[0].room_id] for v in fixed) or any(
        not allows(v,q) for i,v in enumerate(fixed) for q in fixed[:i]):
        raise ValueError("prefix violates candidate contract")
    remaining={}
    for rid in order:
        if rid not in placed:
            values=list(ds[rid])
            for item in fixed:
                values=filter_domain(values,item)
            remaining[rid]=values
    def visit(domains):
        nonlocal attempts,valid,cuts,exhausted,best,best_layout
        if not domains:
            layout=tuple(sorted(item[0] for item in placed.values()))
            score=objectives(s,layout)
            if constraints is not None:
                constraints.validate(layout)
            valid+=1
            if best is None or (cost(score),score,layout)<(cost(best),best,best_layout):
                best,best_layout=score,layout
            return
        if any(not v for v in domains.values()):
            cuts+=1
            return
        rid=min(domains,key=lambda k:(len(domains[k]),-degree[k],k))
        # Prefer low cost against already assigned neighbors. Input ordering
        # breaks equal scores; it never excludes candidates.
        def priority(item):
            p=item[0]
            return sum(weights.get(tuple(sorted((rid,k))),0)*path[p.access][q[0].access]
                       for k,q in placed.items())
        for item in sorted(domains[rid],key=priority):
            if attempts>=budget:
                exhausted=True
                return
            attempts+=1
            rest={}
            for k,values in domains.items():
                if k==rid:
                    continue
                filtered=filter_domain(values,item)
                if not filtered:
                    cuts+=1
                    break
                rest[k]=filtered
            else:
                placed[rid]=item
                visit(rest)
                del placed[rid]
                if exhausted:
                    return
    visit(remaining)
    def encode(p):
        return {"room_id":p.room_id,"x":p.x,"y":p.y,"w":p.w,"h":p.h,"access":list(p.access)}
    return {"status":"BUDGET_EXHAUSTED" if exhausted else "COMPLETE",
            "outcome":"FOUND" if best is not None else ("UNKNOWN_BUDGET" if exhausted else "NO_COMPLETION"),
            "attempts":attempts,"valid_completions":valid,"compatibility_checks":checks,
            "forward_cuts":cuts,"teacher":TEACHER_VERSION if constraints is None else "mrv-forward-engineering-v1",
            "best_objectives":list(best) if best is not None else None,
            "cost_numerator":cost(best) if best is not None else None,
            "best_layout":[encode(p) for p in best_layout] if best_layout is not None else None}
