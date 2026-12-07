import copy
import importlib.util
import json
from pathlib import Path
import unittest
from ship_layout.engineering import compile_engineering,domain_counts
from ship_layout.hybrid import solve_hybrid
from ship_layout.search import _domain
from ship_layout.tabular_features import FeatureContext,IncrementalFeatureContext

@unittest.skipUnless(importlib.util.find_spec("shapely") is not None,"optional geometry dependency")
class EngineeringTests(unittest.TestCase):
    def load(self):
        return json.loads(Path("examples/engineering_deck.json").read_text(encoding="utf-8"))
    def test_filtered_search_and_independent_audit(self):
        a=self.load();c=compile_engineering(a["design"],a["requirements"])
        counts=domain_counts(c)
        self.assertTrue(all(v["admitted"]>0 for v in counts.values()))
        self.assertTrue(any(v["rejected"]>0 for v in counts.values()))
        r=solve_hybrid(c.scenario,"local",budget=1000,optimized=True,constraints=c)
        self.assertTrue(r.archive)
        for _,layout in r.archive:self.assertTrue(c.validate(layout)["engineering_pass"])
    def test_impossible_domain_is_exact(self):
        a=self.load();a["requirements"]["rooms"]["cabin_a"]["min_contact_m"]=20
        c=compile_engineering(a["design"],a["requirements"])
        r=solve_hybrid(c.scenario,"local",constraints=c,budget=10)
        self.assertEqual((r.status,r.archive,r.work["attempts"]),("COMPLETE",(),0))
    def test_width_and_basis_fail_closed(self):
        a=self.load();a["requirements"]["corridor_min_width_m"]=1.5
        with self.assertRaises(ValueError):compile_engineering(a["design"],a["requirements"])
        a=self.load();a["requirements"]["basis"]="class_approved"
        with self.assertRaises(ValueError):compile_engineering(a["design"],a["requirements"])
    def test_independent_audit_rejects_unconstrained_layout(self):
        a=self.load();c=compile_engineering(a["design"],a["requirements"])
        r=solve_hybrid(c.scenario,"local",budget=1000,optimized=True,constraints=c)
        self.assertTrue(r.archive)
        # Force an impossible path/contact in a separate program; validate
        # an otherwise identical grid scenario and previously valid layout.
        b=copy.deepcopy(a["requirements"]);b["rooms"]["cabin_a"]["min_contact_m"]=20
        bad=compile_engineering(a["design"],b)
        with self.assertRaises(RuntimeError):bad.validate(r.archive[0][1])
    def test_features_preserve_filtered_domain_semantics(self):
        a=self.load();c=compile_engineering(a["design"],a["requirements"])
        f=FeatureContext(c.scenario,c.accepts);g=IncrementalFeatureContext(c.scenario,c.accepts)
        target=min(f.domains,key=lambda k:len(f.domains[k]))
        p=f.domains[target][0][0]
        g.bind((),target,g.domains,lambda:None)
        self.assertEqual(f.vector((),target,p),g.vector((),target,p))
        self.assertTrue(all(c.accepts(v[0]) for d in f.domains.values() for v in d))
if __name__=="__main__":unittest.main()
