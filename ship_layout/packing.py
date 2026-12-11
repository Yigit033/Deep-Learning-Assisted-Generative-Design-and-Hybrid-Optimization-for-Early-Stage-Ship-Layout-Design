"""Exact feasibility phase: CP-SAT over room rectangles, then access-door assignment.

Randomised constructive search stalls on tightly packed programmes, for
example rooms that may go in any bay and together nearly fill the deck. That
is bin packing, and a constraint solver is the right tool for it.

The full CP model in ``advanced`` branches on every (rectangle, door) pair and
carries corridor-distance tables for the objective. Doors only matter for the
objective and for the maximum-path filter, so this phase:

1. collapses each room's domain to distinct rectangles that have at least one
   admissible door,
2. solves pure feasibility (no overlap, required and forbidden adjacency) with
   CP-SAT,
3. assigns doors by coordinate descent on the weighted corridor-path objective,
4. repeats with a no-good cut on the rectangle assignment, giving the
   optimisation phases several structurally different starting designs.

Every layout is checked by the independent validator and the full engineering
audit before it is reported. A time-out is never reported as infeasibility.
"""
import os
from dataclasses import dataclass
from time import perf_counter

from .advanced import compatible
from .engineering import EPS
from .search import _domain
from .model import Placement, distances
from .validator import objectives, violations


@dataclass(frozen=True)
class PackResult:
    method: str
    status: str
    elapsed_s: float
    work: dict
    archive: tuple
    first_feasible_s: float | None = None


