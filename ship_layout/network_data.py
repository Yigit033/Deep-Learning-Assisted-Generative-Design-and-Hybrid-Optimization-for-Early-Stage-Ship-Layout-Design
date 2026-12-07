"""Development-only network scenarios and deterministic bounded constructive teacher."""
from collections import Counter
from random import Random
from .concept_project import compile_project,NETWORK_VERSION
from .engineering_comparison import rect
from .tabular_features import FeatureContext
from .network_features import NetworkEncoder
from .advanced import compatible
from .learning_data import diverse_actions,_placement
from .validator import objectives
from .metrics import reference_point
from .suite import canonical_hash

VERSION="network-development-v1"

def project(i):
    # Unique envelope and topology per root; no product examples used.
    n=8+4*(i%5);L=24+2*i;W=10+2*(i%3)
    cy=W/2-1;cw=2;bx=L//2-1
    segments=[rect(0,cy,L,cw),rect(bx,0,2,W)]
    if i%3==1:segments[1]=rect(bx,cy,2,W-cy)
    elif i%3==2:segments[1]=rect(bx,0,2,cy+cw)
    from shapely.ops import unary_union
    from .metric_geometry import polygon
    g=unary_union([polygon(r) for r in segments])
    hall={"shell":[list(p) for p in g.exterior.coords],"holes":[]}
    zones={"sw":rect(1,0,bx-1,cy),"se":rect(bx+2,0,L-bx-3,cy),
           "nw":rect(1,cy+cw,bx-1,W-cy-cw),"ne":rect(bx+2,cy+cw,L-bx-3,W-cy-cw)}
    names=list(zones);rooms=[];rules={};relations=[]
    for j in range(n):
        rid=f"r{j:02d}";w=2 if (i+j)%3==0 else 2.5;h=2.5
        rooms.append({"id":rid,"min_area_m2":w*h,"shapes_m":[[w,h],[h,w]] if w!=h else [[w,h]]})
        rules[rid]={"zone":names[j%4],"min_side_m":min(w,h),"min_contact_m":1.,"max_corridor_path_m":L+W}
        if j>=4:relations.append([f"r{j-4:02d}",rid,1+(i+j)%4])
        if j%4==3:relations.append([f"r{j-3:02d}",rid,2])
    exits=[[.25,cy+.25],[L-.25,cy+cw-.25]]
    return {"version":NETWORK_VERSION,"design":{"id":f"network-dev-{i:02d}","source_kind":"declared_concept_design","units":"m","delta_m":.5,
            "boundary":rect(0,0,L,W),"circulation":hall,"exclusions":[rect(0,0,1,1)],"access_points_m":exits,
            "rooms":rooms,"relations":relations,"required":[],"forbidden":[]},
            "requirements":{"rule_version":"metric-engineering-v1","basis":"declared_project_requirements","corridor_min_width_m":2,
            "zones":zones,"rooms":rules},"corridor_segments":segments}

def complete(c,ctx,prefix,seed):
    """Three bounded greedy completions, not an exhaustive solver. Unknown is not negative."""
    s=c.scenario;ref=reference_point(s);best=None
    for k in range(3):
        rng=Random(seed+k);chosen=list(prefix);used={p.room_id for p,_,_ in chosen}
        order=sorted((rid for rid in ctx.domains if rid not in used),key=lambda rid:(len(ctx.domains[rid]),rid))
        for rid in order:
            domain=ctx.domains[rid]
            if not domain:break
            offset=rng.randrange(len(domain))
            found=None
            for j in range(len(domain)):
                item=domain[(offset+j)%len(domain)]
                if all(compatible(s,item[0],item[1],item[2],p,m) for p,m,_ in chosen):
                    found=item;break
            if found is None:break
            chosen.append(found)
        if len(chosen)!=len(s.rooms):continue
        layout=tuple(sorted(p for p,_,_ in chosen));q=objectives(s,layout);c.validate(layout)
        cost=q[0]*ref[1]+q[1]*ref[0]
        candidate=(cost,q,layout)
        if best is None or candidate<best:best=candidate
    return best

def samples(c,seed,groups=6,actions=6):
    ctx=FeatureContext(c.scenario,c.accepts);enc=NetworkEncoder(c,ctx)
    rng=Random(seed);s=c.scenario;ref=reference_point(s)
    order=sorted(ctx.domains,key=lambda r:(len(ctx.domains[r]),r));rows=[];seen=set()
    for attempt in range(groups*4):
        if len(seen)>=groups:break
        prefix=[];depth=rng.randrange(len(order))
        for rid in order[:depth]:
            legal=[v for v in ctx.domains[rid] if ctx.legal(v,prefix)]
            if not legal:break
            prefix.append(rng.choice(legal))
        target=order[len(prefix)];partial=tuple(v[0] for v in prefix)
        key=canonical_hash([s.id,[_placement(p) for p in partial],target])
        if key in seen:continue
        legal=[v for v in ctx.domains[target] if ctx.legal(v,prefix)]
        if not legal:continue
        seen.add(key);rollout_seed=rng.randrange(2**31)
        for item in diverse_actions(legal,actions,rng):
            g=enc.encode(partial,target,item[0]);best=complete(c,ctx,prefix+[item],rollout_seed)
            rows.append({"scenario":s.id,"family":s.id,"group":key,"partial":[_placement(p) for p in partial],"action":_placement(item[0]),"target":target,
                         "rollout_seed":rollout_seed,"x":g["tabular"],"graph":g,"cost":best[0]/(ref[0]*ref[1]) if best else None,
                         "outcome":"FOUND" if best else "UNKNOWN_BUDGET",
                         "witness":[_placement(p) for p in best[2]] if best else None})
    return rows

def build():
    # Fixed split before labels. Different envelope dimensions and topology roots.
    cases={"train":[project(i) for i in range(12)],"validation":[project(i) for i in range(12,18)]}
    rows={};counts={}
    for split,projects in cases.items():
        rs=[]
        for i,p in enumerate(projects):
            rr=samples(compile_project(p),771+i,groups=6,actions=6)
            rs.extend(rr);print("NETWORK_DATA",split,p["design"]["id"],len(rr),flush=True)
        groups={}
        for r in rs:groups.setdefault(r["group"],set()).add(r["cost"])
        informative=sum(len(v-{None})>=2 for v in groups.values())
        counts[split]={"actions":len(rs),"groups":len(groups),"informative_groups":informative,"outcomes":dict(Counter(r["outcome"] for r in rs))}
        if informative<(12 if split=="train" else 6):raise ValueError("insufficient informative development groups")
        rows[split]=rs
    return cases,rows,counts
