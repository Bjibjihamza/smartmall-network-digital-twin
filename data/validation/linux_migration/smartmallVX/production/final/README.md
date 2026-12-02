# LARGE Phase 4C production campaign on smartmallVX — consolidated final report

**Verdict: COMPLETE.**
- **225/225 planned experiments accepted**: 45 conditions × 5 replicates, each key with exactly one accepted, fully valid attempt.
- **224/225 prediction agreements**, reported separately from acceptance. The one valid disagreement in tranche 3 was accepted by the operator.
- The dataset builder passes **19/19 quality checks**.
- **4,080/4,080 evidence files** are archived and verified.

**Fixed throughout, never modified:** design `configs/large_phase4_dataset.json`, seed 2026112901, auditor `771f30bd…` (operator-approved in tranche 1, before tranche 2), and all thresholds.

## 1. Acceptance and attempts

| Tranche | Campaigns | Attempts | Accepted | Rejected attempts | Prediction agreement | Verdict | Report |
|---|---|---|---|---|---|---|---|
| 1 | 1 | 45 | 45/45 | 0 | 45/45 | PASS | [tranche1](../tranche1/README.md) |
| 2 | 2 (main + retry1) | 46 | 45/45 | 1 | 45/45 | PASS | [tranche2](../tranche2/README.md) |
| 3 | 1 | 45 | 45/45 | 0 | 44/45 (1 valid, operator-accepted) | PASS | [tranche3](../tranche3/README.md) |
| 4 | 1 | 45 | 45/45 | 0 | 45/45 | PASS | [tranche4](../tranche4/README.md) |
| 5 | 3 (main + retry1 + retry2b) | 91 | 45/45 | 46 | 45/45 | PASS | [tranche5](../tranche5/README.md) |
| **Total** | **8** | **272** | **225/225** | **47** | **224/225** | **PASS** | |

- Each tranche was re-checked with the final checker ([checks/](checks/)). Tranche 3 used the documented `--accepted-disagreement=scn_20261201T234944Z_5c7263`.
- Every check shows a closed lineage, exactly one accepted attempt per key, and per-run clock, OVS/cleanup, storm-guard and plan-seed validity.
- Prediction agreement never decides acceptance. Acceptance follows the independent re-audit with the current auditor, exactly as the builder does.

**Operator decisions in force**
1. **Tranche 1, option A:** the audit accepts the iperf3 3.22.1 source-isolation behaviour (`sender_observed_isolation`), with thresholds unchanged. `c_60b7f142ea` was accepted on its original attempt, and its manifest row stays `FAIL` (immutable).
2. **Tranche 3, option A:** `scn_20261201T234944Z_5c7263` (`c_d2f0655a8c`, DSW-2 failure) is valid and accepted as measured. Three PC-SHOP-04 pairs each lost one echo about 1.4 s after injection. This is consistent with a brief forwarding interruption, possibly during RSTP reconvergence; the cause is not confirmed. The prediction is unchanged, and the run was not rerun.

## 2. Exclusions (47 attempts, all preserved)

| Reason (unchanged auditor) | Count | Where | Replacement |
|---|---|---|---|
| `clock_integrity`: guest clock slewing at +8.33 % after a VM pause | 44 | tranche 5 main | tranche 5 retry1 (42) and retry2b (2) |
| `effect_loss_icmp_observed`: 0/63 probe loss at 2 %/direction (P ≈ 7.8 %) | 1 | tranche 2 main | tranche 2 retry1 |
| `connectivity_signature_matches_expectation`: transient L1-failure disruption | 1 | tranche 5 retry1 | tranche 5 retry2b (attempt 3) |
| `rtt_recovered_path_delay`: 6.955 ms recovered-phase shift on L28 loss | 1 | tranche 5 retry1 | tranche 5 retry2b (attempt 3) |

- Every rejected attempt keeps its raw data, collection-time audit, independent re-audit and immutable manifest row.
- No accepted attempt was chosen by prediction agreement.
- One gate-only failure (tranche 5 `retry2/`, a pre-flight refusal under host load) produced no campaign.

## 3. Dataset ([dataset/](dataset/); build output is scratch, not committed)

`build_small_dataset.py --topology topologies/large.json` over all 8 campaigns produced:
- **225 experiments**, **2,025 windows**, 72,900 pair rows and 174,150 interface rows;
- **19/19 quality checks PASS**, including `strata_cover_all_folds` and `each_experiment_in_exactly_one_fold`;
- **47 excluded**, exactly the attempts in §2.

