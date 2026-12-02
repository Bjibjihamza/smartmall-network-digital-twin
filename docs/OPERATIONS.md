# Operations reference

This is the definitive command list. Run every command from the **repository root**.

- **Windows** commands use the Conda environment `cenv` (PowerShell).
- **Linux** commands run in Ubuntu 22.04 on WSL2 at `/mnt/c/<…>/smartmall-network-digital-twin`.
  From PowerShell, wrap them as `wsl.exe -d Ubuntu-22.04 --cd <repo-in-wsl> -- <command>`.

Commands marked **[root]** start Mininet and need `sudo` in WSL. Nothing else needs root.

---

## 1. Environments

| Environment | Purpose | Requirements |
|---|---|---|
| Windows + Conda `cenv` (Python 3.12) | tests, audits, analysis, dataset, topology tools | stdlib only; `networkx` and `matplotlib` for the topology tools |
| Ubuntu 22.04 / WSL2 (`/usr/bin/python3` 3.10) | experiments | Mininet 2.3.0, Open vSwitch 2.17, iperf3 3.9, iproute2 (tc); passwordless sudo for experiments |

Check the environments (read-only):

```powershell
conda run -n cenv python -c "import sys, networkx, matplotlib; print(sys.version)"
```
```bash
python3 --version; mn --version; ovs-vsctl --version | head -1; iperf3 --version | head -1
sudo -n true && echo "sudo OK"; sudo -n ovs-vsctl list-br      # expect no bridges when idle
```

There is no package installation step. Scripts add `src/` to `sys.path` themselves.
`pip install -e .` is optional and not required.

### 1.1 Where the evidence lives

The repository keeps **results only**: code, configs, `data/processed/small_dataset_v2/`,
`data/catalog/` and the reports in `docs/`. The experimental evidence lives in an external archive with
the same relative layout:

| Archive path | Content |
|---|---|
| `<archive>/data/raw/small_v1/` | 204 raw experiment folders |
| `<archive>/data/campaigns/` | campaign configs, manifests (seeds, run order, source hashes), collection-time audits |
| `<archive>/data/audits/` | collection-time audits and the versioned re-audits `v_<sha12>/` |
| `<archive>/docs/history/` | v1-era reports of the legacy scripts |

`<archive>` is `$SMARTMALL_ARCHIVE` if set, otherwise the sibling folder `../smartmall-data-archive`.
Every command below accepts the usual repository-relative paths (`data/raw/...`, `data/campaigns/...`).
They are looked up in the repository first, then in the archive (`src/smartmall/paths.py`).
`data/raw/`, `data/campaigns/`, `data/audits/` and `docs/history/` are git-ignored, so new
collections land in the repository locally and never reach git.

**Archiving new collections**: move the new folders into the same paths under `<archive>`, then run
`scripts/catalog_small_data.py` to re-catalogue and `--verify` to check.

---

## 2. Recommended commands (official v2 workflow)

### 2.1 Automated tests (no Mininet, no root)

```powershell
conda run -n cenv python -m unittest discover -s tests
```
```bash
python3 -m unittest discover -s tests
```

### 2.2 Topology: validate, visualise, smoke-test

```powershell
conda run -n cenv python scripts/validate_topology.py topologies/small.json
conda run -n cenv python scripts/visualize_topology.py topologies/small.json   # overwrites docs/figures/topology_small.png
```

`run_small_mininet.py --topology <json>` accepts other loop-free topologies; it refuses any
topology with Layer-2 cycles (MEDIUM, LARGE). Redundant topologies run only with RSTP through
the validation driver or the scenario runner (section 2.7).
```bash
sudo /usr/bin/python3 scripts/run_small_mininet.py           # [root] start SMALL, pingAll, stop
sudo /usr/bin/python3 scripts/run_small_mininet.py --cli     # [root] interactive Mininet CLI
```

### 2.3 Stage A: iperf3 receiver verification

```bash
sudo /usr/bin/python3 scripts/verify_small_iperf_receiver.py --dry-run
sudo /usr/bin/python3 scripts/verify_small_iperf_receiver.py            # [root] 5 and 40 Mb/s
python3 scripts/verify_small_iperf_receiver.py --reanalyze data/raw/small_v1/receiver_verify_<id>   # offline
```

