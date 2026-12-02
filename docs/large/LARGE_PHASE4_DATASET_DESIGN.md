# LARGE Phase 4A — Dataset campaign design

**Status: DESIGN ONLY.** The campaign below is specified, machine-readable
(`configs/large_phase4_dataset.json`), and validated by dry run and by an offline design check
(`scripts/check_large_campaign_design.py`). **No experiment of this campaign has been executed.**

**Summary**
- **Matrix:** 45 experimental conditions × 5 independent repetitions = **225 runs**, in 5
  tranches. Each tranche is one complete replicate (45 runs, about 82.5 min).
- **Estimates:** about **6.9 h** of emulation and about **172 MB** of raw evidence. 2,025
  windows, 72,900 probe rows and 174,150 interface-window rows.
- **Traffic:** 5 named flows in different regions. Every degraded link is on its flow's path.
- **Probes:** the 36-pair `access_coverage` set is kept. For every fault family it identifies
  exactly as many fault targets as all 276 host pairs would. What it cannot see, no host probe
  can see.
- **Observability is planned, not discovered afterwards:**
  - 7 fault conditions (35 runs) are predicted to be *invisible to probes*;
  - 3 condition pairs are *indistinguishable by probes*;
  - 2 conditions are *marginal* (+2 ms).

  The predictions come from an RSTP tree predictor. It reproduces all 60 trees measured in
  Phases 2–3, and its observability classes agree with all 24 measured Phase 3 experiments.

---

## 1. Scenario inventory and rationale

**Sources**
- Fault mechanisms, applicability and exclusions:
  [`LARGE_PHASE3_PILOT_VALIDATION.md`](LARGE_PHASE3_PILOT_VALIDATION.md) (24 pilot runs).
- Forwarding and timing: [`LARGE_PHASE2_EMULATION_VALIDATION.md`](LARGE_PHASE2_EMULATION_VALIDATION.md).
- Observability predictions: `src/smartmall/campaign_design.py`, using
  `l2safety.predict_tree` (RSTP 802.1D-2004 priority vectors with the configured priorities and
  path costs).

The predictor's validation is in `data/validation/large_phase4/`:
- **Trees:** it predicted the measured blocked and down sets of all 60 trees recorded in Phases 2–3
  (8 distinct conditions: start-up, L9, L10 and L1 down, DSW-2 and SW-RETAIL-A failed, black hole,
  degradations).
- **Observability:** the class predicted from each incident agrees with the measured class for
  24/24 Phase 3 experiments (`phase3_prediction_check.json`).

**Families** (condition = fault, target, parameters, flow, load):

| Family | Conditions (runs) | Targets and intensity | Why |
|---|---|---|---|
| healthy | 9 (45) | idle; every flow at 5 Mb/s; F1–F3 at 40 Mb/s | controls for every flow and load that a fault condition uses |
| link_failure_reroute | 6 (30) | DSW-1 uplinks L9, L4; DSW-2 uplinks L39, L24, L14; distribution L1 | RSTP rerouting; different detour lengths (+2 ms, +4 ms, 0 ms) |
| link_failure_standby | 2 (10) | blocked L10, L40 | real failure, no service effect |
| access_link_failure | 4 (20) | L11 (flow source), L28 (local flow target), L43, L8 | host isolation; paired with host failures |
| switch_failure | 4 (20) | DSW-2 (transit), DSW-3 (standby only), SW-RETAIL-A, SW-SECURITY | rerouted vs. isolating switch failures |
| host_failure | 3 (15) | SRV-MONITOR, PRINTER-ADM, PC-SHOP-02 | first host failures on LARGE; paired with access links L43 and L8 |
| silent_switch | 3 (15) | black hole DSW-2, SW-SECURITY, DSW-3 | control plane alive, data plane dead; SW-SECURITY paired with its node failure |
| latency | 5 (25) | L39 +10 and +40 ms; L1, L28, L29 +20 ms | uplink, distribution and access links; two intensities |
| packet_loss | 5 (25) | L39 2 %, L14 5 %, L29 5 % (inter-switch, ≤ validated 5 %); L28 5 %, L42 20 % (access) | random loss without control-plane side effects |
| congestion | 3 (15) | access caps L28 and L42 at 10 Mb/s, L6 at 20 Mb/s, under 40 Mb/s | genuine congestion: offered load > cap on the flow's own path |
| capacity_not_binding | 1 (5) | L42 cap 50 Mb/s under 5 Mb/s | a configured fault with no possible effect |

