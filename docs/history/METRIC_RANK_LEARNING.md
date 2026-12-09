# P6.5c — Direct grouped neural ranking (v0.26)
Motivation: P6.5b measured pairwise ML .813829/.816254 HV at 0.5/2 s; old GNN .768445/.777553, NSGA-II .806372/.824851. Do not assume deep learning is superior. Five validation groups, not final blind evidence.

## Fixed training experiment
Same verified 1082 train / 247 validation actions, 44/28/4 feature contract; no data growth or real training. Group batches of 16 complete decision states, 30 epochs, three seeds (7,19,31). Same train-only normalization, GINE architecture and AdamW as base; matched grouped pointwise control uses same batches, initialization, auxiliary cost/classification loss. Rank loss adds within-state strict FOUND pairs (weight 1) and FOUND vs certified NO_COMPLETION pairs (weight .5). Average logistic loss per state, unknowns and ties excluded; cost auxiliary weight 4, classification weight 1. No cross-state ranking or label leakage. Score is ordinal for online inference; classifier metric auxiliary, not used to prune. Four variants (graph_rank, graph_pointwise, no_edges_rank, mlp_rank) × three seeds = 12 experiments. Seed 7 checkpoint fixed before outcome; reload all four checkpoints; report mean/SD and decision metrics. Graph-vs-pointwise isolates rank objective conditional on same grouped batch/architecture; no-edge vs graph and MLP show whether graph contributes. No guarantee of improved results.

## Online comparison
230 paired runs: 160 equal-wall (0.5/2 s) and 70 equal-branch (150 attempts, same controller only); same five validation groups and two search seeds. Compare graph_rank, graph_pointwise, mlp_rank, old GNN, pairwise ML, handcrafted, local and NSGA-II (wall only). Old GNN retains combined cost/feasibility policy; new neural scores are pure ordinal. MLP avoids graph construction at inference; check prediction equivalence. No-edge variant offline only. Re-run baselines in same environment, not compare timing across CI machines. Strict deadline observer and independent geometry audit unchanged. Report per-run coordinates, 40 SVGs, CSV, JSON, paired deltas, first feasible and ranking cost. Model load and common compilation separate. Partial ranking calls included only in total ranking time. Not a final blind or real-vessel benchmark. If graph fails, retain strongest simpler policy, do not increase model complexity without evidence.

## Reproduce
Same artifact downloads as METRIC_BENCHMARK.md, then:
```powershell
.\.venv\Scripts\python.exe -m ship_layout.metric_rank_learning
.\.venv\Scripts\python.exe -m ship_layout.metric_rank_benchmark
```
CI uses full dependency gate, zero skipped tests; check actual results before claiming success. Real calibration remains separate.