### 2.4 Single experiment (pilot or smoke test)

```bash
python3 scripts/run_small_scenario.py --fault-type LINK_FAILURE --target L2 --load-mbps 5 --dry-run
# [root] smoke test written OUTSIDE the evidence tree:
sudo /usr/bin/python3 scripts/run_small_scenario.py --fault-type LINK_FAILURE --target L5 --load-mbps 5 --raw-root /tmp/smartmall_smoke
python3 scripts/audit_small_scenario.py --out-dir /tmp/smartmall_smoke_audit /tmp/smartmall_smoke/scn_*
```

Fault types and their parameters are listed below. See `--help` for timing options: `--rounds`,
`--window-s`, `--packets`, `--ping-interval`, `--ping-wait`, `--warmup-s`, `--settle-s`.

| Fault type | Target | Parameters |
|---|---|---|
| `NONE` | — | — |
| `LINK_FAILURE` | link (SMALL: `L1`–`L6`) | — |
| `LINK_DELAY` | link | `--added-delay-ms` |
| `LINK_LOSS` | link | `--loss-pct` |
| `LINK_BANDWIDTH` | link | `--bw-mbps`, `--queue-pkts` |
| `NODE_FAILURE` | switch or host | — |
| `SWITCH_BLACKHOLE` | switch | — |

Without `--raw-root`, the experiment folder is created in `data/raw/<topology_id>/` (SMALL:
`data/raw/small_v1/`), which is the evidence tree. Use that only for runs intended as evidence.

**Other topologies** (LARGE Phase 1; see `docs/large/LARGE_PHASE1_ENGINE_GENERALIZATION.md`).

| Option | Default | Meaning |
|---|---|---|
| `--topology` | `topologies/small.json` | topology JSON; targets and endpoints are validated against it |
| `--flow-source`, `--flow-target` | SMALL: `PC-SHOP`, `SRV-LOCAL` | background-flow hosts (required with a load on other topologies) |
| `--probe-policy` | `all_pairs` | `all_pairs`, `explicit` (with `--probe-pairs A~B,C~D`), `access_coverage` |
| `--forwarding` | `tree` | `tree` (loop-free only), `rstp` (redundant topologies), `static_tree`/`stp` (dry run only) |
| `--blocked-links` | — | declared steady-state tree; with `rstp` it is re-measured at start-up and the run aborts if it differs |
| `--bridge-priorities` | all 32768 | `rstp` only: `SWITCH=PRIORITY,...` (multiples of 4096) |
| `--telemetry` | `auto` | `legacy` (SMALL v2 protocol) or `batched` (namespace-batched, parallel; LARGE) |
| `--telemetry-workers` | `8` | parallel namespace groups for the batched sampler |
| `--transient-grace-windows` | `0` | FAILED windows in which extra unreachability is tolerated (reconvergence) |

`tree` and `rstp` can be instantiated; `static_tree` and `stp` are dry-run only. LARGE with the
tree measured in Phase 2 (see `docs/large/LARGE_PHASE2_EMULATION_VALIDATION.md`):

```bash
python3 scripts/run_small_scenario.py --topology topologies/large.json --forwarding rstp \
    --bridge-priorities DSW-1=4096,DSW-2=8192 --blocked-links L2,L5,L10,L15,L20,L25,L30,L35,L40 \
    --probe-policy access_coverage --flow-source PC-SHOP-01 --flow-target SRV-WEB \
    --fault-type LINK_FAILURE --target L9 --load-mbps 5 --dry-run
# [root] smoke test outside the evidence tree (~2.5 min, includes ~23 s RSTP start-up):
sudo /usr/bin/python3 scripts/run_small_scenario.py ...same options without --dry-run... --raw-root /tmp/smartmall_smoke
```

With `rstp` the runner: starts a storm guard before any bridge exists; creates every bridge with
RSTP in the same OVS transaction that attaches its ports; waits (bounded, 60 s) for a stable
spanning tree and checks it against `--blocked-links`; records the tree after injection and at
the end of the FAILED phase; and waits for the start-up tree to return before the RECOVERED
phase. The incident gains `bringup`, `rstp_failed_phase`, `rstp_end_of_failed_phase`,
`recovery.rstp`, `cleanup.storm_guard` and per-window `timing` (with overrun detection).

### 2.5 Campaign from configuration

