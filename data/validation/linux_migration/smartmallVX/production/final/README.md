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

- Each tranche was re-checked with the final checker ([checks/](checks/)). The tranche 1 and 2 `tranche-check-final.json` files were produced by the earlier checker, before the `prediction_agreement` field existed. Their attempt and acceptance counts match `checks/`. Tranche 3 used the documented `--accepted-disagreement=scn_20261201T234944Z_5c7263`.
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

**Provenance note.** The tranche 5 main campaign ID and timestamps, including those of its one accepted run `scn_20261202T024510Z_e52127`, are guest time **27,028 s (7 h 30 min 28 s) behind real UTC**. The accepted run actually ran at about 10:15:38–10:17:37 UTC.
- This offset is carried unchanged into the dataset (`experiments.csv` timestamps, `experiment_id`, `campaign_id`), and the [dataset card](dataset/dataset-report.md) notes it.
- Relative timing within the run is unaffected.
- Chronological order across campaigns is preserved: guest 02:45 still falls after tranche 4's end (02:15) and before retry1 (11:54 UTC).
- The timestamps were deliberately not altered.

### 5a. Proposed pre-flight hardening (not implemented; operator decision)

**Why the current gate missed it.** The wrapper's `NTPSynchronized` check read chrony's pre-pause state. The 300 s gate queries NTP itself, but it evaluates only elapsed-rate differences: each SNTP offset is taken against `CLOCK_MONOTONIC_RAW`, and the constant term is discarded by design. So a wall-clock offset of any size passes.

**Proposal.** These are pre-flight refusals only. Run-time acceptance criteria and historical results are unchanged.
1. **Absolute offset in the gate.** In `check_clock.py --reference ntp`, read `CLOCK_REALTIME` alongside each SNTP exchange. Compute `offset_real = server_time − realtime_mid` per server, and take the median across servers (≥ 2 agreeing) at the start and the end of the gate. Refuse if |offset_real| > 0.25 s; refusing if it exceeds max(0.25 s, the median exchange delay) is also acceptable.
   - The check is independent of chrony, so it would have refused the tranche 5 main launch by about 27,000 s.
   - 0.25 s is far above SNTP jitter (exchange delays here are 30–90 ms), so it does not add false refusals.
2. **chrony freshness and agreement, immediately before the gate.**
   - Run `chronyc -a burst 4/4` and wait at most 60 s.
   - Require `chronyc -c tracking` to report a reference time no older than 120 s, |system-time offset| ≤ 5 ms (the existing step tolerance), `Leap status Normal`, and a residual frequency within the existing 0.2 % rate tolerance.
   - Require `chronyc -c sources` to show at least 2 selectable sources with LastRx ≤ 120 s.
   - Refuse while chrony is still slewing a large correction: |last offset| or |system time| > 5 ms.
3. **Pause and slew evidence in the journal since the previous step.** Refuse if `journalctl -k` shows `soft lockup` or `clocksource` watchdog messages, or if chrony's journal shows `System clock wrong by`, `stepped` or `Can't synchronise` since the last completed step. The operator then decides whether to step the clock (`chronyc makestep`) and re-gate.
4. **The same absolute-offset check in the wrapper's post-run `clock_status`**, recorded for provenance, so that a pause during a campaign is flagged even when the per-run rate check passes.

Optional host configuration (also an operator decision): `makestep 1 -1` would let chrony step large offsets at any time rather than slewing for days. Any step during a run would still be rejected by `clock_integrity` (5 ms step tolerance), so acceptance would not change.

Implementing items 1–4 is a procedure and code change. It would need its own tests: a simulated constant realtime offset must be refused, and a normal host must pass. A re-qualification gate should run before any further campaign.

## 6. OVS and cleanup

- Every one of the 8 wrapper steps that ran a campaign had a zero resource diff before and after: only `ens33` and `lo`, 0 datapaths, no namespaces and no leftover processes.
- The `ovs-vswitchd` PID and start time were unchanged for every step.
- Every accepted run reports `cleanup_resources_and_ovs_health` PASS, `resources_after_stop.clean`, an unchanged OVS daemon, no post-run cleanup and an untripped storm guard. The highest guard peak was 6,937.8 pkt/s.
- No OVS crash occurred during production.
- The tranche 5 main wrapper exited `rc=1` only because its post-run clock status failed (`NTPSynchronized=no` during the slew). Its cleanup diff was empty, and the OVS daemon was unchanged.
- The tranche 1 main wrapper also exited `rc=1`. The cause was the `analyze_large_pilot.py` crash on the load-0 idle control (`TypeError` on a missing `flow_relation`), which was fixed in `578bffa` and re-run as `analysis-corrected.json`. Its cleanup diff was empty, and the OVS daemon was unchanged.
- **Step count, verified from the evidence:** 9 wrapper invocations. **8** of them ran a campaign (each has `campaign.txt`, an empty `cleanup.diff` and identical `ovs-before`/`ovs-after`), and 1 was the tranche 5 `retry2` pre-flight gate refusal with no campaign. Commit `33f53b3` stated "10" in error; `031f304` corrected it to 8.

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
