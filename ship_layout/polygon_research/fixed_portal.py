"""Fixed, explicitly declared wall-passage adapter for the existing access engine.
Only synthetic research fixtures are admitted. No CAD inference, tolerance inflation,
movable door openings, real-vessel approval or regulatory certification.
"""
from copy import deepcopy
from math import hypot, isfinite
from shapely.geometry import Polygon, LineString, mapping
from shapely.ops import unary_union
from .polygon_engine import geom, Pose, transform
from .access_engine import AccessProblem, number, TOL
from .advanced_polygon import Compiled, exact_front
from .independent_access_audit import audit

VERSION="polygon-fixed-portal-pilot-v3"

def require(ok,message):
    if not ok:raise ValueError(message)

def face(raw):
    g=geom(raw,"line")
    require(len(g.coords)==2 and not g.has_z,"two planar face endpoints required")
    return g

def same_line(a,b):
    return a.hausdorff_distance(b)<=TOL and abs(a.length-b.length)<=TOL

def rectangle(room_face,corridor_face,passage,depth_cap):
    a,b=room_face.coords;c,d=corridor_face.coords
    dist=lambda x,y:hypot(x[0]-y[0],x[1]-y[1])
    if dist(a,d)+dist(b,c)<dist(a,c)+dist(b,d):c,d=d,c
    u=(b[0]-a[0],b[1]-a[1]);v=(c[0]-a[0],c[1]-a[1]);w=(d[0]-b[0],d[1]-b[1])
    depth=hypot(*v)
    require(TOL<depth<=depth_cap,"passage depth outside declared research limit")
    require(abs(u[0]*v[0]+u[1]*v[1])<=TOL*room_face.length and hypot(v[0]-w[0],v[1]-w[1])<=TOL,"only perpendicular parallel rectangular passage supported")
    expected=Polygon([a,b,d,c])
    require(expected.is_valid and expected.symmetric_difference(passage).area<=TOL and expected.boundary.hausdorff_distance(passage.boundary)<=TOL,"passage polygon does not match faces")
    return depth

def adapt(project):
    require(isinstance(project,dict) and project.get("version")==VERSION and project.get("source_kind")=="declared_synthetic_research","fixed passage research only; real source blocked")
    out=deepcopy(project);boundary=geom(out["boundary"]);corr=geom(out["corridor"])
    require(corr.geom_type=="Polygon" and boundary.covers(corr),"single contained base corridor required")
    ex=unary_union([geom(x) for x in out["exclusions"]])
    spec=out["access"];width=max(number(spec["min_door_width_m"]),2*number(spec["clearance_radius_m"]))
    cap=number(out.pop("max_passage_depth_m"));rows=out.pop("fixed_passages")
    require(isinstance(rows,list) and rows,"explicit passage records required")
    rooms={r["id"]:r for r in out["rooms"]};require(len(rooms)==len(out["rooms"]),"duplicate room")
    passages={};seen=set();details=[]
    for row in rows:
        rid=row["room_id"];pid=row["id"]
        require(isinstance(pid,str) and bool(pid.strip()) and pid not in seen and rid in rooms and rid not in passages,"invalid or duplicate passage identity")
        seen.add(pid)
        rf=face(row["room_face"]);cf=face(row["corridor_face"]);p=geom(row["polygon"])
        require(p.geom_type=="Polygon" and not p.has_z and not p.interiors,"simple planar passage required")
        depth=rectangle(rf,cf,p,cap)
        require(min(rf.length,cf.length)+TOL>=width,"passage width")
        require(boundary.covers(p) and p.intersection(ex).is_empty,"passage outside boundary or touching exclusion")
        require(p.intersection(corr).area<=TOL and same_line(p.intersection(corr),cf),"passage must attach to base corridor only at declared face")
        require(p.intersection(rf).length>=rf.length-TOL,"room face outside passage")
        require(all(p.disjoint(other[2]) for other in passages.values()),"passages touch or overlap")
        passages[rid]=(rf,cf,p);details.append({"id":pid,"room_id":rid,"width_m":rf.length,"depth_m":depth})
    extended=unary_union([corr,*[v[2] for v in passages.values()]])
    require(extended.geom_type=="Polygon" and extended.is_valid and abs(extended.area-corr.area-sum(v[2].area for v in passages.values()))<=TOL,"passage union invalid")
    # Filter poses before compiling: an opening belongs to its declared room only.
    # Other rooms cannot borrow an opening or use its side as their doorway.
    for row in out["rooms"]:
        rid=row["id"];g=geom(row["shape"]);d=face(row["door"]);valid=[]
        for raw in row["poses"]:
            pose=Pose(*raw);world=transform(g,pose);door=transform(d,pose)
            if not all(isfinite(v) for v in (pose.x,pose.y,pose.angle)):raise ValueError("nonfinite pose")
            if rid in passages:
                rf,cf,p=passages[rid]
                if not same_line(door,rf) or not same_line(world.intersection(p),rf):continue
            elif not corr.boundary.buffer(TOL).covers(door):continue
            if any(not world.disjoint(p) for k,(_,_,p) in passages.items() if k!=rid):continue
            valid.append(raw)
        require(bool(valid),"no pose preserves declared fixed portal: "+rid)
        row["poses"]=valid
    # Do not change routing tolerances, or manufacture connections by buffering.
    out["corridor"]=mapping(extended);out["version"]="polygon-access-pilot-v2"
    ap=AccessProblem(out)
    for rid,(_,_,poses,_) in ap.rooms.items():
        require(any(ap.local_valid(ap.candidate(rid,p)) for p in poses),"no clearance-valid pose: "+rid)
    return out,details

def verify(project,design):
    # Rebuild the admitted synthetic geometry from original declared passage faces.
    p,details=adapt(project)
    return audit(p,design["layout"],design["certificates"])

def run(project,seconds=5,backend="cp_sat"):
    p,details=adapt(project);c=Compiled(p);front,meta=exact_front(c,backend,seconds)
    designs=[c.certify(g) for _,g in sorted(front.items())]
    for d in designs:
        require(verify(project,d)["pass"],"fixed passage certificate rejected")
    return {"version":"fixed-portal-research-result-v1","verified_real_vessel":False,
            "training_eligible":False,"passages":details,"finite_search":meta,"designs":designs}
