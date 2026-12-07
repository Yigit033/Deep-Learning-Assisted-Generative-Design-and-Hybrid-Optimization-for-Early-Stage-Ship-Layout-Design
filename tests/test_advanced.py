"""Advanced comparators are optional; CI installs and exercises both."""
import importlib.util
import unittest
from ship_layout.model import parse_scenario
from ship_layout.search import solve
from ship_layout.validator import objectives
from ship_layout.advanced import solve_cp_sat,solve_nsga2
from test_reference import tiny

HAS_CP=importlib.util.find_spec("ortools") is not None
HAS_EA=importlib.util.find_spec("pymoo") is not None


@unittest.skipUnless(HAS_CP,"install requirements-optimization.txt")
class CPTests(unittest.TestCase):
    def test_exact_front(self):
        for s in (tiny(),tiny(required=[["a","b"]]),tiny(forbidden=[["a","b"]]),
                  tiny(relations=[]),tiny(blocked=[[0,0],[1,0],[2,0],[0,2],[1,2],[2,2]])):
            with self.subTest(s=s):
                r=solve_cp_sat(s,10)
                oracle=solve(s,1000)
                self.assertEqual(r.status,"COMPLETE")
                self.assertEqual({q for q,_ in r.archive},{q for q,_ in oracle.archive})
                for q,layout in r.archive:
                    self.assertEqual(q,objectives(s,layout))

    def test_nonempty_domain_infeasible(self):
        s=tiny(blocked=[[1,0],[2,0],[0,2],[1,2],[2,2]])
        r=solve_cp_sat(s,10)
        self.assertEqual(r.status,"COMPLETE")
        self.assertFalse(r.archive)

    def test_variable_sizes(self):
        s=parse_scenario({"id":"variable","width":4,"height":3,"delta_m":1,
            "corridor":[[x,1] for x in range(4)],"blocked":[],"exits":[[0,1]],
            "rooms":[{"id":"a","min_area_cells":1,"shapes":[[1,1],[2,1]]},
                     {"id":"b","min_area_cells":1,"shapes":[[1,1],[2,1]]}],
            "relations":[["a","b",3]],"required":[],"forbidden":[]})
        r=solve_cp_sat(s,10)
        self.assertEqual(r.status,"COMPLETE")
        self.assertEqual({q for q,_ in r.archive},{q for q,_ in solve(s,10000).archive})

    def test_time_limit(self):
        r=solve_cp_sat(tiny(),1e-12)
        self.assertEqual(r.status,"TIME_LIMIT")
        self.assertFalse(r.archive)


@unittest.skipUnless(HAS_EA,"install requirements-optimization.txt")
class EvolutionTests(unittest.TestCase):
    def test_archive_valid_and_repeatable(self):
        s=tiny()
        a=solve_nsga2(s,16,5,7)
        b=solve_nsga2(s,16,5,7)
        self.assertTrue(a.archive)
        self.assertEqual(a.archive,b.archive)
        self.assertEqual(a.work,b.work)
        self.assertEqual(a.work["evaluations"],80)
        self.assertEqual(a.work["valid_decodes"]+a.work["failed_decodes"],80)
        for q,layout in a.archive:
            self.assertEqual(q,objectives(s,layout))

    def test_infeasible_decoder(self):
        s=tiny(blocked=[[1,0],[2,0],[0,2],[1,2],[2,2]])
        r=solve_nsga2(s,8,3,1)
        self.assertFalse(r.archive)
        self.assertEqual(r.work["failed_decodes"],24)
        self.assertEqual(r.status,"GENERATION_LIMIT")


if __name__=="__main__":
    unittest.main()
