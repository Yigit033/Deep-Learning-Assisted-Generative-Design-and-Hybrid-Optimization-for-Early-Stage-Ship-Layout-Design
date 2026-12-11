"""Conservative metric-to-grid mapping for synthetic civilian design demonstrations.

Real CAD admission is deliberately not implemented. Grid feasibility is not
engineering certification; decoded rectangles receive an independent polygon audit.
"""
from math import ceil,floor,fsum,isfinite
from .model import MAX_CELLS,MAX_ROOMS,parse_scenario,Placement
from .metric_geometry import polygon
from .validator import objectives

HULL_SLIVER=1e-9  # cell share below which a cut cell counts as wholly outside


def areal(g):
    """The two-dimensional part of an overlay result.

    Clipping a rectangle that ends exactly on a fixed space's wall can return
    the room plus a zero-width segment along that wall; only area counts.
    """
    from shapely.geometry import MultiPolygon,Polygon
    if g.geom_type in ("Polygon","MultiPolygon"):return g
    parts=[]
    for q in getattr(g,"geoms",()):
        if q.geom_type=="Polygon":parts.append(q)
        elif q.geom_type=="MultiPolygon":parts.extend(q.geoms)
    parts=[q for q in parts if not q.is_empty]
    if not parts:return Polygon()
    return parts[0] if len(parts)==1 else MultiPolygon(parts)


def _edge_share(a,b,d):
    """Shared length of two neighbouring cell pieces, as a share of the side."""
    if a is None or b is None:return 0.
    g=a.boundary.intersection(b.boundary)
    v=sum(q.length for q in getattr(g,"geoms",[g]) if q.geom_type in ("LineString","LinearRing","MultiLineString"))/d
    if v<=HULL_SLIVER:return 0.
    return 1. if v>=1-HULL_SLIVER else v


