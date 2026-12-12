"""Deck takeoff: from a reviewed general-arrangement drawing to a solvable concept project.

Real GA drawings do not contain rooms. Walls are split across layers and
broken by doors, so exact polygonization of the linework rarely yields a
cabin as one face. A takeoff is therefore the designer's explicit tracing of
one deck, in the native coordinates of one reviewed drawing (pinned by
SHA-256):

* the deck outline,
* corridor rectangles,
* fixed spaces that stay where they are (stairs, casings, technical rooms),
* the rooms to re-plan, optionally with their printed area, and
* the corridor access points (stair landings, doors to the rest of the ship).

``propose_room`` helps with the tracing: a click inside a room becomes an
axis-aligned wall rectangle, found by casting parallel rays against the
source linework. Each side sits at the median first hit, so a door opening,
which only some rays pass through, does not move a wall. A proposal reports
its per-side ray support and the source lines it rests on; it never decides.

``build_project`` converts an accepted takeoff into a concept-project-v3 that
the solver accepts, and reports every approximation on the way: corridor
snapping to the grid, wall strips absorbed into the design envelope, traced
versus printed areas, and grid area lost on the way. Rooms follow the deck:
a room is a grid rectangle clipped by the deck outline and the reserved
space, so rooms along a curved hull or a slanted wall keep that space. What the solver produces from it is a re-planning study of
the traced rooms inside the traced envelope, not an approved arrangement.
"""
import re
from math import ceil, floor, hypot, isfinite

from .engineering import HULL_RULE_VERSION
from .model import MAX_CELLS, MAX_ROOMS  # engine capacity (expanded projects)
from .metric_geometry import polygon

SCHEMA = "deck-takeoff-v1"
REPORT_SCHEMA = "deck-takeoff-report-v1"
OVERLAP_M2 = 0.01    # traced shapes may touch, not overlap
MAX_TRACED = 3 * MAX_ROOMS  # traced rooms before en-suite parts are merged
MAX_SHAPES = 16
CUT_SHAPES = 4       # of those, rectangles larger than the area slack allows, for rooms the hull cuts
# Grid sizes whose multiples are exact in binary floating point. With a grid
# such as 0.15 m the solver's cell arithmetic and the validator's continuous
# geometry differ by ~1e-16 m and the audit rightly stops the run.
GRIDS = (1.0, 0.5, 0.25, 0.125, 0.0625)
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.()+-]{0,39}")

SETTINGS = {
    "delta_m": 0.25,              # grid resolution
    "wall_gap_m": 0.3,            # widest wall or partition absorbed between traced spaces
    "min_side_m": 1.5,            # shortest room side the solver may propose
    "min_door_m": 0.7,            # room wall run that must face the corridor
    "corridor_min_width_m": 0.8,  # declared clear corridor width
    "area_tolerance": 0.0,        # program area = traced area x (1 - tolerance)
    "area_slack": 0.3,            # allowed room area above the program area
    "max_aspect": 3.0,            # longest / shortest side of a room's rectangle
    "max_corridor_path_m": 100.0, # corridor walk from an access point to a door
    "min_fill": 0.7,              # least share of a room's rectangle on the deck (1 = whole rectangles)
}
# Saved takeoffs from before rooms followed the hull have no min_fill.
OPTIONAL_SETTINGS = ("min_fill",)
SETTING_RANGES = {
    "delta_m": (0.0625, 1.0), "wall_gap_m": (0.0, 1.0), "min_side_m": (0.3, 20.0),
    "min_door_m": (0.1, 5.0), "corridor_min_width_m": (0.3, 10.0),
    "area_tolerance": (0.0, 0.5), "area_slack": (0.0, 2.0), "max_aspect": (1.0, 10.0),
    "max_corridor_path_m": (1.0, 10000.0), "min_fill": (0.3, 1.0),
}


# --------------------------------------------------------------------------- validation

def _number(v, name, lo=None, hi=None):
    if type(v) not in (int, float) or not isfinite(v):
        raise ValueError(f"{name} must be a finite number")
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        raise ValueError(f"{name} must be within [{lo}, {hi}]")
    return float(v)


def _text(v, name, limit=200):
    if not isinstance(v, str) or not v.strip() or len(v) > limit:
        raise ValueError(f"{name} must be non-empty text of at most {limit} characters")
    return v.strip()


def _point(v, name):
    if not isinstance(v, (list, tuple)) or len(v) != 2:
        raise ValueError(f"{name} must be an [x, y] point")
    return (_number(v[0], name), _number(v[1], name))


def _ring(points, name):
    if not isinstance(points, list) or not 4 <= len(points) <= 2048:
        raise ValueError(f"{name} must be a closed ring of 4..2048 points")
    ring = [_point(p, name) for p in points]
    try:
        return polygon({"shell": [list(p) for p in ring], "holes": []})
    except ValueError as e:
        raise ValueError(f"{name}: {e}") from None


def _rows(v, name, fields, lo, hi):
    if not isinstance(v, list) or not lo <= len(v) <= hi:
        raise ValueError(f"{name} must list {lo}..{hi} entries")
    for row in v:
        if not isinstance(row, dict) or set(row) != set(fields):
            raise ValueError(f"each {name} entry needs exactly: {', '.join(fields)}")
    return v


