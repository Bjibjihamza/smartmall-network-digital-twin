# LARGE Phase 4C tranche 5/5 on smartmallVX — final validation

**Verdict: PASS.**
- **45/45 accepted experiments**: every planned key has exactly one accepted, fully valid attempt.
- **45/45 prediction agreements.**
- 91 attempts in 3 campaigns. 46 attempts were rejected by the unchanged auditor and are preserved as evidence.
- The configuration, seeds, auditor and acceptance criteria are unchanged. The evidence is archived and verified.

## Chain

| Step | Campaign | Result | Evidence |
|---|---|---|---|
| main | `campaign_LARGE_phase4_dataset_20261202T024510Z_28bec1` (`--tranche 5/5`), manifest `414c23ef…` | 1/45 PASS. 44 `clock_integrity` FAIL (guest clock incident, below). | [main/](main/) |
| retry1 | `campaign_LARGE_phase4_dataset_retry_20261202T115427Z_ad4a77` (`--retry-of main`), manifest `52a2faf9…` | 42/44 PASS. 2 transient audit FAILs (below). | [retry1/](retry1/) |
| retry2 | none: the pre-flight clock gate FAILED, so the wrapper did not start a campaign | loopback flow rate off by 1.49 % (tolerance 0.5 %) | [retry2/](retry2/) |
| retry2b | `campaign_LARGE_phase4_dataset_retry_20261202T135230Z_1f15dd` (`--retry-of main retry1`, attempt 3/3), manifest `18838a4d…` | 2/2 PASS | [retry2b/](retry2b/) |

Every step ran through [run-step.sh](run-step.sh) with the full pre-flight. Each step had a zero cleanup diff and the same `ovs-vswitchd` PID and start time before and after. The checker, [tranche-check-final.json](tranche-check-final.json), reports a closed lineage, 45/45 keys with exactly one accepted attempt, and 0/405 overruns.

**Accepted attempts:**
- 1 from main: `scn_20261202T024510Z_e52127`;
- 42 from retry1;
- 2 from retry2b.

## Incident 1: guest clock 7.5 h behind after a VM pause (44 rejected runs)

**Timeline (guest clock)**
- **02:38:39:** the kernel logs `watchdog: BUG: soft lockup - CPU#1 stuck for 30s` in the idle halt loop. This is the usual signature of the VM being paused, for example by host sleep. It happened after tranche 4 finished and before tranche 5 was launched.
- **On resume:** the guest clock was not stepped, so it stayed about 27,000 s (7.5 h) behind real time.
- **02:39–02:45, pre-flight:** chrony still reported its pre-pause reference (`Ref time 02:24:52`, offset 0.5 ms), with `NTPSynchronized=yes`. **The 300 s clock gate passed on that stale state.** It measures clock rate against NTP over the gate interval, and the offset had not been detected yet.
- **02:47:22:** chrony logs `System clock wrong by 27028.161367 seconds`. Because `makestep 1 3` only allows stepping during start-up, chrony slewed at its maximum rate instead. That made `CLOCK_MONOTONIC` run **+8.33 %** fast against `CLOCK_MONOTONIC_RAW`.

