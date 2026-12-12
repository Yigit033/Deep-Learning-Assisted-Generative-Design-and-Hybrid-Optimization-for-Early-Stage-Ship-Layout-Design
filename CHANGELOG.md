# Changelog

## v0.48.0 (unreleased)

### Product
- **Scanned drawings in the deck takeoff.** The existing-GA review accepts PNG, JPEG and TIFF sheets up to 64 MiB and 400 M pixels, as well as DXF and DWG. A sheet's magic bytes must match its declared format. The scan is reviewed in the isolated worker and shown under the tracing in working pixels. Nothing on it is recognised automatically. A *Drawing scale* list (1:20 to 1:200) sets metres per pixel from the scan's dpi.
- **Rooms on scans.** Clicking inside a room proposes its outline from the structural walls; free-standing furniture and text are ignored, and dashed joiner bulkheads bound the room. Two new tools handle rooms whose walls carry furniture: *Room box*, whose sides snap to the inner wall faces within 0.3 m (new endpoint `POST /api/v1/cad/takeoff/snap`, scans only), and *Room trace*, which takes an outline clicked corner by corner. The deck outline can be traced the same way. Every room, however drawn, is named and accepted in its proposal card. The scan path builds the same `concept-project-v3` as a DXF.
- **Tracing record.** **Download takeoff** adds a `takeoff-tracing-v1` block: active tracing time, accepted rooms per tool and discarded proposals.
- The scale field no longer shows floating-point noise (0.019999… for 0.02).
- New runtime dependencies for scans: Pillow and SciPy (`requirements-real-data.txt`, pinned in `constraints.txt`).

### Thesis
- **Real-deck corpus pilot** (`docs/thesis/DECK_CORPUS.md`, `ship_layout/deck_corpus.py`). Sixteen general-arrangement sheets from US Government booklets on archive.org are pinned by SHA-256 and sorted by the author named on each title block: ten by federal authors and six NOAA sheets kept to the thesis. A summary command turns saved takeoffs into minutes per deck and the hours needed for 100–300 decks. Tracing time is not yet measured.

## v0.47.0 (unreleased)

### Product
- **Larger decks.** Corridor-network projects take up to 64 rooms and 28,000 grid cells, up from 32 rooms and 6,000 cells. The limits come from a capacity study (`docs/thesis/CAPACITY.md`), not assumption. With each room's zone declared, 60 rooms on 27,648 cells (0.25 m grid) give a first design within 20 s. The deck takeoff, the program editor and the validation API follow the same limits, which are defined once (`model.MAX_ROOMS`, `model.MAX_CELLS`).
- **Faster preprocessing on large decks, with identical results.** Corridor contact is computed once per rectangle side instead of once per door. Zone membership is vectorised, and corridor distances use a cached adjacency list. The packing model keeps cell bitboards only for rooms in required or forbidden pairs, which bounds its memory. On 13,440 cells compile drops from 3.4 s to 0.9 s and candidate filtering from 10.5 s to 2.5 s. Every fast path is tested against a plain reference.

- **Experimental `blocks` strategy** (CLI and API): exact block decomposition of the deck (logic-based Benders), then the `robust` phases. It can prove a programme infeasible. It is not the default and not offered in Studio: in the frozen blocks study it found fewer designs than `robust` overall.

### Thesis
- `blocks-v1` (write-up in `docs/thesis/BLOCKS.md`), frozen protocol, 128 runs on witness-feasible decks of 20–59 rooms. Exact block decomposition found 15 of 32 feasible runs against 21 for `robust`; it was faster only on bay decks with slack. A bipartite graph-neural-network prior over room-to-block assignments, trained on 575 synthetic decks, found 10 of 32 and did not beat the unguided decomposition or a classical prior. Both are reported as negative results.
- `capacity-v1` (write-up in `docs/thesis/CAPACITY.md`): 64 runs from 14 to 61 rooms on 0.5 m and 0.25 m grids. With bays assigned, every run is feasible. With free assignment, the default search fails above about 48 rooms on tight programmes and on every 48+ room programme on the 0.25 m grid: deciding which bay each room goes to is the hard part at scale.

## v0.46.0 (unreleased)

### Product
- **Rooms that follow the deck (`concept-project-v3`).** A room is a grid rectangle clipped by the deck outline and the fixed spaces, and its area is what remains. Each room has a maximum area, and its rule has a minimum fill (0.3–1): the least share of its rectangle that must remain. The search decides area, connectivity, doors and adjacency on exact cell shares. An independent audit then re-clips every room and checks it as one polygon without holes. Doors need a full grid edge on the corridor. Exact packing, constructive search, NSGA-II and repair support v3. Learned rankers are refused, because they were trained on whole rectangles. DXF and SVG exports draw the clipped outlines.
- **Deck takeoff emits `concept-project-v3`.** New setting `min_fill` (default 0.7; saved takeoffs without it still load and build the same project). The report gives each room's as-built fill and maximum area, and warns when a traced room is less rectangular than the chosen minimum fill.
- **Studio.**
  - A *Room shape* switch converts network projects between whole rectangles and rooms that follow the deck. The switch can be undone.
  - The program editor has *Maximum area* and *Minimum fill* fields.
  - The 2D, 3D and comparison views draw the audited clipped outlines, and the room inspector gives the real area and fill.
  - The takeoff has a *Minimum fill* field and the new report columns.
- The design assessment of each alternative carries the clipped outlines (`polygon_m`, `fill`).

