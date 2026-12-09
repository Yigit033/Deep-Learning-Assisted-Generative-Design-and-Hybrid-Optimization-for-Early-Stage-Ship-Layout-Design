import importlib.util
import unittest

HAS_GRAPH=all(importlib.util.find_spec(k) is not None for k in ("torch","torch_geometric"))


@unittest.skipUnless(HAS_GRAPH,"optional graph dependencies")
class GraphTests(unittest.TestCase):
    def test_graph_batch_and_permutation(self):
        import torch
        from torch_geometric.data import Batch
        from ship_layout.graph_learning import candidate_graph,CandidateGNN,NODE_DIM
        from ship_layout.tabular_features import FeatureContext,FEATURE_NAMES
        from ship_layout.model import Placement
        from test_reference import tiny
        s=tiny(); ctx=FeatureContext(s)
        g=candidate_graph(ctx,(),"a",Placement("a",0,0,1,1,(0,1)))
        self.assertEqual(g.x.shape,(2,NODE_DIM))
        self.assertEqual(g.edge_attr.shape,(2,3))
        self.assertEqual(int(g.target_mask.sum()),1)
        permutation=torch.tensor([1,0])
        other=g.clone(); other.x=g.x[permutation]; other.target_mask=g.target_mask[permutation]
        other.edge_index=permutation[g.edge_index]
        for mode in ("graph","no_edges","tabular"):
            model=CandidateGNN(torch.zeros(len(FEATURE_NAMES)),torch.ones(len(FEATURE_NAMES)),mode=mode)
            model.eval()
            with torch.no_grad():
                c,l=model(Batch.from_data_list([g,other]))
            self.assertTrue(torch.allclose(c[0],c[1],atol=1e-6))
            self.assertTrue(torch.allclose(l[0],l[1],atol=1e-6))


if __name__=="__main__":
    unittest.main()
