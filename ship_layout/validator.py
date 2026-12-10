"""Independent full-layout validation and exact objective evaluation."""
from .model import Scenario, Placement, neighbors, distances, HULL_EPS

# A room must clear its area limits by this margin, in m2, so the grid's sum
# of cell shares and the audit's polygon area cannot disagree on a tie. Far
# below any drawing's precision.
AREA_MARGIN_M2 = 1e-7


def adjacent(a,b):
    return any(n in b for c in a for n in neighbors(c))


def hull_room(s,p):
    """A room that follows the deck: area within its limits, one connected
    piece, not around a fixed space.

    The area is the free-deck part of the rectangle. Uncut rectangles already meet
    the minimum: their shape is checked against the integer cell minimum,
    which rounds the exact one up.
    """
    cells=p.cells();d2=s.delta_m**2
    low,high=s.hull.limits(p.room_id)
    if all(s.hull.cell(c)>=1 for c in cells):
        return p.w*p.h*d2<=high-AREA_MARGIN_M2
    area=s.hull.area(cells)*d2
    return (low+AREA_MARGIN_M2<=area<=high-AREA_MARGIN_M2 and s.hull.connected(cells)
            and not s.hull.surrounds(p.x,p.y,p.w,p.h))


def violations(s: Scenario, layout: tuple[Placement,...]) -> tuple[str,...]:
    errors=[]
    requirements={r.id:r for r in s.rooms}
    by_id={}
    occupied=set()
    reachable=distances(s.corridor,min(s.exits))
    for p in layout:
        r=requirements.get(p.room_id)
        if r is None or p.room_id in by_id:
            errors.append(f"C01:{p.room_id}")
            continue
        if any(type(v) is not int for v in (p.x,p.y,p.w,p.h)):
            errors.append(f"C04:{p.room_id}:noninteger")
            continue
        if p.w<=0 or p.h<=0 or (p.w,p.h) not in r.shapes or p.w*p.h<r.min_area_cells:
            errors.append(f"C04:{p.room_id}:shape")
            continue
        if p.x<0 or p.y<0 or p.x+p.w>s.width or p.y+p.h>s.height:
            errors.append(f"C02:{p.room_id}:bounds")
            continue
        if s.hull is not None and not hull_room(s,p):
            errors.append(f"C04:{p.room_id}:hull")
        cells=p.cells()
        by_id[p.room_id]=cells
        if cells & (s.blocked|s.corridor):
            errors.append(f"C02:{p.room_id}:reserved")
        if cells & occupied:
            errors.append(f"C03:{p.room_id}")
        occupied.update(cells)
        if p.access not in reachable or not any(n in cells and (s.hull is None or s.hull.side(n,p.access)>=1-HULL_EPS)
                                                for n in neighbors(p.access)):
            errors.append(f"C06:{p.room_id}")
    for rid in sorted(requirements.keys()-by_id.keys()):
        errors.append(f"C01:{rid}:missing")
    for a,b in sorted(s.required|s.forbidden):
        if a in by_id and b in by_id:
            touches=adjacent(by_id[a],by_id[b]) if s.hull is None else s.hull.touch(by_id[a],by_id[b])
            if ((a,b) in s.required and not touches) or ((a,b) in s.forbidden and touches):
                errors.append(f"C05:{a}:{b}")
    return tuple(errors)


def objectives(s: Scenario, layout: tuple[Placement,...]) -> tuple[int,int]:
    if violations(s,layout):
        raise ValueError("cannot score invalid layout")
    return _score_valid(s,layout)


def _score_valid(s,layout):
    by_id={p.room_id:p for p in layout}
    cache={}
    weighted=0
    for a,b,w in s.relations:
        source=by_id[a].access
        if source not in cache:
            cache[source]=distances(s.corridor,source)
        weighted += w*cache[source][by_id[b].access]
    xmin=min(p.x for p in layout); ymin=min(p.y for p in layout)
    xmax=max(p.x+p.w for p in layout); ymax=max(p.y+p.h for p in layout)
    gap=(xmax-xmin)*(ymax-ymin)-sum(p.w*p.h for p in layout)
    return weighted,gap
