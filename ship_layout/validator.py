"""Independent full-layout validation and exact objective evaluation."""
from .model import Scenario, Placement, neighbors, distances


def adjacent(a,b):
    return any(n in b for c in a for n in neighbors(c))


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
        cells=p.cells()
        by_id[p.room_id]=cells
        if cells & (s.blocked|s.corridor):
            errors.append(f"C02:{p.room_id}:reserved")
        if cells & occupied:
            errors.append(f"C03:{p.room_id}")
        occupied.update(cells)
        if p.access not in reachable or not any(n in cells for n in neighbors(p.access)):
            errors.append(f"C06:{p.room_id}")
    for rid in sorted(requirements.keys()-by_id.keys()):
        errors.append(f"C01:{rid}:missing")
    for a,b in sorted(s.required|s.forbidden):
        if a in by_id and b in by_id:
            touches=adjacent(by_id[a],by_id[b])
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