```bash
python3 scripts/run_small_scenario_campaign.py configs/small_stageB_pilot.json --dry-run   # plan, time and disk estimate
sudo /usr/bin/python3 scripts/run_small_scenario_campaign.py configs/small_stageB_pilot.json   # [root]
```

Each campaign:

- writes `data/campaigns/<campaign_id>/` (config snapshot, manifest with seed and source hashes,
  `summary.csv`, `audits_at_collection/`);
- runs every experiment as a separate process and audits it;
- exits with code 1 if any run fails its audit, without stopping the campaign (use `--stop-on-fail`
  to stop).

| Config | Runs | Measured duration |
|---|---:|---|
| `configs/small_stageB_pilot.json` | 6 | ~5 min |
| `configs/small_stageB_full.json` | 63 | 56 min |
| `configs/small_stageC_pilot.json` | 5 | ~5 min |
| `configs/small_stageC_full.json` | 36 | 31 min |
| `configs/small_stageD_pilot.json` | 4 | ~4 min |
| `configs/small_stageD_full.json` | 48 | 43 min |
| `configs/large_phase1_dryrun.json` | 16 | dry run only (LARGE Phase 1, declared `stp`; refused for emulation) |
| `configs/large_phase2_smoke.json` | 2 | ~5 min (LARGE runner smoke test, `rstp`; use outside the evidence tree) |
| `configs/large_phase3_applicability.json` | 6 | 10.3 min (LARGE Phase 3 applicability pilot) |
| `configs/large_phase3_pilot.json` | 18 | 31.6 min (LARGE Phase 3 main pilot) |
| `configs/large_phase4_precheck.json` | 16 | ~29 min (LARGE Phase 4 pre-campaign check; VMware V6 PASS, see `LINUX_ENVIRONMENT_VALIDATION.md`) |
| `configs/large_phase4_dataset.json` | 225 | ~6.9 h, run as `--tranche K/5` (one replicate each, ~82 min); NOT run |

Optional campaign keys `topology`, `traffic`, `probe`, `forwarding` (with `bridge_priorities`
for `rstp`) and protocol `transient_grace_windows` mirror the runner options above. Configs
without them behave exactly as before.

### 2.6 Audit existing experiments (offline, read-only on raw data)

```powershell
conda run -n cenv python scripts/audit_small_scenario.py data/raw/small_v1/scn_<id>
conda run -n cenv python scripts/audit_small_scenario.py --quiet --campaign data/campaigns/campaign_D_full_20261125T173105Z_35c196
```

Results are written to `data/audits/v_<auditor-sha12>/`. Collection-time audits are never
overwritten. The exit code is 1 if any experiment fails.

### 2.7 Build and validate the dataset

```powershell
conda run -n cenv python scripts/build_small_dataset.py `
  --v2-campaigns data/campaigns/campaign_B_full_20261125T155024Z_bef001 data/campaigns/campaign_C_full_20261125T165402Z_db0b5f data/campaigns/campaign_D_full_20261125T173105Z_35c196 `
  --v1-campaigns data/campaigns/campaign_20261125T134916Z_249a1c data/campaigns/campaign_20261125T140815Z_f24de3 `
  --out data/processed/small_dataset_v2 --report docs/small/SMALL_DATASET_CARD.md