**Excluded, with reasons** (enforced by the design check):

| Excluded | Reason |
|---|---|
| Inter-switch loss > 5 % | BPDUs are dropped too. At 50 % the tree moved during the fault (Phase 3). 20 % is backed by one run only, and its expected age-out risk per run is up to a few percent. It is not assumed safe |
| Congestion on inter-switch links | tail drop hit BPDUs and moved the tree (Phase 3) |
| Node failure or black hole of the root DSW-1 | root re-election has never been measured. It is predicted (DSW-2 becomes root), but not validated; it is a candidate for a later applicability run |
| Faults on L3 (DSW-1–DSW-3) | active, but it carries no host traffic on this tree. A probe-invisible link is already represented by L10/L40 |
| Loads > 40 Mb/s | Phase 2 measured small loss at 80 Mb/s when healthy; not needed for congestion |

**Not invented, not inflated.** Each condition answers a specific question listed in the
`study` field of the config. No condition is a copy of another condition with a different name.
The design check rejects duplicates. Equivalent targets, such as the nine blocked links, are
represented by two members, not all nine.

## 2. Traffic and probe configurations

**Flows.** Named and reproducible; one flow per experiment. Each fault uses the flow that
exercises its target, as verified by the design check through the measured-tree flow path.

| Flow | Source → target | Region | Path (healthy tree) | Runs |
|---|---|---|---|---:|
| F1 | PC-SHOP-01 → SRV-WEB | retail-A → services | L11, L9, L1, L39, L42 | 90 |
| F2 | CAMERA-01 → NVR-01 | security, local | L26, L28 | 40 |
| F3 | PC-SHOP-03 → PC-ADM-01 | retail-B → admin | L16, L14, L1, L4, L6 | 35 |
| F4 | CAMERA-02 → SRV-MONITOR | security → services | L27, L24, L39, L43 | 30 |
| F5 | HVAC-CONTROLLER → PC-ADM-02 | IoT → admin | L33, L29, L4, L7 | 25 |
| — | idle control | — | — | 5 |

**Loads.**
- 5 Mb/s background for every fault, as in Phase 3, plus a 0 Mb/s idle control.
- 40 Mb/s where congestion is studied: the caps of 10 and 20 Mb/s then bind by 4× and 2×.
- Every load and flow used by a fault condition has a healthy control at the same load and flow.

F1 dominates (40 %) because the services and DSW-2 region it crosses hosts most of the studied
links. All other regions are covered.

