"""Academic noncommercial probe of the actual 55.6 MB source. Aggregate only."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from ship_layout.real_sources import acquire,REVISION
from ship_layout.cad_import import inspect
def main():
    with TemporaryDirectory() as tmp:
        root=Path(tmp)/REVISION
        acquire("license",root,academic_noncommercial=True)
        src,provenance=acquire("ga_dxf",root,academic_noncommercial=True)
        try:
            r=inspect(src)
            result={k:r[k] for k in ("sha256","dxf_version","insunits","entity_count","layers","unsupported")}
            result.update(status="INSPECTED",candidate_count=len(r["candidates"]))
            if r["sha256"]!=provenance["sha256"]:raise RuntimeError("source digest mismatch")
        except ValueError as e:
            if "Candidate limit exceeded" not in str(e) and "Too many modelspace entities" not in str(e):raise
            result={"status":"REQUIRES_DECK_SIMPLIFICATION","reason":str(e)}
        result.update(source=provenance,reviewed_real_vessel=False,optimization_performed=False,license="CC-BY-NC-4.0")
        print("REAL_CAD_PRODUCT_PROBE "+json.dumps(result,allow_nan=False),flush=True)
        out=Path("results/product-real-cad");out.mkdir(parents=True,exist_ok=True);(out/"aggregate.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
if __name__=="__main__":main()
