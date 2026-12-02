# LARGE Phase 3 — Controlled experimental pilot

**Scope.** A small, bounded pilot on LARGE (35 nodes, 43 links, RSTP validated in Phase 2). It
establishes which fault scenarios are reliable, observable and suitable for the future LARGE
dataset. It is not a dataset campaign.

The pilot ran in two stages:
1. An **applicability pilot** (6 runs) checked whether mechanisms with unknown safety or
   validity on a redundant topology can be used at all.
2. The **main pilot** (9 representative cases × 2 repetitions = 18 runs) used only applicable
   settings.

The validated RSTP configuration was not changed, and no SMALL or Phase 2 evidence was modified.

**Outcome.**
- **Main pilot:** 18/18 experiments passed the audit, with 52–56 checks each. Each pair of
  repetitions gave the same observability class and consistent magnitudes. 0 window overruns in
  162 windows.
- **Usable as single-fault labels:** a detected link failure (active or blocked), a node failure
  (transit or access), a switch black hole, added delay, bandwidth limitation on an access link,
  and loss ≤ 20 % on an inter-switch link.
- **Not suitable as single-fault labels:** loss of 50 % and congestion on an **inter-switch**
  link. They drop BPDUs, RSTP briefly ages out the root port, and the tree moves during the
  fault. The new audit checks detect this and fail such runs.
- **Observability differs strongly between cases.** On LARGE, three verified faults do not show
  up in the selected probes at all:
  - a **blocked**-link failure;
  - a **DSW-2 node failure**, because the detour through DSW-3 has the same length;
  - **NONE**, by design.

  An active-link failure appears only as a +2 ms detour. These are measured properties, not
  failed experiments.

---

## 1. Pilot design

**Fixed conditions.** These are the Phase 2 validated settings, identical in all configurations:
- RSTP with DSW-1 at priority 4096, DSW-2 at 8192, and the declared tree (blocked L2, L5, L10,
  L15, L20, L25, L30, L35, L40), re-measured at every start-up;
- `access_coverage` probes (36 pairs, 3 echoes every 0.2 s, 2 s wait);
- 3 × 4 s windows per phase, the batched sampler (8 workers), and a PC-SHOP-01 → SRV-WEB UDP
  flow with 1200-byte payloads.

| Config | Purpose | Seed | Runs |
|---|---|---|---|
| `configs/large_phase3_applicability.json` | BPDU-sensitive and new mechanisms, 1 run each | 2026112803 | 6 |
| `configs/large_phase3_pilot.json` | Representative cases, 2 repetitions | 2026112804 | 18 |

**Evidence.** The campaigns ran with the official campaign runner. Raw folders are in the
git-ignored evidence tree (`data/raw/large_v1/`). Campaign manifests and collection-time audits
are in `data/campaigns/campaign_LARGE_phase3_*`. All 342 raw files are listed with their SHA-256
in `data/validation/large_phase3/evidence_sha256.json`; move them to the external archive at the
same paths. The analysis (re-audit with the current auditor, plus per-channel observability) is
in `data/validation/large_phase3/{applicability,pilot}_analysis.json`, produced by
`scripts/analyze_large_pilot.py`.

**Additions for the pilot (code).**

| Addition | Why |
|---|---|
| `emulation.RstpTimeline`: `rstp/show` every 0.25 s during the whole experiment, every tree change kept (`incident.rstp_timeline`) | Phase 2 only snapshotted the tree; a flap inside a window would have gone unseen |
| `emulation.bpdu_stats`: OVSDB `rstp_statistics` (BPDU rx/tx/error) of the target's switch ports at start, end of FAILED, after recovery (`incident.bpdu_stats`) | Direct evidence of BPDU flow under loss, congestion and black holes |
| Audit `rstp_forwarding_constant_within_windows`, `rstp_startup_tree_in_healthy_and_recovered_windows`, `rstp_tree_unchanged_by_fault` (NONE, degradations, black hole) | A fault whose expectation assumes the start-up tree must not move it |
| Audit `traffic_failed_phase_explained`: new cause `rerouted` | A flow on a failed path that RSTP reroutes must arrive at the full rate in the FAILED windows |
| Audit `delta_durations`: lower bound `window_s − measured before_collect_s` when window timing is recorded | Section 6. Incidents without timing, including all of SMALL, keep the old bound |
| `scripts/analyze_large_pilot.py` | Observability per channel and per experiment |

