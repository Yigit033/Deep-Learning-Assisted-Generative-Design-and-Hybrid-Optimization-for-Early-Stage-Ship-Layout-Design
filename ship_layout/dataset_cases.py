"""Deterministic synthetic civilian scenario families and grouped split."""
from copy import deepcopy
from random import Random
from .model import Placement, parse_scenario
from .validator import adjacent, violations
from .suite import canonical_hash

GENERATOR_VERSION = "civilian-grid-v1"


def geometry_key(d):
    """Group by envelope/circulation, ignoring identifiers and functional weights."""
    return canonical_hash({k:d[k] for k in ("width","height","delta_m","corridor","blocked","exits")})


def family(index, seed):
    if not 0 <= index < 96:
        raise ValueError("family index must be in 0..95")
    rng=Random(seed+104729*index)
    w=8+index%12
    h=7+2*((index//12)%4)
    bent=index>=48
    cy=h//2
    pivot=w//2
    corridor=({(x,cy) for x in range(w)} if not bent else
              {(x,cy) for x in range(pivot+1)} |
              {(pivot,cy+1)} | {(x,cy+1) for x in range(pivot,w)})
    # Construct nonoverlapping room witnesses, then derive compatible constraints.
    slots=[]
    for x in range(0,w-1,2):
        for side in (-1,1):
            if bent and x<=pivot<=x+1:
                continue
            ycorr=cy+int(bent and x>pivot)
            y=ycorr-2 if side==-1 else ycorr+1
            slots.append((x,y,ycorr))
    rng.shuffle(slots)
    count=min(len(slots),rng.randint(4,8))
    chosen=slots[:count]
    rooms=[]
    witness=[]
    for i,(x,y,door_y) in enumerate(chosen):
        rid=f"space_{i:02d}"
        shape=rng.choice([(2,2),(2,1),(1,2)])
        a,b=shape
        if y<door_y:
            y=door_y-b
        rooms.append({"id":rid,"min_area_cells":a*b,
                      "shapes":[list(v) for v in sorted({(a,b),(b,a)})]})
        witness.append(Placement(rid,x,y,a,b,(x,door_y)))
    required=[]; forbidden=[]
    for i,p in enumerate(witness):
        for q in witness[i+1:]:
            if rng.random()<.15:
                (required if adjacent(p.cells(),q.cells()) else forbidden).append([p.room_id,q.room_id])
    edges=[]
    for i,p in enumerate(witness):
        for q in witness[i+1:]:
            if rng.random()<.45:
                edges.append([p.room_id,q.room_id,rng.randint(1,5)])
    if not edges:
        edges=[[witness[0].room_id,witness[1].room_id,1]]
    d={"id":f"family-{index:03d}","width":w,"height":h,"delta_m":0.5,
       "corridor":[list(c) for c in sorted(corridor)],"blocked":[],
       "exits":[list(min(corridor))],"rooms":rooms,"relations":edges,
       "required":required,"forbidden":forbidden}
    if violations(parse_scenario(d),tuple(witness)):
        raise RuntimeError("constructed witness invalid")
    return d


def make_cases(families=24, variants=2, seed=2026):
    """Distinct base geometries, same-family functional variants, frozen grouped splits.

    For <=48 families use both corridor types when possible. Reserve bent geometries
    from the high-index half as OOD only when at least 12 families are requested.
    Remaining families are randomly grouped into train/validation/test.
    """
    if type(families) is not int or not 6<=families<=96:
        raise ValueError("families must be integer in 6..96")
    if type(variants) is not int or not 1<=variants<=8:
        raise ValueError("variants must be integer in 1..8")
    if type(seed) is not int or seed<0:
        raise ValueError("seed must be nonnegative integer")
    # All straight geometries are in-distribution for <=48. For larger datasets,
    # selected bent geometries form a separate held-out topology group.
    ood_count=min(48,max(families//6,families-48)) if families>=12 else 0
    standard=families-ood_count
    indices=list(range(standard))
    Random(seed).shuffle(indices)
    nval=max(1,round(standard*.15)); ntest=max(1,round(standard*.15))
    splits={i:("validation" if pos<nval else "test" if pos<nval+ntest else "train")
            for pos,i in enumerate(indices)}
    splits.update({i:"ood" for i in range(48,48+ood_count)})
    records=[]
    for i,split in sorted(splits.items()):
        root=family(i,seed)
        fid=root["id"]
        key=geometry_key(root)
        for v in range(variants):
            d=deepcopy(root)
            d["id"]=f"{fid}-v{v:02d}"
            if v:
                # Unique first edge weight guarantees non-identical functional variants.
                d["relations"][0][2]+=10*v
                r=Random(seed+7919*i+v)
                for edge in d["relations"][1:]:
                    edge[2]=r.randint(1,5)
            parse_scenario(d)
            records.append({"family_id":fid,"split":split,"geometry_sha256":key,
                            "scenario_sha256":canonical_hash(d),"scenario":d,
                            "expected_feasible":True,"source":"synthetic",
                            "generator_version":GENERATOR_VERSION})
    audit_splits(records)
    return records


def audit_splits(records):
    families={}; geometries={}; scenarios=set(); semantic=set()
    for row in records:
        d=row["scenario"]
        parse_scenario(d)
        if row["split"] not in ("train","validation","test","ood"):
            raise ValueError("invalid split")
        if row["geometry_sha256"]!=geometry_key(d) or row["scenario_sha256"]!=canonical_hash(d):
            raise ValueError("scenario hash mismatch")
        for lookup,k in ((families,row["family_id"]),(geometries,row["geometry_sha256"])):
            if k in lookup and lookup[k]!=row["split"]:
                raise ValueError("family/geometry leakage")
            lookup[k]=row["split"]
        no_id={k:v for k,v in d.items() if k!="id"}
        sig=canonical_hash(no_id)
        if row["scenario_sha256"] in scenarios or sig in semantic:
            raise ValueError("duplicate scenario")
        scenarios.add(row["scenario_sha256"]); semantic.add(sig)
    if not {"train","validation","test"}<=set(families.values()):
        raise ValueError("missing required split")
    return {"families":len(families),"geometries":len(geometries),"scenarios":len(scenarios)}
