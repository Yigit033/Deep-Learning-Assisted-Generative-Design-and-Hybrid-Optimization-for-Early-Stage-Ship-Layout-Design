import copy
import hashlib
import tempfile
import unittest
from pathlib import Path
from ship_layout.dataset_cases import make_cases,audit_splits,family
from ship_layout.dataset import build,save,audit_labels
from ship_layout.learning_data import action_groups
from ship_layout.model import parse_scenario
from test_reference import tiny


class DatasetTests(unittest.TestCase):
    def test_grouped_splits_and_ood(self):
        a=make_cases(12,2,17)
        self.assertEqual(a,make_cases(12,2,17))
        self.assertEqual(audit_splits(a),{"families":12,"geometries":12,"scenarios":24})
        self.assertEqual({r["split"] for r in a},{"train","validation","test","ood"})
        broken=copy.deepcopy(a)
        broken[1]["split"]="test" if broken[0]["split"]!="test" else "train"
        with self.assertRaises(ValueError):
            audit_splits(broken)
        for i in range(96):
            parse_scenario(family(i,17))

    def test_actions_and_features(self):
        s=tiny()
        groups=action_groups(s,3,3,5,100)
        self.assertTrue(groups)
        self.assertEqual(groups,action_groups(s,3,3,5,100))
        for g in groups:
            self.assertEqual(len(g["graph"]["node_features"]),2)
            self.assertNotIn("label",g["graph"])
            self.assertTrue(all(len(a["action_features"])==6 for a in g["actions"]))
            self.assertTrue(all(a["label"]["outcome"]=="FOUND" for a in g["actions"]))

    def test_dataset_determinism_and_audit(self):
        a=build(6,1,42,2,3,30,100)
        b=build(6,1,42,2,3,30,100)
        self.assertEqual(a,b)
        self.assertGreater(a["manifest"]["counts"]["actions"],0)
        self.assertEqual(audit_labels(a["cases"],a["groups"]),a["manifest"]["counts"]["labels"])
        tampered=copy.deepcopy(a["groups"])
        found=next(x for g in tampered for x in g["actions"] if x["label"]["outcome"]=="FOUND")
        found["label"]["best_objectives"][0]+=1
        with self.assertRaises(ValueError):
            audit_labels(a["cases"],tampered)

    def test_manifest(self):
        data=build(6,1,42,1,2,20,80)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            m=save(data,p)
            self.assertEqual(m["content_sha256"],save(data,p)["content_sha256"])
            self.assertEqual(len(m["file_sha256"]),9)
            for name,digest in m["file_sha256"].items():
                self.assertEqual(hashlib.sha256((p/name).read_bytes()).hexdigest(),digest)


if __name__=="__main__":
    unittest.main()
