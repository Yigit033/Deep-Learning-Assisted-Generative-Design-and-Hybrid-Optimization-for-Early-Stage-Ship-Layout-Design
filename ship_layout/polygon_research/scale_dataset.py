"""Synthetic crowded two-bank layouts, bounded completion labels and family splits."""
import random,hashlib,json
from math import ceil,prod
from collections import Counter
import numpy as np
from shapely.geometry import Polygon,box,mapping,LineString
from .advanced_polygon import Compiled
from .scale_engine import ScaleEncoder,teacher,MAX_ROOMS

def split(i):
    return "train" if i<16 else "validation" if i<20 else "test"

def size(i):
    if i<16:return (8,12,16,24)[i%4]
    if i<20:return (16,24)[i%2]
    return (16,24,32)[(i-20)%3]

def family(i,n=None,alternatives=12):
    rng=random.Random(316000+i);n=n or size(i)
    if not 1<=n<=32 or not 2<=alternatives<=16:raise ValueError("family capacity")
    pitch=round(rng.uniform(1.40,1.58),3);columns=ceil(n/2)+2;width=round(2+pitch*columns,3)
    cw=round(rng.uniform(2.40,3.00),3);bottom=2.4;top=round(bottom+cw,3);height=round(top+2.4,3)
    boundary=Polygon([(0,0),(width-.4,0),(width,.4),(width,height-.4),(width-.4,height),(0,height)])
    corr=box(0,bottom,width,top);waypoints=[]
    if i%3==1:
        mid=width/2;cy=(top+bottom)/2;hole=box(mid-.32,cy-.22,mid+.32,cy+.22)
        corr=corr.difference(hole)
        waypoints=[[mid+dx,cy+dy] for dx in (-.6,.6) for dy in (-.5,.5)]
    slots=[(round(1+pitch*k,3),side) for k in range(columns) for side in (0,1)]
    homes=slots.copy();rng.shuffle(homes);homes=homes[:n]
    rooms=[]
    for k,(home,side) in enumerate(homes):
        w=round(rng.uniform(1.03,1.30),3);d=round(rng.uniform(1.30,2.02),3);cut=round(rng.uniform(.12,.33),3)
        if (i+k)%3==0:g=Polygon([(0,0),(w,0),(w,d),(w*.65,d),(w*.65,d-cut),(0,d-cut)])
        elif (i+k)%3==1:g=Polygon([(0,0),(w,0),(w,d-cut),(w-cut,d),(0,d)])
        else:g=Polygon([(0,0),(w,0),(w,d),(cut,d),(0,d-cut)])
        def pose(center,s):return [center-w/2,top,0] if s==0 else [center+w/2,bottom,180]
        choices=[pose(home,side)];others=[s for s in slots if s!=(home,side)];rng.shuffle(others)
        for x,s in others:
            if len(choices)>=alternatives:break
            # Some candidates straddle adjacent slots, increasing geometric conflicts.
            shift=rng.choice([0.,0.,-.26,.26])
            choices.append(pose(x+shift,s))
        rooms.append({"id":str(k),"shape":mapping(g),"door":mapping(LineString([(w/2-.4,0),(w/2+.4,0)])),
                      "min_area_m2":float(g.area*.98),"poses":choices})
    rel=[[str(k),str(k+1),rng.randint(1,5)] for k in range(n-1)]
    for a in range(n):
        for b in range(a+2,n):
            if rng.random()<min(.22,3/n):rel.append([str(a),str(b),rng.randint(1,4)])
    p={"version":"polygon-access-pilot-v2","source_kind":"declared_synthetic_research","boundary":mapping(boundary),
       "corridor":mapping(corr),"exclusions":[mapping(box(width-.25,1,width,1.7))],
       "rooms":rooms,"relations":rel,"access":{"clearance_radius_m":.2,"min_door_width_m":.7,"max_door_to_access_m":2*width,
          "access_points":{"left":[.5,(top+bottom)/2],**({"right":[width-.5,(top+bottom)/2]} if i%3 else {})},"waypoints":waypoints}}
    return p

def compile_family(i,n=None,alternatives=12):
    p=family(i,n,alternatives);c=Compiled(p,seconds=120);e=ScaleEncoder(c)
    # The generator's constructive seed is explicit and independently audited.
    homes=[]
    for row,domain in zip(p["rooms"],c.domains):
        pose=tuple(row["poses"][0])
        match=[a for a in domain if (c.candidates[a].pose.x,c.candidates[a].pose.y,c.candidates[a].pose.angle)==pose]
        if len(match)!=1:raise RuntimeError("home pose invalid")
        homes.append(match[0])
    home=tuple(homes);c.certify(home)
    return c,e,home

def label_groups(e,home,i,max_groups=30):
    rng=random.Random(92000+i);prefixes={()}
    seeds=[home];root=e.root()
    # Sample multiple feasible trajectories, not just the known constructive seed.
    for q in rng.sample(e.children(root),min(4,len(e.children(root)))):
        r=teacher(e,q,node_cap=3*e.n+12,leaf_cap=2)
        if r["genes"] is not None:seeds.append(r["genes"])
    pool=list({g[:k] for g in seeds for k in range(1,len(g))});pool.sort();rng.shuffle(pool)
    prefixes.update(pool[:max_groups-1])
    groups=[];stats=Counter()
    for p in sorted(prefixes):
        s=e.follow(p);actions=[]
        for q in e.children(s):
            r=teacher(e,q,node_cap=max(36,2*e.n+12),leaf_cap=2)
            stats["attempted"]+=1;stats["teacher_nodes"]+=r["nodes"]
            if r["score"] is None:
                stats["proven_infeasible" if r["complete"] else "unknown"]+=1;continue
            stats["exact" if r["complete"] else "bounded"]+=1
            if e.c.evaluate(r["genes"])[0]:raise RuntimeError("invalid teacher completion")
            actions.append((e.encode(q,pad=MAX_ROOMS),r["score"],e.scalar(q.lower),r["complete"]))
        if len(actions)>1 and max(a[1] for a in actions)-min(a[1] for a in actions)>1e-7:groups.append(actions)
    return groups,dict(stats)

def build():
    rows=[];summary=[];gid=0;seen=set()
    for i in range(26):
        c,e,home=compile_family(i);groups,stats=label_groups(e,home,i)
        if not groups:raise RuntimeError("no labeled sibling group")
        h=hashlib.sha256(json.dumps(c.project["boundary"],sort_keys=True).encode()).hexdigest()
        if h in seen:raise RuntimeError("duplicate family")
        seen.add(h);start=len(rows)
        for group in groups:
            for f,y,lb,exact in group:rows.append((*f,y,lb,exact,gid,i,split(i)))
            gid+=1
        row={"family":i,"split":split(i),"rooms":e.n,"actions":len(rows)-start,"groups":len(groups),"candidates":c.n,
             "conflicts":len(c.conflicts),"theoretical_combinations":str(prod(map(len,c.domains))),"teacher":stats,"boundary_sha256":h}
        summary.append(row);print("SCALE_DATA "+json.dumps(row),flush=True);e.clear();c.p.road.route.cache_clear()
    t,n,e,m,y,l,x,g,f,s=zip(*rows)
    return dict(tab=np.stack(t),nodes=np.stack(n),edges=np.stack(e),mask=np.stack(m),target=np.array(y,np.float32),
                lower=np.array(l,np.float32),exact=np.array(x,bool),group=np.array(g),family=np.array(f),split=np.array(s)),summary
