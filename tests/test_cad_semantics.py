import importlib.util
import unittest
from ship_layout.cad_semantics import normal,parse_area,explicit_length
from test_real_data_audit import fixture

HAS_CAD=all(importlib.util.find_spec(x) is not None for x in ("ezdxf","shapely"))

class ParsingTests(unittest.TestCase):
    def test_strict_units(self):
        self.assertEqual(parse_area("Cabin 8,5 m²"),8.5)
        self.assertEqual(parse_area("8 m^2"),8.)
        for s in ("8 m3","8","-8 m2","8 m2 9 m2"):
            self.assertIsNone(parse_area(s))
        self.assertEqual(explicit_length("5000 mm"),5.)
        self.assertEqual(explicit_length("5 m"),5.)
        self.assertIsNone(explicit_length("5000"))
        self.assertIsNone(explicit_length("<>"))
        self.assertEqual(normal("Below 1-DECK"),"below 1 deck")

@unittest.skipUnless(HAS_CAD,"optional CAD dependencies")
class SemanticTests(unittest.TestCase):
    def test_candidate_only(self):
        import ezdxf
        from ship_layout.cad_semantics import build_review,review_svg
        doc=ezdxf.new();m=doc.modelspace()
        h=m.add_lwpolyline([(0,0),(4000,0),(4000,2000),(0,2000)],close=True).dxf.handle
        m.add_text("Cabin",dxfattribs={"insert":(1000,1000)})
        m.add_mtext("8 m²",dxfattribs={"insert":(2000,1000)})
        m.add_text("1-DECK",dxfattribs={"insert":(0,4000)})
        m.add_text("8 m3",dxfattribs={"insert":(1000,1000)})
        m.add_lwpolyline([(0,0),(1,1),(2,2)],close=True)
        report,packet=build_review(doc,fixture())
        self.assertEqual(report["valid_closed_polygon_candidates"],1)
        self.assertEqual(report["exact_metadata_name_labels"],1)
        self.assertEqual(report["printed_area_labels"],1)
        self.assertEqual(report["area_labels_with_scale_hypotheses"],{"0.001":1})
        self.assertEqual(report["deck_title_candidates"],1)
        self.assertEqual(report["verified_room_polygons"],0)
        self.assertFalse(report["scale_verified"])
        self.assertEqual(report["training_gate"],"BLOCKED")
        self.assertEqual(packet["label_matches"][0]["candidates"][0]["handle"],h)
        self.assertIn("Unreviewed",review_svg(packet))
    def test_dimension_unit_override(self):
        import ezdxf
        from ship_layout.cad_semantics import dimensions
        doc=ezdxf.new();m=doc.modelspace()
        m.add_aligned_dim(p1=(0,0),p2=(4000,0),distance=100,text="4 m").render()
        m.add_aligned_dim(p1=(0,0),p2=(0,2000),distance=100,text="2000").render()
        rows=dimensions(doc)
        self.assertEqual(len(rows),2)
        self.assertEqual(sum(r["anchor"] is not None for r in rows),1)
        self.assertAlmostEqual(rows[0]["meters_per_unit_hypothesis"],.001)

if __name__=="__main__":
    unittest.main()
