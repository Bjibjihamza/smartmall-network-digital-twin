# `data/`: SmartMall results and evidence catalogue

The repository keeps **results only**:

| Path | Content | Written by |
|---|---|---|
| `processed/small_dataset_v2/` | **Validated SMALL dataset**: 165 experiments, 1,431 windows. See `docs/small/SMALL_DATASET_CARD.md` | `scripts/build_small_dataset.py` |
| `processed/dataset-large-phase4c-final/` | **Validated LARGE dataset**: 225 experiments, 2,025 windows, 19/19 quality checks. See `report.md` inside and the [production final report](validation/linux_migration/smartmallVX/production/final/README.md) | `scripts/build_small_dataset.py --topology topologies/large.json` |
| `processed/*/feature_dictionary_v3.csv` | v2 dictionary plus explicit feature groups (G1/G2/G3) and the P3 step 1 reclassifications; the v2 file is unchanged | `scripts/build_feature_dictionary_v3.py` |
| `splits/<dataset>/` | Experiment-level split manifests S1 repetition, S2 severity, S3 location, with coverage report `SPLITS_REPORT.md` | `scripts/build_split_manifests.py` |
| `splits/<dataset>/S3_grouped_G1G2/` | Separate outer split: S3 with targets that share an official G1+G2 structural set held out together | `scripts/build_eval_meta.py` |
| `eval_meta/<dataset>/` | Evaluation metadata, never a model input: rule-based observability per sample (G1, G1+G2), structural candidate sets per experiment, empirical similarity, inner-validation assignments, `EVAL_REPORT.md` | `scripts/build_eval_meta.py` |
| `results/p4_baselines/<dataset>/<split>/` | P4 baseline results (B0–B3) under contract `p4-baselines-v1` (`docs/graph_ai/P4_BASELINE_CONTRACT.md`): per-sample scores, per-fold metrics, inner selections, `RESULTS.md`, `run_manifest.json` with input/code hashes | `scripts/run_p4_baselines.py` |
| `results/p4_baselines_v2/<dataset>/<split>/` | P4 baselines under contract `p4-baselines-v2` (`docs/graph_ai/P4_LOCATION_SPLITS_PROTOCOL.md`): S1, S3_location, S3_grouped_G1G2 with the F0_freq prior, breakouts, scorability, `COMPARISON.md`; the v1 S1 run is left untouched and reproduced exactly | `scripts/run_p4_location.py` |
| `results/p4_gnn_v3/<dataset>/` | P4 GNN benchmark under contract `p4-gnn-v3` (`docs/graph_ai/P4_GNN_PROTOCOL.md`): plain-PyTorch GCN vs matched local MLP vs B3_GB (v2 rows) vs the K0_kind prior on recorded G1+G2, S1 / S3_location / S3_grouped_G1G2; per-window metrics, breakouts, paired differences, `RESULTS.md`, `run_manifest.json`; the v1 and v2 runs are read only | `scripts/run_p4_gnn.py` |
| `results/p4_gnn_v3_audit/<dataset>/` | Diagnostic audit of SMALL v3 `S3_grouped_G1G2` outer fold 1 from saved predictions (by target and seed, inner-validation vs outer-test target groups, selection gap); the v3 results are read only | `scripts/audit_small_grouped_fold1.py` |
| `results/p4_gnn_v4_large/<dataset>/` | LARGE within-topology GNN benchmark under contract `p4-gnn-v4-large` (`docs/graph_ai/P4_GNN_LARGE_PROTOCOL.md`): GCN, local MLP, B3_GB, K0_kind on recorded G1+G2, S1 / S3_location / S3_grouped_G1G2 (5 folds), paired differences, per-target results, packet-rate ablation; job checkpoints in `interim/p4_dev/gnn_v4_large/`. Frozen; interpretation notes in `docs/graph_ai/P4_GNN_LARGE_RESULTS.md` | `scripts/run_p4_gnn_large.py` |
| `results/p4_gnn_v4_audit/<dataset>/` | Read-only audit of L1/L39 traffic direction in LARGE from saved telemetry, export deltas and saved v4 predictions | `scripts/audit_large_l1_l39.py` |
| `results/p4_transfer_v5/<source>__to__<target>/` | SMALL → LARGE transfer under contract `p4-transfer-v5-small-to-large` (`docs/graph_ai/P4_TRANSFER_PROTOCOL.md`): GCN, local MLP, B3_GB, K0_kind fitted and selected on SMALL only, scored on every LARGE active window, with compatibility and permutation checks, paired differences by family and kind, and the frozen within-LARGE v4 results as a separate reference | `scripts/run_p4_transfer.py` |
| `results/p5_explain_v1/<source>__to__<target>/` | P5 explainability cases under contract `p5-explain-cases-v1` (`docs/graph_ai/P5_EXPLAIN_CASES.md`): transferred models recreated and verified against the saved v5 scores, measured inputs, rankings under evidence perturbations with realism flags, injected fault read after scoring, `CASES.md` | `scripts/run_p5_explain.py` |
| `results/p7_inference_v1/` | P7 offline inference under contract `p7-offline-inference-v1` (`docs/graph_ai/P7_INFERENCE.md`): model manifest of the recreated B3_GB (verified on the 540 v5 windows), scores of all 78 candidates for the six post-warm-up windows of one recorded experiment computed from its raw telemetry, parity with the recorded export and v5. The model file itself stays in git-ignored `interim/p7_model/` | `scripts/p7_prepare_model.py`, `scripts/run_p7_inference.py` |
| `results/p8_report_v1/` | P8 final tables under contract `p8-final-report-v1` (`docs/graph_ai/P8_FINAL_REPORT.md`): main comparison (repetition, unseen target, grouped unseen target, SMALL -> LARGE transfer; fold mean ± sd and pooled, window and experiment counts), family / target-kind breakdown with leader changes, the report's headline figures with their sources, SHA-256 of every input | `scripts/build_p8_report.py` |
| `results/large_dataset_review_v1/` | LARGE dataset review under contract `large-dataset-review-v1` (`docs/large/LARGE_DATASET_REVIEW.md`): target coverage by kind, probe-invisible conditions and ambiguity groups, flow and family balance, pooled Top-1 / Top-3 / set hit by split, method and breakout; SHA-256 of every input | `scripts/build_large_dataset_review.py` |
| `validation/` | Validation and production evidence summaries (reports, checks, analyses, checksums) for each LARGE phase and environment | phase scripts and operators |
| `catalog/small_v1_inventory.csv` | Role of every raw experiment folder (dataset, pilot, smoke test, failed run…) | `scripts/catalog_small_data.py` |
| `catalog/SHA256SUMS` | SHA-256 of every evidence file (raw, campaigns, audits, processed) | `scripts/catalog_small_data.py` |

