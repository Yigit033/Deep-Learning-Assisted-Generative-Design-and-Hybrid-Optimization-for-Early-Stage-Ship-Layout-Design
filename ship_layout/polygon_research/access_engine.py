"""Finite visibility-roadmap access pilot. Metres, declared synthetic research only.
No automatic door inference, room-interior travel, egress or ship-class certification.
"""
from itertools import combinations
from math import isfinite, hypot
from heapq import heappush, heappop
from functools import lru_cache
from shapely.geometry import Point, LineString, Polygon
from .polygon_engine import PolygonProblem, Pose, geom

TOL=1e-8
MAX_WAYPOINTS=160

def number(x):
    if type(x) not in (float,int) or not isfinite(x) or x<=0: raise ValueError('positive finite number required')
    return float(x)

def xy(raw):
    if not isinstance(raw,(tuple,list)) or len(raw)!=2 or any(type(v) not in (int,float) or not isfinite(v) for v in raw):raise ValueError('finite XY required')
    return tuple(map(float,raw))

def safe_segment(corridor,a,b,r):
    g=Point(a) if a==b else LineString([a,b])
    # Exact geometric distance predicate, not sampled line or polygonal buffer.
    return corridor.covers(g) and g.distance(corridor.boundary)>=r

def portal(room,corridor,door,r,width):
    coords=list(door.coords)
    if len(coords)!=2 or door.length+TOL<max(width,2*r):return None
    # Direct shared boundary only. Wall-thickness gaps need an explicit future portal volume.
    if not room.boundary.buffer(TOL).covers(door) or not corridor.boundary.buffer(TOL).covers(door):return None
    a,b=coords; dx,dy=b[0]-a[0],b[1]-a[1]; length=hypot(dx,dy)
    u=(dx/length,dy/length);n=(-u[1],u[0]);m=((a[0]+b[0])/2,(a[1]+b[1])/2)
    depth=r+1e-6
    def side(sign):
        p=(m[0]+sign*n[0]*depth,m[1]+sign*n[1]*depth)
        q=(m[0]-u[0]*r,m[1]-u[1]*r);s=(m[0]+u[0]*r,m[1]+u[1]*r)
        strip=Polygon([q,s,(s[0]+sign*n[0]*depth,s[1]+sign*n[1]*depth),(q[0]+sign*n[0]*depth,q[1]+sign*n[1]*depth)])
        return p,strip
    for sign in (1,-1):
        c,cs=side(sign);i,rs=side(-sign)
        if corridor.buffer(TOL).covers(cs) and room.buffer(TOL).covers(rs) and safe_segment(corridor,c,c,r) and safe_segment(room,i,i,r) and safe_segment(corridor.union(room),i,c,r):return c,i,m
    return None

class Roadmap:
    def __init__(self,corridor,waypoints,r):
        self.corridor=corridor;self.r=r;self.points=tuple(xy(v) for v in waypoints)
        if len(self.points)>MAX_WAYPOINTS or len(set(self.points))!=len(self.points):raise ValueError('waypoint limit or duplicate')
        if any(not safe_segment(corridor,p,p,r) for p in self.points):raise ValueError('waypoint violates clearance')
        self.adj=[[] for _ in self.points]
        for i,j in combinations(range(len(self.points)),2):
            a,b=self.points[i],self.points[j]
            if safe_segment(corridor,a,b,r):
                d=hypot(a[0]-b[0],a[1]-b[1]);self.adj[i].append((j,d));self.adj[j].append((i,d))
    @lru_cache(maxsize=8192)
    def route(self,a,b):
        if not all(safe_segment(self.corridor,p,p,self.r) for p in (a,b)):return None
        if a==b:return (0.,(a,))
        pts=self.points+(a,b);n=len(self.points);adj=[list(v) for v in self.adj]+[[],[]]
        for i,j in [(i,k) for k in (n,n+1) for i in range(n)]+[(n,n+1)]:
            p,q=pts[i],pts[j]
            if safe_segment(self.corridor,p,q,self.r):
                d=hypot(p[0]-q[0],p[1]-q[1]);adj[i].append((j,d));adj[j].append((i,d))
        dist={n:0.};parent={};queue=[(0.,n)]
        while queue:
            d,i=heappop(queue)
            if d!=dist[i]:continue
            if i==n+1:
                path=[i]
                while path[-1]!=n:path.append(parent[path[-1]])
                return d,tuple(pts[j] for j in reversed(path))
            for j,w in adj[i]:
                if d+w<dist.get(j,float('inf')):dist[j]=d+w;parent[j]=i;heappush(queue,(d+w,j))
        return None

