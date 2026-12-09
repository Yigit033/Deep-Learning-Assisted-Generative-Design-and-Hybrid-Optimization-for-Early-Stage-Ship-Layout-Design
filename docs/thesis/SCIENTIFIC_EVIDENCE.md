# Scientific evidence ledger — 2026-12-07
This is a dated evidence record, not final thesis validation. No new models or real decks are admitted by this update.

## 1. Learning advantage (development only)
V2 frozen ranking pilot [47813711770](https://github.com/Yigit033/Deep-Learning-Assisted-Generative-Design-and-Hybrid-Optimization-for-Early-Stage-Ship-Layout-Design/actions/runs/47813711770): pairwise ML family-macro .766222, handcrafted .691111, conditional rank advantage 7.51 percentage points. Grouped neural pilot [47818083815](https://github.com/Yigit033/Deep-Learning-Assisted-Generative-Design-and-Hybrid-Optimization-for-Early-Stage-Ship-Layout-Design/actions/runs/47818083815): graph rank .708506, no-edge .714235, no demonstrated graph-edge benefit. Validation selection is not a blind test. V3 ranking failed 92/162 informative groups (.567901), classification passed. V3.1 [47824380307](https://github.com/Yigit033/Deep-Learning-Assisted-Generative-Design-and-Hybrid-Optimization-for-Early-Stage-Ship-Layout-Design/actions/runs/47824380307) still generating at verification; sampling tests pass, no V3.1 model admitted. Preserve .60 gate, no held-out read.

## 2. Optimization advantage (development only)
[408-run adaptive stress benchmark](https://github.com/Yigit033/Deep-Learning-Assisted-Generative-Design-and-Hybrid-Optimization-for-Early-Stage-Ship-Layout-Design/actions/runs/47823195332), job 146642700510, successful. 115 tests, zero skips; 537 independently audited retained layouts (not distinct geometries), 30 SVG previews. Protocol 5504953d2a433143ff13337acf1463b9a8e06509de6cec2a49d87c937e4fcb95.

|Domain|Budget (s)|Method|Feasible / runs|Mean HV|Median first feasible (s, successes only)|Median ranking (s)|Successful adaptive AI runs|
|---|---:|---|---:|---:|---:|---:|---:|
|v2_validation|0.5|local|10/10|0.767136|0.049797|0.000000|N/A|
|v2_validation|0.5|pairwise|10/10|0.816138|0.124008|0.096565|N/A|
|v2_validation|0.5|gnn|10/10|0.768797|0.171147|0.169145|N/A|
|v2_validation|0.5|nsga2|10/10|0.806207|0.046410|0.000000|N/A|
|v2_validation|0.5|adaptive_pairwise|10/10|0.767136|0.051193|0.008702|10|
|v2_validation|0.5|adaptive_gnn|10/10|0.767136|0.051199|0.038556|10|
|v2_validation|2|local|10/10|0.781880|0.049571|0.000000|N/A|
|v2_validation|2|pairwise|10/10|0.816577|0.124017|0.153343|N/A|
|v2_validation|2|gnn|10/10|0.777553|0.175074|0.375251|N/A|
|v2_validation|2|nsga2|10/10|0.827015|0.046558|0.000000|N/A|
|v2_validation|2|adaptive_pairwise|10/10|0.781855|0.049779|0.045695|10|
|v2_validation|2|adaptive_gnn|10/10|0.781799|0.050905|0.203844|10|
|area_conditioned|0.5|local|24/24|0.634153|0.158603|0.000000|N/A|
|area_conditioned|0.5|pairwise|0/24|0.000000|N/A|0.350938|N/A|
|area_conditioned|0.5|gnn|0/24|0.000000|N/A|0.356923|N/A|
|area_conditioned|0.5|nsga2|24/24|0.677227|0.148676|0.000000|N/A|
|area_conditioned|0.5|adaptive_pairwise|24/24|0.635845|0.161861|0.002502|15|
|area_conditioned|0.5|adaptive_gnn|24/24|0.630785|0.160300|0.016239|15|
|area_conditioned|2|local|24/24|0.661530|0.160156|0.000000|N/A|
|area_conditioned|2|pairwise|4/24|0.107351|1.683115|1.797576|N/A|
|area_conditioned|2|gnn|6/24|0.150238|1.619605|1.794399|N/A|
|area_conditioned|2|nsga2|24/24|0.759474|0.152394|0.000000|N/A|
|area_conditioned|2|adaptive_pairwise|24/24|0.660115|0.163395|0.020032|24|
|area_conditioned|2|adaptive_gnn|24/24|0.659513|0.157980|0.086236|24|

Local-first adaptation repairs short-budget feasible delivery: both adaptive learned policies 24/24 vs full learned 0/24 at .5s, 24/24 vs full pairwise 4/24 and GNN 6/24 at 2s on area-conditioned surrogate cases. However, at 2s adaptive pairwise .660115 and GNN .659513 are slightly below local .661530, NSGA-II .759474 strongest. At .5s adaptive pairwise delta local +.001692 (descriptive), GNN -.003368. On ordinary validation adaptive variants essentially equal local and lose to full pairwise/NSGA. Median total ranking time drops ~98.9% pairwise and ~95.2% GNN on 2s area-conditioned runs, due to reduced scoring work; not a per-inference speedup. Successful AI calls in 15/24 each at .5s and 24/24 each at 2s, not causal evidence of learned gain. No adaptive overruns beyond declared tolerance; original GNN four. No certification or real deck evaluation. One correlated area-source lineage; five V2 validation geometries. No statistical superiority claim.

Research decision: retain NSGA-II as strong quality comparator and local as first-feasible comparator. Adaptive is an experimental reliability mechanism, not a preferred learned quality policy. Keep full pairwise as development ranking reference, graph as research ablation. Do not change production/default methods from this result. Subsequent online experiment should test early bounded learned ordering and root-level exploration against identical local controller and NSGA-II under equal wall time, with success rate and actual AI contribution reported. Do not silently tune on final holdouts.

## 3. External geometry (blocked)
[Source evidence audit](https://github.com/Yigit033/Deep-Learning-Assisted-Generative-Design-and-Hybrid-Optimization-for-Early-Stage-Ship-Layout-Design/actions/runs/47824748405), job 146648036062, success, 3/3 tests. Exact DXF 55,598,021 bytes, SHA256 c443cb5f4ba8cbc4aeacd9b0bd53aa6ce3e36ee9c0b79f025512fd33ebac1bd5, source revision 16dec166a19ec117e75a6ac2a108a2309b4c294c. Two candidate source-row matches; unsupported perimeter fractions 0.479448, 0.488709; relative observed area errors 0.054507, 0.050622. Neither passes. This is failure of current candidate evidence, not proof original drawing is wrong. Zero reviewed decks, zero external lineages, zero real training actions. Source catalog 10, acquired 5, no actual real geometry benchmark. User-reported scale spans already recorded; need source-backed usable boundary, mapped room and circulation polygons, access/fixed geometry and semantic review. Two independent lineages for initial external pilot, not two variants of one vessel. Do not treat unrestricted internet access as reuse license. Aurora basis unresolved. No additional acquisition or human signoff.

## Evidence disposition
Learning: supported on V2 development, V3.1 pending; final independent evidence not established.
Optimization: feasible delivery improvement verified, learned quality superiority unsupported on larger surrogate cases.
Real transfer: blocked, not tested. A passing CI means the report and gates executed correctly, not that every scientific hypothesis passed.
