# Research Gap & Experimental Thesis Plan
> Phase 0 · v0.1 · 2026-12-07 · Hypothesis register, not a novelty claim

**Working title:** Deep Learning-Assisted Generative Design and Hybrid Optimization for Early-Stage Ship Layout Design

[Evidence](LITERATURE_REVIEW.md) · [Solutions](EXISTING_SOLUTIONS.md) · [Data](DATASET_RESEARCH.md) · [Formal problem](PROBLEM_FORMULATION.md)

## 1. What is already known

Automatic ship arrangement generation is established research (L02–L04). Multi-objective and hybrid deck arrangement optimization already exist (L05–L07). Graph-conditioned neural floorplans exist in architecture (L10–L11). Learning-assisted optimization also exists in related marine layout tasks (L13). A recent preprint reports a large procedural ship arrangement dataset (L09). None of these facts alone proves that the proposed contribution is new.

## 2. Candidate research gap

A testable opportunity is the integration of a learned relational placement prior with a common constraint-preserving search pipeline for early-stage civilian deck layout, with rigorous evaluation on unseen scenario families, strong baselines, feasibility verification and accounting for training/inference/repair cost.

This is a provisional gap: the current scoping search has not established that no equivalent work exists. Full-text comparison with the closest learning-assisted ship arrangement research is mandatory.

| Gap candidate | Proposed contribution | Evidence needed |
|---|---|---|
| G1: Learned search benefit | GNN ranking of candidate placements within a shared solver/search | Controlled comparison against no-learning and tabular ranking |
| G2: Feasibility and robustness | Independent validator and held-out family evaluation | Invalid-output audits; OOD degradation; no relaxation of hard constraints |
| G3: Reproducibility | Versioned scenario schema, synthetic benchmark, fixed protocol | Rights-cleared artifacts, repeatable runs, documented limitations |

**Primary thesis contribution candidate: G1.** G2 and G3 support credibility. A UI, CAD exporter, data generator or algorithm combination alone is not sufficient scientific novelty.

## 3. Research questions and hypotheses

| Question | Testable hypothesis |
|---|---|
| RQ1: Does learned candidate ordering improve search efficiency? | H1: Hybrid method reduces median time to first feasible design relative to the same non-learning search on held-out families. |
| RQ2: Is quality preserved? | H2: Feasible return rate and normalized hypervolume remain within preregistered non-inferiority margins versus strongest matched-budget baseline. |
| RQ3: Is relational learning necessary? | H3: GNN outperforms a non-graph predictor and handcrafted ordering after including inference/repair costs. |
| RQ4: Does the method transfer? | H4: Efficiency benefits remain on unseen deck/requirement families, with degradation explicitly reported. |

Null outcomes are legitimate. If GNN provides no improvement, report the result and prefer simpler search. Do not retrospectively change metrics or exclude hard cases to manufacture positive findings.

## 4. Experiment matrix

| Experiment | Comparison | Controlled factors |
|---|---|---|
| E0 | Hand-calculated / enumerated tiny cases versus validator and CP-SAT | Same discrete geometry, requirements and constraints |
| E1 | B0 random constructive, B1 CP-SAT, B2 NSGA-II | Same evaluator, split and budgets |
| E2 | H1 GNN vs random/handcrafted ordering | Same search controller, decoder, repair and stopping rule |
| E3 | H1 vs tabular learner / graph-edge ablation | Same training records, tuning policy and search controller |
| E4 | In-distribution vs OOD family | Frozen models, metrics and constraints |
| E5 | End-to-end cost and robustness | Include training cost, inference, failures, timeouts and sensitivity to grid resolution |

Primary outcome: time to first independently feasible candidate, with unsuccessful runs treated as censored and feasibility rate reported. Secondary outcomes: hypervolume, diversity, feasibility rate, evaluation count, training cost and runtime. Use paired scenario-level effects and confidence intervals. See problem formulation for metric definitions and provisional success target. A pilot will set margins and sample size; do not treat pilot/tuning cases as final test cases.

## 5. Threats to validity

| Risk | Consequence | Mitigation / decision |
|---|---|---|
| Synthetic generator bias | Model learns generator quirks rather than naval principles | Multiple generators, grouped split, civilian external review |
| Data access or license failure | No industrial generalization evidence | Synthetic benchmark fallback; disclose limits |
| Baseline weakness | Artificial AI improvement | CP-SAT, NSGA-II and same-search ablation; tune fairly |
| Label ambiguity | Arbitrary single target for multiple valid layouts | Ranking / multiple acceptable actions |
| Constraint leakage | Invalid or memorized outputs look good | Independent validator, frozen test manifest |
| Compute overhead | AI slower overall despite fewer evaluations | Wall time and amortization including training |
| Simplified geometry | Findings do not generalize to whole ship | Scope claims to modeled single-deck problem |
| Novelty collision | Equivalent prior work found | Refine question or pivot to controlled replication |

## 6. Research roadmap and go/no-go gates

| Phase | Deliverable | Gate |
|---|---|---|
| P0 Research | Five linked planning docs; full-text evidence matrix; supervisor review | Confirm focused question and data rights |
| P1 Formal benchmark | Schema, fixtures, independent evaluator and small solver cases | Correctness on hand-verifiable examples |
| P2 Baselines and data | Reproducible grouped dataset and competitive baselines | Sufficient diversity, no leakage, measurable search difficulty |
| P3 Learning | Candidate ranking model and matched-control experiment | Measurable benefit on validation or documented no-go |
| P4 Evaluation | Frozen tests, ablations, uncertainty and limitations | Honest comparison including negative findings |
| P5 Optional product | CAD adapter and interactive review | Only after thesis core is stable |

Timeline depends on data access, supervisor and solver runtime; no dates or outcomes are committed.

## 7. Supervisor discussion agenda

1. Is single-deck civilian accommodation/service layout an acceptable thesis unit, or should a different civilian vessel type be chosen?
2. Which objective trade-offs are meaningful in actual early-stage work?
3. Which constraints must be modeled, and which are explicitly deferred?
4. Can rights-cleared reference layouts and expert evaluations be obtained?
5. Is the learning-assisted search hypothesis sufficiently distinct from closest prior work?
6. What compute budget, reproducibility standard and publication/IP restrictions apply?

## 8. Claim boundaries

Current deliverables are research planning only. No code, acquired dataset, trained model, benchmark or verified improvement exists. Do not claim full-ship layout automation, regulatory compliance, guaranteed global optimality, industrial readiness or first-ever novelty. Research is successful when the hypothesis is evaluated rigorously, even if it is rejected.

## 2026-12-07 evidence update
The [focused review](RESEARCH_EVIDENCE.md) supports explicit path-based access proxies and controlled comparison; it does not establish novelty. Phase 1 begins with R0, a reduced classical reference. No learning benefit is asserted.
