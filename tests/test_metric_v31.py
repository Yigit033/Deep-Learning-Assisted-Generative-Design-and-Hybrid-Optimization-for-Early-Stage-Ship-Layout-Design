import unittest
from random import Random
from ship_layout.model import Placement
from ship_layout.learning_data import diverse_actions
from ship_layout.metric_dataset_v31 import diagnosis

class SamplingTests(unittest.TestCase):
    def test_footprints_first_no_loss_when_full(self):
        items=[(Placement("a",x,0,2,2,(d,2)),0,0) for x in range(4) for d in range(x,x+2)]
        first=diverse_actions(items,4,Random(7))
        self.assertEqual(len({p.x for p,_,_ in first}),4)
        self.assertEqual(first,diverse_actions(items,4,Random(7)))
        self.assertEqual(set(diverse_actions(items,20,Random(7))),set(items))
    def test_diagnosis_keeps_failed_and_tied_groups(self):
        cases=[{"scenario":{"id":"x","rooms":[1,2,3]},"profile":0}]
        groups=[{"scenario_id":"x","split":"validation","actual_depth":1,
                 "actions":[{"action":{"x":0,"y":0,"w":1,"h":1},"label":{"outcome":o,"cost_numerator":c}} for o,c in labs]}
                for labs in [[("NO_COMPLETION",None)],[("FOUND",2)],[("FOUND",2),("FOUND",2)],[("FOUND",2),("FOUND",3)]]]
        r=next(iter(diagnosis(cases,groups).values()))
        self.assertEqual([r[k] for k in ("groups","zero_found","one_found","tied_found_only","informative")],[4,1,1,1,1])
    def test_forward_profile_metadata_and_exact_replay(self):
        import importlib.util
        if importlib.util.find_spec("shapely") is None:self.skipTest("optional geometry")
        from ship_layout.engineering_comparison import tiny
        from ship_layout.learning_data import action_groups
        from ship_layout.metric_dataset import replay
        from ship_layout.tabular_features import FeatureContext
        c=tiny();s=c.scenario
        groups=action_groups(s,7,3,4,40,profile="forward_diverse",constraints=c)
        self.assertTrue(groups)
        for g in groups:
            self.assertIsInstance(g["rollout_seed"],int)
            self.assertEqual(g["sampling_profile"],"forward_diverse")
            self.assertEqual(g["actual_depth"],len(g["partial"]))
            g["split"]="train"
        self.assertGreater(replay({s.id:(c,FeatureContext(s,c.accepts))},groups)["replayed_actions"],0)
if __name__=="__main__":unittest.main()

