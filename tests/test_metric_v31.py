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
if __name__=="__main__":unittest.main()
