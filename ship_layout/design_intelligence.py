"""Audited physical design assessment and preference-based selection.
Secondary decision support, not new solver objectives or statutory checks.
"""
from dataclasses import asdict
from math import isfinite,isclose
from itertools import combinations
from html import escape
from .model import distances,keys
from .metric_geometry import polygon
from .validator import objectives
from .search import dominates
from .suite import canonical_hash

VERSION="engineering-intelligence-v1"
CRITERIA=("relationship_access","worst_path_ratio","compactness","contiguous_reserve","room_occupancy")
DEFAULT={"version":VERSION,"weights":{"relationship_access":.5,"worst_path_ratio":.25,"compactness":0.,"contiguous_reserve":.25,"room_occupancy":0.},"shortlist_size":4,"min_footprint_distance":.15}
DESCRIPTIONS={
 "relationship_access":"Weighted mean corridor-cell-center distance; normalized by maximum discrete path bound",
 "worst_path_ratio":"Largest room path / its declared path limit",
 "compactness":"Bounding-box gap / rectangular grid envelope area",
 "contiguous_reserve":"One minus largest unallocated polygon component / usable deck area",
 "room_occupancy":"One minus occupied room area / usable deck area"}

def preferences(raw):
    keys(raw,("version","weights","shortlist_size","min_footprint_distance"))
    if raw["version"]!=VERSION:raise ValueError("unsupported preference schema")
    w=raw["weights"];keys(w,CRITERIA)
    if any(type(v) not in (int,float) or not isfinite(v) or not 0<=v<=1 for v in w.values()) or sum(w.values())<=0:
        raise ValueError("weights must be finite in [0,1], at least one positive")
    n=raw["shortlist_size"];d=raw["min_footprint_distance"]
    if type(n) is not int or not 1<=n<=8 or type(d) not in (int,float) or not isfinite(d) or not 0<=d<=1:
        raise ValueError("invalid shortlist controls")
    return {"version":VERSION,"weights":{k:w[k]/sum(w.values()) for k in CRITERIA},"shortlist_size":n,"min_footprint_distance":d}

def layout_key(layout):
    return canonical_hash([asdict(p) for p in sorted(layout)])

class ObservedPool:
    """Bounded deterministic hash sample of already audited solver incumbents.
    Sampling is not a uniform sample of all feasible designs. Final Pareto front
    always added separately; sample can contain dominated incumbents.
    """
    def __init__(self,capacity=24):
        if type(capacity) is not int or not 1<=capacity<=128:raise ValueError("invalid pool capacity")
        self.capacity=capacity;self.rows={};self.observations=0
    def add(self,score,layout,method,t):
        self.observations+=1;k=layout_key(layout)
        if k in self.rows:return
        if len(self.rows)>=self.capacity:
            worst=max(self.rows)
            if k>=worst:return
            del self.rows[worst]
        self.rows[k]=(score,tuple(sorted(layout)),method,t)

def _parts(g):
    if g.is_empty:return []
    if g.geom_type=="Polygon":return [g]
    return [p for q in getattr(g,"geoms",()) for p in _parts(q)]

def _ratio(a,b):
    return a/b if b else None

