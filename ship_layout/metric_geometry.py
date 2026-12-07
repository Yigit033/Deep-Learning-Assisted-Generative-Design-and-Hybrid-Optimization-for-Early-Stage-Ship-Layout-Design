"""Metric planar civilian-deck geometry. No compliance or training admission."""
from dataclasses import dataclass
from math import hypot,isfinite
from statistics import median

def point(v):
    if not isinstance(v,(list,tuple)) or len(v)!=2 or any(
        type(x) not in (int,float) or not isfinite(x) for x in v):
        raise ValueError("finite planar coordinates required")
    return tuple(float(x) for x in v)

@dataclass(frozen=True)
class MetricFrame:
    origin: tuple
    axis: tuple
    meters_per_unit: float
    residuals: tuple

    def transform(self,p):
        x,y=point(p); dx=x-self.origin[0]; dy=y-self.origin[1]
        a,b=self.axis
        return ((a*dx+b*dy)*self.meters_per_unit,
                (-b*dx+a*dy)*self.meters_per_unit)

def calibrate(anchors,origin,axis_point,*,relative_tolerance=.005):
    """Two or more nonparallel measured references; no automatic unit guessing.

    References are manually identified source spans, not vessel overall length
    substituted for a deck span. A numerical pass is not human review.
    """
    if not 0<relative_tolerance<=.02:
        raise ValueError("invalid calibration tolerance")
    if len(anchors)<2:
        raise ValueError("at least two source spans required")
    ratios=[]; directions=[]; refs=set()
    for a in anchors:
        p,q=point(a["start"]),point(a["end"])
        ref=a["source_ref"]; length=a["length_m"]
        if not isinstance(ref,str) or not ref.strip() or ref in refs:
            raise ValueError("distinct source references required")
        refs.add(ref)
        if type(length) not in (int,float) or not isfinite(length) or length<=0:
            raise ValueError("positive reference length in metres required")
        dx,dy=q[0]-p[0],q[1]-p[1]; native=hypot(dx,dy)
        if native<=0 or not isfinite(native):
            raise ValueError("invalid source span")
        ratios.append(length/native); directions.append((dx/native,dy/native))
    if max(abs(a[0]*b[1]-a[1]*b[0]) for a in directions for b in directions)<.25:
        raise ValueError("nonparallel references required")
    scale=median(ratios)
    residuals=tuple(abs(scale/r-1) for r in ratios)
    if max(residuals)>relative_tolerance:
        raise ValueError("calibration references disagree")
    o=point(origin); q=point(axis_point)
    dx,dy=q[0]-o[0],q[1]-o[1]; n=hypot(dx,dy)
    if not isfinite(n) or n<=0:
        raise ValueError("invalid local x axis")
    return MetricFrame(o,(dx/n,dy/n),scale,residuals)

def polygon(spec):
    from shapely.geometry import Polygon
    if not isinstance(spec,dict) or set(spec)!={"shell","holes"}:
        raise ValueError("explicit polygon shell and holes required")
    def ring(points):
        p=[point(v) for v in points]
        if len(p)<4 or p[0]!=p[-1] or len(set(p[:-1]))<3:
            raise ValueError("explicitly closed polygon ring required")
        return p
    g=Polygon(ring(spec["shell"]),[ring(h) for h in spec["holes"]])
    if not g.is_valid or g.is_empty or not isfinite(g.area) or g.area<=0:
        raise ValueError("invalid polygon; no silent geometry repair")
    return g

def audit_deck(record,*,area_tolerance_m2=1e-6):
    """Audit local metric geometry, not naval engineering requirements."""
    if record["units"]!="m" or record["frame"]!="local_xy_right_handed":
        raise ValueError("explicit metric coordinate frame required")
    if record["source_kind"] not in ("synthetic_fixture","cad_candidate"):
        raise ValueError("unsupported provenance")
    if not isfinite(area_tolerance_m2) or not 0<=area_tolerance_m2<=1e-4:
        raise ValueError("invalid numerical tolerance")
    envelope=polygon(record["boundary"]["polygon"])
    features=[]; issues=[]; ids=set()
    for role in ("spaces","circulation","exclusions"):
        for f in record[role]:
            id=f["id"]
            if not isinstance(id,str) or not id.strip() or id in ids:
                raise ValueError("duplicate or invalid feature ID")
            ids.add(id)
            if not f.get("source_ref"):
                raise ValueError("feature provenance required")
            g=polygon(f["polygon"])
            outside=g.difference(envelope).area
            if outside>area_tolerance_m2:
                issues.append({"code":"OUTSIDE_BOUNDARY","id":id,"area_m2":outside})
            observed=f.get("observed_area_m2")
            if observed is not None:
                if type(observed) not in (int,float) or not isfinite(observed) or observed<=0:
                    raise ValueError("invalid observed area")
                # Diagnostic only: observed area may use a different wall convention.
                error=abs(g.area-observed)/observed
                if error>.05:
                    issues.append({"code":"AREA_REVIEW","id":id,"relative_error":error})
            features.append((id,role,g))
    if not record["boundary"].get("source_ref"):
        raise ValueError("boundary provenance required")
    for i,(a,ra,p) in enumerate(features):
        for b,rb,q in features[i+1:]:
            overlap=p.intersection(q).area
            if overlap>area_tolerance_m2:
                issues.append({"code":"OVERLAP","ids":[a,b],"area_m2":overlap})
    from shapely.ops import unary_union
    covered=unary_union([g.intersection(envelope) for _,_,g in features]).area
    return {"boundary_area_m2":envelope.area,"covered_area_m2":covered,
            "unassigned_area_m2":max(0.,envelope.area-covered),
            "features":[{"id":i,"role":r,"area_m2":g.area} for i,r,g in features],
            "issues":issues,"geometry_consistent":not issues,
            "human_review_required":True,"training_eligible":False,
            "scope":"planar containment, overlap and observed area diagnostics only; no access, stability or compliance certification"}
