import unittest
from ship_layout.hybrid_benchmark import plan,select_cases,summarize,execute,METHODS
from ship_layout.hybrid_pilot import POLICIES
from ship_layout.dataset_cases_v2 import make_cases_v2
from test_reference import tiny


class HybridBenchmarkTests(unittest.TestCase):
    def test_selection_and_protocol(self):
        cases=select_cases([r for r in make_cases_v2(2,2026,curriculum=True) if r["split"]=="validation"])
        self.assertEqual(len(cases),6)
        self.assertTrue(all(r["scenario"]["id"].endswith("v00") for r in cases))
        a=plan(cases)
        self.assertEqual(a,plan(cases))
        self.assertEqual(sum(len(x[-1]) for x in a),228)
        self.assertTrue(all(set(m)==set(METHODS if k=="wall" else POLICIES) for _,_,k,_,m in a))
        with self.assertRaises(ValueError):
            plan(cases,seeds=[7,7])

    def test_summary_and_overrun(self):
        rows=[]
        for method in METHODS:
            for i in range(2):
                v=.6 if method=="local" else .7
                rows.append({"method":method,"kind":"wall","limit":1.,"scenario_id":str(i),
                             "seed":7,"template_group":str(i),"profile":i,
                             "elapsed_s":1.1 if method=="gnn" and i==0 else .8,
                             "overrun_s":.1 if method=="gnn" and i==0 else 0.,
                             "first_feasible_s":None if i==0 else .2,"work":{},
                             "metrics":{"normalized_hypervolume":v,"has_feasible":i==1}})
        g=next(r for r in summarize(rows) if r["method"]=="gnn")
        self.assertEqual(g["overrun_count"],1)
        self.assertEqual(g["clean_pair_count"],1)
        self.assertAlmostEqual(g["mean_paired_hv_delta_vs_local"],.1)
        self.assertAlmostEqual(g["mean_restricted_first_feasible_s"],.6)
        self.assertEqual(g["wins_ties_losses_vs_local"],[2,0,0])
        with self.assertRaises(ValueError):
            summarize(rows[:-1])

    def test_branch_budget_and_validation(self):
        r=execute(tiny(),"local","branches",100,7,{})
        self.assertEqual(r["status"],"COMPLETE")
        self.assertTrue(r["metrics"]["has_feasible"])
        self.assertEqual(r["work"]["valid_completed"],30)
        self.assertEqual(r["overrun_s"],0)
        with self.assertRaises(ValueError):
            execute(tiny(),"cp_sat","branches",100,7,{})


if __name__=="__main__":
    unittest.main()