def compile_design(raw,*,expanded=False,hull=False):
    """Grid scenario and mapping for a declared metric design.

    With ``hull`` rooms follow the deck: a room is its rectangle intersected
    with the free deck (the boundary without fixed spaces and holes), instead
    of every cell the deck outline or a fixed space cuts being reserved. Cut
    cells stay free with their free share (see ``model.Hull``). Cells cut by
    the corridor stay reserved, as do cut cells whose free part is not one
    piece, so a room is connected exactly when the grid says so.
    """
    from dataclasses import replace
    from shapely.geometry import box,Point,Polygon
    from shapely.ops import unary_union
    from .model import Hull
    if raw["source_kind"] not in ("synthetic_design_demo","declared_concept_design") or raw["units"]!="m":
        raise ValueError("only explicit synthetic or user-declared metric concept inputs are admitted")
    if expanded and raw["source_kind"]!="declared_concept_design":raise ValueError("expanded capacity requires declared project")
    max_cells,max_rooms=(MAX_CELLS,MAX_ROOMS) if expanded else (2500,20)
    delta=raw["delta_m"]
    if type(delta) not in (int,float) or not isfinite(delta) or delta<=0:
        raise ValueError("invalid grid resolution")
    boundary=polygon(raw["boundary"])
    hall=polygon(raw["circulation"])
    obstacles=[polygon(p) for p in raw["exclusions"]]
    # Traced fixed spaces share the hull's slanted or curved lines; allow
    # rounding there when rooms follow the deck.
    outline=boundary.buffer(1e-9) if hull else boundary
    if not outline.covers(hall) or any(not outline.covers(p) for p in obstacles):
        raise ValueError("reserved geometry outside boundary")
    reserved=unary_union(obstacles)
    if hall.intersection(reserved).area>0:
        raise ValueError("circulation overlaps exclusion")
    x0,y0,x1,y1=boundary.bounds
    w,h=ceil((x1-x0)/delta),ceil((y1-y0)/delta)
    if w*h>max_cells:
        raise ValueError("grid exceeds reference engine limit")
    corridor=[];blocked=[];available=[];share={};pieces={}
    free=boundary.difference(reserved) if hull else None
    for y in range(h):
        for x in range(w):
            g=box(x0+x*delta,y0+y*delta,x0+(x+1)*delta,y0+(y+1)*delta)
            cell=[x,y]
            if not hull:
                if not boundary.covers(g) or g.intersection(reserved).area>0:
                    blocked.append(cell)
                elif hall.covers(g):
                    corridor.append(cell)
                elif hall.intersection(g).area>0:
                    blocked.append(cell)
                else:
                    available.append(cell)
            elif hall.covers(g):
                corridor.append(cell)
            elif hall.intersection(g).area>0:
                blocked.append(cell)
            elif free.covers(g):
                available.append(cell)
            else:
                part=areal(g.intersection(free));v=part.area/delta**2
                if v>HULL_SLIVER and part.geom_type!="Polygon":
                    blocked.append(cell)  # free part in several pieces
                    continue
                available.append(cell)
                share[(x,y)]=v if v>HULL_SLIVER else 0.
                pieces[(x,y)]=part if v>HULL_SLIVER else None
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
        if hull:
            top=r["max_area_m2"]
            if type(top) not in (int,float) or not isfinite(top) or top<area:
                raise ValueError("room maximum area must be a number at least its minimum")
        rooms.append({"id":r["id"],"min_area_cells":max(1,ceil(area/delta**2)),
                      "shapes":[[dimension(a),dimension(b)] for a,b in r["shapes_m"]]})
    s=parse_scenario({"id":raw["id"],"width":w,"height":h,"delta_m":delta,
                      "corridor":corridor,"blocked":blocked,"exits":exits,"rooms":rooms,
                      "relations":raw["relations"],"required":raw["required"],"forbidden":raw["forbidden"]},max_cells=max_cells,max_rooms=max_rooms)
    grid_area=(len(available)-len(share)+fsum(share.values()))*delta**2
    if hull:
        open_cells=set(map(tuple,available))|set(map(tuple,corridor))
        def piece(c):
            if c in pieces:return pieces[c]
            return box(x0+c[0]*delta,y0+c[1]*delta,x0+(c[0]+1)*delta,y0+(c[1]+1)*delta)
        edges={}
        for c in share:
            for n in ((c[0]+1,c[1]),(c[0]-1,c[1]),(c[0],c[1]+1),(c[0],c[1]-1)):
                if n in open_cells:
                    k=(c,n) if c<n else (n,c)
                    if k not in edges:edges[k]=_edge_share(piece(c),piece(n),delta)
        # Fixed spaces and holes in the deck: a room whose rectangle spans one
        # would surround it. Recorded as inclusive cell ranges of their bounds.
        islands=[]
        solid=unary_union([reserved,*map(Polygon,boundary.interiors)])
        for g in getattr(solid,"geoms",[solid]):
            if g.is_empty or g.area<=0:continue
            a,b,c,d=g.bounds
            islands.append((floor((a-x0)/delta+1e-9),floor((b-y0)/delta+1e-9),
                            ceil((c-x0)/delta-1e-9)-1,ceil((d-y0)/delta-1e-9)-1))
        s=replace(s,hull=Hull(tuple(sorted(share.items())),tuple(sorted(edges.items())),
                              tuple(sorted((r["id"],float(r["min_area_m2"]),float(r["max_area_m2"])) for r in raw["rooms"])),
                              tuple(sorted(set(islands)))))
    usable=boundary.difference(hall.union(reserved)).area
    return s,{"origin_m":[x0,y0],"boundary_area_m2":boundary.area,
              "circulation_area_m2":hall.area,"available_continuous_area_m2":usable,
              "available_grid_area_m2":grid_area,
              "discarded_usable_area_m2":max(0.,usable-grid_area),
              "corridor_grid_area_m2":len(corridor)*delta**2,
              **({"room_geometry":"hull_clipped","hull_cut_cells":sum(v>0 for v in share.values()),
                  "outside_cells":sum(v==0 for v in share.values())} if hull else {})}

