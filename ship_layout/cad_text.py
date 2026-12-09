"""Text extraction from DXF drawings: labels, area annotations and explicit lengths.

Product module. Only reads TEXT/MTEXT; never infers geometry from text.
"""
import re
import unicodedata
from math import isfinite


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