def validate(takeoff):
    """Strict schema check; returns the takeoff with shapely geometry in native units."""
    if not isinstance(takeoff, dict) or set(takeoff) != {
            "schema", "source_sha256", "deck", "meters_per_unit", "scale_basis",
            "outline", "corridors", "fixed", "rooms", "access", "settings"}:
        raise ValueError("deck-takeoff-v1 object with all fields required")
    if takeoff["schema"] != SCHEMA:
        raise ValueError("unsupported takeoff schema")
    sha = takeoff["source_sha256"]
    if not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise ValueError("source_sha256 must be the reviewed drawing's SHA-256")
    s = takeoff["settings"]
    if not isinstance(s, dict) or not set(SETTINGS) - set(OPTIONAL_SETTINGS) <= set(s) <= set(SETTINGS):
        raise ValueError("settings need exactly: " + ", ".join(SETTINGS))
    s = {**{k: SETTINGS[k] for k in OPTIONAL_SETTINGS}, **s}
    settings = {k: _number(s[k], k, *SETTING_RANGES[k]) for k in SETTINGS}
    if settings["delta_m"] not in GRIDS:
        raise ValueError("delta_m must be one of " + ", ".join(f"{g:g}" for g in GRIDS) + " m")
    out = {
        "sha256": sha,
        "deck": _text(takeoff["deck"], "deck name", 80),
        "k": _number(takeoff["meters_per_unit"], "meters_per_unit", 1e-9, 1000.0),
        "scale_basis": _text(takeoff["scale_basis"], "scale basis", 2000),
        "outline": _ring(takeoff["outline"], "deck outline"),
        "settings": settings,
    }
    from shapely.geometry import box, Point
    ids = set()

    def ident(v, kind):
        if not isinstance(v, str) or not ID.fullmatch(v):
            raise ValueError(f"{kind} id must be 1..40 letters, digits, space or _.()+-")
        if v in ids:
            raise ValueError(f"duplicate id {v!r}")
        ids.add(v)
        return v

    out["corridors"] = []
    for c in _rows(takeoff["corridors"], "corridors", ("id", "rect"), 1, 64):
        if not isinstance(c["rect"], list) or len(c["rect"]) != 4:
            raise ValueError("corridor rect must be [x0, y0, x1, y1]")
        x0, y0, x1, y1 = (_number(v, "corridor rect") for v in c["rect"])
        if not (x1 > x0 and y1 > y0):
            raise ValueError(f"corridor {c['id']!r} rect must have x1>x0 and y1>y0")
        out["corridors"].append({"id": ident(c["id"], "corridor"), "g": box(x0, y0, x1, y1)})
    out["fixed"] = [{"id": ident(f["id"], "fixed space"), "name": _text(f["name"], "fixed space name", 80),
                     "g": _ring(f["polygon"], f"fixed space {f['id']!r}")}
                    for f in _rows(takeoff["fixed"], "fixed", ("id", "name", "polygon"), 0, 400)]
    out["rooms"] = []
    for r in _rows(takeoff["rooms"], "rooms", ("id", "name", "polygon", "printed_area_m2", "part_of"), 1, MAX_TRACED):
        printed = r["printed_area_m2"]
        if printed is not None:
            printed = _number(printed, "printed area", 0.01, 100000.0)
        if r["part_of"] is not None and not isinstance(r["part_of"], str):
            raise ValueError("part_of must be a room id or null")
        out["rooms"].append({"id": ident(r["id"], "room"), "name": _text(r["name"], "room name", 80),
                             "g": _ring(r["polygon"], f"room {r['id']!r}"),
                             "printed": printed, "part_of": r["part_of"]})
    out["access"] = [{"id": ident(a["id"], "access point"), "name": _text(a["name"], "access name", 80),
                      "p": Point(_point(a["xy"], "access point"))}
                     for a in _rows(takeoff["access"], "access", ("id", "name", "xy"), 1, 16)]
    rooms = {r["id"]: r for r in out["rooms"]}
    for r in out["rooms"]:
        parent = r["part_of"]
        if parent is None:
            continue
        if parent not in rooms or parent == r["id"] or rooms[parent]["part_of"] is not None:
            raise ValueError(f"room {r['id']!r}: part_of must name a top-level room")
    return out


# --------------------------------------------------------------------------- room proposal

def _small_blocks(lines, window, limit):
    """Root handles of block inserts no larger than ``limit``: door and fitting symbols.

    Block-expanded linework carries ids of the form ``<insert>/<n>``. Walls
    are not drawn as blocks that small; door leaves, swings and sanitary
    fittings are.
    """
    x0, y0, x1, y1 = window
    ext = {}
    for line in lines:
        if "/" not in line["id"]:
            continue
        xs = [p[0] for p in line["xy"]]; ys = [p[1] for p in line["xy"]]
        if max(xs) < x0 or min(xs) > x1 or max(ys) < y0 or min(ys) > y1:
            continue
        b = ext.get(line["root_handle"])
        box = (min(xs), min(ys), max(xs), max(ys))
        ext[line["root_handle"]] = box if b is None else (min(b[0], box[0]), min(b[1], box[1]),
                                                           max(b[2], box[2]), max(b[3], box[3]))
    return {h for h, (a, b, c, d) in ext.items() if max(c - a, d - b) <= limit}


