"""Strict integer-grid scenario contract; no external dependencies."""
from dataclasses import dataclass
from math import fsum, isfinite

Cell = tuple[int, int]
Pair = tuple[str, str]


def keys(data, required, optional=()):
    if not isinstance(data, dict):
        raise ValueError("expected object")
    missing = set(required) - data.keys()
    extra = data.keys() - set(required) - set(optional)
    if missing or extra:
        raise ValueError(f"missing={sorted(missing)}, unsupported={sorted(extra)}")


def integer(x, name, minimum=0):
    if type(x) is not int or x < minimum:
        raise ValueError(f"{name} must be integer >= {minimum}")
    return x


def pair(value, name, minimum=0):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError(f"{name} must be a pair")
    return tuple(integer(x, name, minimum) for x in value)


def neighbors(cell):
    x, y = cell
    return ((x-1,y), (x+1,y), (x,y-1), (x,y+1))


@dataclass(frozen=True)
class Room:
    id: str
    min_area_cells: int
    shapes: tuple[Cell, ...]


HULL_EPS = 1e-9


@dataclass(frozen=True)
class Hull:
    """Rooms that follow the deck: each room is its grid rectangle intersected
    with the free deck (the deck outline without fixed spaces).

    Only cells the free deck's edge cuts need data; every other free cell is
    whole.

    * ``share``: ((cell, s), ...) for each such cell, where s in [0, 1) is the
      share of the cell that is free deck (0 = none; a room's rectangle may
      overhang it).
    * ``edge``: (((a, b), s), ...) for each pair of 4-neighbouring cells, at
      least one of them cut, with a < b: the length the two cells' free parts
      share, as a share of the cell side. Rooms touch only through edges
      with s > 0, and a door needs a whole edge (s = 1).
    * ``area_m2``: ((room_id, minimum, maximum), ...), each room's area range
      in m2. A room's area is the sum of its cell shares times the cell area.
    * ``islands``: ((x0, y0, x1, y1), ...), inclusive cell ranges spanning
      each fixed space or hole in the deck. A rectangle spanning one would
      surround it, so it is not a room.

    Cells whose free part is not one piece are reserved by the compiler, so a
    room is connected exactly when its cut cells are connected through edges
    with s > 0.
    """
    share: tuple
    edge: tuple
    area_m2: tuple
    islands: tuple = ()

    def __post_init__(self):
        object.__setattr__(self, "_share", dict(self.share))
        object.__setattr__(self, "_edge", dict(self.edge))
        object.__setattr__(self, "_limits", {r: (lo, hi) for r, lo, hi in self.area_m2})

    def cell(self, c):
        return self._share.get(c, 1.0)

    def side(self, a, b):
        """Shared length of neighbouring cells a and b, as a share of the side."""
        return self._edge.get((a, b) if a < b else (b, a), 1.0)

    def limits(self, room_id):
        """(minimum, maximum) area in m2."""
        return self._limits[room_id]

    def area(self, cells):
        """Exactly rounded, so the result does not depend on iteration order."""
        return fsum(self._share.get(c, 1.0) for c in cells)

    def connected(self, cells):
        """Deck parts of ``cells`` form one piece (cells wholly outside ignored)."""
        inside = [c for c in cells if self._share.get(c, 1.0) > HULL_EPS]
        if not inside:
            return False
        todo, seen = [inside[0]], {inside[0]}
        members = set(inside)
        while todo:
            c = todo.pop()
            for n in neighbors(c):
                if n in members and n not in seen and self.side(c, n) > HULL_EPS:
                    seen.add(n)
                    todo.append(n)
        return len(seen) == len(members)

    def surrounds(self, x, y, w, h):
        """The rectangle spans a fixed space or hole."""
        return any(x <= a and c < x + w and y <= b and d < y + h for a, b, c, d in self.islands)

    def touch(self, a, b):
        return any(n in b and self.side(c, n) > HULL_EPS for c in a for n in neighbors(c))


@dataclass(frozen=True)
class Scenario:
    id: str
    width: int
    height: int
    delta_m: float
    corridor: frozenset[Cell]
    blocked: frozenset[Cell]
    exits: frozenset[Cell]
    rooms: tuple[Room, ...]
    relations: tuple[tuple[str,str,int], ...]
    required: frozenset[Pair]
    forbidden: frozenset[Pair]
    hull: Hull | None = None


@dataclass(frozen=True, order=True)
class Placement:
    room_id: str
    x: int
    y: int
    w: int
    h: int
    access: Cell

    def cells(self):
        return frozenset((x,y) for x in range(self.x,self.x+self.w)
                         for y in range(self.y,self.y+self.h))


_GRAPHS = {}


def _corridor_graph(corridor):
    """Cells, index and 4-neighbour adjacency of a corridor; a few are cached."""
    g = _GRAPHS.get(corridor)
    if g is None:
        cells = list(corridor)
        index = {c: i for i, c in enumerate(cells)}
        adj = [[index[n] for n in neighbors(c) if n in index] for c in cells]
        g = (cells, index, adj)
        if len(_GRAPHS) >= 8:
            _GRAPHS.pop(next(iter(_GRAPHS)))
        _GRAPHS[corridor] = g
    return g


