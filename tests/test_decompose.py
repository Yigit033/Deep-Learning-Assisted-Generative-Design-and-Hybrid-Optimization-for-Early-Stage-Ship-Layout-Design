"""Exact block decomposition (``decompose``): soundness of blocks, cuts and proofs."""
import copy
import json
import unittest

try:
    import ortools  # noqa: F401
    import shapely  # noqa: F401
    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False


def overfull(project, extra_m):
    """The same deck with rotation removed and one room widened by ``extra_m``.

    Rooms are one bay deep, so at most one room stands over any point of a bay,
    and the rooms' widths now exceed the bays' total length: infeasible.
    """
    p = copy.deepcopy(project)
    for room in p["design"]["rooms"]:
        room["shapes_m"] = room["shapes_m"][:1]
    room = max(p["design"]["rooms"], key=lambda r: r["shapes_m"][0][0])
    w, depth = room["shapes_m"][0]
    room["shapes_m"] = [[w + extra_m, depth]]
    room["min_area_m2"] = (w + extra_m) * depth
    rule = p["requirements"]["rooms"][room["id"]]
    rule["min_side_m"] = min(w + extra_m, depth)
    return p


@unittest.skipUnless(HAS_DEPS, "requires ortools and shapely")
class DecompositionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ship_layout.concept_project import compile_project
        from ship_layout.difficulty_study import instance
        cls.free, cls.meta = instance((30, 12, (9, 20)), 1.0, "free", 7)
        cls.c = compile_project(cls.free)
        # A deck for infeasibility proofs, which the monolithic model must also reach.
        # (On a 4-block deck the set cuts need hundreds of rounds; with 6 blocks a few dozen.)
        cls.small = instance((30, 12, (9, 20)), 1.0, "free", 0)[0]

    def test_blocks_are_the_components_between_corridors(self):
        from ship_layout.decompose import blocks
        s = self.c.scenario
        cell_block, sizes = blocks(s)
        # Two sides of the main corridor, three spans between two branches.
        self.assertEqual(len(sizes), 6)
        self.assertEqual(sum(sizes), s.width * s.height - len(s.corridor | s.blocked))
        for (x, y), k in cell_block.items():
            for n in ((x + 1, y), (x, y + 1)):
                if n in cell_block:
                    self.assertEqual(cell_block[n], k)

    def test_every_room_rectangle_lies_in_one_block(self):
        from ship_layout.decompose import blocks
        from ship_layout.packing import admissible_rectangles
        from time import perf_counter
        s = self.c.scenario
        cell_block, _ = blocks(s)
        rects, status = admissible_rectangles(self.c, perf_counter() + 60)
        self.assertIsNone(status)
        for opts in rects.values():
            for o in opts:
                self.assertEqual(len({cell_block[cell] for cell in o[0].cells()}), 1)

    def test_fully_packed_free_programme_is_solved_and_audited(self):
        from ship_layout.decompose import solve_decomposed
        from ship_layout.validator import objectives, violations
        seen = []
        r = solve_decomposed(self.c, 60.0, seed=3, max_designs=2,
                             on_incumbent=lambda t, q, layout: seen.append(q))
        self.assertGreaterEqual(len(r.archive), 1, r.status)
        self.assertEqual(len(seen), len(r.archive))
        for q, layout in r.archive:
            self.assertFalse(violations(self.c.scenario, layout))
            self.assertEqual(objectives(self.c.scenario, layout), q)
            self.assertTrue(self.c.validate(layout)["engineering_pass"])
        self.assertEqual(r.work["unproven_cuts"], 0)

    def test_infeasibility_proof_agrees_with_monolithic_packing(self):
        from ship_layout.concept_project import compile_project
        from ship_layout.decompose import solve_decomposed
        from ship_layout.packing import solve_pack
        c = compile_project(overfull(self.small, 0.5))
        d = solve_decomposed(c, 60.0, seed=1)
        self.assertEqual(d.status, "INFEASIBLE")
        self.assertFalse(d.archive)
        self.assertGreater(d.work["cuts"], 0)
        p = solve_pack(c, 60.0, seed=1)
        self.assertEqual(p.status, "INFEASIBLE")

    def test_every_cut_is_a_proven_infeasible_room_set(self):
        """Re-solve each learned cut's rooms in its block from scratch: none packs."""
        from time import perf_counter
        from ship_layout.concept_project import compile_project
        from ship_layout.decompose import Decomposer
        from ship_layout.packing import feasibility_model
        from ortools.sat.python import cp_model
        c = compile_project(overfull(self.small, 0.5))
        cuts = []
        dec = Decomposer(c, perf_counter() + 60)
        original = dec._cut
        dec._cut = lambda k, rooms, proven: (cuts.append((k, rooms, proven)), original(k, rooms, proven))
        dec.run(perf_counter() + 60, seed=2)
        self.assertTrue(cuts)
        for k, rooms, proven in cuts:
            self.assertTrue(proven)
            local = {r: [dec.rects[r][i] for i in dec.options[r][k]] for r in rooms}
            model, _, status = feasibility_model(c.scenario, local, perf_counter() + 30)
            if status == "NO_DOMAIN":
                continue
            solver = cp_model.CpSolver()
            solver.parameters.max_time_in_seconds = 30
            self.assertEqual(solver.solve(model), cp_model.INFEASIBLE)

    def test_a_single_block_deck_is_left_to_monolithic_packing(self):
        from pathlib import Path
        from ship_layout.concept_project import compile_project
        from ship_layout.decompose import solve_decomposed
        root = Path(__file__).resolve().parents[1]
        project = json.loads((root / "examples" / "concept_project_10.json").read_text())
        c = compile_project(project)
        r = solve_decomposed(c, 10.0)
        if r.work.get("used_blocks", 0) < 2:
            self.assertEqual(r.status, "SINGLE_BLOCK")
            self.assertFalse(r.archive)

    def test_guide_orders_the_master_without_changing_soundness(self):
        """A guide that prefers the last block for every room still yields an audited design."""
        from ship_layout.decompose import solve_decomposed
        calls = []

        def guide(dec):
            calls.append(len(dec.x))
            return {(rid, k): -float(k) for rid, k in dec.x}
        r = solve_decomposed(self.c, 60.0, seed=5, guide=guide)
        self.assertEqual(len(calls), 1)
        self.assertTrue(r.archive, r.status)
        for _, layout in r.archive:
            self.assertTrue(self.c.validate(layout)["engineering_pass"])

    def test_blocks_strategy_reports_the_decompose_phase(self):
        from ship_layout.concept_project import generate
        _, _, report = generate(self.free, 20.0, 5, strategy="blocks")
        self.assertEqual(report["status"], "FEASIBLE_ALTERNATIVES")
        phases = [(p["method"], p["status"]) for p in report["phases"]]
        self.assertEqual(phases[0][0], "decompose")
        self.assertEqual(phases[1], ("pack", "SKIPPED_DECOMPOSED"))
        self.assertTrue(all(d["audit"]["engineering_pass"] for d in report["designs"]))
        json.dumps(report, allow_nan=False)


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(HAS_DEPS, "requires ortools and shapely")
class AssignmentPriorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from time import perf_counter
        from ship_layout.block_family import instance
        from ship_layout.concept_project import compile_project
        from ship_layout.decompose import Decomposer
        cls.project, cls.meta, cls.witness = instance((44, 5.5, 4.5, (14, 28)), 1.0, 1)
        cls.c = compile_project(cls.project)
        cls.dec = Decomposer(cls.c, perf_counter() + 60, workers=1)

    def test_block_family_witness_is_audited_and_ids_are_shuffled(self):
        self.assertTrue(self.c.validate(self.witness)["engineering_pass"])
        self.assertEqual(len(self.witness), self.meta["rooms"])
        by_x = [p.room_id for p in sorted(self.witness, key=lambda p: (p.y, p.x))]
        self.assertNotEqual(by_x, sorted(by_x))

    def test_witness_blocks_are_candidate_blocks(self):
        for p in self.witness:
            self.assertIn(self.dec.cell_block[(p.x, p.y)], self.dec.options[p.room_id])

    def test_domain_prior_scores_every_master_variable(self):
        from math import exp, isclose
        from ship_layout.assignment_model import domain_prior
        scores = domain_prior(self.dec)
        self.assertEqual(set(scores), set(self.dec.x))
        for rid, per in self.dec.options.items():
            self.assertTrue(isclose(sum(exp(-scores[(rid, k)]) for k in per), 1.0, rel_tol=1e-9))

    def test_frozen_learned_prior_loads_by_hash_and_gives_distributions(self):
        import json
        from math import exp, isclose, isfinite
        from pathlib import Path
        try:
            import torch  # noqa: F401
        except ImportError:
            self.skipTest("requires torch")
        from ship_layout.assignment_model import LearnedPrior
        model = Path(__file__).resolve().parents[1] / "docs" / "thesis" / "results" / "blocks-v1" / "model"
        meta = json.loads((model / "assignment_model.json").read_text(encoding="utf-8"))
        prior = LearnedPrior(model, expected_sha256=meta["sha256"])
        scores = prior(self.dec)
        self.assertEqual(set(scores), set(self.dec.x))
        self.assertTrue(all(isfinite(v) for v in scores.values()))
        for rid, per in self.dec.options.items():
            self.assertTrue(isclose(sum(exp(-scores[(rid, k)]) for k in per), 1.0, rel_tol=1e-5))
        with self.assertRaisesRegex(ValueError, "checksum"):
            LearnedPrior(model, expected_sha256="0" * 64)
