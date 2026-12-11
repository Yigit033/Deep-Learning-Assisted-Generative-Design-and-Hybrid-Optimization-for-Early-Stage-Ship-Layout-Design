"""Exact block decomposition for large decks (logic-based Benders).

Corridors and fixed spaces split a deck into *blocks*: the 4-connected
components of the cells a room may occupy. A room's rectangle lies inside one
block, and rooms in different blocks can neither overlap nor touch (touching
needs a shared cell side, and cells of different blocks never share one).
Every rule the validator checks is therefore either about one room or about
two rooms in the same block. Given an assignment of rooms to blocks, the
layout problem separates exactly into one small packing problem per block.

* **Master** (CP-SAT): assign each room to a block that holds at least one of
  its admissible rectangles. Rooms of a required pair share a block. Two
  relaxations bound each block: its rooms need at least their smallest
  rectangles' cells, and at least their smallest rectangles' *frontage* (cells
  next to the corridor; every room has a door, and rooms do not share cells).
  Cuts from failed blocks are added as the search learns them.
* **Subproblems** (CP-SAT, ``packing.feasibility_model``): pack one block's
  rooms. A block content proven infeasible is shrunk to a minimal infeasible
  subset of its rooms, and the master forbids that subset in that block.
* A packing of a room set stays valid for any subset of it, so feasible block
  results are cached and reused for subsets.

If every cut is proven, an infeasible master proves the whole programme
infeasible on this grid. A subproblem that times out yields an unproven cut:
the phase then never reports infeasibility. An optional ``guide`` scores
(room, block) pairs; the master then minimises the summed scores instead of
taking any feasible assignment. It only orders the search: cuts and
feasibility are unchanged.

Every reported layout passes the independent validator and the full
engineering audit, exactly as in ``packing``.
"""
from math import inf
from time import perf_counter

from .model import Placement
from .packing import (PackResult, _workers, admissible_rectangles, assign_doors, feasibility_model,
                      related_rooms)
from .validator import objectives, violations

SUB_LIMIT_S = 5.0     # one subproblem solve
SHRINK_LIMIT_S = 1.0  # one solve while shrinking an infeasible set to a minimal one
SHRINK_ROUND_S = 3.0  # all shrinking in one master round; the rest of a set stays in its cut
MASTER_LIMIT_S = 2.0  # a guided master stops at its best assignment after this long
SCALE = 1000          # guide scores are rounded to integers in the master objective


def frontage(s, cell_block):
    """Per block, its cells next to the corridor (where a room's door wall can be)."""
    out = {}
    for (x, y), k in cell_block.items():
        if any(n in s.corridor for n in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))):
            out.setdefault(k, set()).add((x, y))
    return out


def blocks(s):
    """Map every cell a room may occupy to its block id (0, 1, ...), and block sizes in cells."""
    reserved = s.blocked | s.corridor
    block, sizes = {}, []
    for y in range(s.height):
        for x in range(s.width):
            if (x, y) in reserved or (x, y) in block:
                continue
            k = len(sizes)
            block[(x, y)] = k
            stack, n = [(x, y)], 0
            while stack:
                cx, cy = stack.pop()
                n += 1
                for nb in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
                    if (0 <= nb[0] < s.width and 0 <= nb[1] < s.height
                            and nb not in reserved and nb not in block):
                        block[nb] = k
                        stack.append(nb)
            sizes.append(n)
    return block, sizes


