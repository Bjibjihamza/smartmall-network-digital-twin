# LARGE Phase 4C tranche 1/5 on smartmallVX — interim (HOLD before retry)

**Status: 44/45 valid. One systematic audit failure (iperf3 sender behaviour). No retry performed, pending operator decision.**

- **Campaign:** `campaign_LARGE_phase4_dataset_20261201T191101Z_2aecc9`, `configs/large_phase4_dataset.json`, seed 2026112901, `--tranche 1/5`. 45 runs ran 19:11–20:43 UTC (92.5 min) in `screen`, via [run-step.sh](run-step.sh).
- **Pre-flight PASS:** V1 READY with 0 blocking problems ([preflight.json](main/preflight.json)). 300 s NTP clock gate PASS ([clock-gate.json](main/clock-gate.json)). Resources clean (`ens33`, `lo`, 0 datapaths). The dry run matched the plan.
- **Post-run:** zero cleanup diff. `ovs-vswitchd` PID and start time unchanged. Chrony synchronized.
- **Collection audits 44/45 PASS.** The independent re-audit is identical ([re-audit.txt](main/re-audit.txt)).
- **Predictions 45/45 agree** ([analysis.json](main/analysis.json)).
- **Checker on accepted attempts** ([tranche-check-main.json](tranche-check-main.json)): every one of the 44 passes re-audit, clock integrity, OVS/cleanup health, prediction and plan seed. Overruns 0/396. Collection median **0.134 s** (p95 0.155, max 0.230). Windows 4.115–4.196 s. Max clock step 0.027 ms. Max rate deviation 0.0006%. Guard peak 4,749.8 pkt/s.
- **Evidence:** 674 campaign/raw/audit files are hashed in [main-evidence-sha256.json](main-evidence-sha256.json). The campaign manifest is unchanged.

## Analysis-script defect (fixed)

`analyze_large_pilot.py` crashed on the idle control `c_5ad32e20cb`, which runs at load 0 with no flow and records `flow_relation: null`. The precheck has no idle control, so the defect was latent. Line 194 now handles `None` the same way line 307 already did. This touches offline analysis only, with no effect on any experiment or audit.

## Failed key: `c_60b7f142ea` rep 1 (LINK_FAILURE L11, flow F1 source isolated)

`scn_20261201T201045Z_e43af3` fails only `traffic_failed_phase_explained`. The destination-NIC part passes: failed windows show 0.003 / 0.036 / 0.10 Mb/s, below the 0.25 Mb/s limit. The **sender-abort** part fails. The rule requires the isolated source's iperf3 client to exit non-zero with "network is unreachable/down".

| Same condition | iperf3 | Client after the access link goes down |
|---|---|---|
| WSL2 `scn_20261130T191151Z_9dccfb` | 3.9 | `rc=1`, `unable to write to stream socket: Network is unreachable`, exits 16.7 s after injection |
| VMware `scn_20261201T201045Z_e43af3` | 3.22.1 | keeps running. Every 0.5 s interval reads 0.00 Mb/s from the one containing the injection (4.39 Mb/s) to the end. `rc=0`, no stderr. |

The network effect is identical; only how the sender reports it differs. This is a deterministic toolchain difference, so a retry would fail the same way, as would all five repetitions in every tranche. V4–V6 could not detect it because the precheck contains no source-isolated condition. It is the only such condition in tranche 1.
