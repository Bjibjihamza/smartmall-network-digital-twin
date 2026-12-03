# SmartMall Network Digital Twin

A Mininet-based digital twin of a shopping-mall LAN for research on **graph-based network fault
detection, localization and simulation**.

The twin emulates the mall topology. It injects controlled faults and degradations while
background traffic runs, collects ICMP, interface, queue and receiver-side traffic telemetry, audits
every experiment, and exports graph-ready datasets in which the ground truth is kept separate from
the features.

Progress reports for non-technical readers (French): [`docs/comptes_rendus/`](docs/comptes_rendus/README.md).

## How it works

```
topologies/*.json ──► emulation (Mininet + Open vSwitch, RSTP on LARGE)
configs/*.json    ──► campaign: seeded run order, HEALTHY → FAILED → RECOVERED, 4 s windows
                       │  fault injection (link failure, delay, loss, bandwidth/congestion,
                       │  switch/host power-off, silent black hole) + background traffic
                       ▼
                     telemetry per window: ICMP probe matrix, interface counters, tc queues, iperf3 receiver
                       │  ground truth written separately (incident.json)
                       ▼
                     independent audit per experiment (auditor versioned by its SHA-256)
                       ▼
                     dataset build: feature tables, separate labels, leakage-classified
                     feature dictionary, experiment-level folds, quality report
                       ▼
                     graph snapshots per window (src/smartmall/graph_loader.py) ──► Graph AI / GNN
```

## Status

| Part | Status | Main report |
|---|---|---|
| **SMALL** topology (7 nodes, 6 links) | **Complete.** Dataset of 165 experiments, 1,431 windows | [`docs/small/SMALL_FINAL_VALIDATION.md`](docs/small/SMALL_FINAL_VALIDATION.md) |
| **LARGE** topology (35 nodes, 43 links, RSTP) | **Complete.** Phases 1–4 done; production on VMware: 225/225 experiments accepted (45 conditions × 5 replicates), 2,025 windows, 19/19 quality checks | [LARGE production final report](data/validation/linux_migration/smartmallVX/production/final/README.md) |
| **MEDIUM** topology | Defined (`topologies/medium.json`), not emulated | — |
| **Graph AI / GNN** | **In progress.** Baselines B0–B3, GCN vs local MLP on SMALL (v3) and LARGE (v4, frozen), SMALL→LARGE transfer (v5), P5 explainability cases, P6 v1 incident-replay viewer, P7 v1 offline inference (one recorded experiment, B3_GB, from raw telemetry), **P8 final report**. GraphSAGE not started | [`docs/graph_ai/P8_FINAL_REPORT.md`](docs/graph_ai/P8_FINAL_REPORT.md), [`docs/graph_ai/P4_TRANSFER_PROTOCOL.md`](docs/graph_ai/P4_TRANSFER_PROTOCOL.md), [`docs/graph_ai/P5_EXPLAIN_CASES.md`](docs/graph_ai/P5_EXPLAIN_CASES.md), [`docs/graph_ai/P6_REPLAY.md`](docs/graph_ai/P6_REPLAY.md), [`docs/graph_ai/P7_INFERENCE.md`](docs/graph_ai/P7_INFERENCE.md) |

## Datasets

| Dataset | Content | Documentation |
|---|---|---|
| `data/processed/small_dataset_v2/` | SMALL: 165 experiments, 1,431 windows, 3 folds | [`docs/small/SMALL_DATASET_CARD.md`](docs/small/SMALL_DATASET_CARD.md) |
| `data/processed/dataset-large-phase4c-final/` | LARGE: 225 experiments, 2,025 windows, 47 excluded attempts listed with reasons | `report.md` in the folder |

Each dataset has the same tables: `experiments.csv`, `pair_window.csv` (ICMP per host pair),
`interface_window.csv`, `flow_window.csv`, `labels_window.csv` (ground truth only),
`feature_dictionary.csv` (leakage classification), `graph_schema.json`, `build_manifest.json`
and `quality_report.json`. Both rebuild byte-identically from the archived evidence with
`scripts/build_small_dataset.py`.

## Repository layout

```
src/smartmall/            reusable library (standard library only), except emulation.py
  topology.py             validation, naming, interface inventory, reachability, paths
  forwarding.py           Layer-2 forwarding policy, loop safety, path model
  l2safety.py             RSTP settings, rstp/show + MAC-table parsing, observed tree, storm check
  emulation.py            Mininet builder, RSTP bridges, storm guard, safe start-up (Linux only)
  experiment.py           one validated experiment plan for any topology
  scenarios.py            fault families, validation, ground-truth expectations
  probes.py               deterministic probe-pair selection
  collector.py            batched interface/tc sampler and window timing
  telemetry.py            ping/tc parsing, counter deltas, receiver-window allocation
  iperf_receiver.py       receiver-side iperf3 UDP extraction
  clockcheck.py           clock-integrity checks used by the audit and the campaign gate
  campaign_design.py      LARGE campaign design: conditions, replicates, tranches
  audit.py                per-experiment auditor (versioned by its SHA-256)
  dataset.py              consolidated dataset, folds, feature dictionary
  graph_loader.py         per-window graph snapshots, masks, labels on request
  paths.py                repository / external-archive path resolution
scripts/                  command-line entry points (see docs/OPERATIONS.md)
  diagnostics/            supported one-off diagnostic tools
  legacy/                 frozen v1 scripts that produced the historical evidence
configs/                  campaign configurations (seeded)
topologies/               small.json, medium.json, large.json
tests/                    unittest suite and real tool-output fixtures
data/
  processed/              the validated datasets (above)
  validation/             evidence summaries per phase and environment (reports, checks, checksums)
  catalog/                evidence inventory and SHA-256 catalogue
docs/                     reports, organised by topic (index: docs/README.md)
  comptes_rendus/  small/  large/  environment/  graph_ai/  figures/
models/, notebooks/       reserved for the Graph AI phase
```

