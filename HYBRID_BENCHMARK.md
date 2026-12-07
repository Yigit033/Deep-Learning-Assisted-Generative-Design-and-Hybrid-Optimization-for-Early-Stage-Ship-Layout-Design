# P5.2 — Hybrid performance benchmark
> v0.11 · Prespecified development pilot; not a final thesis experiment

## Verified P5.1
[Integration CI](https://github.com/Yigit033/Deep-Learning-Assisted-Generative-Design-and-Hybrid-Optimization-for-Early-Stage-Ship-Layout-Design/actions/runs/47776967353): 42 tests and 15 integration runs passed. Every policy matched the two small exact controls. The single bounded development case showed substantial ranking overhead: local 0.010 s, ML 0.050 s, GNN 0.089 s at 300 attempted branches (one observation, not a statistical comparison).

## Experimental protocol
Six frozen validation families, canonical variant v00 per family, across easy/mid/hard profiles. Two independent width/template groups only. Selection uses metadata rather than labels or model scores. No test or OOD file is opened. Reuse exact P4.1 and P4.2 model artifacts; GNN seed 7 is the prespecified checkpoint. Randomize method and block order with stable seeds. Same hardware, one process, single-thread native numerical settings and CP-SAT. Record versions, model/report hashes, case hashes and source commit.

- Wall mode: random/local/handcrafted/ML/GNN plus CP-SAT and NSGA-II, nominal 0.2 and 0.6 seconds, two seeds, 168 runs.
- Branch mode: same five controller policies, 100 branch attempts, two seeds, 60 runs. No time cap; never compare branch count to CP-SAT nodes or evolutionary evaluations.
- All 228 runs use the independent objective/constraint evaluator. No fallback allowed in comparisons. All scenarios are constructed feasible; empty archive with timeout is not infeasibility.
- Model loading/import startup is excluded from warm resident solve time and model load recorded separately. Setup, feature extraction, inference, validation and search included in solver elapsed time. Outer re-audit and serialization separately measured (outer_elapsed excludes final file serialization). Training cost not yet amortized.
- Deadlines cooperative, not strict process kills. Report actual elapsed and overrun. Flag >max(10ms,5% budget) and report a paired sensitivity subset where both methods meet tolerance. Endpoint HV can include work after nominal budget; this is not hard-deadline evidence. Feature/inference subtimers may omit interrupted calls; total ranking time includes them. Local/random ranking overhead is included in elapsed but not the ranking subcounter.
- Budget endpoints are independent restarts, not a continuous convergence trace. No tuning based on test/OOD.

## Metrics
Normalized hypervolume (zero for empty archive), feasible return, time to first validated solution, proof status, representative diversity, per-profile performance, actual elapsed and ranking fraction. Report mean paired HV differences and win/tie/loss versus the local heuristic; equal template macro aggregation. Report restricted waiting time min(first-feasible, budget), with no solution charged full budget, and success within budget. Successful-only median also reported, explicitly descriptive. With only two width groups and two seeds, no significance tests or scientific superiority claims. Clean-pair sensitivity is selection-biased and diagnostic only.

## Reproduction
Install CPU graph stack per GNN_PILOT.md; download the three original artifacts as in workflow. Run:
```bash
python -m unittest discover -s tests -v
python -m ship_layout.hybrid_benchmark
```
JSON stores complete layouts, protocol and telemetry; CSV supports analysis. CI checks run counts, pairing, hashes and validity. Raw outputs remain outside Git.

## Next decision
Review end-to-end performance and ranking share before P5.3. If branch-mode improves but wall-mode does not, prioritize feature reuse and scoring efficiency; if both fail, revisit teacher and model objective rather than increasing complexity. If a simple model wins, retain it as the practical baseline. Realistic geometry and fresh blinded test data remain separate requirements. A final benchmark must include more independently grouped cases, stronger budgets, training amortization and strict timing controls.