These checks apply only to incidents that carry the new fields. They change no SMALL audit.

## 2. Applicability pilot: is the mechanism usable on LARGE?

All six injections were verified and reverted (`injector_effect_verified_and_reverted`). Every
network started, converged on the declared tree and cleaned up. The storm guard never tripped.

| Case | Applicable? | Why |
|---|---|---|
| NODE_FAILURE DSW-2 @ 5 Mb/s | **yes** | RSTP reroutes the three DSW-2 access switches to DSW-3 (+0.1 s); 0 pairs unreachable; audit PASS |
| SWITCH_BLACKHOLE DSW-2 @ 5 Mb/s | **yes** | tree unchanged; exactly the 18 predicted pairs unreachable; audit PASS |
| LINK_LOSS L39 5 % | **yes** | tree stable; ICMP and UDP loss as configured. The collection-time audit failed `delta_durations` (2 interfaces at 3.79 s); that tolerance was corrected (section 6) and the re-audit passes |
| LINK_LOSS L39 20 % | **yes, upper limit** | tree stable in this run; audit PASS |
| LINK_LOSS L39 50 % | **no** | tree moved during the FAILED phase. At +11.6 s after injection SW-SERVICES' root port L39 aged out for one poll (L39 transitional, then back); 6 pairs unreachable. Audit FAIL `rstp_forwarding_constant_within_windows`, `rstp_tree_unchanged_by_fault` |
| LINK_BANDWIDTH L39 10 Mb/s @ 40 Mb/s | **no** | tail drops hit BPDUs: two root-port age-outs (+5.1 s, +11.1 s); audit FAIL (same checks) |

**Mechanism.**
- netem loss and htb/netem tail drop apply to every frame, including BPDUs.
- SW-SERVICES learns its root through L39 from the BPDUs that DSW-2 sends every 2 s.
- If 3 consecutive hellos are lost (6 s), the port's information ages out, a topology change
  follows, and traffic moves away from the faulty link.
- The probability that one such 6 s window loses all its hellos is p³: 0.0001 at 5 %, 0.008 at
  20 % and 0.125 at 50 %. The run is far more exposed than a single window, because the FAILED
  phase spans many such windows. That matches what was observed.

So, on an inter-switch link, a strong data-plane impairment also impairs the control plane.
The fault is then no longer the single labelled impairment. Loss and congestion should
therefore be placed on links where BPDUs do not matter:
- **access links**: host-facing edge ports, where hosts ignore BPDUs;
- or inter-switch links at low intensity.

**BPDU counters.** OVSDB `rstp_statistics` refreshes only about every 5 s, and the counters
cover the whole interval from start to end of the FAILED phase (about 40 s, of which about 12 s
are FAILED). They show BPDUs still arriving at the root port during loss (0.46 BPDU/s against
the nominal 0.5 at 5 % and 50 %), and arriving normally from the black-holed DSW-2 (0.5 BPDU/s
at its neighbours). They are evidence that BPDUs flow. They are too coarse to time an age-out;
the 0.25 s timeline does that. One `tx_count` decreased by 1 between snapshots (OVS counter
semantics), so tx counters are not used.

## 3. Main pilot: results per case

The ranges cover the 2 repetitions. "Probe pairs" means the 36 `access_coverage` pairs.
"Impaired" means the pairs whose declared-tree path crosses the target.

