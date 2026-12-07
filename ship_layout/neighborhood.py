"""Bounded Pareto destroy/repair; share validated incumbents, not restart from scratch.

Heuristic search only. Candidate budgets and sub-deadlines are explicit.
No learned score is a hard constraint or an acceptance criterion.
"""
from dataclasses import dataclass
from math import isfinite
from random import Random
from time import perf_counter
from .adaptive_policy import RankAllowanceExpired,diverse_partition
from .hybrid import DeadlineReached
from .tabular_features import FeatureContext
from .search import insert,dominates
from .validator import objectives
from .metrics import reference_point

@dataclass(frozen=True)
class RepairConfig:
    neighborhoods:int=100000
    branch_limit:int=48
    candidate_limit:int=16
    rank_call_s:float=.12
    rank_fraction:float=.25
    def __post_init__(self):
        if any(type(v) is not int or v<1 for v in (self.neighborhoods,self.branch_limit,self.candidate_limit)):
            raise ValueError("invalid repair work limits")
        if not isfinite(self.rank_call_s) or self.rank_call_s<=0 or not isfinite(self.rank_fraction) or not 0<self.rank_fraction<1:
            raise ValueError("invalid repair inference limits")

@dataclass(frozen=True)
class RepairResult:
    status:str
    elapsed_s:float
    work:dict
    archive:tuple

def cached_score(s,layout,paths):
    """Exact objective calculation using corridor distances already in context.
    Called only for complete legal layouts; independent evaluator checks retained improvements.
    """
    by={p.room_id:p for p in layout}
    access=sum(w*paths[by[a].access][by[b].access] for a,b,w in s.relations if w)
    gap=(max(p.x+p.w for p in layout)-min(p.x for p in layout))*(max(p.y+p.h for p in layout)-min(p.y for p in layout))-sum(p.w*p.h for p in layout)
    return access,gap

