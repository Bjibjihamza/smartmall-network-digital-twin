# LARGE Phase 4B — Evidence archival and 16-run pre-campaign check

**Scope**
- Archive the Phase 3 evidence, with verification.
- Run `configs/large_phase4_precheck.json` once, on the validated RSTP configuration.
- Compare every measured outcome with the offline predictor.

The 225-run campaign and tranche 1 were **not** started. No raw evidence was deleted,
overwritten or relocated.

**Result**
- **Archive:** 366/366 files copied and independently re-verified.
- **Pre-check:** **16/16 audits PASS**, and **16/16 measured observability classes agree with
  the prediction**.
- **Health:** no tree change inside any window, no overrun, no storm-guard trip, and a clean
  clean-up after every run.
- **Runtime:** 27.3 min, against an estimate of 29.0.
- **Anomalies:** none that required a change. One RSTP behaviour is worth noting (section 4).

## 1. Evidence archival

`scripts/archive_evidence.py --execute` copied the 2 Phase 3 campaigns to
`../smartmall-data-archive/` at the same relative paths. That covers their manifests,
configs, summaries and collection-time audits, their 24 raw folders, and the 24
`data/audits/<exp>.json` files. The receipt is
`data/validation/archive_receipts/receipt_20261129T003553Z.json`.

An independent check, `data/validation/large_phase4b/archive_verification.json`, walked the
source again without using the receipt:

| Check | Result |
|---|---|
| Files: source / archive | 366 / 366 (none missing) |
| SHA-256 mismatches | 0 |
| Bytes: source / archive | 19,838,963 / 19,838,963 |
| Receipt file list = independent walk | yes |
| Archive matches `large_phase3/evidence_sha256.json` (342 raw/campaign files) | yes |
| Originals still in the repository | yes (nothing deleted or moved) |

The pre-check's own evidence stays in the repository evidence tree (`data/raw/large_v1`,
`data/campaigns`, `data/audits`). It is git-ignored, and its SHA-256 manifest is
`data/validation/large_phase4b/precheck_evidence_sha256.json` (243 files, 13.2 MB). It is not
archived yet.

## 2. Pre-check results (16 runs)

**Run setup**
- Campaign `campaign_LARGE_phase4_precheck_20261129T003604Z_6fa2c3`, seed `2026112902`.
- Each condition's `condition_id` is identical to the dataset design.
- Every run used the Phase 2 RSTP block, with 52–56 audit checks.
- Full per-run analysis: `data/validation/large_phase4b/precheck_analysis.json`.

**Channels**
- **G1:** host probes (unreachable pairs, path-delay shift ≥ 2 ms, ICMP loss).
- **G2:** passive counters, judged without target knowledge (any interface rx/tx change of at
  least 0.5 Mb/s and 20 %, kernel errors/drops, receiver flow).
- **G3:** operational indicators (admin/carrier, qdisc drops, route_unreachable). These are
  reported only and are never used for the class.