**Degradations always exercise their target.** For every `LINK_DELAY`, `LINK_LOSS` and
`LINK_BANDWIDTH` condition, the flow's path crosses the target (`flow_relation =
flow_impaired`); the design check fails otherwise. Every reroute condition's flow is on the
failed path (`flow_on_failed_path`), so the audit's `rerouted` check applies.

**Probe strategy.** The probes stay as they are: deterministic `access_coverage`, 36 of 276
pairs, 3 echoes at 0.2 s intervals per pair and window. Offline evaluation, with targets grouped
by identical predicted probe signature:

| Family | Targets | Distinguishable classes with 36 pairs | with all 276 pairs |
|---|---:|---:|---:|
| LINK_FAILURE | 43 | 34 | 34 |
| NODE_FAILURE | 35 | 35 | 35 |
| SWITCH_BLACKHOLE | 11 | 11 | 11 |
| LINK_DELAY (+20 ms) | 43 | 34 | 34 |

The remaining ambiguity is topological. In each family, the only multi-target group is the
blocked links L2, L5, L10, L15, L20, L25, L30, L35, L40, plus L3. None of them carries host
traffic, so no host-to-host probe can see a fault there, whatever the probe set.

Adding probes would multiply ICMP cost (36 → 276 concurrent pings per window). The Phase 2
sampling budget showed that is unnecessary, and it would add no identifiability. A different
observation channel would: interface telemetry, or a hypothetical probe sourced on a switch.
That is outside the host-probe schema and is not proposed.

The 36 pairs are identical in every experiment (consistent schema: 324 probe rows per experiment).

## 3. Observability and labeling strategy

**Predicted probe observability per condition.** The design check records it per condition
(`data/validation/large_phase4/design_check.json`). Classes:
- `probe_disruption`: some probe pair has no path.
- `probe_visible`: a delay, loss or congestion symptom, or a reroute of 4 ms or more, on some pair.
- `probe_marginal`: the only symptom is a reroute of +2 ms. That is at the 2 ms threshold the
  auditor uses, and close to RTT jitter.
- `probe_invisible`: nothing the probes can see.

| Predicted class | Fault conditions (runs) | Members |
|---|---|---|
| probe_disruption | 11 (55) | access-link failures (4), host failures (3), SW-RETAIL-A and SW-SECURITY failure, black holes DSW-2 and SW-SECURITY |
| probe_visible | 16 (80) | delay (5), loss (5), congestion (3), L14/L24/L39 failure (+4 ms on 2 pairs) |
| probe_marginal | 2 (10) | L9, L4 failure (+2 ms; L4 also −2 ms on other pairs) |
| probe_invisible | 7 (35) | blocked L10, L40; L1 failure and DSW-2 failure (equal-length detour); DSW-3 failure and black hole (standby-only switch); L42 cap not binding |
| healthy | 9 (45) | controls |

**Probe-ambiguity pairs.** Conditions with identical predicted probe signatures:
- **NODE_FAILURE SW-SECURITY ≡ SWITCH_BLACKHOLE SW-SECURITY.** Both cut the same 8 pairs. They
  differ only in interface state: carrier is lost on node failure and kept on a black hole.
- **LINK_FAILURE L43 ≡ NODE_FAILURE SRV-MONITOR**, and **LINK_FAILURE L8 ≡ NODE_FAILURE
  PRINTER-ADM.** The host is isolated either way. They differ only on the switch side: the
  switch port goes admin-down on link failure, but keeps admin-up with no carrier on host
  failure.
- **All 7 probe-invisible faults**, with each other and with `NONE`.

These are kept deliberately. They make the dataset suitable for measuring what each feature
group can and cannot separate. **They must not be reported as localisable from probes.**

**Labels**: ground truth, written only to `incident.json` and the labels tables, never to
feature tables.

| Label group | Content | Source |
|---|---|---|
| Injected fault | family, parameters, target, target kind, injection/restoration timestamps, `condition_id`, `flow_id` | campaign config, injector |
| Actual physical/logical effect | interfaces actually down or impaired (injector read-back), tc configuration per window (ground truth columns) | `injector_evidence`, `tc_samples.csv` |
| Forwarding | measured tree per window (root, forwarding, blocked, down), every tree change with timestamp, BPDU counters | `rstp_timeline`, `rstp_*_phase`, `bpdu_stats` |
| Expected effect | disrupted and impaired probe pairs (declared tree), flow relation, predicted probe observability, ambiguity group | `expected`, design check |
| Observed effect | unreachable pairs, per-pair path-delay shift and ICMP loss, receiver goodput and loss, measured observability class | audit `observed_effects`, `analyze_large_pilot.py` |
| Recovery | time to all-pairs reachability, tree restored before RECOVERED, restoration transients | `recovery`, `recovery.rstp` |

Observed-effect labels are computed from the same measurements as the features. They are for
stratifying and analysing results, and they are never targets in the primary tasks.

## 4. Exact campaign matrix

The full matrix is `configs/large_phase4_dataset.json`. Expanded with seed `2026112901` it gives
225 runs and 45 conditions, each with a stable `condition_id` (`c_` + SHA-256 of
fault/target/parameters/flow/load). The full shuffled order with each run's condition and flow
is in `data/validation/large_phase4/dry_run_full.txt`.

The per-condition table is in `design_check.json`. Its key columns are: family, target role,
flow and load, flow relation, expected disrupted / impaired / rerouted pairs, predicted RTT
shift, predicted failed-phase tree, predicted observability.

| # | Condition | Role | Flow @ load | Expected disrupted / impaired / rerouted pairs | Predicted |
|---:|---|---|---|---|---|
| 1 | NONE | — | — @0 | 0/0/0 | healthy |
| 2–9 | NONE | — | F1–F3 @5, @40; F4, F5 @5 | 0/0/0 | healthy |
| 10 | LINK_FAILURE L9 | active uplink | F1 @5 | 0/0/7 (+2 ms) | marginal |
| 11 | LINK_FAILURE L4 | active uplink | F3 @5 | 0/0/7 (±2 ms) | marginal |
| 12 | LINK_FAILURE L39 | active uplink | F1 @5 | 0/0/2 (+4 ms) | visible |
| 13 | LINK_FAILURE L24 | active uplink | F4 @5 | 0/0/2 (+4 ms) | visible |
| 14 | LINK_FAILURE L14 | active uplink | F3 @5 | 0/0/2 (+4 ms) | visible |
| 15 | LINK_FAILURE L1 | distribution | F1 @5 | 0/0/0 (equal length) | invisible |
| 16–17 | LINK_FAILURE L10, L40 | blocked | F1, F4 @5 | 0/0/0 | invisible |
| 18–21 | LINK_FAILURE L11, L28, L43, L8 | access | F1, F2, F4, F5 @5 | 3/0/0 each | disruption |
| 22 | NODE_FAILURE DSW-2 | switch (transit) | F1 @5 | 0/0/0 (equal length) | invisible |
| 23 | NODE_FAILURE DSW-3 | switch (standby) | F1 @5 | 0/0/0 | invisible |
| 24–25 | NODE_FAILURE SW-RETAIL-A, SW-SECURITY | access switch | F1, F2 @5 | 8/0/0 | disruption |
| 26–28 | NODE_FAILURE SRV-MONITOR, PRINTER-ADM, PC-SHOP-02 | host | F4, F5, F1 @5 | 3/0/0 | disruption |
| 29 | SWITCH_BLACKHOLE DSW-2 | switch | F1 @5 | 18/0/0 | disruption |
| 30 | SWITCH_BLACKHOLE SW-SECURITY | access switch | F2 @5 | 8/0/0 | disruption |
| 31 | SWITCH_BLACKHOLE DSW-3 | switch (standby) | F1 @5 | 0/0/0 | invisible |
| 32–33 | LINK_DELAY L39 +10, +40 ms | uplink | F1 @5 | 0/7/0 | visible |
| 34 | LINK_DELAY L1 +20 ms | distribution | F3 @5 | 0/15/0 | visible |
| 35 | LINK_DELAY L28 +20 ms | access | F2 @5 | 0/3/0 | visible |
| 36 | LINK_DELAY L29 +20 ms | uplink | F5 @5 | 0/7/0 | visible |
| 37 | LINK_LOSS L39 2 % | uplink | F4 @5 | 0/7/0 | visible |
| 38–39 | LINK_LOSS L14 5 %, L29 5 % | uplink | F3, F5 @5 | 0/7/0 | visible |
| 40 | LINK_LOSS L28 5 % | access | F2 @5 | 0/3/0 | visible |
| 41 | LINK_LOSS L42 20 % | access | F1 @5 | 0/3/0 | visible |
| 42 | LINK_BANDWIDTH L28 10 Mb/s | access | F2 @40 | 0/3/0 congestion | visible |
| 43 | LINK_BANDWIDTH L42 10 Mb/s | access | F1 @40 | 0/3/0 congestion | visible |
| 44 | LINK_BANDWIDTH L6 20 Mb/s | access | F3 @40 | 0/3/0 congestion | visible |
| 45 | LINK_BANDWIDTH L42 50 Mb/s | access | F1 @5 | cap not binding | invisible |

Every condition uses queue 100 packets for bandwidth, 3 × 4 s windows per phase, a 1 s settle,
and the Phase 2 RSTP block. With `rstp` the runner also does the following:
- a storm guard;
- a start-up tree check;
- a continuous RSTP timeline;
- BPDU counters;
- a tree restoration wait;
- a timing and overrun audit;
- a clean-up check.

## 5. Repetition and randomization policy

- **5 independent repetitions per condition.** Each one is a fresh Mininet and OVS
  instantiation in its own process, with its own derived seed.
- **Seeded randomization.** The run order is shuffled with the campaign seed `2026112901`, and
  each run gets a seed derived from the same generator (`expand_plan`). The plan is identical on
  every expansion; this is tested.
- **Tranches = replicates.** `--tranche K/5` runs repetition K of every condition, in the
  globally shuffled order. Seeds and order numbers are those of the full plan. Each tranche
  therefore has exactly the same family mix (45 runs; verified for all 5).
  - Slow drift (host load, WSL state) becomes a block factor instead of being confounded with
    a family.
  - An interrupted tranche can be re-run without touching the others.
- **Provenance.** Each record carries:
  - the campaign manifest: config SHA-256, source SHA-256 (now including `campaign_design.py`),
    tranche, and per run `condition`, `run_seed`, audit and raw path;
  - the incident: `condition_id`, `flow_id`, seed, repetition, tool versions, source hashes.

**Dataset balance.**
- **Families:** 20 % healthy runs; faults from 5 runs (`capacity_not_binding`) to 30 runs
  (`link_failure_reroute`).
- **Observability classes:** disruption 55, visible 80, marginal 10 and invisible 35 fault runs.

The design does not equalise families by duplicating conditions. Per-family metrics must
therefore be reported macro-averaged, or class-weighted.

## 6. Expected runtime and storage

The estimates are calibrated on the 24 LARGE Phase 3 runs: 100–115 s per run, and about 780 KB
of raw data per run regardless of load. Link and node failures add about 13 s of RSTP
timer wait after restore.

| Item | Per run | Campaign (225) |
|---|---|---|
| Emulation time | 100–115 s | **6.9 h** (5 tranches × ≈ 82.5 min) |
| Raw evidence (`data/raw/large_v1`) | ≈ 780 KB | **≈ 172 MB** (+ manifests and audits ≈ 5 MB) |
| Windows | 9 | 2,025 |
| ICMP rows (pair × window) | 324 | 72,900 |
| Interface-window rows | 774 | 174,150 |
| Port samples (before + after) | 1,548 | 348,300 |
| Graph snapshots (window level) | 9 | 2,025 (of which 1,350 healthy- or recovered-phase) |

**Disk.** C: has 27 GB free (95 % used). The campaign needs under 0.2 GB, but the drive is
nearly full; check free space before each tranche.

## 7. Dataset schema and leakage safeguards

**Schema.** The schema is unchanged and was confirmed by a trial build. The existing builder
(`build_small_dataset.py --topology topologies/large.json`) ran on the 18 Phase 3 pilot runs:
18 experiments, 162 windows, 5,832 pair rows and 13,932 interface rows. The tables are
`experiments`, `pair_window`, `interface_window`, `flow_window` and `labels_window`, plus
`graph_schema`, `feature_dictionary` and `quality_report`. They are the same as SMALL, so
cross-topology work keeps one schema.

Its only quality failure was `strata_cover_all_folds`, because 2 repetitions cannot cover the
folds. With 5 repetitions every condition covers 5 folds.

**Feature groups**, for fair comparison. Each model must declare which groups it uses.

| Group | Columns | Status |
|---|---|---|
| **G1 host connectivity and latency** | `pair_window`: packets_sent/received, loss_pct, rtt_avg/mdev, reachable | primary GNN input |
| **G2 passive traffic and interface counters** | `interface_window`: rx/tx Mb/s and pkt/s, kernel error and drop deltas; `flow_window` receiver goodput and loss | primary GNN input |
| **G3 operational telemetry (optional)** | admin_up, carrier, oper_up; qdisc_drops/backlog/overlimits; `route_unreachable`, `probe_status`; RSTP port roles (if exported) | **excluded from primary inputs**; separate ablation only |
| Never features | tc `cfg_*`, every label column, identifiers (experiment, window, condition, flow IDs), timestamps, phase, `rstp_timeline`, BPDU stats | ground truth or metadata |

**Leakage safeguards**
1. Direct administrative indicators (G3) reveal LINK_FAILURE and NODE_FAILURE locations by
   construction.
   - `qdisc_drops_delta` on the impaired interface counts **netem's injected loss**: the
     mechanism, not a symptom. It is therefore G3 here, although the SMALL dictionary marks it
     as `observation`.
   - `route_unreachable` exposes the source host's own interface state.
2. Splits are at **experiment level**: every window of an experiment is in one fold, so no
   snapshot of an experiment is in both train and test.
3. **Primary split (in-distribution):** fold = repetition = tranche (5 folds). Every fold holds
   one repetition of every condition.
4. **Held-out-target split (generalisation):** for families with at least 2 targets (reroute,
   access link, switch, host, latency, loss, congestion), whole targets are held out. A model
   must then localise a link it never saw faulted.
5. **Cross-topology:** SMALL (165 experiments) and LARGE share families and the G1/G2 schema.
   Train on one and test on the other only on common families, and report it separately.
6. Window order (`window_id`) encodes the phase. Models must not use positional information
   inside an experiment unless the task is explicitly temporal.

**Phase 4B builder work required before training** (not done here):
- `condition_id` and `flow_id` in `experiments.csv`;
- measured and predicted observability, plus ambiguity-group ID, in `experiments` and `labels`;
- per-window tree labels from `rstp_timeline`;
- recovery metrics;
- the G1/G2/G3 group column in `feature_dictionary.csv`, with `qdisc_*` reclassified;
- fold assignment by repetition plus held-out-target fold files.

## 8. Identified risks and scientific limitations

1. **Probe-invisible faults (35 runs)** can be detected only through G2/G3 or not at all. The
   dataset does not support claims that such faults are detectable from probes. They are for
   detection-limit analysis.
2. **Marginal reroutes (+2 ms)** lie at the noise level of concurrent probing (Phase 3:
   +2.09–2.10 ms against a 2 ms threshold).
3. **Single topology, single tree.** All conditions share one RSTP tree; DSW-1 root faults are
   excluded. Generalisation to other trees is untested.
4. **One flow per experiment.** Multi-flow interference is not studied. Flow-visible effects are
   tied to the flow used for each condition.
5. **Predictions are model-based.** The predictor reproduced every measured tree. But the
   pre-campaign check must confirm the predictions for the targets and flows Phase 3 did not
   exercise, before 6.9 h of data rest on them.
6. **Inter-switch loss at 5 %** keeps a small residual BPDU age-out risk (about 10⁻⁴ per 6 s).
   The audit's tree checks would detect and fail such a run.
7. **Restoration transients** (up to 1.6 s in Phase 2) and the RSTP timer wait (about 22 s) can
   affect RECOVERED windows only if the tree wait fails. That case is audited.
8. **Environment:** WSL VM restarts, host-load variation in collection time (up to 2×), and a
   nearly full disk.
9. **Success of data generation does not imply learnability.** No claim is made here that a GNN
   will detect or localise these faults. The dataset is designed so that the limits can be
   measured.

## 9. Proposed small pre-campaign validation

**Step 0: archive Phase 3 evidence.** This needs your approval to execute.
`scripts/archive_evidence.py` copies the 2 Phase 3 campaigns, their 24 raw folders and 24
collection-time audits to `../smartmall-data-archive/` at the same relative paths, then re-hashes
every copy. That is 366 files, 19.8 MB.

Dry run done: 0 conflicts, nothing copied yet. The Phase 3 files still match
`data/validation/large_phase3/evidence_sha256.json` (342/342).

The tool never overwrites a different file and never deletes. Removing the repository copies
afterwards is a separate decision.

```powershell
conda run -n cenv python scripts/archive_evidence.py data/campaigns/campaign_LARGE_phase3_applicability_20261128T205629Z_630289 data/campaigns/campaign_LARGE_phase3_pilot_20261128T210828Z_6986f4 --execute
```

**Step 1: pre-check campaign.** `configs/large_phase4_precheck.json`: 16 runs, 1 repetition,
about 29 min, seed `2026112902`. Its 16 conditions are exactly those dataset conditions (same
`condition_id`s) whose flow, target or mechanism Phase 3 did not exercise:
- the new flows F2–F5, including at 40 Mb/s;
- L14 and L4 failures (+4 ms and ±2 ms predictions);
- L1 failure (predicted invisible);
- DSW-3 failure;
- the first host failure;
- the SW-SECURITY black hole;
- L1 delay;
- L14 loss 5 % and L42 loss 20 %;
- L28 and L6 congestion;
- the non-binding cap.

Dry run and design check: 16 runs, 0 problems (`--min-repetitions 1`).

**Acceptance criteria**
- All 16 audits pass, including the RSTP-timeline, rerouted-flow and timing checks.
- Measured observability agrees with the prediction for every run:
  `analyze_large_pilot.py --compare-design data/validation/large_phase4/precheck_design_check.json`.
- No tree change inside any window.
- No overrun.
- Receiver goodput verified for every new flow and load.

Any disagreement updates the design before the campaign starts.

**Step 2: tranche 1 (one replicate, about 82 min),** then a review of the audit, observability
and timing distributions before tranches 2–5.

## 10. Final readiness recommendation

**The design is complete and validated offline. It is ready for the pre-campaign check, not yet
for the full campaign.**

| Item | Status |
|---|---|
| Scenario inventory, exclusions, rationale | ✔ machine-readable; design check 0 problems |
| Traffic diversity (5 flows, loads, controls) | ✔ every degradation on its flow's path |
| Probe strategy | ✔ access_coverage retained; as identifying as all pairs |
| Observability and ambiguity planned | ✔ predictor validated on 60 trees and 24 experiments |
| Repetitions, seeds, tranches | ✔ 5 replicates, deterministic, balanced |
| Runtime and storage | ✔ 6.9 h, about 172 MB, calibrated |
| Schema and leakage | ✔ trial build on pilot data; feature groups defined; builder extensions listed (Phase 4B) |
| Archive | ⏳ procedure ready, dry run clean; **execution awaits approval** |
| Pre-campaign validation | ⏳ config ready, dry run clean; **not executed** |

**Recommended order:**
1. Approve and run the archive copy.
2. Run the 16-run pre-check (about 30 min).
3. Review the predicted against measured comparison.
4. Run tranche 1 and review it.
5. Run tranches 2–5.
6. Phase 4B dataset build.

**Tests:** 145 automated tests, of which 15 are new in Phase 4A. On Windows, 140 pass and 5 are
skipped because they need Mininet; in WSL, all pass. SMALL campaign commands are unchanged
(162/162), and the auditor is unchanged in this phase.
