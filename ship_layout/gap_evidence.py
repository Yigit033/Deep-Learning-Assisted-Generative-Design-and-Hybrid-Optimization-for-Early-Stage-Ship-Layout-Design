"""Deterministic semantic evidence; no inferred engineering admission."""
import re
from .cad_semantics import normal

# Exact or bounded lexical matches; not a learned model or a layer-name convention.
ROOM_WORDS=re.compile(r"\b(?:galley|mess|cabin|cabins|stateroom|office|laboratory|lab|workshop|store|storeroom|laundry|toilet|wc|shower|hospital|control room|engine room|day room|conference room|accommodation|accomodation)\b")
ACCESS_WORDS=re.compile(r"\b(?:corridor|passageway|passage|lobby|stairway)\b")
OTHER_WORDS=re.compile(r"\b(?:tank|bilge|ballast|chain guard|removable cover|hatch|thruster|ventilation|fuel oil|fresh water|deck|bridge|wheelhouse)\b")
def semantic_kind(label):
    s=normal(label["text"])
    if not s:return "other_text"
    if OTHER_WORDS.search(s):return "other_or_view_text"
    if ACCESS_WORDS.search(s):return "access_text"
    if ROOM_WORDS.search(s):return "room_text"
    if label.get("area_m2") is not None:return "area_text"
    return "other_text"

def face_evidence(row,geometry,matched):
    """Retain ambiguity and all exact text anchor IDs; do not infer physical walls."""
    names=[l for l in matched if l["semantic_kind"]=="room_text"]
    access=[l for l in matched if l["semantic_kind"]=="access_text"]
    others=[l for l in matched if l["semantic_kind"]=="other_or_view_text"]
    areas=[l for l in matched if l.get("area_m2") is not None]
    if names and not access and not others:kind="room_text_candidate"
    elif access and not names and not others:kind="access_text_candidate"
    elif names or access:kind="mixed_text_candidate"
    elif areas:kind="area_only_candidate"
    else:kind="unclassified"
    x0,y0,x1,y1=geometry.bounds
    return {"kind":kind,"room_anchor_ids":sorted(l["handle"] for l in names),
            "access_anchor_ids":sorted(l["handle"] for l in access),
            "area_anchor_ids":sorted(l["handle"] for l in areas),
            "other_anchor_ids":sorted(l["handle"] for l in others),
            "x_span_native":x1-x0,"y_span_native":y1-y0,
            "perimeter_native":geometry.length,
            "status":"HYPOTHESIS_ONLY"}