| # | Case | Audit | Injection & restoration | Forwarding tree (measured) | Probe connectivity | Path delay / ICMP loss | Receiver flow (FAILED vs HEALTHY) | Target interfaces |
|---|---|---|---|---|---|---|---|---|
| 1 | NONE @ 5 Mb/s | 2/2 PASS (53) | — | start-up tree in all 9 windows | 0 unreachable | others ≤ 0.09 ms | 5.00 vs 5.00 Mb/s, 0 lost | — |
| 2 | LINK_FAILURE L9 (active uplink) @ 5 | 2/2 PASS (52) | admin down both ends, verified, reverted | +0.16–0.18 s: L9 down, L10 forwarding; restored +0.08–0.13 s after restore | 0 unreachable (expected 0) | **+2.09–2.10 ms on 6 pairs** (detour via DSW-3, one extra link); no loss | 5.00 vs 4.99–5.00 Mb/s, 0 lost (flow rerouted, audit cause `rerouted`) | admin/carrier down; 2.59 → 0 Mb/s |
| 3 | LINK_FAILURE L10 (blocked) @ 5 | 2/2 PASS (52) | verified, reverted | +0.04–0.15 s: L10 down, active set unchanged | 0 unreachable | none (others ≤ 0.13 ms) | 5.00 vs 5.00 Mb/s, 0 lost | admin/carrier down; 0 Mb/s before and after (standby link) |
| 4a | NODE_FAILURE DSW-2 @ 5 | 2/2 PASS (52) | 16 interfaces (8 own + 8 peers) checked; 8 own admin down | +0.0–0.2 s: 8 DSW-2 links down, SW-RETAIL-B/-SECURITY/-SERVICES re-root via DSW-3; start-up tree back 21.6–22.4 s after restore (timer ports) | 0 unreachable (expected 0) | none: the DSW-3 detour has the same hop count (≤ 0.12 ms) | 4.998–5.00 Mb/s, 1–2 lost at switchover | 48 interface-window rows down/no carrier |
| 4b | NODE_FAILURE SW-RETAIL-A (access) @ 5 | 2/2 PASS (52) | verified | L9, L10 and its host links down | **8/8 expected pairs unreachable** | — | 0 Mb/s (flow source isolated) | 30 rows down |
| 5 | SWITCH_BLACKHOLE DSW-2 @ 5 | 2/2 PASS (53) | `fail_mode=secure`, 0 flows, interfaces up; reverted | **no change** (BPDUs keep flowing) | **18/18 expected pairs unreachable** | — | 0.002–0.145 Mb/s (flow crosses DSW-2) | carrier up; mean tx of DSW-2's interfaces 0.65 → 0.28–0.32 Mb/s (frames still arrive, nothing forwarded) |
| 6 | LINK_DELAY L39 +20 ms @ 5 | 2/2 PASS (55) | netem delay on both ends | no change | 0 unreachable | **+40.0 ms on the 7 impaired pairs** (configured round trip +40); others ≤ 0.11 ms | 5.00 Mb/s, ≤ 5 lost | unchanged rates |
| 7 | LINK_BANDWIDTH L42 10 Mb/s / 100 pkts @ 40 | 2/2 PASS (55) | htb rate + queue on both ends | no change (access link) | 1–2 of 3 impaired pairs fully unreachable in some windows (all echoes tail-dropped; audit-tolerated for congestion) | **+97.9–98.0 ms** queueing on the 3 impaired pairs; ICMP loss 56–63 % | **9.75–9.78 Mb/s** of 40 offered; about 41 k datagrams lost; qdisc drops 38.1–38.2 k | tx 20.7 → 5.0 Mb/s on L42 |
| 8 | LINK_LOSS L39 5 % @ 5 | 2/2 PASS (56) | netem loss on both ends | no change (BPDUs still arrive) | 0 unreachable | ICMP loss **9.5–11.1 %** on impaired pairs (two traversals: 1 − 0.95² = 9.75 %); others 0 % | **4.74–4.75 Mb/s, receiver loss 4.7–5.0 %** (one traversal); qdisc drops 324–348 | tx 2.59 → 2.45 Mb/s |

**Recovery, all 18 runs.**
- All probe pairs reachable again (`recovery_verified`).
- The start-up tree is back before the RECOVERED windows (`rstp_tree_restored_before_recovered_phase`).
- tc is back to baseline, all ports are up, no bridge is left, and the storm guard never tripped.

The longest restoration waits were after node failures and blocked-link restores: about 22 s for
the timer-path ports, as measured in Phase 2. Those runs therefore took about 114 s instead of
about 101 s.

## 4. Observability: what the selected probes can see

| Class (analysis) | Cases | Primary evidence | Notes |
|---|---|---|---|
| **disruption** | black hole DSW-2, node SW-RETAIL-A, bandwidth L42 (congestion) | unreachable probe pairs | for the bandwidth case the unreachable pairs come from tail drop, not from a broken path |
| **probe_degradation** | delay L39, loss L39 5 %, link failure L9 | path-delay shift or ICMP loss | **L9 reroute is seen only as +2.1 ms** on 6 pairs, just above the 2 ms threshold the auditor uses. It is a weak and topology-specific signal; a detour of equal length would be invisible |
| **interface_only** | link failure L10 (blocked), node failure DSW-2 | admin/carrier state and counters of the target interfaces | no probe or flow effect. The injection is verified; the fault is real but invisible to end-to-end probes |
| **unobservable** | NONE | — | control |

