"""Large-deck capacity: declared limits and the fast paths that make them usable.

Every fast path is checked against a plain reference written here, on decks
with a corridor network, functional zones and rooms that follow a curved hull.
"""
import copy
import unittest
from collections import deque

try:
    import ortools  # noqa: F401
    import shapely  # noqa: F401
    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False


def reference_distances(corridor, source):
    from ship_layout.model import neighbors
    dist = {source: 0}
    queue = deque([source])
    while queue:
        c = queue.popleft()
        for n in neighbors(c):
            if n in corridor and n not in dist:
                dist[n] = dist[c] + 1
                queue.append(n)
    return dist


def reference_zone_cells(c, raw, hull):
    """Zone membership one cell at a time, as compiled before vectorisation."""
    from ship_layout.engineering import rectangle
    from ship_layout.metric_bridge import areal, free_deck
    s = c.scenario
    ox, oy = c.mapping["origin_m"]
    d = s.delta_m
    free = free_deck(raw) if hull else None

    def piece(x, y):
        g = rectangle(ox + x * d, oy + y * d, d, d)
        return g if not hull or s.hull.cell((x, y)) >= 1 else areal(g.intersection(free))
    out = {}
    for name, g in c.zones.items():
        cover = g.buffer(1e-9) if hull else g
        out[name] = frozenset((x, y) for x in range(s.width) for y in range(s.height)
                              if (q := piece(x, y)).is_empty or cover.covers(q))
    return out


def zoned_hull_project(delta):
    from test_hull import _ring, hull_project
    import math
    bow = [(6 + 6 * math.cos(-math.pi / 2 + math.pi * i / 24), 3 * math.sin(-math.pi / 2 + math.pi * i / 24))
           for i in range(1, 24)]
    zones = {"aft": _ring([(0, -2.2), (1.3, -3), (4, -3), (4, 3), (0, 3)]),
             "fore": _ring([(6, -3)] + bow + [(6, 3)])}
    shapes = [(2, 2), (1.5, 2.5), (2.5, 1.5), (3, 2), (2, 3)]
    return hull_project([("A", 2.6, shapes), ("B", 3.1, shapes), ("C", 2.2, shapes), ("D", 3.6, shapes)],
                        delta=delta, exclusions=[(9.6, 1.2, 10.4, 1.9)], holes=[(4.2, 1.6, 4.7, 2.1)],
                        zones=zones, zone_of={"A": "aft", "B": "aft", "C": "fore", "D": "fore"})


@unittest.skipUnless(HAS_DEPS, "requires ortools and shapely")
class FastPathEquivalenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import json
        from pathlib import Path
        from ship_layout.concept_project import compile_project
        from ship_layout.difficulty_study import instance
        root = Path(__file__).resolve().parents[1]
        cls.cases = {
            "network-24": json.loads((root / "examples" / "concept_project_24_network.json").read_text()),
            "zoned-bays": instance((30, 12, (9, 20)), 0.9, "zoned", 7)[0],
            "hull-0.5": zoned_hull_project(0.5),
            "hull-0.25": zoned_hull_project(0.25),
        }
        cls.compiled = {k: compile_project(v) for k, v in cls.cases.items()}

    def test_vectorised_zone_cells_match_the_per_cell_reference(self):
        for name, c in self.compiled.items():
            with self.subTest(name):
                self.assertTrue(c.zones)
                hull = c.scenario.hull is not None
                self.assertEqual(c.zone_cells, reference_zone_cells(c, c.raw, hull))

    def test_contact_runs_and_cached_accepts_match_the_single_door_reference(self):
        from ship_layout.engineering import EPS, contact_run, contact_runs
        from ship_layout.search import _domain
        for name, c in self.compiled.items():
            s = c.scenario
            with self.subTest(name):
                seen = accepted = 0
                for r in s.rooms:
                    rule = c.spec["rooms"][r.id]
                    for p, _, _ in _domain(s, r):
                        run = contact_run(s, p)
                        self.assertEqual(contact_runs(s, p.x, p.y, p.w, p.h).get(p.access, 0.), run)
                        self.assertEqual(c.contact(p), run)
                        d = s.delta_m
                        expected = (min(p.w, p.h) * d + EPS >= rule["min_side_m"]
                                    and c.nearest[p.access] * d <= rule["max_corridor_path_m"] + EPS
                                    and run + EPS >= rule["min_contact_m"]
                                    and (rule["zone"] is None or p.cells() <= c.zone_cells[rule["zone"]])
                                    and ("min_fill" not in rule or c.fills(p, rule["min_fill"])))
                        self.assertEqual(c.accepts(p), expected, p)
                        seen += 1
                        accepted += expected
                self.assertGreater(accepted, 0)
                self.assertGreater(seen, accepted)

    def test_corridor_distances_match_plain_breadth_first_search_in_order(self):
        from ship_layout.model import distances
        for name, c in self.compiled.items():
            s = c.scenario
            with self.subTest(name):
                sources = sorted(s.corridor)[::7] + sorted(s.exits)
                for src in sources:
                    self.assertEqual(list(distances(s.corridor, src).items()),
                                     list(reference_distances(s.corridor, src).items()))
                outside = next((x, y) for x in range(s.width) for y in range(s.height) if (x, y) not in s.corridor)
                self.assertEqual(distances(s.corridor, outside), reference_distances(s.corridor, outside))

    def test_constraints_pickle_without_their_caches(self):
        import pickle
        c = self.compiled["hull-0.25"]
        from ship_layout.search import _domain
        p = next(p for p, _, _ in _domain(c.scenario, c.scenario.rooms[0]))
        c.accepts(p)
        self.assertTrue(any(k.startswith("_") for k in c.__dict__))
        clone = pickle.loads(pickle.dumps(c))
        self.assertFalse(any(k.startswith("_") for k in clone.__dict__))
        self.assertEqual(clone.accepts(p), c.accepts(p))


