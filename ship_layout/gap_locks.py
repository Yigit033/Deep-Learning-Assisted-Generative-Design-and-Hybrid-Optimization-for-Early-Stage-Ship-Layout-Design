"""Declared CAD linework protection; not physical door or escape certification."""
from shapely.geometry import LineString
from shapely import affinity
from .gap_rules import txt

def line_guards(scan,locks,scale,origin,z,scope):
    if not isinstance(locks,list) or len(locks)>50:raise ValueError("Maximum 50 declared source line locks")
    byid={r["id"]:r for r in scan.get("lines",[])}
    seen=set();guards=[]
    for r in locks:
        if not isinstance(r,dict) or set(r)!={"line_id","clearance_m","basis","role"}:raise ValueError("Invalid source line lock")
        id=r["line_id"]
        if not isinstance(id,str) or id in seen or id not in byid:raise ValueError("Unknown or duplicate source line lock")
        seen.add(id)
        if r["role"] not in ("portal","access_route","structure","equipment"):raise ValueError("Unknown lock role")
        if not txt(r["basis"],"lock evidence",2000):raise ValueError("Documentary basis required for every source lock")
        radius=r["clearance_m"]
        if type(radius) not in (int,float) or not 0<=radius<=10:raise ValueError("Invalid declared clearance")
        line=byid[id]
        if abs(line["z"]-z)>1e-6:raise ValueError("Source lock is on a different drawing plane")
        g=LineString(line["xy"])
        g=affinity.scale(affinity.translate(g,-origin[0],-origin[1]),scale,scale,origin=(0,0))
        if not g.is_valid or g.is_empty or g.length<=0:raise ValueError("Invalid locked line")
        # Radius is a user-declared protection distance, not a regulatory clearance.
        guard=g.buffer(radius,quad_segs=16) if radius>0 else g
        if not scope.intersects(guard):raise ValueError("Source lock is outside review scope")
        guards.append(guard)
    return guards
