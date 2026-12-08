import importlib.util,json,threading,time,unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from urllib.request import urlopen,Request
from urllib.error import HTTPError
from ship_layout.studio_service import Studio,StudioHTTP,APIError,strict_json,validate_request
HAS=all(importlib.util.find_spec(k) is not None for k in ("shapely","ezdxf","pymoo"))
class StudioTests(unittest.TestCase):
    def test_strict_input(self):
        for s in ('{"a":1,"a":2}','{"a":NaN}'):
            with self.assertRaises(ValueError):strict_json(s)
        with self.assertRaises(APIError):validate_request({},False)
    def test_workspace_lock_and_interrupted_record(self):
        with TemporaryDirectory() as d:
            s=Studio(d)
            with self.assertRaises(RuntimeError):Studio(d)
            s.close()
            p=Path(d)/("a"*32);p.mkdir()
            (p/"status.json").write_text(json.dumps({"state":"RUNNING","id":p.name,"created_at":0}))
            s=Studio(d)
            try:self.assertEqual(s.status(p.name)["state"],"INTERRUPTED")
            finally:s.close()
    @unittest.skipUnless(HAS,"optional engine stack")
    def test_real_http_job_and_verified_artifacts(self):
        from ship_layout.engineering_comparison import tiny
        from ship_layout.design_intelligence import DEFAULT
        c=tiny();raw=c.raw.copy();spec=c.spec.copy();raw["source_kind"]="declared_concept_design";spec["basis"]="declared_project_requirements"
        req={"project":{"version":"concept-project-v1","design":raw,"requirements":spec},"seconds":2,"seed":7,"strategy":"legacy","use_ai":False,"preferences":DEFAULT}
        with TemporaryDirectory() as d:
            studio=Studio(d);server=StudioHTTP(studio,0);t=threading.Thread(target=server.serve_forever);t.start()
            base="http://"+server.authority
            def call(path,body=None,token=None,headers=None):
                h=dict(headers or {})
                if body is not None:h["Content-Type"]="application/json"
                if token:h["X-Studio-Token"]=token
                with urlopen(Request(base+path,data=json.dumps(body).encode() if body is not None else None,headers=h),timeout=30) as r:return r.status,r.read()
            try:
                self.assertIn(b"SHIP DESIGN STUDIO",call("/")[1])
                token=json.loads(call("/api/v1/session")[1])["token"]
                with self.assertRaises(HTTPError) as e:call("/api/v1/jobs",req)
                self.assertEqual(e.exception.code,403)
                with self.assertRaises(HTTPError) as e:call("/api/v1/session",headers={"Origin":"https://example.com"})
                self.assertEqual(e.exception.code,403)
                self.assertEqual(call("/api/v1/validate",req,token)[0],200)
                code,data=call("/api/v1/jobs",req,token);self.assertEqual(code,202);jid=json.loads(data)["id"]
                with self.assertRaises(HTTPError) as e:call("/api/v1/jobs",req,token)
                self.assertEqual(e.exception.code,409)
                deadline=time.monotonic()+90
                while True:
                    state=json.loads(call("/api/v1/jobs/"+jid)[1])
                    if state["state"] in ("SUCCEEDED","FAILED","CANCELLED"):break
                    if time.monotonic()>deadline:self.fail("worker timeout")
                    time.sleep(.1)
                self.assertEqual(state["state"],"SUCCEEDED", (Path(d)/jid/"worker.log").read_text())
                self.assertGreater(state["result"]["design_count"],0)
                files=state["result"]["files"];self.assertIn("design-intelligence.html",files)
                dx=next(v for v in files if v.endswith(".dxf"))
                self.assertTrue(call("/api/v1/jobs/"+jid+"/files/"+dx)[1])
                (Path(d)/jid/"bundle"/dx).write_bytes(b"tampered")
                with self.assertRaises(HTTPError) as e:call("/api/v1/jobs/"+jid+"/files/"+dx)
                self.assertEqual(e.exception.code,409)
                code,data=call("/api/v1/jobs",req,token);second=json.loads(data)["id"]
                call("/api/v1/jobs/"+second+"/cancel",{},token)
                deadline=time.monotonic()+20
                while studio.status(second)["state"] not in ("CANCELLED","FAILED","SUCCEEDED"):
                    if time.monotonic()>deadline:self.fail("cancel timeout")
                    time.sleep(.05)
                self.assertEqual(studio.status(second)["state"],"CANCELLED")
            finally:server.shutdown();server.server_close();t.join();studio.close()
if __name__=="__main__":unittest.main()
