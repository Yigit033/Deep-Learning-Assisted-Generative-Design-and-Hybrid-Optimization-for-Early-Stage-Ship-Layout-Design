"""Candidate-only civilian GA semantic survey. Never grants engineering approval."""
import argparse
from collections import Counter
from html import escape
import json
from math import hypot,isfinite
from pathlib import Path
import re
import unicodedata

from .cad_geometry import closed_candidate
from .real_sources import acquire,REVISION,ASSETS,ATTRIBUTION,LICENSE,SOURCE_URL
from .real_data_audit import audit_metadata

VERSION="cad-semantic-review-v1"
UNIT_HYPOTHESES=(.001,.01,1.)
AREA_TOLERANCE=.10

def normal(text):
    text=unicodedata.normalize("NFKC",text).casefold()
    return " ".join(re.findall(r"[a-z0-9]+",text))

def parse_area(text):
    # Strict area suffix, not volume or an unlabeled number.
    matches=re.findall(r"(?<![\d.,-])(\d+(?:[.,]\d+)?)\s*m\s*(?:\^?2|²)(?![\w])",text,re.I)
    if len(matches)!=1:
        return None
    value=float(matches[0].replace(",","."))
    return value if isfinite(value) and value>0 else None

def explicit_length(text):
    m=re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*(mm|cm|m)\s*",text,re.I)
    if not m:
        return None
    value=float(m[1].replace(",","."))
    return value*{"mm":.001,"cm":.01,"m":1.}[m[2].lower()] if isfinite(value) and value>0 else None

def text_rows(doc):
    rows=[]
    for e in doc.modelspace():
        kind=e.dxftype()
        if kind not in ("TEXT","MTEXT"):
            continue
        try:
            text=e.plain_text()
            # Insertion is only a point hypothesis, not a text bounding box.
            p=e.dxf.insert
            if kind=="TEXT":
                from ezdxf.math import Vec3
                p=e.ocs().to_wcs(Vec3(p))
            if not all(isfinite(v) for v in p) or not text.strip():
                continue
            rows.append({"handle":e.dxf.handle,"layer":e.dxf.layer,"text":text,
                         "xy":[p.x,p.y],"z":p.z,"area_m2":parse_area(text)})
        except (AttributeError,ValueError,TypeError):
            continue
    return rows

def dimensions(doc):
    rows=[]
    for e in doc.modelspace().query("DIMENSION"):
        row={"handle":e.dxf.handle,"type":int(e.dimtype),"text":str(e.dxf.get("text","")),
             "anchor":None,"reason":"not an explicit unit-bearing aligned span"}
        try:
            if e.dimtype in (0,1):
                p,q=e.dxf.defpoint2,e.dxf.defpoint3
                span=hypot(q.x-p.x,q.y-p.y)
                measurement=e.get_measurement()
                length=explicit_length(row["text"])
                if (isinstance(measurement,(int,float)) and isfinite(measurement)
                    and span>0 and abs(p.z-q.z)<1e-6 and abs(measurement/span-1)<1e-6):
                    row["native_span"]=span
                    row["endpoints"]=[[p.x,p.y],[q.x,q.y]]
                    if length is not None:
                        row["anchor"]={"start":[p.x,p.y],"end":[q.x,q.y],
                                       "length_m":length,"source_ref":e.dxf.handle}
                        row["meters_per_unit_hypothesis"]=length/span
                        row["reason"]="explicit unit; independent reference review still needed"
        except (AttributeError,ValueError,TypeError,ZeroDivisionError):
            row["reason"]="unusable dimension geometry"
        rows.append(row)
    return rows

