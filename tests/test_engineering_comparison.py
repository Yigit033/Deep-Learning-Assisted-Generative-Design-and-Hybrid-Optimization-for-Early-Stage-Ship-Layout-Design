import importlib.util
import unittest
from ship_layout.engineering_comparison import tiny,oracle,exact_control,labels
from ship_layout.advanced import solve_nsga2
from ship_layout.hybrid import solve_hybrid
from ship_layout.learning_data import action_groups

HAS=importlib.util.find_spec("shapely") is not None
CP=HAS and importlib.util.find_spec("ortools") is not None
NSGA=HAS and importlib.util.find_spec("pymoo") is not None

@unittest.skipUnless(HAS,"optional geometry")
class ConstrainedTests(unittest.TestCase):
    def test_oracle_and_hybrid(self):
        for impossible in (False,True):
            c=tiny(impossible);a,n=oracle(c)
            r=solve_hybrid(c.scenario,"local",budget=100000,constraints=c)
            self.assertEqual(r.status,"COMPLETE")
            self.assertEqual([q for q,_ in a],[q for q,_ in r.archive])
            self.assertEqual(n,r.work["valid_completed"])
            self.assertEqual(bool(n),not impossible)
    def test_action_certificate(self):
        c=tiny();groups,q=labels(c)
        self.assertGreater(q["actions"],0)
        self.assertGreater(q["outcomes"].get("FOUND",0),0)
        self.assertTrue(all(len(r["features"])==26 for g in groups for r in g["actions"]))
    def test_mismatch_and_teacher_rejected(self):
        c=tiny()
        with self.assertRaises(ValueError):action_groups(tiny(True).scenario,7,constraints=c)
        with self.assertRaises(ValueError):action_groups(c.scenario,7,constraints=c,teacher=lambda *a:None)
    @unittest.skipUnless(CP,"optional CP-SAT")
    def test_exact_comparators(self):
        for impossible in (False,True):
            r=exact_control(tiny(impossible))
            self.assertEqual(r["teacher_outcome"],"NO_COMPLETION" if impossible else "FOUND")
    @unittest.skipUnless(NSGA,"optional NSGA-II")
    def test_evolutionary_constraints(self):
        c=tiny();r=solve_nsga2(c.scenario,population=12,generations=5,seed=7,constraints=c)
        self.assertTrue(r.archive)
        for _,layout in r.archive:self.assertTrue(c.validate(layout)["engineering_pass"])
        c=tiny(True);r=solve_nsga2(c.scenario,population=12,generations=5,seed=7,constraints=c)
        self.assertEqual((r.status,r.archive),("EMPTY_DOMAIN",()))
if __name__=="__main__":unittest.main()
