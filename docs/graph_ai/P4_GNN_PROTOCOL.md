# P4 GNN benchmark on SMALL: comparison protocol (contract `p4-gnn-v3`)

**Status:** frozen on 2026-12-03, before any GCN or local-MLP outer-test score was computed.
Machine-readable version: [`configs/p4_gnn_small.json`](../../configs/p4_gnn_small.json).
- **Runner:** `scripts/run_p4_gnn.py`
- **Models:** `src/smartmall/gnn.py`

## What stays frozen

**Earlier contracts and runs are read only.** Neither contract `p4-baselines-v1` nor
[`p4-baselines-v2`](P4_LOCATION_SPLITS_PROTOCOL.md) is edited, and neither are their runs under
`data/results/p4_baselines/` and `data/results/p4_baselines_v2/`.

**Pinned files.** The v3 config pins by SHA-256:
- the v1 and v2 configs;
- the v2 runner;
- the v1 S1 run manifest;
- the three v2 run manifests.

Before starting, the runner checks every pinned hash and every file hash listed in the v2
manifests, and stops if any differs.

**What v3 reuses unchanged:**
- **Folds:** the v2 `folds()` function, imported rather than copied, with the same outer folds,
  inner folds and partition checks.
- **Ranking:** the 13 export candidates and the pessimistic tie policy (`benchmark.py`).
- **B3_GB and B2_tomography:** read from the v2 `per_sample_scores.csv`, not retrained. Their
  ranks are recomputed from the stored scores as a consistency check.

## Data and splits

The only profile is recorded G1+G2 (`data/interim/graph_tensors/small_dataset_v2/G1_G2__recorded`).
The ambiguity set is `set_device_G1G2`.

| Split | Role |
|---|---|
| `S1_repetition` | reference: every target is seen in training |
| `S3_location` | unseen physical targets |
| `S3_grouped_G1G2` | stricter sensitivity check: targets that share a G1+G2 structural set are held out together |

## Node input (shared by both models)

Each window becomes one node tensor of shape `[13, 39]`, one row per candidate (devices, then
links). The rows are built from the export's deltas and delta masks only; labels are never read.

| Block | Width | Content |
|---|---|---|
| kind | 3 | one-hot switch / host / link |
| own device | 5 + 5 | standardized device deltas and masks (zero on link rows) |
| own link | 4 + 4 | standardized link deltas and masks (zero on device rows) |
| incident interface ends | 6 + 6 + 6 | for each end feature, over the node's interface ends: the mean of the observed standardized deltas, their largest absolute value, and the fraction observed |

**Standardization.** Each feature is standardized with the mean and standard deviation of its
observed values in the fitting samples only:
- the inner training set during selection;
- the outer training set for the final fit.

A standard deviation below 1e-9 becomes 1. Masked entries are set to 0.

## Models

Both models have the same architecture. Each candidate gets one logit:

```
x -> Linear(39, h) -> ReLU -> L blocks [ h <- h + Dropout(ReLU(Linear(h, h)(P h))) ] -> Linear(h, 1)
```

| Model | `P` | Meaning |
|---|---|---|
| **GCN** | `A_hat = D^-1/2 (A + I) D^-1/2` of the physical incidence graph (device ↔ link per interface, `graph/edge_index.npy`) | one message-passing hop per block; two blocks reach device ↔ device and link ↔ link |
| **MLP_local** | identity | each candidate is scored from its own row only |

**What the two models share:**
- the same input tensor and candidates;
- the same kind encoding;
- the same parameter count for a given `L` and `h`;
- the same loss: softmax cross-entropy over the 13 candidate logits, on the active training
  windows only, unweighted;
- the same budget:
  - Adam, learning rate 0.01, 300 full-batch epochs;
  - h = 32, dropout 0.1;
  - no early stopping.

**Grid:** layers `L ∈ {1, 2, 3}` × weight decay `∈ {1e-4, 1e-2}`, 6 points per model. Detection is
not trained or reported in v3.

**Seeds:**
- Selection uses seeds {0, 1, 2}.
- The final outer fit uses seeds {0, 1, 2, 3, 4}.

**Determinism:** every fit runs on CPU in float64 with deterministic algorithms and seed-fixed
dropout. The run is reproducible bit for bit on the same machine and library versions.

## Selection (inner folds only)

1. **Inner MRR.** For each model, split and outer fold, each grid point is scored by its inner MRR:
   1. pool the MRR over that outer fold's inner validation sets (active windows, pessimistic ties);
   2. average it over the 3 selection seeds.
2. **Pick.** The highest inner MRR wins. A tie goes to the first grid point in grid order (layers,
   then weight decay).
3. **Refit.** The selected point is refitted on the whole outer training set once per outer seed.

No outer test window is used for selection, standardization or stopping.

## Kind-only prior `K0_kind`

The prior is fitted on each outer training fold:

1. Let `n_k` be the number of active training windows whose target has kind `k` (switch, host, link).
2. Let `N_k` be the number of candidates of that kind (SMALL: switch 3, host 4, link 6).
3. Every candidate of kind `k` scores `n_k / N_k`.

That score is the expected per-candidate count if the training windows of a kind were spread
evenly over its candidates. Dividing by `N_k` matters on SMALL: links make up half of the
candidates, so the raw kind frequency would favour links partly because there are more of them.

**Exact Top-1 is 0 by construction.** All candidates of one kind tie, and every kind has more than
one candidate. Under the pessimistic tie policy, the prior's exact Top-1 is therefore 0. Its
information shows in:
- **MRR:** the true target ranks at most `N_k` when its kind is the prior's favoured one;
- **kind hit:** every top-tied candidate has the target's kind.

## Comparison and reporting

**Who is compared, on which windows.** GCN, MLP_local, B3_GB and K0_kind are scored on the same
active G1+G2 test windows of each split and outer fold. The runner checks this by sample index.
B2_tomography (`pair_G1`, per-pair input) has its own table and is never ranked against them.

**Per window:**
- **GCN and MLP_local:** Top-1 and Top-3 indicators and the reciprocal rank, averaged over the 5
  outer seeds. The seed standard deviation of the fold Top-1 and MRR is reported.
- **Every method:**
  - ambiguity-set hit;
  - kind hit;
  - top-is-link: every top-tied candidate is a link.

**Breakouts**, each with its own n:

| Breakout | Windows |
|---|---|
| all_active | every active test window (headline) |
| kind_switch / kind_host / kind_link | by target kind |
| mixed_host_link | `set_device_G1G2` holds at least one host and at least one link |
| ambiguous / unambiguous | structural set larger than 1 / of size 1 |
| family_absent | fault family with no experiment in that fold's outer training (SMALL: `LINK_BANDWIDTH` in `S3_location` fold 1 and `S3_grouped_G1G2` fold 2) |

**Paired differences.** For each split, fold and breakout, GCN is compared with MLP_local, B3_GB
and K0_kind on the same windows:
- the mean ΔTop-1 and ΔRR over windows;
- the number of windows whose RR is better, equal or worse.

**Outputs:** `data/results/p4_gnn_v3/small_dataset_v2/`. The runner writes:
- `per_sample_scores.csv`
- `window_metrics.csv`
- `fold_metrics.csv`
- `paired.csv`
- `selection.csv`
- `training.csv`
- `run_manifest.json`
- `RESULTS.md`

## Out of scope

GraphSAGE and other GNN variants, LARGE, the G1 and G1+G2+G3 profiles, S2, detection, family
classification.
