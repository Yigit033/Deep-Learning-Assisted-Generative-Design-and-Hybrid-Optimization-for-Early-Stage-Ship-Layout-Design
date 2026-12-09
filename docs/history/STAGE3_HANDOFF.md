# Stage 3 — engineering feature handoff (2026-12-09)

**Evidence reconciliation passed; engineering admission remains BLOCKED.** This is not Stage 4 completion and not an authorization to optimize or train.

Pinned baseline: 02fb5f0fbd7407e60af990fa0741587ef97ea976. Run from repository root: `node research/audit_stage3_handoff.mjs --self-test`. The audit cross-checks five existing source, revision, geometry and observation registers; it does not approve an engineer's decision, rerun CAD extraction or independently acquire files. See `research/stage3_handoff_evidence.json` for results and input Git blob IDs. No third-party geometry is added or redistributed. No new synthetic dataset, AI model or solver changes.

## Required pilot input (engineer-owned; unknown values stay unknown)
- Authorized original drawing identifier, revision, hash, reuse basis and source units; two nonparallel scale anchors or justified equivalent. Keep original immutable.
- Exact deck/view scope, verified room IDs, usable envelope, protected objects, existing physical portals and measured clear widths; unknown regions remain excluded.
- Actual change request with author/date, affected rooms, purpose, documented mandatory limits and locked/movable boundary decisions. Historical areas are observations, not automatic minima. Unresolved mandatory constraints block admission.
- If a historical revision is evaluated, matched before/after drawing identity, implementation decision and rationale; do not require an already-built after drawing to define a prospective authorized revision problem.
- Independent qualified review of the same source digests and scope, decision and limitations. Engineering acceptance is not class approval.

Gunnerus is review-only; Gould lacks metric and semantic acceptance; Explora contains eleven documented requirement clauses but no matched room geometry. No real deck or complete revision pair admitted. Stop repetitive PDF vector harvesting until a source with usable native geometry and permission is available. Next is the first actual authorized GA revision, using existing engines only after parity checks; do not mark engineering acceptance complete without evidence.

## Product evidence and research boundary
Existing Studio and finite candidate solvers are real research software, not an industrial release. See ENGINEERING_REQUIREMENTS.md for R01–R16; R04, R07 and R12 are missing in the integrated real revision workflow. Real geometry must not be relabelled as synthetic or declared concept to bypass contract gates. Historical synthetic experiment evidence remains separate. In FINAL_SCIENTIFIC_VALIDATION.md the frozen dense protocol (80 runs) reports mean HV classical repair .714255 vs AI repair .711271, 2/2/4 root wins/ties/losses for AI; descriptive interval includes zero. Pairwise ranking test/OOD .729706/.779939, graph .701291/.723226. Do not promote AI over strongest classical control without matched real-data evidence. Keep classical default and AI opt-in. No fresh benchmark executed in this handoff.
