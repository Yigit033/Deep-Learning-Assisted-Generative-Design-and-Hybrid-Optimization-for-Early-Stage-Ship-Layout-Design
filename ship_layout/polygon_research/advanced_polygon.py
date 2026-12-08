"""Finite polygon candidate optimization, synthetic research only.
Shared integer objective/constraint contract for CP-SAT, HiGHS MILP and NSGA-II.
Costs are rounded term by term to millimetres (weighted metres for relations).
"""
from dataclasses import dataclass
from itertools import combinations, product
from time import monotonic
from math import isfinite
import random
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix
from .access_engine import AccessProblem
from .independent_access_audit import audit

SCALE=1000
MAX_CANDIDATES=600
MAX_PAIR_TESTS=180000
MAX_RELATION_TERMS=100000

def quant(x):
    if not isfinite(x) or not 0<=x<=1e9: raise ValueError('invalid cost')
    return int(round(x*SCALE))

def budget(seconds):
    if type(seconds) not in (int,float) or not isfinite(seconds) or not 0<seconds<=120:raise ValueError('invalid seconds')
    return monotonic()+seconds

class Compiled:
    def __init__(self,project,seconds=30):
        end=budget(seconds);self.p=AccessProblem(project);self.project=project
        self.rooms=tuple(self.p.rooms); self.domains=[];self.candidates=[];self.access=[]
        if sum(len(v[2]) for v in self.p.rooms.values())>MAX_CANDIDATES:raise ValueError('candidate cap')
        for k in self.rooms:
            domain=[]
            for pose in self.p.rooms[k][2]:
                if monotonic()>end:raise TimeoutError('compile deadline')
                c=self.p.candidate(k,pose)
                if self.p.local_valid(c):
                    domain.append(len(self.candidates));self.candidates.append(c);self.access.append(quant(self.p.access_route(c)[0]))
            self.domains.append(tuple(domain))
        self.conflicts=set();self.costs={};self.relations=[];self.tests=0
        # Each unordered room pair; repeated directed relations aggregate their integer costs separately.
        idx={r:i for i,r in enumerate(self.rooms)}
        rel={}
        for a,b,w in self.p.relations:
            i,j=sorted((idx[a],idx[b]));rel.setdefault((i,j),[]).append(w)
        for i,j in combinations(range(len(self.rooms)),2):
            weights=rel.get((i,j));
            if weights:self.relations.append((i,j))
            for a,b in product(self.domains[i],self.domains[j]):
                self.tests+=1
                if self.tests>MAX_PAIR_TESTS or monotonic()>end:raise TimeoutError('pair cap or compile deadline')
                ca,cb=self.candidates[a],self.candidates[b]
                if ca.polygon.intersection(cb.polygon).area>1e-8:self.conflicts.add((a,b));continue
                if weights:
                    route=self.p.pair_route(ca,cb)
                    if route is None:self.conflicts.add((a,b));continue
                    self.costs[a,b]=sum(quant(w*route[0]) for w in weights)
                    if len(self.costs)>MAX_RELATION_TERMS:raise ValueError('relation term cap')
        self.n=len(self.candidates)
        self.rows=[];self.lower=[];self.upper=[]
        def row(d,l,u):self.rows.append(d);self.lower.append(l);self.upper.append(u)
        for d in self.domains:row(dict.fromkeys(d,1),1,1)
        for a,b in sorted(self.conflicts):row({a:1,b:1},0,1)
        # y = x_a AND x_b, exact binary product, only for compatible related pairs
        self.y={k:self.n+i for i,k in enumerate(self.costs)}
        for (a,b),y in self.y.items():
            row({y:1,a:-1},-1,0);row({y:1,b:-1},-1,0);row({y:1,a:-1,b:-1},-1,1)
        self.size=self.n+len(self.y)
        self.c1=np.zeros(self.size,dtype=np.int64);self.c2=self.c1.copy()
        for k,y in self.y.items():self.c1[y]=self.costs[k]
        self.c2[:self.n]=self.access
        if sum(map(int,self.c1))+sum(map(int,self.c2))>=2**50:raise ValueError('objective range')
    def evaluate(self,genes):
        if len(genes)!=len(self.domains) or any(a not in d for a,d in zip(genes,self.domains)):raise ValueError('invalid chromosome')
        violations=sum((a,b) in self.conflicts for a,b in combinations(genes,2))
        f1=sum(self.costs.get((genes[i],genes[j]),0) for i,j in self.relations)
        return violations,(f1,sum(self.access[a] for a in genes))
    def certify(self,genes):
        violations,q=self.evaluate(genes)
        if violations:raise ValueError('infeasible layout')
        layout={k:self.candidates[a].pose for k,a in zip(self.rooms,genes)}
        cert=self.p.certificates(layout);serial={k:[p.x,p.y,p.angle] for k,p in layout.items()}
        check=audit(self.project,serial,cert)
        if not check['pass']:raise RuntimeError('independent audit rejected: '+str(check))
        # Recompute both objectives from independently checked certificate lengths.
        qc=(sum(quant(r['weight']*r['length_m']) for r in cert['relations']),sum(quant(r['length_m']) for r in cert['access'].values()))
        if qc!=q:raise RuntimeError('objective mismatch')
        return {'objectives_mm':list(q),'weighted_route_m':check['weighted_door_route_m'],'access_sum_m':sum(r['length_m'] for r in cert['access'].values()),'layout':serial,'certificates':cert,'independent_audit':check}

