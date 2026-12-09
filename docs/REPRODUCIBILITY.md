# Reproducibility

## Same environment everywhere

| What | Where | Used by |
|---|---|---|
| Direct Python pins | `requirements-optimization.txt`, `-real-data`, `-learning`, `-gnn` | humans, to see what the project depends on |
| Full transitive Python lock (3.10–3.12, all platforms) | `constraints.txt` | CI, `Start-Studio.cmd -Setup`, release package |
| PyTorch | `torch==2.6.0`, CPU wheel index | CI, launcher with `-Models` |
| Frontend lock | `frontend/package-lock.json` (`npm ci`) | CI, launcher `-Build` |

Always install with `-c constraints.txt`. After changing a direct pin, regenerate the lock with the command in its header and let CI confirm both Python versions.

## CI gates

| Workflow | Gate |
|---|---|
| `ci.yml` | Every push and pull request. Python 3.10 and 3.12 with all optional dependencies, including torch. The full unittest suite **fails on any failure or skip**, so missing dependencies cannot pass silently. |
| `studio-frontend.yml` | TypeScript build plus Playwright browser scenarios against the real Python service, with screenshots kept as evidence. |
| `studio-ai-browser.yml` | End-to-end browser job with the frozen AI checkpoints installed through the product installer. |
| `studio-release.yml` | Windows portable package build and launcher smoke test. |
| `network-learning.yml`, `frozen-scientific-validation.yml` | Re-run the thesis training and frozen evaluation when their code changes. |

## Archived evidence

Before cleanup, every CI artifact the project had produced was archived and verified, because GitHub deletes Actions artifacts after their retention period.

- **998 artifacts**, each verified against its SHA-256 digest, together with a manifest that maps workflow run ID → job → artifact → digest and an evidence tier.
- **Thesis evidence bundle:** 68 artifacts (about 28 MB) with `MANIFEST.json` and `SHA256SUMS`, attached to the GitHub release `evidence-2026-12-09`, which currently remains a draft. CI run IDs quoted in [history](history/README.md) and [thesis](THESIS.md) documents resolve through this manifest.
- **Restricted bundle:** 33 reports derived from third-party drawings are kept offline and are deliberately not published.

## Archived code

Completed experiments, dataset generators, real-source intake and their workflows were removed from `main` to keep the product small. All of them remain exactly reproducible from the tag **`research-archive-v0.43`** (commit `2df5f67`):

```bash
git checkout research-archive-v0.43
# install that revision's requirements-*.txt, then run the command quoted in the matching
# docs/history milestone note or .github/workflows file of that revision
```

Workflows on `main` that still consume frozen inputs (`frozen-scientific-validation`, `studio-ai-browser`) download them from pinned run IDs `47829523769` and `47833020265`. Those artifacts expire around 2027-03-07. Once the evidence release is published, these workflows will be repointed to the release assets, whose digests are already verified against the same manifest.

## Determinism notes

- Search phases are seeded, but they stop on wall-clock deadlines, so archive contents can differ between machines with different speeds. Protocols therefore report paired deltas over seeds and roots, not single runs.
- Learned checkpoints are verified by SHA-256 before every use (`ship_layout/frozen_models.py`). A changed file stops Studio from starting with `-Models` and rejects AI jobs (`MODEL_INTEGRITY`). Nothing falls back silently.
