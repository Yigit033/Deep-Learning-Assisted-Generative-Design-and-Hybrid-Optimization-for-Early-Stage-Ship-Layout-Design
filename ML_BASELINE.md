# P4.1 — Machine learning baseline
> v0.8 · Development validation only

## Data gate and provenance

Frozen P3.3 dataset: [CI run 47766470742](https://github.com/Yigit033/Deep-Learning-Assisted-Generative-Design-and-Hybrid-Optimization-for-Early-Stage-Ship-Layout-Design/actions/runs/47766470742), source 0b6a082abf017636ccc2f53569bfb61e707784e1, content hash cbdce6097cca94b6cba8add8b3236b2ec74916bbb01aa1366520ec1e5f383376. Both prior pilot gates passed. 48 families, 96 scenarios, 480 groups, 2,589 actions: 1,956 FOUND, 605 exhaustive NO_COMPLETION, 28 UNKNOWN_BUDGET. Alternate ordering agreed on 201/261 comparable strict pairs (77.0%); 12 CP audits sampled, seven complete. Hard profile has only 18 informative groups out of 86 train/validation groups. These data are not validated industrial arrangements.

## Protocol

Load and verify the frozen manifest and only train/validation case and group JSONL files. Check file hashes, label/feature consistency and family/geometry/template isolation. Fit on train only; test/OOD files are not opened. Models and hyperparameters are fixed in advance. Feature extraction uses geometry, functional weights, partial placements, candidate geometry, and forward domain pressure available at inference, never solved outcomes or IDs. The same feature contract is reusable by future search. 

Ranking: conditional regression on observed FOUND costs normalized by the scenario reference point product. Ridge, histogram gradient boosting and XGBoost versus uniform ties and fixed local heuristic. Metrics: group-macro strict pair accuracy (ties half), family-macro pair accuracy, top-1 best fraction and normalized group regret. Classification: logistic and XGBoost vs training prior, known labels only (FOUND vs exhaustive NO_COMPLETION); report average precision, balanced accuracy and Brier. UNKNOWN_BUDGET is excluded, not a negative. Combined selection on all sampled actions includes unknown outcomes separately. It uses p*predicted_cost+(1-p)*2 with predicted cost clipped to [0,2]. This is a fixed provisional preference, not a proof or a calibrated decision policy.

Select regressor on family-macro validation pair accuracy, ties by regret; classifier on validation average precision, ties by Brier. Selection and performance measured on same validation split, so results are optimistic development estimates. A model beating the heuristic on this pilot is not a requirement for successful CI; a negative result must be retained. No test/OOD metric, no online optimization speed claim, no final scientific evidence. Before GNN require review of ranking signal, hard profiles, baseline strength and fresh blind evaluation design. Model files are self-generated joblib artifacts; never deserialize untrusted pickle/joblib.

## Reproduce

Download the named artifact from the frozen P3.3 run, extract to data/processed/pilot-v3, then:
```bash
python -m pip install -r requirements-learning.txt
python -m unittest discover -s tests -v
python -m ship_layout.ml_baseline --output results/ml-pilot
```
CI downloads the exact source run; artifact retention can block reproduction. The deterministic generator at the frozen commit is the recovery path, with matching manifest content hash required. Report JSON and model bundle are CI artifacts; no dataset or model binary committed. Direct versions pinned; transitive lock pending.
