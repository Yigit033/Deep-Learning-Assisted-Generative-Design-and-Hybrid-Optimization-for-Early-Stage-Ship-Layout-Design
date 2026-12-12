"""Local single-user application boundary for the unchanged concept engine.

Run with python -m ship_layout.studio_service. Not an internet-facing server.
"""
import argparse,copy,hashlib,json,logging,math,os,re,secrets,subprocess,sys,threading,time,uuid
from logging.handlers import RotatingFileHandler
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import urlsplit
from .concept_project import compile_project,VERSION,NETWORK_VERSION,HULL_VERSION
from .design_intelligence import DEFAULT,preferences
from .suite import canonical_hash
from .workspace_lock import WorkspaceLock
from .takeoff import GRIDS

API="studio-api-v1"
MAX_BODY=512*1024
MAX_DOWNLOAD=32*1024*1024
TERMINAL={"SUCCEEDED","FAILED","CANCELLED","INTERRUPTED"}
JOB_ID=re.compile(r"[a-f0-9]{32}")
FILE_NAME=re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,119}")
EXAMPLES=Path(__file__).resolve().parent.parent/"examples"
TEMPLATE_IDS={"concept10":"concept_project_10.json","network24":"concept_project_24_network.json",
              "network32":"concept_project_32_network.json"}
UI=Path(__file__).resolve().parent/"studio_index.html"
STUDIO_DIST=Path(__file__).resolve().parent.parent/"frontend"/"dist"
ASSET_NAME=re.compile(r"[a-zA-Z0-9_-]+\.(?:js|css)")

class APIError(Exception):
    def __init__(self,status,code,message):
        super().__init__(message);self.status=status;self.code=code

def _fail(status,code,message):
    raise APIError(status,code,message)

def strict_json(data):
    def pairs(values):
        out={}
        for k,v in values:
            if k in out:raise ValueError("duplicate JSON key")
            out[k]=v
        return out
    def nonfinite(v):raise ValueError("nonfinite JSON number")
    return json.loads(data,object_pairs_hook=pairs,parse_constant=nonfinite)

def atomic_json(path,value):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value,allow_nan=False,indent=2)+"\n",encoding="utf-8")
    os.replace(tmp,path)

def validate_request(raw,model_ready):
    if not isinstance(raw,dict) or set(raw)!={"project","seconds","seed","strategy","use_ai","preferences"}:
        _fail(400,"INVALID_REQUEST","Expected project, seconds, seed, strategy, use_ai and preferences.")
    p=raw["project"];seconds=raw["seconds"];seed=raw["seed"];strategy=raw["strategy"];ai=raw["use_ai"]
    if type(seconds) not in (int,float) or not math.isfinite(seconds) or not 1<=seconds<=120:
        _fail(422,"INVALID_BUDGET","Search budget must be 1–120 seconds.")
    if type(seed) is not int or not 0<=seed<=2**32-4:
        _fail(422,"INVALID_SEED","Invalid integer seed.")
    if strategy not in ("robust","legacy","repair","nsga2") or type(ai) is not bool:
        _fail(422,"INVALID_STRATEGY","Unknown strategy or AI switch.")
    if not isinstance(p,dict) or p.get("version") not in (VERSION,NETWORK_VERSION,HULL_VERSION):
        _fail(422,"INVALID_PROJECT","Unsupported project schema.")
    # Exact binary grid sizes only: otherwise solver cells and the independent
    # audit disagree by ~1e-16 m and a job fails after the search.
    if not isinstance(p.get("design"),dict) or p["design"].get("delta_m") not in GRIDS:
        _fail(422,"INVALID_GRID","Grid resolution must be 1, 0.5, 0.25, 0.125 or 0.0625 m.")
    if strategy=="repair" and p["version"] not in (NETWORK_VERSION,HULL_VERSION):
        _fail(422,"INVALID_STRATEGY","Repair requires a network project.")
    if ai and (not model_ready or p["version"]!=NETWORK_VERSION or strategy=="nsga2"):
        _fail(422,"AI_UNAVAILABLE","AI requires configured network checkpoints and a compatible strategy.")
    try:
        c=compile_project(p)
        if raw["preferences"] is not None:preferences(raw["preferences"])
    except (ValueError,TypeError,KeyError,OverflowError,AttributeError) as exc:
        _fail(422,"INVALID_PROJECT",str(exc)[:350])
    return {"project_sha256":canonical_hash(p),"room_count":len(c.scenario.rooms),
            "grid_cells":c.scenario.width*c.scenario.height,"usable_area_m2":c.mapping["available_continuous_area_m2"],
            "circulation_network":c.circulation_network,"verified_real_vessel":False}

