# Changelog

## v0.45.0 (unreleased)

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
