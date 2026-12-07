import importlib.util
import unittest
from ship_layout.tabular_features import FeatureContext,IncrementalFeatureContext
from ship_layout.hybrid import solve_hybrid
from ship_layout.dataset_cases_v2 import make_cases_v2
from ship_layout.model import parse_scenario
from ship_layout.search_optimization import summarize
from test_reference import tiny


class IncrementalTests(unittest.TestCase):
    def test_feature_parity(self):
        scenarios=[tiny(),tiny(required=[["a","b"]]),tiny(forbidden=[["a","b"]])]
        raw=make_cases_v2(1,2026,curriculum=True)
        scenarios.extend(parse_scenario(next(r["scenario"] for r in raw if r["profile"]==p)) for p in (0,1,2))
        for s in scenarios:
            base=FeatureContext(s)
            fast=IncrementalFeatureContext(s)
            prefix=[]
            for depth in range(len(s.rooms)):
                fixed=[base.by_p[p] for p in prefix]
                active={rid:[v for v in dom if base.legal(v,fixed)]
                        for rid,dom in base.domains.items() if rid not in {p.room_id for p in prefix}}
                rid=min(active,key=lambda r:(len(active[r]),r))
                if not active[rid]:
                    break
                fast.bind(prefix,rid,active,lambda:None)
                for p,_,_ in active[rid][:25]:
                    self.assertEqual(base.vector(prefix,rid,p),fast.vector(prefix,rid,p))
                prefix.append(active[rid][0][0])

    def test_unbound_rejected(self):
        c=IncrementalFeatureContext(tiny())
        with self.assertRaises(ValueError):
            c.vector((),"a",c.domains["a"][0][0])

    def test_branch_search_parity(self):
        for s in (tiny(),tiny(required=[["a","b"]]),tiny(forbidden=[["a","b"]])):
            for budget in (10,1000):
                for seed in (7,19):
                    a=solve_hybrid(s,"handcrafted",budget=budget,seed=seed)
                    b=solve_hybrid(s,"handcrafted",budget=budget,seed=seed,optimized=True)
                    self.assertEqual((a.status,a.archive,a.work["attempts"],a.work["valid_completed"]),
                                     (b.status,b.archive,b.work["attempts"],b.work["valid_completed"]))

    def test_summary_rejects_changed_archive(self):
        row={"scenario_id":"tiny","policy":"ml","seed":7,"kind":"branches",
             "status":"COMPLETE","objectives":[[1,2]],"valid_completed":1,"attempts":2,
             "archive_digest":"a","elapsed_s":1.,"feature_s":.5,"hv":.7,"feasible":True,"overrun_s":0}
        a=dict(row,variant="original");b=dict(row,variant="optimized",elapsed_s=.5)
        self.assertEqual(summarize([a,b])[0]["median_runtime_ratio"],2)
        with self.assertRaises(RuntimeError):
            summarize([a,dict(b,archive_digest="changed")])

    @unittest.skipUnless(all(importlib.util.find_spec(k) is not None for k in ("torch","torch_geometric")),"optional graph dependencies")
    def test_shared_graph_template_parity(self):
        import torch
        from ship_layout.graph_learning import candidate_graph
        from ship_layout.learning_data import graph_features
        s=tiny(); ctx=FeatureContext(s); target="a"
        g=graph_features(s,[],target)
        for p,_,_ in ctx.domains[target]:
            a=candidate_graph(ctx,(),target,p)
            b=candidate_graph(ctx,(),target,p,state_graph=g)
            for key in ("x","edge_index","edge_attr","target_mask","tabular"):
                self.assertTrue(torch.equal(a[key],b[key]))


if __name__=="__main__":
    unittest.main()
