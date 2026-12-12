"""Scanned decks: raster review, room proposals and wall snapping on pixels."""
import hashlib
import io
import json
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from ship_layout.raster_review import propose_room, review, snap_rect, unpack
from ship_layout.takeoff import SETTINGS, build_project
from test_takeoff import CORRIDOR, NORTH, OUTLINE, SOUTH, STAIR, rooms

# The deck of test_takeoff, printed at 1:100 and scanned at 127 dpi: one pixel
# is 20 mm. Walls are 3 px lines; the C5/C6 partition is a dashed joiner
# bulkhead; a free-standing bed, a table and room names are ink, as on a scan.
K = 0.02
MARGIN = 50
W, H = 24000 // 20 + 2 * MARGIN, 8000 // 20 + 2 * MARGIN


def px(x, y):
    """Drawing millimetres to native raster units (pixels, y up)."""
    return MARGIN + x / 20, MARGIN + y / 20


def make_scan():
    from PIL import Image, ImageDraw
    im = Image.new("L", (W, H), 255)
    d = ImageDraw.Draw(im)

    def line(a, b, dashed=False):
        (x0, y0), (x1, y1) = px(*a), px(*b)
        p0, p1 = (x0, H - y0), (x1, H - y1)
        if not dashed:
            d.line([p0, p1], fill=0, width=3)
            return
        n = int(max(abs(p1[0] - p0[0]), abs(p1[1] - p0[1])) // 12)
        for i in range(n):
            t0, t1 = i / n, (i + 8 / 12) / n
            d.line([(p0[0] + (p1[0] - p0[0]) * t0, p0[1] + (p1[1] - p0[1]) * t0),
                    (p0[0] + (p1[0] - p0[0]) * t1, p0[1] + (p1[1] - p0[1]) * t1)], fill=0, width=3)

    for a, b in zip(OUTLINE, OUTLINE[1:]):
        line(a, b)
    for y, side in ((3500, SOUTH), (4600, NORTH)):
        x = 0
        for _, x0, x1 in side:
            door = (x0 + x1) / 2
            line((x, y), (door - 400, y))
            x = door + 400
        line((x, y), (20000, y))
    for _, x0, x1 in SOUTH:
        line((x1, 0), (x1, 3500))
    for rid, x0, x1 in NORTH:
        line((x1, 4600), (x1, 8000), dashed=rid == "C5")
    x0, y0, x1, y1 = STAIR
    for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        line(a, b)
    # A bed across most of C2 and a table in C4: free-standing ink.
    for a, b in (((4300, 300), (8200, 1200)), ((1500, 5800), (3000, 6800))):
        (u0, v0), (u1, v1) = px(*a), px(*b)
        d.rectangle([u0, H - v1, u1, H - v0], outline=0, width=2)
    for rid, (a, b, c, e) in rooms().items():
        x, y = px((a + c) / 2, (b + e) / 2 + 600)
        d.text((x - 10, H - y), rid, fill=0)
    buf = io.BytesIO()
    im.save(buf, "PNG", dpi=(127, 127))
    return buf.getvalue()


def expected(rid):
    """Room interior in native units: drawing rectangle less half a 3 px line."""
    x0, y0, x1, y1 = rooms()[rid]
    a, b = px(x0, y0)
    c, e = px(x1, y1)
    return a + 1.5, b + 1.5, c - 1.5, e - 1.5


class RasterReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.path = Path(cls.tmp.name) / "deck.png"
        cls.path.write_bytes(make_scan())
        cls.review = review(cls.path)
        cls.raster = {"ink": unpack(cls.review["mask"])}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def close(self, got, want, tol):
        for g, w in zip(got, want):
            self.assertAlmostEqual(g, w, delta=tol)

    def test_review_pins_the_source_and_its_scale(self):
        v = self.review
        self.assertEqual(v["sha256"], hashlib.sha256(self.path.read_bytes()).hexdigest())
        self.assertEqual((v["format"], v["work"]["width"], v["work"]["height"], v["work"]["factor"]), ("png", W, H, 1))
        self.assertAlmostEqual(v["paper_m_per_unit"] * 100, K, places=6)  # 1:100 at 127 dpi
        self.assertEqual(self.raster["ink"].shape, (H, W))

    def test_proposals_find_every_cabin(self):
        for rid, (x0, y0, x1, y1) in rooms().items():
            sx, sy = px((x0 + x1) / 2, (y0 + y1) / 2 - 300)
            p = propose_room(self.raster, [sx, sy], meters_per_unit=K, door_m=0.9)
            self.assertIsNotNone(p, rid)
            self.close(p["rect"], expected(rid), 2.0)
            a, b, c, e = expected(rid)
            self.assertAlmostEqual(p["area_m2"], (c - a) * (e - b) * K * K, delta=0.05 * (c - a) * (e - b) * K * K)
            self.assertEqual(p["status"], "PROPOSAL_REVIEW_REQUIRED")

    def test_free_standing_furniture_and_text_do_not_stop_rays(self):
        # The bed covers most of C2's width just above its bottom wall.
        x0, y0, x1, y1 = rooms()["C2"]
        p = propose_room(self.raster, list(px((x0 + x1) / 2, 2000)), meters_per_unit=K)
        self.close(p["rect"], expected("C2"), 2.0)

    def test_dashed_bulkhead_bounds_a_room(self):
        for rid in ("C5", "C6"):
            x0, y0, x1, y1 = rooms()[rid]
            p = propose_room(self.raster, list(px((x0 + x1) / 2, 7000)), meters_per_unit=K)
            self.close(p["rect"], expected(rid), 2.0)

    def test_snapping_moves_a_rough_drag_onto_the_wall_faces(self):
        a, b, c, e = expected("C3")
        s = snap_rect(self.raster, [a + 7, b - 6, c - 8, e + 5], meters_per_unit=K)
        self.close(s["rect"], (a, b, c, e), 1.0)
        # The corridor side has a door opening, so its wall covers less of it.
        self.assertTrue(all(v >= 0.6 for v in s["support"].values()), s["support"])
        # Nothing to snap to within the band: the side stays where it was dragged.
        far = snap_rect(self.raster, [a + 40, b + 40, c - 40, e - 40], meters_per_unit=K, tol_m=0.2)
        self.close(far["rect"], (a + 40, b + 40, c - 40, e - 40), 1e-9)

    def test_clicks_on_ink_or_off_the_sheet_give_nothing(self):
        x0, y0, x1, y1 = rooms()["C1"]
        on_wall = px(x1, 1000)
        self.assertIsNone(propose_room(self.raster, list(on_wall), meters_per_unit=K))
        self.assertIsNone(propose_room(self.raster, [-5, 10], meters_per_unit=K))

    def test_takeoff_from_a_scan_builds_a_project(self):
        t = takeoff(self.review, self.raster)
        out = build_project(t, review={"sha256": self.review["sha256"], "raster": self.raster, "lines": [], "labels": []})
        self.assertEqual(len(out["project"]["design"]["rooms"]), 6)
        self.assertIsNone(out["report"]["source_vertex_check"])

    def test_not_an_image_is_refused(self):
        bad = Path(self.tmp.name) / "deck.dxf.png"
        bad.write_bytes(b"0\nSECTION\n")
        with self.assertRaisesRegex(ValueError, "not a PNG, JPEG or TIFF"):
            review(bad)


def takeoff(rv, raster):
    """The takeoff a designer would accept after clicking each room once on the scan."""
    rows = []
    for rid, (x0, y0, x1, y1) in rooms().items():
        p = propose_room(raster, list(px((x0 + x1) / 2, (y0 + y1) / 2 - 300)), meters_per_unit=K)
        rows.append({"id": rid, "name": "Cabin", "polygon": p["polygon"], "printed_area_m2": None, "part_of": None})
    ring = lambda a, b, c, e: [list(px(a, b)), list(px(c, b)), list(px(c, e)), list(px(a, e)), list(px(a, b))]
    cx0, cy0, cx1, cy1 = CORRIDOR
    return {
        "schema": "deck-takeoff-v1", "source_sha256": rv["sha256"], "deck": "Scanned deck",
        "meters_per_unit": K, "scale_basis": "1:100 at 127 dpi",
        "outline": [list(px(*p)) for p in OUTLINE],
        "corridors": [{"id": "Main", "rect": [*px(cx0, cy0), *px(cx1, cy1)]}],
        "fixed": [{"id": "Stair", "name": "Stair", "polygon": ring(*STAIR)}],
        "rooms": rows,
        "access": [{"id": "Aft", "name": "Aft door", "xy": list(px(100, 4050))},
                   {"id": "Fwd", "name": "Stair landing", "xy": list(px(13000, 4050))}],
        "settings": dict(SETTINGS, area_tolerance=0.08),
    }


class RasterHTTPTests(unittest.TestCase):
    """The browser's path for a scan: review, propose, snap, build, validate."""

    def test_scan_review_propose_snap_build_and_submit(self):
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        from ship_layout.studio_service import Studio, StudioHTTP
        data = make_scan()
        with TemporaryDirectory() as tmp:
            studio = Studio(Path(tmp) / "jobs")
            server = StudioHTTP(studio, 0)
            th = threading.Thread(target=server.serve_forever)
            th.start()
            base = "http://" + server.authority

            def call(path, body, fmt=None):
                h = {"X-Studio-Token": server.token}
                if fmt:
                    h.update({"Content-Type": "application/octet-stream", "X-Studio-CAD-Format": fmt})
                else:
                    h["Content-Type"] = "application/json"
                    body = json.dumps(body).encode()
                with urlopen(Request(base + path, data=body, headers=h), timeout=180) as r:
                    return json.load(r)
            try:
                rv = call("/api/v1/cad/gap-review", data, "png")
                self.assertEqual(rv["sha256"], hashlib.sha256(data).hexdigest())
                self.assertEqual((rv["original_format"], rv["lines"], rv["faces"]), ("png", [], []))
                self.assertNotIn("mask", rv)  # the ink stays on the server
                self.assertTrue(rv["preview"]["png_base64"])
                rid = rv["review_id"]
                x0, y0, x1, y1 = rooms()["C1"]
                prop = call("/api/v1/cad/takeoff/propose", {"review_id": rid, "seed": list(px((x0 + x1) / 2, 2000)),
                            "meters_per_unit": K, "layers": [], "door_m": 0.9})["proposal"]
                for g, w in zip(prop["rect"], expected("C1")):
                    self.assertAlmostEqual(g, w, delta=2.0)
                a, b, c, e = expected("C1")
                snap = call("/api/v1/cad/takeoff/snap", {"review_id": rid, "rect": [a + 6, b - 6, c + 6, e - 6],
                            "meters_per_unit": K})["snap"]
                for g, w in zip(snap["rect"], (a, b, c, e)):
                    self.assertAlmostEqual(g, w, delta=1.0)
                t = takeoff(rv, {"ink": unpack(review_mask(data))})
                out = call("/api/v1/cad/takeoff/project", {"review_id": rid, "takeoff": t})
                self.assertEqual(out["report"]["source_sha256"], rv["sha256"])
                v = call("/api/v1/validate", {"project": out["project"], "seconds": 5, "seed": 1,
                                              "strategy": "robust", "use_ai": False, "preferences": None})
                self.assertEqual(v["room_count"], 6)
                # A file that is not what it claims to be is refused.
                with self.assertRaises(HTTPError) as err:
                    call("/api/v1/cad/gap-review", data, "jpeg")
                self.assertEqual(err.exception.code, 422)
                # Concept import accepts DXF only.
                with self.assertRaises(HTTPError) as err:
                    call("/api/v1/cad/inspect", data, "png")
                self.assertEqual(err.exception.code, 415)
            finally:
                server.shutdown()
                server.server_close()
                th.join()
                studio.close()


def review_mask(data):
    with TemporaryDirectory() as tmp:
        p = Path(tmp) / "s.png"
        p.write_bytes(data)
        return review(p)["mask"]


if __name__ == "__main__":
    unittest.main()