def free_deck(raw):
    """The deck rooms may use: the boundary without fixed spaces (and holes)."""
    from shapely.ops import unary_union
    return polygon(raw["boundary"]).difference(unary_union([polygon(p) for p in raw["exclusions"]]))


def room_polygon(raw,s,origin,p,free=None):
    """A placement's room in metres: its rectangle, clipped by the free deck
    when the scenario's rooms follow the hull."""
    from shapely.geometry import box
    x0,y0=origin;d=s.delta_m
    g=box(x0+p.x*d,y0+p.y*d,x0+(p.x+p.w)*d,y0+(p.y+p.h)*d)
    if s.hull is None:return g
    return areal(g.intersection(free_deck(raw) if free is None else free))


def ring(g):
    """Counter-clockwise closed shell of a polygon, as [[x, y], ...]."""
    from shapely.geometry.polygon import orient
    return [[float(x),float(y)] for x,y in orient(g,1.).exterior.coords]


def validate_metric(raw,s,origin,layout):
    """Re-evaluate decoded rooms against original continuous geometry.

    Rooms that follow the deck are re-clipped here from the outline and fixed
    spaces, not taken from the grid's cell shares, and must be one polygon
    without holes.
    """
    from shapely.geometry import box
    from shapely.ops import unary_union
    score=objectives(s,layout)
    boundary=polygon(raw["boundary"])
    hall=polygon(raw["circulation"])
    reserved=unary_union([polygon(p) for p in raw["exclusions"]])
    rooms={r["id"]:r for r in raw["rooms"]}
    x0,y0=origin;d=s.delta_m
    clipped=s.hull is not None
    # Clipped rooms are computed independently of each other, so neighbours
    # may differ in the last bits along a shared wall.
    touch=1e-10 if clipped else 0
    outline=boundary.buffer(1e-9) if clipped else boundary
    free=free_deck(raw) if clipped else None
    seen=[];out=[]
    for p in layout:
        x,y=x0+p.x*d,y0+p.y*d
        g=room_polygon(raw,s,origin,p,free)
        if (g.is_empty or g.geom_type!="Polygon" or g.interiors or
            not outline.covers(g) or g.intersection(hall).area>touch or
            g.intersection(reserved).area>touch or any(g.intersection(q).area>touch for q in seen)):
            raise RuntimeError("decoded polygon violates original geometry")
        r=rooms[p.room_id]
        if g.area+1e-9<r["min_area_m2"] or (clipped and g.area>r["max_area_m2"]+1e-9) or not any(abs(p.w*d-a)<1e-9 and abs(p.h*d-b)<1e-9 for a,b in r["shapes_m"]):
            raise RuntimeError("decoded room violates metric program")
        ax,ay=p.access
        access=box(x0+ax*d,y0+ay*d,x0+(ax+1)*d,y0+(ay+1)*d)
        door=g.boundary.intersection(access.boundary).length
        if not hall.covers(access) or door<=0 or (clipped and door<d-1e-9):
            raise RuntimeError("decoded access cell not on corridor edge")
        seen.append(g)
        row={"room_id":p.room_id,"x_m":x,"y_m":y,"w_m":p.w*d,"h_m":p.h*d,"area_m2":g.area}
        if clipped:
            row.update({"polygon_m":ring(g),"fill":g.area/(p.w*p.h*d*d)})
        out.append(row)
    return {"raw_objectives":list(score),"metric_geometry_pass":True,"rooms":out,
            "scope":("containment, nonoverlap, area, rectangle dimensions and discrete access; no egress/structural/stability certification"
                     if not clipped else
                     "containment, nonoverlap, clipped area, bounding rectangle dimensions and discrete access; rooms are rectangles clipped by the free deck (outline and fixed spaces); no egress/structural/stability certification")}
