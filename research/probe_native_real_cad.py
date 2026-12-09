"""Read native, hash-pinned real DWG using official LibreDWG 0.15.
Export factual aggregate CAD diagnostics only; no source coordinates/geometry.
"""
import collections, hashlib, json, os, pathlib, subprocess, tempfile, urllib.request
import ezdxf
import re, math, statistics, unicodedata
from shapely import union_all, normalize, to_wkb
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import polygonize
from shapely.strtree import STRtree

URL="https://www.ipma.pt/opencms/bin/docs/publicacoes/pescas.mar/navios/NI_Diplodus_Arranjo_Geral.dwg"
SHA="5adf29127312064adf9dd1491cb9543447bba936354875220fbe23157cc5d390"
def hist(entities):
    return dict(collections.Counter(e.dxftype() for e in entities))
def normalized(value):
    return "".join(c for c in unicodedata.normalize("NFKD",value.lower()) if not unicodedata.combining(c))

# Keyword classes are explicitly hypotheses, not certified room identities.
PATTERNS={"accommodation":r"\b(camarote|cabine|cabina|cabin|beliche|alojamento)\b",
          "lab":r"\b(laboratorio|laboratory|lab)\b",
          "machinery":r"\b(maquinas|maquina|engine|machinery|motores|motor)\b",
          "sanitary":r"\b(wc|w\.c\.|sanitario|sanitarios|duche|banho|toilet)\b",
          "galley":r"\b(cozinha|galley|copa)\b",
          "circulation":r"\b(corredor|passagem|escada|hall|corridor)\b",
          "store":r"\b(paiol|armazem|store|storage|despensa)\b",
          "bridge":r"\b(ponte|bridge|comando|wheelhouse|navegacao)\b",
          "mess":r"\b(refeitorio|sala|mess|sal[oã]o)\b"}
def semantic(m):
    layers={}
    labels=[]
    lines=[]
    lengths=[]
    closed=[]
    for e in m:
        typ=e.dxftype();layer=e.dxf.layer
        rec=layers.setdefault(layer,collections.Counter());rec[typ]+=1
        if typ in ("TEXT","MTEXT"):
            raw=e.plain_text() if typ=="MTEXT" else e.dxf.text
            txt=normalized(raw)
            kinds=[k for k,p in PATTERNS.items() if re.search(p,txt)]
            if kinds:labels.append((str(e.dxf.handle),kinds,Point(e.dxf.insert.x,e.dxf.insert.y)))
        if typ=="LINE":
            a,b=e.dxf.start,e.dxf.end
            if abs(a.z-b.z)>1e-6:continue
            line=LineString([(a.x,a.y),(b.x,b.y)])
            if line.length>1e-9:lines.append((layer,line));lengths.append(line.length)
        if typ=="LWPOLYLINE" and e.closed:
            pts=list(e.get_points("xyb"))
            if len(pts)>=3 and all(abs(p[2])<1e-9 for p in pts):
                poly=Polygon([(p[0],p[1]) for p in pts])
                if poly.is_valid and poly.area>0:closed.append(poly)
    if not lines:return {"error":"no planar linework"}
    # Resolution relative to measured native line lengths; no physical units assumed.
    median=statistics.median(lengths)
    grids=[median*x for x in (1e-6,1e-5,1e-4)]
    # Use all actual straight segments; do not bridge open doors or approximate arcs.
    # Closed faces are not automatically rooms.
    sets=[];diag=[]; shared_faces={}; zcounts=collections.Counter()
    for g in grids:
        union=union_all([l for _,l in lines],grid_size=g)
        polys=[p for p in polygonize(list(union.geoms) if hasattr(union,"geoms") else [union]) if p.is_valid and p.area>0]
        sets.append((polys,STRtree(polys)))
        diag.append({"grid_native":g,"face_count":len(polys)})
    matches=[]
    for handle,classes,point in labels:
        hits=[[polys[i] for i in tree.query(point,predicate="covered_by")] for polys,tree in sets]
        row={"source_handle":handle,"keyword_classes":classes,"face_matches":[len(h) for h in hits],"stable":False}
        if all(len(h)==1 for h in hits):
            a=hits[1][0]
            ious=[a.intersection(h[0]).area/a.union(h[0]).area for h in hits]
            fingerprint=hashlib.sha256(to_wkb(normalize(a),byte_order=1)).hexdigest()
            shared_faces.setdefault(fingerprint,[]).append(handle)
            x0,y0,x1,y1=a.bounds
            row.update(min_iou=min(ious),native_area=a.area,stable=min(ious)>=.95,face_sha256=fingerprint,span_x_native=x1-x0,span_y_native=y1-y0,interior_ring_count=len(a.interiors))
        matches.append(row)
    # Determine actual connected components of noded segments (reference grid).
    # Connected drawing islands are not identified decks.
    graph={}
    def root(v):
        graph.setdefault(v,v)
        while graph[v]!=v:
            graph[v]=graph[graph[v]];v=graph[v]
        return v
    def join(a,b):
        a,b=root(a),root(b)
        if a!=b:graph[b]=a
    edges=[]
    nodework=union_all([l for _,l in lines],grid_size=grids[1])
    for line in getattr(nodework,"geoms",[nodework]):
        if line.geom_type!="LineString":continue
        coords=list(line.coords)
        for a,b in zip(coords,coords[1:]):
            join(a,b);edges.append((a,b))
    comps={}
    for a,b in edges:
        r=root(a);c=comps.setdefault(r,{"edges":0,"xmin":a[0],"xmax":a[0],"ymin":a[1],"ymax":a[1]})
        c["edges"]+=1
        c["xmin"]=min(c["xmin"],a[0],b[0]);c["xmax"]=max(c["xmax"],a[0],b[0])
        c["ymin"]=min(c["ymin"],a[1],b[1]);c["ymax"]=max(c["ymax"],a[1],b[1])
    largest=sorted(comps.values(),key=lambda c:c["edges"],reverse=True)[:12]
    zcounts=collections.Counter(round(float(e.dxf.start.z),6) for e in m if e.dxftype()=="LINE" and abs(e.dxf.start.z-e.dxf.end.z)<=1e-6)
    stable=[r for r in matches if r["stable"]]
    duplicate_groups=[v for v in shared_faces.values() if len(v)>1]
    return {"unique_stable_face_count":len({r["face_sha256"] for r in stable}),
            "shared_face_handles":duplicate_groups,
            "line_z_histogram_counts":sorted(zcounts.values(),reverse=True),
            "connected_drawing_islands":len(comps),
            "largest_drawing_islands":[{"edges":c["edges"],"span_x_native":c["xmax"]-c["xmin"],"span_y_native":c["ymax"]-c["ymin"]} for c in largest],
            "view_identity_verified":False,
            "layer_entity_counts":{k:dict(v) for k,v in layers.items()},
            "planar_line_count":len(lines),"median_native_line_length":median,
            "straight_closed_polyline_count":len(closed),"keyword_label_count":len(labels),
            "keyword_classes":dict(collections.Counter(k for _,ks,_ in labels for k in ks)),
            "polygonization":diag,"label_face_diagnostics":matches,
            "stable_label_face_candidates":sum(r["stable"] for r in matches),
            "approved_rooms":0,"approved_portals":0,"physical_scale_verified":False}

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
        out["semantic_diagnostic"]=semantic(m)
        pathlib.Path("native_cad_report.json").write_text(json.dumps(out,indent=2))
        print("NATIVE_CAD "+json.dumps(out),flush=True)
if __name__=="__main__":main()