def _segments(lines, layers, window, skip_kinds=(), skip_roots=frozenset()):
    import numpy as np
    x0, y0, x1, y1 = window
    rows, ids = [], []
    for line in lines:
        if ((layers is not None and line["layer"] not in layers) or line.get("kind") in skip_kinds
                or line.get("root_handle") in skip_roots):
            continue
        pts = line["xy"]
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            if max(ax, bx) < x0 or min(ax, bx) > x1 or max(ay, by) < y0 or min(ay, by) > y1:
                continue
            rows.append((ax, ay, bx, by))
            ids.append(line["id"])
    return np.array(rows, dtype=float).reshape(-1, 4), ids


def _first_hits(seg, origin, direction, offsets):
    """Distance to the first segment crossed by each parallel ray (inf if none)."""
    import numpy as np
    ox, oy = origin
    ax, ay, bx, by = seg.T if len(seg) else (np.empty(0),) * 4
    hits, owners = [], []
    for o in offsets:
        if direction in ("+x", "-x"):
            y = oy + o
            lo, hi = np.minimum(ay, by), np.maximum(ay, by)
            m = (lo <= y) & (y <= hi) & (ay != by)
            t = (y - ay[m]) / (by[m] - ay[m])
            pos = ax[m] + t * (bx[m] - ax[m])
            d = pos - ox if direction == "+x" else ox - pos
        else:
            x = ox + o
            lo, hi = np.minimum(ax, bx), np.maximum(ax, bx)
            m = (lo <= x) & (x <= hi) & (ax != bx)
            t = (x - ax[m]) / (bx[m] - ax[m])
            pos = ay[m] + t * (by[m] - ay[m])
            d = pos - oy if direction == "+y" else oy - pos
        idx = np.flatnonzero(m)
        ok = d > 1e-9
        if ok.any():
            j = int(np.argmin(np.where(ok, d, np.inf)))
            hits.append(float(d[j]))
            owners.append(int(idx[j]))
        else:
            hits.append(float("inf"))
            owners.append(None)
    return hits, owners


def _enclosed(seg, seed, rect, support, door):
    """Free region around the seed, with openings up to ``door`` closed.

    Wall lines are thickened by half a door width, so their round end caps
    meet across door openings. The free component holding the seed is grown
    back by the same amount (mitred, so square corners stay square), which
    returns it to the wall faces. Sides the rays found straight and
    well supported are then clipped exactly, which also trims the small
    bulge a closed door leaves. Curved sides, such as hull lining, keep the
    traced shape. A final closing fills door-symbol and cabinet notches.
    """
    import shapely
    from shapely.geometry import Point, box
    x0, y0, x1, y1 = rect
    pad = max(x1 - x0, y1 - y0) * 0.5 + door
    win = box(x0 - pad, y0 - pad, x1 + pad, y1 + pad)
    wx0, wy0, wx1, wy1 = win.bounds
    keep = ~((seg[:, [0, 2]].max(1) < wx0) | (seg[:, [0, 2]].min(1) > wx1) |
             (seg[:, [1, 3]].max(1) < wy0) | (seg[:, [1, 3]].min(1) > wy1))
    rows = seg[keep]
    rows = rows[(rows[:, 0] != rows[:, 2]) | (rows[:, 1] != rows[:, 3])]
    if not len(rows):
        return None
    r = door / 2
    # Buffer segments one by one and union them: GEOS buffers one large
    # MultiLineString of overlapping segments very slowly (minutes on a GA).
    walls = shapely.union_all(shapely.buffer(shapely.linestrings(rows.reshape(-1, 2, 2)), r, quad_segs=8))
    free = win.difference(walls)
    parts = [g for g in getattr(free, "geoms", [free]) if not g.is_empty]
    seed = Point(seed)
    comp = next((g for g in parts if g.covers(seed)), None)
    if comp is None:  # seed within half a door of a wall
        inner = box(*rect)
        comp = max(parts, key=lambda g: g.intersection(inner).area, default=None)
        if comp is None or comp.intersection(inner).is_empty:
            return None
    room = comp.buffer(r, join_style="mitre", mitre_limit=10.0)
    # Closing: door symbols drawn as a leaf plus a diagonal (often a block of
    # straight lines on the wall layer) cut a triangle out of the room; so do
    # small cabinets drawn against a wall. Filling notches up to half a door
    # deep restores them, and mitred joins keep real right-angle corners exact.
    room = room.buffer(r, join_style="mitre", mitre_limit=10.0).buffer(-r, join_style="mitre", mitre_limit=10.0)
    cx0 = x0 if support["-x"] >= 0.5 else wx0
    cx1 = x1 if support["+x"] >= 0.5 else wx1
    cy0 = y0 if support["-y"] >= 0.5 else wy0
    cy1 = y1 if support["+y"] >= 0.5 else wy1
    room = room.intersection(box(cx0, cy0, cx1, cy1))
    pieces = [g for g in getattr(room, "geoms", [room]) if g.geom_type == "Polygon" and g.area > 0]
    if not pieces:
        return None
    room = next((g for g in pieces if g.covers(seed)), max(pieces, key=lambda g: g.area))
    room = room.simplify(door * 0.01, preserve_topology=True)
    # An opening wider than a door lets the region run to the search window:
    # that is not a room, so fall back to the rectangle.
    if (room.bounds[0] <= wx0 + 1e-9 or room.bounds[1] <= wy0 + 1e-9 or room.bounds[2] >= wx1 - 1e-9
            or room.bounds[3] >= wy1 - 1e-9 or room.area > 2.5 * (x1 - x0) * (y1 - y0)):
        return None
    return room


