"""Scanned general-arrangement drawings: a review and room proposals on pixels.

Many existing decks survive only as scans: booklet sheets, PDF prints and
photographed plots. A raster review gives such a sheet the role a reviewed
DXF has in the deck takeoff (``ship_layout.takeoff``): native coordinates,
a SHA-256 of the source bytes, and room proposals from a click. Nothing is
recognised automatically. The designer declares the scale and accepts or
traces every space.

Native units are working pixels, x to the right and y up, so a traced deck
has the same orientation as the printed sheet. The working image is the
source reduced by an integer factor that keeps the darkest pixel of each
block, so thin lines survive the reduction. Otsu's threshold on the working
image separates ink from paper.

Rays only see structural ink: connected ink networks (dash gaps bridged)
smaller than KEEP_M across are set aside, so free-standing furniture and
text do not stop them. Furniture drawn against a wall is part of that wall's
network, which is why a box snapped to the wall faces (``snap_rect``) and a
traced outline are offered beside the click.

A proposal casts parallel rays from the click, as the DXF proposal does,
but each ray is a thin band, so a dashed joiner bulkhead stops it. The room
is then the free region around the click with openings up to one door
width closed, grown back to the wall faces and stripped of the text and
furniture islands inside it.
"""
import argparse
import base64
import hashlib
import io
import json
import math
from pathlib import Path

