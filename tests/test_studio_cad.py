import importlib.util,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from ship_layout.cad_import import inspect
from ship_layout.cad_convert import signature,export_verified
HAS=all(importlib.util.find_spec(x) is not None for x in ("ezdxf","shapely"))
@unittest.skipUnless(HAS,"optional CAD stack")
class CADTests(unittest.TestCase):
    def fixture(self,p,units=4):
        import ezdxf
        d=ezdxf.new("R2010");d.units=units;m=d.modelspace()
        m.add_lwpolyline([(0,0),(10000,0),(10000,6000),(0,6000)],close=True,dxfattribs={"layer":"DECK"})
        m.add_lwpolyline([(0,2000),(10000,2000),(10000,4000),(0,4000)],close=True,dxfattribs={"layer":"CIRCULATION"})
        m.add_point((250,2250,0),dxfattribs={"layer":"ENDPOINT"})
        m.add_lwpolyline([(0,0,.4),(1,0,0),(1,1,0)],format="xyb",close=True)
        m.add_line((0,0),(1,1));d.saveas(p)
    def test_units_roles_and_unsupported(self):
        with TemporaryDirectory() as t:
            p=Path(t)/"test.dxf";self.fixture(p);r=inspect(p)
            self.assertEqual(r["meters_per_unit"],.001);self.assertEqual(len(r["candidates"]),3)
            self.assertEqual(r["unsupported"]["LINE"],1);self.assertEqual(r["unsupported"]["LWPOLYLINE:unsupported_geometry"],1)
            self.assertAlmostEqual(r["candidates"][0]["area_native"]*.001**2,60)
            self.fixture(p,0);self.assertIsNone(inspect(p)["meters_per_unit"])
    def test_roundtrip_rejects_changed_geometry(self):
        import ezdxf
        with TemporaryDirectory() as t:
            p=Path(t)/"source.dxf";q=Path(t)/"changed.dxf";dst=Path(t)/"result.dwg"
            d=ezdxf.new("R2010");d.units=6;m=d.modelspace();m.add_lwpolyline([(0,0),(2,0),(2,2),(0,2)],close=True,dxfattribs={"layer":"ROOM"});d.saveas(p)
            m.add_circle((1,1),.1);d.saveas(q);self.assertNotEqual(signature(p),signature(q))
            def fake(exe,src,out):
                if out.suffix==".dwg":out.write_bytes(b"AC1032mock")
                else:out.write_bytes(q.read_bytes())
            with patch("ship_layout.cad_convert.convert_once",side_effect=fake):
                with self.assertRaises(ValueError):export_verified("mock",p,dst)
            self.assertFalse(dst.exists())
