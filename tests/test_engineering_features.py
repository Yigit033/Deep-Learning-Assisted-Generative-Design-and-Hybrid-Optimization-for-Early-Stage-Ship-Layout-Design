import importlib.util
import unittest
from ship_layout.engineering_features import EngineeringEncoder,FEATURE_NAMES,NODE_DIM,EDGE_DIM,pyg_data
from ship_layout.engineering_comparison import tiny
from ship_layout.tabular_features import FeatureContext,IncrementalFeatureContext
from ship_layout.hybrid import solve_hybrid

HAS=importlib.util.find_spec("shapely") is not None
TORCH=HAS and all(importlib.util.find_spec(x) is not None for x in ("torch","torch_geometric"))

@unittest.skipUnless(HAS,"optional metric geometry")
class EngineeringFeatureTests(unittest.TestCase):
    def test_contract_and_dimensions(self):
        c=tiny();e=EngineeringEncoder(c);p=e.ctx.domains["a"][0][0]
        v=e.vector((),"a",p);g=e.graph((),"a",p,tabular=v)
        self.assertEqual(len(v),44)
        self.assertEqual(len(FEATURE_NAMES),44)
        self.assertEqual(v[:26],e.ctx.vector((),"a",p))
        self.assertTrue(all(len(x)==NODE_DIM==28 for x in g["node_features"]))
        self.assertTrue(all(len(x)==EDGE_DIM==4 for x in g["edge_features"]))
        self.assertEqual(g["tabular"],v)
        with self.assertRaises(ValueError):EngineeringEncoder(c,FeatureContext(c.scenario))
    def test_incremental_nonempty_prefix(self):
        c=tiny();e=EngineeringEncoder(c);r=solve_hybrid(c.scenario,"local",budget=10000,constraints=c)
        p,q=r.archive[0][1];prefix=(p,)
        ctx=IncrementalFeatureContext(c.scenario,c.accepts)
        fixed=[ctx.by_p[p]]
        active={q.room_id:[v for v in ctx.domains[q.room_id] if ctx.legal(v,fixed)]}
        ctx.bind(prefix,q.room_id,active,lambda:None)
        online=EngineeringEncoder(c,ctx)
        self.assertEqual(online.vector(prefix,q.room_id,q),e.vector(prefix,q.room_id,q))
        self.assertEqual(online.graph(prefix,q.room_id,q),e.graph(prefix,q.room_id,q))
    def test_runtime_ranker_contract(self):
        c=tiny();cached=[]
        def rank(ctx,partial,target,candidates,check):
            if not cached:cached.append(EngineeringEncoder(c,ctx))
            scores=[]
            for p in candidates:
                check();scores.append(-cached[0].vector(partial,target,p)[38])
            return scores,0.,0.
        x=solve_hybrid(c.scenario,"local",budget=100000,constraints=c)
        y=solve_hybrid(c.scenario,"ml",ranker=rank,optimized=True,budget=100000,constraints=c)
        self.assertEqual([q for q,_ in x.archive],[q for q,_ in y.archive])
        self.assertEqual(x.work["valid_completed"],y.work["valid_completed"])
    @unittest.skipUnless(TORCH,"optional torch geometric")
    def test_pyg_contract(self):
        c=tiny();e=EngineeringEncoder(c);p=e.ctx.domains["a"][0][0]
        g=pyg_data(e.graph((),"a",p))
        self.assertEqual(tuple(g.x.shape),(2,28))
        self.assertEqual(g.edge_attr.shape[1],4)
        self.assertEqual(tuple(g.tabular.shape),(1,44))
        self.assertEqual(int(g.target_mask.sum()),1)
if __name__=="__main__":unittest.main()