DOOR_SYMBOLS = ("ARC", "CIRCLE", "ELLIPSE")


def propose_room(review, seed, *, meters_per_unit, layers=None, door_m=1.0, max_span_m=30.0, rays=9,
                 ignore_symbols=True):
    """Room outline around a native-coordinate click, for the designer to accept or edit.

    Rays cast in four directions give the wall rectangle: each side sits at
    the median first hit of parallel rays, so a door opening does not move
    it, and its support is the share of rays that agree. The outline then
    follows the walls (see ``_enclosed``): exact on straight walls, traced
    on curved ones. ``layers`` limits the walls considered; furniture and
    text layers otherwise stop rays at beds and tables. Door symbols are
    usually drawn on the wall layer: a leaf plus an arc or a diagonal, which
    would cut a quarter circle or triangle out of the room. With
    ``ignore_symbols`` (default) arcs, circles and ellipses are skipped, and
    so are block inserts no larger than 1.5 door widths; curved walls drawn
    as polylines or splines, and walls drawn as plain entities, are kept.
    Returns ``None`` when a side has no wall within ``max_span_m``.
    """
    from statistics import median
    from shapely.geometry import Point
    sx, sy = _point(seed, "seed")
    k = _number(meters_per_unit, "meters_per_unit", 1e-9, 1000.0)
    if layers is not None and (not isinstance(layers, list) or not all(isinstance(v, str) for v in layers)):
        raise ValueError("layers must be a list of layer names or null")
    door = _number(door_m, "door_m", 0.1, 5.0) / k
    span = _number(max_span_m, "max_span_m", 0.5, 500.0) / k
    if type(rays) is not int or not 3 <= rays <= 31:
        raise ValueError("rays must be 3..31")
    if type(ignore_symbols) is not bool:
        raise ValueError("ignore_symbols must be true or false")
    window = (sx - span, sy - span, sx + span, sy + span)
    seg, owner = _segments(review["lines"], None if layers is None else set(layers), window,
                           DOOR_SYMBOLS if ignore_symbols else (),
                           _small_blocks(review["lines"], window, 1.5 * door) if ignore_symbols else frozenset())
    if not len(seg):
        return None
    # Pass 1: central rays give a first box; passes 2-3 spread rays across it.
    box = {}
    for d in ("+x", "-x", "+y", "-y"):
        h, _ = _first_hits(seg, (sx, sy), d, [0.0])
        if h[0] == float("inf") or h[0] > span:
            return None
        box[d] = h[0]
    support, used = {}, set()
    for rnd in range(2):
        new = {}
        for d in ("+x", "-x", "+y", "-y"):
            lo, hi = (-box["-y"], box["+y"]) if d in ("+x", "-x") else (-box["-x"], box["+x"])
            offs = [lo + (hi - lo) * (i + 1) / (rays + 1) for i in range(rays)]
            hits, owners = _first_hits(seg, (sx, sy), d, offs)
            finite = [h for h in hits if h <= span]
            if len(finite) * 2 <= rays:
                return None
            m = median(finite)
            tol = max(1e-9, 0.02 * (hi - lo))
            agree = [i for i, h in enumerate(hits) if abs(h - m) <= tol]
            new[d] = m
            support[d] = len(agree) / rays
            if rnd == 1:
                used.update(owner[owners[i]] for i in agree if owners[i] is not None)
        box = new
    rect = [sx - box["-x"], sy - box["-y"], sx + box["+x"], sy + box["+y"]]
    shape = _enclosed(seg, (sx, sy), rect, support, door)
    if shape is None:
        x0, y0, x1, y1 = rect
        ring, method = [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]], "wall_rectangle"
        area = (x1 - x0) * (y1 - y0)
        inside = lambda x, y: x0 <= x <= x1 and y0 <= y <= y1
    else:
        ring, method, area = [list(p) for p in shape.exterior.coords], "enclosed_region", shape.area
        inside = lambda x, y: shape.covers(Point(x, y))
    printed = [{"handle": t["handle"], "text": t["text"][:40], "area_m2": t["area_m2"]}
               for t in review.get("labels", ()) if t.get("area_m2") is not None and inside(*t["xy"])]
    return {"polygon": ring, "rect": rect, "method": method, "area_m2": area * k * k,
            "support": {"right": support["+x"], "left": support["-x"], "top": support["+y"], "bottom": support["-y"]},
            "min_support": min(support.values()), "line_ids": sorted(used), "printed_area_labels": printed,
            "status": "PROPOSAL_REVIEW_REQUIRED"}


# --------------------------------------------------------------------------- project build

def _shell(g):
    """Polygon to the engine's explicit closed-ring form.

    Coordinates are not rounded. Grid lines are the products ``n * delta``
    that the engine itself computes for its cells; for a grid such as 0.15 m
    those are not short decimals, and rounding them would move a corridor
    edge off its cell boundary by a few 1e-16 m, enough for the engine to
    drop the cell.
    """
    def ring(coords):
        pts = [[x + 0.0, y + 0.0] for x, y in coords]
        return pts
    return {"shell": ring(g.exterior.coords), "holes": [ring(r.coords) for r in g.interiors]}


def _parts(g):
    if g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [p for p in getattr(g, "geoms", ()) if p.geom_type == "Polygon" and p.area > 0]


