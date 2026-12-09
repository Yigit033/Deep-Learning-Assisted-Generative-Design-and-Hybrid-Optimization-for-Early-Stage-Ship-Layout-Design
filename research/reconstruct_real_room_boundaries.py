"""Real-only, visually seeded wall-support reconstruction.
Input seeds locate observed source boundaries; they are NOT geometry labels.
No invented training data. Only aggregate factual diagnostics are exported.
"""
import hashlib,json,math,statistics,urllib.request
from pathlib import Path
import pymupdf
from shapely.geometry import box
from extract_real_geometry import frame_scale,rect
ROOT=Path(__file__).parent
CFG=json.loads((ROOT/"real_room_boundary_seeds.json").read_text())
E=json.loads((ROOT/"real_vessel_source_evidence.json").read_text())
S={r["id"]:r for r in E["results"] if r.get("sha256")}
def acquire(k):
    r=S[k]
    with urllib.request.urlopen(r["url"],timeout=30) as f:raw=f.read(32*1024*1024+1)
    if len(raw)>32*1024*1024 or hashlib.sha256(raw).hexdigest()!=r["sha256"]:raise ValueError("source hash mismatch")
    return raw
def merge(intervals):
    result=[]
    for a,b in sorted(intervals):
        if b<=a:continue
        if result and a<=result[-1][1]+.05:result[-1][1]=max(result[-1][1],b)
        else:result.append([a,b])
    return result
def support(lines,axis,pos,lo,hi,tol=.25):
    clips=[(max(lo,a),min(hi,b)) for p,a,b in lines[axis] if abs(p-pos)<=tol and b>lo and a<hi]
    merged=merge(clips)
    covered=sum(b-a for a,b in merged)
    gaps=[];last=lo
    for a,b in merged:
        if a>last:gaps.append(a-last)
        last=b
    if hi>last:gaps.append(hi-last)
    return min(1.,covered/(hi-lo)),max(gaps,default=0.),len(clips)
def vector_lines(page):
    lines={"x":[],"y":[]}
    for path in page.get_drawings():
        for item in path["items"]:
            if item[0]=="l":pairs=[(item[1],item[2])]
            elif item[0]=="re":
                r=item[1];points=[r.tl,r.tr,r.br,r.bl,r.tl];pairs=list(zip(points,points[1:]))
            elif item[0]=="qu":
                q=item[1];points=[q.ul,q.ur,q.lr,q.ll,q.ul];pairs=list(zip(points,points[1:]))
            else:continue
            for a,b in pairs:
                a=a*page.rotation_matrix;b=b*page.rotation_matrix
                dx,dy=abs(a.x-b.x),abs(a.y-b.y)
                if dx<=.12 and dy>=.5:lines["x"].append(((a.x+b.x)/2,min(a.y,b.y),max(a.y,b.y)))
                if dy<=.12 and dx>=.5:lines["y"].append(((a.y+b.y)/2,min(a.x,b.x),max(a.x,b.x)))
    return lines
def choose(lines,axis,target,lo,hi,search):
    # Actual source axes within a predeclared screenshot tolerance.
    candidates=sorted({round(p,3) for p,a,b in lines[axis] if abs(p-target)<=search and b>lo and a<hi})
    if not candidates:return None
    # Rank coverage before proximity, never optimize against printed room area.
    rated=[(support(lines,axis,p,lo,hi)[0],-abs(p-target),p) for p in candidates]
    return max(rated)[2]
def room(lines,seed,search,metric):
    x,y,X,Y=seed
    axes=[choose(lines,"x",x,y,Y,search),choose(lines,"y",y,x,X,search),choose(lines,"x",X,y,Y,search),choose(lines,"y",Y,x,X,search)]
    if any(p is None for p in axes):return {"status":"unresolved_missing_axis"},None
    a,b,c,d=axes
    if c<=a or d<=b:return {"status":"unresolved_inverted"},None
    edges=[support(lines,"x",a,b,d),support(lines,"y",b,a,c),support(lines,"x",c,b,d),support(lines,"y",d,a,c)]
    lengths=[d-b,c-a,d-b,c-a]
    weighted=sum(l*e[0] for l,e in zip(lengths,edges))/sum(lengths)
    p=box(a,b,c,d)
    r={"status":"source_supported_rectangle_candidate" if min(e[0] for e in edges)>=.95 else "partial_boundary_hypothesis",
       "edge_coverage":[round(e[0],6) for e in edges],"perimeter_coverage":weighted,
       "largest_uncovered_interval_pt":max(e[1] for e in edges),"source_line_support_counts":[e[2] for e in edges],
       "area_pt2":p.area,"span_pt":[c-a,d-b],"max_seed_displacement_pt":max(abs(u-v) for u,v in zip(axes,seed)),
       "room_approved":False}
    if metric:
        r.update(area_m2_working=p.area*metric**2,max_uncovered_m_working=r["largest_uncovered_interval_pt"]*metric)
    return r,p