## Experimental evidence (external archive)

The raw measurements and their provenance are kept **outside git** in an archive with the same
relative layout. Its location is `$SMARTMALL_ARCHIVE`, otherwise the sibling folder `../smartmall-data-archive`.

| Archive path | Content | Mutable? |
|---|---|---|
| `data/raw/small_v1/<experiment>/` | Raw measurements, one folder per experiment (telemetry CSVs, iperf3 JSON, `incident.json` ground truth, `topology.json`, `runner_log.txt`). 1,925 files, about 37 MB | **never** |
| `data/campaigns/<campaign_id>/` | `config.json`, `manifest.json` (seed, run order, per-run seed, source SHA-256, collection-time verdicts), `summary.csv`, `audits_at_collection/` (**original** verdicts, including the original FAILs) | never |
| `data/audits/` | Collection-time audits and versioned re-audits `v_<auditor-sha12>/` | new folder per auditor version |
| `docs/history/` | v1-era reports of the legacy scripts | never |

All scripts and tests accept repository-relative paths such as `data/raw/small_v1/<exp>` and look
them up in the repository first, then in the archive (`src/smartmall/paths.py`). Check that the
archive is complete and unchanged with:

```powershell
conda run -n cenv python scripts/catalog_small_data.py --verify
```

`data/raw/`, `data/campaigns/` and `data/audits/` are git-ignored. New collections are written there
locally. Move them to the same paths in the archive, then re-run `scripts/catalog_small_data.py`.

## Experiment roles (`catalog/small_v1_inventory.csv`)

| Role | Count | Meaning |
|---|---:|---|
| `dataset` | 165 | 147 v2 runs (campaigns B, C, D full) + 18 v1 link-failure runs. They make up the validated dataset |
| `pilot` | 21 | Stage B, C and D pilot campaigns (single repetition; B pilot 1 predates the alignment fix) |
| `smoke_test` | 1 | First v2 smoke run (`scn_20261125T153343Z_19d369`), outside any campaign |
| `historical_v1_development` | 8 | Early v1 link-failure runs from before the repeatability campaigns |
| `failed_run` | 1 | `exp_20261125T133614Z_119124` (v1 run that failed, kept as evidence) |
| `stage_a_verification` / `stage_a_failed_attempt` | 3 / 3 | iperf3 receiver verification (Stage A) |
| `historical_pilot` | 1 | Pre-existing background-load pilot (client-side iperf3 only) |
| `design_evidence` | 1 | Probe of iperf3 behaviour across link faults |

## Notes

- **Pilot audits were overwritten early on**: for the B pilot campaigns, the collection-time files in
  `data/audits/` were overwritten by re-audits before audit versioning existed. Their collection-time
  verdicts are in each campaign's `manifest.json`. All later campaigns also keep `audits_at_collection/`.
- **Transient outputs**: use `data/interim/` (git-ignored) or a temporary directory, for example
  `--raw-root /tmp/smoke` for `scripts/run_small_scenario.py`.
- **Training tensors** are regenerated, not committed: `scripts/export_graph_tensors.py` writes them to
  `data/interim/graph_tensors/<dataset>/<profile>__<availability>/`; a repeated export is byte-identical.
- **Line endings**: `.gitattributes` keeps `data/**` byte-exact (`-text`).