class AccessProblem(PolygonProblem):
    def __init__(self,project):
        if project.get('version')!='polygon-access-pilot-v2':raise ValueError('access schema required')
        if project.get('source_kind')!='declared_synthetic_research':raise ValueError('real geometry blocked')
        super().__init__({**project,'version':'polygon-placement-pilot-v1'})
        self.project=project;spec=project['access'];self.r=number(spec['clearance_radius_m']);self.width=number(spec['min_door_width_m']);self.limit=number(spec['max_door_to_access_m'])
        self.exits={k:xy(v) for k,v in spec['access_points'].items()}
        if not self.exits or any(not safe_segment(self.corridor,p,p,self.r) for p in self.exits.values()):raise ValueError('invalid access endpoint')
        self.road=Roadmap(self.corridor,spec['waypoints'],self.r)
    def portal(self,c):return portal(c.polygon,self.corridor,c.door,self.r,self.width)
    def access_route(self,c):
        p=self.portal(c)
        if p is None:return None
        a,_,m=p; routes=[]
        for k,b in self.exits.items():
            route=self.road.route(a,b)
            if route is not None:routes.append((route[0]+hypot(a[0]-m[0],a[1]-m[1]),k,(m,)+route[1]))
        return min(routes) if routes else None
    def local_valid(self,c):
        if not super().local_valid(c):return False
        route=self.access_route(c)
        return route is not None and route[0]<=self.limit
    def pair_route(self,a,b):
        p=self.portal(a);q=self.portal(b)
        if p is None or q is None:return None
        route=self.road.route(p[0],q[0])
        if route is None:return None
        return route[0]+Point(p[0]).distance(Point(p[2]))+Point(q[0]).distance(Point(q[2])),(p[2],)+route[1]+(q[2],)
    def audit(self,layout):
        return super().audit(layout) and all(self.pair_route(self.candidate(a,layout[a]),self.candidate(b,layout[b])) is not None for a,b,w in self.relations)
    def objective(self,layout):
        return sum(w*self.pair_route(self.candidate(a,layout[a]),self.candidate(b,layout[b]))[0] for a,b,w in self.relations)
    def solve(self,*args,**kwargs):
        # Parent assumes every nonoverlapping leaf passes audit. Disconnected relation pairs
        # must be pruned explicitly, not treated as internal audit errors.
        from time import monotonic
        max_nodes=kwargs.pop('max_nodes',100000);seconds=kwargs.pop('seconds',5)
        if args or kwargs or type(max_nodes)!=int or max_nodes<1:raise ValueError('invalid budget')
        end=monotonic()+number(seconds);domains={};nodes=feasible=0;best=None;score=float('inf');complete=True
        for rid,(_,_,poses,_) in self.rooms.items():
            domains[rid]=[]
            for p in poses:
                if monotonic()>=end:return {'status':'BUDGET_EXHAUSTED','layout':None,'nodes':0,'feasible':0,'score':None,'domain_sizes':None}
                c=self.candidate(rid,p)
                if self.local_valid(c):domains[rid].append(c)
        order=sorted(domains,key=lambda k:(len(domains[k]),k));related={frozenset((a,b)) for a,b,w in self.relations}
        def visit(selected):
            nonlocal nodes,feasible,best,score,complete
            if nodes>=max_nodes or monotonic()>=end:complete=False;return
            nodes+=1
            if len(selected)==len(order):
                layout={c.room:c.pose for c in selected}
                if not self.audit(layout):raise RuntimeError('audit failed')
                s=self.objective(layout);feasible+=1
                if s<score:best=layout;score=s
                return
            for c in domains[order[len(selected)]]:
                if not complete:return
                if all(c.polygon.intersection(b.polygon).area<=1e-8 and (frozenset((c.room,b.room)) not in related or self.pair_route(c,b) is not None) for b in selected):visit(selected+[c])
        visit([])
        status=('FINITE_ROADMAP_POSE_OPTIMUM' if best else 'NO_LAYOUT_IN_FINITE_ROADMAP') if complete else ('FEASIBLE_BUDGET_LIMIT' if best else 'BUDGET_EXHAUSTED')
        return {'status':status,'layout':best,'nodes':nodes,'feasible':feasible,'score':score if best else None,'domain_sizes':{k:len(v) for k,v in domains.items()}}
    def certificates(self,layout):
        if not self.audit(layout):raise ValueError('invalid layout')
        cs={k:self.candidate(k,p) for k,p in layout.items()};access={};pairs=[]
        for k,c in cs.items():
            d,e,path=self.access_route(c);a,i,m=self.portal(c);access[k]={'endpoint':e,'length_m':d,'path':path,'room_anchor':i}
        for a,b,w in self.relations:
            d,path=self.pair_route(cs[a],cs[b]);pairs.append({'a':a,'b':b,'weight':w,'length_m':d,'path':path})
        return {'access':access,'relations':pairs}
