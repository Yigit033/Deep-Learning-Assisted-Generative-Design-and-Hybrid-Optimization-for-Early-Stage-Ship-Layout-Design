"""Conservative modelspace DXF extraction; explicit semantic selection, no repair."""
import argparse,hashlib,json,math
from collections import Counter
from pathlib import Path
from .metric_geometry import polygon

MAX_BYTES=64*1024*1024
MAX_ENTITIES=200000
MAX_CANDIDATES=600
MAX_VERTICES=20000
UNITS={1:.0254,2:.3048,4:.001,5:.01,6:1.,7:1000.}
def inspect(path):
    import ezdxf
    path=Path(path)
    if not 0<path.stat().st_size<=MAX_BYTES:raise ValueError("CAD file exceeds 64 MiB or is empty")
    doc=ezdxf.readfile(path)
    model=doc.modelspace()
    if len(model)>MAX_ENTITIES:raise ValueError("Too many modelspace entities; prepare one deck drawing")
    candidates=[];unsupported=Counter();layers=Counter();vertices=0
    def planar(v):return len(v)>=3 and all(math.isfinite(float(x)) for x in v[:3]) and abs(v[2])<=1e-8
    for e in model:
        kind=e.dxftype();layer=e.dxf.layer;layers[layer]+=1
        try:
            if kind=="LWPOLYLINE":
                if not e.closed or abs(e.dxf.elevation)>1e-8 or not e.dxf.extrusion.isclose((0,0,1)):raise ValueError("open or nonplanar polyline")
                pts=list(e.get_points("xyb"))
                if any(abs(p[2])>1e-12 for p in pts):raise ValueError("curved polyline")
                ring=[[float(x),float(y)] for x,y,_ in pts]
                if ring and ring[0]!=ring[-1]:ring.append(ring[0][:])
                if len(ring)>MAX_VERTICES:raise ValueError("oversized ring")
                spec={"shell":ring,"holes":[]};g=polygon(spec)
                row={"kind":"ring","polygon":spec,"area_native":g.area,"bounds":list(g.bounds)}
                vertices+=len(ring)
            elif kind=="POINT":
                v=e.dxf.location
                if not planar(tuple(v)):raise ValueError("nonplanar point")
                row={"kind":"point","point":[float(v.x),float(v.y)]}
                vertices+=1
            else:
                unsupported[kind]+=1;continue
        except (ValueError,TypeError,OverflowError):
            unsupported[kind+":unsupported_geometry"]+=1;continue
        if len(candidates)>=MAX_CANDIDATES or vertices>MAX_VERTICES:raise ValueError("Candidate limit exceeded; isolate relevant deck layers in CAD first")
        candidates.append({"handle":e.dxf.handle,"layer":layer,**row})
    return {"version":"cad-inspection-v1","sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
            "dxf_version":doc.dxfversion,"insunits":doc.units,"meters_per_unit":UNITS.get(doc.units),
            "entity_count":len(model),"layers":dict(sorted(layers.items())),"unsupported":dict(sorted(unsupported.items())),
            "candidates":candidates,"scope":"Direct modelspace closed straight LWPOLYLINE and planar POINT only; no semantic or real-vessel admission"}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);p.add_argument("output",type=Path);a=p.parse_args()
    try:
        result=inspect(a.source)
        a.output.write_text(json.dumps(result,allow_nan=False),encoding="utf-8")
    except Exception as e:
        a.output.write_text(json.dumps({"error":str(e)[:400]},allow_nan=False),encoding="utf-8")
        raise SystemExit(2)
if __name__=="__main__":main()
