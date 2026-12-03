# P7 v1: offline inference from recorded telemetry (contract `p7-offline-inference-v1`)

One recorded LARGE experiment, scored end to end by one model: the raw probe and port-counter files of
`scn_20261202T001429Z_e6d6eb` go through the existing G1+G2 feature and graph pipeline, then the recreated
SMALL → LARGE **B3_GB** model scores all 78 candidates. The result appears in the P6 viewer as a sixth case,
labelled **Computed from recorded telemetry**, next to the five saved cases.

- **Config:** [`configs/p7_inference_v1.json`](../../configs/p7_inference_v1.json).
- **Model preparation:** `scripts/p7_prepare_model.py`.
- **Inference, parity and bundle:** `scripts/run_p7_inference.py`, with the label-free core in
  `src/smartmall/inference.py`.
- **Results:** `data/results/p7_inference_v1/` (`model_manifest.json`, `computed_scores.csv`,
  `inference.json`, `parity.json`).
- **Viewer bundle:** `viewer/p6_replay/data/computed_bundle.{json,js}` and `computed_bundle_manifest.json`.
- **Tests:** `tests/test_p7_inference.py`, plus the computed-case test in `tests/js/p6_logic.test.js`.
- **Screenshots:** [`p7_screens/`](p7_screens/).

**Scope:** offline fault ranking for one recorded experiment. There is no live collection and no detection:
the window is known to be a fault window, and the model ranks the candidates.

## Commands

Prepare the model once. This takes about 10 s and needs the SMALL and LARGE G1+G2 exports in
`data/interim/graph_tensors/`:

```powershell
conda run -n cenv python scripts/p7_prepare_model.py
```

Run inference, the parity check and the bundle. This takes about 3 s and needs the raw experiment folder in
`data/raw/large_v1/`:

```powershell
conda run -n cenv python scripts/run_p7_inference.py
```

Open the viewer; the computed case is button 6:

```powershell
Start-Process "viewer\p6_replay\index.html#case=computed-1"
```

**Label-free run on any folder:** this runs stage 1 only, on a folder that holds just `icmp_probes.csv`
and `port_window_deltas.csv`:

```powershell
conda run -n cenv python scripts/run_p7_inference.py --raw <folder> --out <out> --stage <tmp> --infer-only
```

## 1. Model preparation

- **Same fit as `p4-transfer-v5`:**
  - estimator: `HistGradientBoostingClassifier`;
  - parameters selected in v5 (`selection.csv`): learning rate 0.05, max depth 3, 200 iterations;
  - fixed settings: no early stopping, balanced class weights, v1 seed 0;
  - training data: the B3 candidate rows of every SMALL window (12,402 rows × 61 features).
- **No fitted preprocessing:** B3 candidate rows are fixed functions of the G1+G2 deltas and masks, with no
  scaler and no statistics fitted on data.
- **Pins:** the v5 transfer contract and run manifest are pinned by SHA-256, and every v5 output file is
  checked against that manifest.
- **Verification**, the only place the preparation reads frozen predictions:
  - the recreated model scores the whole recorded LARGE export;
  - over all **540** v5 windows: max |score difference| **5.0e-7**, which is the 6-decimal rounding of
    the saved CSV, and **0** target-rank mismatches;
  - on the selected L40 window, the full candidate order is identical.
- **Saved:**
  - `data/interim/p7_model/b3_gb_small_to_large.pkl` (git-ignored, 240 KB);
  - `model_manifest.json`, which records the parameters, the training-row hashes, the input and code
    hashes, Python 3.12.15, numpy 2.5.4, scikit-learn 1.9.1, the model SHA-256 and the verification.
  - Inference refuses to unpickle a file whose hash differs.
- **Reproducible:** a second preparation run writes a byte-identical manifest and model hash.

## 2. Inference (label-free)

| step | code | reads |
|---|---|---|
| raw rows | `inference.pair_rows`, `inference.interface_rows` (the arithmetic of `dataset.convert_v2`, G1+G2 columns only) | `icmp_probes.csv`, `port_window_deltas.csv` |
| one-experiment dataset | `inference.stage`: `graph_schema.json` from `dataset.graph_schema`, `pair_window.csv`, `interface_window.csv`, `experiments.csv` with the protocol only | `topologies/large.json` |
| features | `graph_export.build_features` (G1+G2, availability `recorded`, baseline `reference_prefix_mean`), cast as the exporter stores them | the staged folder |
| warm-up | the first 3 windows (w01–w03) are the reference, a protocol constant; w04–w09 are scored | — |
| candidate rows | `run_p4_baselines.b3_candidate` | — |
| scores | the saved model, after its hash check | model and manifest |

