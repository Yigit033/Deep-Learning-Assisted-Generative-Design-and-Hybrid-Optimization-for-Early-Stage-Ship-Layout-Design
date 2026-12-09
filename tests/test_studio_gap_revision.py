import unittest
from ship_layout.gap_revision import revise
def face(id,x0,x1,y0=0,y1=3):
    return {"id":id,"z":0,"polygon":{"shell":[[x0,y0],[x1,y0],[x1,y1],[x0,y1],[x0,y0]],"holes":[]}}
class RevisionTests(unittest.TestCase):
    def setUp(self):
        self.scan={"review_id":"review","sha256":"a","original_sha256":"b","faces":[face("a",0,2),face("b",2.125,5.125)]}
        self.p={"review_id":"review","target_id":"a","donor_id":"b","scale":1,"region":[0,0,6,4],"scope":"QA","request":"QA only","mobility_ref":"QA only","scale_ref":"QA only","wall_gap_m":.125,"max_shift_m":1,"step_m":.25,"shift_m":.5,"mode":"search","target_area_m2":7,"donor_min_area_m2":7,"protected_ids":[],"rules":[]}
    def test_search_and_overlay(self):
        r=revise(self.scan,self.p)
        self.assertEqual(r["status"],"CONDITIONAL_DRAFT")
        self.assertEqual(r["shift_m"],.5)
        self.assertEqual(r["after"][0]["metrics"]["area_m2"],7.5)
        self.assertEqual(r["after"][1]["metrics"]["area_m2"],7.5)
        self.assertTrue(r["overlay_roundtrip_passed"])
        self.assertFalse(r["engineering_approved"])
        self.assertFalse(r["optimization_eligible"])
    def test_preview_and_no_candidate(self):
        self.assertEqual(revise(self.scan,{**self.p,"mode":"preview","shift_m":.25})["status"],"PREVIEW_REQUIREMENTS_NOT_MET")
        r=revise(self.scan,{**self.p,"target_area_m2":100})
        self.assertEqual(r["status"],"NO_CANDIDATE_ON_TESTED_GRID")
        self.assertNotIn("overlay_dxf",r)
    def test_fail_closed(self):
        for change in ({"review_id":"stale"},{"target_id":"missing"},{"wall_gap_m":0},{"region":[0,0,2,2]},{"mobility_ref":""},{"donor_id":"a"},{"step_m":.0001}):
            with self.subTest(change=change),self.assertRaises(ValueError):revise(self.scan,{**self.p,**change})
        self.scan["faces"].append(face("p",2.25,2.5,1,2))
        self.assertEqual(revise(self.scan,{**self.p,"protected_ids":["p"]})["status"],"NO_CANDIDATE_ON_TESTED_GRID")
    def test_partial_and_overlapping_pairs(self):
        for b in (face("b",2.125,5.125,1,3),face("b",1,5)):
            with self.assertRaises(ValueError):revise({**self.scan,"faces":[self.scan["faces"][0],b]},self.p)
    def test_unknown_rule_blocks_search(self):
        rule={"id":"r","face_id":"a","kind":"class","metric":"min_area_m2","limit":4,"source":"","edition":"","clause":"","owner":"","applicability":"unknown","basis":"","mandatory":True}
        with self.assertRaises(ValueError):revise(self.scan,{**self.p,"rules":[rule]})