The design is a 45-condition × 5-replicate balance, which the builder confirmed.

## 4. Timing (accepted runs; WSL2 collection reference median limit 0.2907 s)

| Tranche | Collection median | p95 | Max | Max window | Overruns |
|---|---|---|---|---|---|
| 1 | 0.1339 s | 0.1551 s | 0.2297 s | 4.196 s | 0/405 |
| 2 | 0.1333 s | 0.1539 s | 0.3017 s | 4.287 s | 0/405 |
| 3 | 0.1449 s | 0.2154 s | 0.4155 s | 4.416 s | 0/405 |
| 4 | 0.1372 s | 0.1599 s | 0.2005 s | 4.187 s | 0/405 |
| 5 | 0.1984 s | 0.3550 s | 0.8217 s | 4.824 s | 0/405 |
| **All** | | | | | **0/2,025** |

- All limits were respected.
- Tranches 3 and 5 were slower, which is consistent with host-side load. In tranche 5 the slowdown is concentrated in retry1, which ran at a guest load average of 8–9. Tranche 4 returned to the baseline.
- The causes of the slowdowns were not established.

## 5. Clock stability

| Tranche | Max clock step | Max rate deviation (accepted runs) | Pre-flight 300 s gate |
|---|---|---|---|
| 1 | 0.027 ms | 0.0006 % | PASS |
| 2 | 0.009 ms | 0.0001 % | PASS, PASS |
| 3 | 0.111 ms | 0.0024 % | PASS |
| 4 | 0.017 ms | 0.0005 % | PASS |
| 5 | 0.108 ms | 0.0027 % | PASS on stale state (main), PASS (retry1), FAIL (retry2, no run), PASS (retry2b) |

The limits are 5 ms per step and 0.2 % rate deviation; every accepted run is far inside them.

**The tranche 5 clock incident** is detailed in the [tranche 5 report](../tranche5/README.md):
- A VM pause left the guest about 7.5 h behind real time. Chrony then slewed at +8.33 %.
- The run-time `clock_integrity` check rejected all 44 affected runs.
- After `chronyc makestep` (26,585.77 s) and verification against external time, every retry run was clean.

**Open item: pre-flight procedure gap.** The gate does not check that chrony's tracking state is fresh, so it can pass on a stale state after a VM pause. The run-time check is the effective backstop. Hardening the pre-flight would be a procedure change for the operator to decide on.

**Provenance note.** The tranche 5 main campaign ID and timestamps, including those of its one accepted run `scn_20261202T024510Z_e52127`, are about 7.5 h behind real UTC. Relative timing within each run is unaffected.

## 6. OVS and cleanup

- Every one of the 8 wrapper steps that ran a campaign had a zero resource diff before and after: only `ens33` and `lo`, 0 datapaths, no namespaces and no leftover processes.
- The `ovs-vswitchd` PID and start time were unchanged for every step.
- Every accepted run reports `cleanup_resources_and_ovs_health` PASS, `resources_after_stop.clean`, an unchanged OVS daemon, no post-run cleanup and an untripped storm guard. The highest guard peak was 6,937.8 pkt/s.
- No OVS crash occurred during production.
- The tranche 5 main wrapper exited `rc=1` only because its post-run clock status failed (`NTPSynchronized=no` during the slew). Its cleanup diff was empty, and the OVS daemon was unchanged.

## 7. Archive integrity ([archive-verification.json](archive-verification.json))

| Tranche | Files | Receipt |
|---|---|---|
| 1 | 674 | `receipt_20261201T205431Z.json` |
| 2 | 692 | `receipt_20261201T224734Z.json` |
| 3 | 674 | `receipt_20261202T003257Z.json` |
| 4 | 674 | `receipt_20261202T021646Z.json` |
| 5 | 1,366 | `receipt_20261202T135928Z.json` |
| **Total** | **4,080** | each copy verified at copy time, 0 mismatches |

**Final independent verification:** for all 4,080 files, the SHA-256 of both the repository copy and the archive copy equals the hash recorded at collection. Result 4,080/4,080.
- The files cover every campaign folder, raw folder and collection-time audit of all 8 campaigns, rejected attempts included.
- The repository copies remain in place. Raw data and private crash files are not committed.