The raw measurements (`data/raw/`, `data/campaigns/`, `data/audits/`) are **not in git**. They
live in an external archive with the same layout; see [`data/README.md`](data/README.md).

## Requirements

| Use | Environment |
|---|---|
| Tests, audits, analysis, dataset build | Python ≥ 3.10, **standard library only** (Windows Conda `cenv` or Linux `python3`) |
| Topology validation and figures | plus `networkx` and `matplotlib` |
| Experiments | Linux with Mininet 2.3.0, Open vSwitch, iperf3, iproute2 and `sudo`. Reference environments: Ubuntu 22.04 on WSL2 (SMALL) and Ubuntu 26.04 on VMware (LARGE production); see [`docs/environment/`](docs/environment/) |

No installation step is required: the scripts locate `src/` themselves. Audits, reports, the
dataset rebuild and some tests read the raw evidence from the external archive
(`../smartmall-data-archive`, or set `SMARTMALL_ARCHIVE`). Environment checks are in
[`docs/OPERATIONS.md`](docs/OPERATIONS.md#1-environments).

## Quick start

```powershell
# Windows (cenv): run the test suite and verify the evidence integrity
conda run -n cenv python -m unittest discover -s tests          # 237 tests; Mininet- and /proc-dependent ones skip on Windows
conda run -n cenv python scripts/catalog_small_data.py --verify
conda run -n cenv python scripts/validate_topology.py topologies/large.json
```
```bash
# Linux experiment host, repository root
sudo /usr/bin/python3 scripts/run_small_mininet.py                                     # smoke test
python3 scripts/run_small_scenario_campaign.py configs/small_stageB_pilot.json --dry-run
sudo /usr/bin/python3 scripts/run_small_scenario.py --fault-type LINK_FAILURE --target L5 --load-mbps 5 --raw-root /tmp/smartmall_smoke
```

## Experimental workflow

1. **Configure**: write a campaign config in `configs/` (scenarios × loads × repetitions, seed).
2. **Dry run**: `scripts/run_small_scenario_campaign.py <config> --dry-run` prints the run order and
   the time and disk estimates.
3. **Run** (root): each experiment runs HEALTHY → FAILED → RECOVERED in 4 s windows, with concurrent
   ICMP probes, interface and tc samples, and an iperf3 flow spanning the injection. Ground truth goes
   only to `incident.json`.
4. **Audit**: every run is audited at collection time. Re-audit with `scripts/audit_small_scenario.py`.
5. **Analyse**: run `scripts/analyze_small_scenarios.py` to produce the Markdown report.
6. **Dataset**: run `scripts/build_small_dataset.py` (`--topology topologies/large.json` for LARGE)
   to produce the feature tables, the separate labels, the leakage-classified dictionary,
   experiment-level folds and the quality report.

Despite the `small` in their names, the scripts are topology-independent since LARGE Phase 1.

## Roadmap

- [x] **SMALL**: Stages A–F (receiver verification; link failures under load; degradations; node
  failures; dataset; final validation).
- [x] **LARGE**:
  - [x] Phase 1: topology-independent engine.
  - [x] Phase 2: safe RSTP emulation; measured tree, connectivity, failover and telemetry.
  - [x] Phase 3: controlled pilot (applicability, observability, audit).
  - [x] Phase 4: dataset design, pre-check, and production campaign (225/225, on VMware).
- [ ] **Graph AI**: done: feature profiles, graph tensors and splits, baselines, GCN on SMALL then
  LARGE, SMALL→LARGE transfer, explainability cases. Open: GraphSAGE. See [`docs/graph_ai/GRAPH_AI_NEXT_PHASE_PLAN.md`](docs/graph_ai/GRAPH_AI_NEXT_PHASE_PLAN.md).
- [ ] **Digital Twin viewer**: P6 v1 replays five recorded LARGE windows (read-only, offline;
  [`docs/graph_ai/P6_REPLAY.md`](docs/graph_ai/P6_REPLAY.md)). P7 v1 adds one window scored end to end from
  raw telemetry ([`docs/graph_ai/P7_INFERENCE.md`](docs/graph_ai/P7_INFERENCE.md)). Open: more windows, live data.
- [ ] **MEDIUM**: emulation (generalise flow endpoints and probe policy; see section 12 of the
  SMALL final report).
