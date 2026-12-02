# Graph AI — next-phase plan (data engineering, baselines, GNNs, Digital Twin)

**Purpose:** turn the validated SMALL and LARGE datasets into graph-learning experiments.

**Update (2026-12-02):** the LARGE campaign is no longer blocked. It ran on VMware and is
complete (225/225 accepted, 19/19 quality checks); the dataset is in
`data/processed/dataset-large-phase4c-final/` (see the
[production final report](../../data/validation/linux_migration/smartmallVX/production/final/README.md)).
The plan below was written before that; step 8 is now unblocked.

**Status:** this is a plan. No model has been trained, and no result below is a measurement of a
model.

## 0. What exists — status at a glance

| Item | Status | Evidence |
|---|---|---|
| SMALL dataset `small_dataset_v2` | **Validated** | 165 experiments, 1431 windows, 3 folds; quality checks PASS; rebuilds byte-identical (2026-11-30). `docs/small/SMALL_DATASET_CARD.md` |
| Leakage dictionary (`feature_dictionary.csv`) | **Validated**, with 2 inconsistencies to fix (§3) | |
| `src/smartmall/graph_loader.py` (per-window snapshots, masks, labels on request) | **Works** on SMALL (7 nodes, 6 edges) and on a LARGE pilot build (35 nodes, 43 edges) | checked 2026-11-30 |
| LARGE pilot evidence (Phase 3 pilot + 4B precheck) | **Validated, not a dataset** | 34 audited experiments, 306 windows, one repetition per condition. The builder runs (`--topology topologies/large.json`), but `strata_cover_all_folds` fails by design |
| LARGE dataset `dataset-large-phase4c-final` | **Validated** (2026-12-02) | 225 experiments (45 conditions × 5 replicates), 2,025 windows; 19/19 quality checks; 47 excluded attempts preserved. Built on VMware; rebuilt byte-identical on Windows from the archived evidence |
| Python ML stack (local `cenv`) | numpy, pandas, scikit-learn, torch, networkx present; **torch_geometric absent** | |
| Baselines, GNNs, Digital Twin UI | **Not started** | |

## 1. Datasets and schemas

**SMALL (`data/processed/small_dataset_v2`)**
- **Topology:** a tree. DSW-1 connects to SW-ADM and SW-COM; there are 4 hosts. 7 nodes, 6 links,
  12 interfaces, 6 probe pairs.
- **Tables, all keyed by `experiment_id` and `window_id`:**
  - `pair_window` (ICMP per host pair);
  - `interface_window` (counter deltas, state, queue per interface);
  - `flow_window` (iperf3 receiver);
  - `labels_window` (ground truth only);
  - `experiments` (conditions, fold);
  - `graph_schema.json` (node and edge index).
- **Protocols:**
  - `small_scenario_v2` (147 experiments, 9 windows each: 3 healthy, 3 failed, 3 recovered);
  - `small_link_v1` (18 experiments, sequential probes, no tc/flow telemetry, variable window
    length). Mix the two only with the protocol as a covariate.
- **Window classes:**
  - NONE 981 (healthy and recovered windows of every run, plus NONE runs);
  - LINK_FAILURE 198, NODE_FAILURE 90, SWITCH_BLACKHOLE 54, LINK_DELAY 45, LINK_LOSS 36,
    LINK_BANDWIDTH 27;
  - 450 windows with an active fault.

**LARGE pilot (built on demand, never committed as a dataset)**
- **Topology:** 35 nodes and 43 links; RSTP with 9 blocked links; 36 probe pairs; 86
  interfaces; 5 named flows.
- **Scale:** 34 experiments, 306 windows (84 with an active fault).
- **Use:** pipeline and shape tests, and qualitative checks. Per-class counts are 9–21 windows,
  so **no metric from it may be reported as a result**.

## 2. Graph construction

**Per-window snapshot (exists):** `load_snapshots()` produces:
- `x_node`: 6 features — the probe reachable fraction, route-unreachable fraction, mean RTT,
  loss, and total rx and tx;
- `x_edge`: 2 ends × 8 counters;
- a mask for every value, since a missing value is not encoded as zero information;
- `edge_index` taken from `graph_schema.json`.

