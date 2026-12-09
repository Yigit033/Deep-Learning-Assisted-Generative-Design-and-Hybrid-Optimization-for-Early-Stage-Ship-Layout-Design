"""Local straight partition transfer for simple, possibly nonrectangular polygons.

No snapping, repair, inferred mobility, or claimed regulatory compliance.
A unique facing orthogonal segment is required; multiple possibilities are rejected.
"""
from dataclasses import dataclass
from shapely.geometry import box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

EPS=1e-8
@dataclass(frozen=True)
class Segment:
    axis:str
    sign:int
    a:float
    b:float
    lo:float
    hi:float
    @property
    def gap(self):return self.sign*(self.b-self.a)
    def strip(self,x,y):
        if x==y:return box(0,0,0,0).difference(box(-1,-1,1,1))
        return box(min(x,y),self.lo,max(x,y),self.hi) if self.axis=="x" else box(self.lo,min(x,y),self.hi,max(x,y))

def edges(g):
    pts=list(orient(g,sign=1).exterior.coords)
    # Merge contiguous collinear edges, including ring wraparound, without changing shape.
    changed=True
    pts=pts[:-1]
    while changed and len(pts)>3:
        changed=False
        for i,p in enumerate(pts):
            a=pts[i-1];b=pts[(i+1)%len(pts)]
            if (a[0]==p[0]==b[0] and min(a[1],b[1])<=p[1]<=max(a[1],b[1])) or (a[1]==p[1]==b[1] and min(a[0],b[0])<=p[0]<=max(a[0],b[0])):
                pts.pop(i);changed=True;break
    for a,b in zip(pts,pts[1:]+pts[:1]):
        if a[0]==b[0] and a[1]!=b[1]:
            yield ("x",1 if b[1]>a[1] else -1,a[0],min(a[1],b[1]),max(a[1],b[1]))
        if a[1]==b[1] and a[0]!=b[0]:
            yield ("y",-1 if b[0]>a[0] else 1,a[1],min(a[0],b[0]),max(a[0],b[0]))

def identify(a,b,wall):
    if a.interiors or b.interiors:raise ValueError("Mutable rooms with holes are not supported")
    if a.intersection(b).area>EPS:raise ValueError("Source rooms overlap")
    if len(a.exterior.coords)+len(b.exterior.coords)>2000:raise ValueError("Mutable geometry vertex budget exceeded")
    ea=list(edges(a));eb=list(edges(b))
    if len(ea)*len(eb)>100000:raise ValueError("Partition edge search budget exceeded")
    matches=[]
    for axis,sign,x,l,h in ea:
        for axis2,sign2,y,L,H in eb:
            lo,hi=max(l,L),min(h,H)
            if axis!=axis2 or sign!=-sign2 or hi-lo<=EPS:continue
            gap=sign*(y-x)
            if gap<0 or abs(gap-wall)>EPS:continue
            s=Segment(axis,sign,x,y,lo,hi)
            strip=s.strip(x,y)
            if strip.intersection(a.union(b)).area>EPS:continue
            matches.append(s)
    if len(matches)!=1:raise ValueError("Need exactly one facing straight partition at the declared gap; found "+str(len(matches))+". Ambiguous/curved partitions are not moved.")
    return matches[0]

def transfer(a,b,s,d):
    """Transfer exactly the declared overlap strip; preserve every other boundary."""
    if d==0:return a,b
    da=s.strip(s.a,s.a+s.sign*d);db=s.strip(s.b,s.b+s.sign*d)
    old=s.strip(s.a,s.b)
    available=unary_union([a,b,old])
    if d>0:
        if db.difference(b).area>EPS or da.intersection(a).area>EPS or da.difference(available).area>EPS:return None
        c=a.union(da);e=b.difference(db)
    else:
        if da.difference(a).area>EPS or db.intersection(b).area>EPS or db.difference(available).area>EPS:return None
        c=a.difference(da);e=b.union(db)
    if any(g.geom_type!="Polygon" or not g.is_valid or g.is_empty or g.area<=EPS or g.interiors for g in (c,e)):return None
    return c,e

def verify(a,b,c,e,s,d,protected):
    old=s.strip(s.a,s.b);new=s.strip(s.a+s.sign*d,s.b+s.sign*d)
    before=unary_union([a,b,old]);after=unary_union([c,e,new])
    sweep=s.strip(min(s.a,s.b,s.a+s.sign*d,s.b+s.sign*d),max(s.a,s.b,s.a+s.sign*d,s.b+s.sign*d))
    if d==0:sweep=old.difference(old)
    changed=unary_union([a.symmetric_difference(c),b.symmetric_difference(e),old.symmetric_difference(new)])
    tol=EPS # absolute m² numeric tolerance, not a rule
    return (before.symmetric_difference(after).area<=tol and abs(a.area+b.area-c.area-e.area)<=tol
            and c.intersection(e).area<=tol and new.intersection(c.union(e)).area<=tol
            and changed.difference(sweep).area<=tol
            and abs(c.area-a.area-d*(s.hi-s.lo))<=tol
            and all(not sweep.intersects(p) for p in protected))
