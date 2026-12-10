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


if __name__ == "__main__":
    unittest.main()
