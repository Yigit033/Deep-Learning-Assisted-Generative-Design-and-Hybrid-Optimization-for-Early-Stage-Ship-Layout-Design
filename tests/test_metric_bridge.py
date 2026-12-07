import importlib.util
import json
from pathlib import Path
import unittest
from ship_layout.metric_bridge import compile_design,validate_metric
from ship_layout.hybrid import solve_hybrid
from ship_layout.design_preview import svg
from ship_layout.metrics import archive_metrics

@unittest.skipUnless(importlib.util.find_spec("shapely") is not None,"optional geometry dependency")
class MetricBridgeTests(unittest.TestCase):
    def raw(self):
        return json.loads(Path("examples/metric_civilian_demo.json").read_text())
    def test_conservative_grid_and_actual_solver(self):
        raw=self.raw();s,m=compile_design(raw)
        self.assertGreater(m["discarded_usable_area_m2"],0)
        self.assertLessEqual(m["available_grid_area_m2"],m["available_continuous_area_m2"])
        r=solve_hybrid(s,"local",budget=500,seed=7)
        self.assertTrue(r.archive)
        self.assertTrue(archive_metrics(s,r.archive)["has_feasible"])
        for _,layout in r.archive:
            self.assertTrue(validate_metric(raw,s,m["origin_m"],layout)["metric_geometry_pass"])
        self.assertIn("SYNTHETIC RESEARCH DEMO",svg(s,r.archive,"test",raw,m))
    def test_no_real_admission(self):
        raw=self.raw();raw["source_kind"]="cad_candidate"
        with self.assertRaises(ValueError):compile_design(raw)
    def test_invalid_shape_and_access(self):
        raw=self.raw();raw["rooms"][0]["shapes_m"]=[[3.1,3]]
        with self.assertRaises(ValueError):compile_design(raw)
        raw=self.raw();raw["access_points_m"]=[[.25,.25]]
        with self.assertRaises(ValueError):compile_design(raw)
if __name__=="__main__":
    unittest.main()
