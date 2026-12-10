"""Deck takeoff: room proposals on real-style linework and the bridge to the solver."""
import copy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from ship_layout.gap_review import review
from ship_layout.suite import canonical_hash
from ship_layout.takeoff import SETTINGS, build_project, propose_room

# A 24 m deck in millimetres with a raked bow, a 1.1 m centre corridor, cabins
# on both sides with 800 mm door openings, a bed on a furniture layer and the
# printed room areas, as a GA drawing would show them.
CORRIDOR = (0, 3500, 20000, 4600)
SOUTH = [("C1", 0, 4000), ("C2", 4000, 8500), ("C3", 8500, 12000)]
NORTH = [("C4", 0, 5000), ("C5", 5000, 9000), ("C6", 9000, 12000)]
STAIR = (12000, 4600, 14000, 6600)
OUTLINE = [(0, 0), (20000, 0), (24000, 4000), (20000, 8000), (0, 8000), (0, 0)]


def rooms():
    out = {}
    for rid, x0, x1 in SOUTH:
        out[rid] = (x0, 0, x1, 3500)
    for rid, x0, x1 in NORTH:
        out[rid] = (x0, 4600, x1, 8000)
    return out


def make_deck(path):
    import ezdxf
    d = ezdxf.new("R2010")
    d.units = 4
    m = d.modelspace()
    wall = {"layer": "WALL"}
    for a, b in zip(OUTLINE, OUTLINE[1:]):
        m.add_line(a, b, dxfattribs={"layer": "HULL"})
    # Corridor walls with one 800 mm door per cabin.
    for y, side in ((3500, SOUTH), (4600, NORTH)):
        x = 0
        for _, x0, x1 in side:
            door = (x0 + x1) / 2
            m.add_line((x, y), (door - 400, y), dxfattribs=wall)
            x = door + 400
        m.add_line((x, y), (20000, y), dxfattribs=wall)
    for _, x0, x1 in SOUTH:
        m.add_line((x1, 0), (x1, 3500), dxfattribs=wall)
    for _, x0, x1 in NORTH:
        m.add_line((x1, 4600), (x1, 8000), dxfattribs=wall)
    x0, y0, x1, y1 = STAIR
    for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
        m.add_line(a, b, dxfattribs={"layer": "STAIR"})
    # Furniture that would stop a naive ray: a bed across most of C2.
    m.add_lwpolyline([(4300, 300), (8200, 300), (8200, 1200), (4300, 1200)], close=True,
                     dxfattribs={"layer": "FURNITURE"})
    for rid, (a, b, c, e) in rooms().items():
        area = (c - a) * (e - b) / 1e6
        m.add_text(f"{area:.1f}m2", dxfattribs={"insert": ((a + c) / 2, (b + e) / 2 + 400), "layer": "TEXT"})
    d.saveas(path)


def takeoff_from(r, *, settings=None):
    """The takeoff a designer would accept after clicking each room once."""
    rows = []
    for rid, (x0, y0, x1, y1) in rooms().items():
        p = propose_room(r, [(x0 + x1) / 2, (y0 + y1) / 2 - 300], meters_per_unit=0.001, layers=["WALL", "HULL", "STAIR"])
        printed = p["printed_area_labels"][0]["area_m2"] if p["printed_area_labels"] else None
        rows.append({"id": rid, "name": "Cabin", "polygon": p["polygon"], "printed_area_m2": printed, "part_of": None})
    x0, y0, x1, y1 = STAIR
    return {
        "schema": "deck-takeoff-v1", "source_sha256": r["sha256"], "deck": "Test deck",
        "meters_per_unit": 0.001, "scale_basis": "INSUNITS millimetres; printed room areas agree",
        "outline": [list(p) for p in OUTLINE],
        "corridors": [{"id": "Main", "rect": list(CORRIDOR)}],
        "fixed": [{"id": "Stair", "name": "Stair", "polygon": [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]}],
        "rooms": rows,
        "access": [{"id": "Aft", "name": "Aft door", "xy": [100, 4050]},
                   {"id": "Fwd", "name": "Stair landing", "xy": [13000, 4050]}],
        # 5%: outward corridor snapping gives up to one grid row of the
        # cabins to the corridor, and these cabins fill the deck exactly.
        "settings": dict(SETTINGS, **{"area_tolerance": 0.05, **(settings or {})}),
    }


class TakeoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        path = Path(cls.tmp.name) / "deck.dxf"
        make_deck(path)
        cls.review = review(path)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_proposal_finds_walls_through_door_openings(self):
        for rid, (x0, y0, x1, y1) in rooms().items():
            p = propose_room(self.review, [(x0 + x1) / 2, (y0 + y1) / 2 - 300], meters_per_unit=0.001, layers=["WALL", "HULL", "STAIR"])
            self.assertIsNotNone(p, rid)
            for got, want in zip(p["rect"], (x0, y0, x1, y1)):
                self.assertAlmostEqual(got, want, delta=1e-6, msg=rid)
            self.assertGreaterEqual(p["min_support"], 0.5, rid)
            # Door openings are closed and their bulge trimmed: the outline is the room.
            self.assertEqual(p["method"], "enclosed_region", rid)
            self.assertAlmostEqual(p["area_m2"], (x1 - x0) * (y1 - y0) / 1e6, delta=1e-4, msg=rid)
            self.assertEqual(p["status"], "PROPOSAL_REVIEW_REQUIRED")
            self.assertEqual(len(p["printed_area_labels"]), 1, rid)
            self.assertTrue(p["line_ids"])

    def test_furniture_layers_matter(self):
        x0, y0, x1, y1 = rooms()["C2"]
        seed = [(x0 + x1) / 2, 700]  # inside the bed outline
        naive = propose_room(self.review, seed, meters_per_unit=0.001)
        walls = propose_room(self.review, seed, meters_per_unit=0.001, layers=["WALL", "HULL"])
        self.assertNotEqual([round(v) for v in naive["rect"]], [x0, y0, x1, y1])
        self.assertEqual([round(v) for v in walls["rect"]], [x0, y0, x1, y1])

    def test_curved_side_follows_the_lining(self):
        # The cabin forward of C6 is closed by the raked bow: no rectangle fits it.
        import ezdxf
        from ship_layout.gap_review import review as run_review
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "bow.dxf"
            make_deck(path)
            d = ezdxf.readfile(path)
            d.modelspace().add_line((17000, 4600), (17000, 8000), dxfattribs={"layer": "WALL"})
            d.modelspace().add_line((20000, 4600), (23400, 4600), dxfattribs={"layer": "WALL"})
            d.saveas(path)
            r = run_review(path)
        p = propose_room(r, [19000, 5500], meters_per_unit=0.001, layers=["WALL", "HULL"])
        # Bounded by x=17000, the corridor wall y=4600, the raked hull and the deck edge.
        from shapely.geometry import Polygon
        exact = Polygon([(17000, 4600), (23400, 4600), (20000, 8000), (17000, 8000)])
        got = Polygon(p["polygon"])
        self.assertEqual(p["method"], "enclosed_region")
        self.assertLess(got.symmetric_difference(exact).area / exact.area, 0.02)

    def test_no_wall_no_proposal(self):
        self.assertIsNone(propose_room(self.review, [50000, 50000], meters_per_unit=0.001, layers=["WALL"]))

    def test_takeoff_builds_a_solvable_project(self):
        from ship_layout.concept_project import generate
        t = takeoff_from(self.review)
        out = build_project(t, review=self.review)
        rep = out["report"]
        self.assertEqual(rep["scale"]["printed_area_check"]["rooms"], 6)
        self.assertAlmostEqual(rep["scale"]["printed_area_check"]["median_traced_to_printed"], 1, delta=0.01)
        self.assertEqual(rep["source_vertex_check"]["on_source_vertices"], rep["source_vertex_check"]["traced_vertices"])
        # Snapped outward to whole cells: the corridor absorbs its walls.
        self.assertEqual(rep["corridors"][0]["snapped_m"], [0.0, 3.5, 20.0, 4.75])
        self.assertGreater(rep["relations_from_as_built"], 0)
        self.assertFalse(rep["engineering_approved"])
        self.assertEqual(len(out["project"]["design"]["rooms"]), 6)
        _, archive, result = generate(out["project"], 12, 3, strategy="robust")
        self.assertGreater(len(archive), 0)
        self.assertEqual(len(result["designs"]), len(archive))

    def test_project_lets_rooms_follow_the_deck(self):
        t = takeoff_from(self.review)
        out = build_project(t, review=self.review)
        project, rep = out["project"], out["report"]
        self.assertEqual(project["version"], "concept-project-v3")
        self.assertEqual(project["requirements"]["rule_version"], "metric-engineering-v2")
        self.assertTrue(all(r["min_fill"] == SETTINGS["min_fill"] for r in project["requirements"]["rooms"].values()))
        for r in project["design"]["rooms"]:
            self.assertGreaterEqual(r["max_area_m2"], r["min_area_m2"])
        self.assertEqual(rep["room_geometry"]["kind"], "hull_clipped")
        # A takeoff saved before min_fill existed still builds, with the default.
        old = copy.deepcopy(t)
        del old["settings"]["min_fill"]
        self.assertEqual(canonical_hash(build_project(old, review=self.review)), canonical_hash(out))
        bad = copy.deepcopy(t)
        bad["settings"]["min_fill"] = 0.1
        with self.assertRaisesRegex(ValueError, "min_fill"):
            build_project(bad)

    def test_room_against_a_raked_hull_needs_to_follow_it(self):
        """A trapezoidal cabin traced against the raked bow fits no whole rectangle."""
        import ezdxf
        from ship_layout.concept_project import generate
        from ship_layout.gap_review import review as run_review
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "bow.dxf"
            make_deck(path)
            d = ezdxf.readfile(path)
            d.modelspace().add_line((17000, 4600), (17000, 8000), dxfattribs={"layer": "WALL"})
            d.modelspace().add_line((20000, 4600), (23400, 4600), dxfattribs={"layer": "WALL"})
            d.saveas(path)
            r = run_review(path)
        p = propose_room(r, [19000, 5500], meters_per_unit=0.001, layers=["WALL", "HULL"])
        results = {}
        # 10%: snapping the corridor outward takes 0.15 m off the bow cabin too.
        for fill in (1.0, 0.7):
            t = takeoff_from(r, settings={"min_fill": fill, "area_tolerance": 0.10})
            t["rooms"].append({"id": "Bow", "name": "Bow cabin", "polygon": p["polygon"],
                               "printed_area_m2": None, "part_of": None})
            out = build_project(t, review=r)
            bow = next(x for x in out["report"]["rooms"] if x["id"] == "Bow")
            self.assertLess(bow["as_built_fill"], 0.8)
            _, archive, result = generate(out["project"], 8, 3, strategy="robust")
            results[fill] = result
        self.assertEqual(results[1.0]["status"], "NO_FEASIBLE_FOUND_WITHIN_BUDGET")
        self.assertEqual(results[1.0]["phases"][0]["status"], "INFEASIBLE")
        self.assertEqual(results[0.7]["status"], "FEASIBLE_ALTERNATIVES")
        # Whole rectangles are proven impossible, so every design must clip
        # some room; which one depends on the search, not on the deck.
        for d in results[0.7]["designs"]:
            fills = [x.get("fill", 1.0) for x in d["audit"]["rooms"]]
            self.assertLess(min(fills), 1.0)
            self.assertGreaterEqual(min(fills) + 1e-7, 0.7)

    def test_build_is_deterministic(self):
        t = takeoff_from(self.review)
        a, b = build_project(t, review=self.review), build_project(copy.deepcopy(t), review=self.review)
        self.assertEqual(canonical_hash(a), canonical_hash(b))

    def test_en_suite_part_is_merged_into_its_cabin(self):
        t = takeoff_from(self.review)
        t["rooms"][1]["part_of"] = "C1"
        rep = build_project(t, review=self.review)["report"]
        row = next(r for r in rep["rooms"] if r["id"] == "C1")
        self.assertEqual(row["merged"], ["C2"])
        self.assertAlmostEqual(row["traced_area_m2"], 14 + 15.75, delta=0.01)
        self.assertEqual(len(rep["rooms"]), 5)

    def test_rejections_are_explicit(self):
        t = takeoff_from(self.review)
        bad = copy.deepcopy(t)
        bad["rooms"][1]["polygon"] = copy.deepcopy(bad["rooms"][0]["polygon"])
        with self.assertRaisesRegex(ValueError, "overlaps"):
            build_project(bad)
        other = dict(self.review, sha256="0" * 64)
        with self.assertRaisesRegex(ValueError, "different drawing"):
            build_project(t, review=other)
        narrow = takeoff_from(self.review, settings={"corridor_min_width_m": 1.5})
        with self.assertRaisesRegex(ValueError, "declared minimum"):
            build_project(narrow)
        odd = takeoff_from(self.review, settings={"delta_m": 0.15})
        with self.assertRaisesRegex(ValueError, "delta_m must be one of"):
            build_project(odd)
        missing = copy.deepcopy(t)
        del missing["settings"]["delta_m"]
        with self.assertRaisesRegex(ValueError, "settings need exactly"):
            build_project(missing)
        stray = copy.deepcopy(t)
        stray["access"][0]["xy"] = [100, 1000]
        with self.assertRaisesRegex(ValueError, "not on a traced corridor"):
            build_project(stray)


