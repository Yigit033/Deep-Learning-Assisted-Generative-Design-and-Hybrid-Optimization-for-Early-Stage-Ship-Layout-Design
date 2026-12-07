import unittest,importlib.util
from ship_layout.network_features import NetworkEncoder,NAMES,NODE_DIM,EDGE_DIM
from ship_layout.network_data import project,samples
from ship_layout.concept_project import compile_project
from ship_layout.tabular_features import FeatureContext,IncrementalFeatureContext
HAS=importlib.util.find_spec("shapely") is not None
TORCH=HAS and all(importlib.util.find_spec(k) is not None for k in ("torch","torch_geometric"))
class NetworkLearningTests(unittest.TestCase):
    @unittest.skipUnless(HAS,"optional geometry")
    def test_network_graph_parity(self):
        c=compile_project(project(0));ctx=FeatureContext(c.scenario,c.accepts)
        ctx2=IncrementalFeatureContext(c.scenario,c.accepts,setup_check=lambda:None)
        rid=next(iter(ctx.domains));p=ctx.domains[rid][0][0]
        a=NetworkEncoder(c,ctx);b=NetworkEncoder(c,ctx2)
        g=a.encode((),rid,p)
        self.assertEqual(g,b.encode((),rid,p))
        self.assertEqual(g["tabular"],a.encode((),rid,p,graph=False))
        self.assertEqual(len(g["tabular"]),len(NAMES))
        self.assertEqual(len(g["nodes"]),len(c.scenario.rooms)+2)
        self.assertTrue(any(v[1]==1 for v in g["edge_attr"]))
        self.assertTrue(any(v[2]==1 for v in g["edge_attr"]))
        self.assertTrue(all(len(v)==NODE_DIM for v in g["nodes"]))
        self.assertTrue(all(len(v)==EDGE_DIM for v in g["edge_attr"]))
    @unittest.skipUnless(HAS,"optional geometry")
    def test_teacher_witness_and_unknown_contract(self):
        from ship_layout.learning_data import decode_placement
        c=compile_project(project(0));rs=samples(c,7,groups=2,actions=3)
        self.assertTrue(rs)
        for r in rs:
            if r["witness"] is None:self.assertEqual(r["outcome"],"UNKNOWN_BUDGET");self.assertIsNone(r["cost"])
            else:
                layout=tuple(map(decode_placement,r["witness"]));self.assertTrue(c.validate(layout)["engineering_pass"])
                self.assertIn(decode_placement(r["action"]),layout)
    @unittest.skipUnless(TORCH,"optional graph stack")
    def test_actual_network_forward_backward(self):
        import torch
        from torch_geometric.data import Batch
        from ship_layout.network_model import NetworkGNN
        from ship_layout.network_features import tensor
        c=compile_project(project(0));ctx=FeatureContext(c.scenario,c.accepts);rid=next(iter(ctx.domains))
        e=NetworkEncoder(c,ctx);b=Batch.from_data_list([tensor(e.encode((),rid,v[0])) for v in ctx.domains[rid][:2]])
        for mode in ("graph","no_edges","tabular"):
            m=NetworkGNN(mode,torch.zeros(len(NAMES)),torch.ones(len(NAMES)),torch.zeros(NODE_DIM),torch.ones(NODE_DIM),torch.zeros(EDGE_DIM),torch.ones(EDGE_DIM))
            scores=m(b);self.assertEqual(tuple(scores.shape),(2,));scores.mean().backward()
            self.assertTrue(all(torch.isfinite(p.grad).all() for p in m.parameters() if p.grad is not None))
if __name__=="__main__":unittest.main()
