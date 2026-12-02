# V7: Linux (VMware) experimental environment validation

**Verdict: V7 APPROVED by the operator (2026-12-01). V0–V6 PASS on `smartmallVX`. The environment is experimentally equivalent to the accepted WSL2 Phase 4B reference within every pinned criterion.** The 225-run production campaign had not started when V7 was approved. It has since completed (2026-12-02): see §8a. This report follows the validation sequence in [the migration plan, §6](LINUX_EXPERIMENT_ENVIRONMENT_MIGRATION.md). No acceptance threshold was relaxed at any step.

## 1. Environment fingerprint

| Item | Value |
|---|---|
| Host | `smartmallVX`, VMware guest, not WSL. 4 vCPUs, about 11.9 GB available memory, 14 GB free disk. |
| OS / kernel | Ubuntu 26.04.1 LTS, `7.0.0-44-generic`, clocksource `tsc`, kernel tick 10000 |
| Toolchain | System Python 3.14.4, Mininet 2.3.0-1.1build1, Open vSwitch 3.7.1-2 (Ubuntu), iproute2 6.19, iputils 20250605, checksum-pinned standalone iperf3 3.22.1 at `/usr/local/bin/iperf3` |
| Time | One discipline (`chrony.service`). One operator-authorized step of +4,151.03 s in M2.1, before any qualification run. |
| Privilege | `sudo -n` on a dedicated guest. No sudo policy change. |
| Deviations from the reference line | OS/Python/OVS/iproute2/iputils/iperf3 versions (see the [M3 README](../../data/validation/linux_migration/smartmallVX/m3-v1-v2/README.md)). V1 classifies these as *equivalence validation required*, which V4–V6 discharge. |

Every incident records `tool_versions`, `clock.environment` and `source_sha256`. All 225 dataset runs must come from this one host (migration plan, *Comparability*).

## 2. Gate summary

