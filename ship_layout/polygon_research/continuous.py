"""Continuous wall-aligned pose generation and feasible pattern search.
Synthetic research only; fixed room shapes, fixed corridor, finite roadmap.
No claim of continuous global optimality or arbitrary shape deformation.
"""
from copy import deepcopy, copy
from itertools import combinations
from math import atan2, degrees, hypot, isfinite
from time import monotonic
import hashlib
import json

from shapely.geometry import Point, LineString
from shapely.affinity import rotate
from .access_engine import AccessProblem, TOL
from .polygon_engine import Pose
from .advanced_polygon import Compiled, exact_front, nsga2, quant, budget, insert, MAX_CANDIDATES
from .independent_access_audit import audit

def digest(p):
    return hashlib.sha256(json.dumps(p, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()

def require_source(p):
    if not isinstance(p,dict) or p.get('version')!='polygon-access-pilot-v2' or p.get('source_kind')!='declared_synthetic_research':
        raise ValueError('continuous pilot accepts declared synthetic access projects only')

def positive(x):
    if type(x) not in (float,int) or not isfinite(x) or x<=0:
        raise ValueError('positive finite step required')
    return float(x)

def pose_key(p):
    return (round(p.x,10), round(p.y,10), round(p.angle%360,9)%360)

def walls(corridor):
    # Straight CAD segments; curved geometry is not silently approximated here.
    # Merge consecutive collinear edges, including interior rings.
    from shapely.ops import linemerge
    from shapely.geometry import MultiLineString
    rings=[corridor.exterior,*corridor.interiors]
    result=[]
    for ring in rings:
        pts=list(ring.coords)[:-1]
        if len(pts)<3:continue
        def straight(a,b,c):
            u=(b[0]-a[0],b[1]-a[1]);v=(c[0]-b[0],c[1]-b[1])
            return abs(u[0]*v[1]-u[1]*v[0])<=1e-12*max(1,hypot(*u)*hypot(*v)) and u[0]*v[0]+u[1]*v[1]>0
        corners=[b for i,b in enumerate(pts) if not straight(pts[i-1],b,pts[(i+1)%len(pts)])]
        if len(corners)<3:raise ValueError('degenerate corridor ring')
        for a,b in zip(corners,corners[1:]+corners[:1]):
            if a!=b:result.append((tuple(a),tuple(b)))
    return tuple(result)

def aligned_pose(door,edge,distance,reverse=False):
    a,b=edge; dx=b[0]-a[0];dy=b[1]-a[1]; length=hypot(dx,dy)
    d0,d1=door.coords
    angle=(degrees(atan2(dy,dx)-atan2(d1[1]-d0[1],d1[0]-d0[0]))+(180 if reverse else 0))%360
    mid=door.interpolate(.5,normalized=True)
    rotated=rotate(mid,angle,origin=(0,0))
    target=(a[0]+dx*distance/length,a[1]+dy*distance/length)
    return Pose(target[0]-rotated.x,target[1]-rotated.y,angle)

def generate(project, *, per_room=16, spacing_m=.5, seconds=20):
    require_source(project);spacing=positive(spacing_m);end=budget(seconds)
    if type(per_room) is not int or not 1<=per_room<=MAX_CANDIDATES or len(project['rooms'])*per_room>MAX_CANDIDATES:
        raise ValueError('candidate capacity')
    p=AccessProblem(project);edges=walls(p.corridor);out=deepcopy(project)
    counts={};proposals=0;truncated=False
    for row in out['rooms']:
        rid=row['id'];_,door,seeds,_=p.rooms[rid];selected={};seen=set()
        def offer(pose):
            nonlocal proposals
            key=pose_key(pose)
            if key in seen:return
            seen.add(key);proposals+=1
            if p.local_valid(p.candidate(rid,pose)):selected[key]=pose
        # Preserve valid supplied seeds first (never discard them silently).
        for pose in seeds:
            if monotonic()>=end:raise TimeoutError('candidate generation deadline')
            offer(pose)
        if len(selected)>per_room:raise ValueError('valid seeds exceed per-room capacity')
        # Round-robin across walls and orientations to avoid a single wall dominating.
        tracks=[]
        for edge in edges:
            length=hypot(edge[1][0]-edge[0][0],edge[1][1]-edge[0][1])
            low=door.length/2;high=length-low
            if high+TOL<low:continue
            n=max(1,min(4*per_room,int(max(0,high-low)/spacing)+1))
            values=[(low+high)/2] if n==1 else [low+(high-low)*i/(n-1) for i in range(n)]
            values.sort(key=lambda t:(abs(t-(low+high)/2),t))
            for rev in (False,True):tracks.append((edge,rev,values))
        for i in range(max((len(t[2]) for t in tracks),default=0)):
            if len(selected)>=per_room:truncated=True;break
            for edge,rev,values in tracks:
                if monotonic()>=end:raise TimeoutError('candidate generation deadline')
                if len(selected)>=per_room:truncated=True;break
                if i<len(values):offer(aligned_pose(door,edge,values[i],rev))
        # An invalid supplied pose is retained only to represent an empty finite domain.
        # It cannot be selected by Compiled.
        row['poses']=[[q.x,q.y,q.angle] for q in selected.values()] or [[seeds[0].x,seeds[0].y,seeds[0].angle]]
        counts[rid]=len(selected)
    return out,{'valid_candidates':counts,'proposals':proposals,'capacity_truncated':truncated,
                'spacing_parameter_m':spacing,'per_room_cap':per_room,'continuous_complete':False}

def materialize(project,layout):
    p=deepcopy(project)
    for r in p['rooms']:
        q=layout[r['id']];r['poses']=[[q.x,q.y,q.angle]]
    return p

def evaluate(p,layout,*,certify=False):
    if set(layout)!=set(p.rooms):return None
    cs={k:p.candidate(k,v) for k,v in layout.items()}
    if any(not p.local_valid(c) for c in cs.values()):return None
    if any(a.polygon.intersection(b.polygon).area>1e-8 for a,b in combinations(cs.values(),2)):return None
    access=[p.access_route(c) for c in cs.values()]
    relations=[]
    for a,b,w in p.relations:
        route=p.pair_route(cs[a],cs[b])
        if route is None:return None
        relations.append(w*route[0])
    q=(sum(quant(v) for v in relations),sum(quant(v[0]) for v in access))
    if not certify:return q
    # Independent audit of the newly materialized pose domain, not of the original seed domain.
    # The shapes, constraints and corridor are unchanged.
    declared=materialize(p.project,layout)
    validator=copy(p)
    validator.rooms={k:(g,d,(layout[k],),area) for k,(g,d,_,area) in p.rooms.items()}
    cert=validator.certificates(layout)
    serial={k:[v.x,v.y,v.angle] for k,v in layout.items()}
    check=audit(declared,serial,cert)
    if not check['pass']:raise RuntimeError('continuous certificate failed: '+str(check))
    actual=(sum(quant(r['weight']*r['length_m']) for r in cert['relations']),sum(quant(r['length_m']) for r in cert['access'].values()))
    if actual!=q:raise RuntimeError('continuous objective mismatch')
    return {'objectives_mm':list(q),'layout':serial,'certificates':cert,'independent_audit':check,
            'materialized_project_sha256':digest(declared),'pose_domain':'materialized_continuous_proposal'}

def refine(project, seeds, *, seconds=5, initial_step_m=.4, min_step_m=.025, max_evaluations=2000):
    require_source(project);end=budget(seconds);step0=positive(initial_step_m);minimum=positive(min_step_m)
    if minimum>step0 or type(max_evaluations) is not int or not 1<=max_evaluations<=100000:raise ValueError('invalid refinement budget')
    p=AccessProblem(project);edges=walls(p.corridor);archive={};attempts=accepted=0;initial=[]
    def record(layout):
        d=evaluate(p,layout,certify=True)
        if d is None:raise ValueError('infeasible seed or accepted layout')
        q=tuple(d['objectives_mm']);insert(archive,q,tuple(d['layout'][k] for k in p.rooms));return q
    for seed in seeds:
        layout={k:Pose(*v) for k,v in seed.items()};q=record(layout);initial.append((layout,q))
    if not initial:return [],{'evaluations':0,'accepted':0,'continuous_complete':False}
    scale=[max(1,max(q[i] for _,q in initial)) for i in range(2)]
    def stop():return attempts>=max_evaluations or monotonic()>=end
    # Fixed scalarizations, retain all nondominated incumbents, including input seeds.
    for weight in (0.,.5,1.):
        if stop():break
        def score(q):return weight*q[0]/scale[0]+(1-weight)*q[1]/scale[1]
        layout,q=min(initial,key=lambda v:(score(v[1]),v[1]));layout=dict(layout);step=step0
        while step>=minimum-1e-12 and not stop():
            best=None
            for rid in p.rooms:
                if stop():break
                door=p.rooms[rid][1];world=p.candidate(rid,layout[rid]).door
                midpoint=world.interpolate(.5,normalized=True)
                for edge in edges:
                    if stop():break
                    line=LineString(edge)
                    # Only slide on the current supporting segment. Other orientations are
                    # explored by generated discrete seeds, not free rotation through walls.
                    if not line.buffer(TOL).covers(world):continue
                    t=line.project(midpoint);low=door.length/2;high=line.length-low
                    for delta in (-step,step):
                        if stop():break
                        nt=max(low,min(high,t+delta))
                        if abs(nt-t)<1e-12:continue
                        pt=line.interpolate(nt);old=layout[rid]
                        proposed=Pose(old.x+pt.x-midpoint.x,old.y+pt.y-midpoint.y,old.angle)
                        trial={**layout,rid:proposed};attempts+=1
                        qq=evaluate(p,trial)
                        if qq is not None and score(qq)<score(q)-1e-12 and (best is None or (score(qq),qq)<(score(best[1]),best[1])):
                            best=(trial,qq)
            if best is None:step/=2
            else:
                layout,q=best;record(layout);accepted+=1
    result=[]
    for q,values in sorted(archive.items()):
        layout={k:Pose(*v) for k,v in zip(p.rooms,values)}
        result.append(evaluate(p,layout,certify=True))
    return result,{'evaluations':attempts,'accepted':accepted,'continuous_complete':False,
                   'stopped_at_budget':stop(),'initial_step_m':step0,'min_step_m':minimum}

def run(project, *, backend='cp_sat', per_room=16, spacing_m=.5, generation_seconds=20,
        compile_seconds=30, search_seconds=5, refinement_seconds=5, seed=7):
    require_source(project)
    if backend not in ('cp_sat','highs_milp','reference_nsga2'):raise ValueError('unknown backend')
    if type(seed) is not int or not 0<=seed<=2**31-1:raise ValueError('invalid seed')
    for v in (generation_seconds,compile_seconds,search_seconds,refinement_seconds):budget(v)
    t=monotonic();generated,gmeta=generate(project,per_room=per_room,spacing_m=spacing_m,seconds=generation_seconds);gen_s=monotonic()-t
    t=monotonic();c=Compiled(generated,seconds=compile_seconds);compile_s=monotonic()-t
    t=monotonic()
    front,meta=nsga2(c,seconds=search_seconds,seed=seed) if backend=='reference_nsga2' else exact_front(c,backend=backend,seconds=search_seconds)
    search_s=monotonic()-t
    t=monotonic();baseline=[c.certify(g) for _,g in sorted(front.items())];audit_s=monotonic()-t
    t=monotonic();designs,rmeta=refine(generated,[d['layout'] for d in baseline],seconds=refinement_seconds);refine_s=monotonic()-t
    return {'version':'continuous-polygon-research-v1','input_sha256':digest(project),'generated_project_sha256':digest(generated),
            'verified_real_vessel':False,'training_eligible':False,'continuous_complete':False,
            'status':'FEASIBLE_ALTERNATIVES' if designs else 'NO_FEASIBLE_FOUND',
            'backend':backend,'generation':gmeta,'finite_search':meta,'refinement':rmeta,
            'timing_s':{'generation':gen_s,'compile':compile_s,'finite_search':search_s,'baseline_audit':audit_s,'refinement_and_audit':refine_s},
            'baseline':baseline,'designs':designs}