| # | Condition (flow @ Mb/s) | Predicted | Measured | Agree | G1 evidence | G2 | G3 | Lowest primary channel |
|---:|---|---|---|---|---|---|---|---|
| 1 | NONE (F4 @5) | invisible | unobservable | ✔ | — | — | — | none |
| 2 | NONE (F5 @5) | invisible | unobservable | ✔ | — | — | — | none |
| 3 | NONE (F2 @40) | invisible | unobservable | ✔ | — | — | — | none |
| 4 | NONE (F3 @40) | invisible | unobservable | ✔ | — | — | — | none |
| 5 | LINK_FAILURE L14 (F3) | visible, +4 ms × 2 | probe_degradation | ✔ | 2 pairs +4.15 ms | 8 interfaces | state | G1 |
| 6 | LINK_FAILURE L4 (F3) | marginal, ±2 ms | probe_degradation | ✔ | 5 pairs ±2.08 ms | 6 interfaces | state | G1 (marginal) |
| 7 | LINK_FAILURE L1 (F1) | invisible | interface_only | ✔ | — (≤ 0.08 ms) | 8 interfaces | state | **G2** |
| 8 | NODE_FAILURE DSW-3 (F1) | invisible | interface_only | ✔ | — | — | 14 interfaces down | **G3 only** |
| 9 | NODE_FAILURE SRV-MONITOR (F4) | disruption, 3 | disruption | ✔ | 3/3 expected pairs | 6 interfaces, flow | 2 + 3 route_unreachable | G1 |
| 10 | SWITCH_BLACKHOLE SW-SECURITY (F2) | disruption, 8 | disruption | ✔ | 8/8 expected pairs | 2 interfaces, flow | — (carrier up) | G1 |
| 11 | LINK_DELAY L1 +20 ms (F3) | visible, 15 pairs | probe_degradation | ✔ | 15 pairs +39.98 ms; others ≤ 0.10 | flow only | — | G1 |
| 12 | LINK_LOSS L14 5 % (F3) | visible | probe_degradation | ✔ | ICMP loss 9.5 % (4 pairs) | flow −5 % | qdisc drops | G1 |
| 13 | LINK_LOSS L42 20 % (F1) | visible | probe_degradation | ✔ | ICMP loss 37 % (3 pairs) | flow −19 % | qdisc drops | G1 |
| 14 | LINK_BANDWIDTH L28 10 Mb/s (F2 @40) | visible | disruption | ✔ | +107.6 ms queueing; 2 pairs fully tail-dropped in some windows | goodput 9.50 Mb/s | qdisc drops | G1 |
| 15 | LINK_BANDWIDTH L6 20 Mb/s (F3 @40) | visible | probe_degradation | ✔ | +48.0 ms; ICMP loss 33 % | goodput 19.15 Mb/s | qdisc drops | G1 |
| 16 | LINK_BANDWIDTH L42 50 Mb/s (F1 @5) | invisible | unobservable | ✔ | — | — | — | none |

**Magnitudes agree with configuration or prediction.**
- Delay: +40.0 ms measured for +40 ms configured (round trip).
- Loss: 5 % per direction gives about 9.75 % two-way ICMP loss, as measured.
- Congestion: the receiver goodput sits at 95–96 % of the cap. Queueing delay is consistent with
  a 100-packet queue at the cap (48 ms at 20 Mb/s; about 96 ms plus base delay at 10 Mb/s).
- Reroutes: +4.15 ms against a predicted +4.0 ms, and ±2.08 ms against a predicted ±2.0 ms.

**G1 against G2.** Three faults show that the passive counters (G2) add identifiable signal
beyond the host probes (G1), without any administrative indicator:
- the **L1 failure**: the flow and probe traffic move from L1/L39 onto L2/L3/L15/L25/L40;
- the Phase 3 **DSW-2 node failure**: the same kind of change;
- the **L4 and L14 failures**: G2 shows them more strongly than G1's 2–4 ms.

Two faults are visible **only in G3**: the **DSW-3 failure** and blocked-link failures (Phase 3).
That is consistent with their being standby components that carry no traffic. Their labels
must say so.

## 3. Operational checks (all 16 runs)

| Check | Result |
|---|---|
| Start-up tree = declared tree (root DSW-1, 9 blocked) | 16/16; start-up stable after 21.3–22.8 s |
| Forwarding tree constant inside every window | 16/16 (144 windows) |
| Tree unchanged by NONE, degradations, black hole | 10/10 |
| Tree restored before RECOVERED | 16/16; restoration wait 0 s, except L1 (8.2 s) and DSW-3 (12.6 s), which wait for RSTP timers |
| All probe pairs reachable after restore | 16/16, at 1.01–1.06 s |
| Healthy and recovered receiver goodput (new flows F2–F5, 5 and 40 Mb/s) | verified in every segment that was not faulted (e.g. F2 @40: 39.95 and 39.91 Mb/s; F3 @40: 39.94 and 39.90; 0 % loss) |
| Rerouted flow delivered in FAILED windows (L1, L4, L14) | 4.99–5.00 Mb/s (audit cause `rerouted`) |
| BPDU counters | readable on every target port; root ports receive about 0.33–0.51 BPDU/s over the interval; designated ports receive 0 (expected); 0 errors |
| Window timing | 4.24–4.85 s; sampling 0.25–0.84 s (the highest values at 40 Mb/s); **0 overruns** |
| RSTP timeline poll | 4.1–5.0 ms median every 0.25 s |
| Storm guard | never tripped; peak 586–6,333 pkt/s (the highest at 40 Mb/s) against a 30,000 threshold |
| Clean-up | no bridge left after any run; no `mn -c` needed |

