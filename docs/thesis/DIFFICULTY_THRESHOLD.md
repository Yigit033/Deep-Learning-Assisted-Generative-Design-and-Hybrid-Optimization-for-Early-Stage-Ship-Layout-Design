# Difficulty threshold: where learned guidance helps, and what beats it

Study `difficulty-threshold-v1`. Run on 2026-12-10, on one Windows workstation (28 logical cores). Raw data, protocols and code hashes are in [results/difficulty-threshold-v1](results/difficulty-threshold-v1/). The code is [`ship_layout/difficulty_study.py`](../../ship_layout/difficulty_study.py).

## Question

At what problem difficulty does learned guidance start to help constraint-based layout search? Does it still help once an exact solver is part of the portfolio?

## Design

**Instances.** One deck family: a central corridor with vertical branches, and rooms on both sides that must touch the corridor. Room widths are heterogeneous. Two difficulty axes:

- **fill**: total room width per bay as a fraction of bay length, in {0.70, 0.80, 0.90, 0.95, 1.00}. At 1.00 the rooms tile their bays exactly. Mean occupancy of usable area runs from 0.60 to 0.89.
- **mode**: `zoned` ties every room to its own bay, which makes it an assignment problem. `free` places no zone restriction, so the solver also decides which bay each room goes to. That is one-dimensional bin packing, which is NP-hard when tight.

Every instance carries a constructive witness layout. It is validated independently and never shown to the solver. Every instance is therefore feasible, and a failure is a search failure. Room IDs are shuffled so they do not encode the witness order.

**Protocol.**

1. **Pilot.** Classical methods only, on two separate geometry roots and one seed. Purpose: check that the declared range spans easy to hard. It did, and the levels were not changed afterwards.
2. **Main.** Four fresh roots (9–24 rooms), two seeds, eight-second search budget, with legacy and repair strategies, each classical and AI. 320 runs.
3. **Exact.** The same instances and seeds, with the `robust` strategy (exact CP-SAT packing first), classical and AI. 160 runs. This stage was added after the main run, once the main run had exposed that classical search fails on tight free instances.

AI methods use the frozen P0.7 network checkpoints (digests in `ship_layout/frozen_models.py`). There was no fitting and no tuning, and failures count as HV 0. Runs execute in parallel worker processes (12 for main, 3 for exact, since each CP-SAT run uses 8 threads), so search budgets are equal per run, but machine load is shared.

## Results

Each cell gives feasible rate / mean normalized hypervolume / restricted mean time to first feasible in seconds (failures count as the full 8 s). Each cell aggregates 4 roots × 2 seeds.

| mode | fill | occ. | legacy classic | legacy AI | repair classic | **robust classic** | robust AI |
|---|---|---|---|---|---|---|---|
| zoned | 0.70 | 0.60 | 1.00 / .650 / 1.56 | 0.88 / .545 / 2.44 | 1.00 / .672 / 1.46 | **1.00 / .689 / 0.65** | 1.00 / .673 / 0.62 |
| zoned | 0.80 | 0.70 | 1.00 / .652 / 1.76 | 0.88 / .541 / 2.53 | 1.00 / .670 / 1.52 | **1.00 / .692 / 0.68** | 1.00 / .676 / 0.69 |
| zoned | 0.90 | 0.79 | 0.88 / .588 / 2.20 | 0.75 / .492 / 2.59 | 0.88 / .617 / 2.12 | **1.00 / .697 / 0.73** | 1.00 / .673 / 0.72 |
| zoned | 0.95 | 0.83 | 0.88 / .595 / 1.76 | 1.00 / .687 / 1.39 | 0.88 / .620 / 1.73 | **1.00 / .720 / 0.56** | 1.00 / .720 / 0.52 |
| zoned | 1.00 | 0.89 | 0.75 / .468 / 2.76 | 1.00 / .692 / 2.38 | 0.62 / .436 / 3.52 | **1.00 / .720 / 0.42** | 1.00 / .720 / 0.43 |
| free | 0.70 | 0.60 | 1.00 / .600 / 1.77 | 0.75 / .450 / 2.45 | 0.88 / .591 / 1.93 | 0.75 / .513 / 2.92 | 0.75 / .510 / 2.88 |
| free | 0.80 | 0.70 | 0.75 / .485 / 2.47 | 0.75 / .472 / 2.47 | 0.75 / .526 / 2.44 | 0.75 / .527 / 2.97 | 0.75 / .498 / 2.96 |
| free | 0.90 | 0.79 | 0.25 / .153 / 6.20 | 0.75 / .438 / 5.03 | 0.25 / .158 / 6.19 | **0.88 / .575 / 3.07** | 0.88 / .548 / 3.21 |
| free | 0.95 | 0.83 | 0.00 / .000 / 8.00 | 0.25 / .135 / 7.30 | 0.00 / .000 / 8.00 | **1.00 / .663 / 2.37** | 0.88 / .557 / 3.00 |
| free | 1.00 | 0.89 | 0.00 / .000 / 8.00 | 0.00 / .000 / 8.00 | 0.00 / .000 / 8.00 | **0.75 / .497 / 3.53** | 0.75 / .491 / 3.45 |

