# Deep Learning-Assisted Generative Design and Hybrid Optimization for Early-Stage Ship Layout Design

Civilian early-stage internal arrangement research. Current scope is a reduced single-deck benchmark, not a complete naval-architecture or certification tool.

## Current milestone — v0.4

Reference exhaustive/budgeted search, independent constraint validator, CP-SAT discrete Pareto search, and NSGA-II greedy-decoder comparator. Paired time-budgeted pilot framework with fixed-reference hypervolume and auditable artifacts. No AI model yet.

## Research documents

- [Literature review](LITERATURE_REVIEW.md) · [Evidence](RESEARCH_EVIDENCE.md)
- [Existing solutions](EXISTING_SOLUTIONS.md) · [Dataset research](DATASET_RESEARCH.md)
- [Problem formulation](PROBLEM_FORMULATION.md) · [Research gap](RESEARCH_GAP.md)
- [Executable prototype](PROTOTYPE_SPEC.md) · [Reference results](BASELINE_RESULTS.md)
- [Advanced optimization](ADVANCED_OPTIMIZATION.md) · [Scientific benchmark](SCIENTIFIC_BENCHMARK.md)

## Quick start

Python 3.10 or 3.12, from repository root:

```bash
python -m unittest discover -s tests -v
python -m ship_layout examples/civilian_deck.json --budget 25000 --output result.json
```

Optional advanced solvers (install in a virtual environment):
```bash
python -m pip install -r requirements-optimization.txt
python -m unittest discover -s tests -v
python -m ship_layout.benchmark examples/civilian_deck.json --output comparison.json
```

On Windows use `py` if needed. Advanced tests skip without optional dependencies; separate CI installs them. Comparison output records method-specific budgets, status, independently validated archives and software versions. It is a smoke comparison, not a fair ranking.

Run the paired pilot (optional solvers installed):
```bash
python -m ship_layout.scientific --seconds 0.5 --seeds 1 2 --output results/pilot
```
Results are pilot-only, with cooperative deadlines and actual overruns logged.

## Roadmap

- P0: focused literature and problem definition drafted; full systematic review and supervisor approval outstanding.
- P1/P2.1: finite-grid model, validator and reference search.
- P2.2: CP-SAT and NSGA-II integration; both Python 3.10/3.12 CI jobs passed.
- P2.3: paired pilot framework; inspect Scientific pilot workflow for verification.
- Next: grouped dataset generation and held-out benchmark design.
- Later: graph learning, matched experiments and optional CAD.

No AI performance, engineering compliance or industrial readiness claim. Do not commit proprietary drawings, credentials or unlicensed data. Repository currently public.