def dominates(a,b):return all(x<=y for x,y in zip(a,b)) and a!=b

def insert(front,q,g):
    if any(k==q or dominates(k,q) for k in front):return
    for k in list(front):
        if dominates(q,k):del front[k]
    front[q]=tuple(g)

def exact_solve(c,backend,objective,seconds,cap=None,fixed=None):
    if backend not in ('cp_sat','highs_milp'):raise ValueError('unknown backend')
    deadline=budget(seconds)
    if any(not d for d in c.domains):return 'INFEASIBLE',None
    rows=list(c.rows);lo=list(c.lower);hi=list(c.upper)
    if cap is not None:rows.append({i:int(v) for i,v in enumerate(c.c2) if v});lo.append(0);hi.append(cap)
    if fixed is not None:rows.append({i:int(v) for i,v in enumerate(c.c1) if v});lo.append(fixed);hi.append(fixed)
    cost=c.c1 if objective==0 else c.c2
    if backend=='cp_sat':
        from ortools.sat.python import cp_model
        m=cp_model.CpModel();x=[m.NewBoolVar(f'x{i}') for i in range(c.size)]
        for r,l,u in zip(rows,lo,hi):m.AddLinearConstraint(sum(v*x[i] for i,v in r.items()),int(l),int(u))
        m.Minimize(sum(int(v)*x[i] for i,v in enumerate(cost) if v));s=cp_model.CpSolver();s.parameters.num_search_workers=1;s.parameters.max_time_in_seconds=max(.001,deadline-monotonic());s.parameters.random_seed=7
        state=s.Solve(m);status={cp_model.OPTIMAL:'OPTIMAL',cp_model.FEASIBLE:'FEASIBLE',cp_model.INFEASIBLE:'INFEASIBLE',cp_model.UNKNOWN:'UNKNOWN',cp_model.MODEL_INVALID:'ERROR'}[state]
        raw=[s.Value(v) for v in x] if status in ('OPTIMAL','FEASIBLE') else None
    elif backend=='highs_milp':
        ri=[];ci=[];vals=[]
        for j,r in enumerate(rows):
            for i,v in r.items():ri.append(j);ci.append(i);vals.append(v)
        a=coo_matrix((vals,(ri,ci)),shape=(len(rows),c.size)).tocsc()
        s=milp(cost.astype(float),integrality=np.ones(c.size),bounds=Bounds(0,1),constraints=LinearConstraint(a,lo,hi),options={'time_limit':max(.001,deadline-monotonic()),'mip_rel_gap':0.0})
        status={0:'OPTIMAL',1:'FEASIBLE' if s.x is not None else 'UNKNOWN',2:'INFEASIBLE'}.get(s.status,'ERROR');raw=s.x
    else:raise ValueError('unknown backend')
    if status not in ('OPTIMAL','FEASIBLE'):return status,None
    if raw is None or not all(abs(v-round(v))<=1e-5 and 0<=round(v)<=1 for v in raw):raise RuntimeError('nonbinary result')
    x=[round(v) for v in raw]
    if not all(l<=sum(v*x[i] for i,v in r.items())<=u for r,l,u in zip(rows,lo,hi)):raise RuntimeError('constraint violation')
    g=tuple(next(a for a in d if x[a]) for d in c.domains)
    if c.evaluate(g)[0]:raise RuntimeError('graph infeasible')
    return status,g

