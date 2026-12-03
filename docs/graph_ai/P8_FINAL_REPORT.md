# P8 final evaluation report: fault localization on the SmartMall network digital twin

**Contract:** `p8-final-report-v1`. Every number in this report comes from the frozen P4–P7 results;
nothing was refitted or rescored for it.
- **Tables:** `scripts/build_p8_report.py` generates the tables in
  [`data/results/p8_report_v1/`](../../data/results/p8_report_v1/). It checks every source file against the
  SHA-256 in its run manifest.
- **Headline figures:** the figures quoted below are listed with their source files in
  [§8](#8-headline-figures-and-their-sources) and in `headline.json`, and a test re-reads them.
- **Full tables:** [`TABLES.md`](../../data/results/p8_report_v1/TABLES.md), with every method, regime and
  fault-family or target-kind group.

## 1. What is evaluated, and what is not

**The task is fault localization on a known incident.** Every scored window is an *active* fault window: a
fault was injected and is active during that window. Each model ranks every candidate (every device and
every link) by how likely it is to be the fault target.

**Detection is not part of these numbers.** "Is there a fault at all?" is not scored here, and neither are
healthy or recovered windows. The P6/P7 replay viewer also starts from a known incident: it opens a
recorded window that is known to contain a fault, then shows the evidence and the rankings.

| | SMALL (`small_dataset_v2`) | LARGE (`dataset-large-phase4c-final`) |
|---|---|---|
| candidates (devices + links) | 13 (7 + 6) | 78 (35 + 43) |
| experiments / of which no-fault | 165 / 9 | 225 / 45 |
| windows / active fault windows | 1431 / 450 | 2025 / 540 |
| experiments with active windows | 156 | 180 |
| fault families | 6 | 6 |

**Inputs:** profile G1+G2, the same for every model.
- G1: end-to-end probe results.
- G2: passive interface counters, as values and deltas against the experiment's own first 3 warm-up windows.
- Mechanism-revealing state (admin, carrier, oper state, `tc` configuration) is never a model input.

**Metrics:** exact Top-1, Top-3 and MRR over all candidates.
- Ties are **pessimistic**: a tie counts against the true target.
- K0_kind ranks every candidate of the true kind equally, so its Top-1 is 0 by construction. It is the
  floor.

**Models:**
- **GCN:** graph convolution on the device–link incidence graph.
- **MLP_local:** the same per-candidate network without message passing.
- **B3_GB:** gradient boosting on hand-built per-candidate neighbourhood features.
- **B2_tomography:** a rule-based reference, SMALL only, because its tree assumption does not hold on LARGE.
- GCN and MLP_local are run with 5 outer seeds, and each window's value is the mean over the seeds.

## 2. Four evaluation regimes, kept apart

| regime | split | what is held out | folds |
|---|---|---|---|
| **Repetition** | `S1_repetition` | repetitions of scenarios seen in training (same targets, new runs) | SMALL 3, LARGE 5 |
| **Unseen physical target** | `S3_location` | the fault targets: test devices and links never appear as targets in training | SMALL 3, LARGE 5 |
| **Grouped unseen target** | `S3_grouped_G1G2` | targets held out together with their whole G1+G2 structural set (candidates the evidence cannot tell apart) | SMALL 3, LARGE 5 |
| **SMALL → LARGE transfer** | v5 | the topology: fitted on all of SMALL, tested on all 540 active LARGE windows | one fit |

**Two aggregates, always labelled:**
- **Fold mean ± sd:** the mean of the folds' all-active scores, with sample sd over folds.
- **Pooled:** every active test window once, across all folds.
- They differ slightly when folds have different sizes. Transfer has one test set, so only pooled values exist.

**Counts:** `n win / n exp` is the number of test windows and test experiments, summed over the folds. Each
experiment is tested exactly once per split.

## 3. Main comparison (Top-1; Top-3 and MRR in TABLES.md)

| regime | dataset | n win / n exp | GCN: fold mean ± sd · pooled | MLP_local: fold mean ± sd · pooled | B3_GB: fold mean ± sd · pooled | K0 |
|---|---|---|---|---|---|---|
| repetition | SMALL | 450 / 156 | 0.757 ± 0.012 · 0.757 | 0.472 ± 0.024 · 0.472 | **0.847 ± 0.035 · 0.847** | 0.000 |
| repetition | LARGE | 540 / 180 | **0.846 ± 0.026 · 0.846** | 0.666 ± 0.038 · 0.666 | 0.752 ± 0.102 · 0.752 | 0.000 |
| unseen target | SMALL | 450 / 156 | 0.493 ± 0.122 · 0.490 | 0.366 ± 0.091 · 0.365 | **0.573 ± 0.163 · 0.569** | 0.000 |
| unseen target | LARGE | 540 / 180 | 0.433 ± 0.167 · 0.432 | 0.478 ± 0.116 · 0.476 | **0.512 ± 0.170 · 0.507** | 0.000 |
| grouped unseen | SMALL | 450 / 156 | 0.350 ± 0.231 · 0.360 | 0.378 ± 0.155 · 0.374 | **0.453 ± 0.254 · 0.467** | 0.000 |
| grouped unseen | LARGE | 540 / 180 | **0.533 ± 0.140 · 0.524** | 0.507 ± 0.157 · 0.510 | 0.461 ± 0.187 · 0.441 | 0.000 |
| SMALL → LARGE | SMALL → LARGE | 540 / 180 | – · 0.431 | – · 0.509 | – · **0.557** | 0.000 |

**MRR, pooled:**

| regime | SMALL: GCN / MLP / B3 | LARGE: GCN / MLP / B3 |
|---|---|---|
| repetition | 0.863 / 0.620 / 0.910 | 0.889 / 0.766 / 0.824 |
| unseen target | 0.650 / 0.521 / 0.677 | 0.594 / 0.626 / 0.626 |
| grouped unseen | 0.462 / 0.535 / 0.576 | 0.660 / 0.641 / 0.598 |

**Transfer, pooled:**

| | GCN | MLP_local | B3_GB |
|---|---|---|---|
| Top-1 | 0.431 | 0.509 | 0.557 |
| Top-3 | 0.661 | 0.701 | 0.685 |
| MRR | 0.566 | 0.626 | 0.643 |

**What the table says:**
- **Seen targets (repetition):** localization is good. The message-passing GCN leads on LARGE (0.846),
  where the larger graph gives neighbourhood structure something to use. The engineered-feature B3_GB
  leads on the 13-candidate SMALL network (0.847).
- **Unseen targets:**
  - Pooled Top-1 falls by 0.11 to 0.41 when the test targets are physical elements the model never saw
    fail. The largest drop is the GCN on LARGE (0.846 → 0.432).
  - Fold-to-fold sd rises to 0.09–0.17 (0.14–0.25 for grouped targets), so the fold mean is a coarse
    estimate. Which target lands in which fold matters a lot.
  - On LARGE unseen targets, the three learned models are within 0.08 Top-1 of each other, which is
    inside one fold sd.
- **Grouped unseen targets:**
  - On SMALL this is the hardest regime.
  - On LARGE it is not harder than the unseen-target split for GCN and MLP_local (0.524 and 0.510 against
    0.432 and 0.476 pooled); only B3_GB drops (0.441 against 0.507).
  - No model is clearly best: B3_GB leads on SMALL and GCN on LARGE, with a fold sd of 0.14–0.25.
- **Transfer SMALL → LARGE:**
  - B3_GB leads on Top-1 and MRR, and MLP_local on Top-3.
  - The GCN drops the most against its within-LARGE repetition score (0.846 → 0.431): its learned message
    passing is the most topology-specific.
  - Transfer is close to the within-LARGE *unseen-target* level (0.43–0.56 against 0.43–0.51 pooled), not
    to the repetition level.
- **Top-3 is not comparable across datasets:** with 13 candidates, Top-3 is a quarter of SMALL. B2_tomography
  reaches 0.931 Top-3 on SMALL with 0.158 Top-1.

## 4. Where the model rankings differ (fault family, target kind)

The full list is the "Where the leader changes" table in [`TABLES.md`](../../data/results/p8_report_v1/TABLES.md):
every group whose best learned model (pooled Top-1) differs from the overall leader of its regime and
dataset. The clearest patterns:

| regime · dataset | group | n win / n exp | GCN | MLP_local | B3_GB | reading |
|---|---|---|---|---|---|---|
| transfer | kind = switch | 105 / 35 | **0.429** | 0.025 | 0.419 | without message passing, MLP_local cannot place switch faults |
| transfer | family = NODE_FAILURE | 105 / 35 | **0.356** | 0.069 | 0.286 | same: node failures show on neighbours, not on the node |
| transfer | family = LINK_LOSS | 75 / 25 | 0.512 | **0.813** | 0.573 | loss is visible on the link's own counters; local features suffice |
| transfer | kind = host | 45 / 15 | **0.164** | 0.160 | 0.000 | every model struggles; B3_GB never places a host first |
| repetition · LARGE | family = LINK_FAILURE | 180 / 60 | 0.837 | 0.776 | **0.917** | B3_GB beats the overall leader (GCN) on link failures |
| unseen target · LARGE | kind = switch | 105 / 35 | 0.103 | **0.139** | 0.010 | unseen switches are close to unplaceable for every model |
| grouped unseen · LARGE | family = LINK_LOSS | 75 / 25 | 0.880 | 0.587 | **0.960** | B3_GB leads loss even with the structural group unseen |
| unseen / grouped · SMALL | family = LINK_LOSS | 36 / 12 | 0.000 | **0.817 / 0.839** | 0.056 / 0.000 | only MLP_local generalizes loss to unseen SMALL links |

**Two patterns stand out:**
- **In transfer, switch and node faults need neighbourhood information.** GCN, and B3_GB through its
  neighbourhood features, place them (0.42–0.43 Top-1 on switches); MLP_local does not (0.025).
  - Under the within-LARGE unseen-target split, switches are nearly unplaceable for every model (≤ 0.14),
    so no model has an advantage there.
- **Link-local degradations need less.** Loss and delay leave a signature on the link's own counters, and
  MLP_local leads them in several regimes:
  - LINK_LOSS in transfer and in both SMALL unseen splits;
  - LINK_DELAY in transfer, in the SMALL unseen splits and in LARGE grouped.
  - B3_GB still leads LINK_LOSS on LARGE grouped (0.960).

Groups below 30 windows are marked "(small)" in TABLES.md. Treat them, and every per-family figure above,
as indications: each is a handful of experiments.

## 5. Three worked examples

All three are recorded LARGE windows that are **known to contain a fault**. The replay starts from that
known incident; it does not detect one. Open them in the viewer (§6, path A) with
`viewer/p6_replay/index.html`.

### L40: verified raw-to-viewer inference (P7)

- **The window:** experiment `scn_20261202T001429Z_e6d6eb`, window w05. The standby uplink L40 (DSW-3 to
  SW-SERVICES) is down. It carried no data flow, so the only evidence is a few packets per second
  disappearing.
- **P7 recomputed this window end to end:**
  - input: the raw `icmp_probes.csv` and `port_window_deltas.csv` plus the topology;
  - pipeline: the existing G1+G2 feature code, then the recreated SMALL → LARGE B3_GB;
  - no label, scenario file or saved prediction is opened.
- **Result:** L40 is first with score 0.458651. The next 8 candidates tie at 0.344897, so the top-3 cutoff
  falls inside a tie with **6** more candidates.
- **Separate parity check:**
  - the 12 feature arrays equal the recorded export (**true**);
  - the computed scores differ from the saved v5 scores by at most **5.0e-07**, which is the 6-decimal
    rounding of the saved file;
  - the full candidate order is identical.
- **Viewer:** case 6, "Standby uplink, computed". The injected fault is attached to the bundle only after
  scoring, and *Reveal ground truth* changes no score.
- **What it shows:** the full chain from recorded telemetry to a ranked display works offline and
  reproduces the frozen benchmark for this window.

### L1 / L39: ambiguous evidence and model disagreement (P5 case A)

- **Why the evidence is ambiguous:**
  - L1 (DSW-1 to DSW-2) and L39 (DSW-2 to SW-SERVICES) lie in series on the path of the same 5 Mb/s flow;
    `p4_gnn_v4_audit/.../L1_L39.md` gives the per-direction rates.
  - When either one fails, both lose the flow, and the alternate links L3 and L40 gain it.
  - The structural set G1+G2 = {DSW-2, L1, L39}.
- **The three transferred models disagree on the L1 window:**
  - **GCN** ranks L39 first on all 5 seeds (per-seed ranks **1|1|1|1|1**);
  - **MLP_local** ranks L1 first on all 5 seeds (**1|1|1|1|1**);
  - **B3_GB** ranks L1 first (rank **1**).
- **P5 perturbations explain the split:**
  - MLP_local and B3_GB follow the small leftover rate on L39 (12 pkt/s here). Exchanging the L1 and L39
    measurements flips both of them to L39.
  - The GCN says L39 whatever that rate is. It ranks L39 first under every perturbation.
  - Reading: the GCN learned a structural prior on SMALL, and the local models read the measurement.
- **Viewer:** case 3, "Primary path traffic shift". The swap perturbation shows the flip, and is flagged
  realistic.
- **What it shows:** when the evidence cannot separate two elements, a model's top-1 is a tie-break, and
  the models break it differently. Showing the rankings side by side, with the evidence, is more honest
  than a single answer.

### DSW-3: a miss shared by all three transferred models (P5 case D)

- **The fault:** the standby core switch DSW-3 fails (NODE_FAILURE).
- **Why there is almost no evidence:**
  - no probe targets a switch, and DSW-3 carries no data flow in warm-up;
  - the only evidence is a loss of about 2 pkt/s on each of its 7 links.
- **On the 30 DSW-3 transfer windows (10 experiments), Top-1 is 0.000 for all three models:** GCN
  **0.000**, MLP_local **0.000**, B3_GB **0.000**.
- **On the P5 window, DSW-3 itself ranks low:** GCN **44** (seed-mean score), MLP_local **8**, B3_GB **54**.
- **What the models rank first:**
  - GCN and MLP_local put the core links L3 and L2 on top; they are in the structural set, but not the
    target.
  - B3_GB ties 14 links at the same top score: L6, L7, L11 and 11 more, all links from an access switch to a host.
- **Within LARGE:** with DSW-3 failures seen in training (repetition), the GCN reaches 0.840 on these
  windows. Under unseen-target splits every model scores 0, so the problem is unseen-target
  generalization, not only transfer.
- **Viewer:** case 5, "Faint loss on seven links". The perturbation that removes the 2 pkt/s loss leaves the
  ranking almost unchanged, which confirms there is no usable evidence.
- **What it shows:** a switch that carries no traffic and answers no probe is effectively invisible to
  G1+G2. This is a limit of the observations, not of a particular model.

## 6. Reproducibility

### Path A: open the bundled replay from a fresh clone (no Python, no data)

```powershell
git clone https://github.com/Bjibjihamza/smartmall-network-digital-twin.git
```
```powershell
Start-Process smartmall-network-digital-twin\viewer\p6_replay\index.html
```

- The viewer is static HTML and JavaScript, and its data are committed: `data/bundle.js` holds the five
  saved cases and `data/computed_bundle.js` the P7 computed case.
- It needs no server, network, Python, PyTorch or model.
- `#case=computed-1` opens the computed L40 case directly.

**Optional, on a clone with Python:**
- `python scripts/build_p8_report.py` regenerates the P8 tables byte for byte, using the standard library
  only.
- `python -m unittest tests.test_p8_report tests.test_p6_replay tests.test_p7_inference` checks the
  committed bundles. The tests that need raw data or the model skip.

**Verified on a fresh local clone of the commit that added this report:**
- the viewer renders all six cases from `file://` in headless Chrome, with the computed L40 top 3 and its
  tie note;
- the P8 tables regenerate byte for byte;
- the committed-output tests pass, and the pipeline tests skip as intended.

### Path B: regenerate P7 (local raw L40 telemetry, SMALL training export, pinned environment)

What a fresh clone does **not** contain:
- the raw experiment folder `data/raw/large_v1/scn_20261202T001429Z_e6d6eb/` (raw evidence lives in the
  external archive);
- the git-ignored feature exports;
- the model file.

1. **Environment:** Python 3.12.15 with [`envs/p7-inference.txt`](../../envs/p7-inference.txt) (numpy
   2.5.4, scikit-learn 1.9.1, scipy, joblib, threadpoolctl). PyTorch is not needed.
2. **Exports**, built from the committed processed datasets. The SMALL export is the training data; the
   LARGE export is used for verification only.
   ```powershell
   python scripts/export_graph_tensors.py data/processed/small_dataset_v2 --profile G1+G2
   ```
   ```powershell
   python scripts/export_graph_tensors.py data/processed/dataset-large-phase4c-final --profile G1+G2
   ```
3. **Raw telemetry:** copy the experiment folder from the archive to
   `data/raw/large_v1/scn_20261202T001429Z_e6d6eb/`. Inference reads only its `icmp_probes.csv` and
   `port_window_deltas.csv`.
4. **Model** (fit on SMALL, then verified against the 540 v5 windows), then inference, parity and bundle:
   ```powershell
   python scripts/p7_prepare_model.py
   ```
   ```powershell
   python scripts/run_p7_inference.py
   ```
5. **Check:** `git status` shows no change. Every regenerated P7 output, including the bundle, is
   byte-identical to the committed one.

**Verified on a fresh local clone of `76dce84`, the P7 commit; the P7 code is unchanged since then:**
- exports rebuilt from the committed processed data;
- raw L40 folder copied in;
- both scripts run;
- result:
  - the model verification passed (540 windows, max difference 5.0e-7, no rank mismatches);
  - the model SHA-256 was the same (`aca12e52…`);
  - `git status` was empty afterwards;
  - `torch` was never imported (checked in `sys.modules` after each script).

## 7. Limits

- **Localization only:** every number assumes a known active fault window. False alarms, detection delay
  and healthy windows are outside this report.
- **Emulated network:** two emulated topologies (Mininet, OVS) with injected faults and one background
  flow per experiment. The figures say nothing yet about production traffic.
- **Small per-group counts:** per-family and per-kind groups hold 9–60 experiments. Fold sd under the
  unseen-target splits is 0.12–0.25 Top-1.
- **Model scores are not probabilities:** GCN and MLP use a softmax over candidates, and B3_GB a
  per-candidate probability. Neither is calibrated as P(fault at this element).
- **P7 scope:** one experiment and one model, offline. GraphSAGE and deeper GCNs were not run.

## 8. Headline figures and their sources

`headline.json` holds the same rows; `tests/test_p8_report.py` re-reads each source and compares.

| id | figure | value | source | selector |
|---|---|---|---|---|
| H1 | LARGE repetition, GCN Top-1 (pooled) | **0.846** | `data/results/p8_report_v1/main_table.csv` | regime=repetition, dataset=LARGE, method=GCN, column=top1_pooled |
| H2 | LARGE repetition, B3_GB Top-1 (pooled) | **0.752** | `data/results/p8_report_v1/main_table.csv` | regime=repetition, dataset=LARGE, method=B3_GB, column=top1_pooled |
| H3 | SMALL repetition, B3_GB Top-1 (pooled) | **0.847** | `data/results/p8_report_v1/main_table.csv` | regime=repetition, dataset=SMALL, method=B3_GB, column=top1_pooled |
| H4 | LARGE unseen target, B3_GB Top-1 (pooled) | **0.507** | `data/results/p8_report_v1/main_table.csv` | regime=unseen target, dataset=LARGE, method=B3_GB, column=top1_pooled |
| H5 | LARGE unseen target, GCN Top-1 (pooled) | **0.432** | `data/results/p8_report_v1/main_table.csv` | regime=unseen target, dataset=LARGE, method=GCN, column=top1_pooled |
| H6 | LARGE grouped unseen target, GCN Top-1 (pooled) | **0.524** | `data/results/p8_report_v1/main_table.csv` | regime=grouped unseen target, dataset=LARGE, method=GCN, column=top1_pooled |
| H7 | SMALL grouped unseen target, B3_GB Top-1 (pooled) | **0.467** | `data/results/p8_report_v1/main_table.csv` | regime=grouped unseen target, dataset=SMALL, method=B3_GB, column=top1_pooled |
| H8 | Transfer, B3_GB Top-1 | **0.557** | `data/results/p8_report_v1/main_table.csv` | regime=SMALL -> LARGE transfer, dataset=SMALL -> LARGE, method=B3_GB, column=top1_pooled |
| H9 | Transfer, B3_GB MRR | **0.643** | `data/results/p8_report_v1/main_table.csv` | regime=SMALL -> LARGE transfer, dataset=SMALL -> LARGE, method=B3_GB, column=mrr_pooled |
| H10 | Transfer, MLP_local Top-3 | **0.701** | `data/results/p8_report_v1/main_table.csv` | regime=SMALL -> LARGE transfer, dataset=SMALL -> LARGE, method=MLP_local, column=top3_pooled |
| H11 | Transfer, GCN Top-1 | **0.431** | `data/results/p8_report_v1/main_table.csv` | regime=SMALL -> LARGE transfer, dataset=SMALL -> LARGE, method=GCN, column=top1_pooled |
| H12a | Transfer, DSW-3 windows, GCN Top-1 | **0.000** | `data/results/p4_transfer_v5/small_dataset_v2__to__dataset-large-phase4c-final/metrics.csv` | method=GCN, breakout=DSW-3, column=top1 |
| H12b | Transfer, DSW-3 windows, MLP_local Top-1 | **0.000** | `data/results/p4_transfer_v5/small_dataset_v2__to__dataset-large-phase4c-final/metrics.csv` | method=MLP_local, breakout=DSW-3, column=top1 |
| H12c | Transfer, DSW-3 windows, B3_GB Top-1 | **0.000** | `data/results/p4_transfer_v5/small_dataset_v2__to__dataset-large-phase4c-final/metrics.csv` | method=B3_GB, breakout=DSW-3, column=top1 |
| H13 | L1 window: GCN rank of L39 per seed | **1|1|1|1|1** | `data/results/p5_explain_v1/small_dataset_v2__to__dataset-large-phase4c-final/scores.csv` | case=A_L1_vs_L39, perturbation=none, method=GCN, column=L39_rank_per_seed |
| H14 | L1 window: MLP_local rank of L1 per seed | **1|1|1|1|1** | `data/results/p5_explain_v1/small_dataset_v2__to__dataset-large-phase4c-final/scores.csv` | case=A_L1_vs_L39, perturbation=none, method=MLP_local, column=L1_rank_per_seed |
| H15 | L1 window: B3_GB rank of L1 | **1** | `data/results/p5_explain_v1/small_dataset_v2__to__dataset-large-phase4c-final/scores.csv` | case=A_L1_vs_L39, perturbation=none, method=B3_GB, column=L1_rank_mean_prob |
| H16 | DSW-3 window: GCN rank of DSW-3 (seed-mean score) | **44** | `data/results/p5_explain_v1/small_dataset_v2__to__dataset-large-phase4c-final/scores.csv` | case=D_DSW-3_miss, perturbation=none, method=GCN, column=DSW-3_rank_mean_prob |
| H17 | DSW-3 window: MLP_local rank of DSW-3 (seed-mean score) | **8** | `data/results/p5_explain_v1/small_dataset_v2__to__dataset-large-phase4c-final/scores.csv` | case=D_DSW-3_miss, perturbation=none, method=MLP_local, column=DSW-3_rank_mean_prob |
| H18 | DSW-3 window: B3_GB rank of DSW-3 | **54** | `data/results/p5_explain_v1/small_dataset_v2__to__dataset-large-phase4c-final/scores.csv` | case=D_DSW-3_miss, perturbation=none, method=B3_GB, column=DSW-3_rank_mean_prob |
| H19 | P7 L40 window w05: computed B3_GB top candidate and score | **L40 0.458651** | `data/results/p7_inference_v1/inference.json` | selected_top3.rows[0] |
| H20 | P7 L40: candidates tied at the place-3 score beyond the top 3 | **6** | `data/results/p7_inference_v1/inference.json` | selected_top3.more_at_cutoff |
| H21 | P7 parity: max |computed - saved v5| over the saved windows | **5.0e-07** | `data/results/p7_inference_v1/parity.json` | max(scores_vs_v5.windows[].max_abs_score_diff) |
| H22 | P7 parity: features equal the recorded export (12 arrays) | **true** | `data/results/p7_inference_v1/parity.json` | features_vs_recorded_export.all_equal |