def polygons(doc):
    from ezdxf.path import make_path
    from shapely.geometry import Polygon
    result=[]; rejected=Counter()
    for e in doc.modelspace():
        if not closed_candidate(e):
            continue
        try:
            path=make_path(e)
            vertices=list(path.control_vertices())
            if len(vertices)<3:
                raise ValueError("short_path")
            span=max(max(v.x for v in vertices)-min(v.x for v in vertices),
                     max(v.y for v in vertices)-min(v.y for v in vertices))
            if not isfinite(span) or span<=0:
                raise ValueError("invalid_span")
            points=list(path.flattening(distance=span*.0002,segments=8))
            if len(points)<4 or any(not all(isfinite(x) for x in p) for p in points):
                raise ValueError("invalid_vertices")
            if max(v.z for v in points)-min(v.z for v in points)>span*1e-8:
                raise ValueError("nonplanar")
            if (points[0]-points[-1]).magnitude>span*1e-8:
                raise ValueError("not_closed")
            ring=[(p.x,p.y) for p in points]
            ring[-1]=ring[0]
            g=Polygon(ring)
            if not g.is_valid or g.is_empty or not isfinite(g.area) or g.area<=0:
                raise ValueError("invalid_polygon")
            result.append(({"handle":e.dxf.handle,"layer":e.dxf.layer,
                            "native_area":g.area,"ring":[list(p) for p in ring],
                            "z":points[0].z},g))
        except (ValueError,TypeError,AttributeError,ZeroDivisionError) as exc:
            rejected[type(exc).__name__]+=1
    return result,dict(rejected)

def matches(texts,polys,inventory):
    """Only containment + printed area consistency; no semantic acceptance."""
    from shapely.geometry import Point
    from shapely.strtree import STRtree
    shapes=[g for _,g in polys]
    index=STRtree(shapes)
    names={}
    for entry in inventory:
        key=normal(entry["name"])
        names.setdefault(key,[]).append(entry["source_row"])
    result=[]
    for t in texts:
        key=normal(t["text"])
        name_ids=names.get(key,[])
        area=t["area_m2"]
        if not name_ids and area is None:
            continue
        p=Point(t["xy"])
        candidates=[]
        for i in index.query(p,predicate="covered_by"):
            i=int(i); rec,g=polys[i]
            if abs(rec["z"]-t["z"])>1e-6:
                continue
            hypotheses=[]
            if area is not None:
                for scale in UNIT_HYPOTHESES:
                    computed=g.area*scale**2
                    error=abs(computed-area)/area
                    if error<=AREA_TOLERANCE:
                        hypotheses.append({"meters_per_unit":scale,"relative_area_error":error})
            candidates.append({"handle":rec["handle"],"native_area":g.area,
                               "area_scale_hypotheses":hypotheses})
        candidates.sort(key=lambda r:(r["native_area"],r["handle"]))
        result.append({"text_handle":t["handle"],"metadata_name_rows":name_ids,
                       "printed_area_m2":area,"candidates":candidates,
                       "status":"REVIEW_REQUIRED"})
    return result

def deck_title_candidates(texts,inventory):
    known={normal(r["deck"]):r["deck"] for r in inventory}
    # Explicit aliases, never spatially assign entire views based on titles.
    aliases={"wheelhouse":"Wheelhouse / Bridge","bridge":"Wheelhouse / Bridge",
             "below 1 deck":"Below 1-Deck","1 deck":"1-Deck","a deck":"A-Deck",
             "tank top":"Tank Top"}
    known.update(aliases)
    return [{"handle":t["handle"],"deck_label_hypothesis":known[normal(t["text"])],
             "xy":t["xy"],"status":"REVIEW_REQUIRED"}
            for t in texts if normal(t["text"]) in known]

def build_review(doc,metadata):
    summary,inventory=audit_metadata(metadata)
    texts=text_rows(doc); dims=dimensions(doc)
    polys,rejected=polygons(doc)
    links=matches(texts,polys,inventory)
    titles=deck_title_candidates(texts,inventory)
    scales=Counter()
    for link in links:
        for scale in {h["meters_per_unit"] for c in link["candidates"] for h in c["area_scale_hypotheses"]}:
            scales[str(scale)]+=1
    report={"text_entities_read":len(texts),"dimension_entities":len(dims),
            "explicit_unit_span_candidates":sum(d["anchor"] is not None for d in dims),
            "valid_closed_polygon_candidates":len(polys),"polygon_rejections":rejected,
            "deck_title_candidates":len(titles),"distinct_deck_title_hypotheses":len({t["deck_label_hypothesis"] for t in titles}),
            "exact_metadata_name_labels":sum(bool(l["metadata_name_rows"]) for l in links),
            "printed_area_labels":sum(l["printed_area_m2"] is not None for l in links),
            "labels_with_containing_polygon":sum(bool(l["candidates"]) for l in links),
            "area_labels_with_scale_hypotheses":dict(sorted(scales.items())),
            "scale_verified":False,"verified_deck_polygons":0,"verified_room_polygons":0,
            "geometry_gate":"AWAITING_HUMAN_REVIEW","training_gate":"BLOCKED",
            "limitations":["Insertion points are not semantic room centers.",
                "Area consistency is a scale hypothesis, not independent dimensional calibration.",
                "Only top-level text, dimensions and closed polylines are read.",
                "No automatic view boundary, open-line reconstruction or nested block extraction.",
                "Missing or ambiguous geometry is not imputed."]}
    return report,{"schema_version":VERSION,"source":{"revision":REVISION,"git_blob":ASSETS["ga_dxf"].git_blob,
                 "url":SOURCE_URL,"license":LICENSE,"attribution":ATTRIBUTION},
            "texts":texts,"dimensions":dims,"polygons":[r for r,_ in polys],
            "deck_title_candidates":titles,"label_matches":links,"inventory":inventory}