**Consequences for the dataset.**
1. Labels must not assume a symptom. A model trained on probe features alone cannot detect
   blocked-link failures or the DSW-2 node failure on LARGE. The information exists only in
   interface state, and those features (`admin_up`, `carrier`, `operstate`) are flagged in the
   leakage notes as revealing the mechanism directly. The final campaign must decide explicitly
   whether such faults are in scope, and with which feature set.
2. Reroutes change path delay by multiples of 2 ms per extra link: +2 ms for the L9 detour, 0 ms
   for DSW-2. That is the order of the RTT jitter caused by concurrent probing. "Detectable from
   RTT" is therefore marginal and pair-dependent.
3. Degradations are well observable and quantitatively accurate:
   - delay: +40.0 ms measured for +40 ms configured;
   - loss: ICMP and UDP loss match the configured rate for two and one traversals;
   - congestion: goodput is capped at 97.5 % of the configured rate, and queueing delay matches
     the 100-packet queue.

## 5. Forwarding behaviour under faults (continuous RSTP timeline)

The RSTP timeline polled every 0.25 s; a poll takes 4.2–4.9 ms (median), about 2 % of one core.

| Case | Tree changes during the experiment |
|---|---|
| NONE, delay, loss 5 %, bandwidth L42, black hole | **none**: start-up tree in all windows (`rstp_tree_unchanged_by_fault` PASS) |
| L9 failure | one change at +0.16–0.18 s, before the first FAILED window (settle 1 s); one at +0.08–0.13 s after restore |
| L10 failure | +0.04–0.15 s (L10 down); after restore L10 is transitional, and its DSW-3 end reaches Forwarding 21.7–21.9 s later (timer), with no effect on the forwarding set |
| DSW-2 / SW-RETAIL-A node failure | change at +0.0–0.2 s; after restore, two changes ending 21.4–22.4 s later |
| Loss 50 % / congestion on L39 (applicability) | **flaps inside FAILED windows** (one or two root-port age-outs, each lasting less than 0.5 s) |

Constancy within windows held for every main-pilot window: every forwarding change happened
between windows, during the 1 s settle or the recovery wait. A flap shorter than one poll
(0.25 s) could be missed. That is a limitation, and the BPDU loss probability above bounds how
often it occurs.

## 6. Timing accuracy and sampling overhead

| Metric (162 main-pilot windows) | Measured |
|---|---|
| window total (nominal 4 s) | 4.26–4.64 s |
| one batched sample (86 interfaces) | 0.26–0.87 s |
| concurrent probes | up to 2.5 s when echoes are lost (2 s wait), otherwise about 0.45 s |
| overruns | **0** |
| RSTP timeline poll | median 4.5 ms every 0.25 s |
| experiment duration | 100.5–114.3 s; campaign 18 runs in 31.6 min (≈ 105 s per run) |

**Counter-interval tolerance (corrected, justified by measurement).** With the batched sampler,
each namespace group is sampled at its own measured time. So an interface's counter interval is
`t_after − t_before`, where `t_before` lies anywhere in `[t0, t0 + before_collect_s]`. In one
applicability window, `before_collect_s` was 0.59 s and two interfaces had an interval of 3.79 s.
That is below the SMALL-derived bound `window_s − 0.2`, which assumed one fast sample.

The rates are correct: each uses its own measured duration. Only the acceptance bound was too
tight. It is now `window_s − before_collect_s − 0.05` when every window records its timing, and
it is unchanged otherwise (SMALL). This is a new auditor version (`012da28d4fe9`). The
collection-time audit in the applicability campaign's folder (FAIL) is kept as it was.

## 7. Audit correctness

- **Positive controls:** every expected effect was found. Disrupted pairs equal the expected set
  exactly in the black-hole and access-node cases, both repetitions. The delay, loss and
  congestion magnitudes pass the family checks, and the rerouted flow is delivered at the full
  rate.
