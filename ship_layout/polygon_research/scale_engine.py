"""Scalable, exact finite-domain search with optional learned ordering.
No learned pruning, no continuous or real-vessel claim.
"""
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
from math import sin, cos, radians, pi
from time import perf_counter
import random
import numpy as np
from .advanced_polygon import Compiled, insert, budget
from .polygon_search import hv

VERSION="polygon-scalable-action-v2"
MAX_ROOMS=32
NODE_DIM=16
EDGE_DIM=4
TAB_DIM=58
INF=10**30
NODE_NAMES=("area_ratio","perimeter_rel","compactness","bbox_fill","x_rel","y_rel","sin_angle","cos_angle","door_rel","access_rel","obstacle_distance_rel","boundary_distance_rel","remaining_fraction","assigned","last_action","domain_size_rel")
EDGE_NAMES=("initial_conflict_fraction","has_relation","current_min_cost_rel","initial_mean_cost_rel")

def bits(mask):
    while mask:
        b=mask&-mask
        yield b.bit_length()-1
        mask^=b

@dataclass(frozen=True)
class State:
    prefix: tuple
    masks: tuple
    lower: tuple

class ScaleEncoder:
    def __init__(self,c):
        if not isinstance(c,Compiled) or not 1<=len(c.rooms)<=MAX_ROOMS:raise ValueError("scale supports 1..32 rooms")
        self.c=c;self.n=len(c.rooms);self.ds=tuple(c.domains)
        self.room={a:(i,k) for i,d in enumerate(self.ds) for k,a in enumerate(d)}
        self.initial=tuple((1<<len(d))-1 for d in self.ds)
        allowed={a:list(self.initial) for a in self.room}
        static=np.zeros((self.n,self.n,EDGE_DIM),np.float32)
        conflict_counts={}
        for a,b in c.conflicts:
            i,k=self.room[a];j,l=self.room[b]
            allowed[a][j]&=~(1<<l);allowed[b][i]&=~(1<<k)
            conflict_counts[i,j]=conflict_counts.get((i,j),0)+1
        self.allowed={a:tuple(m) for a,m in allowed.items()}
        self.rel=tuple(c.relations)
        self.tables=tuple(tuple(tuple(INF if (a,b) in c.conflicts else c.costs[a,b] for b in self.ds[j]) for a in self.ds[i]) for i,j in self.rel)
        self.s1=max(1,sum(max((v for row in table for v in row if v!=INF),default=0) for table in self.tables))
        self.s2=max(1,sum(max((c.access[a] for a in d),default=0) for d in self.ds))
        for (i,j),count in conflict_counts.items():
            static[i,j,0]=static[j,i,0]=count/(len(self.ds[i])*len(self.ds[j]))
        for (i,j),table in zip(self.rel,self.tables):
            costs=[v for row in table for v in row if v!=INF]
            v=[1,min(costs,default=0)/self.s1,float(np.mean(costs))/self.s1 if costs else 0.]
            static[i,j,1:]=static[j,i,1:]=v
        self.static=static
        xmin,ymin,xmax,ymax=c.p.boundary.bounds;w=xmax-xmin;h=ymax-ymin;scale=max(w,h)
        base={}
        for a,v in enumerate(c.candidates):
            g=v.polygon;x,y=g.centroid.coords[0];l,b,r,t=g.bounds
            base[a]=np.array([g.area/(w*h),g.length/scale,4*pi*g.area/g.length**2,g.area/((r-l)*(t-b)),
                (x-xmin)/w,(y-ymin)/h,sin(radians(v.pose.angle)),cos(radians(v.pose.angle)),v.door.length/scale,c.access[a]/self.s2,
                min(1,g.distance(c.p.obstacles)/scale) if not c.p.obstacles.is_empty else 1.,g.distance(c.p.boundary.boundary)/scale],np.float32)
        @lru_cache(maxsize=65536)
        def amin(i,m):return min(c.access[self.ds[i][k]] for k in bits(m))
        @lru_cache(maxsize=131072)
        def pmin(k,m,n):
            table=self.tables[k];cols=tuple(bits(n))
            return min((table[i][j] for i in bits(m) for j in cols),default=INF)
        @lru_cache(maxsize=32768)
        def nmean(i,m):return np.mean([base[self.ds[i][k]] for k in bits(m)],axis=0)
        self.amin=amin;self.pmin=pmin;self.nmean=nmean
    def clear(self):
        self.amin.cache_clear();self.pmin.cache_clear();self.nmean.cache_clear()
    def scalar(self,q):return .5*(q[0]/self.s1+q[1]/self.s2)
    def state(self,prefix,masks):
        if not all(masks):return None
        a=0
        for k,(i,j) in enumerate(self.rel):
            v=self.pmin(k,masks[i],masks[j])
            if v==INF:return None
            a+=v
        return State(prefix,masks,(a,sum(self.amin(i,m) for i,m in enumerate(masks))))
    def root(self):return self.state((),self.initial)
    def child(self,s,a):
        i=len(s.prefix)
        if i>=self.n or a not in self.room or self.room[a][0]!=i:raise ValueError("action outside next domain")
        k=self.room[a][1]
        if not s.masks[i]&(1<<k):return None
        masks=list(s.masks);masks[i]=1<<k
        for j in range(i+1,self.n):
            masks[j]&=self.allowed[a][j]
            if not masks[j]:return None
        return self.state(s.prefix+(a,),tuple(masks))
    def children(self,s,check=lambda:True):
        i=len(s.prefix);out=[]
        if i==self.n:return out
        for k in bits(s.masks[i]):
            if not check():return None
            q=self.child(s,self.ds[i][k])
            if q is not None:out.append(q)
        return out
    def follow(self,prefix):
        s=self.root()
        for a in prefix:
            if s is None:return None
            s=self.child(s,a)
        return s
    def encode(self,s,pad=None):
        n=self.n;size=n if pad is None else pad
        if not n<=size<=MAX_ROOMS:raise ValueError("invalid padding")
        nodes=np.zeros((size,NODE_DIM),np.float32);edges=np.zeros((size,size,EDGE_DIM),np.float32)
        edges[:n,:n]=self.static;mask=np.arange(size)<n
        for i,m in enumerate(s.masks):
            nodes[i,:12]=self.nmean(i,m)
            nodes[i,12:]=[m.bit_count()/len(self.ds[i]),float(i<len(s.prefix)),float(i==len(s.prefix)-1),m.bit_count()/max(map(len,self.ds))]
        for k,(i,j) in enumerate(self.rel):
            v=self.pmin(k,s.masks[i],s.masks[j])/self.s1
            edges[i,j,2]=edges[j,i,2]=v
        upper=edges[np.triu_indices(n,1)]
        ea=[upper.mean(0),upper.max(0)] if len(upper) else [np.zeros(EDGE_DIM),np.zeros(EDGE_DIM)]
        tab=np.concatenate([nodes[:n].mean(0),nodes[:n].max(0),nodes[len(s.prefix)-1] if s.prefix else np.zeros(NODE_DIM),*ea,[self.scalar(s.lower),len(s.prefix)/n]]).astype(np.float32)
        if not np.isfinite(tab).all() or not np.isfinite(nodes).all() or not np.isfinite(edges).all():raise ValueError("nonfinite features")
        return tab,nodes,edges,mask

