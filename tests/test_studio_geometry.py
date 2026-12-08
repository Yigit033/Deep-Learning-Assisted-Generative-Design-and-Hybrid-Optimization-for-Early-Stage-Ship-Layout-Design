import unittest,importlib.util
from ship_layout.studio_service import corridor_union,APIError
from ship_layout.engineering_comparison import rect
HAS=importlib.util.find_spec("shapely") is not None
class StudioGeometryTests(unittest.TestCase):
    @unittest.skipUnless(HAS,"optional geometry")
    def test_exact_union_and_disconnected_rejection(self):
        from ship_layout.metric_geometry import polygon
        g=corridor_union({"segments":[rect(0,0,8,2),rect(3,0,2,6)]})
        self.assertAlmostEqual(polygon(g).area,24.)
        with self.assertRaises(APIError):corridor_union({"segments":[rect(0,0,2,2),rect(4,4,2,2)]})
    def test_invalid_request(self):
        for p in ({},{"segments":[]},{"segments":[{}]*65}):
            with self.assertRaises(APIError):corridor_union(p)