def distances(corridor, source):
    """Unweighted 4-neighbor path distances; no diagonal shortcuts.

    Breadth-first from ``source``; the result (values and insertion order)
    is that of a plain BFS over ``neighbors``. A source outside the corridor
    reaches only corridor cells next to it, as before.
    """
    if not isinstance(corridor, frozenset) or source not in corridor:
        from collections import deque
        dist = {source: 0}
        queue = deque([source])
        while queue:
            c = queue.popleft()
            for n in neighbors(c):
                if n in corridor and n not in dist:
                    dist[n] = dist[c]+1
                    queue.append(n)
        return dist
    cells, index, adj = _corridor_graph(corridor)
    start = index[source]
    depth = [-1]*len(cells)
    depth[start] = 0
    order = [start]
    for i in order:  # the list grows while it is read: a FIFO queue
        d = depth[i]+1
        for j in adj[i]:
            if depth[j] < 0:
                depth[j] = d
                order.append(j)
    return {cells[i]: depth[i] for i in order}


# Engine capacity for declared corridor-network projects (``metric_bridge``,
# expanded), set from measurements (docs/thesis/CAPACITY.md): the largest
# measured deck has 60 rooms on 27,648 cells and peaks below 1.6 GiB.
MAX_CELLS=28000
MAX_ROOMS=64


def parse_scenario(d,*,max_cells=2500,max_rooms=20):
    if type(max_cells) is not int or not 1<=max_cells<=MAX_CELLS or type(max_rooms) is not int or not 1<=max_rooms<=MAX_ROOMS:
        raise ValueError('invalid engine capacity')
    keys(d, ("id","width","height","delta_m","corridor","blocked","exits","rooms",
             "relations","required","forbidden"))
    if not isinstance(d["id"], str) or not d["id"].strip():
        raise ValueError("invalid scenario id")
    w,h = integer(d["width"],"width",1), integer(d["height"],"height",1)
    if w*h > max_cells:
        raise ValueError(f"engine supports <={max_cells} cells")
    delta = d["delta_m"]
    if type(delta) not in (int,float) or not isfinite(delta) or delta <= 0:
        raise ValueError("delta_m must be finite and positive")
    def cellset(name):
        raw = d[name]
        if not isinstance(raw,list):
            raise ValueError(f"{name} must be a list")
        cells = [pair(x,name) for x in raw]
        if len(cells)!=len(set(cells)) or any(x>=w or y>=h for x,y in cells):
            raise ValueError(f"{name}: duplicate or out-of-bounds cell")
        return frozenset(cells)
    corridor, blocked, exits = (cellset(k) for k in ("corridor","blocked","exits"))
    if not corridor or not exits or not exits <= corridor or corridor & blocked:
        raise ValueError("invalid corridor, exits or blocked cells")
    if len(distances(corridor,min(exits))) != len(corridor):
        raise ValueError("corridor must be connected")
    if not isinstance(d["rooms"], list) or not 1 <= len(d["rooms"]) <= max_rooms:
        raise ValueError(f"engine supports 1..{max_rooms} rooms")
    rooms = []
    for r in d["rooms"]:
        keys(r, ("id","min_area_cells","shapes"))
        rid = r["id"]
        if not isinstance(rid,str) or not rid.strip():
            raise ValueError("invalid room id")
        area = integer(r["min_area_cells"],"min_area_cells",1)
        if not isinstance(r["shapes"], list) or not 1 <= len(r["shapes"]) <= 16:
            raise ValueError("expected 1..16 allowed shapes")
        shapes = tuple(sorted(set(pair(s,"shape",1) for s in r["shapes"])))
        if any(a*b < area for a,b in shapes):
            raise ValueError(f"{rid}: shape below minimum area")
        rooms.append(Room(rid,area,shapes))
    ids = {r.id for r in rooms}
    if len(ids)!=len(rooms):
        raise ValueError("duplicate room id")
    def edge(a,b):
        if not isinstance(a,str) or not isinstance(b,str) or a not in ids or b not in ids or a==b:
            raise ValueError("invalid relation endpoints")
        return tuple(sorted((a,b)))
    def edges(name):
        result = []
        if not isinstance(d[name],list):
            raise ValueError(f"{name} must be list")
        for v in d[name]:
            if not isinstance(v,list) or len(v)!=2:
                raise ValueError("invalid adjacency pair")
            result.append(edge(*v))
        if len(set(result))!=len(result):
            raise ValueError("duplicate adjacency")
        return frozenset(result)
    required,forbidden = edges("required"),edges("forbidden")
    if required & forbidden:
        raise ValueError("contradictory adjacency")
    relations=[]
    if not isinstance(d["relations"],list):
        raise ValueError("relations must be list")
    for row in d["relations"]:
        if not isinstance(row,list) or len(row)!=3:
            raise ValueError("invalid weighted relation")
        a,b = edge(row[0],row[1])
        relations.append((a,b,integer(row[2],"weight")))
    if len({(a,b) for a,b,_ in relations}) != len(relations):
        raise ValueError("duplicate weighted relation")
    return Scenario(d["id"],w,h,float(delta),corridor,blocked,exits,
                    tuple(sorted(rooms,key=lambda r:r.id)),tuple(sorted(relations)),
                    required,forbidden)