def assess(c,layout):
    from shapely.geometry import box,Polygon
    from shapely.ops import unary_union
    s=c.scenario;d=s.delta_m;audit=c.validate(layout)
    q=objectives(s,layout)
    if not audit["engineering_pass"] or audit["raw_objectives"]!=list(q):raise RuntimeError("assessment requires audited layout")
    boundary=polygon(c.raw["boundary"]);hall=polygon(c.raw["circulation"])
    fixed=unary_union([polygon(v) for v in c.raw["exclusions"]])
    usable=boundary.difference(hall.union(fixed))
    # Rooms that follow the hull carry their clipped outline.
    room_poly={r["room_id"]:Polygon(r["polygon_m"]) if "polygon_m" in r else box(r["x_m"],r["y_m"],r["x_m"]+r["w_m"],r["y_m"]+r["h_m"]) for r in audit["rooms"]}
    occupied=unary_union(list(room_poly.values()));free=usable.difference(occupied)
    parts=sorted(_parts(free),key=lambda p:p.area,reverse=True)
    if not isclose(usable.area,occupied.area+free.area,rel_tol=1e-9,abs_tol=1e-7):raise RuntimeError("usable area balance mismatch")
    if not isclose(boundary.area,hall.area+fixed.area+usable.area,rel_tol=1e-9,abs_tol=1e-7):raise RuntimeError("deck area balance mismatch")
    if usable.area<=0:raise RuntimeError("no usable area")
    by={p.room_id:p for p in layout};paths={};relations=[]
    for a,b,w in s.relations:
        source=by[a].access
        if source not in paths:paths[source]=distances(s.corridor,source)
        steps=paths[source][by[b].access]
        relations.append({"a":a,"b":b,"weight":w,"corridor_path_m":steps*d,"weighted_path_m":w*steps*d,
                          "adjacent":room_poly[a].boundary.intersection(room_poly[b].boundary).length>1e-8})
    weight=sum(r["weight"] for r in relations);weighted=sum(r["weighted_path_m"] for r in relations)
    if not isclose(weighted,q[0]*d,rel_tol=1e-9,abs_tol=1e-7):raise RuntimeError("relationship path mismatch")
    rules={r["room_id"]:r for r in audit["rules"]}
    raw_rooms={r["id"]:r for r in c.raw["rooms"]}
    rooms=[]
    for r in audit["rooms"]:
        rid=r["room_id"];rule=c.spec["rooms"][rid];v=rules[rid]
        rooms.append({"room_id":rid,"zone":rule["zone"],"area_m2":r["area_m2"],"area_margin_m2":r["area_m2"]-raw_rooms[rid]["min_area_m2"],
                      "min_side_margin_m":v["min_side_actual_m"]-rule["min_side_m"],"wall_contact_margin_m":v["available_wall_contact_m"]-rule["min_contact_m"],
                      "path_to_endpoint_m":v["corridor_center_path_m"],"path_limit_m":rule["max_corridor_path_m"],
                      "path_margin_m":rule["max_corridor_path_m"]-v["corridor_center_path_m"],
                      "path_ratio":v["corridor_center_path_m"]/rule["max_corridor_path_m"]})
        if "polygon_m" in r:
            rooms[-1].update({"polygon_m":r["polygon_m"],"fill":r["fill"]})
    zones=[]
    for name,g in sorted(c.zones.items()):
        z=g.intersection(usable);assigned=[rid for rid,r in c.spec["rooms"].items() if r["zone"]==name]
        used=z.intersection(occupied).area
        zones.append({"zone":name,"usable_m2":z.area,"occupied_m2":used,"unallocated_m2":z.area-used,
                      "occupancy":_ratio(used,z.area),"assigned_room_count":len(assigned),"assigned_room_area_m2":sum(room_poly[rid].area for rid in assigned)})
    largest=parts[0].area if parts else 0.
    worst=max(r["path_ratio"] for r in rooms)
    losses={"relationship_access":q[0]/max(1,weight*(len(s.corridor)-1)),
            "worst_path_ratio":worst,"compactness":q[1]/(s.width*s.height),
            "contiguous_reserve":1-largest/usable.area,"room_occupancy":1-occupied.area/usable.area}
    if any(not isfinite(v) or v< -1e-7 or v>1+1e-7 for v in losses.values()):raise RuntimeError("invalid normalized criterion")
    losses={k:min(1.,max(0.,v)) for k,v in losses.items()}
    return {"objectives":list(q),"engineering_pass":True,
            "area":{"deck_m2":boundary.area,"corridor_m2":hall.area,"fixed_union_m2":fixed.area,"usable_m2":usable.area,
                    "room_m2":occupied.area,"unallocated_m2":free.area,"occupancy":occupied.area/usable.area,
                    "grid_discarded_m2":c.mapping["discarded_usable_area_m2"],"bbox_gap_m2":q[1]*d*d,
                    "free_component_count":len(parts),"largest_free_component_m2":largest,"largest_free_fraction_of_usable":largest/usable.area,
                    "free_component_areas_m2":[p.area for p in parts],"free_corridor_contact_m":free.boundary.intersection(hall.boundary).length},
            "access":{"weighted_mean_relationship_path_m":_ratio(weighted,weight),"max_room_endpoint_path_m":max(r["path_to_endpoint_m"] for r in rooms),
                      "mean_room_endpoint_path_m":sum(r["path_to_endpoint_m"] for r in rooms)/len(rooms),"worst_path_ratio":worst,
                      "limiting_room_ids":[r["room_id"] for r in rooms if isclose(r["path_ratio"],worst,abs_tol=1e-10)],
                      "relationships":sorted(relations,key=lambda r:(-r["weighted_path_m"],r["a"],r["b"]))},
            "zones":zones,"rooms":rooms,"losses":losses}