def sally_scale(lines,rx,ry):
    # Visible 80 ft dimension; drawing line may be split around the label.
    # Endpoint locations are selected by independent vertical extension support.
    a,b,y=358*rx,696*rx,412*ry
    extensions=[]
    for target in (a,b):
        c=[(abs(p-target),p,lo,hi) for p,lo,hi in lines["x"]
           if abs(p-target)<=2*rx and lo<=y+2*ry and hi>=y-2*ry and hi-lo>=4*ry]
        if not c:return {"status":"unresolved_extension_line","m_per_pt_working":None}
        extensions.append(min(c)[1])
    a,b=extensions
    if b<=a:return {"status":"unresolved_inverted_dimension","m_per_pt_working":None}
    axes=sorted({round(p,3) for p,lo,hi in lines["y"] if abs(p-y)<=2*ry and hi>a and lo<b})
    if not axes:return {"status":"unresolved_dimension_axis","m_per_pt_working":None}
    candidates=[(support(lines,"y",p,a,b),-abs(p-y),p) for p in axes]
    (coverage,gap,n),_,axis=max(candidates)
    # Check that both endpoints touch actual horizontal support on chosen axis.
    ends=[any(abs(p-axis)<=.25 and lo-.5<=v<=hi+.5 for p,lo,hi in lines["y"]) for v in (a,b)]
    length=b-a
    expected=2*12*.0254/(3/32*72) # half-size print, as marked in drawing
    metric=24.384/length
    accepted=coverage>=.85 and all(ends) and abs(metric/expected-1)<=.03
    return {"status":"working_scale_candidate" if accepted else "unresolved_dimension_support",
      "printed_m":24.384,"source_length_pt":length,"axis_coverage":coverage,"largest_gap_pt":gap,
      "endpoint_horizontal_support":ends,"extension_support_count":len(extensions),
      "nominal_half_print_m_per_pt":expected,"relative_difference":metric/expected-1,
      "m_per_pt_working":metric if accepted else None,"endpoint_geometry_verified":False,
      "basis":"source dimension and half-size title block; not certified"}
def inspect(key,cfg):
    with pymupdf.open(stream=acquire(key),filetype="pdf") as doc:
        page=doc[0];rx=page.rect.width/cfg["image"][0];ry=page.rect.height/cfg["image"][1]
        lines=vector_lines(page)
        scale=None
        if key=="aurora":
            scale={"m_per_pt_working":100*.0254/72,"basis":"printed 1:100 and previous two-axis evidence; not certified"}
        if key=="sally_ride":scale=sally_scale(lines,rx,ry)
        metric=scale["m_per_pt_working"] if scale else None
        results=[];polys={}
        for name,view,coords in cfg["rooms"]:
            seed=[coords[0]*rx,coords[1]*ry,coords[2]*rx,coords[3]*ry]
            r,p=room(lines,seed,2.5*max(rx,ry),metric)
            r.update(id=name,view=view)
            results.append(r)
            if p is not None:polys[name]=(view,p)
        # Geometry proximity is not a portal: require same view and report distance
        # and overlap, never infer traversability from a gap.
        adjacency=[]
        for i,(a,(v,p)) in enumerate(polys.items()):
            for b,(w,q) in list(polys.items())[i+1:]:
                if v!=w:continue
                dist=p.distance(q);overlap=p.intersection(q).area
                if dist<=4*max(rx,ry) or overlap>0:
                    adjacency.append({"a":a,"b":b,"distance_pt":dist,"overlap_pt2":overlap,
                       "distance_m_working":dist*metric if metric else None,"portal_verified":False})
        return {"id":key,"source_sha256":S[key]["sha256"],"scale":scale,"rooms":results,"nearby_pairs":adjacency,
           "approved_rooms":0,"verified_portals":0,"training_eligible":False}
def main():
    out={"schema":"real-only-boundary-support-v1","results":[],"synthetic_generated":0,"training_admissions":0}
    for key,cfg in CFG.items():
        r=inspect(key,cfg);out["results"].append(r);print("BOUNDARY "+json.dumps(r,separators=(",",":")),flush=True)
    assert sum(len(r["rooms"]) for r in out["results"])==sum(len(c["rooms"]) for c in CFG.values())
    Path("room_boundary_report.json").write_text(json.dumps(out,indent=2))
if __name__=="__main__":main()
