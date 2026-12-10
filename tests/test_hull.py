"""Rooms that follow the hull (concept-project-v3).

Each room is a grid rectangle clipped by the deck outline. The grid decides
area, connectivity, doors and adjacency from per-cell deck shares and
per-edge shared lengths. These tests check every one of those decisions
against an independent computation on the continuous geometry.
"""
import json
import math
import unittest
from itertools import product

try:
    import ortools  # noqa: F401
    import shapely  # noqa: F401
    HAS_DEPS = True
except ImportError:
    HAS_DEPS = False


def _ring(pts):
    return {"shell": [list(p) for p in pts] + [list(pts[0])], "holes": []}


def _box(x0, y0, x1, y1):
    return _ring([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def bow_deck(n=24):
    """12 x 6 m deck: square stern with a chamfered corner, half-ellipse bow."""
    pts = [(0, -2.2), (1.3, -3), (6, -3)]
    for i in range(1, n):
        a = -math.pi / 2 + math.pi * i / n
        pts.append((6 + 6 * math.cos(a), 3 * math.sin(a)))
    return pts + [(6, 3), (0, 3)]


def hull_project(rooms, *, version="concept-project-v3", min_fill=0.6, max_ratio=2.0, delta=0.5,
                 relations=(), required=(), forbidden=(), exclusions=(), holes=(), zones=None, zone_of=None):
    boundary = _ring(bow_deck())
    boundary["holes"] = [_box(*h)["shell"] for h in holes]
    hall = _box(0, -0.5, 11, 0.5)
    rule = {"zone": None, "min_side_m": 1.5, "min_contact_m": 0.5, "max_corridor_path_m": 50}
    if version == "concept-project-v3":
        rule["min_fill"] = min_fill
    rules = {rid: dict(rule) for rid, _, _ in rooms}
    for rid, z in (zone_of or {}).items():
        rules[rid]["zone"] = z
    return {
        "version": version,
        "design": {"id": "bow", "source_kind": "declared_concept_design", "units": "m", "delta_m": delta,
                   "boundary": boundary, "circulation": hall,
                   "exclusions": [_box(*e) for e in exclusions], "access_points_m": [[0.25, 0.0]],
                   "rooms": [{"id": rid, "min_area_m2": a, "shapes_m": [list(s) for s in shapes],
                              **({"max_area_m2": round(a * max_ratio, 6)} if version == "concept-project-v3" else {})}
                             for rid, a, shapes in rooms],
                   "relations": [list(r) for r in relations], "required": [list(r) for r in required],
                   "forbidden": [list(r) for r in forbidden]},
        "requirements": {"rule_version": "metric-engineering-v2" if version == "concept-project-v3" else "metric-engineering-v1",
                         "basis": "declared_project_requirements", "corridor_min_width_m": 1.0,
                         "zones": zones or {}, "rooms": rules},
        "corridor_segments": [hall],
    }


SHAPES = [(2, 2), (1.5, 2.5), (2.5, 1.5), (3, 2), (2, 3)]


@unittest.skipUnless(HAS_DEPS, "requires ortools and shapely")
class HullGeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from ship_layout.concept_project import compile_project
        # A hole (hatch) and a fixed space off the grid lines, near the hull.
        # B's maximum (4.65 m2) rules out its larger rectangles unless the hull cuts them.
        cls.project = hull_project([("A", 2.6, SHAPES), ("B", 3.1, SHAPES)], max_ratio=1.5,
                                   exclusions=[(9.6, 1.2, 10.4, 1.9)], holes=[(4.2, 1.6, 4.7, 2.1)])
        cls.c = compile_project(cls.project)

    def _brute(self, rid):
        """Admissible (rectangle, door) pairs from continuous geometry only."""
        from shapely.geometry import Polygon, box
        from ship_layout.validator import AREA_MARGIN_M2
        c, s = self.c, self.c.scenario
        d = s.delta_m
        ox, oy = c.mapping["origin_m"]
        design = self.project["design"]
        shell = Polygon(design["boundary"]["shell"])
        solid = [Polygon(h) for h in design["boundary"]["holes"]] + [Polygon(e["shell"]) for e in design["exclusions"]]
        free = shell
        for q in solid:
            free = free.difference(q)
        spec = next(r for r in self.project["design"]["rooms"] if r["id"] == rid)
        low, high = spec["min_area_m2"] + AREA_MARGIN_M2, spec["max_area_m2"] - AREA_MARGIN_M2
        room = next(r for r in s.rooms if r.id == rid)
        cell = lambda x, y: box(ox + x * d, oy + y * d, ox + (x + 1) * d, oy + (y + 1) * d)
        out = set()
        for w, h in room.shapes:
            for x, y in product(range(s.width - w + 1), range(s.height - h + 1)):
                cells = {(a, b) for a in range(x, x + w) for b in range(y, y + h)}
                if cells & (s.blocked | s.corridor):
                    continue
                r = box(ox + x * d, oy + y * d, ox + (x + w) * d, oy + (y + h) * d)
                g = r.intersection(free)
                if g.area < r.area - 1e-12:
                    # One piece, and not around a fixed space or hole.
                    if (g.geom_type != "Polygon" or g.interiors or not low <= g.area <= high
                            or any(r.covers(q) for q in solid)):
                        continue
                elif r.area > high:
                    continue
                for n in s.corridor:
                    if n in cells or not any(abs(n[0] - a) + abs(n[1] - b) == 1 for a, b in cells):
                        continue
                    if abs(g.boundary.intersection(cell(*n).boundary).length - d) < 1e-9:
                        out.add((x, y, w, h, n))
        return out, cell

    def test_compiled_grid_keeps_the_deck_area_the_rectangle_grid_loses(self):
        from ship_layout.concept_project import compile_project
        m = self.c.mapping
        self.assertEqual(m["room_geometry"], "hull_clipped")
        self.assertGreater(m["hull_cut_cells"], 20)
        legacy = compile_project(hull_project([("A", 2.6, SHAPES), ("B", 3.1, SHAPES)], version="concept-project-v2",
                                              exclusions=[(9.6, 1.2, 10.4, 1.9)], holes=[(4.2, 1.6, 4.7, 2.1)]))
        self.assertNotIn("room_geometry", legacy.mapping)
        # Rooms follow the hull, the hatch and the fixed space: nothing is lost.
        self.assertLess(m["discarded_usable_area_m2"], 1e-9)
        self.assertGreater(legacy.mapping["discarded_usable_area_m2"], m["discarded_usable_area_m2"] + 3.0)
        self.assertAlmostEqual(m["available_grid_area_m2"] + m["discarded_usable_area_m2"],
                               m["available_continuous_area_m2"], places=9)

    def test_domain_is_exactly_the_continuously_admissible_set(self):
        from ship_layout.search import _domain
        s = self.c.scenario
        clipped = 0
        for room in s.rooms:
            grid = {(p.x, p.y, p.w, p.h, p.access) for p, _, _ in _domain(s, room)}
            brute, _ = self._brute(room.id)
            self.assertEqual(grid, brute, room.id)
            clipped += sum(any(s.hull.cell((a, b)) < 1 for a in range(x, x + w) for b in range(y, y + h))
                           for x, y, w, h, _ in grid)
        self.assertGreater(clipped, 50)
        # Rooms notched by the fixed space and by the hatch exist; none surrounds either.
        from shapely.geometry import box
        ox, oy = self.c.mapping["origin_m"]
        rect = lambda p: box(ox + p.x * 0.5, oy + p.y * 0.5, ox + (p.x + p.w) * 0.5, oy + (p.y + p.h) * 0.5)
        for island in (box(9.6, 1.2, 10.4, 1.9), box(4.2, 1.6, 4.7, 2.1)):
            near = [p for r in s.rooms for p, _, _ in _domain(s, r) if rect(p).intersection(island).area > 0]
            self.assertTrue(near)
            self.assertFalse(any(rect(p).covers(island) for p in near))
        # B's 3 x 2 m rectangles (6 m2) exceed its 4.65 m2 maximum: only cut ones remain.
        big = [p for p, _, _ in _domain(s, s.rooms[1]) if p.w * p.h == 24]
        self.assertTrue(big)
        self.assertTrue(all(any(s.hull.cell((a, b)) < 1 for a in range(p.x, p.x + p.w) for b in range(p.y, p.y + p.h))
                            for p in big))

    def test_grid_touch_is_a_positive_shared_wall(self):
        from shapely.geometry import Polygon, box
        from ship_layout.search import _domain
        s, c = self.c.scenario, self.c
        d = s.delta_m
        ox, oy = c.mapping["origin_m"]
        design = self.project["design"]
        free = Polygon(design["boundary"]["shell"], design["boundary"]["holes"])
        for e in design["exclusions"]:
            free = free.difference(Polygon(e["shell"]))
        a, b = ({(p.x, p.y, p.w, p.h): (p, m, t) for p, m, t in _domain(s, r)} for r in s.rooms)
        poly = lambda p: box(ox + p.x * d, oy + p.y * d, ox + (p.x + p.w) * d, oy + (p.y + p.h) * d).intersection(free)
        checked = touching = 0
        for (p, m, t), (q, n, _) in product(a.values(), b.values()):
            if m & n:
                continue
            shared = poly(p).boundary.intersection(poly(q).boundary).length
            if shared > 1e-9 or (t & n):
                self.assertEqual(bool(t & n), shared > 1e-9, (p, q, shared))
                touching += 1
            checked += 1
        self.assertGreater(touching, 100)
        self.assertGreater(checked, 1000)

    def test_validator_rejects_what_the_domain_excludes(self):
        from ship_layout.model import Placement
        from ship_layout.validator import violations
        s = self.c.scenario
        brute, _ = self._brute("A")
        # A rectangle far past the bow keeps too little deck.
        cut = Placement("A", 22, 6, 2, 4, (21, 6)) if s.width >= 24 else None
        self.assertIsNotNone(cut)
        self.assertNotIn((22, 6, 2, 4, (21, 6)), brute)
        q = next(Placement("B", x, y, w, h, door) for x, y, w, h, door in sorted(self._brute("B")[0]) if x < 8)
        self.assertTrue(any(v.startswith("C04:A:") or v.startswith("C02:A") or v.startswith("C06:A")
                            for v in violations(s, (cut, q))))

    def test_every_admitted_single_room_passes_the_continuous_audit(self):
        """Grid admission (area, fill, door, contact) never outruns the audit."""
        from ship_layout.concept_project import compile_project
        from ship_layout.search import _domain
        for fill in (0.5, 0.8, 1.0):
            c = compile_project(hull_project([("A", 2.6, SHAPES)], min_fill=fill))
            admitted = [p for p, _, _ in _domain(c.scenario, c.scenario.rooms[0]) if c.accepts(p)]
            self.assertTrue(admitted)
            fills = []
            for p in admitted:
                audit = c.validate((p,))
                self.assertTrue(audit["engineering_pass"])
                row = audit["rooms"][0]
                fills.append(row["fill"])
                self.assertGreaterEqual(row["fill"] + 1e-7, fill)
                self.assertGreaterEqual(row["area_m2"] + 1e-9, 2.6)
                self.assertEqual(row["polygon_m"][0], row["polygon_m"][-1])
            if fill == 1.0:
                self.assertTrue(all(f == 1.0 for f in fills))
            else:
                self.assertLess(min(fills), 0.95)

    def test_fixed_space_on_grid_lines_with_a_collinear_vertex(self):
        """Clipping a rectangle that ends on such a wall can return the room
        plus a zero-width segment; the audit must see just the room."""
        from ship_layout.concept_project import compile_project
        from ship_layout.search import _domain
        project = hull_project([("A", 2.6, SHAPES)])
        project["design"]["exclusions"] = [_ring([(4, 0.5), (4, 1.5), (4, 2.5), (5, 2.5), (5, 0.5)])]
        c = compile_project(project)
        admitted = [p for p, _, _ in _domain(c.scenario, c.scenario.rooms[0]) if c.accepts(p)]
        overhang = [p for p in admitted if p.x * 0.5 < 5 and (p.x + p.w) * 0.5 > 4 and p.y * 0.5 - 3 < 2.5]
        self.assertTrue(overhang)
        for p in admitted:
            row = c.validate((p,))["rooms"][0]
            self.assertEqual(row["polygon_m"][0], row["polygon_m"][-1])

    def test_zones_follow_the_deck_part_of_cut_cells(self):
        from ship_layout.concept_project import compile_project
        from ship_layout.search import _domain
        from shapely.geometry import Polygon, box
        part = Polygon(bow_deck()).intersection(box(8, 0.5, 20, 10))
        bow = _ring(list(part.exterior.coords)[:-1])
        c = compile_project(hull_project([("A", 2.0, SHAPES)], zones={"bow": bow}, zone_of={"A": "bow"}))
        admitted = [p for p, _, _ in _domain(c.scenario, c.scenario.rooms[0]) if c.accepts(p)]
        self.assertTrue(admitted)
        for p in admitted:
            self.assertTrue(c.validate((p,))["engineering_pass"])
            self.assertGreaterEqual(p.x * 0.5, 8 - 1e-9)


@unittest.skipUnless(HAS_DEPS, "requires ortools and shapely")
class HullProjectTests(unittest.TestCase):
    # Six 6.5 m2 rooms, three a side. As whole rectangles they need 7.5 m of
    # full-height deck a side; the chamfered stern and the bow leave 7.0.
    ROOMS = [(f"R{i}", 6.5, [(3, 2.5), (2.5, 3), (3, 3)]) for i in range(6)]

    def test_schema_contract(self):
        from ship_layout.concept_project import compile_project
        p = hull_project(self.ROOMS)
        p["requirements"]["rule_version"] = "metric-engineering-v1"
        with self.assertRaisesRegex(ValueError, "rule contract"):
            compile_project(p)
        p = hull_project(self.ROOMS)
        del p["requirements"]["rooms"]["R0"]["min_fill"]
        with self.assertRaisesRegex(ValueError, "constraint fields"):
            compile_project(p)
        for bad in (0.2, 1.01, float("nan"), "0.6", True):
            p = hull_project(self.ROOMS)
            p["requirements"]["rooms"]["R0"]["min_fill"] = bad
            with self.assertRaisesRegex(ValueError, "min_fill"):
                compile_project(p)
        for bad in (6.0, None, "8"):
            p = hull_project(self.ROOMS)
            p["design"]["rooms"][0]["max_area_m2"] = bad
            with self.assertRaisesRegex(ValueError, "maximum area"):
                compile_project(p)
        p = hull_project(self.ROOMS)
        del p["design"]["rooms"][0]["max_area_m2"]
        with self.assertRaisesRegex(ValueError, "missing"):
            compile_project(p)
        p = hull_project(self.ROOMS, version="concept-project-v2")
        p["requirements"]["rooms"]["R0"]["min_fill"] = 0.6
        with self.assertRaisesRegex(ValueError, "constraint fields"):
            compile_project(p)

    def test_learned_rankers_are_refused(self):
        from ship_layout.concept_project import generate
        with self.assertRaisesRegex(ValueError, "not admitted"):
            generate(hull_project(self.ROOMS), 1.0, 1, models=object(), strategy="robust")

    def test_curved_bow_program_proven_impossible_as_rectangles_is_solved_when_rooms_follow_the_hull(self):
        from ship_layout.concept_project import generate
        kw = dict(relations=[("R0", "R1", 1)], required=[("R4", "R5")], forbidden=[("R0", "R2")])
        _, _, legacy = generate(hull_project(self.ROOMS, version="concept-project-v2", **kw), 4.0, 3, strategy="robust")
        self.assertEqual(legacy["status"], "NO_FEASIBLE_FOUND_WITHIN_BUDGET")
        self.assertEqual(legacy["phases"][0]["status"], "INFEASIBLE")
        from ship_layout.design_intelligence import DEFAULT
        _, archive, report = generate(hull_project(self.ROOMS, **kw), 4.0, 3, strategy="robust", design_preferences=DEFAULT)
        self.assertEqual(report["status"], "FEASIBLE_ALTERNATIVES")
        self.assertEqual(report["version"], "concept-project-v3")
        self.assertIn("clipped by the deck outline and fixed spaces", report["scope"])
        for row in report["designs"]:
            audit = row["audit"]
            self.assertTrue(audit["engineering_pass"])
            self.assertTrue(any(r["fill"] < 1 for r in audit["rooms"]))
            walls = {(w["a"], w["b"]): w for w in audit["adjacency"]}
            self.assertGreater(walls[("R4", "R5")]["shared_wall_m"], 0)
            self.assertEqual(walls[("R0", "R2")]["shared_wall_m"], 0)
        # The physical assessment carries the clipped outline the studio draws.
        audits = {d["id"]: {r["room_id"]: r for r in d["audit"]["rooms"]} for d in report["designs"]}
        for alt in report["design_intelligence"]["alternatives"]:
            for r in alt["assessment"]["rooms"]:
                a = audits.get(alt["id"], {}).get(r["room_id"])
                if a is not None:
                    self.assertEqual(r.get("polygon_m"), a.get("polygon_m"))
            self.assertTrue(any("polygon_m" in r for r in alt["assessment"]["rooms"]))
        json.dumps(report, allow_nan=False)

    def test_bundle_exports_clipped_outlines(self):
        import tempfile
        from pathlib import Path
        from ship_layout.concept_project import run
        with tempfile.TemporaryDirectory() as tmp:
            report = run(hull_project(self.ROOMS), Path(tmp) / "out", 3.0, 3, strategy="robust")
            self.assertEqual(report["status"], "FEASIBLE_ALTERNATIVES")
            import ezdxf
            row = report["designs"][0]
            doc = ezdxf.readfile(Path(tmp) / "out" / row["exports"]["dxf"])
            rooms = [e for e in doc.modelspace().query("LWPOLYLINE") if e.dxf.layer == "ROOM"]
            self.assertEqual(len(rooms), 6)
            self.assertGreater(max(len(list(e.get_points("xy"))) for e in rooms), 4)
            areas = sorted(r["area_m2"] for r in row["audit"]["rooms"])
            from shapely.geometry import Polygon
            drawn = sorted(Polygon(list(e.get_points("xy"))).area for e in rooms)
            for a, b in zip(areas, drawn):
                self.assertAlmostEqual(a, b, places=6)


if __name__ == "__main__":
    unittest.main()
