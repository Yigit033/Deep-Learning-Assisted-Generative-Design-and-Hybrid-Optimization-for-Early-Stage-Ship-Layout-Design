"""Exact packing phase and the robust product strategy.

The reference case is a tightly packed programme on which the randomised
constructive portfolio finds nothing within its budget: heterogeneous rooms,
free to go in any bay, that together fill every bay completely.
"""
import json
import unittest
from pathlib import Path

try:
    import ortools  # noqa: F401
    import shapely  # noqa: F401
    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False


@unittest.skipUnless(HAS_DEPS, "requires ortools and shapely")
class PackingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ship_layout.concept_project import compile_project
        from ship_layout.difficulty_study import instance
        cls.project, cls.meta = instance((26, 10, (9,)), 1.0, "free", 0)
        cls.compiled = compile_project(cls.project)

    def test_exact_packing_solves_fully_packed_free_programme(self):
        from ship_layout.packing import solve_pack
        from ship_layout.validator import objectives, violations
        seen = []
        r = solve_pack(self.compiled, 20.0, seed=1, max_designs=2,
                       on_incumbent=lambda t, q, layout: seen.append((q, layout)))
        self.assertIsNotNone(r.first_feasible_s, r.status)
        self.assertGreaterEqual(len(r.archive), 1)
        self.assertEqual(len(seen), len(r.archive))
        for q, layout in r.archive:
            self.assertFalse(violations(self.compiled.scenario, layout))
            self.assertEqual(objectives(self.compiled.scenario, layout), q)
            self.assertTrue(self.compiled.validate(layout)["engineering_pass"])
        self.assertEqual(len({frozenset((p.room_id, p.x, p.y) for p in l) for _, l in r.archive}), len(r.archive))

    def test_robust_strategy_returns_audited_designs_and_reports_pack_phase(self):
        from ship_layout.concept_project import generate
        c, archive, report = generate(self.project, 20.0, 5, strategy="robust")
        self.assertEqual(report["status"], "FEASIBLE_ALTERNATIVES")
        self.assertEqual([p["method"] for p in report["phases"]], ["pack", "local", "nsga2", "repair"])
        self.assertEqual(report["designs"][0]["audit"]["engineering_pass"], True)
        self.assertTrue(all(d["audit"]["engineering_pass"] for d in report["designs"]))
        json.dumps(report, allow_nan=False)

    def test_robust_is_cli_default_and_legacy_strategies_unchanged(self):
        from ship_layout import concept_project
        self.assertEqual(concept_project.STRATEGIES[0], "robust")
        src = Path(concept_project.__file__).read_text(encoding="utf-8")
        self.assertIn('plan=(("local",.25),("nsga2",.75)) if models is None', src)
        self.assertIn('if strategy=="repair":plan=(("local",.20),("nsga2",.40),("repair",.40))', src)


def _ring(x0, y0, x1, y1):
    return {"shell": [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]], "holes": []}


@unittest.skipUnless(HAS_DEPS, "requires ortools and shapely")
class DoorContactTests(unittest.TestCase):
    """Doors of one rectangle can face corridor runs of different length.

    A room right of a 1.5 m corridor branch and above the main corridor:
    doors on its left wall see 1.5 m of corridor contact, doors on its bottom
    wall see its whole width. With 2 m declared, only bottom doors qualify.
    The packing domain once judged a rectangle by its first door, admitting
    left-wall doors (the audit then stopped the job) or dropping rectangles
    whose first door failed. Found on the R/V Gunnerus retrodiction.
    """

    def test_packing_domain_is_exactly_the_admissible_rectangle_doors(self):
        from time import perf_counter
        from ship_layout.concept_project import NETWORK_VERSION, compile_project
        from ship_layout.engineering import RULE_VERSION
        from ship_layout.packing import Packer
        from ship_layout.search import _domain
        project = {
            "version": NETWORK_VERSION,
            "design": {"id": "door-contact", "source_kind": "declared_concept_design", "units": "m", "delta_m": 0.5,
                       "boundary": _ring(0, 0, 8, 6),
                       "circulation": {"shell": [[0, 0], [8, 0], [8, 1], [4, 1], [4, 2.5], [3, 2.5], [3, 1], [0, 1], [0, 0]],
                                       "holes": []},
                       "exclusions": [], "access_points_m": [[0.25, 0.25]],
                       "rooms": [{"id": "A", "min_area_m2": 6.0, "shapes_m": [[3.0, 2.0], [2.0, 3.0]]}],
                       "relations": [], "required": [], "forbidden": []},
            "requirements": {"rule_version": RULE_VERSION, "basis": "declared_project_requirements",
                             "corridor_min_width_m": 1.0, "zones": {},
                             "rooms": {"A": {"zone": None, "min_side_m": 1.0, "min_contact_m": 2.0,
                                             "max_corridor_path_m": 100.0}}},
            "corridor_segments": [_ring(0, 0, 8, 1), _ring(3, 1, 4, 2.5)],
        }
        c = compile_project(project)
        room = c.scenario.rooms[0]
        expected = {((p.x, p.y, p.w, p.h), p.access) for p, _, _ in _domain(c.scenario, room) if c.accepts(p)}
        got = {((o[0].x, o[0].y, o[0].w, o[0].h), door) for o in Packer(c, perf_counter() + 30).rects["A"] for door in o[3]}
        self.assertEqual(got, expected)
        # The case is a real test: some rectangles have doors on both sides of the rule.
        rejected = {((p.x, p.y, p.w, p.h), p.access) for p, _, _ in _domain(c.scenario, room) if not c.accepts(p)}
        self.assertTrue({k for k, _ in rejected} & {k for k, _ in expected})


if __name__ == "__main__":
    unittest.main()
