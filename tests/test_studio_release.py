import json,unittest,threading,zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from ship_layout.studio_service import Studio,StudioHTTP
class ReleaseTests(unittest.TestCase):
    def test_http_errors_health_and_corrupt_history(self):
        with TemporaryDirectory() as d:
            s=Studio(d);p=Path(d)/("b"*32);p.mkdir();(p/"status.json").write_text("{broken")
            self.assertEqual(s.list_jobs(),[])
            s.close();s=Studio(d);self.assertEqual(s.list_jobs(),[])
            server=StudioHTTP(s,0);t=threading.Thread(target=server.serve_forever);t.start()
            base="http://"+server.authority
            def get(path):return json.loads(urlopen(base+path,timeout=5).read())
            try:
                self.assertEqual(get("/api/v1/health")["api"],"studio-api-v1")
                token=get("/api/v1/session")["token"]
                def reject(path,data,ctype,status,code):
                    with self.assertRaises(HTTPError) as e:urlopen(Request(base+path,data=data,headers={"X-Studio-Token":token,"Content-Type":ctype}),timeout=10)
                    self.assertEqual(e.exception.code,status);self.assertEqual(json.loads(e.exception.read())["error"]["code"],code)
                reject("/api/v1/jobs",b'{"x":1,"x":2}',"application/json",400,"INVALID_JSON")
                reject("/api/v1/jobs",b"{}","application/json",400,"INVALID_REQUEST")
                reject("/api/v1/cad/inspect",b"x","application/json",415,"CAD_REQUIRED")
                s.cad_gate.acquire()
                try:reject("/api/v1/cad/inspect",b"x","application/octet-stream",409,"CAD_BUSY")
                finally:s.cad_gate.release()
                reject("/api/v1/cad/inspect",b"not a DXF","application/octet-stream",422,"CAD_INVALID")
            finally:server.shutdown();server.server_close();t.join();s.close()
    def test_model_zip_rejects_missing_without_writing(self):
        from ship_layout.studio_models import install
        with TemporaryDirectory() as d:
            root=Path(d);src=root/"bad.zip";dst=root/"models"
            with zipfile.ZipFile(src,"w") as z:z.writestr("../escape","bad")
            with self.assertRaises(ValueError):install(src,dst)
            self.assertFalse(dst.exists());self.assertFalse((root/"escape").exists())
