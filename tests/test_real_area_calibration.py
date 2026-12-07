import importlib.util
import unittest
from ship_layout.real_area_calibration import shapes,scenario,ROOM_IDS
from ship_layout.metric_dataset_v3 import generate
from ship_layout.metric_dataset import audit_splits

HAS=importlib.util.find_spec("shapely") is not None
class CalibrationTests(unittest.TestCase):
    def test_shape_bounds(self):
        for a in (2,8.5,9.3,10.5,11.7,12,13.8):
            for d in (3.5,4.):
                for w,h in shapes(a,d):
                    self.assertGreaterEqual(w*h,a)
                    self.assertLessEqual(w*h,a*1.10+1e-9)
                    self.assertLessEqual(h,d)
    @unittest.skipUnless(HAS,"optional metric geometry")
    def test_all_surrogates_are_synthetic_and_feasible(self):
        # Synthetic unit fixture, not source acquisition.
        obs={"breadth_upper_bound_m":9.6,"length_upper_bound_m":33.9,
             "observations":[{"room_id":r,"observed_area_m2":a} for r,a in zip(ROOM_IDS,(13.8,12,2,11.7,10.5,9.3,8.5))]}
        for i in range(12):
            c,r=scenario(obs,i)
            self.assertTrue(r["witness_verified"])
            self.assertFalse(r["real_geometry"])
            self.assertLessEqual(r["max_witness_relative_area_excess"],.1+1e-9)
            self.assertEqual(c.raw["source_kind"],"synthetic_design_demo")
    @unittest.skipUnless(HAS,"optional metric geometry")
    def test_scaled_generator_is_grouped(self):
        rows=generate(42026,1);cases=[r for r,c in rows]
        self.assertEqual(len(cases),72)
        self.assertEqual(len({r["family_id"] for r in cases}),72)
        audit=audit_splits(cases)
        self.assertEqual(audit["id_near_pairs"],0)
        self.assertEqual({r["split"] for r in cases},{"train","validation","test","ood"})
if __name__=="__main__":unittest.main()
