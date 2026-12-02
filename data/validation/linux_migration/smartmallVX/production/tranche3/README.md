# LARGE Phase 4C tranche 3/5 on smartmallVX — final validation

**Verdict: PASS (operator decision A, 2026-12-02).**
- **45/45 accepted experiments**: every planned key has exactly one accepted, fully valid attempt.
- **44/45 prediction agreements.**
- **One valid prediction disagreement**: `scn_20261201T234944Z_5c7263`, accepted as measured. It was not rerun.

The design prediction and the acceptance criteria are unchanged, and no replacement result was selected. The evidence is archived and verified. Tranche 4 had not started when this report was finalized (all five tranches later passed: see [the consolidated report](../final/README.md)).

## Execution

- **Campaign:** `campaign_LARGE_phase4_dataset_20261201T225545Z_11209e`. It used `configs/large_phase4_dataset.json`, seed 2026112901, `--tranche 3/5`, and ran 45 runs at 22:55–00:31 UTC (95.5 min) through [run-step.sh](run-step.sh).
- **Pre-flight PASS:** V1 READY, 300 s NTP clock gate, clean resources, and a dry run that matched the plan.
- **Post-run:** zero cleanup diff. `ovs-vswitchd` unchanged. Chrony synchronized.
- No interruption, no resume, no retry.

## Results

| Criterion | Result |
|---|---|
| Collection-time audits / independent re-audit (auditor `771f30bd…`) | **45/45 PASS**, identical |
| Accepted experiments ([tranche-check-final.json](tranche-check-final.json)) | **45/45 keys, one attempt each**. Lineage closed. |
| Observability predictions vs `design_check.json` | **44/45 agree**. 1 valid disagreement, `c_d2f0655a8c` (below), operator-accepted. |
| Per run: clock, OVS/cleanup, storm guard, plan seed | 45/45 |
| Overruns | **0/405** |
| Collection median / p95 / max | 0.1449 / 0.2154 / 0.4155 s. See the operational observation below. |
| Window duration | 4.119–4.416 s (median 4.144) |
| Max clock step / rate deviation | 0.111 ms / 0.0024 % |
| Storm-guard peak | 6,338.1 pkt/s, never tripped |
| Dataset builder, tranche alone (scratch output) | 45 experiments, 405 windows, 0 excluded. 18/19 quality checks. `strata_cover_all_folds` needs all five tranches by design. |

Details: [main/](main/), [tranche-check-final.json](tranche-check-final.json). [tranche-check-main.json](tranche-check-main.json) is the pre-decision check, kept as evidence: FAIL, because the per-run prediction gate rejects the run.

## Valid prediction disagreement: `c_d2f0655a8c` (NODE_FAILURE DSW-2, flow F1 at 5 Mb/s, rep 3)

Run `scn_20261201T234944Z_5c7263` was **predicted `probe_invisible` and measured `probe_degradation`**. All 54 audit checks passed.

**Observation**
- Three probe pairs involving PC-SHOP-04 each lost **one echo of three**: with CAMERA-02, HVAC-CONTROLLER and POS-RETAIL-02.
- All three losses were in the first failed window (w04), at 23:51:04.53–.56 UTC, about **1.4 s after the DSW-2 failure injection** (23:51:03.10).
- No other probe was lost in w04–w06, and no pair showed a delay shift (other pairs' max shift 0.138 ms).
- UDP flow F1 lost 0.3 packets per failed window on average. The run's collection timing was normal (median 0.133 s).

**Interpretation, not confirmed.** The pattern is a brief transient: simultaneous single losses on pairs that share one endpoint, just after injection. It is consistent with a short forwarding interruption, possibly during RSTP reconvergence around the failed switch. The run's evidence does not establish the cause, and it is not presented as confirmed.

**History of the same condition:** 0 of 5 earlier runs showed it. WSL2 Phase 3 gave 3/3 `interface_only`, and VMware tranches 1–2 gave 2/2 `interface_only`.

**Decision (operator, option A).**
- The run is valid and accepted as measured.
- The design prediction stays `probe_invisible`. The acceptance criteria are unchanged.
- No rerun, and no result was selected on prediction agreement.
- The checker records the decision explicitly: `check-tranche.py 3/5 … --accepted-disagreement=scn_20261201T234944Z_5c7263`. The option exempts only the named run from the per-run agreement gate, only if that run is accepted and actually disagrees, and reports agreement separately. With the same checker, tranches 1–2 are unchanged (PASS), and a wrong experiment ID fails.

## Operational observation: slower collection

Collection was slower than in tranches 1–2:

| Tranche | Median | p95 | Max |
|---|---|---|---|
| 1–2 | 0.133 s | 0.154–0.155 s | 0.30 s |
| 3 | 0.145 s | 0.215 s | 0.416 s |

Window durations reached 4.416 s (median 4.144 s), and the largest clock step was 0.111 ms. **All limits were respected, and no window overran (0/405).** The median stays within the 0.2907 s WSL2 reference, the clock gates passed, and the storm guard never tripped. The slowest runs are spread across fault types (LINK_DELAY, NODE_FAILURE, LINK_FAILURE, NONE), so the slowdown is not linked to any condition. Its cause, possibly host-side load, was not established. Tranche 4 timing should be compared against this.

## Evidence and archive

- [chain-evidence-sha256.json](chain-evidence-sha256.json) hashes all 674 files: the campaign folder, 45 raw folders and 45 collection-time audits.
- Archived with `archive_evidence.py --execute`: 674 copied, 0 mismatches. Receipt `data/validation/archive_receipts/receipt_20261202T003257Z.json`.
- An independent recheck of the archive matched 674/674. The repository copies remain in place.
- The manifest is unchanged (`a8c5ef74…`), and no retry campaign exists. The wrapper and checker are copied here.
