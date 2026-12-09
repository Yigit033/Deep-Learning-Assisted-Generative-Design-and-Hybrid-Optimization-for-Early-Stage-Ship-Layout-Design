"""Read native, hash-pinned real DWG using official LibreDWG 0.15.
Export factual aggregate CAD diagnostics only; no source coordinates/geometry.
"""
import collections, hashlib, json, os, pathlib, subprocess, tempfile, urllib.request
import ezdxf

URL="https://www.ipma.pt/opencms/bin/docs/publicacoes/pescas.mar/navios/NI_Diplodus_Arranjo_Geral.dwg"
SHA="5adf29127312064adf9dd1491cb9543447bba936354875220fbe23157cc5d390"
def hist(entities):
    return dict(collections.Counter(e.dxftype() for e in entities))
def main():
    with tempfile.TemporaryDirectory() as t:
        p=pathlib.Path(t)
        with urllib.request.urlopen(URL,timeout=30) as r:raw=r.read(32*1024*1024+1)
        assert len(raw)<=32*1024*1024 and hashlib.sha256(raw).hexdigest()==SHA
        dwg=p/"input.dwg";dwg.write_bytes(raw);dxf=p/"input.dxf"
        cmd=[os.environ["DWG2DXF"],"-o",str(dxf),str(dwg)]
        proc=subprocess.run(cmd,capture_output=True,timeout=120)
        if proc.returncode or not dxf.exists():
            raise RuntimeError("official DWG conversion failed, exit="+str(proc.returncode))
        doc=ezdxf.readfile(dxf)
        audit=doc.audit()
        m=doc.modelspace()
        blocks=[b for b in doc.blocks if not b.name.startswith("*")]
        inserts=[e for e in m if e.dxftype()=="INSERT"]
        out={"source":"diplodus_dwg","raw_sha256":SHA,"source_bytes":len(raw),
             "converter":"LibreDWG 0.15 official win64 release","converted_sha256":hashlib.sha256(dxf.read_bytes()).hexdigest(),
             "dxf_version":doc.dxfversion,"insunits":doc.header.get("$INSUNITS",0),
             "modelspace_entities":len(m),"entity_types":hist(m),
             "layer_count":len(doc.layers),"named_blocks":len(blocks),
             "named_block_entities":sum(len(b) for b in blocks),
             "block_entity_types":hist(e for b in blocks for e in b),
             "insert_count":len(inserts),"layout_counts":{l.name:len(l) for l in doc.layouts},
             "audit_errors":len(audit.errors),"audit_fixes":len(audit.fixes),
             "training_eligible":False,"optimization_eligible":False,"synthetic_generated":0}
        pathlib.Path("native_cad_report.json").write_text(json.dumps(out,indent=2))
        print("NATIVE_CAD "+json.dumps(out),flush=True)
if __name__=="__main__":main()
