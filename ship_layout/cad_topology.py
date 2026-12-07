"""Unreviewed planar linework reconstruction for civilian academic CAD references."""
import argparse
from collections import Counter,defaultdict
from html import escape
import json
from math import isfinite
from pathlib import Path

from .cad_semantics import text_rows,dimensions,deck_title_candidates,matches
from .real_data_audit import audit_metadata
from .real_sources import acquire,REVISION,ASSETS,ATTRIBUTION,LICENSE,SOURCE_URL
from .suite import canonical_hash

VERSION="cad-topology-v1"
SUPPORTED={"LINE","ARC","CIRCLE","ELLIPSE","LWPOLYLINE","POLYLINE","SPLINE"}
MAX_ENTITIES=40000
MAX_VERTICES=300000
MAX_GROUP_LINES=10000
MAX_FACES=15000
MAX_DEPTH=8
MAX_ROOT_VISITS=512
MAX_ROOT_VERTICES=8192


class ExpansionLimit(RuntimeError):
    pass


def collect(doc,*,expand_blocks=True):
    """Return planar native-coordinate linework, with a root handle and instance path.

    Unsupported entities and transforms are counted, not silently interpreted as walls.
    Layer 0 inherits the inserting layer. No clipping paths or xrefs are resolved.
    """
    from ezdxf.path import make_path
    from shapely.geometry import LineString
    from ezdxf.math import Vec3
    stats=Counter(); records=[]; vertex_count=0
    root_visits=0; root_vertices=0
    def visit(e,path,inherited,depth):
        nonlocal vertex_count,root_visits,root_vertices
        root_visits+=1
        if depth and (root_visits>MAX_ROOT_VISITS or stats["visited"]>=MAX_ENTITIES):
            raise ExpansionLimit("block entity budget exceeded")
        stats["visited"]+=1
        kind=e.dxftype()
        layer=e.dxf.get("layer","0")
        layer=inherited if layer=="0" and inherited else layer
        if kind=="INSERT":
            if not expand_blocks:
                stats["blocks_not_expanded"]+=1;return
            if depth>=MAX_DEPTH:
                stats["depth_limit"]+=1;return
            stats["insert_instances"]+=1
            def skipped(entity,reason):
                stats["unsupported_transform"]+=1
            # Do not ignore array placements or XCLIP semantics.
            if e.mcount>1:
                stats["array_insert_skipped"]+=1;return
            if e.dxf.hasattr("extrusion") and not e.dxf.extrusion.isclose(Vec3(0,0,1)):
                stats["nonplanar_insert_skipped"]+=1;return
            if e.extension_dict is not None:
                stats["extension_insert_skipped"]+=1;return
            try:
                for i,child in enumerate(e.virtual_entities(skipped_entity_callback=skipped)):
                    visit(child,path+[str(i)],layer,depth+1)
            except (ValueError,TypeError,AttributeError,NotImplementedError):
                stats["block_error"]+=1
            return
        if kind not in SUPPORTED:
            stats["unsupported:"+kind]+=1;return
        if kind=="POLYLINE" and not e.is_2d_polyline:
            stats["nonplanar_polyline"]+=1;return
        try:
            if kind=="LINE":
                points=[e.dxf.start,e.dxf.end]
            else:
                curve=make_path(e)
                ctrl=list(curve.control_vertices())
                if len(ctrl)<2:
                    stats["degenerate"]+=1;return
                span=max(max(p.x for p in ctrl)-min(p.x for p in ctrl),
                         max(p.y for p in ctrl)-min(p.y for p in ctrl))
                if not isfinite(span) or span<=0:
                    stats["degenerate"]+=1;return
                points=list(curve.flattening(distance=span*.0002,segments=8))
            if len(points)<2 or any(not all(isfinite(x) for x in p) for p in points):
                stats["invalid_coordinates"]+=1;return
            if max(p.z for p in points)-min(p.z for p in points)>1e-6:
                stats["nonplanar"]+=1;return
            xy=[(float(p.x),float(p.y)) for p in points]
            line=LineString(xy)
            if line.is_empty or not line.is_valid or not isfinite(line.length) or line.length<=0:
                stats["degenerate"]+=1;return
            if depth and (root_vertices+len(xy)>MAX_ROOT_VERTICES or vertex_count+len(xy)>MAX_VERTICES):
                raise ExpansionLimit("block vertex budget exceeded")
            if vertex_count+len(xy)>MAX_VERTICES:
                raise RuntimeError("top-level vertex cap exceeded")
            vertex_count+=len(xy)
            root_vertices+=len(xy)
            rec={"id":"/".join(path),"root_handle":path[0],"layer":layer,
                 "kind":kind,"z":float(points[0].z),"xy":[list(p) for p in xy]}
            records.append((rec,line))
            stats["accepted"]+=1
            if depth:stats["accepted_from_blocks"]+=1
        except (ValueError,TypeError,AttributeError,NotImplementedError):
            stats["linework_error"]+=1
    # Preserve direct linework before spending the remaining expansion budget.
    direct=[e for e in doc.modelspace() if e.dxftype()!="INSERT"]
    inserts=[e for e in doc.modelspace() if e.dxftype()=="INSERT"]
    for e in direct:
        root_visits=root_vertices=0
        visit(e,[e.dxf.handle],None,0)
    for e in inserts:
        if stats["visited"]>=MAX_ENTITIES or vertex_count>=MAX_VERTICES:
            stats["root_inserts_budget_skipped"]+=1
            continue
        root_visits=root_vertices=0
        before=len(records); before_vertices=vertex_count
        before_accepted=stats["accepted"]; before_blocks=stats["accepted_from_blocks"]
        try:
            visit(e,[e.dxf.handle],None,0)
        except ExpansionLimit:
            # Never use partially budget-truncated root blocks as complete linework.
            del records[before:]
            vertex_count=before_vertices
            stats["accepted"]=before_accepted
            stats["accepted_from_blocks"]=before_blocks
            stats["root_inserts_budget_rolled_back"]+=1
    return records,dict(sorted(stats.items()))


