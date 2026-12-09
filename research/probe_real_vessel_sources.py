"""Probe public real-vessel sources. Only non-geometric diagnostics are exported.
No raw drawings, extracted paths/text or training data are written by default.
For a licensed local source use a separate reviewed extraction process.
"""
import concurrent.futures
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path
import pymupdf

LIMIT = 32 * 1024 * 1024
SOURCES = Path(__file__).with_name("real_vessel_sources.json")

def inspect(row):
    r = dict(row, acquisition="failed", training_eligible=False, optimization_eligible=False)
    try:
        req = urllib.request.Request(row["url"], headers={"User-Agent":"Academic vessel drawing inventory / source verification"})
        with urllib.request.urlopen(req, timeout=18) as response:
            r["http_status"]=response.status
            r["resolved_url"]=response.geturl()
            raw=response.read(LIMIT+1)
        if len(raw)>LIMIT: raise ValueError("source exceeds 32 MiB cap")
        if row["format"]=="dwg":
            if not re.match(rb"AC10[0-9]{2}",raw[:6]): raise ValueError("missing DWG signature")
            r.update(acquisition="dwg_signature_verified",dwg_version=raw[:6].decode("ascii"))
        elif row["format"]=="pdf":
            if not raw.startswith(b"%PDF-"): raise ValueError("missing PDF signature")
            with pymupdf.open(stream=raw,filetype="pdf") as doc:
                if doc.is_encrypted: raise ValueError("encrypted PDF")
                if len(doc)>100: raise ValueError("page limit")
                p=[]
                for page in doc:
                    paths=page.get_drawings()
                    types={}
                    for path in paths:
                        for item in path["items"]:
                            k=item[0];types[k]=types.get(k,0)+1
                    p.append({"page":page.number+1,"width_pt":page.rect.width,"height_pt":page.rect.height,
                              "path_count":len(paths),"primitive_counts":types,"word_count":len(page.get_text("words")),
                              "embedded_image_count":len(page.get_images())})
                r.update(acquisition="pdf_parsed",pages=p)
        else: raise ValueError("unsupported format")
        r.update(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
    except Exception as e:
        r.update(acquisition="failed",error=f"{type(e).__name__}: {str(e)[:250]}")
    return r

def main():
    rows=json.loads(SOURCES.read_text(encoding="utf-8"))
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        results=list(pool.map(inspect,rows))
    report={"version":"real-vessel-source-probe-v1","source_count":len(rows),
            "parsed_or_signature_verified":sum(r["acquisition"]!="failed" for r in results),
            "approved_geometry_count":0,"results":results}
    Path("source_probe_report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    for r in results:
        print("SOURCE_PROBE "+json.dumps(r,separators=(",",":")),flush=True)
    print("SOURCE_SUMMARY "+json.dumps({k:v for k,v in report.items() if k!="results"}),flush=True)
    # Network failures are reported, not silently replaced by generated cases.
    return 0
if __name__=="__main__":sys.exit(main())