- **Negative controls:** every unexpected effect was caught.
  - The audit rejected both runs in which BPDU loss moved the tree.
  - Other pairs stayed below 0.13 ms path shift and 0 % ICMP loss, which confirms that the
    impairments are isolated.
- **The audit trusts measured evidence, not configuration.**
  - Injection is checked from interface states and tc read-back.
  - The black hole is checked through `fail_mode` and the flow count.
  - Trees come from ovs-vswitchd.
  - The configured tc parameters stay leakage columns.
- **Two known gaps:**
  1. The bandwidth case tolerates any number of unreachable *impaired* pairs under congestion,
     as on SMALL. It cannot tell congestion loss from an accidental disconnection of those same
     pairs.
  2. The audit does not require any probe-visible effect for interface-only faults. This is by
     design (section 4), but a silently ineffective injection of those faults would be caught
     only by the injector-evidence check.

## 8. Unsupported or restricted cases

| Case | Status | Reason |
|---|---|---|
| `LINK_LOSS` ≥ about 50 % on an inter-switch link | **unsupported** as a single-fault label | BPDU loss moves the tree (measured) |
| `LINK_BANDWIDTH` with congestion on an inter-switch link | **unsupported** as a single-fault label | tail drop hits BPDUs (measured) |
| `LINK_LOSS` 20 % on an inter-switch link | **restricted** | stable in 1 run; expected per-run age-out probability up to a few %; the audit catches occurrences |
| `SWITCH_BLACKHOLE` on the root DSW-1 | not run | would cut most pairs; deliberate target choice needed |
| `LINK_FAILURE` of an access (host) link | not run | no standby; expected to behave like SMALL (isolation) |
| Faults on L3 | not run | carries no host traffic on this tree, so no probe would see them |
| Loads above 40 Mb/s with faults | not run | Phase 2 showed small loss at 80 Mb/s even when healthy |

## 9. Measurement limitations

1. Only 2 repetitions per case (1 for applicability): ranges, not distributions.
2. RSTP timeline resolution is 0.25 s. BPDU counters refresh about every 5 s, and their tx
   counter is not monotonic.
3. The observability classes use fixed thresholds: 2 ms path shift, any ICMP loss, and a 5 %
   goodput change. The L9 detour (+2.1 ms) lies at the threshold.
4. Only one flow pair (PC-SHOP-01 → SRV-WEB) and one probe policy (36 pairs) were used. Other
   flows or probes change which faults are visible, for example L3.
5. The applicability decision for 20 % loss rests on one run.
6. The pilot ran under one WSL host load; collection time varies by a factor of up to 2. Overruns
   are detected but were never triggered.
7. Each experiment pays about 23 s of RSTP start-up, which is not part of the measured windows.

## 10. Recommendations for the final LARGE campaign

1. **Keep** the Phase 2 forwarding block, `access_coverage`, 4 s windows, batched telemetry and
   the continuous RSTP timeline. Budget about 105 s per experiment (about 115 s when the restore
   triggers timer ports).
2. **Fault catalogue** (all verified here):
   - LINK_FAILURE on active uplinks (L4, L9, L19, L29, L34, L14, L24, L39), distribution links
     (L1) and blocked links;
   - NODE_FAILURE of DSW-2, DSW-3 and access switches;
   - SWITCH_BLACKHOLE on DSW-2 and DSW-3;
   - LINK_DELAY 5–50 ms on tree links;
   - LINK_BANDWIDTH with congestion **only on access links**;
   - LINK_LOSS ≤ 10 % on inter-switch links, or any rate on access links.
3. **Exclude**, or label explicitly as compound control-plane faults: inter-switch loss ≥ 50 %
   and inter-switch congestion.
4. **Decide the observability scope before generating data.** Interface-only faults (blocked
   links, DSW-2 node failure) need either interface features (which leak the mechanism) or a
   different label policy, such as "fault present but not service-affecting".
5. **Repetitions:** at least 5 per (fault, target, intensity, load). Vary the flow endpoints and
   loads (0, 5, 40 Mb/s) so that "flow-visible" effects are not tied to one path.
6. **Before the campaign:**
   - archive the Phase 3 raw evidence;
   - add the 50 %-loss / inter-switch congestion exclusion to the campaign planner;
   - decide whether NODE_FAILURE restore runs may accept the timer-port wait (about 22 s).

Not done, as instructed: no Phase 4, no full dataset, no push.
