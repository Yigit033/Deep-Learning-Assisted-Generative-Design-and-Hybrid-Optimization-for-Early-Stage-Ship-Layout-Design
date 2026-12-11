# Block decomposition and a learned assignment prior on large decks (blocks-v1)

> **Status: protocol frozen, main study not yet run.** This file was committed before the main run. Results are added below the protocol without changing it.

## Questions

The [capacity study](CAPACITY.md) found that the default search fails on large decks when it must decide which bay each room goes to. This study asks two questions:

1. **Decomposition.** Does an exact decomposition of the deck into blocks find designs where the monolithic exact phase does not?
2. **Learning.** Does a learned prior over room-to-block assignments improve the decomposition, compared with no guidance and with a classical prior?

## Method under test

`ship_layout/decompose.py` splits the deck into blocks: the 4-connected components of the cells a room may occupy, separated by corridors and fixed spaces. A room's rectangle lies in one block, and rooms in different blocks can neither overlap nor touch. Every validator rule is therefore about one room or about two rooms in the same block, so given an assignment of rooms to blocks the problem separates exactly. The decomposition is a logic-based Benders scheme:

- **Master (CP-SAT).** Assigns each room to a block that holds one of its admissible rectangles. Required pairs share a block. Each block is bounded by two valid relaxations: cells, and corridor frontage.
- **Subproblems (CP-SAT).** Each block's rooms are packed separately. A block content proven infeasible is shrunk to a smaller proven-infeasible subset of rooms, and that subset becomes a cut in the master.
- **Proof of infeasibility.** If every cut is proven, an infeasible master proves the programme infeasible on that grid.

The strategy `blocks` runs this phase with 30% of the budget, then monolithic packing (20%) only if the decomposition found nothing and proved nothing, then the usual improvement phases.

A **guide** scores (room, block) pairs. The master then takes the best-scoring assignment it finds within 2 s. A guide changes only which assignments are tried first: feasibility, cuts and the audit are unchanged.

- **Classical domain prior:** `-log` of the share of the room's admissible rectangles that lie in the block.
- **Learned prior:** a bipartite graph neural network over rooms and blocks (`ship_layout/assignment_model.py`). Rooms and blocks exchange messages along candidate edges for three rounds, so a room's score sees which other rooms compete for the same block. Its features are scale-free ratios: areas, frontage, option counts and demand per block. The score is `-log p` of a per-room softmax over candidate blocks.
  - **Training** (`ship_layout/assignment_training.py`) uses 600 witness-feasible decks from two generators on random roots, with salts 100,000 and above, disjoint from every evaluation instance. The target is the block of each room in the constructive witness, under cross-entropy. 20% of the instances are held out for validation and early stopping. Training finished before this protocol was frozen. The checkpoint hash is pinned below and verified at load.

## Arms

| Arm | Strategy | Guide |
|---|---|---|
| `robust` (control) | product default | — |
| `blocks` | decomposition first | none |
| `blocks_prior` | decomposition first | classical domain prior |
| `blocks_learned` | decomposition first | frozen learned prior |

## Instances

All instances are witness-feasible: a valid layout is built with each instance and never shown to a solver.

- **`blocks`:** `block_family` decks with an off-centre corridor (side depths 4.5–7 m), 2–5 branch corridors, heterogeneous room depths that need not fill the bay, and rotation. Roots are 40, 60, 80 and 96 m long; fills 0.95 and 1.00 of each bay's frontage give 20–55 rooms. Salts are 2–5.
- **`bays`:** the capacity study's two largest roots, 90 × 16 m and 108 × 16 m, in free mode on 0.5 m and 0.25 m grids (up to 27,648 cells). Fills 0.90 and 1.00 give 45–59 rooms. Salts are 22–25, fresh programmes: the decomposition was developed on capacity-v1's failed instances (salt 7), which are not reused.
- **Pilot** (separate roots and salts, classical arms only, one seed). Two `block_family` roots, 44 and 72 m, at fill 1.00, and one `bays` root, 60 × 14 m at 0.5 m, fill 1.00. It checks the pipeline. The pilot results are reported but do not count.

## Runs and measures

- **Runs.** Seeds 11 and 29, 60 s search budget, one fresh process per run, three in parallel on one machine: 16 blocks cells × 4 arms × 2 seeds plus 16 bays cells × 4 arms × 2 seeds = 128 runs.
- **Primary measures.** Feasible runs (at least one audited design) and normalised hypervolume. A failure counts as HV 0.
- **Secondary measures.** Time to the first audited design (a failure counts as the full budget), and the master and subproblem counts.

## Decision rules (fixed before the run)

- **Decomposition helps** if `blocks` has more feasible runs than `robust` in total and no fewer in any (family, fill) cell. Otherwise `robust` stays the product default. If it helps, `blocks` becomes the product default only if, in addition, its mean HV is not lower than `robust`'s by more than 0.01 in any cell where both are feasible in every run.
- **The learned prior helps** if `blocks_learned` has at least as many feasible runs as both `blocks` and `blocks_prior`, and more root-level HV wins than losses against each of them. Otherwise the result is reported as no measurable benefit (or harm), and the learned prior stays a research artefact.
- No tuning or retraining after the main run. Failed runs are kept.

## Development facts disclosed before the run

- On capacity-v1's four failed free instances (53–61 rooms, salt 7), unguided decomposition found designs on the two 61-room instances, in 16 s and 38 s, and not on the 53-room (0.5 m) and 48-room (0.25 m) instances.
- On the same four instances, the classical domain prior found none. The guided-master time limit (2 s) and the per-round shrinking limit (3 s) were added after that observation.
- On small, tight infeasible decks, set cuts are weak. On a 4-block deck the decomposition needed 613 cuts and 35 s to prove infeasibility, where monolithic CP-SAT needed 0.9 s; on a 6-block deck, 2.0 s against 0.8 s.

## Checkpoint (frozen)

- **Model.** `results/blocks-v1/model/assignment_model.pt`, SHA-256 `afca8dc119260693d97e170cd14fc64d4cac462b0ec8002b959b973b19d5543f`, with features `assignment-features-v1`, hidden size 64 and 3 rounds.
- **Dataset.** 575 instances (25 of the 600 draws were outside 8–64 rooms), SHA-256 `cccb507f39b7adabe760261af18a6952b786b7032e553ea8b245d22194dc46b2`, regenerable with `python -m ship_layout.assignment_training --per-family 300 --seed 0`. The dataset itself, 20 MB, is not committed.
- **Training.** 460 training and 115 validation instances, early stopping at epoch 30 of 34.
- **Validation quality, known before the run.** Validation cross-entropy is **1.990**, against 2.082 for a uniform choice among each room's candidate blocks and 2.066 for the classical domain prior. Top-1 agreement with the witness block is 21%. The witness block is one feasible choice among several (rooms of equal size are interchangeable between bays), so the target is inherently ambiguous. The learned prior is only about 4% better than uniform in this sense. That is a weak signal, and the study tests whether it matters for search.