def window_subset(records,bounds,layers):
    """Explicit analyst view crop. Reject crossing lines rather than invent crop edges."""
    from shapely.geometry import box
    if len(bounds)!=4 or any(not isfinite(v) for v in bounds) or bounds[0]>=bounds[2] or bounds[1]>=bounds[3]:
        raise ValueError("invalid view bounds")
    if not layers or any(not isinstance(x,str) or not x for x in layers):
        raise ValueError("explicit nonempty layer selection required")
    region=box(*bounds)
    accepted=[]; crossing=0
    for rec,line in records:
        if rec["layer"] not in layers:
            continue
        if region.covers(line):
            accepted.append((rec,line))
        elif region.intersects(line):
            crossing+=1
    return accepted,crossing


def reconstruct(records,*,merge_layers=False):
    """Exact noding then polygonize_full; no endpoint snapping, bridging or repairs.

    By default isolate native layer and elevation. Layer merging is allowed only
    for an explicit analyst crop supplied by the CLI. Face counts are not rooms.
    """
    from shapely.ops import unary_union,polygonize_full
    from shapely.strtree import STRtree
    groups=defaultdict(list)
    for rec,line in records:
        groups[("*" if merge_layers else rec["layer"],round(rec["z"],6))].append((rec,line))
    faces=[]; diagnostics=[]
    for (layer,z),items in sorted(groups.items()):
        info={"layer":layer,"z":z,"input_lines":len(items)}
        if len(items)>MAX_GROUP_LINES:
            diagnostics.append({**info,"status":"GROUP_LIMIT","faces":0})
            continue
        lines=[g for _,g in items]
        noded=unary_union(lines)
        result,cuts,dangles,invalid=polygonize_full(noded)
        tree=STRtree(lines)
        count=0
        for p in result.geoms:
            if not p.is_valid or p.is_empty or p.area<=0:
                continue
            if len(faces)>=MAX_FACES:
                raise RuntimeError("face cap exceeded")
            # Preserve contributing source segments; a point touch is not support.
            refs=[]
            for i in tree.query(p.boundary,predicate="intersects"):
                i=int(i)
                if p.boundary.intersection(lines[i]).length>0:
                    refs.append(items[i][0]["id"])
            # Curved floating arithmetic can yield incomplete provenance; never promote.
            poly={"shell":[list(v) for v in p.exterior.coords],
                  "holes":[[list(v) for v in ring.coords] for ring in p.interiors]}
            key=canonical_hash({"layer":layer,"z":z,"polygon":poly})[:24]
            rec={"handle":"face-"+key,"layer":layer,"z":z,"native_area":p.area,
                 "ring":poly["shell"],"holes":poly["holes"],"source_line_ids":sorted(set(refs)),
                 "status":"REVIEW_REQUIRED"}
            faces.append((rec,p));count+=1
        diagnostics.append({**info,"status":"COMPLETE","faces":count,
            "cut_edges":len(cuts.geoms),"dangles":len(dangles.geoms),"invalid_rings":len(invalid.geoms)})
    return faces,diagnostics


