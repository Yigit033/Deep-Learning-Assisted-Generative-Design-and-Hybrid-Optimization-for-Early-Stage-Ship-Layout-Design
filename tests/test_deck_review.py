import importlib.util
import unittest
from ship_layout.deck_review import dimension_evidence,verify_trace
from ship_layout.real_sources import REVISION,ASSETS

HAS_CAD=all(importlib.util.find_spec(x) is not None for x in ("shapely","ezdxf"))

class EvidenceTests(unittest.TestCase):
    def test_numeric_dimension_is_only_hypothesis(self):
        rows=[{"handle":"a","text":"5000","native_span":5000.,"endpoints":[[0,0],[5000,0]]},
              {"handle":"b","text":"<>","native_span":5000.},
              {"handle":"c","text":"5m","native_span":5000.}]
        e=dimension_evidence(rows)
        self.assertEqual(len(e),1)
        self.assertEqual(e[0]["relative_error"],0.)

@unittest.skipUnless(HAS_CAD,"optional CAD dependencies")
class TraceTests(unittest.TestCase):
    def example(self):
        def rect(x,y,w,h):
            return {"shell":[[x,y],[x+w,y],[x+w,y+h],[x,y+h],[x,y]],"holes":[]}
        packet={"source":{},"linework":[{"id":"edge","xy":[[0,0],[10000,0],[10000,5000],[0,5000],[0,0]]}],
                "selected_inventory":[{"id":"row","name":"Test","observed_area_m2":6.}]}
        def feature(id,x,y,w,h):
            return {"id":id,"source_ref":["edge"],"polygon":rect(x,y,w,h)}
        space=feature("room",0,0,3000,2000);space["metadata_row"]="row"
        trace={"revision":REVISION,"git_blob":ASSETS["ga_dxf"].git_blob,"deck":"1-Deck",
               "view_bounds":[-1,-1,10001,5001],"origin":[0,0],"axis_point":[10000,0],
               "anchors":[{"start":[0,0],"end":[10000,0],"length_m":10.,"source_ref":"test x"},
                          {"start":[0,0],"end":[0,5000],"length_m":5.,"source_ref":"test y"}],
               "boundary":feature("deck",0,0,10000,5000),"spaces":[space],
               "circulation":[feature("hall",0,2000,10000,1000)],"exclusions":[],"unmapped_inventory":[]}
        return packet,trace
    def test_trace_is_not_approval(self):
        p,t=self.example();r=verify_trace(p,t)
        self.assertTrue(r["audit"]["geometry_consistent"])
        self.assertFalse(r["training_eligible"])
        self.assertFalse(r["calibration"]["reviewed"])
        self.assertEqual(r["audit"]["boundary_area_m2"],50.)
    def test_reject_bad_anchor_and_missing_disposition(self):
        p,t=self.example();t["anchors"][0]["end"]=[5000,1000]
        with self.assertRaises(ValueError):verify_trace(p,t)
        p,t=self.example();p["selected_inventory"].append({"id":"missing"})
        with self.assertRaises(ValueError):verify_trace(p,t)
    def test_reject_inconsistent_documented_scale(self):
        p,t=self.example()
        t["anchors"][0]["length_m"]=100.
        t["anchors"][1]["length_m"]=50.
        with self.assertRaises(ValueError):verify_trace(p,t)

if __name__=="__main__":
    unittest.main()
