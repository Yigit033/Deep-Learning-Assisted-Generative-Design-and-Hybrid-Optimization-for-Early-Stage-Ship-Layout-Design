"""Explicit orthogonal rectangular corridor network, exact union and full-width joins."""
from math import isfinite
from .metric_geometry import polygon

EPS=1e-8

def validate_segments(raw,segments,min_width,origin):
    from shapely.geometry import box
    from shapely.ops import unary_union
    if type(min_width) not in (int,float) or not isfinite(min_width) or min_width<=0:raise ValueError("invalid declared corridor width")
    if not isinstance(segments,list) or not 1<=len(segments)<=64:raise ValueError("expected 1..64 corridor segments")
    shapes=[];d=raw["delta_m"];ox,oy=origin
    for spec in segments:
        g=polygon(spec);x,y,X,Y=g.bounds
        if not g.equals(box(x,y,X,Y)) or min(X-x,Y-y)+EPS<min_width:
            raise ValueError("each corridor segment must be rectangular and meet declared width")
        if any(abs(v/d-round(v/d))>EPS for v in (x-ox,X-ox,y-oy,Y-oy)):
            raise ValueError("corridor segment must align to grid")
        if any(g.equals(q) for q in shapes):raise ValueError("duplicate corridor segment")
        shapes.append(g)
    if not unary_union(shapes).equals(polygon(raw["circulation"])):
        raise ValueError("declared corridor polygon must equal segment union")
    links=[set() for _ in shapes]
    for i,a in enumerate(shapes):
        for j,b in enumerate(shapes[:i]):
            joint=a.intersection(b)
            if joint.is_empty or joint.geom_type=="Point":continue
            x,y,X,Y=joint.bounds
            if joint.area>EPS:
                adequate=min(X-x,Y-y)+EPS>=min_width
            else:
                adequate=joint.length+EPS>=min_width
            if not adequate:raise ValueError("corridor joint below declared clear span")
            links[i].add(j);links[j].add(i)
    visited={0};stack=[0]
    while stack:
        for j in links[stack.pop()]-visited:
            visited.add(j);stack.append(j)
    if len(visited)!=len(shapes):raise ValueError("corridor segments must form a connected full-width network")
    return {"segments_m":[list(g.bounds) for g in shapes],"links":[[i,j] for i,ns in enumerate(links) for j in sorted(ns) if i<j],"segment_count":len(shapes),"full_width_joins":sum(map(len,links))//2,
            "minimum_segment_width_m":min(min(g.bounds[2]-g.bounds[0],g.bounds[3]-g.bounds[1]) for g in shapes),
            "declared_min_width_m":min_width,"scope":"segment and joint span checks, not certified clear widths or escape routes"}

def continuous_contact(room,hall,marker,frame=None):
    """Contiguous shared length on the selected straight room wall only.

    ``frame``: the bounding rectangle of a room the deck outline clips. Its
    walls are measured where they are still room boundary.
    """
    from shapely.geometry import LineString
    from shapely.ops import unary_union,linemerge
    x,y,X,Y=(room if frame is None else frame).bounds
    result=0.
    for a,b in (((x,y),(X,y)),((X,y),(X,Y)),((X,Y),(x,Y)),((x,Y),(x,y))):
        wall=LineString([a,b])
        if wall.distance(marker)>EPS:continue
        if frame is not None:wall=wall.intersection(room.boundary)
        g=wall.intersection(hall.boundary)
        if g.geom_type=="LineString":parts=[g]
        else:
            parts=[v for v in getattr(g,"geoms",()) if v.geom_type=="LineString" and v.length>0]
            if parts:
                merged=unary_union(parts)
                if merged.geom_type=="MultiLineString":merged=linemerge(merged)
                parts=[merged] if merged.geom_type=="LineString" else list(getattr(merged,"geoms",()))
        result=max(result,max((p.length for p in parts if p.distance(marker)<=EPS),default=0.))
    return result
