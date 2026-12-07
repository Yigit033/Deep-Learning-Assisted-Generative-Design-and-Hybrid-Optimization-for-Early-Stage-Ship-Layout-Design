"""Explicit synthetic engineering requirements for single-deck layout research.

A fixed rectangular corridor is the deliberate v1 scope. No statutory values
are assumed; no door hardware, escape-route or structural certification.
"""
from dataclasses import dataclass
from math import isfinite
from .metric_bridge import compile_design,validate_metric
from .metric_geometry import polygon
from .model import distances
from .search import _domain

EPS=1e-9
RULE_VERSION="metric-engineering-v1"

def positive(v):
    if type(v) not in (int,float) or not isfinite(v) or v<=0:
        raise ValueError("positive finite requirement expected")
    return float(v)

def rectangle(x,y,w,h):
    from shapely.geometry import box
    return box(x,y,x+w,y+h)

def contact_run(s,p):
    """Grid-derived contiguous wall/corridor contact containing selected cell."""
    ax,ay=p.access
    if ay in (p.y-1,p.y+p.h) and p.x<=ax<p.x+p.w:
        seq=[(x,ay) for x in range(p.x,p.x+p.w)]
    elif ax in (p.x-1,p.x+p.w) and p.y<=ay<p.y+p.h:
        seq=[(ax,y) for y in range(p.y,p.y+p.h)]
    else:
        return 0.
    i=seq.index(p.access)
    if seq[i] not in s.corridor:return 0.
    lo=hi=i
    while lo>0 and seq[lo-1] in s.corridor:lo-=1
    while hi+1<len(seq) and seq[hi+1] in s.corridor:hi+=1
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
                and (r["zone"] is None or p.cells()<=self.zone_cells[r["zone"]]))

    def validate(self,layout):
        """Independent full continuous geometry audit plus requirement evaluation.

        A failure is a solver/validator disagreement, never an ignored leaf.
        """
        from shapely.geometry import Point,LineString
        s=self.scenario; x0,y0=self.mapping["origin_m"];d=s.delta_m
        result=validate_metric(self.raw,s,(x0,y0),layout)
        hall=polygon(self.raw["circulation"])
        path_maps=[distances(s.corridor,e) for e in s.exits]
        rows=[]
        for p in layout:
            rule=self.spec["rooms"][p.room_id]
            g=rectangle(x0+p.x*d,y0+p.y*d,p.w*d,p.h*d)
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
                contact=continuous_contact(g,hall,marker)
            path=min(m[p.access] for m in path_maps)*d
            zone=rule["zone"]
            if (min(p.w*d,p.h*d)+EPS<rule["min_side_m"]
                or path>rule["max_corridor_path_m"]+EPS
                or contact+EPS<rule["min_contact_m"]
                or (zone is not None and not self.zones[zone].covers(g))):
                raise RuntimeError("engineering constraint disagreement")
            rows.append({"room_id":p.room_id,"zone":zone,"min_side_actual_m":min(p.w*d,p.h*d),
                         "available_wall_contact_m":contact,"corridor_center_path_m":path})
        return {**result,"engineering_pass":True,"rules":rows,
                "scope":"synthetic declared constraints; corridor-center path and shared wall contact only, not actual doors or escape compliance"}

def compile_engineering(raw,spec,*,corridor_segments=None,expanded=False):
    """Compile a frozen declared program. Only synthetic metric inputs accepted."""
    import copy
    raw=copy.deepcopy(raw);spec=copy.deepcopy(spec)
    s,mapping=compile_design(raw,expanded=expanded)
    basis={"synthetic_design_demo":"synthetic_research_assumptions","declared_concept_design":"declared_project_requirements"}[raw["source_kind"]]
    if set(spec)!={"rule_version","basis","corridor_min_width_m","zones","rooms"} or spec["rule_version"]!=RULE_VERSION or spec["basis"]!=basis:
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
    if not isinstance(spec["zones"],dict) or not isinstance(spec["rooms"],dict):
        raise ValueError("invalid zone or room rules")
    for name,data in spec["zones"].items():
        if not isinstance(name,str) or not name.strip():
            raise ValueError("invalid zone name")
        g=polygon(data)
        if not boundary.covers(g):
            raise ValueError("functional zone outside deck")
        zones[name]=g
        zone_cells[name]=frozenset((x,y) for x in range(s.width) for y in range(s.height)
                                    if g.covers(rectangle(ox+x*d,oy+y*d,d,d)))
    if set(spec["rooms"])!={r.id for r in s.rooms}:
        raise ValueError("every room requires exactly one engineering rule")
    for r in spec["rooms"].values():
        if set(r)!={"zone","min_side_m","min_contact_m","max_corridor_path_m"}:
            raise ValueError("invalid room constraint fields")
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