def _workers():
    return max(1, min(8, (os.cpu_count() or 2) // 2))


def admissible_rectangles(c, deadline):
    """Distinct rectangles per room, each with its admissible doors.

    Returns ``(rects, status)``: ``rects[room_id]`` is a list of
    ``[placement, mask, border, doors]`` (cell bitboards only for rooms in
    required or forbidden pairs, else ``None``), and ``status`` is ``None``,
    ``"TIME_LIMIT"`` or ``"NO_DOMAIN"`` (a room with no admissible rectangle).

    ``accepts`` combines rectangle conditions (minimum side, zone, fill) with
    door conditions (corridor path, and the contiguous corridor contact of the
    wall the door is on, which differs between doors of one rectangle). Door
    conditions are checked for every door; once a door passes them,
    ``accepts`` depends on the rectangle only and is cached per rectangle.
    """
    s = c.scenario
    rects = {}
    d_m = s.delta_m
    # Cell bitboards are only needed for required and forbidden pairs.
    # On large decks they would dominate memory, so other rooms keep None.
    paired = {rid for pair in s.required | s.forbidden for rid in pair}
    for r in s.rooms:
        keep = r.id in paired
        rule = c.spec["rooms"][r.id]
        max_path = rule["max_corridor_path_m"] + EPS
        min_contact = rule["min_contact_m"] - EPS
        by_rect, verdict = {}, {}
        for p, mask, border in _domain(s, r):
            if perf_counter() >= deadline:
                return rects, "TIME_LIMIT"
            if c.nearest[p.access] * d_m > max_path or c.contact(p) < min_contact:
                continue
            key = (p.x, p.y, p.w, p.h)
            ok = verdict.get(key)
            if ok is None:
                ok = verdict[key] = c.accepts(p)
            if not ok:
                continue
            entry = by_rect.get(key)
            if entry is None:
                by_rect[key] = [p, mask, border, [p.access]] if keep else [p, None, None, [p.access]]
            else:
                entry[3].append(p.access)
        if not by_rect:
            return rects, "NO_DOMAIN"
        rects[r.id] = list(by_rect.values())
    return rects, None


def feasibility_model(s, rects, deadline):
    """CP-SAT model: one rectangle per room in ``rects``, no overlap, and the
    required and forbidden pairs among those rooms.

    Returns ``(model, index_vars, status)``; ``status`` is ``None`` or, when
    the model cannot be built, ``"TIME_LIMIT"`` or ``"NO_DOMAIN"`` (a pair
    with no compatible rectangles).
    """
    from ortools.sat.python import cp_model
    model = cp_model.CpModel()
    idx, xi, yi = {}, [], []
    for rid, opts in rects.items():
        v = idx[rid] = model.new_int_var(0, len(opts) - 1, f"k_{rid}")

        def element(values, name):
            e = model.new_int_var(min(values), max(values), f"{name}_{rid}")
            model.add_element(v, values, e)
            return e

        x = element([o[0].x for o in opts], "x")
        y = element([o[0].y for o in opts], "y")
        w = element([o[0].w for o in opts], "w")
        h = element([o[0].h for o in opts], "h")
        xe = element([o[0].x + o[0].w for o in opts], "xe")
        ye = element([o[0].y + o[0].h for o in opts], "ye")
        xi.append(model.new_interval_var(x, w, xe, f"ix_{rid}"))
        yi.append(model.new_interval_var(y, h, ye, f"iy_{rid}"))
    model.add_no_overlap_2d(xi, yi)
    for a, b in sorted(s.required | s.forbidden):
        if a not in rects or b not in rects:
            continue
        allowed = [(i, j) for i, (p, m, bd, _) in enumerate(rects[a])
                   for j, (q, qm, _, _) in enumerate(rects[b]) if compatible(s, p, m, bd, q, qm)]
        if perf_counter() >= deadline:
            return model, idx, "TIME_LIMIT"
        if not allowed:
            return model, idx, "NO_DOMAIN"
        model.add_allowed_assignments([idx[a], idx[b]], allowed)
    return model, idx, None


def related_rooms(s):
    related = {r.id: [] for r in s.rooms}
    for a, b, wgt in s.relations:
        if wgt:
            related[a].append((b, wgt))
            related[b].append((a, wgt))
    return related


def assign_doors(s, rects, related, choice, deadline, dist, work):
    """Coordinate descent on the weighted corridor-path objective, door by door."""
    def distance(u, v):
        if u not in dist:
            dist[u] = distances(s.corridor, u)
        return dist[u][v]
    doors = {rid: rects[rid][k][3][0] for rid, k in choice.items()}
    for _ in range(8):
        work["door_passes"] += 1
        changed = False
        for rid, k in choice.items():
            if perf_counter() >= deadline:
                return doors
            best, best_cost = doors[rid], None
            for d in rects[rid][k][3]:
                cost = sum(wgt * distance(d, doors[o]) for o, wgt in related[rid])
                if best_cost is None or cost < best_cost:
                    best, best_cost = d, cost
            if best != doors[rid]:
                doors[rid], changed = best, True
        if not changed:
            break
    return doors


class Packer:
    """Build the rectangle feasibility model once, then solve it (possibly in a thread).

    Building is Python work and should run where it does not compete for the
    GIL; ``run`` spends almost all its time inside CP-SAT's native solver,
    which releases the GIL, so it can run concurrently with Python search.
    """

    def __init__(self, c, deadline, workers=None):
        from ortools.sat.python import cp_model
        self.c, self.cp_model = c, cp_model
        s = self.s = c.scenario
        t0 = perf_counter()
        self.work = {"rectangles": 0, "solves": 0, "designs": 0, "door_passes": 0,
                     "workers": workers or _workers(), "build_s": 0.0}
        self.status = None  # set when the model cannot be built

        # 1. distinct rectangles, each with its admissible doors
        self.rects, status = admissible_rectangles(c, deadline)
        if status is not None:
            self._stop(status, t0)
            return
        self.work["rectangles"] = sum(len(v) for v in self.rects.values())

        # 2. feasibility model on rectangles only
        self.model, self.idx, status = feasibility_model(s, self.rects, deadline)
        if status is not None:
            self._stop(status, t0)
            return
        self.related = related_rooms(s)
        self._dist = {}
        self.work["build_s"] = perf_counter() - t0

    def _stop(self, status, t0):
        self.status = status
        self.work["build_s"] = perf_counter() - t0

    def run(self, deadline, seed=0, *, max_designs=6, on_incumbent=None, start=None):
        """Solve, assign doors, validate, cut, repeat. Times are relative to ``start``."""
        cp_model, s, c, work = self.cp_model, self.s, self.c, self.work
        start = perf_counter() if start is None else start
        archive, first = {}, None

        def done(status):
            return PackResult("pack", status, perf_counter() - start, work, tuple(sorted(archive.items())), first)

        if self.status is not None:
            return done(self.status)
        while len(archive) < max_designs:
            remaining = deadline - perf_counter()
            if remaining <= 0.05:
                return done("TIME_LIMIT")
            solver = cp_model.CpSolver()
            solver.parameters.max_time_in_seconds = remaining
            solver.parameters.num_search_workers = work["workers"]
            solver.parameters.random_seed = (seed + work["solves"]) % (2**31 - 1)
            status = solver.solve(self.model)
            work["solves"] += 1
            if status == cp_model.INFEASIBLE:
                return done("COMPLETE" if archive else "INFEASIBLE")
            if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                return done("TIME_LIMIT")
            choice = {rid: solver.value(v) for rid, v in self.idx.items()}
            doors = assign_doors(s, self.rects, self.related, choice, deadline, self._dist, work)
            layout = tuple(sorted(Placement(rid, p.x, p.y, p.w, p.h, doors[rid])
                                  for rid, p in ((rid, self.rects[rid][k][0]) for rid, k in choice.items())))
            if violations(s, layout) or not c.validate(layout)["engineering_pass"]:
                raise RuntimeError("packing solution failed independent validation")
            q = objectives(s, layout)
            t = perf_counter()
            if t > deadline:
                return done("TIME_LIMIT")
            if q not in archive:
                archive[q] = layout
                work["designs"] += 1
                if first is None:
                    first = t - start
                if on_incumbent is not None:
                    on_incumbent(t - start, q, layout)
            # no-good: at least one room must take a different rectangle
            bits = []
            for rid, k in choice.items():
                b = self.model.new_bool_var(f"diff_{rid}_{work['solves']}")
                self.model.add(self.idx[rid] != k).only_enforce_if(b)
                self.model.add(self.idx[rid] == k).only_enforce_if(~b)
                bits.append(b)
            self.model.add_bool_or(bits)
        return done("DESIGN_LIMIT")


def solve_pack(c, seconds, seed=0, *, max_designs=6, on_incumbent=None, workers=None):
    """Build and solve in the calling thread."""
    start = perf_counter()
    deadline = start + seconds
    return Packer(c, deadline, workers).run(deadline, seed, max_designs=max_designs,
                                            on_incumbent=on_incumbent, start=start)
