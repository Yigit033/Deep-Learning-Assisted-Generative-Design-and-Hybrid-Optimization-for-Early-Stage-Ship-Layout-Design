"""Source-bound preliminary two-room partition draft, never engineering approval."""
import math,io,hashlib
from shapely.geometry import Polygon,box
from shapely.ops import unary_union
from shapely import affinity
from .gap_rules import evaluate,number,txt
from . import gap_partial
from .gap_locks import line_guards
EPS=1e-8

def finite(v,name,lo,hi):
    if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:raise ValueError("Invalid "+name)
    return float(v)

def shape(face,s,o):
    p=face["polygon"];g=Polygon(p["shell"],p["holes"])
    if not g.is_valid or g.is_empty:raise ValueError("Invalid source polygon")
    g=affinity.scale(affinity.translate(g,-o[0],-o[1]),s,s,origin=(0,0))
    if not g.is_valid or g.area<=EPS:raise ValueError("Invalid metric polygon")
    return g

def metrics(g):
    a,b,c,d=g.bounds
    return {"area_m2":g.area,"x_span_m":c-a,"y_span_m":d-b}

def native(g,s,o):
    return {"shell":[[x/s+o[0],y/s+o[1]] for x,y in g.exterior.coords],"holes":[]}

def axis_pair(a,b):
    if not a.equals(box(*a.bounds)) or not b.equals(box(*b.bounds)):raise ValueError("Only exact axis-aligned rectangular faces are supported; no automatic simplification.")
    ax,ay,Ax,Ay=a.bounds;bx,by,Bx,By=b.bounds
    if ay==by and Ay==By and Ax<=bx:return "x",1,bx-Ax
    if ay==by and Ay==By and Bx<=ax:return "x",-1,ax-Bx
    if ax==bx and Ax==Bx and Ay<=by:return "y",1,by-Ay
    if ax==bx and Ax==Bx and By<=ay:return "y",-1,ay-By
    raise ValueError("Full aligned edges required; partial-edge, overlapping and irregular pairs unsupported.")

def shifted(a,b,axis,sign,d):
    A=list(a.bounds);B=list(b.bounds);i=0 if axis=="x" else 1
    A[i+2 if sign==1 else i]+=sign*d
    B[i if sign==1 else i+2]+=sign*d
    if min(A[2]-A[0],A[3]-A[1],B[2]-B[0],B[3]-B[1])<=EPS:return None
    return box(*A),box(*B)

def independent(a,b,c,d,protected,axis,sign,gap):
    env=box(*unary_union([a,b]).bounds);new_env=box(*unary_union([c,d]).bounds)
    old_strip=env.difference(unary_union([a,b]));new_strip=new_env.difference(unary_union([c,d]))
    swept=unary_union([a.symmetric_difference(c),b.symmetric_difference(d),old_strip.symmetric_difference(new_strip)])
    if not a.equals(c):
        # Include the entire old-to-new partition strip, not merely its symmetric difference.
        i=0 if axis=="x" else 1
        k=i+2 if sign==1 else i;j=i if sign==1 else i+2
        lo=min(a.bounds[k],b.bounds[j],c.bounds[k],d.bounds[j])
        hi=max(a.bounds[k],b.bounds[j],c.bounds[k],d.bounds[j])
        full=box(lo,env.bounds[1],hi,env.bounds[3]) if axis=="x" else box(env.bounds[0],lo,env.bounds[2],hi)
        swept=unary_union([swept,full])
    try:new_axis,new_sign,new_gap=axis_pair(c,d)
    except ValueError:return False
    return (env.symmetric_difference(new_env).area<=EPS*max(1.,env.area) and c.intersection(d).area<=EPS
            and abs(a.area+b.area-c.area-d.area)<=EPS*max(1.,env.area)
            and new_axis==axis and new_sign==sign and abs(new_gap-gap)<=EPS
            and all(not swept.intersects(p) for p in protected))

