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

    def test_http_source_bound_end_to_end(self):
        import ezdxf,json,threading
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from urllib.request import Request,urlopen
        from urllib.error import HTTPError
        from ship_layout.studio_service import Studio,StudioHTTP
        with TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/"qa.dxf"
            doc=ezdxf.new("R2010");doc.units=6;m=doc.modelspace()
            for id,x0,x1 in (("GALLEY",0,2),("MESS",2.125,5.125)):
                pts=face(id,x0,x1)["polygon"]["shell"]
                for a,b in zip(pts,pts[1:]):m.add_line(a,b,dxfattribs={"layer":"WALL"})
                m.add_text(id,dxfattribs={"insert":((x0+x1)/2,1)})
            doc.saveas(path)
            original=path.read_bytes()
            studio=Studio(root/"jobs");server=StudioHTTP(studio,0);thread=threading.Thread(target=server.serve_forever);thread.start()
            base="http://"+server.authority+"/api/v1/cad/"
            def call(route,data,content_type):
                h={"Content-Type":content_type,"X-Studio-Token":server.token}
                with urlopen(Request(base+route,data=data,headers=h),timeout=90) as response:return json.load(response)
            try:
                scan=call("gap-review",original,"application/octet-stream")
                by_label={l["handle"]:l["text"] for l in scan["labels"]}
                ids={by_label[f["label_candidates"][0]]:f["id"] for f in scan["faces"] if len(f["label_candidates"])==1}
                p={**self.p,"review_id":scan["review_id"],"target_id":ids["GALLEY"],"donor_id":ids["MESS"]}
                r=call("partition-draft",json.dumps(p).encode(),"application/json")
                self.assertEqual(r["shift_m"],.5)
                self.assertEqual(r["source_sha256"],scan["original_sha256"])
                self.assertFalse(r["engineering_approved"])
                self.assertEqual(path.read_bytes(),original)
                self.assertEqual(studio.list_jobs(),[])
                call("gap-review",original,"application/octet-stream")
                with self.assertRaises(HTTPError) as e:call("partition-draft",json.dumps(p).encode(),"application/json")
                self.assertEqual(e.exception.code,422)
            finally:server.shutdown();server.server_close();thread.join();studio.close()

    def test_partial_straight_partition(self):
        from shapely.geometry import Polygon
        a=face("a",0,2,0,4);b=face("b",2.125,5.125,1,3)
        scan={**self.scan,"faces":[a,b]}
        p={**self.p,"region":[-1,-1,6,5],"geometry_mode":"partial_straight","target_area_m2":9,"donor_min_area_m2":4}
        r=revise(scan,p)
        self.assertEqual(r["status"],"CONDITIONAL_DRAFT")
        self.assertEqual(r["shift_m"],.5)
        self.assertAlmostEqual(r["after"][0]["metrics"]["area_m2"],9)
        self.assertAlmostEqual(r["after"][1]["metrics"]["area_m2"],5)
        self.assertEqual(r["partition_segment_metric"]["interval"],[2,4])
        self.assertTrue(r["overlay_roundtrip_passed"])
        self.assertFalse(r["engineering_approved"])
        a["polygon"]["shell"]=[[0,0],[2,0],[2,4],[0,4],[0,3],[-.5,3],[-.5,1],[0,1],[0,0]]
        r=revise(scan,{**p,"target_area_m2":10})
        self.assertEqual(r["shift_m"],.5)
        self.assertAlmostEqual(r["after"][0]["metrics"]["area_m2"],10)
        scan["faces"].append(face("locked",2.3,2.4,1.5,2))
        r=revise(scan,{**p,"target_area_m2":10,"protected_ids":["locked"]})
        self.assertEqual(r["status"],"NO_CANDIDATE_ON_TESTED_GRID")

    def test_partial_rejects_ambiguous_and_holes(self):
        a=face("a",0,2,0,4);b=face("b",2.125,5.125,1,3)
        scan={**self.scan,"faces":[a,b]}
        p={**self.p,"region":[-1,-1,6,5],"geometry_mode":"partial_straight"}
        a["polygon"]["holes"]=[[[.25,.25],[.5,.25],[.5,.5],[.25,.5],[.25,.25]]]
        with self.assertRaises(ValueError):revise(scan,p)
        a["polygon"]["holes"]=[]
        b["polygon"]["shell"]=[[2.125,0],[5.125,0],[5.125,4],[2.125,4],[2.125,3],[3,3],[3,1],[2.125,1],[2.125,0]]
        with self.assertRaisesRegex(ValueError,"found 2"):revise(scan,p)

    def test_source_line_lock(self):
        self.scan["lines"]=[{"id":"door","z":0,"xy":[[2.4,1],[2.4,2]]}]
        lock={"line_id":"door","clearance_m":.1,"basis":"QA only","role":"portal"}
        self.assertEqual(revise(self.scan,{**self.p,"line_locks":[lock]})["status"],"NO_CANDIDATE_ON_TESTED_GRID")
        with self.assertRaises(ValueError):revise(self.scan,{**self.p,"line_locks":[{**lock,"line_id":"unknown"}]})
        with self.assertRaises(ValueError):revise(self.scan,{**self.p,"line_locks":[{**lock,"basis":""}]})
