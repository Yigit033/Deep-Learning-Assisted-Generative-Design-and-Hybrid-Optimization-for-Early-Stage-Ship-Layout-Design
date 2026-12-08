"""Optional local ODA conversion. Never ship or emulate the proprietary converter."""
import argparse,hashlib,json,shutil,subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import Counter
from .cad_import import MAX_BYTES

def convert_once(executable,source,dest):
    exe=Path(executable).resolve(strict=True);source=Path(source);dest=Path(dest)
    if not exe.is_file() or not 0<source.stat().st_size<=MAX_BYTES:raise ValueError("Invalid converter or source")
    if (source.suffix.lower(),dest.suffix.lower()) not in ((".dwg",".dxf"),(".dxf",".dwg")):raise ValueError("Convert between DXF and DWG only")
    if dest.exists():raise FileExistsError(dest)
    with TemporaryDirectory() as tmp:
        inp=Path(tmp)/"in";out=Path(tmp)/"out";inp.mkdir();out.mkdir()
        src=inp/("drawing"+source.suffix.lower());shutil.copyfile(source,src)
        # ODA positional interface: directories, version, type, recurse, audit, filter.
        subprocess.run([str(exe),str(inp),str(out),"ACAD2018",dest.suffix[1:].upper(),"0","0",src.name],
                       check=True,timeout=120,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,shell=False)
        result=out/("drawing"+dest.suffix.lower())
        if not result.is_file() or not 0<result.stat().st_size<=MAX_BYTES:raise ValueError("Converter did not produce expected bounded output")
        if dest.suffix.lower()==".dwg" and result.read_bytes()[:6]!=b"AC1032":raise ValueError("Expected R2018 DWG header")
        # Exclusive creation, never overwrite source or previous output.
        with dest.open("xb") as f:f.write(result.read_bytes())

def signature(path):
    """Only the actual generated concept DXF entity contract, not arbitrary CAD."""
    import ezdxf
    doc=ezdxf.readfile(path)
    if doc.units!=6:raise ValueError("Expected metre DXF")
    def xy(v):
        return tuple(round(float(x),8) for x in v[:2])
    def ring(e):
        if not e.closed or abs(e.dxf.elevation)>1e-8 or not e.dxf.extrusion.isclose((0,0,1)):raise ValueError("Invalid generated ring")
        pts=list(e.get_points("xyb"))
        if any(abs(v[2])>1e-12 for v in pts):raise ValueError("Unexpected curve")
        p=tuple(xy(v) for v in pts)
        if p[0]==p[-1]:p=p[:-1]
        return min(q[i:]+q[:i] for q in (p,p[::-1]) for i in range(len(p)))
    rows=[]
    for e in doc.modelspace():
        t=e.dxftype();layer=e.dxf.layer
        if t=="LWPOLYLINE":value=ring(e)
        elif t=="TEXT":
            alignment,position,second=e.get_placement()
            if abs(position.z)>1e-8 or (second is not None and abs(second.z)>1e-8) or not e.dxf.extrusion.isclose((0,0,1)):raise ValueError("Unexpected text plane")
            value=(e.dxf.text,xy(tuple(position)),str(alignment),round(e.dxf.height,8),round(e.dxf.rotation,8))
        elif t=="CIRCLE":
            if abs(e.dxf.center.z)>1e-8 or not e.dxf.extrusion.isclose((0,0,1)):raise ValueError("Unexpected access plane")
            value=(xy(tuple(e.dxf.center)),round(e.dxf.radius,8))
        else:raise ValueError("Not a generated concept DXF: "+t)
        rows.append((t,layer,value))
    if not rows or not any(t=="LWPOLYLINE" and layer=="ROOM" for t,layer,_ in rows):raise ValueError("No generated room outlines")
    return Counter(rows)

def export_verified(executable,source,dest):
    before=signature(source)
    if Path(dest).exists():raise FileExistsError(dest)
    with TemporaryDirectory() as tmp:
        dwg=Path(tmp)/"candidate.dwg";back=Path(tmp)/"roundtrip.dxf"
        convert_once(executable,source,dwg);convert_once(executable,dwg,back)
        if signature(back)!=before:raise ValueError("DWG roundtrip changed units, entities, geometry or labels; no output published")
        with Path(dest).open("xb") as f:f.write(dwg.read_bytes())
    return {"dwg_sha256":hashlib.sha256(Path(dest).read_bytes()).hexdigest(),"source_dxf_sha256":hashlib.sha256(Path(source).read_bytes()).hexdigest(),"concept_entity_roundtrip_pass":True}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("mode",choices=("import","export"));p.add_argument("source",type=Path);p.add_argument("destination",type=Path);p.add_argument("--oda-exe",required=True,type=Path);a=p.parse_args()
    if a.mode=="import":
        if a.source.suffix.lower()!=".dwg" or a.destination.suffix.lower()!=".dxf":p.error("import requires DWG to DXF")
        with TemporaryDirectory() as tmp:
            dxf=Path(tmp)/"converted.dxf";convert_once(a.oda_exe,a.source,dxf)
            from .cad_import import inspect
            result=inspect(dxf)
            with a.destination.open("xb") as f:f.write(dxf.read_bytes())
            print(json.dumps({"source_dwg_sha256":hashlib.sha256(a.source.read_bytes()).hexdigest(),"converted_dxf_sha256":result["sha256"],"candidate_count":len(result["candidates"]),"semantic_review_required":True}))
    else:
        if a.source.suffix.lower()!=".dxf" or a.destination.suffix.lower()!=".dwg":p.error("export requires DXF to DWG")
        print(json.dumps(export_verified(a.oda_exe,a.source,a.destination)))
if __name__=="__main__":main()
