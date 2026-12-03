# P4 GNN benchmark on LARGE, within topology: protocol (contract `p4-gnn-v4-large`)

**Status:** frozen on 2026-12-03, before any LARGE outer-test score was computed.
Machine-readable version: [`configs/p4_gnn_large.json`](../../configs/p4_gnn_large.json).
Runner: `scripts/run_p4_gnn_large.py`.

**Within topology:** every model is trained, selected and tested on LARGE
(`dataset-large-phase4c-final`) only. Nothing is transferred from SMALL.

## What stays frozen

**SMALL v3 is read only.** That covers its config, protocol, runner, model code and run manifest.
The v4 config pins all of them by SHA-256. The runner stops if any of them changes, or if any
result file listed in the v3 run manifest changes.

**Model code is reused unchanged.** `src/smartmall/gnn.py` provides the GCN, the local MLP, the
node input and the kind prior exactly as they were frozen.

**B3_GB comes from the frozen v1 runner.** Its features, model, grid and inner selection are
imported from `scripts/run_p4_baselines.py`, along with the export loader. Inside the imported
module object, the runner points the data paths (`DATASET`, `EVAL`) at LARGE. The file itself is
not edited, and its hash is checked.

## Data and folds

**Data:** recorded G1+G2 export (`data/interim/graph_tensors/dataset-large-phase4c-final/G1_G2__recorded`).
- 225 experiments and 1350 windows, of which 540 are active.
- Ambiguity set: `set_device_G1G2`.

**Splits:** LARGE's existing manifests.
- `S1_repetition` and `S3_location` come from `data/splits/dataset-large-phase4c-final/splits.csv`.
- `S3_grouped_G1G2` comes from its own `splits.csv`.

Each split has **5 outer folds**.

**Inner folds:** 4 per outer fold, from `data/eval_meta/dataset-large-phase4c-final/inner_validation.csv`.
The S3 modes are `holdout_group` and `repetition_for_none`. The fold logic is the v2 `folds()`
with the dataset as a parameter. On SMALL it must return exactly the v2 folds; this is tested.

**Inner folds only:** selection, standardization and B3 fitting use only the assigned inner folds.
No outer test window is used for any of them.

## Changes needed for the 78-candidate graph

| Item | SMALL v3 | LARGE v4 |
|---|---|---|
| candidates | 13 (7 devices, 6 links) | 78: 35 devices (11 switches, 24 hosts) and 43 links |
| interfaces | 12 | 86 |
| node input | 39-wide rows | unchanged: same blocks, same standardization within the fitting samples |
| graph operator | `A_hat` of the incidence graph | same formula on the LARGE incidence graph (redundant core links, so it has cycles) |
| GCN depth grid | layers {1, 2, 3} | unchanged: at most 3 incidence hops, so on LARGE the GCN still sees only a local neighbourhood |
| kind prior `N_k` | switch 3, host 4, link 6 | switch 11, host 24, link 43 |
| selection seeds | {0, 1, 2} | **{0}**: one float64 fit takes about 44 s on LARGE versus about 2 s on SMALL |
| outer seeds | {0, 1, 2, 3, 4} | unchanged |
| B3_GB | frozen v2 rows | frozen v1 B3_GB run on LARGE (no LARGE baseline run existed) |
| pair-level reference | B2_tomography | **none**: the frozen tomography code requires a tree, and LARGE has cycles; it is not modified |
| execution | one process | one worker process per (split, outer fold, method) job, 1 torch thread each, with a checkpoint per job |

**Execution does not change results.** Every fit is seeded and deterministic, so the outcome does
not depend on the number of workers.

**Unchanged from SMALL v3:**
- model architecture, loss and budget (Adam, lr 0.01, 300 epochs, h = 32, dropout 0.1);
- grid and selection rule: highest inner MRR, with ties going to the first grid point;
- outer refit with 5 seeds;
- pessimistic tie policy and metrics.

## Methods

| Method | Input | Fitted on |
|---|---|---|
| GCN | shared node tensor, `P = A_hat` | active outer-training windows |
| MLP_local | the same node tensor, `P = I` | the same |
| B3_GB | v1 per-candidate rows | every outer-training window (v1 rule) |
| K0_kind | none (`n_k / N_k`) | outer-training targets |

## Reporting

**Headline:** exact Top-1, Top-3 and MRR on all active windows (pessimistic ties). Reported per
fold and as mean ± std over the 5 folds.

**Paired comparisons:** GCN − MLP_local and GCN − B3_GB (and GCN − K0_kind) on the same windows,
by fold and breakout. Each comparison gives ΔTop-1 and ΔMRR, plus the number of windows whose
reciprocal rank is better, equal or worse.

**Breakouts:**

| Breakout | Windows |
|---|---|
| as in v3 | `all_active`, `kind_switch` / `kind_host` / `kind_link`, `mixed_host_link`, `ambiguous` / `unambiguous`, `family_absent` |
| `ping_missed_rate_flagged` | the G1 marginal rules miss the window (`sample_eval_G1` `observable_marginal` = 0) while the G2 interface-rate rule fires (`g2_rate` = 1) |
| `rules_missed_pps_silenced` | the G1+G2 marginal rules miss the window, but an interface's packet rate fell to 0 (`pps_silenced_interfaces` > 0) |
| `L1_link_failure`, `L10_link_failure`, `L40_link_failure` | the target checks below |

**Target checks:**

- **L1 (rerouting).** After an L1 failure, traffic moves to L3, L39 and L40. On some runs RSTP
  flooding also changes rates on other links (`experiment_eval` predicted vs observed flow links).
  For each method the report gives the rank of L1 and the most frequent top candidates on
  LINK_FAILURE:L1 windows. This shows whether the models blame the rerouted links.
- **L10 and L40 (packet-rate evidence).** The marginal rules cannot detect these redundant core
  links (structural set of 16), yet their interfaces show a packet rate of 0. They are answered by
  the ablation below.

**Packet-rate ablation (diagnostic, never a headline number):**
- **Removed inputs:** `rx_pps`, `tx_pps`, `end_pps_min` and `end_pps_max` are marked unobserved
  (value 0, mask 0) in every window.
- **Refit:** GCN, MLP_local and B3_GB are refitted with the configuration selected on full inputs
  and the same seeds. There is no reselection.
- **Reported on:** `all_active`, L10, L40, `rules_missed_pps_silenced` and
  `ping_missed_rate_flagged`, as full → no-pps.

**Per target:** per split, method and target, pooled over folds.

**Outputs:** `data/results/p4_gnn_v4_large/dataset-large-phase4c-final/`, with `RESULTS.md` and
`run_manifest.json`. Job checkpoints go to `data/interim/p4_dev/gnn_v4_large/`.

## Out of scope

GraphSAGE, SMALL → LARGE transfer, the G1 and G1+G2+G3 profiles, S2, detection, family
classification.