def _snap_rect(rect, delta, boundary):
    """Snap a metric rectangle outward to whole grid cells, then shrink until inside the deck.

    Outward, not to the nearest line: a corridor traced to its wall faces
    then absorbs the walls on both sides plus at most one cell. Snapping to
    the nearest line can leave a row of cells between the corridor and the
    rooms beyond its walls that is partly wall, therefore blocked, and rooms
    could no longer open onto the corridor.
    """
    from math import ceil, floor
    from shapely.geometry import box
    # Integer cell indices; coordinates are always the engine's own n * delta.
    x0, y0, x1, y1 = (v / delta for v in rect)
    n = [floor(x0 + 1e-6), floor(y0 + 1e-6), ceil(x1 - 1e-6), ceil(y1 - 1e-6)]
    for _ in range(64):
        if n[2] <= n[0] or n[3] <= n[1]:
            return None
        x0, y0, x1, y1 = (i * delta for i in n)
        g = box(x0, y0, x1, y1)
        if boundary.covers(g):
            return x0, y0, x1, y1
        # Shrink the side that sticks out most.
        bx0, by0, bx1, by1 = g.difference(boundary).bounds
        cand = []
        if bx0 <= x0 + 1e-9: cand.append((by1 - by0, 0, 1))
        if bx1 >= x1 - 1e-9: cand.append((by1 - by0, 2, -1))
        if by0 <= y0 + 1e-9: cand.append((bx1 - bx0, 1, 1))
        if by1 >= y1 - 1e-9: cand.append((bx1 - bx0, 3, -1))
        _, side, step = max(cand) if cand else (0, 2, -1)
        n[side] += step
    return None


def _slanted(g):
    """Length of an area's outline that is neither horizontal nor vertical."""
    total = 0.0
    for ring in [r for q in _parts(g) for r in (q.exterior, *q.interiors)]:
        pts = list(ring.coords)
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if abs(x1 - x0) > 1e-9 and abs(y1 - y0) > 1e-9:
                total += hypot(x1 - x0, y1 - y0)
    return total


def _shapes(cells, smin, wmax, hmax, slack, aspect, target, fill=1.0, cut_places=0):
    """Allowed grid rectangles for one room.

    Whole rectangles hold at most ``cells * (1 + slack)``; the smallest come
    first, closest to the as-built proportions. A room that follows a curved
    or slanted deck outline may use a larger rectangle, by up to 1 / fill,
    because the outline cuts it. ``cut_places`` of the places go to such
    rectangles, spread evenly over their area range, so a room can reach the
    hull however much the curve takes away.
    """
    whole_top = max(cells, ceil(cells * (1 + slack) - 1e-9))
    top = max(whole_top, floor(cells * (1 + slack) / fill + 1e-9)) if cut_places else whole_top
    tw, th = target
    whole, cut = [], []
    for w in range(smin, wmax + 1):
        for h in range(smin, hmax + 1):
            a = w * h
            if a < cells or a > top or max(w, h) > aspect * min(w, h) + 1e-9:
                continue
            row = (a, abs(w / h - tw / th) if th else 0.0, (w, h))
            (whole if a <= whole_top else cut).append(row)
    whole.sort()
    picked, rest = [], []
    lo, span = whole_top + 1, max(1, top - whole_top)
    for i in range(cut_places if cut else 0):
        group = sorted((r for r in cut if lo + span * i / cut_places <= r[0] < lo + span * (i + 1) / cut_places),
                       key=lambda r: (r[1], r[0]))
        picked += group[:1]
        rest += group[1:]
    n_whole = min(len(whole), MAX_SHAPES - len(picked))
    out = whole[:n_whole] + picked
    out += sorted(rest, key=lambda r: (r[1], r[0]))[:MAX_SHAPES - len(out)]
    return [s for _, _, s in sorted(out)]