def corridor_union(raw):
    """Construct exact union for the editor; full engineering admission stays in validate_request."""
    if not isinstance(raw,dict) or set(raw)!={"segments"} or not isinstance(raw["segments"],list) or not 1<=len(raw["segments"])<=64:
        _fail(422,"INVALID_SEGMENTS","Expected 1–64 rectangular corridor segments.")
    from shapely.geometry import box
    from shapely.ops import unary_union
    from .metric_geometry import polygon
    from shapely.errors import GEOSException
    try:
        shapes=[]
        for spec in raw["segments"]:
            g=polygon(spec)
            if not g.equals(box(*g.bounds)):raise ValueError("Corridor segments must be rectangles.")
            shapes.append(g)
        g=unary_union(shapes)
        if g.geom_type!="Polygon" or not g.is_valid:raise ValueError("Corridor union must be one valid polygon; connect segments first.")
        return {"shell":[list(p) for p in g.exterior.coords],"holes":[[list(p) for p in ring.coords] for ring in g.interiors]}
    except (ValueError,TypeError,KeyError,OverflowError,AttributeError,GEOSException) as e:
        _fail(422,"INVALID_SEGMENTS",str(e)[:350])

LOG_BYTES=2*1024*1024
LOG_BACKUPS=5

def _service_logger(root):
    """Rotating service log in <workspace>/logs/studio.log, one logger per Studio instance."""
    (root/"logs").mkdir(exist_ok=True)
    log=logging.getLogger(f"ship_layout.studio.{uuid.uuid4().hex}")
    log.setLevel(logging.INFO);log.propagate=False
    handler=RotatingFileHandler(root/"logs"/"studio.log",maxBytes=LOG_BYTES,backupCount=LOG_BACKUPS,encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    return log

def _close_logger(log):
    for handler in list(log.handlers):
        log.removeHandler(handler);handler.close()

def _tail(stderr,limit=2000):
    if not stderr:return "(empty)"
    return stderr[-limit:].decode("utf-8","replace")

class Studio:
    """One worker at a time; immutable requests; atomic job records and published bundles."""
    def __init__(self,root,models=None,oda_exe=None):
        self.oda_exe=Path(oda_exe).resolve(strict=True) if oda_exe is not None else None
        if self.oda_exe is not None and not self.oda_exe.is_file():raise ValueError("Configured ODA converter is not a file")
        self.root=Path(root).resolve();self.root.mkdir(parents=True,exist_ok=True)
        self._lock=WorkspaceLock(self.root/".studio.lock")
        self._lock.acquire()
        self.log=_service_logger(self.root)
        self.guard=threading.RLock();self.active=None;self.cancel_event=None;self.thread=None;self.closed=False
        self.models=Path(models).resolve() if models is not None else None
        self.cad_gate=threading.BoundedSemaphore(1)
        self.gap_snapshot=None
        try:
            if self.models is not None:
                from .frozen_models import verify_hashes,NETWORK_DIGESTS
                from .network_rankers import NetworkModels
                verify_hashes(self.models,NETWORK_DIGESTS)
                NetworkModels(self.models,trusted=True)
            for d in self.root.iterdir():
                if not d.is_dir() or d.is_symlink() or not JOB_ID.fullmatch(d.name):continue
                p=d/"status.json"
                if not p.is_file():continue
                try:
                    state=strict_json(p.read_bytes())
                    if state.get("id")!=d.name or state.get("state") not in TERMINAL|{"QUEUED","RUNNING","CANCELLING"}:continue
                except (OSError,ValueError,TypeError,AttributeError):continue
                if state["state"] not in TERMINAL:
                    state.update(state="INTERRUPTED",finished_at=time.time(),error="Previous studio process stopped before publication.")
                    atomic_json(p,state)
        except BaseException:
            self.log.exception("Studio failed to start")
            _close_logger(self.log);self._lock.release();raise
        self.log.info("Studio started: pid=%s workspace=%s network_models=%s dwg_converter=%s",
                      os.getpid(),self.root,"configured" if self.models else "none","configured" if self.oda_exe else "none")

    def _job(self,jid):
        if not JOB_ID.fullmatch(jid):_fail(404,"NOT_FOUND","Job not found.")
        d=self.root/jid
        if d.is_symlink() or not (d/"status.json").is_file():_fail(404,"NOT_FOUND","Job not found.")
        return d

    def status(self,jid):
        with self.guard:return strict_json((self._job(jid)/"status.json").read_bytes())

    def list_jobs(self):
        with self.guard:
            rows=[]
            for d in self.root.iterdir():
                if not JOB_ID.fullmatch(d.name) or not d.is_dir() or d.is_symlink() or not (d/"status.json").is_file():continue
                try:
                    r=self.status(d.name)
                    if r.get("id")!=d.name or not isinstance(r.get("created_at"),(int,float)) or r.get("state") not in TERMINAL|{"QUEUED","RUNNING","CANCELLING"}:continue
                    rows.append(r)
                except (OSError,ValueError,TypeError,AttributeError):continue
            return sorted(rows,key=lambda r:r["created_at"],reverse=True)[:100]

    def submit(self,raw):
        with self.guard:
            if self.closed:_fail(503,"CLOSED","Studio is shutting down.")
            if self.active is not None:_fail(409,"BUSY","One calculation is already active.")
            summary=validate_request(raw,self.models is not None)
            if raw["use_ai"]:
                from .frozen_models import verify_hashes,NETWORK_DIGESTS
                try:verify_hashes(self.models,NETWORK_DIGESTS)
                except (OSError,ValueError):_fail(409,"MODEL_INTEGRITY","Frozen model files changed or are missing. Restore the verified model bundle and restart.")
            jid=uuid.uuid4().hex;d=self.root/jid;d.mkdir(mode=0o700)
            state={"id":jid,"state":"QUEUED","created_at":time.time(),"started_at":None,"finished_at":None,
                   "request_sha256":canonical_hash(raw),"project":summary,"strategy":raw["strategy"],"use_ai":raw["use_ai"],
                   "search_budget_s":raw["seconds"],"result":None,"error":None}
            atomic_json(d/"request.json",raw);atomic_json(d/"project.json",raw["project"])
            if raw["preferences"] is not None:atomic_json(d/"preferences.json",raw["preferences"])
            atomic_json(d/"status.json",state)
            event=threading.Event();self.active=jid;self.cancel_event=event
            self.thread=threading.Thread(target=self._execute,args=(d,state,raw,event),name="studio-worker",daemon=False)
            self.thread.start();return copy.deepcopy(state)

    def cancel(self,jid):
        with self.guard:
            state=self.status(jid)
            if state["state"] in TERMINAL:return state
            if self.active!=jid:_fail(409,"NOT_ACTIVE","Job is not active.")
            self.cancel_event.set()
            state["state"]="CANCELLING";atomic_json(self._job(jid)/"status.json",state)
            return state

    @staticmethod
    def _stop(proc):
        proc.terminate()
        try:proc.wait(timeout=3)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()

    def _execute(self,d,state,raw,event):
        proc=None;outcome="FAILED";error="Calculation failed; see local worker.log.";result=None
        try:
            with self.guard:
                if event.is_set():outcome="CANCELLED";error=None;return
                state.update(state="RUNNING",started_at=time.time());atomic_json(d/"status.json",state)
            args=[sys.executable,"-m","ship_layout.concept_project",str(d/"project.json"),"--output",str(d/"bundle"),
                  "--seconds",str(raw["seconds"]),"--seed",str(raw["seed"]),"--strategy",raw["strategy"]]
            if raw["preferences"] is not None:args+=["--preferences",str(d/"preferences.json")]
            if raw["use_ai"]:args+=["--models",str(self.models),"--trusted-models"]
            env={**os.environ,"OMP_NUM_THREADS":"1","OPENBLAS_NUM_THREADS":"1","MKL_NUM_THREADS":"1"}
            with (d/"worker.log").open("wb") as log:
                proc=subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT,env=env)
                # Search budget excludes compile/load/export. Independent total wall watchdog.
                deadline=time.monotonic()+raw["seconds"]+180
                while proc.poll() is None:
                    if event.wait(.1):
                        self._stop(proc);outcome="CANCELLED";error=None;return
                    if time.monotonic()>=deadline:
                        self._stop(proc);error="Worker exceeded total wall-time watchdog.";return
                if proc.returncode!=0:return
            bundle=d/"bundle";manifest=strict_json((bundle/"manifest.json").read_bytes())
            for name,digest in manifest["file_sha256"].items():
                self._verified_file(bundle,name,digest)
            report=strict_json((bundle/"report.json").read_bytes())
            if report["project_sha256"]!=state["project"]["project_sha256"] or report["optimization_strategy"]!=raw["strategy"] or report["learned_policy_admitted"]!=raw["use_ai"]:
                raise RuntimeError("result provenance mismatch")
            if not all(r["audit"]["engineering_pass"] and r["exports"]["dxf_roundtrip_pass"] for r in report["designs"]):
                raise RuntimeError("result audit failed")
            result={"status":report["status"],"design_count":len(report["designs"]),
                    "hypervolume":report["metrics"]["normalized_hypervolume"],"first_feasible_s":report["first_feasible_s"],
                    "search_elapsed_s":report["search_elapsed_s"],"successful_ai_calls":sum(p["successful_ai_calls"] for p in report["phases"]),
                    "files":sorted(manifest["file_sha256"])}
            outcome="SUCCEEDED";error=None
        except Exception as exc:
            self.log.exception("Job %s failed result validation",d.name)
            with (d/"worker.log").open("a",encoding="utf-8") as f:f.write("\nStudio validation: "+repr(exc)+"\n")
        finally:
            if proc is not None and proc.poll() is None:self._stop(proc)
            with self.guard:
                if event.is_set():outcome="CANCELLED";error=None;result=None
                state.update(state=outcome,finished_at=time.time(),result=result if outcome=="SUCCEEDED" else None,error=error)
                try:atomic_json(d/"status.json",state)
                finally:self.active=None;self.cancel_event=None

    @staticmethod
    def _verified_file(bundle,name,digest):
        if not isinstance(name,str) or not FILE_NAME.fullmatch(name):raise ValueError("invalid manifest filename")
        p=bundle/name
        if p.is_symlink() or not p.is_file() or p.stat().st_size>MAX_DOWNLOAD:raise ValueError("invalid artifact")
        data=p.read_bytes()
        if hashlib.sha256(data).hexdigest()!=digest:raise ValueError("artifact digest mismatch")
        return data

    def artifact(self,jid,name):
        with self.guard:
            d=self._job(jid);state=self.status(jid)
            if state["state"]!="SUCCEEDED" or name not in state["result"]["files"]:
                _fail(404,"NOT_FOUND","Published artifact not found.")
            try:
                manifest=strict_json((d/"bundle"/"manifest.json").read_bytes())
                return self._verified_file(d/"bundle",name,manifest["file_sha256"][name])
            except (OSError,ValueError,KeyError):_fail(409,"ARTIFACT_INVALID","Artifact failed integrity verification.")

    def close(self):
        with self.guard:
            if self.closed:return
            self.closed=True
            if self.cancel_event is not None:self.cancel_event.set()
            t=self.thread
        if t is not None:t.join()
        self.log.info("Studio stopped")
        _close_logger(self.log)
        self._lock.release()

