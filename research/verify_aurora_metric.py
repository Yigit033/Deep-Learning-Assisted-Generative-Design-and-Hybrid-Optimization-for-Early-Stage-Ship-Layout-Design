"""Check a source dimension's actual vector endpoints; never invent geometry."""
import hashlib,json,math,statistics,urllib.request
from pathlib import Path
import pymupdf
from extract_real_geometry import frame_scale,rect
URL="https://bio.au.dk/fileadmin/aar.au.dk/Billeder/Forskning/Forskningsinfrastruktur/AURORA/1230-01-01_A_General_Arrangement.pdf"
SHA="e29da4aac0bb1532e7c243997dbc4a426b16f25934fe303810996db970b783c2"
def main():
    with urllib.request.urlopen(URL,timeout=30) as r:raw=r.read(32*1024*1024+1)
    assert hashlib.sha256(raw).hexdigest()==SHA
    with pymupdf.open(stream=raw,filetype="pdf") as doc:
        p=doc[0];crop=rect(p,[645/1496,765/1024,1148/1496,950/1024])
        hit=[r*p.rotation_matrix for r in p.search_for("5600") if crop.contains(r*p.rotation_matrix)]
        assert len(hit)==1 and hit[0].height>hit[0].width
        label=hit[0];cx=(label.x0+label.x1)/2;cy=(label.y0+label.y1)/2
        lines=[]
        for path in p.get_drawings():
            for item in path["items"]:
                if item[0]=="l":
                    a,b=item[1]*p.rotation_matrix,item[2]*p.rotation_matrix
                    if a.distance_to(b)>.01:lines.append((a,b))
        vertical=[(abs((a.x+b.x)/2-cx),a,b) for a,b in lines if crop.contains(a) and crop.contains(b) and abs(a.x-b.x)<.15 and abs(a.y-b.y)>10 and min(a.y,b.y)<=cy<=max(a.y,b.y) and abs((a.x+b.x)/2-cx)<=15]
        vertical.sort(key=lambda t:(t[0],-abs(t[1].y-t[2].y)))
        assert vertical
        distance,a,b=vertical[0];length=a.distance_to(b)
        endpoint=[]
        for e,other in [(a,b),(b,a)]:
            horizontal=[];oblique=[]
            for u,v in lines:
                if u.distance_to(a)<.005 and v.distance_to(b)<.005:continue
                if v.distance_to(a)<.005 and u.distance_to(b)<.005:continue
                # Only actual source lines passing within 0.5 pt of endpoint.
                dx,dy=v.x-u.x,v.y-u.y;l=math.hypot(dx,dy)
                if abs(dy)<=.15 and abs(u.y-e.y)<=.5 and min(u.x,v.x)-.5<=e.x<=max(u.x,v.x)+.5 and l>=2:
                    horizontal.append(round(l,4))
                if min(e.distance_to(u),e.distance_to(v))<=.5 and .25<=l<=8 and abs(dx)>.1 and abs(dy)>.1:
                    far=v if e.distance_to(u)<e.distance_to(v) else u
                    if (far.y-e.y)*(other.y-e.y)>0:oblique.append({"length_pt":round(l,4),"side":"left" if far.x<e.x else "right"})
            endpoint.append({"horizontal_support_lengths_pt":sorted(set(horizontal))[:12],
                 "inward_oblique_support":oblique[:20],"two_sided_arrow_candidate":set(x["side"] for x in oblique)=={"left","right"}})
        longitudinal=frame_scale(p,crop)
        transverse=5.6/length
        nominal=100*.0254/72
        report={"schema":"source-dimension-endpoint-evidence-v1","id":"aurora","source_sha256":SHA,"view":"main","label_mm":5600,
          "source_line_length_pt":length,"nearest_line_offset_pt":distance,"nominal_scale_m_per_pt":nominal,
          "transverse_scale_candidate_m_per_pt":transverse,"nominal_transverse_error_pct":100*(transverse/nominal-1),
          "longitudinal_scale_candidate":longitudinal,"axis_scale_difference_pct":100*(longitudinal["m_per_pt"]/transverse-1),
          "endpoints":endpoint,"endpoint_geometry_support_both":all(e["horizontal_support_lengths_pt"] or e["two_sided_arrow_candidate"] for e in endpoint),
          "certified_metric_geometry":False,"approved_rooms":0,"training_eligible":False,"synthetic_generated":0}
        Path("aurora_metric_anchor_report.json").write_text(json.dumps(report,indent=2))
        print("AURORA_ANCHOR "+json.dumps(report),flush=True)
if __name__=="__main__":main()