Paired AI minus classical HV per difficulty level (root-level means; wins/losses over 4 roots):

| mode | fill | legacy: AI − classic | robust: AI − classic |
|---|---|---|---|
| zoned | 0.70 | −.105 (0/4) | −.016 (1/3) |
| zoned | 0.80 | −.110 (0/4) | −.016 (0/4) |
| zoned | 0.90 | −.095 (1/3) | −.025 (0/4) |
| zoned | 0.95 | +.092 (2/2) | +.000 (2/2) |
| zoned | 1.00 | **+.224 (4/0)** | +.000 (2/2) |
| free | 0.70 | −.150 (0/4) | −.003 (1/2) |
| free | 0.80 | −.013 (0/2) | −.029 (0/3) |
| free | 0.90 | **+.285 (3/0)** | −.027 (1/3) |
| free | 0.95 | +.135 (1/0) | −.106 (1/3) |
| free | 1.00 | 0 (no feasible run) | −.006 (1/2) |

## Findings

1. **A difficulty threshold exists for learned guidance inside randomised construction.** Below roughly 0.8 occupancy, learned candidate ordering costs 0.10–0.15 HV against the same portfolio without it and loses on every root. Above it, it gains up to +0.29 HV and raises feasibility from 25% to 75% (free, fill 0.90), or from 75% to 100% (zoned, fill 1.00). The guidance helps exactly where random construction starts to fail, and hurts where it does not.
2. **An exact solver removes the gap the learned guidance was filling.** CP-SAT packing over room rectangles makes zoned instances trivial at every fill: 100% feasible, first layout in about 0.5 s, and the best HV of all methods. It solves free instances up to full packing that every randomised method fails on.
3. **On top of exact packing, the frozen learned guidance adds nothing measurable.** Deltas range from −0.106 to +0.000, with no level showing a consistent win. The frozen models were trained to rank construction moves, a role the exact solver now covers.
4. **Remaining failures are budget-bound, not search-bound.** All robust failures occur on the largest free root (42 × 14 m, 17–24 rooms), where the exact phase needs about 4 s. With a 15 s budget, all six such instances (fill 0.7, 0.8 and 1.0, two seeds each) are solved, with the first layout after 3.9–4.1 s. The product default budget is 10 s, which gives the exact phase a 5 s window.

## Consequences

- **Product.** `robust` is the default strategy. Learned guidance stays opt-in and labelled experimental.
- **Thesis.** The deep-learning contribution needs to move from *construction ordering*, which the exact solver now dominates, to what exact search cannot do cheaply:
  - Pareto quality inside repair on large decks.
  - Learned difficulty prediction, to choose between strategies and budgets.
  - Warm-starting CP-SAT with learned solution hints.

  Each needs its own frozen protocol, with the robust strategy as the control.

## Limitations

- **One instance family.** Corridor-adjacent rooms in bays, synthetic. Other topologies (multi-row bays, irregular hulls) may move the threshold.
- **Small sample.** 4 roots × 2 seeds per cell. Results are descriptive, without population inference.
- **Shared machine load.** Parallel workers shared one machine. Timings are comparable within a stage, less so across stages: the main stage used 12 workers, the exact stage 3.
- **Frozen checkpoints only.** Checkpoints were trained on development network cases (8–24 rooms). No retraining for hard instances was attempted.
