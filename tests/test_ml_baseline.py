import unittest
from ship_layout.tabular_features import FeatureContext,FEATURE_NAMES,heuristic
from ship_layout.ml_baseline import ranking_metrics,decision_metrics
from ship_layout.model import Placement
from test_reference import tiny


class MLTests(unittest.TestCase):
    def test_inference_features(self):
        s=tiny(); c=FeatureContext(s)
        p=Placement("a",0,0,1,1,(0,1))
        x=c.vector((),"a",p)
        self.assertEqual(len(x),len(FEATURE_NAMES))
        self.assertEqual(x,c.vector((),"a",p))
        self.assertTrue(all(isinstance(z,(float,int)) for z in x))
        self.assertEqual(len(set(FEATURE_NAMES)),len(FEATURE_NAMES))
        self.assertGreaterEqual(heuristic(x),0)
        with self.assertRaises(ValueError):
            c.vector((Placement("b",0,0,1,1,(0,1)),),"a",p)

    def test_ranking_and_ties(self):
        rows=[{"group":"g","family":"f","cost":c,"outcome":"FOUND"} for c in (.1,.2,.3)]
        self.assertEqual(ranking_metrics(rows,[1,2,3])["pairwise_accuracy"],1)
        self.assertEqual(ranking_metrics(rows,[3,2,1])["relative_regret"],1)
        self.assertEqual(ranking_metrics(rows,[0,0,0])["pairwise_accuracy"],.5)
        self.assertAlmostEqual(ranking_metrics(rows,[0,0,0])["top1_best_fraction"],1/3)

    def test_unknown_retained_in_decisions(self):
        rows=[{"group":"g","family":"f","cost":c,"outcome":o}
              for c,o in [(.1,"FOUND"),(None,"NO_COMPLETION"),(None,"UNKNOWN_BUDGET")]]
        m=decision_metrics(rows,[1,2,0])
        self.assertEqual(m["UNKNOWN_BUDGET"],1)
        self.assertEqual(m["FOUND"],0)


if __name__=="__main__":
    unittest.main()
