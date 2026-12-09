# Baseline Verification Record
> 2026-12-07 · v0.2.0 · Observed CI results

Tested commit: [0c401458](https://github.com/Yigit033/Deep-Learning-Assisted-Generative-Design-and-Hybrid-Optimization-for-Early-Stage-Ship-Layout-Design/commit/0c401458aefeb227e842abf6c7493d33d217d8b0). Evidence: [Actions run 47761519555](https://github.com/Yigit033/Deep-Learning-Assisted-Generative-Design-and-Hybrid-Optimization-for-Early-Stage-Ship-Layout-Design/actions/runs/47761519555).

| Metric | Python 3.10 | Python 3.12 |
|---|---:|---:|
| Unit test methods passed | 8/8 | 8/8 |
| Candidate attempts | 25000 | 25000 |
| Valid completed assignments | 7570 | 7570 |
| Invalid completed assignments | 0 | 0 |
| Nondominated objective vectors | 2 | 2 |
| Elapsed search (s) | 0.7793 | 0.6956 |
| Time to first feasible (s) | 0.0038 | 0.0031 |
| Status | BUDGET_EXHAUSTED | BUDGET_EXHAUSTED |

Both CLI smoke and JSON verification steps passed. Tiny-case enumeration cross-check found 30 valid assignments and two nondominated objective vectors. Individual CI observations, not statistical comparisons. Budget exhaustion does not prove global optimality; synthetic example is not an approved ship design.
