"""Crowded civilian geometry families, grouped by envelope width and topology."""
from copy import deepcopy
from random import Random

from .dataset_cases import audit_splits, geometry_key
from .model import Placement, parse_scenario
from .suite import canonical_hash
from .validator import adjacent, violations

GENERATOR_VERSION = "civilian-grid-v2"


def _family(width, profile, bent, seed, *, curriculum=False):
    rng=Random(seed+104729*width+7919*profile+1000003*int(bent))
    height=(7 if bent else 5)+2*profile
    cy=height//2-int(bent)
    pivot=width//2
    corridor=({(x,cy) for x in range(width)} if not bent else
              {(x,cy) for x in range(pivot+1)} |
              {(pivot,cy+1)} | {(x,cy+1) for x in range(pivot,width)})
    slots=[]
    for x in range(0,width-1,2):
        if bent and x<=pivot<=x+1:
            continue
        ycorr=cy+int(bent and x>pivot)
        for side in (-1,1):
            slots.append((x,ycorr,side))
    rng.shuffle(slots)
    density=((.42,.58),(.60,.78),(.80,1.0))[profile] if curriculum else (.80,1.0)
    count=min(len(slots),max(4,round(len(slots)*rng.uniform(*density))))
    rooms=[]; witness=[]
    for i,(x,ycorr,side) in enumerate(slots[:count]):
        rid=f"space_{i:02d}"
        a,b=rng.choice([(2,2),(2,2),(2,2),(1,2),(2,1)])
        y=ycorr-b if side<0 else ycorr+1
        rooms.append({"id":rid,"min_area_cells":a*b,
                      "shapes":[list(z) for z in sorted({(a,b),(b,a)})]})
        witness.append(Placement(rid,x,y,a,b,(x,ycorr)))
    occupied=set().union(*(p.cells() for p in witness))
    # Only block cells outside the independently checked witness and corridor.
    # Sparse obstacles plus high occupancy produce locally legal dead ends.
    free=sorted({(x,y) for x in range(width) for y in range(height)}-occupied-corridor)
    obstacle_rates=(.10,.35,.88) if curriculum else (.68,.80,.88)
    blocked={c for c in free if rng.random()<obstacle_rates[profile]}
    required=[]; forbidden=[]; relations=[]
    for i,p in enumerate(witness):
        for q in witness[i+1:]:
            touches=adjacent(p.cells(),q.cells())
            if touches and rng.random()<((.12,.30,.55)[profile] if curriculum else .55):
                required.append([p.room_id,q.room_id])
            elif not touches and rng.random()<((.03,.08,.16)[profile] if curriculum else .16):
                forbidden.append([p.room_id,q.room_id])
            if rng.random()<(.65 if touches else .30):
                relations.append([p.room_id,q.room_id,rng.randint(1,5)])
    if not relations:
        relations=[[witness[0].room_id,witness[1].room_id,1]]
    fid=f"v2-{'bent' if bent else 'straight'}-w{width:02d}-p{profile}"
    d={"id":fid,"width":width,"height":height,"delta_m":0.5,
       "corridor":[list(c) for c in sorted(corridor)],
       "blocked":[list(c) for c in sorted(blocked)],"exits":[list(min(corridor))],
       "rooms":rooms,"relations":relations,"required":required,"forbidden":forbidden}
    if violations(parse_scenario(d),tuple(witness)):
        raise RuntimeError("constructed witness is invalid")
    return d


def make_cases_v2(variants=2,seed=2026,*,curriculum=False):
    """48 base families; widths are split as groups for in-distribution cases.

    Straight: 8 train, 2 validation, 2 test width groups, 3 profiles each.
    Bent: all 12 width groups reserved for OOD, one profile each.
    This is a fresh development pilot, not the final blind test.
    """
    if type(variants) is not int or not 1<=variants<=8:
        raise ValueError("variants must be integer in 1..8")
    if type(seed) is not int or seed<0:
        raise ValueError("seed must be nonnegative integer")
    widths=list(range(8,20))
    Random(seed).shuffle(widths)
    splits={w:("validation" if i<2 else "test" if i<4 else "train")
            for i,w in enumerate(widths)}
    rows=[]
    for w in sorted(widths):
        for bent,profile,split in [(False,p,splits[w]) for p in range(3)]+[(True,w%3,"ood")]:
            root=_family(w,profile,bent,seed,curriculum=curriculum)
            if curriculum:
                root['id']=root['id'].replace('v2-','v3-')
            fid=root["id"]
            for v in range(variants):
                d=deepcopy(root)
                d["id"]=f"{fid}-v{v:02d}"
                if v:
                    d["relations"][0][2]+=10*v
                    rng=Random(seed+7919*w+113*profile+1009*int(bent)+v)
                    for edge in d["relations"][1:]:
                        edge[2]=rng.randint(1,5)
                rows.append({"family_id":fid,"split":split,
                             "geometry_sha256":geometry_key(d),
                             "scenario_sha256":canonical_hash(d),"scenario":d,
                             "expected_feasible":True,"source":"synthetic",
                             "generator_version":"civilian-grid-v3" if curriculum else GENERATOR_VERSION,
                             "template_group":f"{'bent' if bent else 'straight'}-w{w:02d}",
                             "topology":"bent" if bent else "straight",
                             "profile":profile})
    audit_splits(rows)
    return rows
