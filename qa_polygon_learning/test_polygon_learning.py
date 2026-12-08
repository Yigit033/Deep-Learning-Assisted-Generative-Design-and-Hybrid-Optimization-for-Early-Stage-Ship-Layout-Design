import unittest
import numpy as np
import torch
from ship_layout.polygon_research.polygon_dataset import family,labels,partition
from ship_layout.polygon_research.polygon_features import Encoder,MAX_ROOMS,TAB_DIM
from ship_layout.polygon_research.polygon_gnn import PolygonGNN
from ship_layout.polygon_research.polygon_search import search
from ship_layout.polygon_research.advanced_polygon import Compiled,oracle
from itertools import product

class LearningQA(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1);cls.c=Compiled(family(0));cls.e=Encoder(cls.c)
    def test_exact_completion_labels(self):
        c,e=self.c,self.e;groups,n=labels(c,e,0)
        allg=[(g,e.scalar(c.evaluate(g)[1])) for g in product(*c.domains) if not c.evaluate(g)[0]]
        self.assertEqual(n,len(allg))
        for group in groups:
            for p,f,y in group:
                self.assertAlmostEqual(y,min((v for g,v in allg if g[:len(p)]==p),default=2.))
                self.assertTrue(np.isfinite(f[0]).all())
    def test_feature_and_graph(self):
        c,e=self.c,self.e
        p=next((a,) for a in c.domains[0] if e.state((a,)) is not None)
        t,n,ed,m=e.encode(p)
        self.assertEqual(t.shape,(TAB_DIM,));self.assertEqual(m.sum(),len(c.rooms))
        self.assertTrue(np.allclose(ed,ed.transpose(1,0,2)))
        model=PolygonGNN().eval()
        with torch.inference_mode():
            v=model(*[torch.from_numpy(x[None]) for x in (n,ed,m,t)])
            order=np.array([*reversed(range(len(c.rooms))),*range(len(c.rooms),MAX_ROOMS)])
            z=model(*[torch.from_numpy(x[None]) for x in (n[order],ed[order][:,order],m[order],t)])
        torch.testing.assert_close(v,z)
    def test_order_not_feasibility(self):
        c,e=self.c,self.e;truth,_=oracle(c)
        for ranker in (None,lambda f:np.arange(len(f))[::-1]):
            r=search(c,e,ranker,seconds=15)
            self.assertTrue(r["complete_finite_search"])
            self.assertEqual({tuple(q) for q in r["front"]},set(truth))
    def test_split(self):
        self.assertEqual([sum(partition(i)==s for i in range(28)) for s in ("train","validation","test")],[16,6,6])
    def test_gate(self):
        p=family(0);p["source_kind"]="real_cad_review_candidate"
        with self.assertRaises(ValueError):Compiled(p)
    def test_deadline(self):
        r=search(self.c,self.e,seconds=1e-12)
        self.assertFalse(r["complete_finite_search"]);self.assertFalse(r["front"])

if __name__=="__main__":unittest.main()
