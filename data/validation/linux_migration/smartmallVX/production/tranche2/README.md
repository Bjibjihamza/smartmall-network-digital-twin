# LARGE Phase 4C tranche 2/5 on smartmallVX — final validation

**Verdict: PASS. 45/45 planned keys each have exactly one accepted, fully valid attempt.** The lineage is main plus one targeted retry. The tranche is archived and verified. Tranche 3 had not started when this report was finalized (all five tranches later passed: see [the consolidated report](../final/README.md)).

## Execution

| Step | Campaign | Window (UTC) | Result |
|---|---|---|---|
| main ([main/](main/)) | `campaign_LARGE_phase4_dataset_20261201T210437Z_1e0481` (`--tranche 2/5`) | 21:04–22:38 (93.5 min) | 44/45 PASS |
| retry1 ([retry1/](retry1/)) | `campaign_LARGE_phase4_dataset_retry_20261201T224435Z_8fcaf8` (`--tranche 2/5 --retry-of <main> --max-attempts 3`) | 22:44–22:46 (2.0 min) | 1/1 PASS |

- Both steps ran through [run-step.sh](run-step.sh) in `screen`, using `configs/large_phase4_dataset.json` with seed 2026112901.
- **Pre-flight PASS before each step:**
  - V1 READY, 0 blocking problems;
  - 300 s NTP clock gate PASS;
  - resources clean (`ens33`, `lo`, 0 datapaths);
  - the dry run matched the plan. The retry dry run selected only `#007 c_7684880faa rep 2, attempt=2`.
- **Post-run for both steps:**
  - zero cleanup diff;
  - `ovs-vswitchd` PID and start time unchanged, and identical across main and retry;
  - Chrony synchronized.
- There was no interruption, so no resume was needed.

## The retried key: `c_7684880faa` (LINK_LOSS L39, 2 %/direction, load 5, rep 2)

**Finding.** Main attempt `scn_20261201T210437Z_2c01f4` failed only `effect_loss_icmp_observed`: 63/63 impaired-pair ICMP probes were received in the failed phase. Everything else about the attempt was valid:
- The impairment was demonstrably active: UDP receiver loss was **2.041 %** against the configured 2.0 % (`effect_loss_receiver_udp` PASS), and other pairs saw 0 % loss.
- The observability prediction mismatch (`probe_visible` predicted, `flow_only` measured) follows directly from that zero-probe-loss outcome.

**Why this is stochastic, not systematic.** Seven impaired pairs × 9 probes give 63 round trips through two 2 % netem stages. The probability that no probe is lost is 0.98^126 ≈ **7.8 %**. The identical tranche-1 condition (`scn_20261201T200640Z_22a220`, same probe count) lost 3/63. No threshold or rule was changed.

**Retry.** Attempt 2, `scn_20261201T224435Z_48ef47`, passed:
- impaired-pair ICMP loss 3.17 %;
- other pairs 0 %;
- UDP 2.194 %;
- prediction agrees.

The failed attempt stays in the immutable main manifest (SHA-256 `e8a5d940…`) and in all evidence. The checker and the builder exclude it as `audit FAIL`.

## Results (full chain, current auditor `771f30bd…`)

| Criterion | Result |
|---|---|
| Collection-time audits | main 44/45, retry 1/1. Independent re-audit identical (no verdict changes). |
| Accepted attempts ([tranche-check-final.json](tranche-check-final.json)) | **45/45 keys, exactly one each**. 46 attempts, 1 rejected. Lineage closed. |
| Observability predictions vs `design_check.json` | **45/45 accepted agree** |
| Per accepted run: clock integrity, OVS/cleanup health, storm guard, plan seed | **45/45** |
| Overruns | **0/405** windows |
| Collection median / p95 / max | **0.1333 / 0.1539 / 0.3017 s** (tranche 1 0.1339; WSL2 limit 0.2907 is a median-based reference) |
| Window duration | 4.111–4.287 s (median 4.133) |
| Max clock step / rate deviation | 0.009 ms / 0.0001 % |
| Storm-guard peak | 6,588.5 pkt/s, never tripped |
| Dataset builder, main + retry (scratch output) | 45 experiments, 405 windows, 1 excluded (the superseded attempt, `audit FAIL`). 18/19 quality checks. `strata_cover_all_folds` needs all five tranches by design. |

[tranche-check-main.json](tranche-check-main.json) is the pre-retry check (FAIL, 44/45), kept as evidence.

## Evidence and archive

- [chain-evidence-sha256.json](chain-evidence-sha256.json) hashes all 692 files: both campaign folders, 46 raw folders and 46 collection-time audits.
- Archived with `archive_evidence.py --execute` (both campaigns): 692 copied, 0 mismatches. Receipt `data/validation/archive_receipts/receipt_20261201T224734Z.json`.
- An independent recheck of the archive against the hash list matched 692/692. The repository copies remain in place.
- Every key in the chain has a PASS at collection time, so no further retry is needed.
