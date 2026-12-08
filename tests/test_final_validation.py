import unittest,importlib.util
from ship_layout.final_validation import dense_case,CASES,paired,verify_hashes
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
HAS=importlib.util.find_spec("shapely") is not None
class FrozenValidationTests(unittest.TestCase):
    @unittest.skipUnless(HAS,"optional geometry")
    def test_all_dense_cases_have_witness(self):
        cases=[dense_case(i) for i in range(len(CASES))]
        self.assertEqual(len({r["project_sha256"] for _,r in cases}),8)
        self.assertTrue(all(r["density"]>=.60 and 1<=r["rooms"]<=32 for _,r in cases))
    def test_paired_root_not_seed(self):
        rows=[{"case":i,"seed":s,"method":m,"hv":v} for i in (0,1) for s in (7,19) for m,v in (("a",.7+i*.1),("b",.6))]
        p=paired(rows,"a","b");self.assertEqual(p["root_count"],2);self.assertAlmostEqual(p["mean_delta_hv"],.15);self.assertEqual(p["root_wins"],2)
        with self.assertRaises(ValueError):paired(rows[:-1],"a","b")
    def test_frozen_hash_rejects_modified_file(self):
        with TemporaryDirectory() as d:
            p=Path(d);(p/"model").write_bytes(b"original");h=hashlib.sha256(b"original").hexdigest()
            verify_hashes(p,{"model":h});(p/"model").write_bytes(b"modified")
            with self.assertRaises(ValueError):verify_hashes(p,{"model":h})
if __name__=="__main__":unittest.main()
