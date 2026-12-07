import importlib.util
import unittest
from random import Random
from ship_layout.advanced import solve_cp_sat
from ship_layout.dataset_cases_v2 import make_cases_v2
from ship_layout.expert import rollout
from ship_layout.learning_data import _rollout,action_groups,decode_placement
from ship_layout.metrics import reference_point
from ship_layout.search import _domain
from ship_layout.validator import objectives
from test_reference import tiny

HAS_CP=importlib.util.find_spec("ortools") is not None


class ExpertTests(unittest.TestCase):
    def test_exhaustive_prefix_equivalence(self):
        for s in (tiny(),tiny(required=[["a","b"]]),tiny(forbidden=[["a","b"]])):
            ds={r.id:list(_domain(s,r)) for r in s.rooms}
            order=sorted(ds,key=lambda rid:(len(ds[rid]),rid))
            for item in ds[order[0]]:
                a=_rollout(s,ds,order,[item],10000)
                b=rollout(s,ds,order,[item],10000)
                self.assertEqual(b["status"],"COMPLETE")
                self.assertEqual((a["outcome"],a["cost_numerator"],a["valid_completions"]),
                                 (b["outcome"],b["cost_numerator"],b["valid_completions"]))
                if b["best_layout"]:
                    self.assertEqual(list(objectives(s,tuple(map(decode_placement,b["best_layout"])))),b["best_objectives"])

    def test_dead_end_and_budget(self):
        s=tiny(blocked=[[1,0],[2,0],[0,2],[1,2],[2,2]])
        ds={r.id:list(_domain(s,r)) for r in s.rooms}
        r=rollout(s,ds,sorted(ds),[ds["a"][0]],1)
        self.assertEqual(r["outcome"],"NO_COMPLETION")
        self.assertEqual(r["status"],"COMPLETE")
        s=tiny()
        ds={r.id:list(_domain(s,r)) for r in s.rooms}
        r=rollout(s,ds,sorted(ds),[],1)
        self.assertEqual(r["status"],"BUDGET_EXHAUSTED")
        self.assertEqual(r["outcome"],"UNKNOWN_BUDGET")

    def test_curriculum_and_reproducibility(self):
        cases=make_cases_v2(2,2026,curriculum=True)
        self.assertEqual(len(cases),96)
        self.assertEqual(cases,make_cases_v2(2,2026,curriculum=True))
        self.assertTrue(all(c["generator_version"]=="civilian-grid-v3" for c in cases))
        s=tiny()
        a=action_groups(s,1,3,4,50,profile="stratified",teacher=rollout)
        self.assertEqual(a,action_groups(s,1,3,4,50,profile="stratified",teacher=rollout))
        self.assertTrue(a)

    @unittest.skipUnless(HAS_CP,"optional OR-Tools")
    def test_fixed_cp_scalar(self):
        s=tiny()
        ds={r.id:list(_domain(s,r)) for r in s.rooms}
        for item in ds["a"]:
            fixed=(item[0],)
            teacher=rollout(s,ds,sorted(ds),[item],1000)
            cp=solve_cp_sat(s,5,1,fixed=fixed,scalar=True)
            self.assertEqual(cp.status,"COMPLETE")
            ref=reference_point(s)
            self.assertEqual(min(q[0]*ref[1]+q[1]*ref[0] for q,_ in cp.archive),teacher["cost_numerator"])
            for _,layout in cp.archive:
                self.assertTrue(set(fixed)<=set(layout))


if __name__=="__main__":
    unittest.main()