## 4. Anomalies investigated

1. **L1 failure: an intermediate RSTP state lasting 3 s.**
   - **Observed.** The timeline shows changes at +0.13 s and +3.13 s after injection. The
     second change falls inside FAILED window w04, which ran from +1.72 to +6.17 s.
   - **Investigation.** The *forwarding* set (34 links, L15/L25/L40 forwarding) was already
     final at +0.13 s. The change at +3.13 s only moved L14, L24 and L39 from
     *transitional* (DSW-2 end Designated/Discarding, waiting for agreement) to *blocked*. L35
     stayed transitional until the 15 s timer.
   - **Conclusion.** No link that forwards traffic changed inside a window. The audit's
     forwarding-signature check passes correctly; no threshold was changed.
   - **Lesson.** The predicted blocked set for L1 down includes L35, which in the measured state
     is still transitional during the FAILED phase. The forwarding sets agree; only the
     non-forwarding labels differ by timer state.
2. **"Tree moved" for the SRV-MONITOR host failure.** The forwarding signature counts down
   links, and L43, the host's access link, goes down. That happens between windows, and it is
   expected, not a reroute.
3. **Congestion with "disruption" (L28).** All echoes of 1–2 impaired pairs were tail-dropped
   in some windows. This was predicted as `probe_visible`, and the design accepts either
   `probe_degradation` or `disruption` for congestion. It is the same behaviour as in Phase 3.
4. **Longer runs** after L1 and DSW-3 failures (108.8 and 112.7 s): these are the RSTP
   timer waits before RECOVERED, as designed.

No audit failed, and no tolerance or threshold was changed in Phase 4B.

## 5. Regression and SMALL compatibility

| Check | Result |
|---|---|
| Test suite | 146 tests; Windows 141 OK + 5 skipped (need Mininet); WSL 146 OK |
| SMALL audits (168) | identical to the baseline (auditor `012da28d4fe9`, unchanged since Phase 3) |
| Archive-wide re-audit | 190/192 PASS. The 2 failures are the known Phase 3 applicability rejections (50 % inter-switch loss, inter-switch congestion: tree moved), now also present in the archive |
| SMALL dataset rebuild | byte-identical to `data/processed/small_dataset_v2/` |
| SMALL campaign runner commands | 162/162 identical |

Code changed in Phase 4B: `scripts/analyze_large_pilot.py`, which gained the G1/G2/G3 channel
split, plus 1 new test. No change to the runner, the auditor or the configs.

## 6. Recommendation for tranche 1

**Ready to start tranche 1** (`--tranche 1/5`: 45 runs, one replicate of every condition,
about 82 min). Every condition type that Phase 3 had not exercised now has a measured, audited
run that matches its prediction. Conditions:
1. **Disk:** C: had 27 GB free (95 % used); tranche 1 needs about 35 MB. Check before starting.
2. Archive the pre-check evidence with the same tool before or after tranche 1; dry run, then
   `--execute`.
3. After tranche 1, review the audits, the measured-against-predicted agreement (expected 45/45),
   timing and tree stability before tranches 2–5.

Command, not run:

```bash
sudo /usr/bin/python3 scripts/run_small_scenario_campaign.py configs/large_phase4_dataset.json --tranche 1/5
```

Nothing was pushed. The changes are committed locally.
