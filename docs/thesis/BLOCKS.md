# Block decomposition and a learned assignment prior on large decks (blocks-v1)

> **Status: done (2026-12-12).** The protocol below was committed (`d42bbe6`) before the pilot and main runs, and has not changed since. Results follow it. **Verdict:** decomposition does not beat the product default, so `robust` stays the default. The learned prior gave no measurable benefit; it made the search worse.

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

## Results

Each cell is 2 runs (seeds 11 and 29). The table gives feasible runs, the median time to the first audited design (a failure counts as 60 s) and the mean HV.

| Family | Deck | Fill | Rooms | `robust` | `blocks` | `blocks_prior` | `blocks_learned` |
|---|---|---|---|---|---|---|---|
| blocks | 40 m | 0.95 | 20 | 2/2 · 4.6 s · .653 | 2/2 · 4.7 s · .637 | 2/2 · 23.3 s · .616 | 2/2 · 23.1 s · .666 |
| blocks | 40 m | 1.00 | 23 | 2/2 · 5.5 s · .633 | 2/2 · 5.2 s · .645 | 2/2 · 22.5 s · .640 | 2/2 · 23.3 s · .627 |
| blocks | 60 m | 0.95 | 32 | 2/2 · 8.9 s · .590 | 2/2 · 26.6 s · .563 | 2/2 · 26.7 s · .563 | 2/2 · 27.0 s · .563 |
| blocks | 60 m | 1.00 | 33 | 2/2 · 7.9 s · .611 | 2/2 · 26.5 s · .626 | 2/2 · 26.9 s · .626 | 2/2 · 28.1 s · .580 |
| blocks | 80 m | 0.95 | 42 | 2/2 · 13.5 s · .555 | 1/2 · 47.3 s · .255 | 2/2 · 31.5 s · .510 | 1/2 · 45.0 s · .255 |
| blocks | 80 m | 1.00 | 45 | 2/2 · 12.1 s · .542 | 1/2 · 46.8 s · .259 | 2/2 · 29.4 s · .536 | 1/2 · 44.3 s · .259 |
| blocks | 96 m | 0.95 | 50 | 2/2 · 14.4 s · .530 | 0/2 | 0/2 | 0/2 |
| blocks | 96 m | 1.00 | 55 | 2/2 · 16.4 s · .530 | 1/2 · 33.8 s · .270 | 0/2 | 0/2 |
| bays | 90 m, 0.5 m grid | 0.90 | 45 | 2/2 · 17.2 s · .707 | **2/2 · 3.5 s · .704** | 0/2 | 0/2 |
| bays | 90 m, 0.5 m grid | 1.00 | 54 | 1/2 · 41.1 s · .355 | 0/2 | 0/2 | 0/2 |
| bays | 108 m, 0.5 m grid | 0.90 | 55 | 2/2 · 20.8 s · .649 | **2/2 · 9.5 s · .663** | 0/2 | 0/2 |
| bays | 108 m, 0.5 m grid | 1.00 | 59 | 0/2 | 0/2 | 0/2 | 0/2 |
| bays | 90 / 108 m, 0.25 m grid | 0.90, 1.00 | 47–58 | 0/8 | 0/8 | 0/8 | 0/8 |
| **Total** | | | | **21/32** | 15/32 | 12/32 | 10/32 |

**Decision rules applied.**

- **Decomposition: does not help.** `blocks` has fewer feasible runs than `robust` (15 against 21), and fewer in five cells. `robust` stays the product default, and `blocks` stays an experimental strategy.
- **Learned prior: does not help.** `blocks_learned` has fewer feasible runs than both `blocks` (10 against 15) and `blocks_prior` (10 against 12). Its root-level HV comparison against `blocks` is 2 wins and 5 losses, and against `blocks_prior` 1 win and 4 losses. It is reported as no measurable benefit, with harm. The prior stays a research artefact and is not shipped.

**What happened inside the runs.**

- The decomposition phase itself produced a design in **4 of 32** `blocks` runs, all in the two 0.90-fill bays cells on the 0.5 m grid. There, it reached the first design 2–5 times faster than `robust`, with the same HV.
- In every other successful `blocks`, `blocks_prior` and `blocks_learned` run, the design came from the monolithic packing fallback after the decomposition ran out of time. The fallback had less time than in `robust`, which explains the later first designs and the lost runs.
- With a guide, the decomposition phase never produced a design (0 of 64 runs). Each guided master round has a 2 s limit, and the guided master proposed contents that subproblems could not pack or could not decide in time.
- No run proved infeasibility, and 65 cuts were unproven (subproblem time-outs). Guide inference took at most 0.06 s, so it was not the cost.

**Pilot** (classical arms, does not count). On a 25-room `block_family` deck, all three arms were feasible. On a 41-room deck and a 35-room bays deck, `robust` was feasible in 9–11 s and `blocks` was not. The pilot showed the same direction as the main study.

## Findings

1. **Exact decomposition is not a free win.** It separates the problem exactly, but the master's relaxations (cells and corridor frontage) are weak when rooms do not fill their bays or can rotate. The master then proposes many unpackable block contents, and each costs subproblem proofs. CP-SAT's monolithic model, with its own propagation over all rooms, is stronger on these decks.
2. **Where the relaxation is tight, decomposition is fast.** On decks whose rooms fill their bay depth and which have slack (fill 0.90), it found designs 2–5 times faster. That is the only regime where it paid off.
3. **The learned prior had too little signal to steer the search.** Its validation cross-entropy was only 4% below a uniform choice. That was known before the run, because room-to-block labels from witnesses are ambiguous. As a master objective it moved the search towards worse assignments than the unguided master found. The classical domain prior did the same.
4. **Fresh instances mattered.** In development, on capacity-v1's salt-7 instances, the decomposition solved two 61-room programmes that `robust` could not. On the fresh salt 22–25 programmes of the same sizes, it did not. Results from development instances would have overstated it.
5. **0.25 m grids with free assignment remain unsolved at 47–58 rooms by every arm.** Declaring zones, as the capacity study showed, remains the reliable route on large fine-grid decks.

## What this means for the thesis

This is the third controlled test of a learned component inside the search: ranking moves, ordering construction, and now assigning rooms to blocks. All three ran under frozen protocols, and none beats the strongest classical control. In all three the reason is the same. Where the decision has an exact, cheap formulation, the exact solver does better than a model that predicts it. Where it has no cheap formulation, the training labels carry too little signal. A learned component that pays off needs a target with unambiguous, information-rich labels. One example is predicting whether a block's room set can be packed at all (feasible or infeasible): it is decided exactly by the solver, so labels are free and unambiguous. Another is designer preference learned from real arrangements, which needs real data.

## Reproduce

```bash
git checkout d42bbe6
python -m ship_layout.assignment_training --output model --per-family 300 --seed 0   # optional: re-train (compare sha256)
python -m ship_layout.blocks_study pilot --output pilot --workers 3
python -m ship_layout.blocks_study run --output main --models docs/thesis/results/blocks-v1/model --workers 3
```

Raw runs, protocol and summaries are in `results/blocks-v1/{pilot,main}`, and code hashes in `results/blocks-v1/CODE_HASHES.txt`. Timings depend on the machine and on parallel load.