def teacher(e,start,node_cap=48,leaf_cap=2):
    """Bounded feasible completion teacher. Unknown != infeasible; best observed != optimum."""
    best=None;genes=None;nodes=leaves=0;complete=True
    def visit(s):
        nonlocal best,genes,nodes,leaves,complete
        if nodes>=node_cap or leaves>=leaf_cap:complete=False;return
        nodes+=1
        if best is not None and e.scalar(s.lower)>=best-1e-12:return
        if len(s.prefix)==e.n:
            v,q=e.c.evaluate(s.prefix)
            if v or q!=s.lower:raise RuntimeError("teacher bound/leaf mismatch")
            leaves+=1;best=e.scalar(q);genes=s.prefix;return
        for q in sorted(e.children(s),key=lambda x:(e.scalar(x.lower),x.prefix[-1])):
            if not complete:return
            visit(q)
    if start is not None:visit(start)
    return {"score":best,"genes":genes,"nodes":nodes,"complete":complete,"leaves":leaves}

def search(e,ranker=None,*,seconds=1.,seed=7,max_nodes=100000,selective=False):
    budget(seconds)
    if type(max_nodes) is not int or max_nodes<1:raise ValueError("invalid node budget")
    # Identical cold feature/bound caches across methods; common compilation measured separately.
    e.clear();rng=random.Random(seed);start=perf_counter();end=start+seconds;front={}
    nodes=leaves=calls=skips=pruned=0;feature_s=inference_s=0.;first=None;complete=True
    def check():return perf_counter()<end and nodes<max_nodes
    def dominated(q):return any(a<=q[0] and b<=q[1] for a,b in front)
    def visit(s):
        nonlocal nodes,leaves,calls,skips,pruned,feature_s,inference_s,first,complete
        if not check():complete=False;return
        nodes+=1
        if dominated(s.lower):pruned+=1;return
        if len(s.prefix)==e.n:
            v,q=e.c.evaluate(s.prefix)
            if v or q!=s.lower:raise RuntimeError("exact leaf mismatch")
            now=perf_counter()
            if now>end:complete=False;return
            leaves+=1
            if first is None:first=now-start
            insert(front,q,s.prefix);return
        cs=e.children(s,check)
        if cs is None:complete=False;return
        cs=[q for q in cs if not dominated(q.lower)]
        if not cs:return
        bound=[e.scalar(q.lower) for q in cs]
        scores=bound
        use=ranker is not None and len(cs)>1 and len(s.prefix)+1<e.n
        if use and selective:
            # Conservative online gating; preserve exact classical ordering near deadline/deep leaves.
            use=(len(s.prefix)<e.n//2 and len(cs)>=3 and end-perf_counter()>.015)
            if not use:skips+=1
        if use:
            t=perf_counter();f=[e.encode(q) for q in cs];feature_s+=perf_counter()-t
            if not check():complete=False;return
            t=perf_counter();pred=np.asarray(ranker(f),dtype=float);inference_s+=perf_counter()-t;calls+=1
            if pred.shape!=(len(cs),) or not np.isfinite(pred).all():raise RuntimeError("invalid learned scores")
            if selective:
                # Blend ordinal learned and mathematical ranking, never prune on model output.
                def ranks(x):return np.argsort(np.argsort(x,kind="stable"),kind="stable")
                scores=(ranks(bound)+ranks(pred)).tolist()
            else:scores=pred.tolist()
        order=sorted(range(len(cs)),key=lambda k:(scores[k],rng.random()))
        for k in order:
            if not complete:return
            visit(cs[k])
    root=e.root()
    if root is not None:visit(root)
    elapsed=perf_counter()-start
    t=perf_counter();designs=[e.c.certify(g) for _,g in sorted(front.items())];audit_s=perf_counter()-t
    return {"hv":hv(e,front),"front":[list(q) for q in sorted(front)],"first_feasible_s":first,"nodes":nodes,"leaves":leaves,
        "bound_pruned":pruned,"rank_calls":calls,"rank_skips":skips,"feature_s":feature_s,"inference_s":inference_s,
        "search_s":elapsed,"audit_s":audit_s,"complete_finite_search":complete,"certified_designs":len(designs)}