def review_svg(packet):
    """Local candidate overview, no external scripts or network resources."""
    polys=packet["polygons"]; texts=packet["texts"]
    if not polys:
        return '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="80"><text x="10" y="30">No polygon candidates</text></svg>'
    coords=[p for r in polys for p in r["ring"]]+[r["xy"] for r in texts]
    x0=min(p[0] for p in coords); x1=max(p[0] for p in coords)
    y0=min(p[1] for p in coords); y1=max(p[1] for p in coords)
    w=max(x1-x0,1.); h=max(y1-y0,1.); margin=max(w,h)*.02
    links={c["handle"] for l in packet["label_matches"] for c in l["candidates"] if c["area_scale_hypotheses"]}
    selected={l["text_handle"] for l in packet["label_matches"]}|{t["handle"] for t in packet["deck_title_candidates"]}
    font=max(w,h)/260
    out=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x0-margin} {-y1-margin} {w+2*margin} {h+2*margin}" width="1800" height="1200">',
         '<title>Unreviewed non-commercial GA candidates — native coordinates</title>',
         '<desc>'+escape(ATTRIBUTION+" | "+LICENSE+" | "+SOURCE_URL)+'</desc>',
         f'<rect x="{x0-margin}" y="{-y1-margin}" width="{w+2*margin}" height="{h+2*margin}" fill="white"/>']
    for r in polys:
        pts=" ".join(f"{x},{-y}" for x,y in r["ring"])
        color="#047857" if r["handle"] in links else "#64748b"
        out.append(f'<polygon points="{pts}" fill="{color}" fill-opacity=".12" stroke="{color}" stroke-width="{font/10}"><title>{escape(r["handle"]+" | "+r["layer"])}</title></polygon>')
    for t in texts:
        if t["handle"] not in selected:
            continue
        x,y=t["xy"]; label=escape(t["text"][:80].replace("\n"," "))
        out.append(f'<circle cx="{x}" cy="{-y}" r="{font/4}" fill="#b45309"/><text x="{x}" y="{-y}" font-size="{font}" fill="#111827">{label}</text>')
    return "\n".join(out+["</svg>"])

def run(raw,out,*,academic_noncommercial=False):
    import ezdxf
    if not academic_noncommercial:
        raise PermissionError("explicit non-commercial research acknowledgement required")
    raw=Path(raw)/REVISION; out=Path(out)
    paths={}; assets={}
    for key in ("license","metadata","ga_dxf"):
        paths[key],assets[key]=acquire(key,raw,academic_noncommercial=True)
    doc=ezdxf.readfile(paths["ga_dxf"])
    report,packet=build_review(doc,json.loads(paths["metadata"].read_text(encoding="utf-8")))
    report.update(schema_version=VERSION,source={**packet["source"],"assets":assets})
    out.mkdir(parents=True,exist_ok=True)
    (out/"review.local.json").write_text(json.dumps(packet,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    (out/"review.local.svg").write_text(review_svg(packet),encoding="utf-8")
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2,allow_nan=False))
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,default=Path("data/raw/gunnerus"))
    p.add_argument("--output",type=Path,default=Path("data/processed/gunnerus-semantics"))
    p.add_argument("--academic-noncommercial",action="store_true",required=True)
    a=p.parse_args()
    run(a.raw,a.output,academic_noncommercial=a.academic_noncommercial)

if __name__=="__main__":
    main()
