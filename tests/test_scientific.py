import importlib.util
import tempfile
import unittest
from pathlib import Path

from ship_layout.model import parse_scenario
from ship_layout.search import solve
from ship_layout.suite import pilot_cases,canonical_hash
from ship_layout.metrics import hypervolume2,archive_metrics
from ship_layout.scientific import experiment,write_results
from test_reference import tiny

HAS_ADV=all(importlib.util.find_spec(k) is not None for k in ("ortools","pymoo"))


class ScientificTests(unittest.TestCase):
    def test_suite_hash_and_families(self):
        a,b=pilot_cases(),pilot_cases()
        self.assertEqual(a,b)
        self.assertEqual(len({x["family_id"] for x in a}),5)
        self.assertEqual(len({x["sha256"] for x in a}),5)
        for c in a:
            self.assertEqual(c["sha256"],canonical_hash(c["scenario"]))
            parse_scenario(c["scenario"])

    def test_hypervolume(self):
        self.assertEqual(hypervolume2([(0,2),(2,0),(2,2)],(3,3)),5)
        self.assertEqual(hypervolume2([], (3,3)),0)
        self.assertEqual(hypervolume2([(0,0),(0,0)],(3,3)),9)
        with self.assertRaises(ValueError):
            hypervolume2([(3,0)],(3,3))

    def test_archive_metrics(self):
        s=tiny()
        m=archive_metrics(s,solve(s,1000).archive)
        self.assertTrue(m["has_feasible"])
        self.assertEqual(m["archive_size"],2)
        self.assertTrue(0<m["normalized_hypervolume"]<=1)
        self.assertTrue(0<=m["representative_diversity"]<=1)
        self.assertIsNone(archive_metrics(s,())["representative_diversity"])

    def test_reference_deadline(self):
        r=solve(tiny(),1000,seconds=1e-12)
        self.assertEqual(r.status,"TIME_LIMIT")
        self.assertFalse(r.archive)

    @unittest.skipUnless(HAS_ADV,"optional comparators not installed")
    def test_timed_comparators(self):
        from ship_layout.advanced import solve_cp_sat,solve_nsga2
        self.assertEqual(solve_nsga2(tiny(),8,10000,1,seconds=1e-12).status,"TIME_LIMIT")
        cp=solve_cp_sat(tiny(),2,1)
        self.assertEqual(cp.status,"COMPLETE")
        self.assertIsNotNone(cp.first_feasible_s)
        ns=solve_nsga2(tiny(),8,3,1,seconds=2)
        self.assertIsNotNone(ns.first_feasible_s)

    @unittest.skipUnless(HAS_ADV,"optional comparators not installed")
    def test_paired_report(self):
        data=experiment(.25,[1],["tiny-tradeoff","impossible-tiny"],8)
        self.assertEqual(len(data["runs"]),6)
        self.assertEqual(len({(r["scenario_id"],r["seed"],r["method"]) for r in data["runs"]}),6)
        self.assertEqual(data["protocol_sha256"],canonical_hash(data["protocol"]))
        for r in data["runs"]:
            if r["scenario_id"]=="impossible-tiny":
                self.assertFalse(r["metrics"]["has_feasible"])
        with tempfile.TemporaryDirectory() as d:
            write_results(data,Path(d))
            self.assertTrue((Path(d)/"experiment.json").is_file())
            self.assertEqual(len((Path(d)/"runs.csv").read_text().splitlines()),7)


if __name__=="__main__":
    unittest.main()
