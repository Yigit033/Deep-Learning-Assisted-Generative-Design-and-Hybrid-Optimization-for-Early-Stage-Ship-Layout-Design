# P2.3 — Scientific Benchmark Framework
> v0.4 · Pilot protocol, not final thesis experiment

## Design and controls

Five deterministic civilian grid cases (tiny, straight, bent, mixed shapes/adjacency, deliberately infeasible), grouped by family. They are pilot/tuning cases, never final held-out test data. Each case has a canonical SHA-256. Same instance and seed per solver; randomized method order within each pair; single-thread CP-SAT and CI numerical thread limits. Two seeds and 0.5 s per run in CI = 30 pilot runs. Larger runs are configurable.

The common nominal wall-time budget includes domain generation, solver construction, search, validation and archive maintenance inside each solver. Imports are warmed before experiments; output serialization and independent archive re-audit are measured separately in outer time. Deadlines are cooperative, not hard process kills: a domain iteration, native solver shutdown, validation or evolutionary batch can overrun. Every actual elapsed time and overrun is recorded. Reference candidate cap and NSGA-II generation cap are intentionally high secondary limits; CP-SAT uses a remaining-time budget. Distinct work units are never equated. CP-SAT callback validates and records intermediate incumbents, allowing time-to-first-validated comparison; other methods record the first independently checked layout. Proof status is separate from feasibility. Empty archive on timeout is not infeasibility.

## Metrics

- Feasible return rate including known infeasible controls (also stratify by case; pooled rate is descriptive).
- Normalized exact two-objective hypervolume, using a fixed analytical scenario-specific reference (one above upper bounds). Zero for empty archive. No test-derived normalization.
- Archive size, best raw objective values, and mean pairwise room-placement disagreement among retained representatives. This is not full layout diversity, since only one layout per objective vector is retained.
- Actual elapsed time, first validated feasible time, overruns, solver-specific counts and proof status.
- First feasible time is nullable; successful-only medians are explicitly labeled, not survival analysis. No statistical hypothesis test with two seeds.

## Run

```bash
python -m pip install -r requirements-optimization.txt
python -m unittest discover -s tests -v
python -m ship_layout.scientific --seconds 0.5 --seeds 1 2 --output results/pilot
```

Set OMP_NUM_THREADS, OPENBLAS_NUM_THREADS, MKL_NUM_THREADS to 1 before running for comparison with CI. JSON includes scenario snapshots, protocol hash, environment, per-run archives and summary; CSV contains flat metrics. GitHub Actions uploads both outputs. No raw experiment outputs are committed to source. Direct package versions pinned; full transitive lock, hardware pinning and commit manifest for final experiments remain open.

## Acceptance and next gate

Validate exact hypervolume on hand-computed rectangles, input hashes, deadlines, CP-SAT first-solution observation, paired run completeness and known infeasible fixture. Prior exact-front tests remain mandatory. Use pilot to decide budgets, generator diversity and difficulty; no claim of general superiority. P3 creates separate grouped synthetic training/validation/held-out families, with rights-cleared real data still outstanding. Final benchmark requires more scenarios, at least 10 seeds when affordable, predeclared margins, paired family-level uncertainty and censoring-aware analysis. Supervisor scope approval remains pending.
