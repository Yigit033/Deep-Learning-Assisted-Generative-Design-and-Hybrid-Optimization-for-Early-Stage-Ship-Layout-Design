# P2.2 — Classical Optimization Comparators
> v0.3 · Research prototype · civilian single-deck benchmark

## Design

The v0.2 exhaustive/budgeted reference remains unchanged. Two comparators share its candidate domains and independent evaluator. No learning or regulatory claim.

| Method | Formulation | Termination |
|---|---|---|
| R0 | Finite-grid depth-first search | Complete enumeration or candidate-attempt limit |
| B1 | OR-Tools CP-SAT: candidate indices, interval no-overlap, adjacency tables, corridor path costs, bounding rectangle area | Discrete Pareto certificate or time limit |
| B2 | pymoo NSGA-II: random keys, fixed minimum-domain-first greedy decoder, constrained fitness | Fixed generations; no certificate |

CP-SAT minimizes (deck cell count + 1) × access + gap, then adds a strict upper bound on gap after each proven optimum. This lexicographic epsilon-cut sequence enumerates the discrete objective front when all solves complete. Feasible but unproven incumbents are independently validated and retained. The total time allowance includes model building; construction and solver shutdown can overrun the nominal allowance. The archive is one representative per objective vector.

NSGA-II decodes preferences into valid partial placements; a dead-end is penalized, not labeled infeasible. Decoder bias and repeat evaluations are counted; greedy decoding may exclude feasible solutions. Both algorithms call the same exact integer evaluator. Any mismatch fails loudly.

## Reproduce

Python 3.10 or 3.12:
```bash
python -m pip install -r requirements-optimization.txt
python -m unittest discover -s tests -v
python -m ship_layout.benchmark examples/civilian_deck.json --nodes 25000 --seconds 10 --population 32 --generations 20 --seed 1 --output comparison.json
```

References: [CP-SAT](https://developers.google.com/optimization/cp/cp_solver), [pymoo NSGA-II](https://pymoo.org/algorithms/moo/nsga2.html), [NSGA-II paper](https://doi.org/10.1109/4235.996017). Direct versions pinned; transitive lock and reproducible machine configuration outstanding.

## Acceptance criteria

- CP-SAT exact tiny-front equality to R0 for ordinary, required/forbidden adjacency, zero relation weights, variable sizes and infeasible instances.
- NSGA-II deterministic seeded repeat and independent validation of every retained layout.
- Explicit failed-decode and timeout semantics.
- Three-solver smoke comparison with machine-readable output and CI artifacts.

The smoke comparison uses **different budget units** and is not evidence that one method is faster. Next stage: matched wall-time and controlled evaluation protocols, family-level seeds, dataset manifests, and held-out benchmarks. Runtime is measured within each solver call, excluding import time; include environment and setup in controlled future benchmarks. No superiority claim until paired experiments.

## Known limitations

Rectangular grid, fixed corridor, reduced civilian scope. CP tables may grow quadratically; reference enumeration is exponential. Decoder is greedy and not guaranteed to reach every arrangement. No real CAD or statutory validation. Data generation and deep learning remain future work.