def overlay(a,b,c,d):
    import ezdxf
    doc=ezdxf.new("R2010");doc.units=6;m=doc.modelspace()
    expected={"BEFORE_TARGET":a,"BEFORE_DONOR":b,"DRAFT_TARGET":c,"DRAFT_DONOR":d}
    for layer,g in expected.items():
        doc.layers.new(layer);m.add_lwpolyline(list(g.exterior.coords)[:-1],close=True,dxfattribs={"layer":layer})
    out=io.StringIO();doc.write(out);data=out.getvalue()
    reopened=ezdxf.read(io.StringIO(data));rows=list(reopened.modelspace())
    if reopened.units!=6 or len(rows)!=4 or {e.dxf.layer for e in rows}!=set(expected):raise ValueError("DXF inventory mismatch")
    for e in rows:
        if not e.closed or Polygon(list(e.get_points("xy"))).symmetric_difference(expected[e.dxf.layer]).area>EPS:raise ValueError("DXF round-trip mismatch")
    return data

def revise(scan,p):
    fields={"review_id","target_id","donor_id","scale","region","scope","request","mobility_ref","scale_ref","wall_gap_m","max_shift_m","step_m","shift_m","mode","target_area_m2","donor_min_area_m2","protected_ids","rules"}
    if not isinstance(p,dict) or not fields<=set(p) or set(p)-fields-{"geometry_mode","line_locks"}:raise ValueError("Invalid revision request")
    geometry_mode=p.get("geometry_mode","aligned_rectangles")
    if geometry_mode not in ("aligned_rectangles","partial_straight"):raise ValueError("Unknown geometry mode")
    if not scan or p["review_id"]!=scan.get("review_id"):raise ValueError("Review expired or changed; reload source.")
    for k in ("scope","request","mobility_ref","scale_ref"):
        if not txt(p[k],k,2000):raise ValueError(k+" is required")
    s=finite(p["scale"],"working scale",1e-9,1000);wall=finite(p["wall_gap_m"],"declared wall gap",0,5)
    bound=finite(p["max_shift_m"],"maximum shift",.001,20);step=finite(p["step_m"],"search step",.001,20)
    move=finite(p["shift_m"],"requested shift",-bound,bound)
    if p["mode"] not in ("preview","search"):raise ValueError("Unknown revision mode")
    target=number(p["target_area_m2"],"target area");donor=number(p["donor_min_area_m2"],"donor minimum area")
    R=p["region"]
    if not isinstance(R,list) or len(R)!=4:raise ValueError("Select a review region")
    R=[finite(x,"region coordinate",-1e12,1e12) for x in R]
    if R[0]>=R[2] or R[1]>=R[3]:raise ValueError("Invalid review region")
    byid={r["id"]:r for r in scan["faces"]};ids=[p["target_id"],p["donor_id"]];protect=p["protected_ids"]
    if not isinstance(protect,list) or len(protect)>100:raise ValueError("Maximum 100 protected candidates")
    ids+=protect
    if any(not isinstance(i,str) or i not in byid for i in ids) or len(set(ids))!=len(ids):raise ValueError("Unknown or duplicate source face")
    fs=[byid[i] for i in ids]
    if any(abs(x["z"]-fs[0]["z"])>1e-6 for x in fs):raise ValueError("Same drawing plane required")
    o=R[:2];a,b,*protected=[shape(x,s,o) for x in fs]
    scope=box(0,0,(R[2]-R[0])*s,(R[3]-R[1])*s)
    protected+=line_guards(scan,p.get("line_locks",[]),s,o,fs[0]["z"],scope)
    if not scope.covers(a) or not scope.covers(b):raise ValueError("Both rooms must lie fully inside review region")
    segment=None
    if geometry_mode=="partial_straight":
        segment=gap_partial.identify(a,b,wall);axis,sign,gap=segment.axis,segment.sign,segment.gap
    else:
        axis,sign,gap=axis_pair(a,b)
        if abs(gap-wall)>EPS:raise ValueError("Declared wall gap does not match source polygons at working scale")
    rules=p["rules"]
    if not isinstance(rules,list) or len(rules)>50 or any(not isinstance(r,dict) or r.get("face_id") not in ids[:2] for r in rules):raise ValueError("Rules must target selected pair")
    if len({r.get("id") for r in rules})!=len(rules):raise ValueError("Duplicate rule IDs")
    def checks(x,y):
        rows=[]
        for id,g in zip(ids[:2],(x,y)):
            rows+=evaluate({"face_id":id,"metrics":metrics(g),"rules":[r for r in rules if r["face_id"]==id]})["results"]
        return rows
    baseline=checks(a,b)
    if p["mode"]=="search" and any(r["mandatory"] and r["status"]=="NOT_EVALUATED" for r in baseline):raise ValueError("Mandatory declared rule unresolved; search blocked")
    if p["mode"]=="preview":moves=[move]
    else:
        count=math.floor(bound/step+1e-10)
        if count>1000:raise ValueError("Search grid exceeds 1000 steps per direction")
        moves=sorted((i*step for i in range(-count,count+1)),key=lambda d:(abs(d),d))
    checked=0;chosen=None
    for d in moves:
        checked+=1;pair=gap_partial.transfer(a,b,segment,d) if segment else shifted(a,b,axis,sign,d)
        if pair is None:continue
        c,e=pair
        if segment:
            if not gap_partial.verify(a,b,c,e,segment,d,protected):continue
        elif not independent(a,b,c,e,protected,axis,sign,gap):continue
        if not scope.covers(c) or not scope.covers(e):continue
        rows=checks(c,e)
        meets=c.area>=target-EPS and e.area>=donor-EPS and all(not r["mandatory"] or r["status"]=="CONDITIONAL_MET" for r in rows)
        if p["mode"]=="preview" or meets:chosen=(d,c,e,rows,meets);break
    base={"schema":"gap-partition-draft-v1","geometry_mode":geometry_mode,"partition_segment_metric":None if segment is None else {"axis":axis,"target_edge":segment.a,"donor_edge":segment.b,"interval":[segment.lo,segment.hi],"outward_sign":sign},"review_id":scan["review_id"],"source_sha256":scan["original_sha256"],"inspection_dxf_sha256":scan["sha256"],"request":p,"axis":axis,"wall_gap_m":gap,"coordinate_origin_native":o,"meters_per_unit":s,"checked_candidates":checked,"grid_candidates":len(moves),"declared_source_line_lock_count":len(p.get("line_locks",[])),"before":[{"id":i,"metrics":metrics(g),"polygon":native(g,s,o)} for i,g in zip(ids[:2],(a,b))],"baseline_rules":baseline,"engineering_approved":False,"optimization_eligible":False,"training_eligible":False,"scale_verified":False,"not_evaluated":["physical partition mobility and construction","doors and escape","fire integrity","equipment and utilities","strength and stability","unclassified/omitted geometry","statutory/class compliance"]}
    if chosen is None:return {**base,"status":"NO_CANDIDATE_ON_TESTED_GRID" if p["mode"]=="search" else "GEOMETRY_REJECTED","after":[]}
    d,c,e,rows,meets=chosen;data=overlay(a,b,c,e)
    return {**base,"status":"CONDITIONAL_DRAFT" if meets else "PREVIEW_REQUIREMENTS_NOT_MET","shift_m":d,"after":[{"id":i,"metrics":metrics(g),"polygon":native(g,s,o)} for i,g in zip(ids[:2],(c,e))],"rule_results":rows,"encoded_geometry_checks_passed":True,"declared_numeric_requirements_met":meets,"overlay_dxf":data,"overlay_sha256":hashlib.sha256(data.encode()).hexdigest(),"overlay_roundtrip_passed":True}