def footprint_distance(a,b):
    aa={p.room_id:p for p in a};bb={p.room_id:p for p in b}
    if not aa or set(aa)!=set(bb) or len(aa)!=len(a) or len(bb)!=len(b):raise ValueError("same unique room program required")
    ious=[]
    for rid,p in aa.items():
        q=bb[rid];inter=max(0,min(p.x+p.w,q.x+q.w)-max(p.x,q.x))*max(0,min(p.y+p.h,q.y+q.h)-max(p.y,q.y))
        ious.append(inter/(p.w*p.h+q.w*q.h-inter))
    return {"footprint_distance":1-sum(ious)/len(aa),"access_change_fraction":sum(aa[k].access!=bb[k].access for k in aa)/len(aa)}

def build(c,archive,pool,raw_preferences):
    prefs=preferences(raw_preferences)
    front={layout_key(l):(q,l) for q,l in archive}
    candidates=dict(pool.rows)
    for k,(q,l) in front.items():
        if k not in candidates:candidates[k]=(q,l,"pareto_archive",None)
    ids={layout_key(l):f"design-{i+1:03d}" for i,(q,l) in enumerate(archive)}
    rows=[];layouts={}
    for i,(k,(q,l,method,t)) in enumerate(sorted(candidates.items())):
        did=ids.get(k,f"observed-{i+1:03d}")
        m=assess(c,l)
        if m["objectives"]!=list(q):raise RuntimeError("candidate objective mismatch")
        contribution={v:prefs["weights"][v]*m["losses"][v] for v in CRITERIA}
        rows.append({"id":did,"layout_sha256":k,"pareto_representative":k in front,
                     "dominated_on_original_objectives":any(dominates(p,q) for p,_ in archive),
                     "origin_method":method,"observed_s":t,"assessment":m,"placements":[{**asdict(p),"access":list(p.access)} for p in l],
                     "preference_loss":sum(contribution.values()),"weighted_loss_contributions":contribution})
        layouts[did]=l
    rows.sort(key=lambda r:(r["preference_loss"],r["layout_sha256"]))
    for i,r in enumerate(rows):r["preference_rank"]=i+1
    chosen=[];pair_rows=[]
    for r in rows:
        did=r["id"];ds=[footprint_distance(layouts[did],layouts[v])["footprint_distance"] for v in chosen]
        if not ds or min(ds)+1e-12>=prefs["min_footprint_distance"] and min(ds)>1e-12:
            chosen.append(did)
            if len(chosen)>=prefs["shortlist_size"]:break
    for a,b in combinations(chosen,2):pair_rows.append({"a":a,"b":b,**footprint_distance(layouts[a],layouts[b])})
    best=rows[0] if rows else None
    if best:
        for r in rows:
            r["tradeoff_vs_preferred"]={k:r["assessment"]["losses"][k]-best["assessment"]["losses"][k] for k in CRITERIA}
    report={"version":VERSION,"preferences":prefs,"criteria":DESCRIPTIONS,
            "observed_callback_count":pool.observations,"retained_sample_count":len(pool.rows),"evaluated_count":len(rows),
            "preferred_id":best["id"] if best else None,"shortlist_ids":chosen,"shortlist_distances":pair_rows,"alternatives":rows,
            "notes":["Post-search preference ranking of observed audited candidates only; does not change optimization objectives or certify global optimality.",
                     "Additional candidates may be dominated on original two objectives; original Pareto archive remains unchanged.",
                     "Free area is geometric residual, not certified usable space or proof of new room fit. Components can touch only at points; area components exclude lines.",
                     "Corridor paths are discrete cell-center proxies, not escape analysis. Zone areas can overlap and must not be summed.",
                     "Weights are user preferences, not engineering standards. Loss scales are fixed scenario-derived, not candidate min/max. Zero relationship weight gives zero relationship loss."]}
    return report,layouts

