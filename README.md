# Deep Learning-Assisted Generative Design and Hybrid Optimization for Early-Stage Ship Layout Design

Research repository for a **civilian**, early-stage ship internal arrangement benchmark. Current implementation is a deliberately reduced single-deck reference engine; it is not a complete naval-architecture or certification tool.

## Research documents

- [Literature review](LITERATURE_REVIEW.md)
- [Existing solutions](EXISTING_SOLUTIONS.md)
- [Dataset research](DATASET_RESEARCH.md)
- [Problem formulation](PROBLEM_FORMULATION.md)
- [Research gap](RESEARCH_GAP.md)
- [Focused full-text evidence](RESEARCH_EVIDENCE.md)
- [Executable prototype specification](PROTOTYPE_SPEC.md)

## Quick start

Python 3.10+; no runtime dependencies. From repository root:

```bash
python -m unittest discover -s tests -v
python -m ship_layout examples/civilian_deck.json --budget 25000 --output result.json
```

On Windows, use `py` instead of `python` if needed. The JSON result includes search status, candidate attempts, independently valid completed layouts, elapsed seconds and objective archive. A bounded run may find no candidate; this is not an infeasibility proof.

## Research status

- Phase 0: focused literature and problem definition drafted; supervisor approval and systematic review outstanding.
- Phase 1: finite-grid classical reference search and independent validator.
- Next: CP-SAT, evolutionary baseline and benchmark families.
- Later: data generation, graph learning, controlled experiments and optional CAD.

No AI performance or engineering compliance claim. Do not commit proprietary drawings, credentials or unlicensed datasets. The repository is currently public.
