"""Bounded multi-donor conditional search. Exact finite enumeration; no real admission."""
import itertools,math,io,hashlib
from shapely.geometry import box,Polygon
from shapely.ops import unary_union
from .gap_revision import finite,shape,native,metrics,EPS
from .gap_rules import txt,number,evaluate
from .gap_partial import identify,transfer,verify
from .gap_locks import line_guards
MAX_COMBINATIONS=2500
MAX_DONORS=3

def search(scan,p):
    fields={"review_id","target_id","donors","scale","region","scope","request","scale_ref","target_area_m2","protected_ids","rules"}
    if not isinstance(p,dict) or not fields<=set(p) or set(p)-fields-{"line_locks"}:raise ValueError("Invalid multi-partition request")
    if not scan or scan.get("review_id")!=p["review_id"]:raise ValueError("Review expired; reload drawing")
    for k in ("scope","request","scale_ref"):
        if not txt(p[k],k,2000):raise ValueError(k+" required")
    scale=finite(p["scale"],"scale",1e-9,1000);target=number(p["target_area_m2"],"target area")
    R=p["region"]
    if not isinstance(R,list) or len(R)!=4:raise ValueError("Region required")
    R=[finite(x,"region coordinate",-1e12,1e12) for x in R]
    if R[0]>=R[2] or R[1]>=R[3]:raise ValueError("Invalid region")
    origin=R[:2];scope=box(0,0,(R[2]-R[0])*scale,(R[3]-R[1])*scale)
    donors=p["donors"]
    if not isinstance(donors,list) or not 2<=len(donors)<=MAX_DONORS:raise ValueError("Select two or three donor rooms")
    for r in donors:
        if not isinstance(r,dict) or set(r)!={"id","wall_gap_m","max_shift_m","step_m","min_area_m2","mobility_ref"}:raise ValueError("Invalid donor")
        if not txt(r["mobility_ref"],"mobility evidence",2000):raise ValueError("Each partition requires mobility evidence")
    locks=p["protected_ids"]
    if not isinstance(locks,list) or len(locks)>100:raise ValueError("Maximum 100 protected polygons")
    ids=[p["target_id"]]+[r["id"] for r in donors];allids=ids+locks
    byid={r["id"]:r for r in scan["faces"]}
    if any(not isinstance(i,str) or i not in byid for i in allids) or len(set(allids))!=len(allids):raise ValueError("Duplicate or unknown face")
    fs=[byid[i] for i in allids]
    if any(abs(f["z"]-fs[0]["z"])>1e-6 for f in fs):raise ValueError("All faces must share drawing plane")
    original=[shape(f,scale,origin) for f in fs[:len(ids)]];protected=[shape(f,scale,origin) for f in fs[len(ids):]]
    protected+=line_guards(scan,p.get("line_locks",[]),scale,origin,fs[0]["z"],scope)
    if any(not scope.covers(g) for g in original):raise ValueError("All mutable rooms must be inside review region")
    if any(a.intersection(b).area>EPS for a,b in itertools.combinations(original,2)):raise ValueError("Source rooms overlap")
    a=original[0];segments=[];grids=[];mins=[];count=1
    for b,r in zip(original[1:],donors):
        s=identify(a,b,finite(r["wall_gap_m"],"wall gap",0,5))
        bound=finite(r["max_shift_m"],"max shift",.001,20);step=finite(r["step_m"],"step",.001,20)
        n=math.floor(bound/step+1e-10);count*=n+1
        if count>MAX_COMBINATIONS:raise ValueError("Search exceeds 2500 combinations; reduce displacement or increase step")
        # Enlargement of target only. No negative donor displacement.
        segments.append(s);grids.append([i*step for i in range(n+1)]);mins.append(number(r["min_area_m2"],"donor minimum"))
    # Conservative reject intersecting maximum movement envelopes, including wall strips.
    sweeps=[s.strip(s.a,s.b+s.sign*grid[-1]) for s,grid in zip(segments,grids)]
    if any(x.intersects(y) for x,y in itertools.combinations(sweeps,2)):raise ValueError("Partition movement envelopes touch or overlap; coupled moves unsupported")
    for i,sweep in enumerate(sweeps):
        if any(sweep.intersection(g).area>EPS for j,g in enumerate(original[1:]) if i!=j):raise ValueError("Movement envelope crosses another donor")
    rules=p["rules"]
    if not isinstance(rules,list) or len(rules)>50 or any(not isinstance(r,dict) or r.get("face_id") not in ids for r in rules):raise ValueError("Rules must target mutable rooms")
    if len({r.get("id") for r in rules})!=len(rules):raise ValueError("Duplicate rule IDs")
    def checks(gs):
        return [r for id,g in zip(ids,gs) for r in evaluate({"face_id":id,"metrics":metrics(g),"rules":[r for r in rules if r["face_id"]==id]})["results"]]
    baseline=checks(original)
    if any(r["mandatory"] and r["status"]=="NOT_EVALUATED" for r in baseline):raise ValueError("Mandatory declared rule unresolved")
    old_strips=[s.strip(s.a,s.b) for s in segments]
    env=unary_union(original+old_strips)
    # Precompute individual valid moves, before combining.
    options=[]
    for i,(s,grid,b) in enumerate(zip(segments,grids,original[1:])):
        opt=[]
        for d in grid:
            pair=transfer(a,b,s,d)
            if pair is None:continue
            c,e=pair
            if e.area<mins[i]-EPS or not verify(a,b,c,e,s,d,protected):continue
            opt.append((d,c.difference(a),e,s.strip(s.a+s.sign*d,s.b+s.sign*d)))
        options.append(opt)
    tested=0;feasible=[]
    for combination in itertools.product(*options):
        tested+=1;ds=[v[0] for v in combination]
        c=unary_union([a]+[v[1] for v in combination]);gs=[c]+[v[2] for v in combination]
        if c.geom_type!="Polygon" or not c.is_valid or c.interiors or c.area<target-EPS:continue
        if any(not scope.covers(g) for g in gs):continue
        if any(x.intersection(y).area>EPS for x,y in itertools.combinations(gs,2)):continue
        strips=[v[3] for v in combination]
        if any(x.intersection(y).area>EPS for x in strips for y in gs):continue
        if env.symmetric_difference(unary_union(gs+strips)).area>EPS or abs(sum(g.area for g in gs)-sum(g.area for g in original))>EPS:continue
        rows=checks(gs)
        if any(r["mandatory"] and r["status"]!="CONDITIONAL_MET" for r in rows):continue
        feasible.append((sum(ds),max(ds),c.area-target,tuple(ds),gs,rows))
    # Pareto over total movement and maximum individual movement, then area excess.
    # Keep deterministic bounded result list; all feasible grid combinations checked.
    feasible.sort(key=lambda r:r[:4])
    frontier=[];seen=set();best_max=math.inf
    for item in feasible:
        cost,peak,excess,ds,gs,rows=item
        key=(round(cost,10),round(peak,10))
        if key in seen or peak>=best_max-EPS:continue
        seen.add(key);best_max=peak;frontier.append(item)
    base={"schema":"gap-multi-draft-v1","source_sha256":scan["original_sha256"],"inspection_dxf_sha256":scan["sha256"],"review_id":scan["review_id"],"request":p,"coordinate_origin_native":origin,"meters_per_unit":scale,"grid_combinations":count,"tested_combinations":tested,"feasible_combinations":len(feasible),"pareto_count":len(frontier),"engineering_approved":False,"optimization_eligible":False,"training_eligible":False,"scale_verified":False,"not_evaluated":["physical wall construction/mobility","physical portals and escape","fire integrity","equipment/utilities","strength/stability","unknown or omitted geometry","class/statutory compliance"],"before":[{"id":i,"metrics":metrics(g),"polygon":native(g,scale,origin)} for i,g in zip(ids,original)]}
    alternatives=[]
    for cost,peak,excess,ds,gs,rows in frontier[:12]:
        data=overlay(original,gs)
        alternatives.append({"total_shift_m":cost,"max_shift_m":peak,"shifts_m":list(ds),"after":[{"id":i,"metrics":metrics(g),"polygon":native(g,scale,origin)} for i,g in zip(ids,gs)],"rule_results":rows,"overlay_dxf":data,"overlay_sha256":hashlib.sha256(data.encode()).hexdigest(),"overlay_roundtrip_passed":True})
    return {**base,"status":"CONDITIONAL_DRAFTS" if alternatives else "NO_CANDIDATE_ON_TESTED_GRID","alternatives":alternatives,"pareto_truncated":len(frontier)>12}


def overlay(before,after):
    import ezdxf
    doc=ezdxf.new("R2010");doc.units=6;m=doc.modelspace()
    expected={f"{prefix}_{i:02d}":g for prefix,gs in (("BEFORE",before),("DRAFT",after)) for i,g in enumerate(gs)}
    for layer,g in expected.items():
        doc.layers.new(layer);m.add_lwpolyline(list(g.exterior.coords)[:-1],close=True,dxfattribs={"layer":layer})
    out=io.StringIO();doc.write(out);data=out.getvalue()
    reopened=ezdxf.read(io.StringIO(data));rows=list(reopened.modelspace())
    if reopened.units!=6 or len(rows)!=len(expected) or {e.dxf.layer for e in rows}!=set(expected):raise ValueError("DXF inventory mismatch")
    for e in rows:
        if not e.closed or Polygon(list(e.get_points("xy"))).symmetric_difference(expected[e.dxf.layer]).area>EPS:raise ValueError("DXF geometry mismatch")
    return data
