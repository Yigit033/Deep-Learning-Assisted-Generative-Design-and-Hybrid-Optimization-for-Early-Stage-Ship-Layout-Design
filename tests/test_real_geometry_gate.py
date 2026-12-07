import unittest,importlib.util
from ship_layout.real_geometry_gate import boundary_support,reference_readiness
HAS=importlib.util.find_spec("shapely") is not None

class RealGeometryEvidenceTests(unittest.TestCase):
    @unittest.skipUnless(HAS,"optional geometry")
    def test_unrelated_line_reference_cannot_validate_polygon(self):
        spec={"shell":[[0,0],[3000,0],[3000,2000],[0,2000],[0,0]],"holes":[]}
        lines={"actual":{"xy":spec["shell"]},"unrelated":{"xy":[[0,0],[10000,0]]}}
        self.assertTrue(boundary_support(spec,["actual"],lines,.001)["supported"])
        self.assertFalse(boundary_support(spec,["unrelated"],lines,.001)["supported"])
        with self.assertRaises(ValueError):boundary_support(spec,["absent"],lines,.001)
    @unittest.skipUnless(HAS,"optional geometry")
    def test_hole_boundary_also_requires_support(self):
        spec={"shell":[[0,0],[5000,0],[5000,5000],[0,5000],[0,0]],
              "holes":[[[1000,1000],[2000,1000],[2000,2000],[1000,2000],[1000,1000]]]}
        lines={"outer":{"xy":spec["shell"]},"hole":{"xy":spec["holes"][0]}}
        self.assertFalse(boundary_support(spec,["outer"],lines,.001)["supported"])
        self.assertTrue(boundary_support(spec,["outer","hole"],lines,.001)["supported"])
    def test_registry_cannot_self_approve(self):
        r=reference_readiness({"sources":[{"id":"gunnerus","status":"acquired_previous","license":"CC BY-NC","metric_review":True,"training_allowed":True}]})
        self.assertEqual(r["reviewed_metric_decks"],0)
        self.assertFalse(r["independent_real_benchmark_ready"])
if __name__=="__main__":unittest.main()
