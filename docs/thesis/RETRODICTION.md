# Retrodiction on a real vessel: R/V Gunnerus, 1-DECK forward block

Study `retrodiction-v1`, run on 2026-12-10 on one Windows workstation (Python 3.12.6, 28 logical cores). Runs were sequential. Raw data: [results/retrodiction-v1](results/retrodiction-v1/). Code: [`ship_layout/retrodiction.py`](../../ship_layout/retrodiction.py) (study) and [`ship_layout/takeoff.py`](../../ship_layout/takeoff.py) (product takeoff). Code identity: [CODE_HASHES.txt](results/retrodiction-v1/CODE_HASHES.txt).

## Question

Take one deck of a real ship, read from its published general arrangement:

1. Can the product's takeoff turn the drawing into a solver project, with little manual reading and measurable error?
2. Does the engine find layouts for the as-built room program inside the as-built envelope and circulation, and how fast?
3. How do those layouts relate to the arrangement the designers actually built?

This is a retrodiction, not a validation. The built arrangement is one good answer, not the only one. The engine optimises corridor access and compactness, not similarity to it, so a low overlap is not a failure. A high overlap shows that the engine's search space and objectives contain the designers' solution.

## Source

R/V Gunnerus (NTNU), general arrangement drawing `polarkonsult/GA Gunnerus Rev1.dxf` in [shiplab/gunnerus](https://github.com/shiplab/gunnerus) at revision `16dec166`, licensed CC BY-NC 4.0. The study fetches the file at run time and refuses any bytes whose SHA-256 is not `c443cb5f…bd5`. The drawing is not stored in this repository, and neither are figures or room outlines derived from it. The committed `summary.json` has the traced outlines (`as_built_m`) removed; the command below regenerates them.

## Reading the drawing

- **Units.** INSUNITS is unset. Coordinates are in millimetres, which the printed room areas confirm: over the four rooms that print their own area, traced/printed has a median of 1.012.
- **Layers.** Walls are on S0CO1–S0CO3. The hull is on S0PH1 and S0CO5, and furniture has its own layer. Door leaves and swings are small block inserts, which detection ignores.
- **Which deck.** Most of Gunnerus is reached through stairs and multi-use lobbies rather than corridors. The deck below 1-DECK opens from a lobby, and A-DECK is an open deckhouse. The forward block of 1-DECK is the part whose arrangement fits the engine's model of rooms opening onto a circulation network. Stair feet and landings that rooms open onto are traced as circulation. Stair flights, the hatch, a locker and the lift are traced as fixed spaces.
- **Rooms by detection, not by hand.** Each room is the outline `propose_room` detects from the room's own name or area label in the drawing; the label handles are fixed in the code. Only the circulation (4 rectangles), the fixed spaces (5 rectangles) and the access points (3) were read off the linework by hand.

| Room | Detected (m²) | Printed (m²) | Difference | Weakest wall support |
|---|---|---|---|---|
| Dry lab | 10.56 | 12.0 | −12.0% | 0.67 |
| Data room | 13.59 | 11.7 | +16.2% | 0.89 |
| Master cabin | 10.48 | 10.5 | −0.2% | 0.22 |
| Master WC (merged into the cabin) | 2.04 | 2.0 | +2.2% | 1.00 |
| 1-person cabin | 8.69 | 8.5 | +2.2% | 0.11 |

Three rooms agree with their printed areas within 2.2%. The dry lab and data room disagree in opposite directions, but their sum (24.15 m²) is within 1.9% of the printed sum (23.7 m²). The partition between them is drawn somewhere other than where the printed areas place it: the area texts are stale relative to the linework in this revision. The takeoff cannot tell which is right, so it reports the disagreement and does not hide it. Low support on the cabins is expected: their outer side follows the curved hull, where parallel rays disagree, and the detected outline follows the curve.

**Takeoff report** (grid 0.25 m, 40 × 41 = 1,640 cells). Traced rooms cover 45.36 m², and the envelope is 45.73 m², of which 0.36 m² are absorbed wall strips. Whole grid cells cover 41.5 m², so 4.23 m² (9.2% of the envelope) is lost to cells cut by the hull curve. 33 of 51 traced vertices lie within 5 mm of a source vertex. A 0.125 m grid would keep more of the curve but needs 6,240 cells, above the solver's 6,000.

## Protocol

- **Area tolerance.** Each room's program minimum is its traced area × (1 − tolerance), with tolerance in {0, 0.10, 0.20, 0.25, 0.30, 0.35, 0.40}. Rectangles on a grid cannot use curved hull space, so the study sweeps how much area they may give up.
- **Runs.** Search budgets of 10 and 30 s and seeds 11, 29 and 47, with the product's `robust` strategy and no learned guidance.
- **Settings.**
  - Wall gap 0.3 m.
  - Minimum side 1.5 m.
  - Minimum door contact 0.6 m.
  - Corridor clear width 0.7 m (the main corridor is 0.90 m clear).
  - Area slack 0.3.
  - Maximum aspect ratio 3.
- **Metrics per design.** The 4 program rooms are compared with their as-built outlines in the same frame:
  - mean intersection-over-union (IoU);
  - mean centroid shift;
  - how many of the 2 as-built adjacencies are kept.

## Results

Each tolerance has 6 runs (2 budgets × 3 seeds). Hypervolume is normalised within each project, so it is not comparable across tolerances.

| Tolerance | Program fill | Runs with designs | Designs | First feasible, median (max) | Best IoU | Median of per-run best IoU | Runs keeping both adjacencies |
|---|---|---|---|---|---|---|---|
| 0 | — | not representable: rooms 45.4 m² > 41.5 m² of whole cells | | | | | |
| 0.10 | 0.98 | 0/6, all proven infeasible | 0 | — | — | — | — |
| 0.20 | 0.87 | 0/6, all proven infeasible | 0 | — | — | — | — |
| 0.25 | 0.82 | 6/6 | 17 | 2.41 s (2.53) | **0.745** | **0.745** | 5/6 |
| 0.30 | 0.77 | 6/6 | 18 | 2.61 s (2.68) | 0.706 | 0.698 | 4/6 |
| 0.35 | 0.71 | 6/6 | 16 | 2.80 s (3.10) | 0.650 | 0.649 | 4/6 |
| 0.40 | 0.66 | 6/6 | 33 | 2.76 s (2.92) | 0.627 | 0.340 | 3/6 |

"Proven infeasible" means CP-SAT proved the packing phase's model infeasible in every run. That model places each room's admissible rectangles, each with at least one admissible door, without overlap. It is a relaxation of the full problem, so these projects have no layout at all: the result is a proof, not a timeout.

**Closest design.** Tolerance 0.25, 10 s, seed 47 (`design-002`). The same design was also found in three of the 30 s runs.
- IoU per room: dry lab 0.78, data room 0.77, master cabin 0.75, 1-person cabin 0.68.
- Mean centroid shift 0.27 m.
- Both as-built adjacencies kept: dry lab–data room and master cabin–1-person cabin.

## Findings

1. **The takeoff works on a real drawing.** Five rooms were detected from their labels with no outline drawn by hand. Three agree with the printed areas within 2.2%. The other two expose stale area texts in the drawing itself, which is a useful by-product for a designer.
2. **Room shape, not search, limits this deck.** 9.2% of the envelope is lost to grid cells cut by the hull. Rectangles keeping 80% or more of each traced area (tolerance 0.20 or less) are proven impossible. The deck needs rooms that follow the hull. This is a concrete requirement on the engine: hull-clipped or polygonal rooms.
3. **Once representable, it is fast.** Every one of the 24 runs at tolerance 0.25 or more found designs. Time to the first feasible design was 2.4–3.1 s, model building included.
4. **At the tightest feasible program, the engine re-finds the built arrangement.** At tolerance 0.25, the per-run best design reaches IoU 0.73–0.745 in 5 of 6 runs, with the as-built room order and both as-built adjacencies. Four of those runs found the identical design. As the program shrinks, the search has more freedom and drifts away from the built arrangement. The median per-run best IoU falls to 0.34 at tolerance 0.40, while the number of designs doubles. Similarity to the as-built is not an objective, and when space is tight, the designers' arrangement is among the few that exist.
5. **The real deck found an engine bug that synthetic benchmarks had not.** The exact packing phase judged a room rectangle by its first door. Gunnerus's corridor is broken up by stair feet and an alcove, so different doors of one rectangle face different corridor runs. The bug is fixed, and a regression test pins it; see the [changelog](../../CHANGELOG.md). The packing domains of all 60 difficulty-threshold instances were checked and are unchanged.

## Integrity notes

The study was run three times on 2026-12-10, and only the third run is reported:

- **Run 1** used the packing phase before the fix. Its "infeasible" verdicts are not proofs, because rectangles could be dropped.
- **Run 2** stopped on the audit disagreement that exposed the bug.
- **Run 3** used the fixed code identified in CODE_HASHES.txt.

The deck, the settings and the metrics were fixed before run 1 and did not change. Before run 2, the per-phase status and per-room IoU were added to the output. The drawing reading (label handles, circulation and fixed rectangles) was settled in exploratory probes before the study; those probes are not part of the results.

## Limitations

- One deck block with four program rooms. This is a single real case, not a benchmark.
- Circulation, fixed spaces and access points were read by hand. Another reader could trace them differently.
- IoU compares rectangles with curved outlines, so it cannot reach 1 for the hull rooms. The 0.68–0.78 range per room includes that representational gap.
- The as-built arrangement reflects requirements the model does not have: equipment, structure, fire, escape and owner preferences.
- Timing comes from one workstation. CP-SAT uses parallel workers, so runs with the same seed may differ.
- The printed areas of two rooms are inconsistent with the linework, so they cannot serve as ground truth for those rooms.

## Reproduce

```bat
python -m ship_layout.retrodiction --cache <directory outside the repository> --out <output directory> --figure <local.png>
```

It downloads the pinned drawing once (about 11 minutes in total, mostly search). `--quick` runs one 10 s smoke test. The figure, as-built next to the closest generated layout, stays local because of the drawing's license.
