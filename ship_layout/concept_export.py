"""Metric DXF and scale-consistent SVG; exact roundtrip check before publication."""
from html import escape
from math import isclose
from .metric_geometry import polygon
from .metric_bridge import room_polygon,ring,free_deck

def entities(c,layout):
    s=c.scenario;ox,oy=c.mapping["origin_m"];d=s.delta_m
    rings=[];labels=[];access=[]
    free=free_deck(c.raw) if s.hull is not None else None
    def add(layer,spec):
        for r in [spec["shell"]]+spec["holes"]:rings.append((layer,[tuple(map(float,p)) for p in r[:-1]]))
    add("DECK",c.raw["boundary"]);add("CIRCULATION",c.raw["circulation"])
    for x in c.raw["exclusions"]:add("FIXED",x)
    for p in layout:
        x,y=ox+p.x*d,oy+p.y*d;w,h=p.w*d,p.h*d
        if s.hull is None:
            rings.append(("ROOM",[(x,y),(x+w,y),(x+w,y+h),(x,y+h)]))
            labels.append((p.room_id,(x+w/2,y+h/2)))
        else:
            # Rooms that follow the hull: the clipped outline, labelled at its
            # centroid, or inside it when the outline is too curved for that.
            g=room_polygon(c.raw,s,(ox,oy),p,free)
            rings.append(("ROOM",[tuple(v) for v in ring(g)[:-1]]))
            at=g.centroid if g.contains(g.centroid) else g.representative_point()
            labels.append((p.room_id,(at.x,at.y)))
        access.append((ox+(p.access[0]+.5)*d,oy+(p.access[1]+.5)*d))
    return rings,labels,access

def export_design(c,layout,out,stem):
    import ezdxf
    from ezdxf.enums import TextEntityAlignment
    c.validate(layout)
    rings,labels,access=entities(c,layout)
    doc=ezdxf.new("R2010");doc.units=6 # metres
    m=doc.modelspace()
    for name,color in (("DECK",7),("CIRCULATION",8),("FIXED",1),("ROOM",4),("LABEL",7),("ACCESS",3)):
        doc.layers.new(name,dxfattribs={"color":color})
    for layer,pts in rings:m.add_lwpolyline(pts,close=True,dxfattribs={"layer":layer})
    for name,xy in labels:m.add_text(name,dxfattribs={"layer":"LABEL","height":.2}).set_placement(xy,align=TextEntityAlignment.MIDDLE_CENTER)
    for xy in access:m.add_circle(xy,.07,dxfattribs={"layer":"ACCESS"})
    dx=out/(stem+".dxf");doc.saveas(dx)
    check=ezdxf.readfile(dx);model=check.modelspace()
    def xy(v):return (float(v[0]),float(v[1]))
    def equal(a,b):return len(a)==len(b) and all(isclose(x,y,rel_tol=0,abs_tol=1e-8) for x,y in zip(a,b))
    actual=list(model.query("LWPOLYLINE"))
    if check.units!=6 or len(actual)!=len(rings):raise RuntimeError("DXF units or ring count mismatch")
    for ent,(layer,pts) in zip(actual,rings):
        values=list(ent.get_points("xy"))
        if ent.dxf.layer!=layer or not ent.closed or len(values)!=len(pts) or any(not equal(xy(a),b) for a,b in zip(values,pts)):
            raise RuntimeError("DXF geometric roundtrip mismatch")
    text=list(model.query("TEXT"));marks=list(model.query("CIRCLE"))
    if len(text)!=len(labels) or len(marks)!=len(access):raise RuntimeError("DXF label/access count mismatch")
    for ent,(label,pos) in zip(text,labels):
        if ent.dxf.text!=label or not equal(xy(ent.get_placement()[1]),pos):raise RuntimeError("DXF label mismatch")
    for ent,pos in zip(marks,access):
        if not equal(xy(ent.dxf.center),pos):raise RuntimeError("DXF access mismatch")
    x0,y0,x1,y1=polygon(c.raw["boundary"]).bounds;pad=.8
    # SVG uses downward y; map every point through same metric transform.
    def point(p):return f"{p[0]-x0:.9g},{y1-p[1]:.9g}"
    width=x1-x0+2*pad;height=y1-y0+2*pad
    palette={"DECK":"#fff","CIRCULATION":"#b9c7d4","FIXED":"#687788","ROOM":"#c5e3dc"}
    svg=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-pad} {-pad} {width} {height}">',
         f'<rect x="{-pad}" y="{-pad}" width="{width}" height="{height}" fill="#f8fafc"/>']
    # Even-odd rule preserves holes; render each original polygon as a compound path.
    def draw(spec,layer):
        paths=[]
        for ring in [spec["shell"]]+spec["holes"]:
            paths.append("M "+" L ".join(point(p) for p in ring[:-1])+" Z")
        svg.append(f'<path d="{" ".join(paths)}" fill="{palette[layer]}" fill-rule="evenodd" stroke="#263b4c" stroke-width=".045"/>')
    draw(c.raw["boundary"],"DECK");draw(c.raw["circulation"],"CIRCULATION")
    for spec in c.raw["exclusions"]:draw(spec,"FIXED")
    for layer,pts in rings:
        if layer=="ROOM":draw({"shell":[*pts,pts[0]],"holes":[]},"ROOM")
    for name,p in labels:svg.append(f'<text x="{p[0]-x0}" y="{y1-p[1]}" font-family="sans-serif" font-size=".24" text-anchor="middle" fill="#152a38">{escape(name)}</text>')
    for p in access:svg.append(f'<circle cx="{p[0]-x0}" cy="{y1-p[1]}" r=".07" fill="#21795e"/>')
    svg.append(f'<text x="0" y="-.25" font-family="sans-serif" font-size=".26" fill="#263b4c">{escape(stem)} · metres · concept only</text>')
    svg.append("</svg>")
    sp=out/(stem+".svg");sp.write_text("\n".join(svg),encoding="utf-8")
    return {"dxf":dx.name,"svg":sp.name,"dxf_roundtrip_pass":True,"units":"m"}
