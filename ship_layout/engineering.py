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

def contact_runs(s,x,y,w,h):
    """``contact_run`` for every door of one rectangle, as ``{door: metres}``.

    Scans each side once instead of once per door; doors without contact are
    absent. Large decks enumerate millions of (rectangle, door) pairs, and a
    rectangle's doors are enumerated consecutively, so callers cache the last
    rectangle's runs.
    """
    hull,corridor,d=s.hull,s.corridor,s.delta_m
    out={}
    def scan(pairs):
        run=[]
        for out_c,room in pairs:
            if out_c in corridor and (hull is None or hull.side(out_c,room)>=1-EPS):
                run.append(out_c)
                continue
            for c in run:out[c]=len(run)*d
            run=[]
        for c in run:out[c]=len(run)*d
    scan([((i,y-1),(i,y)) for i in range(x,x+w)])
    scan([((i,y+h),(i,y+h-1)) for i in range(x,x+w)])
    scan([((x-1,j),(x,j)) for j in range(y,y+h)])
    scan([((x+w,j),(x+w-1,j)) for j in range(y,y+h)])
    return out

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
                and self.contact(p)+EPS>=r["min_contact_m"]
                and self._rectangle_ok(p,r))

    def contact(self,p):
        """``contact_run(scenario, p)``, computed once per rectangle."""
        key=(p.x,p.y,p.w,p.h)
        cached=self.__dict__.get("_runs")
        if cached is None or cached[0]!=key:
            cached=self.__dict__["_runs"]=(key,contact_runs(self.scenario,*key))
        return cached[1].get(p.access,0.)

    def _rectangle_ok(self,p,r):
        """Zone and fill, which depend on the room and rectangle, not the door."""
        key=(p.room_id,p.x,p.y,p.w,p.h)
        cached=self.__dict__.get("_rect")
        if cached is not None and cached[0]==key:return cached[1]
        ok=((r["zone"] is None or self._in_zone(p,r["zone"]))
            and ("min_fill" not in r or self.fills(p,r["min_fill"])))
        self.__dict__["_rect"]=(key,ok)
        return ok

    def _in_zone(self,p,zone):
        """``p.cells() <= zone_cells[zone]``, row by row on bit rows."""
        rows=self.__dict__.setdefault("_zone_rows",{}).get(zone)
        if rows is None:
            rows=[0]*self.scenario.height
            for x,y in self.zone_cells[zone]:rows[y]|=1<<x
            self.__dict__["_zone_rows"][zone]=rows
        if p.x<0 or p.y<0 or p.y+p.h>len(rows):return False
        want=((1<<p.w)-1)<<p.x
        return all(rows[y]&want==want for y in range(p.y,p.y+p.h))

    def __getstate__(self):
        # Caches are rebuilt on demand; do not ship them to worker processes.
        return {k:v for k,v in self.__dict__.items() if not k.startswith("_")}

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

def _cell_pieces(raw,s,mapping,hull):
    """Every grid cell's deck piece, for zone membership: ``(cells, geometries, empty)``.

    A cell's piece is its square; with rooms that follow the hull, a cut cell's
    piece is its free part, and a cell with no free part belongs to every zone.
    Squares are built with the same float expressions as ``rectangle``.
    """
    import numpy as np,shapely
    ox,oy=mapping["origin_m"];d=s.delta_m
    cells=[(x,y) for x in range(s.width) for y in range(s.height)]
    xs=np.array([c[0] for c in cells],dtype=np.int64);ys=np.array([c[1] for c in cells],dtype=np.int64)
    x0=ox+xs*d;y0=oy+ys*d
    geoms=shapely.box(x0,y0,x0+d,y0+d)
    empty=np.zeros(len(cells),dtype=bool)
    if hull:
        free=free_deck(raw)
        for i,c in enumerate(cells):
            if s.hull.cell(c)<1:
                geoms[i]=areal(geoms[i].intersection(free))
                empty[i]=geoms[i].is_empty
    return cells,geoms,empty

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
    zones={};zone_cells={}
    if not isinstance(spec["zones"],dict) or not isinstance(spec["rooms"],dict):
        raise ValueError("invalid zone or room rules")
    pieces=None
    for name,data in spec["zones"].items():
        if not isinstance(name,str) or not name.strip():
            raise ValueError("invalid zone name")
        g=polygon(data)
        # Zones that follow the hull share its curve; allow rounding there.
        if not (boundary.buffer(1e-9) if hull else boundary).covers(g):
            raise ValueError("functional zone outside deck")
        zones[name]=g
        if pieces is None:pieces=_cell_pieces(raw,s,mapping,hull)
        cells,geoms,empty=pieces
        import shapely
        cover=g.buffer(1e-9) if hull else g
        shapely.prepare(cover)
        inside=empty|shapely.covers(cover,geoms)
        zone_cells[name]=frozenset(c for c,ok in zip(cells,inside.tolist()) if ok)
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