**Never read during inference:**
- `incident.json`, which holds the scenario, phases and injector evidence;
- `tc_samples.csv`, whose `cfg_*` columns are the impairment configuration;
- the port up/down state columns;
- audits, `labels_window.csv`, the recorded export and every saved prediction.

**How this is tested:** the inference runs on a copy that holds only the two telemetry files while every
file access is recorded. The recorder shows the two raw files, the topology, the config, the model and its
manifest, and the stage's own outputs. Nothing else from the project was opened.

**Selected window w05, B3_GB** (pessimistic ranks; ties at 9 decimals):

| # | candidate | model score | rank |
|---|---|---|---|
| 1 | L40 | 0.458651 | 1 |
| 2 | L8 | 0.344897 | 9 (tie ×8) |
| 3 | L11 | 0.344897 | 9 (tie ×8) |

The top-3 cutoff falls inside a tie: 6 more candidates share the place-3 score, so 8 links sit at rank 9.

## 3. Parity check (separate stage)

`parity.json` compares the computed result with the frozen results. It is written after inference and
feeds nothing back into the scores.

- **Features vs the recorded LARGE export:**
  - graph, feature names and windows are equal;
  - all 12 arrays (`X`, `M`, `D`, `MD` × device, interface end, link) are **bit-identical** for the six
    scored windows.
- **Scores vs saved v5 B3_GB:** v5 saved active windows only, so w04, w05 and w06 are compared.
  - Max |difference|: 5.0e-7, 5.0e-7 and 4.8e-7.
  - Same target rank (1).
  - Same full candidate order at the 6-decimal precision of the saved file.
  - The recovered windows w07–w09 have no v5 row to compare with.

## 4. Computed replay in the viewer

- **Separate bundle:** `computed_bundle.js` sets `window.P6_COMPUTED`. `app.js` appends its case to the five
  saved P6 cases and leaves them unchanged; without the file, the viewer shows the saved cases only.
- **How the computed case is marked:**
  - a teal dashed case button "6 Standby uplink, computed";
  - a provenance banner: label, model hash, files read, warm-up windows, and the parity summary marked as
    a separate check;
  - the panel headers read "computed top 3" and "computed rank · score";
  - only the B3_GB tab exists, because no other model was run.
- **The injected fault is attached last:** the bundle stage reads `labels_window.csv` and the G1+G2
  structural set only after `computed_scores.csv` is written. It records that file's SHA-256 under
  `scored_before_labels`, and keeps the fault in its own `ground_truth` section.
- **Reveal ground truth stays display-only:** the computed ranking panel is identical before and after the
  reveal (Chrome test), and the node test shows the ranking view is unchanged without `ground_truth`. The
  revealed box adds the computed rank of the injected target, which is 1.
- **Telemetry and states** of the computed case equal those of saved case 1. It is the same window, now
  rebuilt from raw files.

## Tests

| test | checks |
|---|---|
| `Committed` | model manifest (parameters, versions, 540-window verification, artifact hash); scores file complete for 6 windows × 78 candidates and free of label words; top 3 with ties, with ranks and tie sizes recomputed from the written scores; parity record; bundle top 3 equals the inference, truth kept apart, telemetry equals saved case 1; the inference module never names a label source |
| `Pipeline` | **label removal:** a two-file raw copy with every file access recorded gives byte-identical `computed_scores.csv` and `inference.json`, and opens no label, incident, export or prediction file. **Rerun:** the whole pipeline reproduces all seven outputs byte for byte |
| `Rendering` (Chrome) | computed case renders from `file://`; reveal leaves its ranking panel unchanged; only the B3_GB tab exists; the cutoff tie is reported; the five saved cases stay |
| node | `methodsOf` limits the computed case to B3_GB; full ranking, cutoff tie of 6; ranking view independent of the ground truth |

## Limits

- **One experiment, one window displayed, one model.** The other five P6 cases and the GCN and MLP keep
  their saved scores.
- **Offline only:** the raw files are a finished recording. A live run would need a collector that writes
  the same two files and a warm-up period.
- **The model file is pickled scikit-learn:** it is tied to the recorded library versions and is not
  committed. `p7_prepare_model.py` rebuilds it deterministically.
