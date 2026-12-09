import unittest
from ship_layout.gap_multi import search
def face(id,x0,x1,y0,y1):
    return {"id":id,"z":0,"polygon":{"shell":[[x0,y0],[x1,y0],[x1,y1],[x0,y1],[x0,y0]],"holes":[]}}
class MultiTests(unittest.TestCase):
    def setUp(self):
        self.scan={"review_id":"r","sha256":"dxf","original_sha256":"src","faces":[face("a",0,4,0,3),face("l",-3,-.125,0,3),face("r",4.125,7,0,3)]}
        self.p={"review_id":"r","target_id":"a","scale":1,"region":[-4,-1,8,4],"scope":"QA","request":"QA","scale_ref":"QA","target_area_m2":15,"protected_ids":[],"rules":[],"donors":[{"id":i,"wall_gap_m":.125,"max_shift_m":1,"step_m":.25,"min_area_m2":5,"mobility_ref":"QA"} for i in ("l","r")]}
    def test_finite_multi(self):
        r=search(self.scan,self.p)
        self.assertEqual(r["status"],"CONDITIONAL_DRAFTS")
        self.assertEqual(r["grid_combinations"],25)
        self.assertEqual(r["alternatives"][0]["shifts_m"],[.5,.5])
        self.assertEqual(r["alternatives"][0]["after"][0]["metrics"]["area_m2"],15)
        self.assertFalse(r["optimization_eligible"])
        self.assertTrue(r["alternatives"][0]["overlay_roundtrip_passed"])
    def test_bounds_and_locks(self):
        self.scan["faces"].append(face("lock",4.2,4.3,1,2))
        r=search(self.scan,{**self.p,"protected_ids":["lock"],"target_area_m2":16})
        self.assertEqual(r["status"],"NO_CANDIDATE_ON_TESTED_GRID")
        with self.assertRaises(ValueError):search(self.scan,{**self.p,"review_id":"stale"})
        with self.assertRaises(ValueError):search(self.scan,{**self.p,"donors":[{**d,"step_m":.001} for d in self.p["donors"]]})

    def test_line_lock_and_pareto(self):
        self.scan["lines"]=[{"id":"door","z":0,"xy":[[4.4,1],[4.4,2]]}]
        lock={"line_id":"door","clearance_m":.05,"role":"access_route","basis":"QA only"}
        r=search(self.scan,{**self.p,"line_locks":[lock]})
        self.assertEqual(r["status"],"CONDITIONAL_DRAFTS")
        self.assertEqual(r["alternatives"][0]["shifts_m"],[1,0])
        self.assertTrue(r["alternatives"][0]["overlay_roundtrip_passed"])
