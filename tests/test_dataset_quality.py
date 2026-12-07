import copy
import unittest
from ship_layout.dataset import build_from_cases,audit_labels
from ship_layout.dataset_cases_v2 import make_cases_v2
from ship_layout.dataset_quality import geometry_audit,ranking_stats,replay_audit
from ship_layout.model import parse_scenario
from ship_layout.learning_data import action_groups


class DatasetQualityTests(unittest.TestCase):
    def test_families_and_template_split(self):
        cases=make_cases_v2(2,2026)
        self.assertEqual(len(cases),96)
        self.assertEqual(cases,make_cases_v2(2,2026))
        self.assertEqual(len({r["family_id"] for r in cases}),48)
        self.assertEqual({r["topology"] for r in cases if r["split"]=="ood"},{"bent"})
        self.assertEqual({r["topology"] for r in cases if r["split"]!="ood"},{"straight"})
        audit=geometry_audit(cases)
        self.assertEqual(audit["cross_split_template_collisions"],0)
        self.assertEqual(audit["cross_split_reflection_collisions"],0)
        self.assertTrue(0<=audit["max_id_similarity"]<=1)
        bad=copy.deepcopy(cases)
        bad[1]["split"]="test" if bad[0]["split"]!="test" else "train"
        with self.assertRaises(ValueError):
            geometry_audit(bad)

    def test_ranking_stats(self):
        def action(outcome,cost):
            return {"label":{"outcome":outcome,"cost_numerator":cost}}
        s=ranking_stats([{"actions":[action("FOUND",1),action("FOUND",2),action("FOUND",2),
                                     action("UNKNOWN_BUDGET",None),action("NO_COMPLETION",None)]}])
        self.assertEqual(s["informative_groups"],1)
        self.assertEqual(s["strict_ranking_pairs"],2)
        self.assertEqual(s["tied_pairs"],1)
        self.assertAlmostEqual(s["unknown_fraction"],.2)
        self.assertAlmostEqual(s["no_completion_fraction"],.25)

    def test_replay_and_feature_integrity(self):
        all_cases=make_cases_v2(1,42)
        cases=[next(r for r in all_cases if r["split"]==split) for split in ("train","validation","test")]
        data=build_from_cases(cases,42,2,3,60,100,profile="stratified")
        self.assertTrue(data["groups"])
        self.assertGreater(replay_audit(cases,data["groups"],1)["replayed_actions"],0)
        bad=copy.deepcopy(data["groups"])
        bad[0]["graph"]["node_features"][0][0]+=1
        with self.assertRaises(ValueError):
            audit_labels(cases,bad)
        bad=copy.deepcopy(data["groups"])
        bad[0]["actions"][0]["action_features"][0]+=1
        with self.assertRaises(ValueError):
            audit_labels(cases,bad)


if __name__=="__main__":
    unittest.main()
