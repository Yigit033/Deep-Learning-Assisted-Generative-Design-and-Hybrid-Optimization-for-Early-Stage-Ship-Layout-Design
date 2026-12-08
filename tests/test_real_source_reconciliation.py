import unittest,importlib.util
from ship_layout.real_source_reconciliation import reconcile
HAS=importlib.util.find_spec("shapely") is not None
class SourceReconciliationTests(unittest.TestCase):
    @unittest.skipUnless(HAS,"optional geometry")
    def test_missing_references_not_automatic_admission(self):
        ring=[[0,0],[3000,0],[3000,2000],[0,2000],[0,0]]
        lines=[{"id":str(i),"xy":[a,b]} for i,(a,b) in enumerate(zip(ring,ring[1:]))]
        p={"linework":lines,"faces":[{"handle":"f","ring":ring,"holes":[],"source_line_ids":["0"]}],
           "selected_area_matches":[{"source_row":"r","face_id":"f","relative_error":0.}]}
        r=reconcile(p);self.assertEqual(r["supported_after_search"],1)
        self.assertEqual(r["candidates"][0]["disposition"],"CITATION_OMISSION_POSSIBLE")
        self.assertFalse(r["candidates"][0]["admitted"]);self.assertEqual(r["reviewed_metric_decks"],0)
        p["linework"]=lines[:2];r=reconcile(p)
        self.assertEqual(r["supported_after_search"],0)
if __name__=="__main__":unittest.main()