SCHEMA = "raster-review-v1"
MAX_BYTES = 64 * 1024 * 1024
MAX_PIXELS = 400_000_000     # source pixels; a 300 dpi E-size sheet is ~150 M
MAX_WORK = 8192              # longest working side, px
MAX_PREVIEW = 4096           # longest preview side, px
GAP_M = 0.1                  # half width of a ray band: bridges dash gaps up to ~0.2 m
KEEP_M = 6.0                 # smallest extent of a structural ink network
MAGIC = {b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpeg", b"II*\x00": "tiff", b"MM\x00*": "tiff"}
SCOPE = ("Raster review of one scanned sheet. Ink is separated from paper by a global threshold; "
         "nothing is recognised. Scale, deck outline and every space are declared by the designer.")


def sniff(head):
    """Image format from its first bytes, or None."""
    return next((kind for magic, kind in MAGIC.items() if head.startswith(magic)), None)


def _otsu(gray):
    import numpy as np
    hist = np.bincount(gray.ravel(), minlength=256).astype(float)
    total = hist.sum()
    w0 = np.cumsum(hist)
    m0 = np.cumsum(hist * np.arange(256))
    w1 = total - w0
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (m0[-1] * w0 - total * m0) ** 2 / (w0 * w1)
    between[~np.isfinite(between)] = -1
    return int(np.argmax(between)) + 1   # ink: gray < threshold


def review(path):
    """Working ink mask, preview and provenance of one scanned sheet."""
    import numpy as np
    from PIL import Image
    path = Path(path)
    data = path.read_bytes()
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError("image exceeds 64 MiB or is empty")
    kind = sniff(data[:8])
    if kind is None:
        raise ValueError("not a PNG, JPEG or TIFF image")
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    with Image.open(io.BytesIO(data)) as im:
        if im.width * im.height > MAX_PIXELS:
            raise ValueError("image exceeds 400 megapixels")
        dpi = im.info.get("dpi")
        gray = np.asarray(im.convert("L"))
    dpi = float(dpi[0]) if isinstance(dpi, tuple) and dpi and 50 <= float(dpi[0]) <= 4800 else None
    h, w = gray.shape
    f = max(1, math.ceil(max(h, w) / MAX_WORK))
    if f > 1:  # darkest pixel of each f x f block
        gray = gray[: h - h % f, : w - w % f].reshape(h // f, f, w // f, f).min(axis=(1, 3))
    t = _otsu(gray)
    ink = gray < t
    H, W = ink.shape
    p = max(1, math.ceil(max(H, W) / MAX_PREVIEW))
    hi = ink[: H - H % p, : W - W % p].reshape(H // p, p, W // p, p).any(axis=(1, 3))
    alpha = Image.fromarray(np.where(hi, 255, 0).astype(np.uint8))
    rgba = Image.new("RGBA", alpha.size, (164, 186, 203, 0))
    rgba.putalpha(alpha)
    buf = io.BytesIO()
    rgba.save(buf, "PNG", optimize=True)
    return {
        "schema": SCHEMA, "sha256": hashlib.sha256(data).hexdigest(), "format": kind,
        "source": {"width": w, "height": h, "dpi": dpi},
        "work": {"width": W, "height": H, "factor": f, "threshold": t, "ink_share": round(float(ink.mean()), 6)},
        # One working pixel on paper, in metres; times the drawing's scale ratio it is
        # the metres per native unit (1/8" = 1'-0" is 1:96). None when the file has no dpi.
        "paper_m_per_unit": 0.0254 * f / dpi if dpi else None,
        "preview": {"png_base64": base64.b64encode(buf.getvalue()).decode(), "width": hi.shape[1],
                    "height": hi.shape[0], "bounds": [0, 0, W, H]},
        "mask": {"shape": [H, W], "packbits_base64": base64.b64encode(np.packbits(ink).tobytes()).decode()},
        "scope": SCOPE,
    }


def unpack(mask):
    """The boolean ink array (row 0 at the top of the sheet) from a review's mask record."""
    import numpy as np
    H, W = mask["shape"]
    bits = np.frombuffer(base64.b64decode(mask["packbits_base64"]), dtype=np.uint8)
    return np.unpackbits(bits, count=H * W).astype(bool).reshape(H, W)


def structure(raster, meters_per_unit):
    """Ink that belongs to the drawing's structure: hull, bulkheads and partitions.

    Walls meet each other and the hull, so with dash gaps bridged they form a
    few large connected networks. Free-standing tables, chairs, text and
    symbols are small separate pieces and are dropped. Cached per scale.
    """
    import numpy as np
    from scipy import ndimage
    key = round(float(meters_per_unit), 12)
    cache = raster.setdefault("_structure", {})
    if key not in cache:
        ink = raster["ink"]
        bridged = ndimage.distance_transform_edt(~ink) <= max(1.0, GAP_M / meters_per_unit)
        lab, n = ndimage.label(bridged, structure=np.ones((3, 3), bool))
        keep = np.zeros(n + 1, bool)
        for i, sl in enumerate(ndimage.find_objects(lab), 1):
            if sl is not None and max(sl[0].stop - sl[0].start, sl[1].stop - sl[1].start) * meters_per_unit >= KEEP_M:
                keep[i] = True
        cache.clear()  # one scale at a time
        cache[key] = ink & keep[lab]
    return cache[key]


def _first(band_hits):
    """Index of the first True, or None."""
    import numpy as np
    i = int(np.argmax(band_hits)) if len(band_hits) else 0
    return i if len(band_hits) and band_hits[i] else None


def _ray(ink, col, row, d, offset, span, g):
    """Distance in pixels from (col, row) to the first ink band along ``d``, or inf."""
    H, W = ink.shape
    if d in ("+x", "-x"):
        r = row + offset
        r0, r1 = max(0, int(math.floor(r - g))), min(H, int(math.floor(r + g)) + 1)
        c = int(math.floor(col))
        if r1 <= r0:
            return math.inf
        if d == "+x":
            lo, hi = c, min(W, c + int(span) + 1)
            i = _first(ink[r0:r1, lo:hi].any(axis=0))
            return math.inf if i is None else (lo + i) - col
        lo, hi = max(0, c - int(span)), c + 1
        i = _first(ink[r0:r1, lo:hi].any(axis=0)[::-1])
        return math.inf if i is None else col - (hi - i)
    c = col + offset
    c0, c1 = max(0, int(math.floor(c - g))), min(W, int(math.floor(c + g)) + 1)
    r = int(math.floor(row))
    if c1 <= c0:
        return math.inf
    if d == "-y":  # down the sheet: increasing row
        lo, hi = r, min(H, r + int(span) + 1)
        i = _first(ink[lo:hi, c0:c1].any(axis=1))
        return math.inf if i is None else (lo + i) - row
    lo, hi = max(0, r - int(span)), r + 1
    i = _first(ink[lo:hi, c0:c1].any(axis=1)[::-1])
    return math.inf if i is None else row - (hi - i)


def _polygon(region, r0, c0, H):
    """Shapely geometry of a boolean pixel region, in native units (y up)."""
    import numpy as np
    import shapely
    boxes = []
    for r in np.flatnonzero(region.any(axis=1)):
        row = np.concatenate(([False], region[r], [False]))
        edges = np.flatnonzero(row[1:] != row[:-1])
        y1 = H - (r0 + r)
        for a, b in zip(edges[::2], edges[1::2]):
            boxes.append((c0 + a, y1 - 1, c0 + b, y1))
    if not boxes:
        return None
    b = np.array(boxes, dtype=float)
    return shapely.union_all(shapely.box(b[:, 0], b[:, 1], b[:, 2], b[:, 3]))


def _enclosed(ink, col, row, rect_px, support, door, H):
    """Free region around the seed with openings up to ``door`` closed (see module doc)."""
    import numpy as np
    from scipy import ndimage
    from shapely.geometry import Point
    cl, rt, cr, rb = rect_px          # columns left/right, rows top/bottom (pixel edges)
    pad = max(cr - cl, rb - rt) * 0.5 + door
    r0, r1 = max(0, int(rt - pad)), min(ink.shape[0], int(math.ceil(rb + pad)))
    c0, c1 = max(0, int(cl - pad)), min(ink.shape[1], int(math.ceil(cr + pad)))
    win = ink[r0:r1, c0:c1]
    if not win.any():
        return None
    half = door / 2
    free = ndimage.distance_transform_edt(~win) > half
    lab, _ = ndimage.label(free)
    sr, sc = int(row) - r0, int(col) - c0
    k = lab[sr, sc]
    if k == 0:  # seed within half a door of ink: take the component that fills the rectangle
        inner = lab[max(0, int(rt) - r0):int(rb) - r0, max(0, int(cl) - c0):int(cr) - c0]
        counts = np.bincount(inner.ravel())
        counts[0] = 0
        if not counts.any():
            return None
        k = int(np.argmax(counts))
    comp = lab == k
    # Grow back to the wall faces with a square (mitred) dilation, never onto ink.
    room = (ndimage.distance_transform_cdt(~comp, metric="chessboard") <= half) & ~win
    room = ndimage.binary_closing(room, structure=np.ones((3, 3), bool), iterations=max(1, int(half)))
    room = ndimage.binary_fill_holes(room)  # text, furniture and fittings inside the room
    lab, _ = ndimage.label(room)
    k = lab[sr, sc] if room[sr, sc] else (np.bincount(lab[comp]).argmax() if lab[comp].any() else 0)
    if k == 0:
        return None
    room = lab == k
    # Sides the rays found straight and well supported are clipped exactly.
    clip = np.zeros_like(room)
    a = int(round(rt)) - r0 if support["+y"] >= 0.5 else 0
    b = int(round(rb)) - r0 if support["-y"] >= 0.5 else room.shape[0]
    c = int(round(cl)) - c0 if support["-x"] >= 0.5 else 0
    d = int(round(cr)) - c0 if support["+x"] >= 0.5 else room.shape[1]
    clip[max(0, a):max(0, b), max(0, c):max(0, d)] = True
    room &= clip
    ys, xs = np.nonzero(room)
    if not len(ys):
        return None
    # An opening wider than a door lets the region run to the search window: not a room.
    if ys.min() == 0 or xs.min() == 0 or ys.max() == room.shape[0] - 1 or xs.max() == room.shape[1] - 1 \
            or len(ys) > 2.5 * (cr - cl) * (rb - rt):
        return None
    g = _polygon(room, r0, c0, H)
    if g is None:
        return None
    seed = Point(col, H - row)
    parts = [p for p in getattr(g, "geoms", [g]) if p.area > 0]
    g = next((p for p in parts if p.covers(seed)), max(parts, key=lambda p: p.area))
    return g.simplify(0.75, preserve_topology=True)


def propose_room(raster, seed, *, meters_per_unit, door_m=1.0, max_span_m=30.0, rays=9):
    """Room outline around a click on a scan, in the same form as ``takeoff.propose_room``.

    ``raster`` holds the unpacked ink array (``ink``). Returns ``None`` when a
    side has no ink within ``max_span_m`` or the click is on a line.
    """
    from statistics import median
    from .takeoff import _number, _point
    sx, sy = _point(seed, "seed")
    k = _number(meters_per_unit, "meters_per_unit", 1e-9, 1000.0)
    ink = structure(raster, k)
    H, W = ink.shape
    door = _number(door_m, "door_m", 0.1, 5.0) / k
    span = _number(max_span_m, "max_span_m", 0.5, 500.0) / k
    if type(rays) is not int or not 3 <= rays <= 31:
        raise ValueError("rays must be 3..31")
    col, row = sx, H - sy
    if not (0 <= col < W and 0 <= row < H) or ink[int(row), int(col)]:
        return None
    g = max(1.0, GAP_M / k)
    box = {}
    for d in ("+x", "-x", "+y", "-y"):
        h = _ray(ink, col, row, d, 0.0, span, 0.5)
        if h > span:
            return None
        box[d] = h
    support = {}
    for _ in range(2):
        new = {}
        for d in ("+x", "-x", "+y", "-y"):
            lo, hi = (-box["+y"], box["-y"]) if d in ("+x", "-x") else (-box["-x"], box["+x"])
            offs = [lo + (hi - lo) * (i + 1) / (rays + 1) for i in range(rays)]
            hits = [_ray(ink, col, row, d, o, span, g) for o in offs]
            finite = [v for v in hits if v <= span]
            if len(finite) * 2 <= rays:
                return None
            m = median(finite)
            tol = max(1.0, 0.02 * (hi - lo))
            new[d] = m
            support[d] = sum(abs(v - m) <= tol for v in hits) / rays
        box = new
    # +y is up the sheet (towards row 0): pixel rectangle in rows and columns.
    rect_px = (col - box["-x"], row - box["+y"], col + box["+x"], row + box["-y"])
    rect = [rect_px[0], H - rect_px[3], rect_px[2], H - rect_px[1]]
    shape = _enclosed(ink, col, row, rect_px, support, door, H)
    if shape is None:
        x0, y0, x1, y1 = rect
        ring, method, area = [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]], "wall_rectangle", (x1 - x0) * (y1 - y0)
    else:
        ring, method, area = [list(p) for p in shape.exterior.coords], "enclosed_region", shape.area
    return {"polygon": ring, "rect": rect, "method": method, "area_m2": area * k * k,
            "support": {"right": support["+x"], "left": support["-x"], "top": support["+y"], "bottom": support["-y"]},
            "min_support": min(support.values()), "line_ids": [], "printed_area_labels": [],
            "status": "PROPOSAL_REVIEW_REQUIRED"}


def snap_rect(raster, rect, *, meters_per_unit, tol_m=0.3):
    """Move each side of a dragged rectangle onto the wall face nearest to it.

    For every side the structural ink is profiled across a band of
    ``tol_m`` either way: a wall drawn along the side covers most of its
    length, while furniture, leaders and door symbols cover only part. The
    side moves to the inner face of the best-covered line when that line
    covers at least half the side; otherwise it stays where it was dragged.
    """
    import numpy as np
    from .takeoff import _number
    k = _number(meters_per_unit, "meters_per_unit", 1e-9, 1000.0)
    tol_m = _number(tol_m, "tol_m", 0.0, 2.0)
    if not isinstance(rect, list) or len(rect) != 4:
        raise ValueError("rect must be [x0, y0, x1, y1]")
    x0, y0, x1, y1 = (_number(v, "rect") for v in rect)
    if not (x1 > x0 and y1 > y0):
        raise ValueError("rect must have x1>x0 and y1>y0")
    S = structure(raster, k)
    H, W = S.shape
    tol = max(1, int(round(tol_m / k)))
    # Pixel edges: columns c0..c1, rows rt (top of the sheet) .. rb.
    c0, c1, rt, rb = x0, x1, H - y1, H - y0
    inset = lambda a, b: (int(a + 0.15 * (b - a)), int(math.ceil(b - 0.15 * (b - a))))

    def profile(axis_lo, axis_hi, along_lo, along_hi, vertical):
        a0, a1 = max(0, axis_lo), min(W if vertical else H, axis_hi)
        b0, b1 = inset(along_lo, along_hi)
        b0, b1 = max(0, b0), min(H if vertical else W, b1)
        if a1 <= a0 or b1 <= b0:
            return None, a0
        cov = S[b0:b1, a0:a1].mean(axis=0) if vertical else S[a0:a1, b0:b1].mean(axis=1)
        return cov, a0

    out, support, moved = {}, {}, {}
    for side, pos, vertical, inward in (("left", c0, True, +1), ("right", c1, True, -1),
                                        ("top", rt, False, +1), ("bottom", rb, False, -1)):
        along = (rt, rb) if vertical else (c0, c1)
        cov, base = profile(int(math.floor(pos)) - tol, int(math.floor(pos)) + tol + 1, *along, vertical)
        new = pos
        if cov is not None and len(cov) and cov.max() >= 0.5:
            best = int(np.argmax(cov))
            j = best  # walk to the inner edge of that line
            while 0 <= j + inward < len(cov) and cov[j + inward] >= 0.5:
                j += inward
            new = base + j + 1 if inward > 0 else base + j
        support[side] = 0.0 if cov is None or not len(cov) else round(float(cov.max()), 3)
        out[side] = new
        moved[side] = round(abs(new - pos) * k, 4)
    snapped = [out["left"], H - out["bottom"], out["right"], H - out["top"]]
    if not (snapped[2] > snapped[0] and snapped[3] > snapped[1]):
        snapped = [x0, y0, x1, y1]
    return {"rect": snapped, "support": support, "moved_m": moved, "area_m2": (snapped[2] - snapped[0]) * (snapped[3] - snapped[1]) * k * k,
            "status": "SNAP_REVIEW_REQUIRED"}


def gap_review_fields(v):
    """The fields Studio's review view reads from a CAD review, for a raster review."""
    W, H = v["work"]["width"], v["work"]["height"]
    return {**v, "insunits": 0, "meters_per_unit": None, "entity_count": 0, "linework_count": 0,
            "face_count": 0, "label_count": 0, "lines": [], "faces": [], "labels": [], "deck_candidates": [],
            "preview_truncated": False, "topology_stats": {}, "entity_types": {}, "diagnostics": [],
            "extent": [0, 0, W, H]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("image")
    ap.add_argument("output")
    a = ap.parse_args(argv)
    try:
        v = gap_review_fields(review(a.image))
    except (ValueError, OSError) as e:
        Path(a.output).write_text(json.dumps({"error": str(e)[:300]}), encoding="utf-8")
        return 2
    Path(a.output).write_text(json.dumps(v, separators=(",", ":")), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
