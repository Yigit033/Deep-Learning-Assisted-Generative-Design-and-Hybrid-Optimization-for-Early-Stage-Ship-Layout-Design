# P2.1 — Local application architecture (v0.37)
First functional application boundary, not a finished frontend. Python stdlib HTTP API and same-origin HTML integration client; no new web framework dependency. Existing concept_project CLI runs in isolated subprocess, one active job at a time, local immutable request and atomic status, audited output bundle verification. This keeps the scientific engine and frozen protocol unchanged. Local filesystem only; no cloud deployment, public bind, external account service or remote uploads. Future typed frontend can consume versioned endpoints without rewriting optimization. No commitment yet to React/Electron/Tauri; choose after geometry editing requirements. 
Run from repository with existing optimization/geometry dependencies:
```bash
python -m ship_layout.studio_service
```
Open printed loopback URL (default http://127.0.0.1:8765). Optional explicitly trusted frozen P0.7 network artifact: --network-models results/network-learning. AI disabled otherwise; classical mode is not hidden AI fallback. Network model hashes pinned to P1, no retraining. Workspace --workspace results/studio. One server per workspace via exclusive lock; clean shutdown cancels active job. If process crashes, confirm old server and worker are stopped before manually removing stale .studio.lock; interrupted jobs marked on next start. No resume, durable distributed queue, auth, multi-user tenancy or hard resource sandbox. Never expose to network. 
API contract:
- GET /api/v1/session: local session token, capability flags. Exact loopback Host, same-origin check, no CORS, token required on POST.
- GET /api/v1/templates and /templates/{id}: read-only declared example projects.
- POST /api/v1/validate: strict request keys project, seconds 1–120, seed, strategy, use_ai, preferences (null or intelligence-v1).
- POST /api/v1/jobs: 202 immutable job snapshot, 409 if busy. States QUEUED/RUNNING/CANCELLING/SUCCEEDED/FAILED/CANCELLED/INTERRUPTED. Successful execution without feasible layouts is explicit outcome, not infeasibility proof.
- GET /api/v1/jobs and /jobs/{id}: most recent 100 jobs and actual state/result; no invented percent progress.
- POST /api/v1/jobs/{id}/cancel: cooperative supervisor termination of subprocess with kill escalation. Cancelled bundles not published.
- GET /api/v1/jobs/{id}/files/{name}: only successful manifest-listed validated files, SHA-256 recheck; attachment download (including SVG/HTML), no directory browsing or arbitrary filesystem paths.
512 KiB JSON body cap, duplicate keys/nonfinite rejection, strict engine compile validation, independent total wall watchdog (budget + 180s), local diagnostic logs. No untrusted user-supplied checkpoint paths. Application client: editable/importable JSON, template, budget/strategy/seed, experimental AI switch, default design intelligence, validate, generate, cancel, history, actual file downloads. Not a geometry editor. No model superiority or regulatory claim. 
CI: full dependency 153 tests target, actual HTTP->subprocess->CAD bundle smoke test, unauthorized/cross-origin rejection, one active job, cancellation, integrity tamper rejection, interrupted state. Browser layout not yet automated with browser driver. P2.2 geometry editor next, P2.3 program/relations, P2.4 richer job control, P2.5 2D/3D, P2.6 analysis, P2.7 CAD/DWG adapter, P2.8 desktop/product QA. 