```

- To check reproducibility without touching the validated dataset, use `--out data/interim/rebuild_check`
  and omit `--report`.
- The 19 quality checks are printed, and they are also stored in `quality_report.json`.
- The exit code is 1 if any check fails.

### 2.8 Reproduce the SMALL reports

```powershell
conda run -n cenv python scripts/analyze_small_scenarios.py --campaigns data/campaigns/campaign_B_full_20261125T155024Z_bef001 --title "SMALL Stage B - link failures under background UDP load (full campaign)" --out docs/small/small_stageB_report.md
conda run -n cenv python scripts/analyze_small_scenarios.py --campaigns data/campaigns/campaign_C_full_20261125T165402Z_db0b5f --title "SMALL Stage C - degradations (delay, loss, bandwidth/congestion), full campaign" --out docs/small/small_stageC_report.md
conda run -n cenv python scripts/analyze_small_scenarios.py --campaigns data/campaigns/campaign_D_full_20261125T173105Z_35c196 --title "SMALL Stage D - node failures (switch power-off, silent black hole, host power-off), full campaign" --out docs/small/small_stageD_report.md
```

For the combined report, pass all three campaign folders and write to
`docs/small/small_all_scenarios_report.md`. `docs/small/SMALL_FINAL_VALIDATION.md` is written by hand from
these reports.

### 2.9 Data catalogue and integrity

```powershell
conda run -n cenv python scripts/catalog_small_data.py --verify   # check repository + archive against data/catalog/SHA256SUMS
conda run -n cenv python scripts/catalog_small_data.py            # re-catalogue AFTER adding new evidence
```

### 2.10 Clean-up after an interrupted experiment

```bash
sudo -n ovs-vsctl list-br          # should print nothing
sudo mn -c                         # [root] only if bridges or stale namespaces remain
```

**Interrupted campaign or tranche (LARGE Phase 4 production).** Never edit the interrupted
manifest. Once no campaign or runner process remains and clean-up is verified, finish the
*never-attempted* keys with a resume first, then the *failed* keys with retries:

```bash
C=data/campaigns/<interrupted campaign>      # plus every earlier resume/retry of it, in any order
python3 scripts/run_small_scenario_campaign.py configs/large_phase4_dataset.json --tranche K/5 --resume-of $C --dry-run
sudo -n /usr/bin/python3 -B -u scripts/run_small_scenario_campaign.py configs/large_phase4_dataset.json --tranche K/5 --resume-of $C
python3 scripts/run_small_scenario_campaign.py configs/large_phase4_dataset.json --tranche K/5 --retry-of $C <resume> --max-attempts 3 --dry-run
```

`--resume-of` selects only the planned keys with no manifest row in the chain, using the
plan's seeds, repetitions and order. A completed, independently re-audited experiment that the
interrupted parent never recorded is adopted into the new `_resume` manifest (`adopted` field)
instead of being re-run. Any other unrecorded raw folder is listed as evidence only. The command
refuses a config/seed/tranche mismatch, an incomplete chain (missing ancestor or derived
campaign), an excluded campaign or a still-running campaign. `--resume-of` and `--retry-of`
cannot be combined.

### 2.13 LARGE dataset campaign design (Phase 4A)

```powershell
conda run -n cenv python scripts/check_large_campaign_design.py configs/large_phase4_dataset.json --out data/validation/large_phase4/design_check.json
conda run -n cenv python scripts/run_small_scenario_campaign.py configs/large_phase4_dataset.json --dry-run --tranche 1/5
conda run -n cenv python scripts/archive_evidence.py data/campaigns/<campaign_id>            # dry run; --execute copies + verifies, never deletes
```

Multi-flow configs use top-level `flows` (named source/target) and a `flow` per scenario entry;
each (fault, target, params, flow, load) gets a stable `condition_id` recorded in the manifest and
the incident. `--tranche K/N` runs the repetitions r with (r-1) % N == K-1 (with N = repeats: one
full replicate per tranche); seeds and order numbers stay those of the full plan.

### 2.12 LARGE pilot observability analysis (Phase 3)

```powershell
conda run -n cenv python scripts/analyze_large_pilot.py data/campaigns/<campaign_id> --out data/validation/large_phase3/<name>.json
```

Re-audits each experiment (read-only) and classifies its observability (disruption,
probe_degradation, flow_only, interface_only, unobservable) per channel. With `rstp`, incidents also
carry `rstp_timeline` (tree polled every 0.25 s) and `bpdu_stats` (BPDU counters of the target's ports).

### 2.11 LARGE forwarding validation (Phase 2)

```bash
# [root] one bounded session (~5 min): RSTP start-up, inventory, measured tree, connectivity,
# MAC-table paths, targeted failover events, telemetry cost, iperf3 checks, clean-up
sudo /usr/bin/python3 scripts/validate_large_forwarding.py --steps all
sudo /usr/bin/python3 scripts/validate_large_forwarding.py --steps bringup,tree,cleanup   # start-up only (~30 s)
```

Output: `data/validation/large_phase2/p2_<UTC>/` (`summary.json`, one JSON per step and event,
raw `rstp/show` text, iperf3 JSON, `run.log`, `provenance.json` with git commit, tool versions
and source SHA-256, `SHA256SUMS.json`). The session is bounded by `--max-runtime-s` (1500 s),
SIGINT/SIGTERM stop it cleanly, and the network is always stopped and checked for leftovers
(`cleanup.json`). If the storm guard trips, every bridge is deleted at once and the session fails.


### Clock gate before any LARGE campaign (Phase 4C)

WSL2 guest time can be stepped and mis-rated when the host clock and NTP disagree
(`docs/large/LARGE_PHASE4C_TRANCHE1_VALIDATION.md`). Before a campaign, inside WSL:

```bash
SMARTMALL_WINDOWS_PYTHON=/mnt/c/<path>/python.exe python3 scripts/check_clock.py --duration 120     --out data/validation/<phase>/clock_gate.json      # exit 0 = PASS; do not start on FAIL
```

Every run also records per-window clock triplets, and the audit check `clock_integrity` rejects
windows with a realtime step > 5 ms or a monotonic/raw rate deviation > 0.2 %.

---

## 3. Diagnostic utilities (`scripts/diagnostics/`)

These are supported but are not part of the experimental workflow.

| Script | Use |
|---|---|
| `scripts/diagnostics/capture_small_tool_fixtures.py` | **[root]** Regenerates `tests/fixtures/*.txt` (real ping, tc and ip outputs) after a tool upgrade |
| `scripts/diagnostics/probe_iperf_fault_behavior.py` | **[root]** Re-checks how an iperf3 UDP flow behaves across link faults; writes `data/raw/small_v1/design_probe_<id>/` |

---

## 4. Legacy commands (`scripts/legacy/`): historical, not maintained

These scripts produced the **v1** evidence: the 18 legacy link-failure experiments in the dataset,
the earlier development runs, the load pilot and the failed Stage A attempts.

- They are kept so that this evidence remains explainable and reproducible.
- Their logic is frozen. They were only re-pathed when moved, and their outputs now go to
  `docs/history/small_v1/`.
- Do not use them for new work.

| Legacy script | Produced | Superseded by |
|---|---|---|
| `scripts/legacy/collect_small_experiment.py`, `scripts/legacy/collect_small_with_ports.py` | v1 experiments `exp_*` | `scripts/run_small_scenario.py` |
| `scripts/legacy/run_small_link_campaign.py` | v1 campaigns `campaign_2026…` | `scripts/run_small_scenario_campaign.py` |
| `scripts/legacy/audit_experiment.py`, `scripts/legacy/audit_port_experiment.py` | `docs/history/small_v1/audit_*.md` | `scripts/audit_small_scenario.py` |
| `scripts/legacy/analyze_small_campaign.py`, `scripts/legacy/analyze_small_repeatability.py` | v1 signature and repeatability reports | `scripts/analyze_small_scenarios.py` |
| `scripts/legacy/pilot_small_background_traffic.py`, `scripts/legacy/audit_small_load_pilot.py` | `load_pilot_*` (client-side only) | Stage A plus v2 traffic segments |
| `scripts/legacy/diagnose_small_iperf_receiver.py` | read-only Stage A diagnosis | `scripts/verify_small_iperf_receiver.py --reanalyze` |
| `scripts/legacy/demo_link_failure.py` | manual demo (**starts Mininet immediately; it has no `--help`**) | `scripts/run_small_scenario.py` |

All of them require `sudo` in WSL except the analysis and audit scripts. They run with
`sudo /usr/bin/python3 scripts/legacy/<name>.py`.

---

## 5. Safety rules

- Never edit anything under `data/raw`, `data/campaigns` or `data/audits/*` (in the repository or the
  archive): new runs always create new folders. Raw folder paths are referenced by manifests and by
  the dataset. Move a folder only to the same relative path in the archive, and re-verify the catalogue.
- Do not modify `src/smartmall/*.py` or `scripts/run_small_scenario*.py` while a campaign is running.
  Manifests record the source hashes at campaign start.
- Changing `src/smartmall/audit.py` creates a new auditor version: re-audit into a new
  `data/audits/v_<sha12>/` folder and keep the old ones.
- Smoke tests go to `--raw-root /tmp/…` and `--out-dir /tmp/…`.
- Never instantiate a topology with Layer-2 cycles except through `--forwarding rstp` (the code
  refuses every other way). Do not disable the storm guard or reduce the bounded waits.