**Planned changes (ready to implement):**
1. **Feature profiles**, chosen explicitly and recorded with every result:
   - `G1` (probes only);
   - `G1+G2` (plus passive counters, the **primary** profile);
   - `G1+G2+G3` (operational indicators, an **upper bound / leakage reference only**).

   Keep today's loader output under a named profile `legacy_v2`, so nothing that already
   exists changes.
2. **Link-as-node incidence graph.** Each link becomes a node, connected to its two endpoint
   nodes. Edge features become node features, and link localisation becomes node scoring.
   This also avoids needing edge-feature convolutions, which PyG would otherwise provide.
3. **Healthy-baseline deltas (causal).** Each feature is expressed relative to the mean of the
   same experiment's **earlier** windows only, never the failed or recovered ones. This is what a
   monitoring system that knows "recent normal" would see. NONE experiments get the same
   treatment.
4. **Temporal sequences.** An experiment is a sequence of 9 snapshots.
   - **Caution:** the fault always starts at position 4, so absolute position is a label proxy.
   - **Remedy:** sequence models see causal sliding contexts of variable length, with no
     position index. They are scored per window.

## 3. Labels and leakage

**Tasks**
- **T1 detection:** is a fault active in this window?
- **T2 classification:** `fault_family`, 7 classes including NONE.
- **T3 localisation:** `fault_target` as a node or link, scored by ranking.
- **T4 severity (optional):** regression of `param_*`, on degradations only.

**Observability-aware evaluation**

Some faults are physically invisible to a given channel:
- on SMALL: a non-binding capacity cap;
- on LARGE: standby links, DSW-3, and equal-length reroutes.

So each window gets an `observable_{G1,G2}` flag, derived from
`scripts/analyze_large_pilot.py`'s channel analysis (ported to SMALL). Metrics are reported on
all windows **and** on observable windows. A model is never credited with detecting an
invisible fault, and it is not blamed for missing one either.

**Ambiguity**

Some targets produce identical signatures, for example host failure against its access-link
failure (`campaign_design.ambiguity_classes`). Localisation is therefore scored by
**ambiguity-set accuracy** as well as exact top-1/top-k.

**Leakage register (must hold in every experiment)**

| Source | Risk | Rule |
|---|---|---|
| `admin_up`, `carrier`, `oper_up` | They reveal the injection mechanism: on SMALL, 288/288 targets are recovered exactly | G3 only, never primary |
| `route_unreachable`, `probe_status` | The source host's own interface is down, which is the same mechanism. **The SMALL dictionary marks it `yes`, and the loader uses it by default** | Reclassify as G3, for consistency with LARGE Phase 4B |
| `qdisc_drops_delta` (and backlog/overlimits) | Includes netem's *injected* loss on the target link; **marked `yes` on SMALL** | Reclassify as G3; report a G2+qdisc ablation separately |
| `duration_s` | A timing artefact, not a network observation | not a feature |
| `window_id`, timestamps, sequence position | They encode the phase | identifiers only (§2.4) |
| `offered_mbps` | An experimental condition | only in a declared "known-load" setting |
| Baseline normalisation over the whole run | Uses failed and recovered windows | causal only (§2.3) |
| Windows of one experiment split across train and test | Near-duplicate leakage | split by experiment (already enforced) |
| Node identity (one-hot index) | Memorises the positions of targets | no node IDs; structural features only, and ablate |

## 4. Splits

| Split | Definition | Measures | Status |
|---|---|---|---|
| S1 repetition-out | existing folds 1–3: same conditions, other repetition | repeatability (optimistic) | ready |
| S2 condition-out | hold out parameter levels and loads (e.g. delay 20 ms, loss 5 %) | generalisation across severity | ready to implement |
| S3 target-out | hold out fault targets; only for scoring models (T3 as node/link scoring) | localisation of unseen positions | ready (SMALL has 13 targets) |
| S4 topology transfer | train on SMALL, test on LARGE | structural generalisation | **depends on the LARGE dataset** |

Every split manifest is written as a file (experiment_id → fold) and hashed. All results are
reported as mean ± std over folds, per family, and per observability class.

## 5. Baselines (implement before any GNN)

