import importlib.util
import unittest
from ship_layout.cad_topology import collect,reconstruct,window_subset,build
from test_real_data_audit import fixture

HAS_CAD=all(importlib.util.find_spec(x) is not None for x in ("ezdxf","shapely"))

@unittest.skipUnless(HAS_CAD,"optional CAD dependencies")
class TopologyTests(unittest.TestCase):
    def doc(self):
        import ezdxf
        return ezdxf.new()

    def rectangle(self,m,x=0,y=0,layer="0"):
        points=[(x,y),(x+4,y),(x+4,y+2),(x,y+2),(x,y)]
        return [m.add_line(a,b,dxfattribs={"layer":layer}) for a,b in zip(points,points[1:])]

    def test_exact_noding_and_provenance(self):
        d=self.doc();m=d.modelspace()
        self.rectangle(m)
        m.add_line((2,0),(2,2))
        m.add_line((4,2),(5,2))
        rec,stats=collect(d)
        faces,diag=reconstruct(rec)
        self.assertEqual(len(faces),2)
        self.assertEqual(sum(g.area for _,g in faces),8.)
        self.assertTrue(all(r["source_line_ids"] for r,_ in faces))
        self.assertGreater(sum(r["dangles"] for r in diag),0)

    def test_gap_not_bridged_and_layer_isolation(self):
        d=self.doc();m=d.modelspace()
        self.rectangle(m)
        # Rectangle incomplete in either layer alone.
        edges=self.rectangle(m,10,0)
        edges[-1].dxf.layer="different"
        m.add_line((20,0),(24,0));m.add_line((24,0),(24,2))
        m.add_line((24,2),(20,2));m.add_line((20,2),(20,.001))
        rec,_=collect(d)
        faces,_=reconstruct(rec)
        self.assertEqual(len(faces),1)
        selected,cross=window_subset(rec,[9,-1,15,3],["0","different"])
        self.assertEqual(cross,0)
        self.assertEqual(len(reconstruct(selected,merge_layers=True)[0]),1)

    def test_nested_insert_and_layer_inheritance(self):
        d=self.doc();b=d.blocks.new("inner");self.rectangle(b)
        outer=d.blocks.new("outer");outer.add_blockref("inner",(3,0))
        root=d.modelspace().add_blockref("outer",(10,5),dxfattribs={"layer":"walls"})
        rec,stats=collect(d)
        self.assertEqual(stats["accepted_from_blocks"],4)
        self.assertTrue(all(r["root_handle"]==root.dxf.handle and r["layer"]=="walls" for r,_ in rec))
        faces,_=reconstruct(rec)
        self.assertEqual(len(faces),1)
        self.assertEqual(faces[0][1].bounds,(13.,5.,17.,7.))

    def test_root_budget_rolls_back(self):
        from unittest.mock import patch
        d=self.doc();m=d.modelspace()
        self.rectangle(m)
        b=d.blocks.new("large");self.rectangle(b)
        m.add_blockref("large",(20,0))
        with patch("ship_layout.cad_topology.MAX_ROOT_VISITS",3):
            rec,stats=collect(d)
        self.assertEqual(len(rec),4)
        self.assertEqual(stats["root_inserts_budget_rolled_back"],1)
        self.assertEqual(stats["accepted_from_blocks"],0)
        self.assertEqual(len(reconstruct(rec)[0]),1)

    def test_crop_no_artificial_boundary(self):
        d=self.doc();self.rectangle(d.modelspace())
        rec,_=collect(d)
        chosen,cross=window_subset(rec,[0,0,3,3],["0"])
        self.assertEqual(cross,2)
        self.assertFalse(reconstruct(chosen,merge_layers=True)[0])

    def test_review_only_and_area_hypothesis(self):
        d=self.doc();m=d.modelspace()
        points=[(0,0),(4000,0),(4000,2000),(0,2000),(0,0)]
        for a,b in zip(points,points[1:]):m.add_line(a,b)
        m.add_text("8 m²",dxfattribs={"insert":(1000,1000)})
        report,packet=build(d,fixture())
        self.assertEqual(report["polygonized_face_candidates"],1)
        self.assertEqual(report["area_scale_hypotheses"],{"0.001":1})
        self.assertFalse(report["calibration"]["scale_verified"])
        self.assertEqual(report["training_gate"],"BLOCKED")
        self.assertEqual(report["verified_room_polygons"],0)
        self.assertEqual(len(packet["faces"][0]["source_line_ids"]),4)

if __name__=="__main__":
    unittest.main()
