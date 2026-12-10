"""Explicit synthetic engineering requirements for single-deck layout research.

A fixed rectangular corridor is the deliberate v1 scope. No statutory values
are assumed; no door hardware, escape-route or structural certification.
"""
from dataclasses import dataclass
from math import isfinite
from .metric_bridge import compile_design,validate_metric,room_polygon,free_deck,areal
from .metric_geometry import polygon
from .model import distances
from .search import _domain

EPS=1e-9
# The grid admits a clipped room only with this margin above min_fill, so the
# audit, which re-clips the polygon, cannot reject it on a rounding tie.
FILL_MARGIN=1e-9
RULE_VERSION="metric-engineering-v1"
# v2 adds min_fill for rooms that follow the deck: the least share of a room's
# bounding rectangle that must be free deck. 1 keeps the room a whole
# rectangle; lower values let it follow the hull and fixed spaces.
HULL_RULE_VERSION="metric-engineering-v2"
ROOM_RULES=("zone","min_side_m","min_contact_m","max_corridor_path_m")

def positive(v):
    if type(v) not in (int,float) or not isfinite(v) or v<=0:
        raise ValueError("positive finite requirement expected")
    return float(v)

def rectangle(x,y,w,h):
    from shapely.geometry import box
    return box(x,y,x+w,y+h)

def contact_run(s,p):
    """Grid-derived contiguous wall/corridor contact containing selected cell.

    With rooms that follow the deck, only whole edges count, so the grid
    contact never exceeds the continuous one.
    """
    ax,ay=p.access
    if ay in (p.y-1,p.y+p.h) and p.x<=ax<p.x+p.w:
        inner=p.y if ay<p.y else p.y+p.h-1
        seq=[((x,ay),(x,inner)) for x in range(p.x,p.x+p.w)]
    elif ax in (p.x-1,p.x+p.w) and p.y<=ay<p.y+p.h:
        inner=p.x if ax<p.x else p.x+p.w-1
        seq=[((ax,y),(inner,y)) for y in range(p.y,p.y+p.h)]
    else:
        return 0.
    hull=s.hull
    def ok(j):
        out,room=seq[j]
        return out in s.corridor and (hull is None or hull.side(out,room)>=1-EPS)
    i=[a for a,_ in seq].index(p.access)
    if not ok(i):return 0.
    lo=hi=i
    while lo>0 and ok(lo-1):lo-=1
    while hi+1<len(seq) and ok(hi+1):hi+=1
    return (hi-lo+1)*s.delta_m

@dataclass
class EngineeringConstraints:
    scenario:object
    raw:dict
    mapping:dict
    spec:dict
    zones:dict
    zone_cells:dict
    nearest:dict
    circulation_network:dict | None=None

    def accepts(self,p):
        """Unary hard filters before search and ML scoring."""
        r=self.spec["rooms"][p.room_id]
        d=self.scenario.delta_m
        return (min(p.w,p.h)*d+EPS>=r["min_side_m"]
                and self.nearest[p.access]*d<=r["max_corridor_path_m"]+EPS
                and contact_run(self.scenario,p)+EPS>=r["min_contact_m"]
                and (r["zone"] is None or p.cells()<=self.zone_cells[r["zone"]])
                and ("min_fill" not in r or self.fills(p,r["min_fill"])))

    def fills(self,p,minimum):
        """Enough of the bounding rectangle is free deck (uncut rooms always are)."""
        h=self.scenario.hull
        cells=p.cells()
        if h is None or all(h.cell(c)>=1 for c in cells):return True
        return h.area(cells)/(p.w*p.h)>=minimum+FILL_MARGIN

    def validate(self,layout):
        """Independent full continuous geometry audit plus requirement evaluation.

        A failure is a solver/validator disagreement, never an ignored leaf.
        """
        from shapely.geometry import Point,LineString
        s=self.scenario; x0,y0=self.mapping["origin_m"];d=s.delta_m
        result=validate_metric(self.raw,s,(x0,y0),layout)
        hall=polygon(self.raw["circulation"])
        path_maps=[distances(s.corridor,e) for e in s.exits]
        rows=[];clipped=s.hull is not None;polys={}
        free=free_deck(self.raw) if clipped else None
        for p in layout:
            rule=self.spec["rooms"][p.room_id]
            frame=rectangle(x0+p.x*d,y0+p.y*d,p.w*d,p.h*d)
            g=room_polygon(self.raw,s,(x0,y0),p,free) if clipped else frame
            polys[p.room_id]=g
            ax,ay=p.access
            cell=rectangle(x0+ax*d,y0+ay*d,d,d)
            edge=g.boundary.intersection(cell.boundary)
            if edge.length<=0:
                raise RuntimeError("missing access contact")
            marker=edge.interpolate(.5,normalized=True)
            shared=g.boundary.intersection(hall.boundary)
            parts=list(shared.geoms) if hasattr(shared,"geoms") else [shared]
            contact=max((part.length for part in parts if part.distance(marker)<=EPS),default=0.)
            if self.circulation_network is not None:
                from .circulation_network import continuous_contact
                contact=continuous_contact(g,hall,marker,frame if clipped else None)
            path=min(m[p.access] for m in path_maps)*d
            zone=rule["zone"]
            fill=g.area/frame.area
            if (min(p.w*d,p.h*d)+EPS<rule["min_side_m"]
                or path>rule["max_corridor_path_m"]+EPS
                or contact+EPS<rule["min_contact_m"]
                or ("min_fill" in rule and fill+1e-7<rule["min_fill"])
                or (zone is not None and not (self.zones[zone].buffer(1e-9) if clipped else self.zones[zone]).covers(g))):
                raise RuntimeError("engineering constraint disagreement")
            row={"room_id":p.room_id,"zone":zone,"min_side_actual_m":min(p.w*d,p.h*d),
                 "available_wall_contact_m":contact,"corridor_center_path_m":path}
            if clipped:row.update({"fill":fill,"min_fill":rule["min_fill"]})
            rows.append(row)
        out={**result,"engineering_pass":True,"rules":rows,
             "scope":"declared concept constraints; corridor-center path and shared wall contact only, not actual doors or escape compliance"}
        if clipped:
            # The grid decides adjacency by shared cell-edge length; re-measure
            # it on the clipped polygons.
            walls=[]
            for a,b in sorted(s.required|s.forbidden):
                length=polys[a].boundary.intersection(polys[b].boundary).length
                kind="required" if (a,b) in s.required else "forbidden"
                if (kind=="required" and length<=0) or (kind=="forbidden" and length>1e-6):
                    raise RuntimeError("engineering constraint disagreement")
                walls.append({"a":a,"b":b,"kind":kind,"shared_wall_m":length})
            out["adjacency"]=walls
        return out