@unittest.skipUnless(HAS_DEPS, "requires ortools and shapely")
class DeclaredCapacityTests(unittest.TestCase):
    def test_room_limit_is_enforced_exactly(self):
        from ship_layout.model import MAX_ROOMS, parse_scenario
        rooms = [{"id": f"r{i}", "min_area_cells": 1, "shapes": [[1, 1]]} for i in range(MAX_ROOMS + 1)]
        base = {"id": "cap", "width": 140, "height": 3, "delta_m": 0.5,
                "corridor": [[x, 1] for x in range(140)], "blocked": [], "exits": [[0, 1]],
                "relations": [], "required": [], "forbidden": []}
        parse_scenario({**base, "rooms": rooms[:MAX_ROOMS]}, max_cells=420, max_rooms=MAX_ROOMS)
        with self.assertRaisesRegex(ValueError, f"1..{MAX_ROOMS} rooms"):
            parse_scenario({**base, "rooms": rooms}, max_cells=420, max_rooms=MAX_ROOMS)
        with self.assertRaisesRegex(ValueError, "invalid engine capacity"):
            parse_scenario({**base, "rooms": rooms[:1]}, max_rooms=MAX_ROOMS + 1)

    def test_studio_and_takeoff_use_the_engine_capacity(self):
        from pathlib import Path
        from ship_layout import takeoff
        from ship_layout.model import MAX_CELLS, MAX_ROOMS
        self.assertEqual((takeoff.MAX_ROOMS, takeoff.MAX_CELLS), (MAX_ROOMS, MAX_CELLS))
        types = (Path(__file__).resolve().parents[1] / "frontend" / "src" / "types.ts").read_text(encoding="utf-8")
        self.assertIn(f"export const capacity=(p:Project)=>isNetwork(p)?{MAX_ROOMS}:20;", types)

    def test_cell_limit_is_enforced_exactly(self):
        from ship_layout.model import MAX_CELLS, parse_scenario
        with self.assertRaisesRegex(ValueError, "invalid engine capacity"):
            parse_scenario({}, max_cells=MAX_CELLS + 1)

    def test_a_sixty_room_programme_packs_and_passes_the_audit(self):
        """A 60-room deck (bays assigned, 93% full) inside the declared capacity.

        The exact phase stops at its first design, so the test takes the
        solver's time, not a fixed budget.
        """
        from ship_layout.concept_project import compile_project
        from ship_layout.difficulty_study import instance
        from ship_layout.packing import solve_pack
        from ship_layout.validator import violations
        project, meta = instance((108, 16, (14, 32, 52, 72, 90)), 1.0, "zoned", 7)
        self.assertEqual(meta["rooms"], 60)
        c = compile_project(project)
        r = solve_pack(c, 120.0, seed=11, max_designs=1)
        self.assertEqual(len(r.archive), 1, r.status)
        layout = r.archive[0][1]
        self.assertEqual(len(layout), 60)
        self.assertFalse(violations(c.scenario, layout))
        self.assertTrue(c.validate(layout)["engineering_pass"])

    def test_capacity_study_witness_is_valid_on_the_fine_grid(self):
        from ship_layout.capacity_study import ROOTS, project
        from ship_layout.concept_project import compile_project
        p, witness, meta = project(ROOTS[0], 0.25, "free", 1.0)
        self.assertEqual(meta["grid_cells"], 4 * project(ROOTS[0], 0.5, "free", 1.0)[2]["grid_cells"])
        self.assertTrue(compile_project(copy.deepcopy(p)).validate(witness)["engineering_pass"])


if __name__ == "__main__":
    unittest.main()
