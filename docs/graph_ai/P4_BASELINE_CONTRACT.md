# P4 baseline benchmark contract (SMALL, S1)

**Status:** frozen on 2026-12-02, before any outer-test score was computed. The machine-readable
version is [`configs/p4_baselines_small_S1.json`](../../configs/p4_baselines_small_S1.json); the
runner records its SHA-256 in every result manifest. Changing any rule below means a new contract
version and a new run, never an edit of this one.

During development, the runner was only executed with `--inner-only`, which fits and scores inner
folds and never touches an outer test fold.

## Data

| Item | Value |
|---|---|
| Dataset | `small_dataset_v2` (165 experiments) |
| Samples | 954 exported windows (after the reference prefix): 450 active, 54 in NONE experiments, 450 recovered windows of fault experiments |
| Primary profile | `G1+G2`, recorded availability (`data/interim/graph_tensors/small_dataset_v2/G1_G2__recorded`) |
| Ping-only comparison | `G1`, recorded availability (`.../G1__recorded`) |
| Outer split | `S1_repetition`, 3 folds of 55 experiments (`data/splits/small_dataset_v2/splits.csv`) |
| Inner folds | `data/eval_meta/small_dataset_v2/inner_validation.csv`: 2 per outer fold, each holding out one repetition of the outer-training experiments |
| Candidates | the 13 graph nodes in export-manifest order (7 devices, 6 links), scored by every method for every sample |

## What may be fitted, and on what

Everything learned (scalers, z-score scales, model weights, hyperparameters, alarm thresholds,
boosting iterations) uses the outer-training experiments only, and selection uses only the
assigned inner folds:

1. For each configuration in the grid, fit on each inner fold's `inner_train` experiments and
   predict its `inner_val` experiments. The pooled out-of-fold predictions cover every
   outer-training experiment once.
2. Choose the configuration by pooled inner **average precision** (detection) or pooled inner
   **MRR** (localization). Ties go to the first configuration in grid order.
3. Choose the alarm threshold on the pooled inner scores of that configuration by maximising
   Youden J (recall minus false-alert rate on all no-fault samples). Ties go to the highest
   threshold.
4. Refit that configuration on all outer-training experiments, score the outer test fold, and
   apply the inner threshold.

No model uses an internal random validation split. Boosting has no internal early stopping; its
iteration count is a grid value chosen in step 2. Seed 0 everywhere.

## Metrics

**Localization** (every active sample, no observability filter):
- Rank of the true target with a **pessimistic tie policy**: rank = 1 + the number of other
  candidates whose score is ≥ the target's score. Scores are rounded to 9 decimals first. A method
  that ties the target with others gets no credit for the tie.
- Exact **Top-1**, **Top-3** and **MRR** (mean of 1/rank).

**Reported separately, never folded into the numbers above:**
- **Ambiguity-set hit**: every candidate tied at the top score is in the experiment's structural
  set (`experiment_eval.csv`: `set_device_G1G2` for G1+G2, `set_device_G1` for G1, `set_pair_G1`
  for tomography).
- **Threshold-rule coverage**: the share of active samples flagged `observable_marginal` in
  `sample_eval_<profile>.csv`, with Top-1/Top-3/MRR restricted to that subset.

**Detection** (positive = `y_fault_active`):
- recall on active samples;
- false-alert rate on **NONE** samples (every sample of a NONE experiment) and, separately, on
  **recovered** samples (recovered-phase windows of fault experiments);
- precision.

Each metric is reported per outer fold and as mean ± std over the 3 folds, with the sample counts
of every fold. Per-sample scores for all 13 candidates are written so that any number can be
recomputed.

## Methods and their inputs

| Method | Input | Learned |
|---|---|---|
| **B0 rules** | export deltas. G1: host reach decrease, loss increase, RTT increase ≥ 2 ms. G1+G2 adds an interface-end rate change ≥ max(0.5 Mb/s, 20 %). Candidate score = number of rule hits on its own values | nothing |
| **B1 tabular** (LR, RF, GB) | export deltas. Detection: permutation-invariant window aggregates. Localization: the flattened window (every delta and mask in graph order, so candidate identity is implicit), 13-way classifier on active samples | weights, hyperparameters, threshold |
| **B2 z-score** | export deltas. z = delta / sqrt(std² + unit²), std from no-fault training samples, unit = fixed tolerance per feature. Candidate score = max \|z\| over its own values | scales, threshold |
| **B2 tomography** | **not the exports**: normalized per-pair probe outcomes from `pair_window.csv` (`route_unreachable` counts as no reply) and the unique forwarding paths of the SMALL tree (`graph_schema.json`). A pair is bad if its reply is lost, its effective loss rises, or its RTT rises ≥ 2 ms against its reference mean. Candidate score = bad paths through it − good paths through it | nothing |
| **B3 local** (LR, GB) | export deltas, one row per (sample, candidate) with shared weights and no candidate identity: kind one-hot, own values and masks, interface-end aggregates, incidence-neighbour and same-kind 2-hop aggregates, window maxima over hosts. Detection = max candidate probability | weights, hyperparameters, threshold |

Tomography sees per-pair outcomes, which the exports aggregate away per device. It is therefore
reported in its own table, as a pair-level G1 reference, and not ranked against the
same-input methods.

## Out of scope for this contract

GNN training, the LARGE dataset, the S2 and S3 splits, family-classification (T2) metrics, and
the G1+G2+G3 profile.