def build_project(takeoff, review=None):
    """Convert a takeoff into a concept-project-v3 plus an approximation report.

    ``review`` (the server's GAP review snapshot) is optional. When given,
    its drawing hash must match, and the report counts how many traced
    vertices sit on source linework vertices.
    """
    from shapely import difference, intersection, union_all
    from shapely.geometry import box, Point
    from .concept_project import HULL_VERSION, compile_project

    t = validate(takeoff)
    if review is not None and review.get("sha256") != t["sha256"]:
        raise ValueError("takeoff belongs to a different drawing than the current review")
    st = t["settings"]
    k, delta, gap = t["k"], st["delta_m"], st["wall_gap_m"]
    warnings = []

    # Working region: everything traced plus one grid cell, clipped to the
    # outline. Space outside the envelope is excluded anyway, so a wider
    # region would only cost grid cells.
    traced = [r["g"] for r in t["rooms"]] + [c["g"] for c in t["corridors"]]
    margin = delta / k
    rx0, ry0, rx1, ry1 = union_all(traced + [a["p"] for a in t["access"]]).bounds
    region_n = intersection(t["outline"], box(rx0 - margin, ry0 - margin, rx1 + margin, ry1 + margin))
    if region_n.is_empty or region_n.geom_type != "Polygon":
        raise ValueError("traced spaces must lie inside one connected part of the deck outline")
    ox, oy = region_n.bounds[0], region_n.bounds[1]

    from shapely.affinity import affine_transform
    def metric(g):
        return affine_transform(g, [k, 0, 0, k, -ox * k, -oy * k]).normalize()

    boundary = metric(region_n)
    for r in t["rooms"]:
        r["m"] = metric(r["g"])
        out = r["m"].difference(boundary).area
        if out > OVERLAP_M2:
            raise ValueError(f"room {r['id']!r} extends {out:.2f} m2 outside the deck outline")
    for f in t["fixed"]:
        f["m"] = intersection(metric(f["g"]), boundary)
    for c in t["corridors"]:
        c["m"] = metric(c["g"])

    # Traced spaces may share walls, never overlap.
    spaces = [(f"room {r['id']!r}", r["m"]) for r in t["rooms"]] + \
             [(f"fixed space {f['id']!r}", f["m"]) for f in t["fixed"]] + \
             [(f"corridor {c['id']!r}", c["m"]) for c in t["corridors"]]
    from shapely.strtree import STRtree
    tree = STRtree([g for _, g in spaces])
    for i, (name, g) in enumerate(spaces):
        for j in tree.query(g):
            j = int(j)
            if j <= i or (name.startswith("fixed") and spaces[j][0].startswith("fixed")):
                continue
            a = g.intersection(spaces[j][1]).area
            if a > OVERLAP_M2:
                raise ValueError(f"{name} overlaps {spaces[j][0]} by {a:.2f} m2")

    # Corridors: snap to the grid, keep inside the deck, check declared width.
    snapped = []
    for c in t["corridors"]:
        r = _snap_rect(c["m"].bounds, delta, boundary)
        if r is None:
            raise ValueError(f"corridor {c['id']!r} vanishes when snapped to the {delta} m grid")
        snapped.append([round(v / delta) for v in r])
    # Outward snapping makes rectangles that touched overlap by a cell row.
    # The engine needs full-width joints, so trim the smaller one back until
    # they abut; real crossings (overlap at least the declared width) stay.
    wmin = ceil(st["corridor_min_width_m"] / delta - 1e-9)
    order = sorted(range(len(snapped)), key=lambda i: (-(snapped[i][2] - snapped[i][0]) * (snapped[i][3] - snapped[i][1]), i))
    for pos, i in enumerate(order):
        A = snapped[i]
        for j in order[pos + 1:]:
            B = snapped[j]
            w, h = min(A[2], B[2]) - max(A[0], B[0]), min(A[3], B[3]) - max(A[1], B[1])
            if w <= 0 or h <= 0 or min(w, h) >= wmin:
                continue
            if h < w:
                if B[3] > A[3]: B[1] = A[3]
                elif B[1] < A[1]: B[3] = A[1]
            else:
                if B[2] > A[2]: B[0] = A[2]
                elif B[0] < A[0]: B[2] = A[0]
    corridor_rows, segments = [], []
    for c, n in zip(t["corridors"], snapped):
        x0, y0, x1, y1 = (v * delta for v in n)
        width = min(x1 - x0, y1 - y0)
        if width + 1e-9 < st["corridor_min_width_m"]:
            raise ValueError(f"corridor {c['id']!r} is {max(width, 0):.2f} m wide on the {delta} m grid; "
                             f"declared minimum is {st['corridor_min_width_m']} m (use a finer grid or "
                             f"check the trace)")
        shift = max(abs(a - b) for a, b in zip((x0, y0, x1, y1), c["m"].bounds))
        corridor_rows.append({"id": c["id"], "traced_m": [round(v, 4) for v in c["m"].bounds],
                              "snapped_m": [round(v, 9) for v in (x0, y0, x1, y1)], "max_shift_m": round(shift, 4)})
        segments.append(box(x0, y0, x1, y1))
    circulation = union_all(segments)
    if circulation.geom_type != "Polygon":
        raise ValueError("corridor rectangles must connect into one corridor network")

    # Design envelope: traced rooms plus the wall strips between traced spaces.
    rooms_union = union_all([r["m"] for r in t["rooms"]])
    closed = union_all([rooms_union, *(c["m"] for c in t["corridors"])])
    if gap > 0:
        closed = closed.buffer(gap / 2, join_style="mitre").buffer(-gap / 2, join_style="mitre")
    fixed_union = union_all([f["m"] for f in t["fixed"]]) if t["fixed"] else None
    envelope = difference(intersection(closed, boundary), circulation)
    if fixed_union is not None:
        envelope = difference(envelope, fixed_union)
    # Everything else in the working region is reserved: fixed spaces, the
    # hull lining and the rest of the ship. Rooms follow the deck (they are
    # clipped by the outline and by reserved space), so they keep the traced
    # envelope's curved and slanted edges.
    reserved = difference(difference(boundary, circulation), envelope)
    exclusions = [_shell(p) for p in _parts(reserved)]
    absorbed = max(0.0, envelope.area - rooms_union.area)

    # Access points: centre of the corridor cell that contains each point.
    access, access_rows = [], []
    for a in t["access"]:
        x, y = (a["p"].x - ox) * k, (a["p"].y - oy) * k
        cx, cy = (floor(x / delta) + 0.5) * delta, (floor(y / delta) + 0.5) * delta
        if not circulation.covers(box(cx - delta / 2, cy - delta / 2, cx + delta / 2, cy + delta / 2)):
            best = None
            for seg in segments:
                bx0, by0, bx1, by1 = seg.bounds
                px = min(max(x, bx0 + delta / 2), bx1 - delta / 2)
                py = min(max(y, by0 + delta / 2), by1 - delta / 2)
                px, py = (floor(px / delta) + 0.5) * delta, (floor(py / delta) + 0.5) * delta
                d = hypot(px - x, py - y)
                if best is None or d < best[0]:
                    best = (d, px, py)
            if best is None or best[0] > 1.0:
                raise ValueError(f"access point {a['id']!r} is not on a traced corridor")
            _, cx, cy = best
        shift = hypot(cx - x, cy - y)
        access.append([cx, cy])
        access_rows.append({"id": a["id"], "name": a["name"], "xy_m": access[-1], "shift_m": round(shift, 4)})

    # Program: one solver room per top-level traced room (en-suite parts merged).
    groups = {r["id"]: [r] for r in t["rooms"] if r["part_of"] is None}
    for r in t["rooms"]:
        if r["part_of"] is not None:
            groups[r["part_of"]].append(r)
    if len(groups) > MAX_ROOMS:
        raise ValueError(f"{len(groups)} rooms exceed the solver's {MAX_ROOMS}; trace one zone at a time")
    bx0, by0, bx1, by1 = boundary.bounds
    cells = ceil((bx1 - bx0) / delta - 1e-9) * ceil((by1 - by0) / delta - 1e-9)
    if cells > MAX_CELLS:
        fits = [g for g in sorted(GRIDS) if g > delta and
                ceil((bx1 - bx0) / g - 1e-9) * ceil((by1 - by0) / g - 1e-9) <= MAX_CELLS]
        hint = f"use the {fits[0]:g} m grid" if fits else "trace a smaller zone"
        raise ValueError(f"the traced zone needs {cells} grid cells at {delta:g} m; the solver takes "
                         f"{MAX_CELLS}: {hint}, or trace a smaller zone")
    ex0, ey0, ex1, ey1 = envelope.bounds
    wmax, hmax = int(round((ex1 - ex0) / delta)), int(round((ey1 - ey0) / delta))
    smin = max(1, ceil(st["min_side_m"] / delta - 1e-9))
    fill = st["min_fill"]
    # Larger rectangles that the deck cuts only help along curved or slanted
    # edges of the envelope; a rectilinear one keeps every place for whole ones.
    cut_places = CUT_SHAPES if fill < 1 and _slanted(envelope) > 1e-6 else 0
    rooms, rules, room_rows, shapes_by_id = [], {}, [], {}
    for rid, members in groups.items():
        g = union_all([m["m"] for m in members])
        if g.geom_type != "Polygon" and gap > 0:
            g = g.buffer(gap / 2, join_style="mitre").buffer(-gap / 2, join_style="mitre")
        area = sum(m["m"].area for m in members)
        program = round(area * (1 - st["area_tolerance"]), 4)
        cells = max(1, ceil(program / delta ** 2))  # the engine's own rounding
        mrr = g.minimum_rotated_rectangle
        xs = sorted(hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(mrr.exterior.coords, mrr.exterior.coords[1:]))
        target = (max(xs[-1], 1e-9), max(xs[0], 1e-9))
        shapes = _shapes(cells, smin, wmax, hmax, st["area_slack"], st["max_aspect"], target, fill, cut_places)
        if not shapes:
            raise ValueError(f"room {rid!r} ({program:.2f} m2) has no rectangle with sides >= "
                             f"{st['min_side_m']} m, aspect <= {st['max_aspect']} and area slack "
                             f"{st['area_slack']:.0%} that fits the envelope")
        printed = [m["printed"] for m in members if m["printed"] is not None]
        # The maximum keeps a room within the slack of its program whether or
        # not the hull cuts its rectangle. It is at least the smallest whole
        # rectangle, which the engine's cell rounding may already exceed.
        top = round(max(program * (1 + st["area_slack"]), min(w * h for w, h in shapes) * delta ** 2), 4)
        rooms.append({"id": rid, "min_area_m2": program, "max_area_m2": top,
                      "shapes_m": [[w * delta, h * delta] for w, h in shapes]})
        rules[rid] = {"zone": None, "min_side_m": smin * delta, "min_contact_m": st["min_door_m"],
                      "max_corridor_path_m": st["max_corridor_path_m"], "min_fill": fill}
        bx = g.bounds
        built_fill = area / max((bx[2] - bx[0]) * (bx[3] - bx[1]), 1e-12)
        if built_fill < fill - 1e-9:
            warnings.append(f"room {rid!r} as built fills {built_fill:.0%} of its bounding rectangle; "
                            f"with min_fill {fill:.0%} it must be more rectangular than built")
        shapes_by_id[rid] = g
        room_rows.append({
            "id": rid, "name": members[0]["name"], "merged": [m["id"] for m in members[1:]],
            "traced_area_m2": round(area, 3),
            "printed_area_m2": round(sum(printed), 3) if len(printed) == len(members) else None,
            "program_min_area_m2": program, "program_max_area_m2": top, "allowed_shapes": len(shapes),
            "as_built_fill": round(built_fill, 4),
            "as_built_m": _shell(g if g.geom_type == "Polygon" else g.convex_hull),
            "as_built_centroid_m": [round(g.centroid.x, 4), round(g.centroid.y, 4)],
        })

    # Relations: as-built neighbours (shared wall within the declared gap).
    ids = sorted(groups)
    relations = []
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            ga, gb = shapes_by_id[a], shapes_by_id[b]
            if ga.distance(gb) > gap + 1e-6:
                continue
            shared = ga.buffer(gap + 1e-6, join_style="mitre").intersection(gb.boundary).length
            if shared >= 0.5:
                relations.append([a, b, 1])

    slug = re.sub(r"[^a-z0-9]+", "-", t["deck"].lower()).strip("-") or "deck"
    project = {
        "version": HULL_VERSION,
        "design": {
            "id": f"takeoff-{t['sha256'][:8]}-{slug}"[:60], "source_kind": "declared_concept_design",
            "units": "m", "delta_m": delta, "boundary": _shell(boundary),
            "circulation": _shell(circulation), "exclusions": exclusions,
            "access_points_m": access, "rooms": rooms, "relations": relations,
            "required": [], "forbidden": [],
        },
        "requirements": {"rule_version": HULL_RULE_VERSION, "basis": "declared_project_requirements",
                         "corridor_min_width_m": st["corridor_min_width_m"], "zones": {}, "rooms": rules},
        "corridor_segments": [_shell(g) for g in segments],
    }
    try:
        c = compile_project(project)
    except ValueError as e:
        if "exceed grid capacity" in str(e):
            # Explain it in the designer's terms: rooms cannot use grid cells
            # the corridor cuts, or cut cells split in several pieces.
            from .metric_bridge import compile_design
            _, mapping = compile_design(project["design"], expanded=True, hull=True)
            usable = mapping["available_grid_area_m2"]
            traced = sum(r["traced_area_m2"] for r in room_rows)
            need = max(0.0, 1 - usable / traced) if traced else 0.0
            raise ValueError(
                f"the traced rooms ({traced:.1f} m2) do not fit the {usable:.1f} m2 of the envelope "
                f"({envelope.area:.1f} m2) that rooms can use on this grid. "
                f"Set area_tolerance to at least {ceil(need * 100 + 0.5) / 100:.2f}, use a finer grid, or "
                f"trace fewer rooms") from None
        raise ValueError(f"derived project rejected by the engine: {e}") from None

    # Scale check against printed areas, where the drawing states them.
    pairs = [(r["traced_area_m2"], r["printed_area_m2"]) for r in room_rows if r["printed_area_m2"]]
    scale_check = None
    if pairs:
        from statistics import median
        ratios = [a / p for a, p in pairs]
        scale_check = {"rooms": len(pairs), "median_traced_to_printed": round(median(ratios), 4),
                       "max_relative_difference": round(max(abs(q - 1) for q in ratios), 4)}
        if abs(median(ratios) - 1) > 0.05:
            warnings.append("traced areas differ from printed areas by more than 5% (median); check the scale")
    elif "printed" not in t["scale_basis"].lower():
        warnings.append("no printed room areas to cross-check the declared scale")

    vertex_check = None
    if review is not None and "raster" not in review:  # a scan has no source vertices
        import numpy as np
        pts = np.array([p for line in review["lines"] for p in line["xy"]], dtype=float)
        traced_pts = [p for r in t["rooms"] for p in r["g"].exterior.coords[:-1]] + \
                     [p for f in t["fixed"] for p in f["g"].exterior.coords[:-1]]
        tol = 0.005 / k
        on = 0
        if len(pts):
            from shapely import points as mkpoints
            src = STRtree(mkpoints(pts))
            for p in traced_pts:
                on += bool(len(src.query(Point(p).buffer(tol), predicate="intersects")))
        vertex_check = {"traced_vertices": len(traced_pts), "on_source_vertices": on,
                        "tolerance_m": 0.005}

    m = c.mapping
    program_area = sum(r["min_area_m2"] for r in rooms)
    occupancy = program_area / m["available_grid_area_m2"] if m["available_grid_area_m2"] else float("inf")
    if occupancy > 0.92:
        warnings.append(f"program fills {occupancy:.0%} of the usable grid area; expect few or no feasible layouts "
                        "(raise area_tolerance or use a finer grid)")
    if m["discarded_usable_area_m2"] > 0.1 * max(envelope.area, 1e-9):
        warnings.append("more than 10% of the envelope is lost to the grid; a finer grid keeps more of it")
    report = {
        "schema": REPORT_SCHEMA, "source_sha256": t["sha256"], "deck": t["deck"],
        "scale": {"meters_per_unit": k, "basis": t["scale_basis"], "printed_area_check": scale_check},
        "origin_native": [ox, oy],
        "grid": {"delta_m": delta, "width": c.scenario.width, "height": c.scenario.height,
                 "cells": c.scenario.width * c.scenario.height},
        "areas_m2": {"traced_rooms": round(rooms_union.area, 3), "envelope": round(envelope.area, 3),
                     "wall_strips_absorbed": round(absorbed, 3),
                     "usable_grid": round(m["available_grid_area_m2"], 3),
                     "lost_to_grid": round(m["discarded_usable_area_m2"], 3),
                     "program_minimum": round(program_area, 3)},
        "program_fill_ratio": round(occupancy, 4),
        "room_geometry": {"kind": "hull_clipped", "min_fill": fill, "cut_cells": m["hull_cut_cells"]},
        "corridors": corridor_rows, "access": access_rows, "rooms": room_rows,
        "relations_from_as_built": len(relations), "source_vertex_check": vertex_check,
        "warnings": warnings, "settings": st,
        "engineering_approved": False,
        "scope": ("Re-planning study of the traced rooms inside the traced envelope. Geometry is the "
                  "designer's tracing of one reviewed drawing; walls, doors, fire, escape, stability "
                  "and class rules are not evaluated."),
    }
    return {"project": project, "report": report}