1. **B0 rules (no learning):** an unreachable pair, an RTT shift ≥ 2 ms against the healthy
   baseline, or ICMP loss → G1 alarm. A rate change of ≥ max(0.5 Mb/s, 20 %) → G2 alarm. These
   are the Phase 4B channel definitions.
2. **B1 tabular per window:** logistic regression, random forest and gradient boosting
   (scikit-learn) on aggregated snapshot features (counts, max shifts, rate-change statistics),
   for T1 and T2.
3. **B2 classical localisation:**
   - **Boolean network tomography:** intersect the forwarding paths of failed probe pairs, then
     subtract the paths of healthy pairs. It uses the known tree (SMALL) or the RSTP tree (LARGE,
     via `l2safety.predict_tree`). This is a strong, explainable baseline.
   - **Per-link anomaly ranking:** z-scores against the causal healthy baseline.
4. **B3 graph-free local model:** per-node and per-link classifier on the node's own features
   plus hand-built neighbour aggregates. It is the "GNN without learned message passing"
   control; a GNN must beat it to justify itself.

## 6. GNN models (after the baselines)

- **Implementation:** plain PyTorch with a dense or normalised adjacency. The graphs have at most
  35 nodes (78 nodes in the incidence form), so a dependency on torch_geometric is not needed
  for this phase.
- **GCN:** 2–3 layers on the incidence graph. Node and link scoring heads cover T3; mean/max
  pooling plus an MLP covers T1 and T2.
- **GraphSAGE:** mean aggregator, 2–3 layers, same heads. Its inductive form suits S3, and S4
  later.
- **Temporal extension:** a GRU over the per-snapshot graph embeddings, under the causal-context
  rule (§2.4). Start only after the static models are evaluated.
- **Protocol:**
  - fixed seeds, 5 seeds × folds;
  - early stopping on a validation fold carved from the *training* experiments;
  - a class-weighted loss, since NONE is 69 % of windows;
  - the same feature profile and split for baselines and GNNs.
- **Acceptance:** a claim that "the GNN helps" needs it to beat B2 and B3 on S3 under the
  G1+G2 profile, with the difference outside the fold-to-fold spread.

## 7. Digital Twin preparation

1. **Data contract:** snapshot JSON = topology (`graph_schema.json`), per-window node and link
   state, probe matrix, RSTP tree (LARGE: blocked links), ground truth (kept separate), and
   model scores (later).
2. **Replay viewer (static HTML first):**
   - a topology layout (`scripts/visualize_topology.py` already lays out the graph);
   - per-window overlays: link utilisation, probe status, blocked links;
   - an incident panel: injected fault against detected / localised;
   - a timeline across the 9 windows.
3. **Live mode:** stream from the runner's window loop. This depends on a stable measurement
   environment, so it comes later.

## 8. Roadmap

| Step | Content | Depends on | Status |
|---|---|---|---|
| 1 | Feature profiles G1, G1+G2, G1+G2+G3 and `legacy_v2` in `graph_loader`; reclassify `route_unreachable`/`qdisc_*` as G3 in a v3 dictionary (v2 untouched); tests | — | ready |
| 2 | Incidence graph, causal baseline deltas, tensor export (numpy/torch), split manifests S1–S3 | 1 | ready |
| 3 | Port the observability and ambiguity analysis to SMALL (per-window flags) | 1 | ready |
| 4 | Baselines B0–B3 on SMALL; evaluation harness (metrics §3/§6, per family and observability) | 2, 3 | ready |
| 5 | GCN and GraphSAGE on SMALL, S1 and S3 | 4 | ready after 4 |
| 6 | LARGE pilot as a pipeline smoke test (shapes, runtime, qualitative); no metrics reported | 2 | ready |
| 7 | Replay viewer prototype (SMALL, then LARGE pilot) | 2 | ready |
| 8 | LARGE dataset build, LARGE training/evaluation, S4 SMALL→LARGE, RSTP-aware tomography | LARGE campaign (done) | **ready** |

**Expectations, stated plainly**
- SMALL is a 7-node tree with 165 experiments. It is enough to build and debug the whole
  pipeline and to compare methods under strict splits, but not to claim general GNN
  superiority. Results on SMALL are likely dominated by the reachability pattern, which
  tomography handles well.
- The scientific case for GNNs (redundant paths, rerouting, partial observability) mainly
  depends on the LARGE dataset.