def exact_front(c,backend='highs_milp',seconds=5):
    if backend not in ('cp_sat','highs_milp'):raise ValueError('unknown backend')
    if backend=='cp_sat':
        from ortools.sat.python import cp_model
    end=budget(seconds);front={};cap=None;calls=0;complete=False
    while end>monotonic():
        remaining=end-monotonic()
        if remaining<=0:break
        s,g=exact_solve(c,backend,0,remaining,cap);calls+=1
        if s=='ERROR':raise RuntimeError('solver rejected model or failed')
        if g is not None:insert(front,c.evaluate(g)[1],g)
        if s=='INFEASIBLE':complete=True;break
        if s!='OPTIMAL' or end<=monotonic():break
        q=c.evaluate(g)[1]
        remaining=end-monotonic()
        if remaining<=0:break
        s,h=exact_solve(c,backend,1,remaining,cap,q[0]);calls+=1
        if s=='ERROR':raise RuntimeError('solver rejected model or failed')
        if h is not None:insert(front,c.evaluate(h)[1],h)
        if s!='OPTIMAL':break
        cap=c.evaluate(h)[1][1]-1
        if cap<0:complete=True;break
    return front,{'complete_finite_quantized_front':complete,'solver_calls':calls,'backend':backend}

def ranks(pop,ev):
    # Constraint domination: any feasible dominates any infeasible, then lower violation count.
    def dom(a,b):
        va,qa=ev[a];vb,qb=ev[b]
        return va<vb or (va==vb and dominates(qa,qb))
    n=len(pop);out=[[] for _ in pop];count=[0]*n;layers=[[]]
    for i,j in combinations(range(n),2):
        if dom(pop[i],pop[j]):out[i].append(j);count[j]+=1
        elif dom(pop[j],pop[i]):out[j].append(i);count[i]+=1
    layers[0]=[i for i in range(n) if count[i]==0];result={}
    for rank,layer in enumerate(layers):
        if not layer:break
        distance=dict.fromkeys(layer,0.);nxt=[]
        for axis in range(2):
            order=sorted(layer,key=lambda i:ev[pop[i]][1][axis]);low=ev[pop[order[0]]][1][axis];high=ev[pop[order[-1]]][1][axis]
            if high>low:
                distance[order[0]]=distance[order[-1]]=float('inf')
                for j in range(1,len(order)-1):distance[order[j]]+=(ev[pop[order[j+1]]][1][axis]-ev[pop[order[j-1]]][1][axis])/(high-low)
        for i in layer:
            result[i]=(rank,-distance[i]);
            for j in out[i]:
                count[j]-=1
                if count[j]==0:nxt.append(j)
        if nxt:layers.append(nxt)
    return result

def nsga2(c,seconds=5,seed=7,popsize=48,max_generations=500):
    end=budget(seconds);rng=random.Random(seed);front={};ev={};gen=0
    if any(not d for d in c.domains):return front,{'generations':0,'evaluated_unique':0,'backend':'reference_nsga2','complete_finite_quantized_front':False}
    if not 4<=popsize<=256 or max_generations<1:raise ValueError('invalid population budget')
    def evaluate(g):
        if g not in ev:ev[g]=c.evaluate(g)
        v,q=ev[g]
        if not v:insert(front,q,g)
        return g
    def random_g():return tuple(rng.choice(d) for d in c.domains)
    pop=[]
    while len(pop)<popsize and monotonic()<end:pop.append(evaluate(random_g()))
    while len(pop)>=4 and gen<max_generations and monotonic()<end:
        r=ranks(pop,ev);children=[]
        def tournament():
            a,b=rng.sample(range(len(pop)),2);return pop[min((a,b),key=lambda i:r[i])]
        while len(children)<popsize and monotonic()<end:
            a,b=tournament(),tournament();g=tuple(rng.choice(d) if rng.random()<1/len(c.domains) else (a[i] if rng.random()<.5 else b[i]) for i,d in enumerate(c.domains));children.append(evaluate(g))
        combined=pop+children;r=ranks(combined,ev);pop=[combined[i] for i in sorted(r,key=lambda i:r[i])[:popsize]];gen+=1
    return front,{'generations':gen,'evaluated_unique':len(ev),'backend':'reference_nsga2','complete_finite_quantized_front':False}

def oracle(c,max_combinations=100000):
    from math import prod
    if prod(map(len,c.domains))>max_combinations:raise ValueError('oracle cap')
    front={};n=0
    for g in product(*c.domains):
        v,q=c.evaluate(g)
        if not v:insert(front,q,g);n+=1
    return front,n
