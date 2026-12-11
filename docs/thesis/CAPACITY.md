# Engine capacity on large decks (capacity-v1)

**Question.** Up to what deck size does the product's default search (`robust`, no learned guidance) return audited designs, and how fast? Until v0.46 the engine refused more than 32 rooms or 6,000 grid cells. Those limits were safety ceilings, not measured capacity. A real accommodation deck can have 40–80 spaces and, on the 0.25 m grid the deck takeoff uses, 15,000–25,000 cells.

**Answer.**

- **Assigned rooms:** when each room's bay is declared (zoned), 60 rooms on 27,648 cells give a first design within 20 s, in every run.
- **Unassigned rooms:** when the solver must also decide which bay each room goes to (free), it is reliable up to about 35 rooms. Above 48 rooms it fails on tight programmes, and on the 0.25 m grid it fails in every run.

The engine's limits are now set from these measurements: 64 rooms and 28,000 cells (`model.MAX_ROOMS`, `model.MAX_CELLS`). The free-mode failures are the target of the next study, block decomposition.

## Protocol

- **Code.** `ship_layout/capacity_study.py` at commit `f8c175b`. File hashes are in `results/capacity-v1/CODE_HASHES.txt`.
- **Instances.** Four deck roots from the difficulty-threshold family, with the same generator and salt 7:
  - 30 × 12 m, 60 × 14 m, 90 × 16 m and 108 × 16 m;
  - a central corridor with 2–5 vertical branches;
  - rooms on both sides that must touch a corridor.
- **Grid and mode.** Each root was run on two grids, 0.5 m (1,440–6,912 cells) and 0.25 m (5,760–27,648 cells), and in two modes:
  - *zoned:* each room is tied to its bay;
  - *free:* any bay; this is bin packing, and NP-hard when tight.
- **Fill.** Two values, 0.90 and 1.00: the total room width per bay as a share of the bay length. This gives 14–61 rooms at 80–93% occupancy.
- **Witness.** Every instance carries a constructive witness that the independent validator accepts on its grid and that is never shown to the solver. On the 0.25 m grid the witness is the 0.5 m one refined by two, with a door re-chosen inside the original door cell. So a failure is a search failure, not infeasibility.
- **Runs.** Strategy `robust`, 60 s search budget, seeds 11 and 29: 64 runs in total. Each run is a fresh process, so its peak working set is its own. Three runs ran in parallel on a 28-logical-core Windows 11 machine with Python 3.12.6, and CP-SAT used 8 threads per run.
- **Outcome measures.** Time to the first audited design (a failure counts as the full 60 s), feasibility, compile time and peak memory.

## Results

Each row covers 4 runs: two fills × two seeds. *First design* is the median and maximum time to the first audited design.

| Grid | Mode | Rooms | Cells | Feasible | First design, median / max | Peak memory |
|---|---|---|---|---|---|---|
| 0.5 m | zoned | 14–15 | 1,440 | 4/4 | 0.5 / 0.6 s | 125 MiB |
| 0.5 m | zoned | 32–35 | 3,360 | 4/4 | 1.9 / 2.5 s | 190 MiB |
| 0.5 m | zoned | 43–49 | 5,760 | 4/4 | 4.5 / 5.0 s | 252 MiB |
| 0.5 m | zoned | 55–60 | 6,912 | 4/4 | 5.4 / 6.0 s | 314 MiB |
| 0.25 m | zoned | 14–15 | 5,760 | 4/4 | 0.5 / 0.6 s | 143 MiB |
| 0.25 m | zoned | 32–35 | 13,440 | 4/4 | 5.0 / 5.3 s | 345 MiB |
| 0.25 m | zoned | 43–49 | 23,040 | 4/4 | 11.3 / 12.1 s | 566 MiB |
| 0.25 m | zoned | 55–60 | 27,648 | 4/4 | 17.7 / 19.4 s | 870 MiB |
| 0.5 m | free | 14–17 | 1,440 | 4/4 | 2.5 / 3.0 s | 194 MiB |
| 0.5 m | free | 28–35 | 3,360 | 4/4 | 11.3 / 19.4 s | 608 MiB |
| 0.5 m | free | 48–53 | 5,760 | **3/4** | 21.6 / — | 1,211 MiB |
| 0.5 m | free | 53–61 | 6,912 | **2/4** | 40.2 / — | 1,585 MiB |
| 0.25 m | free | 14–17 | 5,760 | 4/4 | 5.4 / 6.9 s | 315 MiB |
| 0.25 m | free | 28–35 | 13,440 | 4/4 | 20.7 / 23.6 s | 1,034 MiB |
| 0.25 m | free | 48–53 | 23,040 | **0/4** | — | 842 MiB |
| 0.25 m | free | 53–61 | 27,648 | **0/4** | — | 652 MiB |

All 11 failures are the tight free programmes (fill 1.00 at 53 and 61 rooms on 0.5 m, and every free programme with 48 or more rooms on 0.25 m). Each ended with the exact packing phase at its time limit and no later phase finding a design. Compile time never exceeded 3.5 s.

## Findings

1. **Size alone is not the limit.** With bays assigned, time to the first design grows with the deck and stays under 20 s at 60 rooms on 27,648 cells.
2. **The assignment is.** The same decks with free assignment take 4–11 times longer (median) where they succeed and fail above about 48 rooms. Deciding which bay each room goes to is the hard part at scale. A monolithic CP-SAT model of every room and every rectangle does not separate that decision from packing.
3. **Memory is bounded.** Peak working set stayed below 1.6 GiB. Before this study, the packing model kept a cell bitboard for every rectangle; it now keeps them only for rooms in required or forbidden pairs (commit `f8c175b`).

## Engine changes made for this study

Preprocessing, not search, dominated large decks: at 23,040 cells, about 19 s of a 29 s profile went to corridor-contact checks, candidate filtering and zone membership. Commit `f8c175b` removed that overhead without changing a single decision:

- Corridor contact is computed once per rectangle side instead of once per door.
- Zone membership is evaluated with vectorised predicates.
- Corridor distances use a cached adjacency list.

`tests/test_capacity.py` compares every fast path with a plain reference implementation on network, zoned and hull decks. The candidate sets, zone cells, contact lengths, distances and packing models were also checked against the previous code on 15 projects, including the bundled examples and hull decks on 0.5 m and 0.25 m grids; every digest was equal. On 13,440 cells:

- compile went from 3.4 s to 0.9 s;
- candidate filtering went from 10.5 s to 2.5 s;
- building the packing model went from 3.3 s to 1.8 s.

## Integrity notes

- The study ran with a provisional cell limit of 40,000. The limit was then set to 28,000, above the largest measured deck (27,648 cells), so no run is affected.
- While the study ran, `takeoff.py` (which no run imports), frontend files and tests were edited, and a few single-threaded instance builds of another generator ran for a few seconds. No engine module that the runs import was changed.
- The instances are synthetic. Real decks have irregular blocks, hull curvature and relations that this family does not have.

## Reproduce

```bash
git checkout f8c175b
python -m ship_layout.capacity_study --output results/capacity --workers 3
```

Timings depend on the machine and on parallel load. Feasibility at the margins (48–61 free rooms) depends on both.
