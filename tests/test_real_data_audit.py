import hashlib
import tempfile
from pathlib import Path
import unittest
from ship_layout.real_sources import Asset,acquire,digest
from ship_layout.real_data_audit import audit_metadata,DIMENSIONS

def fixture():
    return {"vessel_identity":{"name":"RV Gunnerus","based_on_drawing":"synthetic test fixture"},
            "main_dimensions":{k:10. for k in DIMENSIONS},
            "general_arrangement":{"decks":[{"deck_name":"Test deck","spaces":[
                {"name":"Cabin","area_m2":8.},
                {"name":"Cabin","area_m2":None},
                {"name":"Store","area_or_vol":"3 m3"}]}]}}

class RealDataAuditTests(unittest.TestCase):
    def test_preserve_missing_and_duplicate_labels(self):
        report,rows=audit_metadata(fixture())
        self.assertEqual((report["space_entries"],report["reported_areas"],report["unknown_areas"]),(3,1,2))
        self.assertEqual(len({r["source_row"] for r in rows}),3)
        self.assertIsNone(rows[2]["observed_area_m2"])
        self.assertTrue(all(r["polygon"] is None and not r["training_eligible"] for r in rows))
    def test_invalid_areas(self):
        for v in (0,-1,True,float("nan"),"8"):
            data=fixture()
            data["general_arrangement"]["decks"][0]["spaces"][0]["area_m2"]=v
            with self.assertRaises(ValueError):
                audit_metadata(data)
    def test_pinned_digest_and_tamper(self):
        payload=b"hello"
        asset=Asset("test",len(payload),hashlib.sha1(b"blob 5\0"+payload).hexdigest())
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test";p.write_bytes(payload)
            self.assertEqual(digest(p,asset)["sha256"],hashlib.sha256(payload).hexdigest())
            p.write_bytes(b"jello")
            with self.assertRaises(ValueError):
                digest(p,asset)
    def test_license_gate(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(PermissionError):
                acquire("metadata",d)

if __name__=="__main__":
    unittest.main()
