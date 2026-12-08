"""Same finite DFS, exact forward checks, learned soft ordering only."""
from time import perf_counter
import random
import numpy as np
from .advanced_polygon import insert, exact_front, nsga2, budget
from .polygon_features import Encoder

def hv(enc,front):
    area=0.;last=1.
    for a,b in sorted(front):
        x=a/enc.s1;y=b/enc.s2
        if not 0<=x<=1 or not 0<=y<=1:raise ValueError("normalization bound")
        if y<last:area+=(1-x)*(last-y);last=y
    return area

def search(c,enc,ranker=None,seconds=.3,seed=7,max_nodes=100000):
    budget(seconds)
    if type(max_nodes) is not int or max_nodes<1:raise ValueError("invalid node budget")
    start=perf_counter();end=start+seconds;rng=random.Random(seed);front={}
    nodes=leaves=calls=0;feature_s=inference_s=0.;first=None;complete=True
    def visit(prefix):
        nonlocal nodes,leaves,calls,feature_s,inference_s,first,complete
        if perf_counter()>=end or nodes>=max_nodes:complete=False;return
        nodes+=1
        if len(prefix)==enc.n:
            v,q=c.evaluate(prefix)
            if v:raise RuntimeError("invalid exact prefix")
            now=perf_counter()
            if now>end:complete=False;return
            leaves+=1
            if first is None:first=now-start
            insert(front,q,prefix);return
        t=perf_counter();children=[]
        for a in c.domains[len(prefix)]:
            if perf_counter()>=end:complete=False;return
            q=prefix+(a,);state=enc.state(q)
            if state is not None:children.append((q,state))
        if not children:return
        if ranker is None or len(children)==1 or len(prefix)+1==enc.n:
            scores=[s[2] for _,s in children]
        else:
            feats=[enc.encode(q,s) for q,s in children];feature_s+=perf_counter()-t
            t=perf_counter();scores=ranker(feats);inference_s+=perf_counter()-t;calls+=1
            if len(scores)!=len(children) or not np.isfinite(scores).all():raise RuntimeError("invalid ranker output")
        order=sorted(range(len(children)),key=lambda i:(scores[i],rng.random()))
        for i in order:
            if not complete:return
            visit(children[i][0])
    visit(())
    elapsed=perf_counter()-start
    t=perf_counter();designs=[c.certify(g) for _,g in sorted(front.items())];audit_s=perf_counter()-t
    return {"hv":hv(enc,front),"front":[list(q) for q in sorted(front)],"first_feasible_s":first,"nodes":nodes,"leaves":leaves,
            "rank_calls":calls,"feature_s":feature_s,"inference_s":inference_s,"search_s":elapsed,"audit_s":audit_s,
            "complete_finite_search":complete,"certified_designs":len(designs)}
