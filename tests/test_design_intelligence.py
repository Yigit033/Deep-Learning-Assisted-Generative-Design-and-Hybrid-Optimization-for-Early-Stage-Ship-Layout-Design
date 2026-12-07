import unittest,importlib.util,copy,json,hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from ship_layout.design_intelligence import DEFAULT,preferences,ObservedPool,footprint_distance,assess,build
from ship_layout.model import Placement
from ship_layout.engineering_comparison import tiny
from ship_layout.hybrid import solve_hybrid
HAS=importlib.util.find_spec("shapely") is not None
OPT=HAS and all(importlib.util.find_spec(k) is not None for k in ("pymoo","ezdxf"))
class IntelligenceTests(unittest.TestCase):
    def test_preferences_strict_and_normalized(self):
        p=copy.deepcopy(DEFAULT);self.assertAlmostEqual(sum(preferences(p)["weights"].values()),1.)
        for v in (float("nan"),-1,True):
            p=copy.deepcopy(DEFAULT);p["weights"]["relationship_access"]=v
            with self.assertRaises(ValueError):preferences(p)
        p=copy.deepcopy(DEFAULT);p["weights"]={k:0 for k in p["weights"]}
        with self.assertRaises(ValueError):preferences(p)
    def test_footprints_ignore_access_only(self):
        a=(Placement("a",0,0,2,2,(0,2)),)
        b=(Placement("a",0,0,2,2,(1,2)),)
        c=(Placement("a",1,0,2,2,(1,2)),)
        self.assertEqual(footprint_distance(a,b),{"footprint_distance":0.,"access_change_fraction":1.})
        self.assertAlmostEqual(footprint_distance(a,c)["footprint_distance"],2/3)
    def test_pool_bounded_order_independent(self):
        items=[((i,0),(Placement("a",i,0,1,1,(i,1)),),"local",0.) for i in range(20)]
        a=ObservedPool(3);b=ObservedPool(3)
        for v in items:a.add(*v)
        for v in reversed(items):b.add(*v)
        self.assertEqual(a.rows,b.rows);self.assertEqual(len(a.rows),3)
    @unittest.skipUnless(HAS,"optional geometry")
    def test_physical_area_and_path(self):
        c=tiny();a=solve_hybrid(c.scenario,"local",constraints=c,budget=10000).archive
        self.assertTrue(a);q,l=a[0];m=assess(c,l)
        self.assertEqual(m["objectives"],list(q))
        self.assertAlmostEqual(m["area"]["deck_m2"],9.)
        self.assertAlmostEqual(m["area"]["usable_m2"],6.)
        self.assertAlmostEqual(m["area"]["room_m2"],2.)
        self.assertAlmostEqual(m["area"]["unallocated_m2"],4.)
        self.assertAlmostEqual(sum(m["area"]["free_component_areas_m2"]),4.)
        self.assertAlmostEqual(m["access"]["weighted_mean_relationship_path_m"],q[0]*.5)
        self.assertTrue(all(0<=v<=1 for v in m["losses"].values()))
    @unittest.skipUnless(HAS,"optional geometry")
    def test_selection_and_empty(self):
        c=tiny();a=solve_hybrid(c.scenario,"local",constraints=c,budget=10000).archive
        pool=ObservedPool()
        for q,l in a:pool.add(q,l,"local",.1)
        r,ls=build(c,a,pool,DEFAULT)
        self.assertEqual(r["evaluated_count"],len(a));self.assertEqual(r["preferred_id"],r["alternatives"][0]["id"])
        self.assertTrue(all(v["footprint_distance"]>=.15-1e-12 for v in r["shortlist_distances"]))
        self.assertEqual(len(ls),len(a));self.assertIsNone(build(c,(),ObservedPool(),DEFAULT)[0]["preferred_id"])
    @unittest.skipUnless(OPT,"optional optimizer")
    def test_full_bundle_opt_in(self):
        from ship_layout.concept_project import run,VERSION
        c=tiny();raw=copy.deepcopy(c.raw);spec=copy.deepcopy(c.spec)
        raw["source_kind"]="declared_concept_design";spec["basis"]="declared_project_requirements"
        with TemporaryDirectory() as tmp:
            dest=Path(tmp)/"bundle";r=run({"version":VERSION,"design":raw,"requirements":spec},dest,2.,7,design_preferences=DEFAULT)
            intel=r["design_intelligence"];self.assertTrue(intel["shortlist_ids"])
            for v in intel["alternatives"]:
                if v["id"] in intel["shortlist_ids"]:self.assertTrue(v["exports"]["dxf_roundtrip_pass"])
            self.assertTrue((dest/"design-intelligence.html").is_file())
            self.assertEqual(intel,json.loads((dest/"design-intelligence.json").read_text()))
            for k,v in json.loads((dest/"manifest.json").read_text())["file_sha256"].items():self.assertEqual(hashlib.sha256((dest/k).read_bytes()).hexdigest(),v)
if __name__=="__main__":unittest.main()