### Fixed
- **Clipped rooms touching a fixed space.** A room clipped by a fixed space could come back from shapely as a polygon plus a zero-width segment. The audit then stopped the job. Overlay results are now reduced to their area (`areal()`), and a regression test pins it.

### Thesis
- `retrodiction-v2` (write-up in `docs/thesis/RETRODICTION.md`) repeats the Gunnerus study with rooms that follow the hull. The rectangle baseline replicates v1. With minimum fill 0.55, the tolerance needed drops from 0.25 to 0.05, and the closest design reaches mean IoU 0.939 with both as-built adjacencies kept. v1 reproduces at commit `8fa93cd`.

## v0.45.0

### Product
- **Deck takeoff: from an existing GA to a concept project.** In the existing-GA review, one click inside a room detects its outline from the surrounding walls. Door openings and door symbols are bridged, curved hull lining is followed, and the proposal is checked against any printed area. Corridors, fixed spaces, access points and the deck outline are traced by hand. Studio then builds a `concept-project-v2` from the tracing, with an approximation report: traced against printed areas, traced vertices on source vertices, area lost to the grid and program fill. The project opens in the concept editor with a provenance banner. Takeoffs can be saved and restored on the same drawing.
- New endpoints `POST /api/v1/cad/takeoff/propose` and `/api/v1/cad/takeoff/project`. They work only on the server's own review of the drawing, and the takeoff must carry that drawing's SHA-256.
- **Exact grids only.** A concept project's grid must now be 1, 0.5, 0.25, 0.125 or 0.0625 m (`422 INVALID_GRID` otherwise). Other values, such as 0.15 m, made the solver's cells and the independent validator differ by about 1e-16 m, and the audit stopped the run after the search had been paid for.
- The CAD viewport has a pick tool and draws the traced spaces over the source linework.

### Fixed
- **Robust strategy: door contact in the packing phase.** The exact packing phase judged each room rectangle by its first door, but the corridor contact a door needs depends on the wall it is on. Rectangles could therefore keep doors facing too short a corridor run. The audit then stopped the job, so no invalid design was ever published. Rectangles whose first door failed were also dropped, so a packing could be reported infeasible when it was not. Every door is now checked. A regression test pins the domain to exactly the admissible rectangle and door pairs. The bug was found on the Gunnerus retrodiction, whose corridor is broken up by stairs and an alcove. The packing domains of all 60 difficulty-threshold instances are unchanged, so those results stand.

### Thesis
- Retrodiction on a real vessel (`ship_layout/retrodiction.py`, write-up in `docs/thesis/RETRODICTION.md`). The forward block of R/V Gunnerus 1-DECK is traced from NTNU's published GA, its rooms are detected at their own labels, and the engine re-plans them. The drawing (CC BY-NC 4.0) is fetched at run time and checked by SHA-256; it is never stored in this repository.

## v0.44.0

### Product
- **Robust strategy (new default).** An exact CP-SAT packing phase now runs first. It solves tightly packed programmes, where every bay is full and any room may go in any bay, on which randomised search found nothing within its budget. On ordinary programmes it finishes well under a second and hands over to constructive search, NSGA-II and Pareto repair. `legacy`, `repair` and `nsga2` are unchanged.
- **No-install Windows package.** The release ZIP carries a private, hash-pinned Python 3.12 with every locked dependency, so users unzip it and double-click `Start-Studio.cmd`. An AI edition with CPU PyTorch can be built with `--with-ai`.
- **Release acceptance test.** `scripts/smoke_studio.py` runs a real job through the packaged service, from health check to DXF download; the Windows release workflow runs it on every build.
- The packager deletes its partial output on failure.

### Thesis
- Difficulty-threshold study (`ship_layout/difficulty_study.py`, results in `docs/thesis/DIFFICULTY_THRESHOLD.md`): a frozen protocol on witness-feasible instances, frozen checkpoints and no fitting.

## Foundation cleanup

Engine behaviour, search algorithms, learned checkpoints and evaluation protocols are unchanged.

### Product
- **Crash-safe workspace lock.** Closing the Studio window or killing the process no longer leaves a lock that blocks the next start. A second Studio on the same workspace is refused with the owner's process ID.
- **Service log.** `<workspace>/logs/studio.log` (rotating) records lifecycle events, requests, worker and DWG converter failures with stderr, and server errors. It never records request bodies, drawings or the session token.
- **Rejected uploads** now return their JSON error instead of a connection reset on Windows.
- **Locked dependencies.** `constraints.txt` (Python 3.10–3.12, all platforms) and `frontend/package-lock.json` are used by CI, the launcher and the release package.

### Repository
- Product and research code decoupled. A test enforces that Studio cannot import research, dataset or training code.
- Completed experiments and real-source intake moved out of `main`, and 55 workflows consolidated into 6. Everything removed stays reproducible from tag `research-archive-v0.43`.
- One CI workflow runs the full suite on Python 3.10 and 3.12 for every push and fails on any skip. It replaces hard-coded test-count gates.
- 998 CI artifacts archived with SHA-256 verification. The thesis evidence bundle is attached to release `evidence-2026-12-09`.
- Documentation consolidated: new README, [architecture](docs/ARCHITECTURE.md), [Studio guide](docs/STUDIO.md), [thesis](docs/THESIS.md) and [reproducibility](docs/REPRODUCIBILITY.md). Milestone notes moved verbatim to [docs/history](docs/history/README.md).

## v0.1 – v0.43

See the [project history](docs/history/README.md).