def scale_diagnostics(dims):
    # Generated native measurements and numeric overrides do not define physical units.
    return {"dimension_count":len(dims),
            "planar_span_candidates":sum("native_span" in r for r in dims),
            "explicit_unit_candidates":sum(r["anchor"] is not None for r in dims),
            "scale_verified":False,
            "note":"Independent physical spans and a human-reviewed view remain mandatory."}


def build(doc,metadata,*,view=None):
    _,inventory=audit_metadata(metadata)
    texts=text_rows(doc);dims=dimensions(doc)
    titles=deck_title_candidates(texts,inventory)
    records,stats=collect(doc)
    crossing=0
    if view is not None:
        if view["revision"]!=REVISION or view["git_blob"]!=ASSETS["ga_dxf"].git_blob:
            raise ValueError("view/source mismatch")
        records,crossing=window_subset(records,view["bounds"],view["layers"])
        x0,y0,x1,y1=view["bounds"]
        texts=[t for t in texts if x0<=t["xy"][0]<=x1 and y0<=t["xy"][1]<=y1]
        titles=deck_title_candidates(texts,inventory)
    faces,diagnostics=reconstruct(records,merge_layers=view is not None)
    links=matches(texts,faces,inventory)
    scale_votes=Counter()
    for l in links:
        for scale in {h["meters_per_unit"] for c in l["candidates"] for h in c["area_scale_hypotheses"]}:
            scale_votes[str(scale)]+=1
    report={"schema_version":VERSION,"linework_stats":stats,
            "linework_used":len(records),"layer_elevation_groups":len(diagnostics),
            "skipped_groups":sum(g["status"]!="COMPLETE" for g in diagnostics),
            "polygonized_face_candidates":len(faces),
            "faces_with_source_refs":sum(bool(r["source_line_ids"]) for r,_ in faces),
            "cut_edges":sum(g.get("cut_edges",0) for g in diagnostics),
            "dangles":sum(g.get("dangles",0) for g in diagnostics),
            "invalid_rings":sum(g.get("invalid_rings",0) for g in diagnostics),
            "deck_title_candidates":len(titles),"analyst_view_supplied":view is not None,
            "crossing_lines_excluded":crossing,
            "relevant_labels_with_face":sum(bool(l["candidates"]) for l in links),
            "area_scale_hypotheses":dict(sorted(scale_votes.items())),
            "calibration":scale_diagnostics(dims),
            "verified_deck_polygons":0,"verified_room_polygons":0,
            "geometry_gate":"AWAITING_HUMAN_REVIEW","training_gate":"BLOCKED",
            "limitations":"Native drawing coordinates, not metric; exact noding only; all faces including furniture/symbols are unreviewed; no automatic deck segmentation; nested block support is partial."}
    packet={"source":{"revision":REVISION,"git_blob":ASSETS["ga_dxf"].git_blob,
                       "license":LICENSE,"attribution":ATTRIBUTION,"url":SOURCE_URL},
            "view":view,"linework":[r for r,_ in records],"faces":[r for r,_ in faces],
            "diagnostics":diagnostics,"titles":titles,"dimensions":dims,"texts":texts,
            "label_matches":links}
    return report,packet


def run(raw,out,*,academic_noncommercial=False,view_path=None):
    import ezdxf
    if not academic_noncommercial:
        raise PermissionError("explicit non-commercial research acknowledgement required")
    paths={};assets={}
    for key in ("license","metadata","ga_dxf"):
        paths[key],assets[key]=acquire(key,Path(raw)/REVISION,academic_noncommercial=True)
    view=json.loads(Path(view_path).read_text(encoding="utf-8")) if view_path else None
    report,packet=build(ezdxf.readfile(paths["ga_dxf"]),
                         json.loads(paths["metadata"].read_text(encoding="utf-8")),view=view)
    report["source"]={**packet["source"],"assets":assets}
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    (out/"topology.local.json").write_text(json.dumps(packet,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps(report,indent=2,allow_nan=False))
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw",type=Path,default=Path("data/raw/gunnerus"))
    p.add_argument("--output",type=Path,default=Path("data/processed/gunnerus-topology"))
    p.add_argument("--view",type=Path)
    p.add_argument("--academic-noncommercial",action="store_true",required=True)
    a=p.parse_args()
    run(a.raw,a.output,academic_noncommercial=a.academic_noncommercial,view_path=a.view)

if __name__=="__main__":
    main()
