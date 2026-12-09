import hashlib,json,threading,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from unittest.mock import patch
from ship_layout.gap_review import review
from ship_layout.gap_rules import evaluate
from ship_layout.studio_service import Studio,StudioHTTP

class GapReviewTests(unittest.TestCase):
    def fixture(self,path):
        import ezdxf
        d=ezdxf.new("R2010");d.units=4;m=d.modelspace()
        points=[(0,0),(4000,0),(4000,3000),(0,3000),(0,0)]
        for a,b in zip(points,points[1:]):m.add_line(a,b,dxfattribs={"layer":"WALL"})
        m.add_text("CABIN",dxfattribs={"insert":(1000,1000),"layer":"LABEL"})
        d.saveas(path)

    def test_linework_faces_not_admitted(self):
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"deck.dxf";self.fixture(p);r=review(p)
            self.assertEqual(r["face_count"],1);self.assertEqual(r["linework_count"],4)
            self.assertEqual(r["meters_per_unit"],.001)
            f=r["faces"][0];self.assertAlmostEqual(f["native_area"]*.001**2,12)
            self.assertEqual(len(f["source_line_ids"]),4)
            self.assertEqual(len(f["label_candidates"]),1)
            self.assertEqual(f["semantic_evidence"]["kind"],"room_text_candidate")
            self.assertEqual(f["semantic_evidence"]["x_span_native"],4000)
            self.assertEqual(f["semantic_evidence"]["y_span_native"],3000)
            self.assertFalse(r["engineering_approved"]);self.assertFalse(r["optimization_eligible"]);self.assertFalse(r["training_eligible"])

    def test_deck_title_hypotheses_and_independent_linework(self):
        import ezdxf
        from unittest.mock import patch
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"deck.dxf";self.fixture(p)
            d=ezdxf.readfile(p);m=d.modelspace()
            m.add_text("1-DECK",dxfattribs={"insert":(0,0)})
            m.add_text("A DECK",dxfattribs={"insert":(0,10000)})
            m.add_text("DECK STORE",dxfattribs={"insert":(0,5000)})
            m.add_text("1-DECK",dxfattribs={"insert":(15000,5000)})
            m.add_line((1000000,1000000,1e-8),(1000001,1000000,1e-8),dxfattribs={"layer":"REMOTE"})
            d.saveas(p)
            with patch("ship_layout.gap_review.MAX_PREVIEW_FACES",0):r=review(p)
            self.assertEqual(len(r["lines"]),r["linework_count"])
            self.assertEqual(len(r["faces"]),0);self.assertTrue(r["preview_truncated"])
            self.assertEqual({v["title"] for v in r["deck_candidates"]},{"1-DECK","A DECK"})
            self.assertEqual(len(r["deck_candidates"]),3)
            self.assertEqual(len({v["id"] for v in r["deck_candidates"]}),3)
            self.assertTrue(all(v["status"]=="TITLE_HYPOTHESIS" and v["focus_method"]=="title_anchor_navigation" and not v["region_verified"] for v in r["deck_candidates"]))
            self.assertFalse(r["optimization_eligible"])

    def test_conditional_rules_fail_closed(self):
        rule={"id":"r1","face_id":"face","kind":"owner","metric":"min_area_m2","limit":6,
              "source":"owner specification","edition":"r1","clause":"A1","owner":"reviewer",
              "applicability":"applicable_declared","basis":"declared pilot requirement","mandatory":True}
        p={"face_id":"face","metrics":{"area_m2":4.5,"x_span_m":2.5,"y_span_m":1.8},"rules":[rule]}
        self.assertEqual(evaluate(p)["results"][0]["status"],"CONDITIONAL_NOT_MET")
        p["metrics"]["area_m2"]=6
        self.assertEqual(evaluate(p)["results"][0]["status"],"CONDITIONAL_MET")
        self.assertFalse(evaluate(p)["optimization_eligible"])
        for change in ({"source":""},{"edition":""},{"applicability":"unknown"},{"basis":""}):
            self.assertEqual(evaluate({**p,"rules":[{**rule,**change}]})["results"][0]["status"],"NOT_EVALUATED")
        p["metrics"]["area_m2"]=None
        self.assertEqual(evaluate(p)["results"][0]["status"],"NOT_EVALUATED")
        for change in ({"limit":-1},{"limit":True},{"face_id":"wrong"},{"metric":"escape_certified"}):
            with self.assertRaises(ValueError):evaluate({**p,"rules":[{**rule,**change}]})
        with self.assertRaises(ValueError):evaluate({**p,"rules":[rule,rule]})

    def test_http_dwg_configuration_and_provenance(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/"deck.dxf";self.fixture(p);data=p.read_bytes()
            studio=Studio(root/"jobs");server=StudioHTTP(studio,0);t=threading.Thread(target=server.serve_forever);t.start()
            base="http://"+server.authority
            def post(raw,kind,token=True):
                h={"Content-Type":"application/octet-stream","X-Studio-CAD-Format":kind}
                if token:h["X-Studio-Token"]=server.token
                with urlopen(Request(base+"/api/v1/cad/gap-review",data=raw,headers=h),timeout=90) as r:return json.load(r)
            try:
                with self.assertRaises(HTTPError) as e:post(data,"dxf",False)
                self.assertEqual(e.exception.code,403)
                with self.assertRaises(HTTPError) as e:post(b"AC1032mock","dwg")
                self.assertEqual(e.exception.code,409)
                r=post(data,"dxf");self.assertEqual(r["sha256"],r["original_sha256"]);self.assertFalse(r["conversion_used"])
                # Mock only the external proprietary converter; exercise actual HTTP, parser and hashes.
                studio.oda_exe=root/"configured-test-converter"
                raw=b"AC1032mock"
                with patch("ship_layout.cad_convert.convert_once",side_effect=lambda exe,src,dst:dst.write_bytes(data)):
                    r=post(raw,"dwg")
                    self.assertEqual(r["original_sha256"],hashlib.sha256(raw).hexdigest())
                    self.assertEqual(r["sha256"],hashlib.sha256(data).hexdigest());self.assertTrue(r["conversion_used"])
                    with self.assertRaises(HTTPError) as e:post(b"bad header","dwg")
                    self.assertEqual(e.exception.code,422)
                self.assertEqual(studio.list_jobs(),[])
            finally:server.shutdown();server.server_close();t.join();studio.close()
