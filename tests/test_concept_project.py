import unittest,importlib.util,json
from pathlib import Path
from tempfile import TemporaryDirectory
from ship_layout.adaptive_policy import diverse_partition,AdaptiveConfig
from ship_layout.model import Placement
from ship_layout.concept_project import compile_project,generate
HAS=all(importlib.util.find_spec(k) is not None for k in ("shapely","ezdxf"))
OPT=HAS and importlib.util.find_spec("pymoo") is not None

class ConceptTests(unittest.TestCase):
    def test_diverse_partition_preserves_every_candidate(self):
        items=[(Placement("a",x,0,1,1,(x,d)),0,0) for x in range(12) for d in (1,2)]
        a,b=diverse_partition(items,4)
        self.assertEqual(len(a),4)
        self.assertEqual(set(a+b),set(items))
        self.assertEqual((a[0][0].x,a[-1][0].x),(0,11))
        self.assertEqual(len(a+b),len(items))
    @unittest.skipUnless(HAS,"optional geometry")
    def test_declared_scope_and_capacity(self):
        p=json.loads(Path("examples/concept_project_10.json").read_text())
        c=compile_project(p);self.assertEqual(len(c.scenario.rooms),10)
        self.assertGreater(c.mapping["available_continuous_area_m2"],0)
        p["design"]["source_kind"]="real_vessel"
        with self.assertRaises(ValueError):compile_project(p)
    @unittest.skipUnless(HAS,"optional geometry")
    def test_export_actual_metric_roundtrip(self):
        from ship_layout.engineering_comparison import tiny
        from ship_layout.hybrid import solve_hybrid
        from ship_layout.concept_export import export_design
        c=tiny();r=solve_hybrid(c.scenario,"local",constraints=c,budget=5000)
        self.assertTrue(r.archive)
        with TemporaryDirectory() as tmp:
            result=export_design(c,r.archive[0][1],Path(tmp),"actual")
            self.assertTrue(result["dxf_roundtrip_pass"])
            self.assertTrue((Path(tmp)/"actual.svg").exists())
    @unittest.skipUnless(HAS,"optional geometry")
    def test_early_learned_order_keeps_exact_front(self):
        from ship_layout.engineering_comparison import tiny
        from ship_layout.hybrid import solve_hybrid
        c=tiny();seen=[]
        def rank(ctx,partial,target,candidates,check):
            seen.append(len(partial));return [-p.x for p in candidates],0.,0.
        r=solve_hybrid(c.scenario,"ml",ranker=rank,seconds=10,optimized=True,budget=100000,
                       constraints=c,adaptive=AdaptiveConfig(local_first=False,diverse_shortlist=True))
        b=solve_hybrid(c.scenario,"local",budget=100000,constraints=c)
        self.assertIn(0,seen);self.assertEqual(r.status,"COMPLETE")
        self.assertEqual([q for q,_ in r.archive],[q for q,_ in b.archive])
        self.assertEqual(r.work["valid_completed"],b.work["valid_completed"])
    @unittest.skipUnless(OPT,"optional optimizer")
    def test_product_pipeline(self):
        from ship_layout.concept_project import run,VERSION
        from ship_layout.engineering_comparison import tiny
        import hashlib
        c=tiny();raw=c.raw;spec=c.spec
        raw["source_kind"]="declared_concept_design";spec["basis"]="declared_project_requirements"
        with TemporaryDirectory() as tmp:
            dest=Path(tmp)/"bundle"
            r=run({"version":VERSION,"design":raw,"requirements":spec},dest,2.,7)
            self.assertTrue(r["designs"])
            self.assertEqual(r["status"],"FEASIBLE_ALTERNATIVES")
            self.assertTrue(all(x["audit"]["engineering_pass"] and x["exports"]["dxf_roundtrip_pass"] for x in r["designs"]))
            self.assertTrue(all(x["elapsed_s"]<=2 for x in r["events"]))
            m=json.loads((dest/"manifest.json").read_text())
            for k,v in m["file_sha256"].items():self.assertEqual(hashlib.sha256((dest/k).read_bytes()).hexdigest(),v)
if __name__=="__main__":unittest.main()
