"""Research polygon placement prototype: declared synthetic cases only.
Finite explicit poses, continuous GEOS geometry checks; no real-deck admission.
"""
from dataclasses import dataclass
from itertools import combinations
from math import isfinite
from time import monotonic
from shapely.geometry import shape, LineString
from shapely.affinity import rotate, translate
from shapely.ops import unary_union

EPS=1e-8 # numeric area tolerance (m2), not engineering clearance

@dataclass(frozen=True)
class Pose:
    x: float
    y: float
    angle: float=0.

@dataclass(frozen=True)
class Candidate:
    room: str
    pose: Pose
    polygon: object
    door: object

def geom(raw,kind='polygon'):
    g=shape(raw)
    types=('Polygon','MultiPolygon') if kind=='polygon' else ('LineString',)
    if g.geom_type not in types or g.is_empty or not g.is_valid or not all(isfinite(x) for x in g.bounds): raise ValueError('invalid geometry')
    if kind=='polygon' and g.area<=EPS or kind=='line' and g.length<=EPS: raise ValueError('degenerate geometry')
    return g

def transform(g,p):
    return translate(rotate(g,p.angle,origin=(0,0)),p.x,p.y)

class PolygonProblem:
    def __init__(self, project):
        if project.get('version')!='polygon-placement-pilot-v1' or project.get('source_kind')!='declared_synthetic_research':
            raise ValueError('only declared synthetic research pilot supported; real review input blocked')
        self.boundary=geom(project['boundary']);self.corridor=geom(project['corridor'])
        if self.corridor.geom_type!='Polygon' or not self.boundary.covers(self.corridor): raise ValueError('corridor must be connected and contained')
        ex=[geom(x) for x in project['exclusions']]; self.obstacles=unary_union(ex)
        if any(not self.boundary.covers(g) for g in ex) or self.obstacles.intersection(self.corridor).area>EPS: raise ValueError('exclusion inconsistent with boundary/corridor')
        self.rooms={};self.relations=[]
        for r in project['rooms']:
            rid=r['id'];g=geom(r['shape']);d=geom(r['door'],'line');minimum=r['min_area_m2']
            if rid in self.rooms or g.geom_type!='Polygon' or not isfinite(minimum) or minimum<=0 or g.area+EPS<minimum or not g.boundary.buffer(1e-8).covers(d):raise ValueError('invalid room or door')
            poses=tuple(Pose(*v) for v in r['poses'])
            if not poses or len(set(poses))!=len(poses) or any(not all(isfinite(a) for a in (p.x,p.y,p.angle)) for p in poses):raise ValueError('invalid finite pose set')
            self.rooms[rid]=(g,d,poses,minimum)
        if not self.rooms:raise ValueError('empty program')
        for a,b,w in project['relations']:
            if a==b or a not in self.rooms or b not in self.rooms or not isfinite(w) or w<=0:raise ValueError('invalid relation')
            self.relations.append((a,b,w))
    def candidate(self,rid,p):
        g,d,_,_=self.rooms[rid];return Candidate(rid,p,transform(g,p),transform(d,p))
    def local_valid(self,c):
        return (self.boundary.covers(c.polygon) and c.polygon.intersection(self.corridor).area<=EPS
                and c.polygon.intersection(self.obstacles).area<=EPS and self.corridor.boundary.buffer(1e-8).covers(c.door))
    def audit(self,layout):
        if set(layout)!=set(self.rooms):return False
        cs=[]
        for rid,p in layout.items():
            if p not in self.rooms[rid][2]:return False
            c=self.candidate(rid,p)
            if not self.local_valid(c):return False
            cs.append(c)
        return all(a.polygon.intersection(b.polygon).area<=EPS for a,b in combinations(cs,2))
    def objective(self,layout):
        g={rid:self.candidate(rid,p).polygon.centroid for rid,p in layout.items()}
        return sum(w*g[a].distance(g[b]) for a,b,w in self.relations)
    def solve(self,max_nodes=100000,seconds=5):
        if type(max_nodes)!=int or max_nodes<1 or not isfinite(seconds) or seconds<=0:raise ValueError('invalid budget')
        end=monotonic()+seconds;nodes=0;best=None;score=float('inf');complete=True;feasible=0
        domains={}
        for rid,(_,_,poses,_) in self.rooms.items():
            domains[rid]=[]
            for p in poses:
                if monotonic()>=end:return {'status':'BUDGET_EXHAUSTED','layout':None,'nodes':0,'feasible':0,'score':None,'domain_sizes':None}
                c=self.candidate(rid,p)
                if self.local_valid(c):domains[rid].append(c)
        order=sorted(domains,key=lambda r:(len(domains[r]),r))
        def visit(selected):
            nonlocal nodes,best,score,complete,feasible
            if nodes>=max_nodes or monotonic()>=end:complete=False;return
            nodes+=1
            if len(selected)==len(order):
                p={c.room:c.pose for c in selected}
                if not self.audit(p):raise RuntimeError('audit rejected solver result')
                feasible+=1;s=self.objective(p)
                if s<score:best=p;score=s
                return
            for c in domains[order[len(selected)]]:
                if not complete:break
                if all(c.polygon.intersection(b.polygon).area<=EPS for b in selected):visit(selected+[c])
        visit([])
        status=('FINITE_POSE_OPTIMUM' if best is not None else 'FINITE_POSE_INFEASIBLE') if complete else ('FEASIBLE_BUDGET_LIMIT' if best is not None else 'BUDGET_EXHAUSTED')
        return {'status':status,'layout':best,'nodes':nodes,'feasible':feasible,'score':score if best is not None else None,'domain_sizes':{r:len(v) for r,v in domains.items()}}