class Decomposer:
    def __init__(self, c, deadline, *, workers=None, guide=None):
        from ortools.sat.python import cp_model
        self.cp_model = cp_model
        self.c, s = c, c.scenario
        self.s = s
        t0 = perf_counter()
        self.work = {"rectangles": 0, "blocks": 0, "used_blocks": 0, "master_solves": 0,
                     "sub_solves": 0, "sub_cache_hits": 0, "cuts": 0, "unproven_cuts": 0,
                     "cut_sizes": [], "designs": 0, "door_passes": 0,
                     "workers": workers or _workers(), "build_s": 0.0, "guide_s": 0.0}
        self.status = None
        self.rects, status = admissible_rectangles(c, deadline)
        if status is not None:
            self.status = status
            self.work["build_s"] = perf_counter() - t0
            return
        self.work["rectangles"] = sum(len(v) for v in self.rects.values())
        cell_block, sizes = blocks(s)
        self.cell_block, self.sizes = cell_block, sizes
        bounds = {}
        for (x, y), k in cell_block.items():
            b = bounds.get(k)
            bounds[k] = (x, y, x, y) if b is None else (min(b[0], x), min(b[1], y), max(b[2], x), max(b[3], y))
        self.bounds = bounds
        front = frontage(s, cell_block)
        self.work["blocks"] = len(sizes)
        # options[room][block] = indices into rects[room]
        self.options = {}
        for rid, opts in self.rects.items():
            per = {}
            for i, o in enumerate(opts):
                p = o[0]
                per.setdefault(cell_block[(p.x, p.y)], []).append(i)
            self.options[rid] = per
        used = {k for per in self.options.values() for k in per}
        self.work["used_blocks"] = len(used)
        if len(used) < 2:
            self.status = "SINGLE_BLOCK"
            self.work["build_s"] = perf_counter() - t0
            return
        self.related = related_rooms(s)
        # Frontage each room needs at least, per block.
        rows = [0] * s.height
        for cells in front.values():
            for x, y in cells:
                rows[y] |= 1 << x

        def covered(p):
            want = (1 << p.w) - 1
            return sum(bin((rows[y] >> p.x) & want).count("1") for y in range(p.y, p.y + p.h))
        self.front_need = {}
        for rid, per in self.options.items():
            for k, idxs in per.items():
                self.front_need[(rid, k)] = min(covered(self.rects[rid][i][0]) for i in idxs)
        self.front_size = {k: len(v) for k, v in front.items()}
        self._build_master()
        self.guided = guide is not None
        self._shrink_until = 0.0
        if guide is not None:
            g0 = perf_counter()
            scores = guide(self)
            self.work["guide_s"] = perf_counter() - g0
            terms = [(round(SCALE * scores[(rid, k)]), v) for (rid, k), v in self.x.items()]
            self.master.minimize(sum(w * v for w, v in terms if w))
        self.feasible = {}    # block -> list of (frozenset rooms, {room: rect index})
        self.infeasible = {}  # (block, frozenset rooms) -> True for proven, False for unproven
        self.exact = True
        self._dist = {}
        self.work["build_s"] = perf_counter() - t0

    def _build_master(self):
        cp_model, s = self.cp_model, self.s
        m = self.master = cp_model.CpModel()
        self.x = {}
        for rid, per in self.options.items():
            for k in per:
                self.x[(rid, k)] = m.new_bool_var(f"x_{rid}_{k}")
            m.add_exactly_one(self.x[(rid, k)] for k in per)
        for a, b in sorted(s.required):
            for k in set(self.options[a]) | set(self.options[b]):
                va, vb = self.x.get((a, k)), self.x.get((b, k))
                if va is None:
                    m.add(vb == 0)
                elif vb is None:
                    m.add(va == 0)
                else:
                    m.add(va == vb)
        for k, size in enumerate(self.sizes):
            area, front = [], []
            for rid, per in self.options.items():
                if k in per:
                    area.append((min(self.rects[rid][i][0].w * self.rects[rid][i][0].h for i in per[k]),
                                 self.x[(rid, k)]))
                    front.append((self.front_need[(rid, k)], self.x[(rid, k)]))
            for terms, cap in ((area, size), (front, self.front_size.get(k, 0))):
                if terms and sum(a for a, _ in terms) > cap:
                    m.add(sum(a * v for a, v in terms if a) <= cap)

    # -- subproblems --------------------------------------------------------

    def _solve_block(self, k, rooms, deadline, limit, seed):
        """Pack ``rooms`` in block ``k``: ({room: rect index}, "FEASIBLE"), (None, "INFEASIBLE") or (None, "UNKNOWN")."""
        cp_model = self.cp_model
        for have, choice in self.feasible.get(k, ()):
            if rooms <= have:
                self.work["sub_cache_hits"] += 1
                return {r: choice[r] for r in rooms}, "FEASIBLE"
        local = {r: [self.rects[r][i] for i in self.options[r][k]] for r in sorted(rooms)}
        model, idx, status = feasibility_model(self.s, local, deadline)
        if status == "NO_DOMAIN":
            return None, "INFEASIBLE"
        if status is not None:
            return None, "UNKNOWN"
        remaining = min(limit, deadline - perf_counter())
        if remaining <= 0.01:
            return None, "UNKNOWN"
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = remaining
        solver.parameters.num_search_workers = self.work["workers"]
        solver.parameters.random_seed = seed % (2**31 - 1)
        result = solver.solve(model)
        self.work["sub_solves"] += 1
        if result == cp_model.INFEASIBLE:
            return None, "INFEASIBLE"
        if result not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return None, "UNKNOWN"
        choice = {r: self.options[r][k][solver.value(v)] for r, v in idx.items()}
        self.feasible.setdefault(k, []).append((frozenset(rooms), choice))
        return choice, "FEASIBLE"

    def _shrink(self, k, rooms, deadline, seed):
        """A subset of the proven-infeasible ``rooms`` that is still proven infeasible,
        minimal unless the round's shrinking time runs out.

        Required partners are removed together, since the master keeps them together.
        """
        core = set(rooms)
        for r in sorted(rooms):
            if r not in core or perf_counter() >= min(deadline, self._shrink_until):
                continue
            drop = {r} | {b for a, b in self.s.required if a == r} | {a for a, b in self.s.required if b == r}
            trial = frozenset(core - drop)
            if not trial:
                continue
            _, status = self._solve_block(k, trial, deadline, SHRINK_LIMIT_S, seed)
            if status == "INFEASIBLE":
                core = set(trial)
        return frozenset(core)

    def _cut(self, k, rooms, proven):
        self.master.add(sum(self.x[(r, k)] for r in rooms) <= len(rooms) - 1)
        self.work["cuts"] += 1
        self.work["cut_sizes"].append(len(rooms))
        if not proven:
            self.work["unproven_cuts"] += 1
            self.exact = False

    # -- main loop ------------------------------------------------------------

    def run(self, deadline, seed=0, *, max_designs=3, on_incumbent=None, start=None):
        cp_model, s, c, work = self.cp_model, self.s, self.c, self.work
        start = perf_counter() if start is None else start
        archive, first = {}, None

        def done(status):
            return PackResult("decompose", status, perf_counter() - start, work, tuple(sorted(archive.items())), first)

        if self.status is not None:
            return done(self.status)
        solves = 0
        while len(archive) < max_designs:
            remaining = deadline - perf_counter()
            if remaining <= 0.05:
                return done("TIME_LIMIT")
            solver = cp_model.CpSolver()
            # Unguided, the first feasible assignment is the answer. Guided, the
            # master need not prove its assignment optimal: it takes the best one
            # found within MASTER_LIMIT_S, then keeps searching if it has none.
            solver.parameters.max_time_in_seconds = remaining if not self.guided else min(remaining, MASTER_LIMIT_S)
            solver.parameters.num_search_workers = work["workers"]
            solver.parameters.random_seed = (seed + solves) % (2**31 - 1)
            status = solver.solve(self.master)
            if status == cp_model.UNKNOWN and self.guided and deadline - perf_counter() > 0.05:
                solver.parameters.max_time_in_seconds = deadline - perf_counter()
                status = solver.solve(self.master)
            solves += 1
            work["master_solves"] += 1
            if status == cp_model.INFEASIBLE:
                if archive:
                    return done("COMPLETE")
                return done("INFEASIBLE" if self.exact else "EXHAUSTED")
            if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                return done("TIME_LIMIT")
            by_block = {}
            for (rid, k), v in self.x.items():
                if solver.value(v):
                    by_block.setdefault(k, set()).add(rid)
            # Solve every block of the assignment, so one round learns every cut it can.
            choice, failed = {}, False
            self._shrink_until = perf_counter() + SHRINK_ROUND_S
            for k in sorted(by_block):
                rooms = frozenset(by_block[k])
                got, sub = self._solve_block(k, rooms, deadline, SUB_LIMIT_S, seed + solves)
                if sub == "FEASIBLE":
                    choice.update(got)
                elif sub == "INFEASIBLE":
                    failed = True
                    self._cut(k, self._shrink(k, rooms, deadline, seed + solves), True)
                else:
                    failed = True
                    self._cut(k, rooms, False)
                if perf_counter() >= deadline:
                    return done("TIME_LIMIT")
            if failed:
                continue
            doors = assign_doors(s, self.rects, self.related, choice, deadline, self._dist, work)
            layout = tuple(sorted(Placement(rid, p.x, p.y, p.w, p.h, doors[rid])
                                  for rid, p in ((rid, self.rects[rid][i][0]) for rid, i in choice.items())))
            if violations(s, layout) or not c.validate(layout)["engineering_pass"]:
                raise RuntimeError("decomposed solution failed independent validation")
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
            # Next design: a different assignment of rooms to blocks.
            assigned = [self.x[(rid, k)] for k, rooms in by_block.items() for rid in rooms]
            self.master.add(sum(assigned) <= len(assigned) - 1)
        return done("DESIGN_LIMIT")


def solve_decomposed(c, seconds, seed=0, *, max_designs=3, on_incumbent=None, workers=None, guide=None):
    start = perf_counter()
    deadline = start + seconds
    return Decomposer(c, deadline, workers=workers, guide=guide).run(
        deadline, seed, max_designs=max_designs, on_incumbent=on_incumbent, start=start)
