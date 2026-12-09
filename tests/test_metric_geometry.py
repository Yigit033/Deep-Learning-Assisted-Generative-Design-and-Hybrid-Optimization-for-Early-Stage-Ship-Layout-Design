import importlib.util
import unittest
from ship_layout.metric_geometry import calibrate,audit_deck

HAS_SHAPELY=importlib.util.find_spec("shapely") is not None

def anchors():
    return [{"start":[0,0],"end":[10000,0],"length_m":10.,"source_ref":"fixture-x"},
            {"start":[0,0],"end":[0,5000],"length_m":5.,"source_ref":"fixture-y"}]

def rect(x,y,w,h):
    return {"shell":[[x,y],[x+w,y],[x+w,y+h],[x,y+h],[x,y]],"holes":[]}

def feature(id,x,y,w,h):
    return {"id":id,"source_ref":"synthetic-fixture","polygon":rect(x,y,w,h)}

class CalibrationTests(unittest.TestCase):
    def test_scale_and_axis(self):
        f=calibrate(anchors(),[0,0],[0,1])
        self.assertEqual(f.meters_per_unit,.001)
        self.assertEqual(f.transform((0,5000)),(5.,0.))
    def test_reject_unreliable_reference(self):
        a=anchors();a[1]["length_m"]=6
        with self.assertRaises(ValueError):calibrate(a,[0,0],[1,0])
        a=anchors();a[1]["end"]=[5000,0]
        with self.assertRaises(ValueError):calibrate(a,[0,0],[1,0])
        with self.assertRaises(ValueError):calibrate(anchors()[:1],[0,0],[1,0])

@unittest.skipUnless(HAS_SHAPELY,"optional metric geometry dependency")
class MetricTests(unittest.TestCase):
    def deck(self):
        return {"units":"m","frame":"local_xy_right_handed","source_kind":"synthetic_fixture",
                "boundary":feature("deck",0,0,10,5),"spaces":[feature("room",0,0,3,2)],
                "circulation":[feature("corridor",0,2,10,1)],"exclusions":[]}
    def test_consistent_geometry(self):
        r=audit_deck(self.deck())
        self.assertTrue(r["geometry_consistent"])
        self.assertEqual(r["boundary_area_m2"],50)
        self.assertEqual(r["unassigned_area_m2"],34)
        self.assertFalse(r["training_eligible"])
    def test_overlap_and_outside(self):
        d=self.deck();d["spaces"].append(feature("bad",2,0,10,2))
        codes={x["code"] for x in audit_deck(d)["issues"]}
        self.assertEqual(codes,{"OUTSIDE_BOUNDARY","OVERLAP"})
    def test_hole_and_invalid_ring(self):
        d=self.deck();d["boundary"]["polygon"]["holes"]=[rect(1,1,1,1)["shell"]]
        self.assertIn("OUTSIDE_BOUNDARY",{x["code"] for x in audit_deck(d)["issues"]})
        d=self.deck();d["spaces"][0]["polygon"]["shell"]=[[0,0],[2,2],[0,2],[2,0],[0,0]]
        with self.assertRaises(ValueError):audit_deck(d)
    def test_area_mismatch_and_duplicates(self):
        d=self.deck();d["spaces"][0]["observed_area_m2"]=10
        self.assertEqual(audit_deck(d)["issues"][0]["code"],"AREA_REVIEW")
        d["spaces"].append(d["spaces"][0])
        with self.assertRaises(ValueError):audit_deck(d)

if __name__=="__main__":
    unittest.main()
