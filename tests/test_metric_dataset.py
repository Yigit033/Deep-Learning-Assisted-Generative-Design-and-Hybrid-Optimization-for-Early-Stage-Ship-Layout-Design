import importlib.util
import unittest
from ship_layout.metric_dataset import generate,family,audit_splits,replay,FEATURE_VERSION
from ship_layout.learning_data import action_groups,decode_placement
from ship_layout.tabular_features import FeatureContext
from ship_layout.dataset import audit_labels

@unittest.skipUnless(importlib.util.find_spec("shapely") is not None,"optional metric geometry")
class MetricDatasetTests(unittest.TestCase):
    def test_witnesses_and_split(self):
        rows=generate(2026,2)
        self.assertEqual(len(rows),48)
        self.assertEqual(len({r["family_id"] for r,c in rows}),24)
        self.assertTrue(all(r["witness_verified"] for r,c in rows))
        audit=audit_splits([r for r,c in rows])
        self.assertEqual(audit["cross_split_reflection_collisions"],0)
        self.assertEqual(audit["template_groups"],12)
    def test_deterministic_and_leakage_rejection(self):
        a,_=family(0,0,0,2026);b,_=family(0,0,0,2026)
        self.assertEqual(a,b)
        b,_=family(0,0,1,2026);b["split"]="test"
        with self.assertRaises(ValueError):audit_splits([a,b])
    def test_label_replay_and_certificate(self):
        r,c=family(0,0,0,2026);s=c.scenario;ctx=FeatureContext(s,c.accepts)
        groups=action_groups(s,7,groups=2,actions=3,budget=10,profile="stratified",constraints=c)
        self.assertTrue(groups)
        for g in groups:
            g.update(family_id=r["family_id"],split=r["split"],scenario_sha256=r["scenario_sha256"])
            for a in g["actions"]:
                p=decode_placement(a["action"])
                self.assertIn(p,ctx.by_p)
                self.assertEqual(len(ctx.vector(tuple(decode_placement(q) for q in g["partial"]),g["target"],p)),26)
        self.assertGreater(sum(audit_labels([r],groups).values()),0)
        self.assertGreater(replay({s.id:(c,ctx)},groups,1)["replayed_actions"],0)
if __name__=="__main__":unittest.main()
