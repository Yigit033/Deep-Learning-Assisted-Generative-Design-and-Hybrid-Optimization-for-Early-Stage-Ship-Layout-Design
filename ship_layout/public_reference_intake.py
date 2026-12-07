"""Retrieve public civilian reference documents; no training admission or redistribution."""
import hashlib,json,urllib.request
from pathlib import Path
from urllib.parse import urlparse

def run(registry_path=Path("data/reference_registry.json"),out=Path("data/raw/public-references"),report_path=Path("data/processed/reference-intake/public-references.json")):
    registry=json.loads(registry_path.read_text())
    out.mkdir(parents=True,exist_ok=True);reports=[]
    for r in registry["sources"]:
        if r["id"] not in ("scillonian_iii","eureka","aurora"):continue
        url=r.get("asset",r["source"])
        item={"id":r["id"],"source":r["source"],"asset":url,"license":r["license"],"training_eligible":False,"metric_review":False}
        try:
            req=urllib.request.Request(url,headers={"User-Agent":"ShipLayoutResearch/0.24 (academic reference acquisition; GitHub Yigit033)"})
            with urllib.request.urlopen(req,timeout=45) as response:
                if urlparse(response.geturl()).hostname!=urlparse(url).hostname:raise ValueError("unexpected redirect host")
                raw=response.read(20*1024*1024+1)
            if len(raw)>20*1024*1024 or len(raw)<1000:raise ValueError("invalid reference size")
            if r["format"]=="JPEG":
                if not raw.startswith(b"\xff\xd8") or not raw.endswith(b"\xff\xd9") or len(raw)!=r["bytes"] or hashlib.sha1(raw).hexdigest()!=r["sha1"]:raise ValueError("published JPEG checksum mismatch")
                ext="jpg"
            elif r["format"]=="TIFF":
                if raw[:4] not in (b"II*\x00",b"MM\x00*"):raise ValueError("expected TIFF")
                ext="tif"
            elif r["format"]=="PDF":
                if not raw.startswith(b"%PDF-") or b"%%EOF" not in raw[-4096:]:raise ValueError("expected PDF")
                ext="pdf"
            else:raise ValueError("unsupported format")
            expected=r.get("acquisition",{}).get("sha256")
            if expected is not None and hashlib.sha256(raw).hexdigest()!=expected:raise ValueError("asset changed since verified acquisition")
            (out/(r["id"]+"."+ext)).write_bytes(raw)
            item.update(asset_retrieved=True,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
        except (OSError,ValueError) as exc:
            item.update(asset_retrieved=False,error=type(exc).__name__+": "+str(exc))
        reports.append(item);print("PUBLIC_REFERENCE "+json.dumps(item),flush=True)
    report_path.parent.mkdir(parents=True,exist_ok=True)
    report_path.write_text(json.dumps({"references":reports,"training_admitted":0},indent=2)+"\n")
    if not any(r["asset_retrieved"] for r in reports):raise RuntimeError("no reference retrieved")
if __name__=="__main__":run()
