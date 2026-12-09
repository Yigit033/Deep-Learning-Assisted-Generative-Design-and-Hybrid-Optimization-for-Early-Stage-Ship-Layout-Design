"""Preliminary, conditional numeric checks on unverified GAP observations.
No class/statutory approval, no source authentication, no solver admission.
"""
import math
METRICS={"min_area_m2":"area_m2","min_x_span_m":"x_span_m","min_y_span_m":"y_span_m"}
KINDS={"owner","project","class","statutory"}
APPLICABILITY={"unknown","applicable_declared","not_applicable_declared"}
def txt(v,name,limit=500):
    if not isinstance(v,str) or len(v)>limit:raise ValueError("Invalid "+name)
    return v.strip()
def number(v,name,nullable=False):
    if nullable and v is None:return None
    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not 0<v<=1e12:raise ValueError("Invalid "+name)
    return float(v)
def evaluate(payload):
    if not isinstance(payload,dict) or set(payload)!={"face_id","metrics","rules"}:raise ValueError("Invalid conditional check request")
    face=txt(payload["face_id"],"face ID",200)
    if not face:raise ValueError("Face ID required")
    metrics=payload["metrics"]
    if not isinstance(metrics,dict) or set(metrics)!=set(METRICS.values()):raise ValueError("Invalid metric inventory")
    values={k:number(v,k,True) for k,v in metrics.items()}
    rules=payload["rules"]
    if not isinstance(rules,list) or len(rules)>50:raise ValueError("Maximum 50 rules")
    results=[];seen=set()
    fields={"id","face_id","kind","metric","limit","source","edition","clause","owner","applicability","basis","mandatory"}
    for r in rules:
        if not isinstance(r,dict) or set(r)!=fields:raise ValueError("Invalid rule fields")
        rid=txt(r["id"],"rule ID",100)
        if not rid or rid in seen:raise ValueError("Duplicate or empty rule ID")
        seen.add(rid)
        target=txt(r["face_id"],"target face",200)
        if target!=face:raise ValueError("Rule target mismatch")
        kind=txt(r["kind"],"source kind",40);metric=txt(r["metric"],"metric",40)
        app=txt(r["applicability"],"applicability",40)
        if kind not in KINDS or metric not in METRICS or app not in APPLICABILITY or not isinstance(r["mandatory"],bool):raise ValueError("Unsupported rule")
        limit=number(r["limit"],"limit")
        provenance={k:txt(r[k],k) for k in ("source","edition","clause","owner","basis")}
        observed=values[METRICS[metric]]
        status="NOT_EVALUATED";reason="Applicability is not established."
        if app=="not_applicable_declared":reason="User declared not applicable; not independently verified."
        elif app=="applicable_declared":
            if not all(provenance.values()):reason="Missing source, edition, clause, owner or applicability basis."
            elif observed is None:reason="Working metric unavailable."
            else:
                status="CONDITIONAL_MET" if observed>=limit else "CONDITIONAL_NOT_MET"
                reason="Arithmetic only on supplied unverified geometry and declared rule; no compliance finding."
        results.append({"id":rid,"metric":metric,"limit":limit,"observed":observed,"status":status,"reason":reason,"mandatory":r["mandatory"]})
    return {"face_id":face,"results":results,"engineering_approved":False,"optimization_eligible":False,"scale_verified":False,"source_authenticated":False}
