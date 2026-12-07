import importlib.util
import unittest
from ship_layout.metric_rank_learning import ordered_pairs,group_loss
from ship_layout.metric_rank_benchmark import OrdinalRanker

TORCH=all(importlib.util.find_spec(k) is not None for k in ("torch","torch_geometric"))
HAS=TORCH and importlib.util.find_spec("shapely") is not None

class GroupedRankTests(unittest.TestCase):
    def test_only_known_strict_within_state_pairs(self):
        rs=[{"scenario":s,"group":"a","cost":c,"outcome":o} for s,c,o in
            [("x",.1,"FOUND"),("x",.3,"FOUND"),("x",.1,"FOUND"),
             ("x",None,"NO_COMPLETION"),("x",None,"UNKNOWN_BUDGET"),("y",.2,"FOUND")]]
        c,f=ordered_pairs(rs)
        self.assertEqual(c,[[(0,1),(2,1)]])
        self.assertEqual(f,[[(0,3),(1,3),(2,3)]])
    @unittest.skipUnless(TORCH,"optional GNN stack")
    def test_loss_direction_and_gradient(self):
        import torch
        good=torch.tensor([.1,.9,.8],requires_grad=True)
        bad=torch.tensor([.9,.1,.8])
        self.assertLess(group_loss(good,[[(0,1)]]).item(),group_loss(bad,[[(0,1)]]).item())
        group_loss(good,[[(0,1)]]).backward()
        self.assertGreater(good.grad[0],0);self.assertLess(good.grad[1],0)
        self.assertEqual(good.grad[2],0)
    @unittest.skipUnless(HAS,"optional GNN and geometry")
    def test_new_rankers_are_soft_ordering_only(self):
        import torch
        from ship_layout.metric_graph_model import MetricGNN
        from ship_layout.engineering_comparison import tiny
        from ship_layout.hybrid import solve_hybrid
        c=tiny();ref=solve_hybrid(c.scenario,"local",budget=100000,constraints=c)
        for mode in ("graph","tabular"):
            torch.manual_seed(7)
            model=MetricGNN(mode,torch.zeros(44),torch.ones(44),torch.zeros(28),torch.ones(28),torch.zeros(4),torch.ones(4))
            model.eval()
            r=solve_hybrid(c.scenario,"gnn",ranker=OrdinalRanker(c,model),budget=100000,optimized=True,constraints=c)
            self.assertEqual(r.status,"COMPLETE")
            self.assertEqual([q for q,_ in r.archive],[q for q,_ in ref.archive])
            self.assertEqual(r.work["valid_completed"],ref.work["valid_completed"])
            self.assertEqual(r.work["fallback_count"],0)
if __name__=="__main__":unittest.main()
