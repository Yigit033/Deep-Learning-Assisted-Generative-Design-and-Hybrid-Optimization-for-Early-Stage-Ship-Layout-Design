"""Conservative metric-to-grid mapping for synthetic civilian design demonstrations.

Real CAD admission is deliberately not implemented. Grid feasibility is not
engineering certification; decoded rectangles receive an independent polygon audit.
"""
from math import ceil,floor,isfinite
from .model import parse_scenario,Placement
from .metric_geometry import polygon
from .validator import objectives

def compile_design(raw,*,expanded=False):
    from shapely.geometry import box,Point
    from shapely.ops import unary_union
    if raw["source_kind"] not in ("synthetic_design_demo","declared_concept_design") or raw["units"]!="m":
        raise ValueError("only explicit synthetic or user-declared metric concept inputs are admitted")
    if expanded and raw["source_kind"]!="declared_concept_design":raise ValueError("expanded capacity requires declared project")
    max_cells,max_rooms=(6000,32) if expanded else (2500,20)
    delta=raw["delta_m"]
    if type(delta) not in (int,float) or not isfinite(delta) or delta<=0:
        raise ValueError("invalid grid resolution")
    boundary=polygon(raw["boundary"])
    hall=polygon(raw["circulation"])
    obstacles=[polygon(p) for p in raw["exclusions"]]
    if not boundary.covers(hall) or any(not boundary.covers(p) for p in obstacles):
        raise ValueError("reserved geometry outside boundary")
    reserved=unary_union(obstacles)
    if hall.intersection(reserved).area>0:
        raise ValueError("circulation overlaps exclusion")
    x0,y0,x1,y1=boundary.bounds
    w,h=ceil((x1-x0)/delta),ceil((y1-y0)/delta)
    if w*h>max_cells:
        raise ValueError("grid exceeds reference engine limit")
    corridor=[];blocked=[];available=[]
    for y in range(h):
        for x in range(w):
            g=box(x0+x*delta,y0+y*delta,x0+(x+1)*delta,y0+(y+1)*delta)
            cell=[x,y]
            if not boundary.covers(g) or g.intersection(reserved).area>0:
                blocked.append(cell)
            elif hall.covers(g):
                corridor.append(cell)
            elif hall.intersection(g).area>0:
                blocked.append(cell)
            else:
                available.append(cell)
    exits=[]
    for p in raw["access_points_m"]:
        if len(p)!=2 or any(type(v) not in (int,float) or not isfinite(v) for v in p):
            raise ValueError("invalid access point")
        cell=[floor((p[0]-x0)/delta),floor((p[1]-y0)/delta)]
        if not hall.covers(Point(*p)) or cell not in corridor:
            raise ValueError("access point must map to a fully covered corridor cell")
        exits.append(cell)
    def dimension(v):
        if type(v) not in (int,float) or not isfinite(v) or v<=0:
            raise ValueError("invalid room dimension")
        n=round(v/delta)
        if n<=0 or abs(n*delta-v)>1e-9:
            raise ValueError("room shape must align exactly to grid")
        return n
    rooms=[]
    for r in raw["rooms"]:
        area=r["min_area_m2"]
        if type(area) not in (int,float) or not isfinite(area) or area<=0:
            raise ValueError("invalid room area")
        rooms.append({"id":r["id"],"min_area_cells":max(1,ceil(area/delta**2)),
                      "shapes":[[dimension(a),dimension(b)] for a,b in r["shapes_m"]]})
    s=parse_scenario({"id":raw["id"],"width":w,"height":h,"delta_m":delta,
                      "corridor":corridor,"blocked":blocked,"exits":exits,"rooms":rooms,
                      "relations":raw["relations"],"required":raw["required"],"forbidden":raw["forbidden"]},max_cells=max_cells,max_rooms=max_rooms)
    usable=boundary.difference(hall.union(reserved)).area
    return s,{"origin_m":[x0,y0],"boundary_area_m2":boundary.area,
              "circulation_area_m2":hall.area,"available_continuous_area_m2":usable,
              "available_grid_area_m2":len(available)*delta**2,
              "discarded_usable_area_m2":max(0.,usable-len(available)*delta**2),
              "corridor_grid_area_m2":len(corridor)*delta**2}

def validate_metric(raw,s,origin,layout):
    """Re-evaluate decoded rectangles against original continuous geometry."""
    from shapely.geometry import box
    from shapely.ops import unary_union
    score=objectives(s,layout)
    boundary=polygon(raw["boundary"])
    hall=polygon(raw["circulation"])
    reserved=unary_union([polygon(p) for p in raw["exclusions"]])
    rooms={r["id"]:r for r in raw["rooms"]}
    x0,y0=origin;d=s.delta_m
    seen=[];out=[]
    for p in layout:
        x,y=x0+p.x*d,y0+p.y*d
        g=box(x,y,x+p.w*d,y+p.h*d)
        if (not boundary.covers(g) or g.intersection(hall).area>0 or
            g.intersection(reserved).area>0 or any(g.intersection(q).area>0 for q in seen)):
            raise RuntimeError("decoded polygon violates original geometry")
        r=rooms[p.room_id]
        if g.area+1e-9<r["min_area_m2"] or not any(abs(p.w*d-a)<1e-9 and abs(p.h*d-b)<1e-9 for a,b in r["shapes_m"]):
            raise RuntimeError("decoded room violates metric program")
        ax,ay=p.access
        access=box(x0+ax*d,y0+ay*d,x0+(ax+1)*d,y0+(ay+1)*d)
        if not hall.covers(access) or g.boundary.intersection(access.boundary).length<=0:
            raise RuntimeError("decoded access cell not on corridor edge")
        seen.append(g)
        out.append({"room_id":p.room_id,"x_m":x,"y_m":y,"w_m":p.w*d,"h_m":p.h*d,"area_m2":g.area})
    return {"raw_objectives":list(score),"metric_geometry_pass":True,"rooms":out,
            "scope":"containment, nonoverlap, area, rectangle dimensions and discrete access; no egress/structural/stability certification"}