class StudioHTTP(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,studio,port=8765):
        self.studio=studio;self.token=secrets.token_urlsafe(32)
        super().__init__(("127.0.0.1",port),Handler)
        self.authority=f"127.0.0.1:{self.server_port}"

class Handler(BaseHTTPRequestHandler):
    server_version="ShipStudio/1"
    timeout=30
    def log_message(self,fmt,*args):
        # Request line, status and size only: never bodies, files or tokens.
        self.server.studio.log.info("%s %s",self.address_string(),fmt%args)

    def send_bytes(self,status,data,mime,filename=None):
        self.send_response(status);self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)));self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Content-Security-Policy","default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' blob:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Referrer-Policy","no-referrer")
        if filename:self.send_header("Content-Disposition",f'attachment; filename="{filename}"')
        self.end_headers();self.wfile.write(data)

    def json(self,status,value):self.send_bytes(status,json.dumps(value,allow_nan=False).encode(),"application/json; charset=utf-8")

    def check(self,mutation=False):
        if self.headers.get("Host")!=self.server.authority:_fail(403,"HOST_REJECTED","Use the printed loopback URL.")
        origin=self.headers.get("Origin")
        if origin is not None and origin!="http://"+self.server.authority:_fail(403,"ORIGIN_REJECTED","Cross-origin access disabled.")
        if mutation and not secrets.compare_digest(self.headers.get("X-Studio-Token",""),self.server.token):
            _fail(403,"TOKEN_REQUIRED","Local session token required.")

    def body(self):
        if self.headers.get("Transfer-Encoding") or self.headers.get_content_type()!="application/json":
            _fail(415,"JSON_REQUIRED","Send JSON with Content-Length.")
        try:n=int(self.headers.get("Content-Length","0"))
        except ValueError:_fail(400,"INVALID_LENGTH","Invalid Content-Length.")
        if not 0<n<=MAX_BODY:_fail(413,"BODY_LIMIT","Request too large or empty.")
        raw=self.rfile.read(n);self._body_consumed=len(raw)
        try:return strict_json(raw)
        except (ValueError,UnicodeError,RecursionError):_fail(400,"INVALID_JSON","Malformed or nonfinite JSON.")

    def takeoff(self,action,payload):
        """Room proposal from a click, wall snapping of a dragged room, or takeoff-to-project.

        Geometry is never taken from the browser's copy of the drawing: the
        proposal reads the reviewed linework (or, for a scan, the ink) held
        here, and a takeoff must name the review it was traced on and carry
        that drawing's hash.
        """
        from . import raster_review
        from .takeoff import build_project,propose_room
        from shapely.errors import GEOSException
        s=self.server.studio;scan=s.gap_snapshot
        if not isinstance(payload,dict) or not isinstance(payload.get("review_id"),str):
            _fail(400,"INVALID_REQUEST","Expected an object with review_id.")
        if not scan or payload["review_id"]!=scan["review_id"]:
            _fail(409,"REVIEW_EXPIRED","The drawing review expired or changed; reload the drawing.")
        if not s.cad_gate.acquire(blocking=False):_fail(409,"CAD_BUSY","Another CAD operation is active.")
        try:
            if action=="propose":
                if set(payload)!={"review_id","seed","meters_per_unit","layers","door_m"}:
                    _fail(400,"INVALID_REQUEST","Expected review_id, seed, meters_per_unit, layers and door_m.")
                if "raster" in scan:
                    p=raster_review.propose_room(scan["raster"],payload["seed"],meters_per_unit=payload["meters_per_unit"],
                                                 door_m=payload["door_m"])
                else:
                    p=propose_room(scan,payload["seed"],meters_per_unit=payload["meters_per_unit"],
                                   layers=payload["layers"],door_m=payload["door_m"])
                return {"proposal":p}
            if action=="snap":
                if set(payload)!={"review_id","rect","meters_per_unit"}:
                    _fail(400,"INVALID_REQUEST","Expected review_id, rect and meters_per_unit.")
                if "raster" not in scan:_fail(409,"SNAP_UNSUPPORTED","Wall snapping applies to scanned drawings.")
                return {"snap":raster_review.snap_rect(scan["raster"],payload["rect"],meters_per_unit=payload["meters_per_unit"])}
            if set(payload)!={"review_id","takeoff"}:_fail(400,"INVALID_REQUEST","Expected review_id and takeoff.")
            return build_project(payload["takeoff"],review=scan)
        except (ValueError,TypeError,KeyError,OverflowError,GEOSException) as e:
            _fail(422,"TAKEOFF_INVALID",str(e)[:600])
        finally:s.cad_gate.release()

    def inspect_cad(self,review=False):
        gate=self.server.studio.cad_gate
        if not gate.acquire(blocking=False):_fail(409,"CAD_BUSY","Another CAD inspection is active.")
        try:
            value=self._inspect_cad(review)
            if review:
                value["review_id"]=secrets.token_hex(16)
                snap={k:value[k] for k in ("review_id","faces","lines","labels","sha256","original_sha256")}
                if "mask" in value:  # a scan: proposals read the ink held here, never the browser's preview
                    from .raster_review import unpack
                    snap["raster"]={"ink":unpack(value.pop("mask"))}
                self.server.studio.gap_snapshot=snap
        finally:gate.release()
        # Release the CAD slot before publishing a successful response, so a
        # sequential client can immediately begin another inspection.
        return self.json(200,value)

    def _inspect_cad(self,review=False):
        from tempfile import TemporaryDirectory
        from .cad_import import MAX_BYTES
        if self.headers.get("Transfer-Encoding") or self.headers.get_content_type()!="application/octet-stream":_fail(415,"CAD_REQUIRED","Send raw CAD bytes.")
        try:n=int(self.headers.get("Content-Length","0"))
        except ValueError:_fail(400,"INVALID_LENGTH","Invalid Content-Length.")
        if not 0<n<=MAX_BYTES:_fail(413,"CAD_LIMIT","CAD limit is 64 MiB.")
        kind=self.headers.get("X-Studio-CAD-Format","dxf")
        raster=kind in ("png","jpeg","tiff")
        if kind not in ("dxf","dwg","png","jpeg","tiff") or (kind!="dxf" and not review):_fail(415,"CAD_FORMAT","Use GAP review for DWG and scans; concept import accepts DXF.")
        if kind=="dwg" and self.server.studio.oda_exe is None:_fail(409,"ODA_REQUIRED","Configure an installed ODA File Converter at Studio startup, or export a DXF copy in your CAD application.")
        with TemporaryDirectory() as tmp:
            src=Path(tmp)/("source."+kind);out=Path(tmp)/"inspection.json"
            with src.open("wb") as f:
                left=n
                while left:
                    data=self.rfile.read(min(left,1024*1024))
                    if not data:_fail(400,"TRUNCATED_CAD","Incomplete upload.")
                    self._body_consumed+=len(data)
                    f.write(data);left-=len(data)
            original_digest=hashlib.sha256(src.read_bytes()).hexdigest()
            dxf=src
            if raster:
                from .raster_review import sniff
                with src.open("rb") as f:
                    if sniff(f.read(8))!=kind:_fail(422,"CAD_INVALID","The file is not the declared image format.")
            if kind=="dwg":
                from .cad_convert import convert_once
                with src.open("rb") as f:magic=f.read(6)
                if not re.fullmatch(b"AC10[0-9]{2}",magic):_fail(422,"CAD_INVALID","Unrecognized DWG header.")
                dxf=Path(tmp)/"converted.dxf"
                try:convert_once(self.server.studio.oda_exe,src,dxf)
                except subprocess.TimeoutExpired:
                    self.server.studio.log.warning("DWG conversion timed out")
                    _fail(422,"DWG_TIMEOUT","DWG conversion timed out.")
                except (OSError,ValueError,subprocess.CalledProcessError) as exc:
                    self.server.studio.log.warning("DWG conversion failed: %r; stderr tail:\n%s",exc,_tail(getattr(exc,"stderr",None)))
                    _fail(422,"DWG_CONVERSION","Local DWG conversion failed. Check the installed converter and drawing.")
            module="ship_layout.raster_review" if raster else "ship_layout.gap_review" if review else "ship_layout.cad_import"
            log=self.server.studio.log
            try:r=subprocess.run([sys.executable,"-m",module,str(dxf),str(out)],timeout=120 if raster else 60 if review else 40,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            except subprocess.TimeoutExpired:
                log.warning("CAD inspection timed out: worker=%s bytes=%d",module,n)
                _fail(422,"CAD_TIMEOUT","CAD inspection timed out; isolate one deck.")
            if r.returncode!=0:
                log.warning("CAD inspection worker %s exited with %d; stderr tail:\n%s",module,r.returncode,_tail(r.stderr))
            limit=32*1024*1024 if review else 8*1024*1024
            if not out.is_file() or out.stat().st_size>limit:_fail(422,"CAD_INVALID","CAD inspection failed.")
            v=strict_json(out.read_bytes())
            if r.returncode!=0:_fail(422,"CAD_INVALID",v.get("error","Inspection failed."))
            if review:
                if v.get("sha256")!=hashlib.sha256(dxf.read_bytes()).hexdigest():_fail(422,"CAD_INVALID","Inspection source digest mismatch.")
                v.update(original_sha256=original_digest,original_format=kind,conversion_used=kind=="dwg")
            return v

    def dispatch(self,post):
        self._body_consumed=0
        try:
            self.check(post);path=urlsplit(self.path).path;parts=path.strip("/").split("/");s=self.server.studio
            if not post and path=="/":return self.send_bytes(200,UI.read_bytes(),"text/html; charset=utf-8")
            if not post and path in ("/studio","/studio/"):
                if not (STUDIO_DIST/"index.html").is_file():_fail(503,"FRONTEND_NOT_BUILT","Build the frontend in the frontend directory first.")
                return self.send_bytes(200,(STUDIO_DIST/"index.html").read_bytes(),"text/html; charset=utf-8")
            if not post and len(parts)==3 and parts[:2]==["studio","assets"] and ASSET_NAME.fullmatch(parts[2]):
                asset=STUDIO_DIST/"assets"/parts[2]
                if not asset.is_file() or asset.is_symlink():_fail(404,"NOT_FOUND","Asset not found.")
                return self.send_bytes(200,asset.read_bytes(),"text/javascript; charset=utf-8" if asset.suffix==".js" else "text/css; charset=utf-8")
            if post and path=="/api/v1/cad/inspect":return self.inspect_cad()
            if post and path=="/api/v1/cad/gap-review":return self.inspect_cad(review=True)
            if not post and path=="/api/v1/cad/capabilities":return self.json(200,{"dwg_configured":s.oda_exe is not None,"max_bytes":64*1024*1024,"review_only":True})
            if post and path=="/api/v1/cad/multi-partition-draft":
                from .gap_multi import search
                from shapely.errors import GEOSException
                payload=self.body()
                if not s.cad_gate.acquire(blocking=False):_fail(409,"CAD_BUSY","Another CAD operation is active.")
                try:
                    try:v=search(s.gap_snapshot,payload)
                    except (ValueError,TypeError,KeyError,OverflowError,GEOSException) as e:_fail(422,"REVISION_INPUT_INVALID",str(e)[:350])
                finally:s.cad_gate.release()
                return self.json(200,v)
            if post and path=="/api/v1/cad/partition-draft":
                from .gap_revision import revise
                from shapely.errors import GEOSException
                payload=self.body()
                if not s.cad_gate.acquire(blocking=False):_fail(409,"CAD_BUSY","Another CAD operation is active.")
                try:
                    try:v=revise(s.gap_snapshot,payload)
                    except (ValueError,TypeError,KeyError,OverflowError,GEOSException) as e:_fail(422,"REVISION_INPUT_INVALID",str(e)[:350])
                finally:s.cad_gate.release()
                return self.json(200,v)
            if post and path in ("/api/v1/cad/takeoff/propose","/api/v1/cad/takeoff/snap","/api/v1/cad/takeoff/project"):
                return self.json(200,self.takeoff(path.rsplit("/",1)[1],self.body()))
            if post and path=="/api/v1/cad/conditional-rules":
                from .gap_rules import evaluate
                try:v=evaluate(self.body())
                except ValueError as e:_fail(422,"RULE_INPUT_INVALID",str(e))
                return self.json(200,v)
            if post and path=="/api/v1/geometry/corridor-union":return self.json(200,corridor_union(self.body()))
            if not post and path=="/api/v1/session":return self.json(200,{"api":API,"token":self.server.token,"network_ai_available":s.models is not None,
                                                                         "scope":"Local single-user, declared civilian concept projects only"})
            if not post and path=="/api/v1/health":
                from . import __version__
                return self.json(200,{"version":__version__,"api":API,"frontend_built":(STUDIO_DIST/"index.html").is_file(),"network_ai_available":s.models is not None,"busy":s.active is not None})
            if not post and path=="/api/v1/templates":return self.json(200,{"templates":list(TEMPLATE_IDS)})
            if not post and len(parts)==4 and parts[:3]==["api","v1","templates"] and parts[3] in TEMPLATE_IDS:
                return self.json(200,strict_json((EXAMPLES/TEMPLATE_IDS[parts[3]]).read_bytes()))
            if post and path=="/api/v1/validate":return self.json(200,validate_request(self.body(),s.models is not None))
            if path=="/api/v1/jobs":
                return self.json(202,s.submit(self.body())) if post else self.json(200,{"jobs":s.list_jobs()})
            if len(parts)>=4 and parts[:3]==["api","v1","jobs"]:
                jid=parts[3]
                if not post and len(parts)==4:return self.json(200,s.status(jid))
                if post and len(parts)==5 and parts[4]=="cancel":return self.json(200,s.cancel(jid))
                if not post and len(parts)==6 and parts[4]=="files":
                    name=parts[5];data=s.artifact(jid,name)
                    # Never serve worker-generated HTML/SVG inline; download only.
                    return self.send_bytes(200,data,"application/octet-stream",name)
            _fail(404,"NOT_FOUND","Unknown endpoint.")
        except APIError as e:
            self._discard_unread_body()
            self.json(e.status,{"error":{"code":e.code,"message":e.args[0]}})
        except (BrokenPipeError,ConnectionResetError,ConnectionAbortedError,TimeoutError):pass
        except Exception:
            self.server.studio.log.exception("Unhandled error: %s %s",self.command,urlsplit(self.path).path)
            self._discard_unread_body()
            self.json(500,{"error":{"code":"INTERNAL_ERROR","message":"Local service error."}})

    def _discard_unread_body(self):
        """Read and drop request bytes the handler rejected without consuming.

        Closing a socket that still holds unread request data makes Windows
        reset the connection, so the client sees a network failure instead of
        the JSON error. Draining is bounded by the largest accepted upload;
        anything larger or malformed is left alone.
        """
        from .cad_import import MAX_BYTES
        try:
            declared=int(self.headers.get("Content-Length","0"))
        except (TypeError,ValueError):
            return
        remaining=declared-self._body_consumed
        if not 0<remaining<=MAX_BYTES:
            return
        try:
            while remaining>0:
                chunk=self.rfile.read(min(remaining,1024*1024))
                if not chunk:
                    break
                remaining-=len(chunk)
        except (OSError,ValueError):
            pass

    def do_GET(self):self.dispatch(False)
    def do_POST(self):self.dispatch(True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--workspace",type=Path,default=Path("results/studio"))
    p.add_argument("--port",type=int,default=8765);p.add_argument("--network-models",type=Path)
    p.add_argument("--oda-exe",type=Path,help="Locally installed ODA File Converter executable")
    a=p.parse_args();studio=Studio(a.workspace,a.network_models,a.oda_exe)
    try:
        with StudioHTTP(studio,a.port) as server:
            print("Studio: http://"+server.authority+"/studio/ (built frontend); legacy client at /",flush=True)
            try:server.serve_forever()
            except KeyboardInterrupt:pass
    finally:studio.close()
if __name__=="__main__":main()
