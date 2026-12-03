# P4 transfer SMALL → LARGE: protocol (contract `p4-transfer-v5-small-to-large`)

**Status:** frozen on 2026-12-03, before any transfer score on LARGE was computed.
- Machine-readable version: [`configs/p4_transfer_small_large.json`](../../configs/p4_transfer_small_large.json).
- Runner: `scripts/run_p4_transfer.py`.
- Helpers: `src/smartmall/transfer.py`.

## Question

Can models trained only on SMALL (13 candidates) rank the 78 LARGE candidates on recorded G1+G2
data? The models are the GCN, the matched local MLP and B3_GB.

## What stays frozen

The runner checks every pinned file by SHA-256 and stops if any of them changed:
- **SMALL v3:** config, model code and run manifest.
- **LARGE v4:** config, protocol, runner and run manifest (see `P4_GNN_LARGE_RESULTS.md`).
- **v1 code:** baseline runner and benchmark code.
- **Result files:** every file listed in the v3 and v4 run manifests.

**Models are reused unchanged:**
- The GCN and local MLP come from `src/smartmall/gnn.py`, with the same architecture, budget
  (Adam, lr 0.01, 300 epochs, h = 32, dropout 0.1) and grid (layers {1, 2, 3} × weight decay
  {1e-4, 1e-2}).
- B3_GB is the v1 implementation, with its GB grid and the v1 `select()`.

**New code in `src/smartmall/transfer.py`:**
- **Standardization:** applies standardization statistics fitted on one dataset to another. With
  statistics from the same dataset, it reproduces `gnn.node_tensor` exactly (tested).
- **Training and scoring:** trains a CandidateNet with one propagation operator and scores with
  another. With the same operator, it reproduces `gnn.fit_predict` exactly (tested).

## Isolation: what may touch LARGE

| Used for fitting or selection | Allowed? |
|---|---|
| SMALL features and labels (all 165 experiments) | yes |
| LARGE labels, LARGE results (v4) | **no** (scoring only, after all fits) |
| LARGE dataset-wide statistics (means, stds, quantiles) | **no** |
| LARGE per-experiment warm-up | only inside the existing export deltas: value minus the mean of the experiment's own 3 known-normal warm-up windows |
| LARGE graph structure (incidence, `A_hat`) | yes, to apply the GCN; it is structure, not data |

**How isolation is enforced:**
- LARGE model inputs are built from a copy of the export with every label field removed, so reading
  a label raises an error.
- LARGE labels are read only after all scores exist.

## Compatibility checks (run before fitting, recorded in the manifest)

1. **Same pipeline.** Both exports have the same format, profile, availability policy, baseline
   policy and exporter code hashes.
2. **Same features.** The feature names match in the same order (device 5, interface end 6, link 4),
   with the same units in `feature_dictionary_v3`:
   - Mb/s, pkt/s, packets, ms, % and 0..1;
   - the link summaries are min/max over the two ends of rx+tx pps and Mbps.
3. **Same masks.** Masks are booleans meaning "value recorded AND warm-up reference available"
   (same exporter).
4. **Same kind codes.** Switch 0, host 1, link 2.
5. **Same input width, no identity.**
   - 39 node features for the GCN and MLP; the same B3 row width.
   - No column encodes a candidate identity or index.
6. **All 78 candidates are ranked.** For each method, scores on a randomly relabelled LARGE graph
   equal the relabelled original scores (permutation equivariance). This shows the models rank all
   78 candidates without target IDs.

## Fault families

**All six fault families occur in both datasets**, with the same family/kind pairs:
- links: LINK_BANDWIDTH, LINK_DELAY, LINK_FAILURE and LINK_LOSS;
- NODE_FAILURE on hosts and on switches;
- SWITCH_BLACKHOLE on switches.

All 540 LARGE active windows are therefore scored. The runner recomputes this set and stops if any
LARGE active family is missing from SMALL training.

## Fitting on SMALL

**Selection folds:**
- The 5 outer folds of SMALL `S3_grouped_G1G2`. Each fold holds out a whole structural ambiguity
  group.
- They are the closest SMALL proxy for devices never seen in training, which is what transfer is.

**GCN and MLP_local:**
- Each grid point is fitted on 4 folds and validated on the fifth, with seeds {0, 1, 2}.
- Standardization is fitted on the fitting part only.
- The selected config has the highest pooled validation MRR, averaged over seeds. Ties go to the
  first grid point.

**B3_GB:** the v1 `select()` on the same 5 folds (localization MRR). Its detection threshold is
recorded but not used, since every method is evaluated as a ranking.

**Final fit:**
- The selected config is refitted on all SMALL windows.
- GCN and MLP_local use seeds {0, 1, 2, 3, 4}; B3_GB uses the v1 seed.
- Standardization comes from all SMALL fitting samples.
- The GCN is trained with SMALL's `A_hat` and applied with LARGE's `A_hat`.

**K0_kind (floor):** n_k comes from the SMALL active targets; N_k is the number of LARGE candidates of
kind k.

## Evaluation on LARGE

**Windows and metrics:** exact Top-1, Top-3 and MRR (pessimistic ties) on the same 540 active
windows, with counts.

**Breakouts:**
- `all_active`;
- each fault family;
- `kind_switch` / `kind_host` / `kind_link`;
- `mixed_host_link`, `ambiguous` / `unambiguous`;
- `ping_missed_rate_flagged`;
- `DSW-3`, which is NODE_FAILURE:DSW-3 and SWITCH_BLACKHOLE:DSW-3, both pooled and separately.

**Paired comparisons:** GCN − MLP_local and GCN − B3_GB (and GCN − K0_kind) on the same windows, per
breakout. Each gives ΔTop-1 and ΔMRR, plus the number of windows whose reciprocal rank is better,
equal or worse.

**Reference:** the frozen within-LARGE v4 results, read from their saved window metrics on the same
windows. They are reported per split, pooled over folds, in a separate table. They are never mixed
into the transfer numbers.

**Output:** `data/results/p4_transfer_v5/small_dataset_v2__to__dataset-large-phase4c-final/`, with
`RESULTS.md` and `run_manifest.json`.

## Out of scope

GraphSAGE, deeper GCNs or a new grid, fine-tuning on LARGE, the G1 and G1+G2+G3 profiles, detection,
family classification.
