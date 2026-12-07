"""Shared exact-search controller with interchangeable soft ordering policies."""
from dataclasses import dataclass
from math import isfinite
from .adaptive_policy import AdaptiveConfig, RankAllowanceExpired, diverse_partition
from random import Random
from time import perf_counter

from .advanced import compatible
from .search import _domain,insert
from .tabular_features import FeatureContext,IncrementalFeatureContext,heuristic
from .validator import objectives


@dataclass(frozen=True)
class HybridResult:
    policy: str
    status: str
    elapsed_s: float
    first_feasible_s: float | None
    work: dict
    archive: tuple


class DeadlineReached(Exception):
    """Cooperative deadline, not a proof of infeasibility."""


def solve_hybrid(s,policy="local",*,ranker=None,budget=25000,seconds=None,seed=7,
                 allow_fallback=False,optimized=False,constraints=None,on_incumbent=None,adaptive=None):
    """MRV + forward checking; all policies only reorder existing candidates.

    ranker(context, partial, target, candidates, check_deadline) returns one
    finite score per candidate, smaller first. It cannot change constraints.
    Any scoring error is fatal by default, or recorded and switches to local
    ordering for the rest of this run when fallback is explicitly enabled.
    """
    if policy not in ("random","local","handcrafted","ml","gnn"):
        raise ValueError("unknown policy")
    if (policy in ("ml","gnn")) != (ranker is not None):
        raise ValueError("learned policy requires exactly one ranker")
    if type(budget) is not int or budget<1:
        raise ValueError("budget must be a positive integer")
    if seconds is not None and (not isfinite(seconds) or seconds<=0):
        raise ValueError("seconds must be finite and positive")
    if type(seed) is not int:
        raise ValueError("seed must be integer")
    if constraints is not None and constraints.scenario!=s:
        raise ValueError("engineering constraints/scenario mismatch")
    if adaptive is not None and (not isinstance(adaptive,AdaptiveConfig) or policy not in ('ml','gnn') or not optimized or seconds is None):
        raise ValueError('adaptive requires a timed optimized learned search')
    start=perf_counter()
    deadline=None if seconds is None else start+seconds
    rng=Random(seed)
    archive={}
    work={"attempts":0,"valid_completed":0,"compatibility_checks":0,
          "forward_cuts":0,"ranking_calls":0,"ranked_candidates":0,
          "ranking_s":0.0,"feature_s":0.0,"inference_s":0.0,
          "setup_s":0.0,"fallback_count":0,"fallback_reason":None}
    if adaptive is not None:
        work.update(adaptive_local_before_first=0,adaptive_skipped_cost=0,adaptive_skipped_time=0,
                    adaptive_rank_expired=0,adaptive_rank_success=0,adaptive_rank_errors=0,
                    adaptive_shortlisted=0,adaptive_preserved_tail=0,adaptive_first_attempts=None,
                    adaptive_domain_candidates=0,adaptive_rank_limit_s=seconds*adaptive.total_fraction)
    first=None
    fallback=False
    placed=[]
    status="COMPLETE"

    def check():
        if deadline is not None and perf_counter()>=deadline:
            raise DeadlineReached

    def result():
        return HybridResult(policy,status,perf_counter()-start,first,work,
                            tuple(sorted(archive.items())))

    def legal(a,b):
        work["compatibility_checks"]+=1
        if work["compatibility_checks"]%256==0:
            check()
        p,m,f=a; q,n,_=b
        return compatible(s,p,m,f,q,n)

    def order_candidates(rid,values,domains):
        nonlocal fallback
        check()
        values=list(values)
        rng.shuffle(values)  # identical seeded tie policy; no candidate removed
        if policy=="random":
            return values
        partial=tuple(v[0] for v in placed)
        def local(v):
            p=v[0]
            return sum(ctx.weights.get(tuple(sorted((rid,q.room_id))),0)*
                       ctx.paths[p.access][q.access] for q in partial if ctx.weights.get(tuple(sorted((rid,q.room_id))),0))
        if policy=="local" or fallback:
            return sorted(values,key=local)
        tail=[]
        rank_check=check
        if adaptive is not None:
            values=sorted(values,key=local)
            if first is None and adaptive.local_first:
                work["adaptive_local_before_first"]+=1
                return values
            remaining=deadline-perf_counter()
            allowance=min(adaptive.call_limit_s,seconds*adaptive.total_fraction-work["ranking_s"],
                          remaining-adaptive.reserve_s)
            if allowance<=0:
                work["adaptive_skipped_time"]+=1
                return values
            others=sum(len(d) for k,d in domains.items() if k!=rid)
            count=min(len(values),adaptive.shortlist,adaptive.max_pair_checks//max(1,others))
            if count<2:
                work["adaptive_skipped_cost"]+=1
                return values
            if adaptive.diverse_shortlist:
                original=values
                values,tail=diverse_partition(values,count)
            else:
                original=values
                tail=values[count:];values=values[:count]
            work["adaptive_shortlisted"]+=len(values)
            work["adaptive_preserved_tail"]+=len(tail)
            rank_deadline=perf_counter()+allowance
            def rank_check():
                check()
                if perf_counter()>=rank_deadline:raise RankAllowanceExpired
        work["ranking_calls"]+=1
        work["ranked_candidates"]+=len(values)
        then=perf_counter()
        try:
            if optimized:
                ctx.bind(partial,rid,domains,rank_check)
            candidates=tuple(v[0] for v in values)
            if policy=="handcrafted":
                t=perf_counter()
                try:
                    scores=[]
                    for p in candidates:
                        check()
                        scores.append(heuristic(ctx.vector(partial,rid,p)))
                finally:
                    work["feature_s"]+=perf_counter()-t
            else:
                scores,feature_s,inference_s=ranker(ctx,partial,rid,candidates,rank_check)
                if any(not isfinite(t) or t<0 for t in (feature_s,inference_s)):
                    raise ValueError("invalid ranker timing")
                work["feature_s"]+=feature_s
                work["inference_s"]+=inference_s
            scores=list(scores)
            if len(scores)!=len(values) or not all(isfinite(float(x)) for x in scores):
                raise ValueError("ranker returned invalid scores")
            rank_check()
            if adaptive is not None:work['adaptive_rank_success']+=1
            return [v for _,v in sorted(zip(map(float,scores),values),key=lambda x:x[0])]+tail
        except RankAllowanceExpired:
            if adaptive is None:raise
            work['adaptive_rank_expired']+=1
            return original
        except DeadlineReached:
            raise
        except Exception as exc:
            if not allow_fallback:
                raise
            fallback=True
            work["fallback_count"]+=1
            work["fallback_reason"]=type(exc).__name__
            if adaptive is not None:work['adaptive_rank_errors']+=1
            return sorted(values+tail,key=local)
        finally:
            work["ranking_s"]+=perf_counter()-then

    def visit(domains):
        nonlocal first,status
        check()
        if not domains:
            layout=tuple(sorted(v[0] for v in placed))
            score=objectives(s,layout)  # independent validation mandatory
            if constraints is not None:
                constraints.validate(layout)
            work["valid_completed"]+=1
            if first is None:
                first=perf_counter()-start
                if adaptive is not None:work['adaptive_first_attempts']=work['attempts']
            insert(archive,score,layout)
            if on_incumbent is not None and archive.get(score) is layout:
                on_incumbent(perf_counter()-start,score,layout)
            return
        if any(not d for d in domains.values()):
            work["forward_cuts"]+=1
            return
        rid=min(domains,key=lambda k:(len(domains[k]),-degree[k],k))
        for item in order_candidates(rid,domains[rid],domains):
            check()
            if work["attempts"]>=budget:
                status="BUDGET_EXHAUSTED"
                return
            work["attempts"]+=1
            rest={}
            for k,domain in domains.items():
                if k==rid:
                    continue
                filtered=[v for v in domain if legal(v,item)]
                if not filtered:
                    work["forward_cuts"]+=1
                    break
                rest[k]=filtered
            else:
                placed.append(item)
                try:
                    visit(rest)
                finally:
                    placed.pop()
                if status!="COMPLETE":
                    return
    try:
        check()
        context_type=IncrementalFeatureContext if optimized else FeatureContext
        if adaptive is not None:
            ctx=context_type(s,None if constraints is None else constraints.accepts,setup_check=check)
            ctx.cache_geometry=True
            work['adaptive_domain_candidates']=sum(map(len,ctx.domains.values()))
        else:
            expanded=s.width*s.height>2500 or len(s.rooms)>20 or getattr(constraints,'circulation_network',None) is not None
            ctx=context_type(s,None if constraints is None else constraints.accepts,setup_check=check if expanded else None)
        check()
        degree={r.id:sum(r.id in e for e in s.required|s.forbidden) for r in s.rooms}
        work["setup_s"]=perf_counter()-start
        visit(ctx.domains)
    except DeadlineReached:
        status="TIME_LIMIT"
    return result()
