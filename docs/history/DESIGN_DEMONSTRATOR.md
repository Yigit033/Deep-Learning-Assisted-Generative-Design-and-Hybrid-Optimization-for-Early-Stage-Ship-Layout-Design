# P6.3a — Optimization-first metric demonstrator
> v0.18 · synthetic, non-certifying research output

Stop expanding CAD automation as a prerequisite for algorithm research. The real 1-Deck review remains blocked on same-view physical dimensions and qualified semantic review. P6.2.3 CI verified the evidence package but zero verified room polygons. No real geometry is used here.

The new bridge maps a synthetic tapered metric envelope, fixed corridor and fixed exclusions to a conservative grid: only fully covered deck/corridor cells are accepted, any positive overlap with reserved geometry is excluded. Room sizes are explicit synthetic design assumptions, not measured Gunnerus areas or class minima. Shapes must align exactly to the grid. The old solver remains unchanged; selected layouts are decoded and independently checked against original continuous polygons. The fixed corridor access cells are not verified escape routes. No multi-deck, door width, fire, strength, weight or stability claim.

Two examples (original toy and 12 x 8 m tapered synthetic envelope) are run with local heuristic and frozen Ridge/logistic ML, using the same controller, seed 7, 500 branch cap and 10 s cooperative cap. These four runs are output smoke demonstrations, not statistical comparisons. The existing model is trained on toy-domain data; metric application is an exploratory transfer probe, not retraining or proof of generalization. GNN remains in previous validated experiments. SVG files depict actual placements and Pareto objective vectors; JSON records all retained alternatives, timing and independent metric audits. The darker outline in metric SVG is the original polygon. No layout is invented by a rendering model. One representative per objective pair, not all valid layouts.

Run with the frozen model artifact as in CI:
```bash
python -m pip install -r requirements-learning.txt -r requirements-real-data.txt
python -m ship_layout.design_preview
```
Next: metric engineering constraint contracts and realistic room program with advisor, calibrated data generation on reviewed independent reference lineages, then retraining and fresh blind experiments. Real CAD review continues separately. Do not confuse synthetic demonstration with P6.3 completion.

## Verified v0.18 output
[CI run 47799973240](https://github.com/Yigit033/Deep-Learning-Assisted-Generative-Design-and-Hybrid-Optimization-for-Early-Stage-Ship-Layout-Design/actions/runs/47799973240): 77 tests discovered, 74 passed and three optional graph tests skipped. All four demonstrations returned feasible layouts. For the tapered synthetic metric deck (92 m² envelope, 12 m² corridor, 76.5 m² continuously usable, 75.5 m² grid-usable), local and ML produced respectively 464 and 488 completed valid layouts; one retained objective vector each, (25,64) and (15,120). Normalized hypervolume 0.7846054888507719 and 0.663961038961039, respectively. Independent continuous polygon audit passed for both. ML improved weighted corridor distance but had worse compactness and overall HV in this smoke run. No superiority or statistical claim. Raw output SVGs and JSON available in the CI artifact synthetic-design-previews. This does not constitute real-vessel validation.
