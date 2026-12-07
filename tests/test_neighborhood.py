import unittest,importlib.util
from ship_layout.neighborhood import solve_repair,RepairConfig,cached_score
from ship_layout.adaptive_policy import RankAllowanceExpired
from ship_layout.engineering_comparison import tiny
from ship_layout.hybrid import solve_hybrid
from ship_layout.metrics import archive_metrics
from ship_layout.tabular_features import FeatureContext
from ship_layout.validator import objectives
HAS=importlib.util.find_spec("shapely") is not None
class RepairTests(unittest.TestCase):
    def test_invalid_limits(self):
        for kw in ({"candidate_limit":0},{"rank_fraction":1.},{"rank_call_s":float("nan")}):
            with self.assertRaises(ValueError):RepairConfig(**kw)
    @unittest.skipUnless(HAS,"optional geometry")
    def test_empty_seed_and_bad_score(self):
        c=tiny();r=solve_repair(c,(),1.,7)
        self.assertEqual(r.status,"NO_SEED")
        initial=solve_hybrid(c.scenario,"local",constraints=c,budget=10000).archive
        self.assertTrue(initial)
        with self.assertRaises(ValueError):solve_repair(c,(((999999,999999),initial[0][1]),),1.,7)
    @unittest.skipUnless(HAS,"optional geometry")
    def test_exact_scores_and_pareto_preservation(self):
        c=tiny();s=c.scenario;initial=solve_hybrid(s,"local",constraints=c,budget=10000).archive[:1]
        ctx=FeatureContext(s,c.accepts)
        events=[]
        r=solve_repair(c,initial,5.,7,config=RepairConfig(neighborhoods=5),on_incumbent=lambda t,q,l:events.append((t,q,l)))
        self.assertGreater(r.work["completed_candidates"],0)
        self.assertGreaterEqual(archive_metrics(s,r.archive)["normalized_hypervolume"],archive_metrics(s,initial)["normalized_hypervolume"])
        for q,l in r.archive:
            self.assertEqual(cached_score(s,l,ctx.paths),objectives(s,l));self.assertEqual(q,objectives(s,l));self.assertTrue(c.validate(l)["engineering_pass"])
        for t,q,l in events:self.assertLessEqual(t,5.);self.assertEqual(q,objectives(s,l))
    @unittest.skipUnless(HAS,"optional geometry")
    def test_rank_expiry_and_error_contract(self):
        c=tiny();initial=solve_hybrid(c.scenario,"local",constraints=c,budget=10000).archive[:1]
        def expired(*a):raise RankAllowanceExpired
        config=RepairConfig(neighborhoods=3)
        r=solve_repair(c,initial,5.,7,rankers=(expired,),config=config)
        self.assertGreater(r.work["adaptive_rank_expired"],0);self.assertEqual(r.work["fallback_count"],0)
        def bad(*a):return [float("nan")]*len(a[3]),0.,0.
        with self.assertRaises(ValueError):solve_repair(c,initial,5.,7,rankers=(bad,),config=config)
    @unittest.skipUnless(HAS,"optional geometry")
    def test_learned_repair_actually_calls_ranker(self):
        c=tiny();initial=solve_hybrid(c.scenario,"local",constraints=c,budget=10000).archive[:1]
        seen=[]
        def rank(ctx,partial,target,candidates,check):
            seen.append((len(partial),target));return [-p.x for p in candidates],0.,0.
        r=solve_repair(c,initial,5.,7,rankers=(rank,),config=RepairConfig(neighborhoods=4))
        self.assertTrue(seen);self.assertGreater(r.work["adaptive_rank_success"],0)
        self.assertGreaterEqual(archive_metrics(c.scenario,r.archive)["normalized_hypervolume"],archive_metrics(c.scenario,initial)["normalized_hypervolume"])
if __name__=="__main__":unittest.main()
