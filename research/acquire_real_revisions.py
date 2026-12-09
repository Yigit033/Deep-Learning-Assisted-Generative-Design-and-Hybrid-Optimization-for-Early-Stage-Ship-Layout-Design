"""Incremental real-only acquisition; source clause verification, no geometry admission."""
import concurrent.futures, hashlib, json, re, urllib.request
from pathlib import Path
import pymupdf
from probe_real_vessel_sources import inspect
ROOT=Path(__file__).parent
def clean(s):return re.sub(r"\s+"," ",s.casefold()).strip()
def main():
    cfg=json.loads((ROOT/"real_revision_acquisition.json").read_text())
    prev=json.loads((ROOT/"real_vessel_source_evidence.json").read_text())
    rows=cfg["sources"]
    current={r["id"]:r["url"] for r in rows}
    assert len(current)==len(rows) and len(set(current.values()))==len(rows)
    for old in prev["results"]:
        if old["id"] in current:assert old["url"]==current[old["id"]]
        elif old["url"] in current.values():raise ValueError("source URL conflicts with prior ID")
    prior=[r for r in prev["results"] if r["id"] not in current]
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:out=list(pool.map(inspect,rows))
    for r in out:print("REVISION_SOURCE "+json.dumps(r,separators=(",",":")),flush=True)
    target=next(r for r in out if r["id"]=="ogs_explora_spec")
    clauses=[]
    if target.get("sha256"):
        try:
            req=urllib.request.Request(target["url"],headers={"User-Agent":"Academic vessel drawing inventory / source verification"})
            with urllib.request.urlopen(req,timeout=25) as f:raw=f.read(32*1024*1024+1)
            assert hashlib.sha256(raw).hexdigest()==target["sha256"]
            with pymupdf.open(stream=raw,filetype="pdf") as doc:
                pages=[clean(p.get_text()) for p in doc]
            for r in cfg["requirements"]:
                hits=[i+1 for i,p in enumerate(pages) if clean(r["needle"]) in p]
                clauses.append({"id":r["id"],"source_id":r["source_id"],"source_sha256":target["sha256"],"page_hits":hits,"text_verified":bool(hits)})
        except Exception as e:print("CLAUSE_ERROR "+str(e)[:200],flush=True)
    old_hashes={r["sha256"] for r in prior if r.get("sha256")}
    new_hashes={r["sha256"] for r in out if r.get("sha256")}
    summary={"prior_unique":len(old_hashes),"new_links":len(rows),"successful_links":sum(bool(r.get("sha256")) for r in out),"new_unique":len(new_hashes-old_hashes),"cumulative_unique":len(old_hashes|new_hashes),"clauses_text_verified":sum(r["text_verified"] for r in clauses),"complete_revision_pairs":0,"approved_geometry":0,"synthetic_generated":0,"training_admissions":0}
    result={"summary":summary,"results":out,"clauses":clauses}
    Path("revision_intake_report.json").write_text(json.dumps(result,indent=2))
    print("REVISION_SUMMARY "+json.dumps(summary),flush=True)
    print("REVISION_CLAUSES "+json.dumps(clauses),flush=True)
if __name__=="__main__":main()