| Gate | Result | Key measurements | Evidence |
|---|---|---|---|
| V0 tests | **PASS** | 193/193 at M2.3. After remediation **196/196**, 0 skipped. | [VMWARE_M23](VMWARE_M23_VALIDATION.md), [v0-tests.txt](../../data/validation/linux_migration/smartmallVX/m4-remediation/v0-tests.txt) |
| V1 read-only environment | **PASS** | 35/35 blocking checks. Steal 0.00%, scheduling jitter median/p99 0.111/0.346 ms. | [m3-v1-v2](../../data/validation/linux_migration/smartmallVX/m3-v1-v2/README.md) |
| V2 functional | **PASS** (rerun after remediation) | NetEm **+20.048 ms** (18–23). HTB at 20 Mb/s offered **9.6322 Mb/s** (8.5–10.5; M3 measurement, toolchain unchanged). iperf3 5 Mb/s → 5.0013. New `tc` batch parser checks pass. Cleanup complete. | [v2-functional.json](../../data/validation/linux_migration/smartmallVX/m4-remediation/v2-functional.json) |
| V3 clock gate | **PASS** ×2 consecutive | MONOTONIC vs NTP +24 / −28 ppm (uncertainty 188.6 / 235.7 ppm). 0 steps >5 ms. 0 unbracketed reads. | [m4/V3.md](../../data/validation/linux_migration/smartmallVX/m4/V3.md) |
| V4 RSTP / topology smoke | **PASS** (rerun after remediation) | Root DSW-1, 9 blocked links, 35/43/86 inventory, 72/72 paths, 276/276 pairs, 8/8 events, 0 overruns. Collection 0.149–0.170 s. Startup 23.985 s (WSL2 22.429–22.684). | [m4-remediation README](../../data/validation/linux_migration/smartmallVX/m4-remediation/README.md#v4-rerun) |
| V5 canaries | **PASS** (rerun after remediation) | NONE/F1 55/55. Delay L1/F3 57/57 incl. `clock_integrity`. Delay **+40.063 ms** (39–41). Receivers 4.9954–4.9985 Mb/s. 0 leftovers. | [m4-remediation README](../../data/validation/linux_migration/smartmallVX/m4-remediation/README.md#v5-rerun) |
| V6 16-run precheck | **PASS** (third attempt; see §4) | 16/16 audits incl. clock, 16/16 predictions, 0/144 overruns. Median collection **0.1387 s** (≤0.2907). Guard peak 4,554.6 pkt/s, not tripped. 0 leftovers. OVS daemon unchanged. | [v6-run2/v6-criteria.txt](../../data/validation/linux_migration/smartmallVX/m4-remediation/v6-run2/v6-criteria.txt) |

V1 and V3 were not rerun after remediation. The remediation changed project code only, with no toolchain, kernel, clock configuration or threshold change. V0, V2, V4, V5 and V6 exercise the changed code and were all rerun.

## 3. Blockers found on VMware: causes, corrections, before/after

The first VMware V4 and V6 passed functionally, but they exposed two defects that the WSL2 host had masked. Both are fixed in the project code. No OVS package or system configuration was changed.

### 3.1 Open vSwitch segmentation faults during teardown

**Symptom.** In the first V6 attempt, `ovs-vswitchd` crashed and was auto-restarted by systemd four times (16:51:11, 16:55:28, 17:01:46, 17:08:30 UTC). Each crash fell in the teardown interval of runs 2, 4, 7 and 10. After the last crash, OVSDB was empty. The kernel still held an orphaned `system@ovs-system` datapath with 105 flows and 12 internal ports (`ovs-system`, `s1`–`s11`). The per-run cleanup audit still reported PASS. The runner recorded the stdout of `ovs-vsctl list-br` without checking its exit status, so a failed query looked like "no bridges".

**Cause.** The Ubuntu apport core was symbolicated with the matching dbgsym package (Build ID `101a0f0f…a74efb150`). It faults in `bundle_move(old=NULL, new=NULL)` called from `rstp_run()`. Three crash logs share the executable-relative backtrace, and the fourth differs by four bytes in the same function. The OVS log shows the backing veth devices disappearing just before each crash. Stock Mininet `net.stop()` deletes links before it stops OVS switches. With RSTP enabled, `ovs-vswitchd` is still running the RSTP state machine when its ports vanish underneath it. A root-port change then dereferences port bundles that were already destroyed. The exact upstream lifecycle path is inferred from logs and source. No upstream fix was identified, and none is needed under the corrected ordering.

**Correction** (`src/smartmall/emulation.py`, `scripts/run_small_scenario.py`):

- `stop_network()` deletes all project RSTP bridges in **one checked OVSDB transaction before Mininet deletes any veth**. Normal `net.stop()` still runs in a `finally` block, so cleanup is never skipped if the transaction fails.
- The runner records the `ovs-vswitchd` PID set before and after each run. It also records `stop_error` and a full resource inventory (`cleanup_report`, which now also matches bare switch interfaces such as `s1`).
- The new audit check `cleanup_resources_and_ovs_health` in `src/smartmall/audit.py` rejects any residual resource, stop error or daemon PID change. It applies only to incidents that carry the new field, so historical audit results are unchanged.
- Regression tests: `test_stop_detaches_rstp_bridges_before_links_are_deleted` and `test_cleanup_rejects_an_ovs_restart_even_with_no_bridges`.

| OVS outcome | Before (first V6, 10 runs) | After (corrected attempt 15 runs + V6 rerun 16 runs) |
|---|---|---|
| `ovs-vswitchd` crashes / restarts | 4 | **0**, PID 166183 unchanged since 17:08:31 UTC |
| Residual datapath / interfaces after stop | 105 flows, 12 ports | **none**. Independent before/after snapshots identical. |
| Cleanup audit able to detect a failure | No (unchecked query) | Yes (checked, plus daemon identity) |

### 3.2 Telemetry collection overhead

**Symptom.** The first VMware V4 showed eight-worker collection of 0.7036–0.9216 s versus 0.2750–0.4105 s on WSL2. In the first V6, the median collection was **0.7121 s** (p95 1.0035, max 1.4438) versus the accepted **0.2907 s**. Windows stretched to 4.64–5.43 s. After eight runs the median could no longer reach the threshold, and the campaign was stopped at a boundary.

**Cause.** The topology has 86 qdisc-configured veth endpoints in 25 namespace groups. The root group alone owns 62 interfaces. The legacy sampler started a separate `tc` process for every qdisc and class query, which is **124 serialized process starts** in the root group. The eight-worker pool cannot parallelize within one group, so that group was the critical path. Process creation is much more expensive in this VMware guest than under WSL2. The diagnostic profiles ran without OVS bridges active and isolated the cost:

| Profile (7 samples each, medians) | Value |
|---|---|
| Legacy collector / root-group subprocess alone | 1.620 / 1.612 s |
| Link query only / matched process-count control | 0.109 / 0.509 s |
| Root commands split into four jobs | 0.382 s (insufficient) |
| Interleaved legacy / persistent `tc` batch | **0.805 / 0.207 s** |
| Child system CPU, legacy / batch | 0.747 / 0.312 s |
| Parent Python CPU, legacy / batch | 0.047 / 0.032 s |
| Summed parse wall time, legacy / batch | 0.0069 / 0.0038 s |
| Single `tc` qdisc / class query; OVSDB / appctl query | 4.45 / 4.82 ms; 6.81 / 4.41 ms |

Python parsing, OVS query latency and CPU quota were ruled out. Scheduler contention widened the spread but did not explain the serial critical path.

**Correction** (`src/smartmall/collector.py`, `scripts/run_small_scenario.py`, `scripts/check_environment.py`). Each namespace group now starts **one line-buffered `tc -j -s -batch -` coprocess** and streams its qdisc/class queries to it. The kernel queries, namespace grouping, worker count, per-query `$EPOCHREALTIME` timestamps and CSV fields are unchanged. The JSON output is converted to the existing units. The legacy text sampler remains available (`tc_batch=False`). V2 includes a parser check for the batch path. Regression test: `test_json_batch_preserves_units_counters_and_query_timestamp`. Live V4 compared batch against legacy and found identical interface state and qdisc configuration and no counter decreases.

| Collection outcome | WSL2 accepted precheck | First VMware V6 | Corrected attempt (15 runs) | **V6 rerun (16 runs)** |
|---|---|---|---|---|
| Samples | 288 | 180 | 270 | 288 |
| Median collection | 0.2907 s | 0.7121 s | 0.1532 s | **0.1387 s** |
| p95 / max | 0.4863 / 0.8422 s | 1.0035 / 1.4438 s | — | **0.1886 / 0.3043 s** |
| Window duration range | 4.2386–4.8454 s | 4.6424–5.4319 s | 4.1277–4.4786 s | **4.1127–4.3045 s** |
| Overruns | 0 | 0/90 | 0/135 | **0/144** |

Faster collection is permitted under the existing window audit (V6 criterion). Windows are now closer to the nominal 4 s than on WSL2. Every window-overrun and clock check passed.

## 4. V6 attempt lineage

| Attempt | Campaign | Outcome | Role |
|---|---|---|---|
| 1 (pre-remediation) | `campaign_LARGE_phase4_precheck_20261201T164655Z_da8e54` | 10 finished / 6 unattempted. 10/10 audits and predictions. **FAIL**: timing and 4 OVS restarts. | Diagnosis evidence: [m4/V6-STOP.md](../../data/validation/linux_migration/smartmallVX/m4/V6-STOP.md), 151-file SHA-256 manifest |
| 2 (corrected) | `…20261201T173025Z_861dc0` | Stopped by the operator at a boundary for handover: 15 finished, run 16 unattempted. Independent re-audit 15/15, predictions 15/15. | Evidence only. Derived inventory `m4-remediation/v6-stopped-inventory/`. The original manifest is unchanged (14 rows, `running`). 226-file SHA-256 manifest. |
| 3 (corrected, accepted) | `…20261201T181015Z_5eb079` | **16/16 PASS**, `completed`, 18:10–18:43 UTC, 120–138 s per run | V6 qualification |

All three used `configs/large_phase4_precheck.json` (same SHA-256), seed 2026112902 and the same order. Attempts 2 and 3 used byte-identical source (manifest `source_sha256`). No run was merged across attempts. Attempt 2 was not stitched onto attempt 3, which would have produced a merged lineage. None of these runs enters the production dataset.

## 5. Equivalence with the WSL2 Phase 4B precheck (V6 rerun)

| Condition | Criterion | VMware | WSL2 reference | Verdict |
|---|---|---|---|---|
| L1 LINK_DELAY +20 ms/dir | +40 ± 1 ms on the same 15 pairs | **+40.028 ms**, same 15 pairs, 0% ICMP loss | 15 pairs | PASS |
| L14 LINK_FAILURE reroute | +4 ± 1 ms on the same 2 pairs | **+4.136 / +4.106 ms** | +4.154 / +4.076 ms | PASS |
| L4 LINK_FAILURE reroute | ±2 ± 0.5 ms on the same 5 pairs, sign preserved | **2.08–2.18 ms**, signs match | 2.05–2.08 ms | PASS |
| L14 LINK_LOSS 5%/dir | consistent with configured loss and the loss audit | receiver loss **4.858%**, impaired ICMP 4/63, qdisc drops 323 | 4.795%, 6/63, 319 | PASS |
| L28 LINK_BANDWIDTH 10 Mb/s | audit tolerances | receiver **9.8813 Mb/s** (0.988 of cap), drops 38,034 | 9.5019 Mb/s, 38,731 | PASS |
| L6 LINK_BANDWIDTH 20 Mb/s | audit tolerances | receiver **19.4163 Mb/s** (0.971 of cap), drops 25,904 | 19.1481 Mb/s, 26,149 | PASS |
| Observability classes | 16/16 agree with `precheck_design_check.json` | **16/16** | 16/16 | PASS |
| Clock integrity | auditor 5 ms / 0.2 % | max step 0.01 ms, max rate deviation 0.0004 % | pass | PASS |

The impaired-pair ICMP loss under bandwidth caps (L28 77.8% vs 63.0%, L6 63.0% vs 33.3%) comes from only 27 probes per window. It is a queue-overflow effect classified the same way in both environments, and the receiver goodput sits slightly closer to the cap on VMware. Both are within audit tolerances and do not change any observability class.

## 6. Historical evidence status

- SMALL: full catalogue 2,528/2,528. Rebuilt 165 experiments, 1,431 windows, 19/19 quality checks ([M2.2](VMWARE_M22_VALIDATION.md)).
- Historical re-audit 191 PASS plus 2 documented expected FAIL. Phase 4B reference reproduced 16/16 audits and predictions on this host.
- WSL2 Phase 4C attempts 1 and 2 remain excluded (`configs/excluded_campaigns.json`). All three VMware V6 attempts are preserved under ignored `data/` directories with SHA-256 manifests in the validation evidence. The private apport crash report, core dump and full daemon log stay outside Git in `~/smartmall-m4/remediation/` (source report SHA-256 `5bea819d…f76ff76`).

## 7. Remaining limitations

1. **Upstream OVS defect not fixed.** The fix avoids the crash path by changing the order of operations. A future OVS update or a new teardown path that deletes veths under live RSTP bridges could reintroduce it. The audit now fails any such run, because it rejects a daemon PID change, so the failure would be detected rather than silent.
2. **HTB quantum warnings.** Mininet prints 148–152 per run at the 100/1000 Mb/s link settings, in both crashing and clean runs. No causal link to any failure or measurement was established. They are recorded and treated as benign.
3. **Host-specific timing.** Base RTT, startup (23.985 s vs 22.4–22.7 s) and collection speed differ from WSL2. That is why the dataset must be single-host. WSL2-era LARGE runs remain cross-environment references only.
4. **First-V4 L9 restoration reply gap.** It was 2.014 s in the first VMware V4 versus 1.58 s in Phase 2, and **0.065 s maximum** after remediation. This is consistent with the collector stall contributing, but it was not separately attributed.
5. **V1/V3 not rerun after remediation.** This is justified because they are code-independent. Each tranche's pre-flight reruns both (§8).
6. **Interrupted-tranche resume:** resolved after V7 approval by `--resume-of` (§8). An interrupted raw folder *without* `incident.json` (parent and child both killed) cannot be attributed to a key. It stays evidence only and its key is simply resumed.

## 8. Production readiness and execution strategy

**Assessment: READY.** V7 is approved and the `--resume-of` precondition is implemented and tested: V0 221/221, 0 skipped. It was dry-run validated against the real interrupted V6 attempt.

- Configuration: `configs/large_phase4_dataset.json`, seed 2026112901, 45 conditions × 5 repetitions in 5 tranches of 45 runs. The dry run estimates about 82.5 min and 34.4 MB per tranche. VMware is about 2 min/run, so expect roughly 90 min per tranche including bring-up.
- Resources: 14 GB disk free and about 10 GB RAM available, sufficient for about 175 MB of raw data. Use `screen` (installed; `tmux` is not).

**Per tranche K = 1…5, sequentially, each after review of K−1:**

1. Pre-flight on an idle machine: V1 `check_environment.py`, a 300 s `check_clock.py` NTP gate (must exit 0), resource snapshot (only `ens33`, `lo`; no OVS bridges or namespaces), and record the `ovs-vswitchd` PID. Then `--tranche K/5 --dry-run`.
2. Run inside `screen`: `sudo -n /usr/bin/python3 -B -u scripts/run_small_scenario_campaign.py configs/large_phase4_dataset.json --tranche K/5`. Do **not** use `--stop-on-fail` in production. Individual failures are bounded-retry material, not grounds to abort a tranche.
3. Post-tranche: independent re-audit (`audit_small_scenario.py --campaign`), `analyze_large_pilot.py --compare-design data/validation/large_phase4/design_check.json`, clock/timing/cleanup review, OVS PID unchanged, and a SHA-256 manifest of the tranche's raw, campaign and audit files.
4. Bounded retries of failed keys, after review: `--retry-of <tranche campaign> [earlier retries] --max-attempts 3`, dry run first. The new audit check makes any OVS restart or leak a FAIL, so it becomes a retry, never a silently accepted run.
5. Archive (§5 of the migration plan) and stop for operator review before K+1.

**Interrupted-campaign recovery.** Covers host reboot, killed parent and similar interruptions.

- *What survives:* every finished run already has a manifest row (written after each run), its raw folder, runner log and audit. The manifest keeps `status: running`. The run in flight at the interruption may have a raw folder but no manifest row.
- *Never:* edit, append to or re-status an interrupted manifest, or merge attempts by hand. The interrupted campaign stays immutable evidence.
- *Immediate steps:* (1) wait for or confirm the end of all experiment processes. Do not signal a child mid-run unless the host is unsafe. (2) Run the cleanup check: `ovs-vsctl list-br`, `ovs-dpctl show`, `ip netns`, `ip -br link`. If an OVS restart left an orphaned datapath, remove it only with `ovs-dpctl del-dp system@ovs-system` once OVSDB is verified empty and no workload is running (the M4 procedure). (3) Check that Chrony is synchronized and run a new 300 s clock gate. (4) SHA-256 the surviving files. (5) A raw folder without a manifest row is evidence only, recorded in a derived inventory as in V6. It does not count as an attempt.
- *Completion:* resume first, then retry, as separate linked campaigns (`OPERATIONS.md` §2.10):
  1. `--resume-of <interrupted> [its earlier resumes/retries]` selects exactly the planned keys of the same config (SHA-256), seed and `--tranche` with **no manifest row anywhere in the chain**. Seeds, repetitions, order and runner commands are identical to the plan. Keys with any row (PASS, FAIL, NOT_RUN, AUDIT_ERROR) are never resumed.
     - An unrecorded experiment is **adopted** into the new `_resume` manifest, without being re-run, only if its incident is `completed`, it belongs to the chain, its key and seed match, and a fresh independent audit passes. The manifest records it under `adopted.from_campaign`. Any other unrecorded folder stays evidence only and its key runs again.
     - It refuses: a config/seed/tranche mismatch; rows outside the tranche; legacy rows without condition IDs; an **incomplete lineage** (a missing ancestor, or an existing campaign derived from the chain but not given); an excluded campaign; and any live campaign or runner process (its own sudo wrapper is ignored). It cannot be combined with `--retry-of`.
  2. `--retry-of <whole chain incl. resumes> --max-attempts 3` handles the attempted non-PASS keys, unchanged. It now applies the same lineage, exclusion and live-process guards and points to `--resume-of` when never-attempted keys remain.
  3. The dataset builder still accepts the first PASS per (condition_id, repetition). Resume keys are disjoint from attempted keys, so a resume never creates a duplicate valid attempt.
- *Validation:* `tests/test_resume.py` adds 25 tests:
  - selection, seeds and commands;
  - every audit class excluded;
  - a second interruption (resume of a resume), and complete chains with nothing to do;
  - config, seed, row-seed, tranche and scope refusals;
  - a full lineage of interruption → resume → second interruption → retry → resume → retry, ending with exactly one accepted PASS per key and identical seeds throughout;
  - a retry before a resume;
  - lineage closure in both directions, and the excluded registry;
  - the unrecorded-folder scan and every adoption accept/reject case, including one adoption per key and adopted rows counting as attempted for later resume/retry;
  - live-process detection, and dry-run CLI cases with the manifest byte-identical afterwards.
- *Real-data check:* a dry run against the interrupted V6 attempt `…173025Z_861dc0` (14 rows, run 15 unrecorded, run 16 never started) adopted run 15 (`scn_20261201T180006Z_f4726f`) and scheduled only run 16. Its manifest SHA-256 was unchanged. Under `sudo`, a resume of the complete V6 campaign printed "Nothing to resume" and created nothing. This campaign is not resumed for qualification: V6 was accepted on the full rerun.

The dataset build after five tranches, and the 45 × 5 key-completeness requirement, are unchanged from the migration plan §7.

## 8a. Production progress

| Tranche | Campaign | Verdict | Report |
|---|---|---|---|
| 1/5 | `campaign_LARGE_phase4_dataset_20261201T191101Z_2aecc9` | **PASS**: 45/45 accepted, 45/45 predictions, 0/405 overruns, median collection 0.1339 s, archived 674/674 | [tranche 1](../../data/validation/linux_migration/smartmallVX/production/tranche1/README.md) |
| 2/5 | `campaign_LARGE_phase4_dataset_20261201T210437Z_1e0481` + retry `campaign_LARGE_phase4_dataset_retry_20261201T224435Z_8fcaf8` | **PASS**: 45/45 accepted (46 attempts; 1 stochastic ICMP-loss miss retried), 45/45 predictions, 0/405 overruns, median collection 0.1333 s, archived 692/692 | [tranche 2](../../data/validation/linux_migration/smartmallVX/production/tranche2/README.md) |
| 3/5 | `campaign_LARGE_phase4_dataset_20261201T225545Z_11209e` | **PASS**: 45/45 accepted, 44/45 predictions plus 1 valid operator-accepted disagreement (`c_d2f0655a8c`, transient single-echo loss), 0/405 overruns, slower collection within limits, 0/405 overruns, median collection 0.1449 s, archived 674/674 | [tranche 3](../../data/validation/linux_migration/smartmallVX/production/tranche3/README.md) |
| 4/5 | `campaign_LARGE_phase4_dataset_20261202T004243Z_250ed1` | **PASS**: 45/45 accepted, 45/45 predictions, 0/405 overruns, collection median/p95 0.1372/0.1599 s (back to the tranche 1–2 range), archived 674/674. Cumulative 1–4: 180/180 accepted, 179/180 predictions, builder 19/19 quality checks | [tranche 4](../../data/validation/linux_migration/smartmallVX/production/tranche4/README.md) |
| 5/5 | `campaign_LARGE_phase4_dataset_20261202T024510Z_28bec1` + retries `…115427Z_ad4a77`, `…135230Z_1f15dd` | **PASS**: 45/45 accepted (91 attempts: 44 `clock_integrity` rejections after a VM pause left the guest clock 7.5 h behind, plus 2 transient audit failures), 45/45 predictions, 0/405 overruns, slower collection within limits (median 0.1984 s), archived 1,366/1,366. Main campaign timestamps, including accepted run `scn_20261202T024510Z_e52127`, are guest time about 27,028 s behind real UTC; not altered (provenance only) | [tranche 5](../../data/validation/linux_migration/smartmallVX/production/tranche5/README.md) |
| **All** | 8 campaigns | **COMPLETE**: 225/225 accepted from 272 attempts, 224/225 predictions, 0/2,025 overruns, dataset 225 experiments with 19/19 quality checks, 4,080/4,080 files archived and verified | [consolidated report](../../data/validation/linux_migration/smartmallVX/production/final/README.md) |

**Audit equivalence rule added in tranche 1 (operator-approved).** iperf3 3.22.1 does not abort when a source-isolated sender loses its access link (3.9 exits with "Network is unreachable"). Instead it keeps running and transmits nothing. `traffic_failed_phase_explained` now also accepts that behaviour under the strict conditions documented in the tranche report. Intervals overlapping the injection or restore are exempt; zero transmission is required everywhere inside the failed phase. No threshold changed and the legacy rule is unchanged. The V4–V6 precheck has no source-isolated condition, which is why this surfaced only in production.

## 9. Approval

V7 requires operator review and approval (migration plan §6). Approved by the operator on 2026-12-01. `--resume-of` was implemented afterwards as an approved precondition. Production was later authorized tranche by tranche (see §8a). Nothing has been pushed.
