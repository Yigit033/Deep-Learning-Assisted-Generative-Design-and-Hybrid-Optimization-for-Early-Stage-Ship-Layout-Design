# Thesis

**Deep Learning-Assisted Generative Design and Hybrid Optimization for Early-Stage Ship Layout Design** (MSc)

## Research question

> **At what problem difficulty does learned guidance start to help constraint-based layout search?**

Early-stage internal arrangement is a constrained combinatorial problem. A layout must satisfy hard geometric and functional rules, and among the feasible layouts some are better than others. Two families of methods compete:

- **Classical search:** exact constraint checks with randomized local search, CP-SAT, NSGA-II and Pareto destroy-and-repair.
- **Learned guidance:** models trained on solver behaviour that reorder candidate moves inside the same search. They never prune.

The thesis does not assume learning helps. It measures *where* it helps, as a function of problem difficulty, against the strongest classical control under equal search budgets.

## Method principles

- **Hybrid, not replacement.** The mathematical engine (validator, search, Pareto archive, hypervolume) is the backbone. Learned models are an optional ordering policy inside it.
- **Independent validation.** Every reported layout is re-checked by a validator that shares no code path with the generator.
- **Strongest control.** AI variants are compared with the best classical method at equal search budget, never with a weak baseline.
- **Frozen protocols.** Protocols, checkpoints and thresholds are committed before results. Negative results are kept and reported.
- **No overclaiming.** "No feasible layout found" is not a proof of infeasibility, and synthetic evidence is not real-vessel validation.

## Verified evidence (synthetic, development scale)

| Study | Setup | Result |
|---|---|---|
| Learned ranking quality ([NETWORK_AI](history/NETWORK_AI.md)) | 648 audited actions; validation family-macro strict-pair accuracy | handcrafted .771, pairwise linear .768, GINE GNN .680, GNN without edges .680, MLP .599. Graph edges add nothing measurable. |
| Matched optimization, development ([ADVANCED_OPTIMIZATION](history/ADVANCED_OPTIMIZATION.md)) | 40 runs, 4 cases × 2 seeds × 5 methods | Mean HV: classical repair **.835**, AI repair .795, NSGA-II .766. AI repair vs classical repair: 2 wins, 6 losses. |
| Held-out inference ([FINAL_SCIENTIFIC_VALIDATION](thesis/FINAL_SCIENTIFIC_VALIDATION.md), P1.1) | 1,361 sequestered test and OOD actions, no fitting | Ranking test/OOD: pairwise .730/.780, graph .701/.723, heuristic .694/.751. |
| Frozen dense evaluation (P1.2) | 8 dense roots × 2 seeds × 5 methods, 80/80 feasible | Mean HV: classical repair **.714**, AI repair .711, NSGA-II .701. AI vs classical repair Δ −.003, 2 wins, 2 ties, 4 losses, 95% CI [−.011, .004]. |

**Reading.** Neighbourhood repair is the most effective classical component: +.088 HV over the legacy portfolio in development and +.021 in the dense evaluation. Learned guidance is competitive with the strongest classical control but has not beaten it. The likely reason is that **the benchmark problems are too easy**. The 24-room network case finds its first feasible layout in about 0.6 s, the reference deck in milliseconds, and all 80 dense runs were feasible. When classical search already saturates, ordering advice has no room to pay off. That observation is what the research question targets.

## Planned study: the difficulty threshold

*Planned; not run. The protocol will be frozen and committed before any result is produced.*

1. **Difficulty axes**, varied independently on evaluation-only instances, each with a constructive feasibility witness that is never shown to the solver:
   - occupancy (room area / usable area), from ≈0.35 up to near-packed;
   - hard-constraint density (required and forbidden adjacencies, zone restrictions);
   - geometric freedom (allowed shapes per room, corridor topology).
2. **Methods:** classical repair (control), AI repair with the frozen checkpoints and no retraining, NSGA-II, and local search, all at equal search budgets with several seeds.
3. **Outcomes:** time to first feasible, feasibility rate within budget, hypervolume at a fixed reference, and AI-call overhead. Paired deltas are reported per difficulty level, with failures counted as HV 0.
4. **Analysis:** locate the difficulty level, if any, where AI repair's paired advantage turns positive and stays positive. If none is found in the tested range, report that as the result.
5. **External check:** if licensing allows, run the same methods on the public ShipSpace-GA arrangement benchmark (Odendaal & de Winter, arXiv:2610.09585) to test whether the threshold transfers beyond this project's generators.

Retraining for hard instances is a separate, later step. It happens only if frozen models fail and the difficulty threshold has been measured first.

## Open items

- **Real vessels.** No real deck has been admitted. The pinned public Gunnerus drawing is review-only, with unresolved scale, access and mobility. Real-vessel transfer remains open, and the thesis will say so.
- **Literature.** The [literature review](thesis/LITERATURE_REVIEW.md) is a focused working draft and still needs to be extended into a systematic review.
- **Domain scope.** The model covers a single deck, rectangles on a grid and two objectives. Frame spacing, fire zones, bulkheads and multi-deck interaction are out of scope and listed as limitations.

## Thesis foundation documents

[Problem formulation](thesis/PROBLEM_FORMULATION.md) · [Research gap](thesis/RESEARCH_GAP.md) · [Literature review](thesis/LITERATURE_REVIEW.md) · [Research evidence](thesis/RESEARCH_EVIDENCE.md) · [Existing solutions](thesis/EXISTING_SOLUTIONS.md) · [Dataset research](thesis/DATASET_RESEARCH.md) · [Final scientific validation](thesis/FINAL_SCIENTIFIC_VALIDATION.md) · [Scientific evidence record](thesis/SCIENTIFIC_EVIDENCE.md)

How the numbers above can be checked is described in [Reproducibility](REPRODUCIBILITY.md).
