# P6.5b — AI-assisted metric hybrid benchmark
v0.25. Frozen development models from CI 47813711770, feature artifact 47812204963 and data 47809450304. Strictly verify data and model hashes, shared GINE architecture with frozen seed-7 checkpoint, replay 247 validation actions and compare reported metrics. No retraining for benchmark, no test/OOD file opens, no real geometry admission. Separate pure ordinal pairwise ranker, selected XGB44 + logistic26 calibrated-cost proxy, GINE cost+feasibility ranker; all soft ordering, exact same constraints and independent leaf audits. No fallback. Legacy APIs unchanged except optional archive observer.

## Fixed protocol
Five canonical validation families/geometry groups, all four profiles, two seeds 7/19, two wall limits 0.5/2.0 s. Eight methods: random, local, handcrafted, pairwise, combined ML, GNN, CP-SAT and NSGA-II (population 32); 160 wall runs. Six hybrid policies also 150 attempted branches, 60 runs; never compare CP branches/NSGA evaluations to hybrid attempts. 220 total, deterministic shuffled blocks and method order, single-thread environment, warm loaded models. Common problem compilation and model load measured separately. Domain generation, model construction (CP), feature setup, feature scoring, inference and validation inside solver budgets. No hints from constructive witnesses or labels. Cooperative deadlines can overrun; archive observer timestamps independently validated Pareto insertions and excludes post-deadline arrivals from wall metrics. Report actual elapsed, late incumbents and overrun counts. First feasible time is observed archive insertion, not GUI latency. Report feature/inference components only for completed rank calls, ranking wall time includes interrupted calls. No artificial late-quality advantage.

## Outputs
JSON report with exact coordinates and audits, CSV, 40 SVG previews (one canonical seed at 2s per method/case, empty if no solution), timing/feasibility/HV and paired differences vs local, handcrafted, NSGA and CP. All retained outputs re-audited. Macro over five geometry groups, not independent 220 samples. Failure to return feasible is not infeasibility, no claimed global optimization or real-vessel evidence. Bounding-box gap is a proxy, corridor path is weighted grid distance. Development-only comparison, not final blind evidence. Judge result even if learned methods lose.

## Reproduce on Windows PowerShell
Install Git, Python 3.12 and GitHub CLI (gh), authenticate gh if needed. Clone repo or use git pull --ff-only. From repository:
```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu
.\.venv\Scripts\python.exe -m pip install -r requirements-gnn.txt -r requirements-real-data.txt
gh run download 47809450304 -n metric-v2-development -D data/processed/metric-v2
gh run download 47812204963 -n engineering-aware-development-features -D results/engineering-features
gh run download 47813711770 -n metric-engineering-trained-development -D results/metric-training
.\.venv\Scripts\python.exe -m ship_layout.metric_benchmark
```
Downloaded artifacts expire; keep exact verified local copies, not in public git. Windows timing is a separate environment, not identical to CI. Local clone optional for cloud work.

## Verified v0.25 baseline
CI 47815206116 succeeded: 102/102 tests, zero skips, 220/220 runs (160 wall, 60 branches), 283 independently audited retained layouts, 40 SVGs, 247-action prediction replay. Protocol 107783a7d71ff3ccecacb08f19c4bfbadcab9ad310fae67ca1de07f643992561. At 0.5 s HV pairwise .813829, NSGA-II .806372, combined .801006, handcrafted .792759, GNN .768445, local .764079, random .728133, CP-SAT .167398. At 2 s NSGA-II .824851, pairwise .816254, handcrafted .807137, combined .804469, local .781655, GNN .777553, random .759302, CP-SAT .668970. CP feasible 2/10 and 8/10, all others 10/10 at both budgets; CP two 0.5s overruns. At 150 attempts pairwise .816254, handcrafted .792928, GNN .769248, local .768032, random .733789, combined .673906 (8/10 feasible). First feasible median at 2s: NSGA .056784, local .061636, handcrafted .113178, pairwise .155166, combined .164663, GNN .222437, CP .958085 s (successful runs only). GNN median ranking fraction .189996 vs pairwise .077903. Pairwise improves search quality on this small development pilot, but slower first feasible; NSGA stronger at 2s, GNN not competitive. Not independent test, no real geometry, no statistical superiority claim.
