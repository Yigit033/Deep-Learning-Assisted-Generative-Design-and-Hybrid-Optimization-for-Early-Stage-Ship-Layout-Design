"""Probe public real-vessel sources. Only non-geometric diagnostics are exported.
No raw drawings, extracted paths/text or training data are written by default.
For a licensed local source use a separate reviewed extraction process.
"""
import concurrent.futures
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, unquote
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

class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links=[]
    def handle_starttag(self,tag,attrs):
        if tag=="a":
            href=dict(attrs).get("href")
            if href:self.links.append(href)

def discover(rows):
    seen={r["url"] for r in rows}
    stats=[]
    for idx in json.loads(SOURCES.with_name("real_vessel_indexes.json").read_text(encoding="utf-8")):
        info={"id":idx["id"],"url":idx["url"],"added":0}
        try:
            with urllib.request.urlopen(idx["url"],timeout=20) as response:
                data=response.read(4*1024*1024+1)
                origin=response.geturl()
            if len(data)>4*1024*1024:raise ValueError("index exceeds limit")
            parser=LinkParser();parser.feed(data.decode("utf-8",errors="replace"))
            for href in parser.links:
                url=urljoin(origin,href).split("#")[0]
                u=urlsplit(url)
                if u.scheme!="https" or u.hostname!=urlsplit(origin).hostname:continue
                if not re.search(idx["pattern"],unquote(u.path),re.I):continue
                if url in seen:continue
                seen.add(url)
                fmt="dwg" if u.path.lower().endswith(".dwg") else "pdf"
                rows.append({"id":idx["id"]+"_"+str(info["added"]+1),"url":url,"format":fmt,"kind":idx["kind"],
                             "index_url":idx["url"],"license":"unverified; no redistribution or training admission"})
                info["added"]+=1
                if info["added"]>=idx["max"]:break
        except Exception as e:info["error"]=f"{type(e).__name__}: {str(e)[:180]}"
        stats.append(info)
        print("INDEX_PROBE "+json.dumps(info),flush=True)
    return stats

def main():
    rows=json.loads(SOURCES.read_text(encoding="utf-8"))
    prior_path=SOURCES.with_name("real_vessel_source_evidence.json")
    if prior_path.exists():
        seen={r["url"] for r in rows}
        for old in json.loads(prior_path.read_text(encoding="utf-8"))["results"]:
            if old["acquisition"]!="failed" and old["url"] not in seen:
                rows.append({k:old[k] for k in ("id","url","format","license","kind","index_url") if k in old});seen.add(old["url"])
    indexes=discover(rows)
    # Dynamic IDs must not collide with retained sources.
    seen_ids=set()
    for row in rows:
        if row["id"] in seen_ids:row["id"]+=":"+hashlib.sha256(row["url"].encode()).hexdigest()[:10]
        seen_ids.add(row["id"])
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        results=list(pool.map(inspect,rows))
    report={"version":"real-vessel-source-probe-v1","source_count":len(rows),
            "parsed_or_signature_verified":sum(r["acquisition"]!="failed" for r in results),
            "approved_geometry_count":0,"indexes":indexes,"results":results}
    Path("source_probe_report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    for r in results:
        print("SOURCE_PROBE "+json.dumps(r,separators=(",",":")),flush=True)
    print("SOURCE_SUMMARY "+json.dumps({k:v for k,v in report.items() if k!="results"}),flush=True)
    # Network failures are reported, not silently replaced by generated cases.
    return 0
if __name__=="__main__":sys.exit(main())
