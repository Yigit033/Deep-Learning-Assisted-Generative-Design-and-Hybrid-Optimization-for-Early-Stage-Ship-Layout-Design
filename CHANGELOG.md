# Changelog

## v0.44.0 (unreleased)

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
