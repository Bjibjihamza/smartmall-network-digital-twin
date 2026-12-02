# LARGE Phase 4C tranche 4/5 on smartmallVX — final validation

**Verdict: PASS.**
- **45/45 accepted experiments**: every planned key has exactly one accepted, fully valid attempt.
- **45/45 prediction agreements.** No disagreement, no retry, no resume.
- The evidence is archived and verified. Tranche 5 had not started when this report was finalized (all five tranches later passed: see [the consolidated report](../final/README.md)).

## Execution

- **Campaign:** `campaign_LARGE_phase4_dataset_20261202T004243Z_250ed1`. It used `configs/large_phase4_dataset.json`, seed 2026112901, `--tranche 4/5`, and ran 45 runs at 00:42–02:15 UTC (93.0 min) through [run-step.sh](run-step.sh). The configuration, seeds, auditor and criteria are unchanged.
- **Pre-flight PASS:** V1 READY, 300 s NTP clock gate, clean resources, and a dry run that matched the plan.
- **Post-run:** zero cleanup diff. `ovs-vswitchd` PID and start time unchanged. Chrony synchronized.
- The manifest is immutable, SHA-256 `fa2cc18b…`.

## Results

| Criterion | Result |
|---|---|
| Collection-time audits / independent re-audit (auditor `771f30bd…`) | **45/45 PASS**, identical |
| Accepted experiments ([tranche-check-final.json](tranche-check-final.json)) | **45/45 keys, one attempt each**. Lineage closed. |
| Prediction agreement vs `design_check.json`, reported separately | **45/45** |
| Per run: clock, OVS/cleanup, storm guard, plan seed | 45/45 |
| Overruns | **0/405** |
| Window duration | 4.116–4.187 s (median 4.137) |
| Max clock step / rate deviation | 0.017 ms / 0.0005 % |
| Storm-guard peak | 4,696.0 pkt/s, never tripped |

## Collection timing compared with tranche 3

| Tranche | Median | p95 | Max | Max window | Max clock step | Overruns |
|---|---|---|---|---|---|---|
| 1 | 0.1339 s | 0.1551 s | 0.2297 s | 4.196 s | 0.027 ms | 0/405 |
| 2 | 0.1333 s | 0.1539 s | 0.3017 s | 4.287 s | 0.009 ms | 0/405 |
| 3 | 0.1449 s | 0.2154 s | 0.4155 s | 4.416 s | 0.111 ms | 0/405 |
| **4** | **0.1372 s** | **0.1599 s** | **0.2005 s** | **4.187 s** | **0.017 ms** | **0/405** |

Tranche 4 timing is back in the tranche 1–2 range: p95 −26 % and max −52 % compared with tranche 3. This is consistent with the tranche 3 slowdown being a transient operational effect, not a trend. Its cause was not established. All limits were respected in every tranche.

## Cumulative validation, tranches 1–4 ([cumulative/](cumulative/))

The tranche checker was rerun for each earlier chain with the current checker. Tranche 3 used the documented `--accepted-disagreement=scn_20261201T234944Z_5c7263`.

| Tranche | Campaigns | Attempts | Accepted | Prediction agreement | Verdict |
|---|---|---|---|---|---|
| 1 | main | 45 | 45/45 | 45/45 | PASS |
| 2 | main + retry1 | 46 | 45/45 | 45/45 | PASS |
| 3 | main | 45 | 45/45 | 44/45 (1 valid, operator-accepted disagreement) | PASS |
| 4 | main | 45 | 45/45 | 45/45 | PASS |
| **1–4** | 5 campaigns | **181** | **180/180** | **179/180** | **PASS** |

**Dataset builder over all five campaigns** ([dataset-report.md](cumulative/dataset-report.md), [quality_report.json](cumulative/quality_report.json), [build_manifest.json](cumulative/build_manifest.json); scratch output, not committed):
- 180 experiments, 1,620 windows, 58,320 pair rows and 139,320 interface rows.
- **19/19 quality checks pass**. `strata_cover_all_folds` now passes because four replicates are present.
- 1 excluded: the superseded tranche 2 attempt `scn_20261201T210437Z_2c01f4` (`audit FAIL`), as expected.
- The builder accepts by audit only. Prediction agreement does not affect dataset membership.

## Evidence and archive

- [chain-evidence-sha256.json](chain-evidence-sha256.json) hashes all 674 files: the campaign folder, 45 raw folders and 45 collection-time audits.
- Archived with `archive_evidence.py --execute`: 674 copied, 0 mismatches. Receipt `data/validation/archive_receipts/receipt_20261202T021646Z.json`.
- An independent recheck of the archive matched 674/674. The repository copies remain in place.
- The wrapper and checker are copied here.