class TakeoffHTTPTests(unittest.TestCase):
    """The browser's path: review a drawing, propose rooms, build, validate, solve."""

    def test_review_propose_build_and_submit(self):
        import json
        import threading
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        from ship_layout.studio_service import Studio, StudioHTTP
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            dxf = root / "deck.dxf"
            make_deck(dxf)
            studio = Studio(root / "jobs")
            server = StudioHTTP(studio, 0)
            th = threading.Thread(target=server.serve_forever)
            th.start()
            base = "http://" + server.authority

            def call(path, body, raw=False):
                h = {"X-Studio-Token": server.token}
                if raw:
                    h.update({"Content-Type": "application/octet-stream", "X-Studio-CAD-Format": "dxf"})
                else:
                    h["Content-Type"] = "application/json"
                    body = json.dumps(body).encode()
                with urlopen(Request(base + path, data=body, headers=h), timeout=120) as r:
                    return json.load(r)
            try:
                rv = call("/api/v1/cad/gap-review", dxf.read_bytes(), raw=True)
                rid = rv["review_id"]
                x0, y0, x1, y1 = rooms()["C1"]
                prop = call("/api/v1/cad/takeoff/propose", {"review_id": rid, "seed": [(x0 + x1) / 2, 1500],
                            "meters_per_unit": 0.001, "layers": ["WALL", "HULL", "STAIR"], "door_m": 1.0})["proposal"]
                self.assertEqual([round(v) for v in prop["rect"]], [x0, y0, x1, y1])
                t = takeoff_from(rv)
                out = call("/api/v1/cad/takeoff/project", {"review_id": rid, "takeoff": t})
                self.assertEqual(out["report"]["source_sha256"], rv["sha256"])
                v = call("/api/v1/validate", {"project": out["project"], "seconds": 5, "seed": 1,
                                              "strategy": "robust", "use_ai": False, "preferences": None})
                self.assertEqual(v["room_count"], 6)
                # A stale review id and an inconsistent takeoff are refused with reasons.
                with self.assertRaises(HTTPError) as e:
                    call("/api/v1/cad/takeoff/project", {"review_id": "0" * 32, "takeoff": t})
                self.assertEqual(e.exception.code, 409)
                bad = copy.deepcopy(t)
                bad["rooms"][1]["polygon"] = copy.deepcopy(bad["rooms"][0]["polygon"])
                with self.assertRaises(HTTPError) as e:
                    call("/api/v1/cad/takeoff/project", {"review_id": rid, "takeoff": bad})
                self.assertEqual(e.exception.code, 422)
                self.assertIn("overlaps", json.load(e.exception)["error"]["message"])
                # A project on a grid that is not an exact binary fraction is refused up front.
                odd = copy.deepcopy(out["project"])
                odd["design"]["delta_m"] = 0.3
                with self.assertRaises(HTTPError) as e:
                    call("/api/v1/validate", {"project": odd, "seconds": 5, "seed": 1,
                                              "strategy": "robust", "use_ai": False, "preferences": None})
                self.assertEqual(json.load(e.exception)["error"]["code"], "INVALID_GRID")
            finally:
                server.shutdown()
                server.server_close()
                th.join()
                studio.close()


if __name__ == "__main__":
    unittest.main()
