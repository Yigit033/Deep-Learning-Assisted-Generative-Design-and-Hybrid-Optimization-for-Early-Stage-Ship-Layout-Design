import importlib.util
import json
from pathlib import Path
import unittest
from ship_layout.metric_bridge import compile_design

@unittest.skipUnless(importlib.util.find_spec("shapely") is not None,"optional geometry dependency")
class MetricBridgeTests(unittest.TestCase):
    def raw(self):
        return json.loads(Path("examples/metric_civilian_demo.json").read_text())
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