def html_report(report):
    def e(v):return escape(str(v),quote=True)
    def f(v):return "N/A" if v is None else f"{v:.3f}"
    rows=[]
    for r in report["alternatives"]:
        m=r["assessment"];a=m["area"];p=m["access"];ex=r.get("exports",{})
        links=" · ".join(f'<a href="{e(ex[k])}">{k.upper()}</a>' for k in ("svg","dxf") if k in ex)
        rows.append(f'<tr><td>{e(r["id"])}{" ★" if r["id"]==report["preferred_id"] else ""}</td><td>{f(r["preference_loss"])}</td><td>{f(a["unallocated_m2"])}</td><td>{f(a["largest_free_component_m2"])}</td><td>{f(p["weighted_mean_relationship_path_m"])}</td><td>{f(p["max_room_endpoint_path_m"])}</td><td>{e(r["pareto_representative"])}</td><td>{links}</td></tr>')
    notes="".join("<li>"+e(v)+"</li>" for v in report["notes"])
    weights=" · ".join(f"{e(k)} {v:.0%}" for k,v in report["preferences"]["weights"].items())
    gallery=[]
    for r in report["alternatives"]:
        if r["id"] not in report["shortlist_ids"] or "exports" not in r:continue
        gallery.append(f'<article><h2>{e(r["id"])}</h2><img src="{e(r["exports"]["svg"])}" alt="Audited metric layout"><p>Preference loss {f(r["preference_loss"])} · <a href="{e(r["exports"]["dxf"])}">DXF</a></p></article>')
    return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Engineering design intelligence</title><style>body{font:15px system-ui,sans-serif;color:#172d3c;background:#f5f7fa;max-width:1200px;margin:auto;padding:32px}h1{font-size:28px}article,section{background:white;border:1px solid #dce5eb;border-radius:8px;padding:18px;margin:16px 0}img{width:100%;max-height:320px;object-fit:contain}table{border-collapse:collapse;width:100%}td,th{padding:10px;text-align:left;border-bottom:1px solid #dce5eb}th{background:#e9eff4}a{color:#176587}.scroll{overflow:auto}.gallery{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}</style><h1>Engineering design intelligence</h1><p>Single-deck concept design · independently audited alternatives · lower preference loss is better</p><section><b>Preferred: '+e(report["preferred_id"])+'</b><p>'+weights+'</p><p>Observed pool and original Pareto front; no certification.</p></section><div class="gallery">'+''.join(gallery)+'</div><section class="scroll"><table><thead><tr><th>Alternative</th><th>Preference loss</th><th>Free m²</th><th>Largest reserve m²</th><th>Weighted path m</th><th>Max endpoint path m</th><th>Pareto rep.</th><th>Exports</th></tr></thead><tbody>'+''.join(rows)+'</tbody></table></section><section><h2>Interpretation and limitations</h2><ul>'+notes+'</ul></section></html>'