def compile_engineering(raw,spec,*,corridor_segments=None,expanded=False,hull=False):
    """Compile a frozen declared program. Only synthetic metric inputs accepted.

    ``hull``: rooms are rectangles clipped by the free deck (outline and
    fixed spaces), under rule contract v2 (per-room ``min_fill``).
    """
    import copy
    raw=copy.deepcopy(raw);spec=copy.deepcopy(spec)
    if hull and (not expanded or corridor_segments is None):raise ValueError("rooms that follow the hull require a corridor-network project")
    s,mapping=compile_design(raw,expanded=expanded,hull=hull)
    basis={"synthetic_design_demo":"synthetic_research_assumptions","declared_concept_design":"declared_project_requirements"}[raw["source_kind"]]
    if set(spec)!={"rule_version","basis","corridor_min_width_m","zones","rooms"} or spec["rule_version"]!=(HULL_RULE_VERSION if hull else RULE_VERSION) or spec["basis"]!=basis:
        raise ValueError("explicit matching concept rule contract required")
    hall=polygon(raw["circulation"])
    x1,y1,x2,y2=hall.bounds
    if corridor_segments is None and not hall.equals(rectangle(x1,y1,x2-x1,y2-y1)):
        raise ValueError("v1 supports only a straight rectangular corridor")
    # Exact grid coverage is required: a fractional corridor strip would make
    # continuous contact and the grid access proxy inconsistent.
    if abs(mapping["corridor_grid_area_m2"]-hall.area)>EPS:
        raise ValueError("corridor must align fully to grid")
    min_width=positive(spec["corridor_min_width_m"])
    network=None
    if corridor_segments is None:
        if min(x2-x1,y2-y1)+EPS<min_width:raise ValueError("fixed corridor below declared minimum width")
    else:
        if not expanded or raw["source_kind"]!="declared_concept_design":raise ValueError("network requires expanded declared project")
        from .circulation_network import validate_segments
        network=validate_segments(raw,corridor_segments,min_width,mapping["origin_m"])
    boundary=polygon(raw["boundary"])
    zones={};zone_cells={}; ox,oy=mapping["origin_m"];d=s.delta_m
    if hull:
        # A cut cell belongs to a zone when its free part does.
        free=free_deck(raw)
        def piece(x,y):
            g=rectangle(ox+x*d,oy+y*d,d,d)
            return g if s.hull.cell((x,y))>=1 else areal(g.intersection(free))
    else:
        def piece(x,y):
            return rectangle(ox+x*d,oy+y*d,d,d)
    if not isinstance(spec["zones"],dict) or not isinstance(spec["rooms"],dict):
        raise ValueError("invalid zone or room rules")
    for name,data in spec["zones"].items():
        if not isinstance(name,str) or not name.strip():
            raise ValueError("invalid zone name")
        g=polygon(data)
        # Zones that follow the hull share its curve; allow rounding there.
        if not (boundary.buffer(1e-9) if hull else boundary).covers(g):
            raise ValueError("functional zone outside deck")
        zones[name]=g
        cover=g.buffer(1e-9) if hull else g
        zone_cells[name]=frozenset((x,y) for x in range(s.width) for y in range(s.height)
                                    if (q:=piece(x,y)).is_empty or cover.covers(q))
    if set(spec["rooms"])!={r.id for r in s.rooms}:
        raise ValueError("every room requires exactly one engineering rule")
    for r in spec["rooms"].values():
        if set(r)!=set(ROOM_RULES+(("min_fill",) if hull else ())):
            raise ValueError("invalid room constraint fields")
        if hull and (type(r["min_fill"]) not in (int,float) or not isfinite(r["min_fill"]) or not 0.3<=r["min_fill"]<=1):
            raise ValueError("min_fill must be between 0.3 and 1")
        if r["zone"] is not None and r["zone"] not in zones:
            raise ValueError("unknown room zone")
        for k in ("min_side_m","min_contact_m","max_corridor_path_m"):
            positive(r[k])
    maps=[distances(s.corridor,e) for e in s.exits]
    nearest={c:min(m[c] for m in maps) for c in s.corridor}
    return EngineeringConstraints(s,raw,mapping,spec,zones,zone_cells,nearest,network)

def domain_counts(c):
    out={}
    for r in c.scenario.rooms:
        total=accepted=0
        for p,_,_ in _domain(c.scenario,r):
            total+=1;accepted+=c.accepts(p)
        out[r.id]={"original":total,"admitted":accepted,"rejected":total-accepted}
    return out