def choose_destroy(s,layout,rng,index,paths):
    """Alternate random and relationship-directed neighborhoods; 2 or 3 rooms."""
    ids=sorted(p.room_id for p in layout);by={p.room_id:p for p in layout}
    n=min(len(ids),2+index%2)
    if index%3==0 or not s.relations:return set(rng.sample(ids,n))
    edges=sorted(((w*paths[by[a].access][by[b].access],a,b) for a,b,w in s.relations if w),reverse=True)
    if not edges:return set(rng.sample(ids,n))
    _,a,b=rng.choice(edges[:max(1,len(edges)//3)])
    chosen={a,b}
    while len(chosen)<n:
        linked=sorted({q for x,y,w in s.relations for p,q in ((x,y),(y,x)) if p in chosen and q not in chosen})
        chosen.add(rng.choice(linked or sorted(set(ids)-chosen)))
    return chosen

def solve_repair(c,initial,seconds,seed,*,rankers=(),config=RepairConfig(),on_incumbent=None):
    if type(seconds) not in (int,float) or not isfinite(seconds) or seconds<=0:raise ValueError("positive search budget required")
    if not isinstance(config,RepairConfig) or type(seed) is not int:raise ValueError("invalid repair config/seed")
    rankers=tuple(rankers)
    if any(not callable(r) for r in rankers):raise ValueError("invalid ranker")
    s=c.scenario;start=perf_counter();deadline=start+seconds;rng=Random(seed);archive={}
    work={"neighborhoods":0,"attempts":0,"completed_candidates":0,"validated_improvements":0,
          "adaptive_rank_success":0,"adaptive_rank_expired":0,"adaptive_skipped_time":0,"ranking_calls":0,
          "ranking_s":0.,"feature_s":0.,"inference_s":0.,"setup_s":0.,"fallback_count":0,
          "late_improvements":0,"initial_archive_size":0,"sampled_candidates":0,"candidate_pool_total":0}
    def check():
        if perf_counter()>=deadline:raise DeadlineReached
    def result(status):
        return RepairResult(status,perf_counter()-start,work,tuple(sorted(archive.items())))
    # Initial archive must be a valid observed front. Always preserve valid seeds.
    initial=tuple(initial)
    for q,layout in initial:
        if objectives(s,layout)!=q or not c.validate(layout)["engineering_pass"]:raise ValueError("invalid repair seed")
        insert(archive,q,layout)
    work["initial_archive_size"]=len(archive)
    if not archive:return result("NO_SEED")
    ref=reference_point(s)
    try:
        check();ctx=FeatureContext(s,c.accepts,setup_check=check)
        work["setup_s"]=perf_counter()-start
        for n in range(config.neighborhoods):
            check();work["neighborhoods"]+=1
            # Choose across the observed front; no scalar objective replaces Pareto acceptance.
            parent=rng.choice(list(sorted(archive.items())))[1]
            removed=choose_destroy(s,parent,rng,n,ctx.paths)
            parent_by={p.room_id:p for p in parent}
            fixed=[ctx.by_p[p] for p in parent if p.room_id not in removed]
            domains={}
            for rid in sorted(removed):
                admitted=[]
                for j,item in enumerate(ctx.domains[rid]):
                    if j%64==0:check()
                    if ctx.legal(item,fixed):admitted.append(item)
                domains[rid]=admitted
            # Alternate scalar preferences only for ordering candidates.
            alpha=(.2,.5,.8)[n%3]
            ranker=rankers[n%len(rankers)] if rankers else None
            branches=0
            def visit(chosen,remaining):
                nonlocal branches
                check()
                if not remaining:
                    layout=tuple(sorted(v[0] for v in chosen));work["completed_candidates"]+=1
                    score=cached_score(s,layout,ctx.paths)
                    if score in archive or any(dominates(q,score) for q in archive):return
                    if objectives(s,layout)!=score:raise RuntimeError("cached objective mismatch")
                    if not c.validate(layout)["engineering_pass"]:raise RuntimeError("repair engineering audit failed")
                    if perf_counter()>deadline:
                        work["late_improvements"]+=1;return
                    insert(archive,score,layout);work["validated_improvements"]+=1
                    if on_incumbent is not None:on_incumbent(perf_counter()-start,score,layout)
                    return
                if branches>=config.branch_limit:return
                active={}
                for rid,domain in remaining.items():
                    legal=[]
                    for j,item in enumerate(domain):
                        if j%64==0:check()
                        if ctx.legal(item,chosen):legal.append(item)
                    if not legal:return
                    active[rid]=legal
                rid=min(active,key=lambda r:(len(active[r]),r));values=active[rid]
                # Label-free geometric coverage, with original placement retained when legal.
                # The same bounded pool is used by both AI and classical repair.
                values=list(values);rng.shuffle(values)
                incumbent=ctx.by_p[parent_by[rid]]
                count=min(len(values),config.candidate_limit)
                sample,_=diverse_partition(values,count)
                if incumbent in values and incumbent not in sample:sample[-1]=incumbent
                work["candidate_pool_total"]+=len(values);work["sampled_candidates"]+=len(sample)
                partial=tuple(v[0] for v in chosen)
                def key(v):
                    p=v[0];check()
                    access=sum(ctx.weights.get(tuple(sorted((rid,q.room_id))),0)*ctx.paths[q.access][p.access] for q in partial if ctx.weights.get(tuple(sorted((rid,q.room_id))),0))
                    pp=partial+(p,)
                    gap=(max(q.x+q.w for q in pp)-min(q.x for q in pp))*(max(q.y+q.h for q in pp)-min(q.y for q in pp))-sum(q.w*q.h for q in pp)
                    return alpha*access/ref[0]+(1-alpha)*gap/ref[1]
                sample.sort(key=key)
                if ranker is not None and len(sample)>1:
                    allowance=min(config.rank_call_s,seconds*config.rank_fraction-work["ranking_s"],deadline-perf_counter()-.02)
                    if allowance<=0:work["adaptive_skipped_time"]+=1
                    else:
                        t=perf_counter();cutoff=t+allowance;work["ranking_calls"]+=1
                        def rank_check():
                            check()
                            if perf_counter()>=cutoff:raise RankAllowanceExpired
                        try:
                            scores,fs,ins=ranker(ctx,partial,rid,tuple(v[0] for v in sample),rank_check)
                            scores=list(scores)
                            if len(scores)!=len(sample) or not all(isfinite(float(v)) for v in scores) or not all(isfinite(v) and v>=0 for v in (fs,ins)):
                                raise ValueError("invalid repair ranker output")
                            rank_check()
                            work["feature_s"]+=fs;work["inference_s"]+=ins
                            sample=[v for _,v in sorted(zip(map(float,scores),sample),key=lambda x:x[0])]
                            work["adaptive_rank_success"]+=1
                        except RankAllowanceExpired:work["adaptive_rank_expired"]+=1
                        finally:work["ranking_s"]+=perf_counter()-t
                tail={r:v for r,v in active.items() if r!=rid}
                for v in sample:
                    check()
                    if branches>=config.branch_limit:return
                    branches+=1;work["attempts"]+=1
                    visit(chosen+[v],tail)
            visit(fixed,domains)
    except DeadlineReached:return result("TIME_LIMIT")
    return result("NEIGHBORHOOD_LIMIT")
