# P4.2 — Candidate-conditioned graph neural network
> v0.9 · Development experiment, not a final model or production design tool

## Verified classical learning baseline
P4.1 CI [47767872783](https://github.com/Yigit033/Deep-Learning-Assisted-Generative-Design-and-Hybrid-Optimization-for-Early-Stage-Ship-Layout-Design/actions/runs/47767872783) passed. Family-macro pairwise ranking: uniform 0.5000, heuristic 0.5342, ridge 0.7208, histogram boosting 0.7203, XGBoost 0.6324. Selected ridge and logistic; validation AP 0.9995, observed FOUND selection 41/41 groups containing a FOUND action. These are teacher-label metrics, not verified search benefit. Simple models are strong comparators. Near-perfect classification may reflect synthetic domain-pressure cues.

## Graph experiment
Same frozen P3.3 dataset hash and P4.1 validation split. Candidate-conditioned room nodes (13 original features + six target geometry features + one candidate-to-placed-door distance); three edge features; two 32-channel GINE layers with residuals and normalization, mean pooling and target embedding; same 26 inference-available tabular features. Two heads predict bounded normalized cost and observed completion probability. Smooth-L1 cost loss on FOUND only and BCE on known labels; UNKNOWN_BUDGET excluded. Train-only tabular standardization. No solved labels enter model input.

Three fixed seeds (7,19,31), 40 epochs, batch 64, CPU single thread, AdamW. Compare full graph, same architecture with all edges removed, and tabular-only neural baseline. No validation hyperparameter tuning; seed 7 checkpoint retained by predeclared rule. Metrics use P4.1 helpers, same group and family weighting. Report per-seed and mean/SD; three seeds are descriptive, not significance evidence. The graph model also sees node geometry; no-edges is the main graph-structure ablation, not a fully parameter-matched comparison to ridge. Edge deletion tests whether relationships add information beyond the fixed shared tabular context. All data are synthetic; test/OOD are not opened. No real-ship or online search result.

## Reproduce
Download the exact P3.3 and P4.1 artifacts as specified in CI. Install CPU torch and dependencies:
```bash
python -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r requirements-gnn.txt
python -m unittest discover -s tests -v
python -m ship_layout.gnn_pilot
```
Outputs: report JSON and seed-7 state_dict checkpoint; verified reload with weights_only=True. Do not load untrusted artifacts. Direct dependencies pinned; full lock pending. See [GINEConv](https://pytorch-geometric.readthedocs.io/en/2.6.1/generated/torch_geometric.nn.conv.GINEConv.html) and [CPU installation](https://docs.pytorch.org/get-started/previous-versions/).

## Next gate
Review actual CI metrics against ridge/logistic and edge-free model. Do not claim graph advantage merely because GNN trains. P5 compares learned ranking against no-learning ordering in the same search with independent verification, matched budgets and feature/inference overhead. Continue real-data track in parallel; synthetic benchmark is not a realistic ship generator.
