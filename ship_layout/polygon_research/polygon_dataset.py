"""Exact completion labels for finite synthetic geometry families. No vessel source data."""
import random
from itertools import product
from math import prod
import hashlib,json
import numpy as np
from shapely.geometry import Polygon, box, mapping, LineString
from .continuous import generate
from .advanced_polygon import Compiled
from .polygon_features import Encoder, VERSION

def family(i,n=None):
    rng=random.Random(20261208+i);n=n or 4+i%2
    width=round(2+n*1.6+rng.uniform(.1,1.2),3);cw=round(rng.uniform(1.2,1.9),3)
    bottom=2.;top=bottom+cw;height=top+2.
    boundary=Polygon([(0,0),(width,0),(width,height-.3),(width-.5,height),(0,height)])
    rooms=[]
    for k in range(n):
        w=round(rng.uniform(.94,1.38),3);d=round(rng.uniform(1.12,1.65),3);cut=round(rng.uniform(.12,.32),3)
        g=Polygon([(0,0),(w,0),(w,d-cut),(w-cut,d),(0,d)]) if (k+i)%3 else Polygon([(0,0),(w,0),(w,d),(w*.6,d),(w*.6,d-cut),(0,d-cut)])
        x=round(.35+1.6*k,3)
        pose=[x,top,0] if (k+i)%2==0 else [x+w,bottom,180]
        rooms.append({"id":str(k),"shape":mapping(g),"door":mapping(LineString([(w/2-.4,0),(w/2+.4,0)])),
            "min_area_m2":float(g.area*.98),"poses":[pose]})
    rel=[[str(a),str(a+1),rng.randint(1,4)] for a in range(n-1)]
    for a in range(n):
        for b in range(a+2,n):
            if rng.random()<.24:rel.append([str(a),str(b),rng.randint(1,3)])
    p={"version":"polygon-access-pilot-v2","source_kind":"declared_synthetic_research","boundary":mapping(boundary),
        "corridor":mapping(box(0,bottom,width,top)),"exclusions":[mapping(box(width-.35,0,width,.55))],
        "rooms":rooms,"relations":rel,"access":{"clearance_radius_m":.2,"min_door_width_m":.7,"max_door_to_access_m":width+3,
            "access_points":{"left":[.45,bottom+cw/2],**({"right":[width-.45,bottom+cw/2]} if i%3 else {})},"waypoints":[]}}
    generated,meta=generate(p,per_room=6,spacing_m=.65,seconds=20)
    return generated

def partition(i):return "train" if i<16 else "validation" if i<22 else "test"

def labels(c,enc,i,max_groups=28):
    if prod(map(len,c.domains))>100000:raise ValueError("label oracle cap")
    best={};feasible=[]
    for g in product(*c.domains):
        v,q=c.evaluate(g)
        if v:continue
        s=enc.scalar(q);feasible.append(g)
        for k in range(1,len(g)+1):
            key=g[:k];best[key]=min(best.get(key,2.),s)
    if not feasible:raise RuntimeError("synthetic family lacks feasible completion")
    rng=random.Random(8000+i)
    prefixes={()}
    order=list(feasible);rng.shuffle(order)
    # Sample feasible prefixes at all depths; sibling actions may have no completion.
    for g in order:
        for k in range(1,len(g)):
            prefixes.add(g[:k])
            if len(prefixes)>=max_groups:break
        if len(prefixes)>=max_groups:break
    groups=[]
    for p in sorted(prefixes):
        actions=[]
        if len(p)==enc.n:continue
        for a in c.domains[len(p)]:
            q=p+(a,);state=enc.state(q)
            if state is None:continue # exact logical contradiction, not a learned decision
            f=enc.encode(q,state);y=best.get(q,2.)
            actions.append((q,f,y))
        if len(actions)>=2 and max(x[2] for x in actions)-min(x[2] for x in actions)>1e-8:groups.append(actions)
    if not groups:raise RuntimeError("no informative action groups")
    return groups,len(feasible)

def build():
    rows=[];projects={};summary=[];seen=set();gid=0
    for i in range(28):
        p=family(i);h=hashlib.sha256(json.dumps(p["boundary"],sort_keys=True).encode()).hexdigest()
        if h in seen:raise RuntimeError("duplicate family boundary")
        seen.add(h);c=Compiled(p);enc=Encoder(c);groups,count=labels(c,enc,i)
        projects[i]=p; start=len(rows)
        for group in groups:
            for _,f,y in group:rows.append((*f,y,gid,i,partition(i)))
            gid+=1
        summary.append({"family":i,"split":partition(i),"rooms":enc.n,"actions":len(rows)-start,"groups":len(groups),
            "feasible_completions":count,"boundary_sha256":h})
        c.p.road.route.cache_clear()
    t,n,e,m,y,g,f,s=zip(*rows)
    data=dict(tab=np.stack(t),nodes=np.stack(n),edges=np.stack(e),mask=np.stack(m),target=np.array(y,np.float32),
        group=np.array(g),family=np.array(f),split=np.array(s))
    return data,projects,summary
