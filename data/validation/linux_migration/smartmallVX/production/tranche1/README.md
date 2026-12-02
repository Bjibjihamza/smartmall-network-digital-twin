# LARGE Phase 4C tranche 1/5 on smartmallVX — final validation

**Verdict: PASS. 45/45 planned keys each have exactly one accepted, fully valid attempt.** The tranche is archived and verified. Tranche 2 had not started when this report was finalized (all five tranches later passed: see [the consolidated report](../final/README.md)).

## Execution

- **Campaign:** `campaign_LARGE_phase4_dataset_20261201T191101Z_2aecc9`. It used `configs/large_phase4_dataset.json`, seed 2026112901, `--tranche 1/5`, and ran 45 runs at 19:11–20:43 UTC (92.5 min) in `screen`, via [run-step.sh](run-step.sh).
- **Pre-flight PASS:**
  - V1 READY, 0 blocking problems ([preflight.json](main/preflight.json));
  - 300 s NTP clock gate PASS ([clock-gate.json](main/clock-gate.json));
  - resources clean (`ens33`, `lo`, 0 datapaths);
  - the dry run matched the plan.
- **Post-run:** zero cleanup diff. `ovs-vswitchd` PID and start time unchanged. Chrony synchronized.
- **No interruption, so no resume.** No retry was needed (see below). The lineage is a single campaign.

## Results

| Criterion | Result |
|---|---|
| Collection-time audits (immutable manifest) | 44/45 PASS (`c_60b7f142ea` FAIL, see below) |
| Independent re-audit, auditor at collection ([re-audit.txt](main/re-audit.txt)) | 44/45, identical to collection |
| Independent re-audit, corrected auditor `771f30bd…` ([re-audit-corrected.txt](main/re-audit-corrected.txt)) | **45/45 PASS**. Only `scn_20261201T201045Z_e43af3` changed, FAIL→PASS. |
| Observability predictions vs `design_check.json` ([analysis-corrected.json](main/analysis-corrected.json)) | **45/45 agree** |
| Per accepted run: clock integrity, OVS/cleanup health, storm guard, plan seed ([tranche-check-final.json](tranche-check-final.json)) | **45/45** |
| Overruns | **0/405** windows |
| Collection median / p95 / max | **0.1339 / 0.1551 / 0.2297 s** (V6 0.1387; WSL2 limit 0.2907) |
| Window duration | 4.1147–4.1958 s |
| Max clock step / rate deviation | 0.027 ms / 0.0006 % |
| Storm-guard peak | 4,749.8 pkt/s, never tripped |
| Dataset builder, tranche alone (scratch output) | 45 experiments, 405 windows, **0 excluded**. 18/19 quality checks. `strata_cover_all_folds` needs all five tranches by design. |

## The `c_60b7f142ea` correction (operator-approved option A)

**Finding.** The condition is LINK_FAILURE L11, which isolates flow F1's source. It failed only the sender-abort part of `traffic_failed_phase_explained`.
- iperf3 3.9 (WSL2, `scn_20261130T191151Z_9dccfb`) exits `rc=1` with "Network is unreachable".
- iperf3 3.22.1 keeps running, reports 0 b/s in every interval after the injection, and exits `rc=0`.
- The destination NIC part passed: 0.003 / 0.036 / 0.10 Mb/s against the 0.25 Mb/s limit.

**Rule change** (`src/smartmall/audit.py`, `sender_observed_isolation`). The original abort criterion is kept verbatim. An equivalent alternative is accepted only if all of these hold:
- a clean client exit (rc 0, no error, report present);
- transmission in every interval entirely before the injection call;
- **zero bytes and packets in every interval entirely inside the failed phase**;
- gap-free sender intervals covering every failed window.

Intervals overlapping the injection (call start − margin to injection + margin) or the restore (± margin) are **transition intervals**, exempt because they may carry legitimate pre-injection or post-restore traffic. The margin is the audit's existing alignment margin (0.5 s, 0.65 s imprecise). The destination-NIC requirement (< 5% of offered) still applies on both paths. No numerical threshold changed.

**Validation:**
- 16 tests in `tests/test_source_isolation_audit.py`:
  - both iperf3 behaviours;
  - transition intervals at injection and at restore;
  - false positives: traffic inside the failed phase or in the settle gap, packets without bytes, a sender that never sent, reports ending early, an interval gap, a missing or errored report, a non-zero exit without the unreachable message, destination-NIC traffic on either path, and a destination-isolated flow.
- A mutation that removes the transition exemptions fails 5 of them.
- V0 **237/237**, 0 skipped.
- Old versus new auditor on all **23 source-isolated incidents** on this host (344 scanned: WSL2 pilot, precheck, attempts, VMware V6 and tranche 1): 22 unchanged, 1 changed (the target run).

**Why no retry.** The experiment itself was valid; only the audit rule failed to recognise the newer iperf3 behaviour. Both the builder and the checker accept attempts by independent re-audit with the current auditor, so the original attempt is the accepted one. A retry would only add a duplicate valid attempt that the builder excludes.
- The manifest row keeps its collection-time verdict `FAIL`. The manifest is immutable; SHA-256 `dcfee9c5…f0620a3` is unchanged.
- **Caveat:** `--retry-of` reads collection-time verdicts. For this chain it would still offer `c_60b7f142ea`, so do not retry tranche 1.

## Evidence and archive

- 674 campaign/raw/audit files were hashed before the rule change ([main-evidence-sha256.json](main-evidence-sha256.json)).
- Archived with `archive_evidence.py --execute`: 674 copied, 0 mismatches. Receipt `data/validation/archive_receipts/receipt_20261201T205431Z.json`. An independent recheck of the archive against the pre-change hash list matched 674/674. The repository copies remain in place.
- The original re-audit and analysis are preserved next to the corrected ones. The wrapper and checker are copied here.
