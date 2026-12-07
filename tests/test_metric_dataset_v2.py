import importlib.util
import unittest
from ship_layout.metric_dataset_v2 import root,generate,assign,NEAR,budget_probe
from ship_layout.metric_dataset import audit_splits
from ship_layout.dataset_quality import _similarity
from ship_layout.learning_data import action_groups
from ship_layout.tabular_features import FeatureContext

@unittest.skipUnless(importlib.util.find_spec("shapely") is not None,"optional metric geometry")
class MetricV2Tests(unittest.TestCase):
    def test_default_witness_and_split(self):
        rows=generate(2026,1)
        self.assertEqual(len(rows),36)
        cases=[r for r,c in rows]
        self.assertTrue(all(r["witness_verified"] for r in cases))
        self.assertEqual({r["profile"] for r in cases},{0,1,2,3})
        self.assertGreaterEqual(len({r["requirements"]["corridor_min_width_m"] for r in cases}),2)
        audit_splits(cases)
        for i,a in enumerate(cases):
            for b in cases[i+1:]:
                if a["split"]!=b["split"]:self.assertLess(_similarity(a["scenario"],b["scenario"]),NEAR)
    def test_determinism_and_component_lock(self):
        a,_=root(0,0,2026);b,_=root(0,1,2026)
        self.assertEqual(a,root(0,0,2026)[0])
        self.assertEqual(a["family_id"],b["family_id"])
        self.assertEqual(a["scenario"]["blocked"],b["scenario"]["blocked"])
        self.assertNotEqual(a["scenario"]["id"],b["scenario"]["id"])
        cases=[root(i,0,2026)[0] for i in range(36)]
        alloc=assign(cases)
        self.assertEqual(alloc,assign(cases))
    def test_doubled_budget_monotonic(self):
        r,c=root(0,0,2026);ctx=FeatureContext(c.scenario,c.accepts)
        gs=action_groups(c.scenario,7,groups=2,actions=3,budget=10,profile="stratified",constraints=c)
        for g in gs:g["split"]="train"
        out=budget_probe(gs,{c.scenario.id:(c,ctx)},2)
        self.assertGreater(out["actions"],0)
if __name__=="__main__":unittest.main()