**Detection.** Every later run (#2–#45) failed only `clock_integrity`: rate deviation 8.33 % against a tolerance of 0.2 %, measured in all 9 windows. The run-time check caught exactly what the stale pre-flight missed, so no distorted measurement was accepted. All 45 runs still had predictions that agreed.

**Recovery**
- At 11:46:19 UTC, after the campaign ended and with nothing running, the clock was stepped once with `chronyc makestep`. Chrony logged `System clock was stepped by 26585.767640 seconds`.
- The result was checked against an external HTTP `Date` header (identical to the second), and fresh NTP samples were within ±6 ms.
- The retry's own pre-flight clock gate passed. Every retry run recorded a rate deviation of 0.0027 % or less.

**Accepted run from main.** `scn_20261202T024510Z_e52127` (#1) ran at 02:45:10–02:47:09 guest time, which is before slewing began. It passed all audit checks, including `clock_integrity` (rate deviation 0.000 %, no step), so it is accepted under the unchanged criteria.
- **Provenance note:** its absolute timestamps are guest time, which was **27,028 s (7 h 30 min 28 s) behind real UTC**. That is chrony's measured offset at 02:47:22; the clock ran at its normal rate from the resume until slewing began. The run actually took place at about **10:15:38–10:17:37 UTC** on 2026-12-02. Its measurement windows span guest 02:46:09–02:47:02, so the last window ended 20 s before slewing began. The same offset applies to the main campaign's ID (`…20261202T024510Z…`), its start timestamp, the IDs of the 44 rejected runs, and the guest-time files in `main/`. While slewing, the offset shrank by about 8.3 % of elapsed time, so the main campaign's later timestamps are offset by slightly less (about 26,586 s when the clock was stepped at 11:46:19 UTC). The timestamps were deliberately not altered.
- All measurements inside a run use one consistent guest clock, so no measured quantity is affected. Only the absolute wall-clock labels are.

**Procedure gap (not changed here).** Two blind spots combined:
1. The wrapper's `NTPSynchronized=yes` check read chrony's pre-pause state. Chrony had not yet polled since the resume.
2. The 300 s gate (`check_clock.py --reference ntp`) queries NTP servers itself, but it records each SNTP offset against `CLOCK_MONOTONIC_RAW` and evaluates only differences over time, which is the elapsed rate. It never compares `CLOCK_REALTIME` with server time, so a constant wall-clock offset of any size passes it by design.

A proposed freshness and offset check is in the [consolidated report §5a](../final/README.md). It is not implemented.

## Incident 2: two transient audit failures in retry1 under host load

| Key | Attempt (retry1) | Failed check | Detail | Final attempt (retry2b) |
|---|---|---|---|---|
| `c_9a453c20a3` LINK_FAILURE L1, rep 5 | `scn_20261202T120246Z_f0431a` | `connectivity_signature_matches_expectation` | 3 pairs to SRV-DNS (from CLIENT-GUEST-01, POS-RETAIL-01 and PRINTER-ADM) were unreachable in w04–w05 and reachable again in w06. The design expects 0 disrupted pairs. Its prediction therefore also disagreed (`disruption`). | `scn_20261202T135230Z_583ecd` PASS |
| `c_79bb32f929` LINK_LOSS L28 5 %, rep 5 | `scn_20261202T132951Z_672e09` | `rtt_recovered_path_delay` | max \|median(min RTT) recovered − healthy\| = 6.955 ms (limit 2.0 ms) | `scn_20261202T135516Z_ed06a7` PASS |

- Both conditions passed in all four earlier tranches. The L1 failure looks like delayed reconvergence, and the L28 one like a residual RTT shift after recovery. Neither cause was established.
- retry1 ran under heavy guest load (load average 8–9 on 4 vCPUs at its end). Its collection timing was the slowest of the campaign (below).
- Each key used its third and final attempt (`--max-attempts 3`).
- Both failed attempts are preserved and excluded as `audit FAIL`.

## Incident 3: retry2 pre-flight gate refused a loaded host

- The first launch of the final retry (evidence in `retry2/`) failed the 300 s clock gate. The paced loopback flow was off by 1.49 % against a 0.5 % tolerance. In all seven earlier production gates it was at most 0.14 %.
- Clock-rate measurements in that gate were normal: window rate 0.000 %, raw/mono/real within 4 ppm of NTP, no steps. The gate started while the guest load average was still about 8.
- No campaign was started. The identical retry was relaunched into `retry2b/` once load had fallen to 0.40. Its gate passed.
- No criterion was changed.

## Timing and clock (accepted runs)

| Campaign | Accepted runs | Collection median / p95 / max |
|---|---|---|
| main | 1 | 0.1269 / 0.147 / 0.161 s |
| retry1 | 42 | **0.1995 / 0.3645 / 0.8217 s** |
| retry2b | 2 | 0.1999 / 0.271 / 0.289 s |
| **Tranche 5** | 45 | 0.1984 / 0.355 / 0.8217 s. Windows 4.118–4.824 s. **0/405 overruns.** |

- Collection was markedly slower than in tranches 1–4, mostly in retry1, consistent with host load. Every limit was respected: the median of 0.1984 s is within the 0.2907 s reference, and no window overran.
- **Accepted runs:** max clock step 0.108 ms, max rate deviation 0.0027 %.
- Storm-guard peak 6,937.8 pkt/s, never tripped.

## Evidence and archive

- [chain-evidence-sha256.json](chain-evidence-sha256.json) hashes all 1,366 files: 3 campaign folders, 91 raw folders and 91 collection-time audits.
- Archived with `archive_evidence.py --execute`: 1,366 copied, 0 mismatches. Receipt `data/validation/archive_receipts/receipt_20261202T135928Z.json`.
- The independent recheck matched 1,366/1,366, for both the repository and archive copies.
- The wrapper and checker are copied here.
