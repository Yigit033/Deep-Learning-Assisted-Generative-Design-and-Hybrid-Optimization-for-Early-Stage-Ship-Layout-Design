import importlib.util
import unittest
from ship_layout.metric_benchmark import TimedFront,execute
from ship_layout.engineering_comparison import tiny
from ship_layout.hybrid import solve_hybrid

HAS=importlib.util.find_spec("shapely") is not None
ADV=HAS and all(importlib.util.find_spec(k) is not None for k in ("ortools","pymoo","numpy"))

class TimedArchiveTests(unittest.TestCase):
    def test_late_better_point_not_admitted(self):
        f=TimedFront(1.)
        f(.2,(5,5),("first",));f(.8,(4,6),("second",));f(1.001,(1,1),("late",))
        self.assertEqual([q for q,_ in f.result()],[(4,6),(5,5)])
        self.assertEqual(f.first,.2);self.assertEqual(f.late,1)
    @unittest.skipUnless(HAS,"optional metric geometry")
    def test_observer_does_not_change_complete_search(self):
        c=tiny();f=TimedFront()
        a=solve_hybrid(c.scenario,"local",budget=100000,constraints=c,optimized=True)
        b=solve_hybrid(c.scenario,"local",budget=100000,constraints=c,optimized=True,on_incumbent=f)
        self.assertEqual(a.archive,b.archive)
        self.assertEqual(f.result(),a.archive)
        self.assertEqual(a.work["valid_completed"],b.work["valid_completed"])
    @unittest.skipUnless(ADV,"optional classical dependencies")
    def test_all_classical_observers(self):
        c=tiny()
        for method in ("local","cp_sat","nsga2"):
            r,front=execute(c,None,method,"wall",2.,7)
            self.assertEqual(bool(front),r["metrics"]["has_feasible"])
            self.assertTrue(front)
            self.assertTrue(all(x["audit"]["engineering_pass"] for x in r["archive"]))
            self.assertTrue(all(e["elapsed_s"]<=2 for e in r["incumbent_events"]))
if __name__=="__main__":unittest.main()
