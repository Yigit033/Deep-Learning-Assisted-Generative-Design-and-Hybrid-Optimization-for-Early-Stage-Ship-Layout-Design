# Changelog

## Unreleased: foundation cleanup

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
