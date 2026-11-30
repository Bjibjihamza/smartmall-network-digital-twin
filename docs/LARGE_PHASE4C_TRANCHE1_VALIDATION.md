# LARGE Phase 4C — Tranche 1: environment incident, timing fix, and blocked rerun

**Status: tranche 1 is NOT validated and was NOT rerun.** The first attempt was aborted and
excluded. The WSL2 guest clock in this environment cannot currently support trustworthy 4-s
measurement windows. The measurement code now detects this and rejects affected experiments;
it cannot repair it (section 4). Tranches 2–5 were not started. No audit threshold was relaxed.

## 1. Attempt 1 (2026-11-29, excluded)

- **Campaign:** `campaign_LARGE_phase4_dataset_20261129T203658Z_22007c`.
- **Runs:** 8 of 45 were executed before the campaign aborted.
- **Excluded:** all 8, from every dataset. The raw evidence is kept unchanged, and its SHA-256
  manifest (116 files, 6.4 MB) is `data/validation/large_phase4c/attempt1_evidence_sha256.json`.
- **7/8 failed `window_durations`, and some also failed `delta_durations` and the traffic rate
  checks.** One window per run lasted 3.36–3.82 s against a 4.0 s schedule, and counter
  intervals shrank to about 3.2 s. The traffic rate came out 6.37 Mb/s for 5 offered. The cause
  was a realtime clock step inside the window (section 3). The checks were correct.
- **Run #32 (NONE, load 0, no flow) crashed the auditor.** `observed_effects` assumed a flow
  relation, which the campaign stopped on. This is fixed in `ce202bf`, which was already
  pushed. The run now audits, and fails only the same window checks.

## 2. Measurement-time inventory

| Where | Clock | Role | Used in calculations of |
|---|---|---|---|
| Window boundaries `t0`/`t1` (runner `_phase`) | `time.time()` → now `CK.triplet()["real"]` | wall-clock (traceability) | window spans, receiver-interval allocation, RSTP-change-to-window mapping |
| Window scheduling (sleep to `t0 + window_s`) | was `time.time()`, **now `time.monotonic()`** | elapsed | — |
| Batched collector per-namespace samples | bash `$EPOCHREALTIME` | measurement interval | `duration_s` of every counter delta → all Mb/s, pkt/s |
| Legacy collector | `time.time()` | measurement interval | same |
| ICMP probes | iputils `ping` internal (realtime timestamps) | measurement | RTT, its shifts, delay checks |
| iperf3 receiver intervals | iperf3 start time (wall) + its relative intervals | measurement | receiver goodput per window |
| RSTP timeline, injector applied/reverted, recovery | `time.time()` | wall-clock events | tree-per-window, injection/restore ordering |
| Storm guard rate, convergence deadlines | `time.time()` differences | elapsed | guard pkt/s, timeouts (safety only) |
| Campaign `elapsed_s` | `time.time()` | elapsed | reporting only |
| Kernel: `sleep`, netem delay, htb/tbf rate, iperf3 pacing | kernel CLOCK_MONOTONIC (disciplined) | the emulation itself | — |

The three roles, wall-clock, elapsed and measurement interval, were all carried by
CLOCK_REALTIME. That is correct only while realtime is neither stepped nor mis-rated.

## 3. Environment diagnosis (summary)

The full record is `data/validation/large_phase4c/clock_diagnosis.json`, with the clock checks
next to it.

- **Guest RAW clock against the host:** 0 ppm (±2 ppm) against host QPC, with the gate
  described below. The hardware timebase is exact.
- **Guest disciplined clock (MONOTONIC and REALTIME):** two disciplines pull it toward
  references that disagree:
  - Hyper-V time sync pulls it toward the Windows clock;
  - systemd-timesyncd pulls it toward NTP.
- **Mechanism:**
  - The kernel `tick` is rewritten every few seconds; values from 9166 to 10729 were observed,
    which is −8.3 % to +7.3 % of clock speed.
  - REALTIME is stepped by 0.02–0.7 s.
  - Before the host correction, steps came in pairs of opposite sign, each equal to the
    Windows-to-NTP offset (+0.449 s / −0.444 s).
- **Trigger:** the Windows clock had drifted 0.44–0.58 s from NTP while the Windows Time service
  was stopped. Accepted campaigns show no such signature (0 short windows in 360: precheck,
  Phase 3 pilot, Phase 3 applicability), so the drift started after the precheck.
- **Interventions, all approved and none permanent:**
  - WSL restart: unchanged.
  - Windows reboot: unchanged.
  - One `w32tm /resync`: it synced, but Windows slews offsets under 1 s.
  - One measured step of −0.4428 s: Windows came within 3 ms of NTP across 4 servers, and guest
    steps dropped to one of 21 ms.
- **Why the correction did not last:** Windows Time kept slewing away the pre-step offset, at
  about −75 to −94 ppm. Guest steps (27–200 ms) and `tick` swings returned within about 15 min.
  No further system change was made, as instructed.

## 4. Why a Python-only fix is not enough

Kernel timers run on the disciplined clock: sleep, netem delay, the htb/tbf token rate and
iperf3 pacing. When that clock's rate is wrong, **the emulation itself runs at the wrong
rate**. A 20 ms netem delay or a 10 Mb/s cap is then not 20 ms or 10 Mb/s in real time, and no
user-space timestamp can undo that.

The gate shows it directly. A loopback flow paced by the guest clock was **5.3 % off** when
measured against host QPC time (`clock_gate_1.json`).

Two kinds of effect can be separated:
- **Realtime steps:** they affect every realtime difference. They can be detected, and window
  scheduling has been made immune to them. But `ping` and iperf3 timestamp internally on
  realtime, so their values cannot be corrected after the fact.
- **Wrong disciplined rate:** it can be detected, and cannot be corrected.

So the only sound software response is **detect and reject**.

## 5. Minimal fix (this phase)

| Component | Change |
|---|---|
| `src/smartmall/clockcheck.py` (new) | `triplet()` (realtime, monotonic, monotonic_raw); `interval()`; `assess_windows()`; read-only `kernel_discipline()` (adjtimex) and `environment()` |
| `scripts/run_small_scenario.py` | Each window records `timing.clock` = start/end triplets with step and rate deviation. Window scheduling uses `time.monotonic()`. `incident.clock` = clock environment at the start and end of the run. Absolute timestamps unchanged. |
| `src/smartmall/audit.py` | New check **`clock_integrity`**, added only when every window has a clock record. Fails if any window has a realtime step > **5 ms** or a monotonic/raw rate deviation > **0.2 %** (4× the 500 ppm NTP slew maximum). Older incidents get no new check, and their verdicts are byte-identical. |
| `scripts/check_clock.py` (new) | Campaign gate. Guest RAW/MONOTONIC/REALTIME are compared with the **host QPC** through a persistent Windows helper (≈1 ms round trip; uncertainty 2–9 ppm). Load runs in separate processes. It checks: 4-s windows against host time, a loopback flow rate against host time, and kernel `tick`. Exit 0 = PASS. |
| `tests/test_clock_integrity.py` (new) | 12 tests: assessment logic; audit PASS, step rejection, rate rejection; old incident unchanged |

Rate calculations are not switched to MONOTONIC_RAW. The counter, ping and iperf3 timestamps are
produced by tools that use realtime, and mixing clocks would make intervals inconsistent.
Instead, a window is accepted only when realtime and the raw timebase agree within the
tolerances above. That bounds the interval error at about 0.12 % (5 ms over about 4.3 s) plus
0.2 %.

## 6. Short validation (2026-11-30)

| Check | Result |
|---|---|
| Unit tests | 159 run: 154 OK, 5 skipped (need Mininet) |
| Archive re-audit (192 experiments: SMALL and LARGE) | 190/192 PASS. **Byte-identical to the Phase 4B baseline.** The 2 failures are the known Phase 3 applicability rejections |
| SMALL dataset rebuild | byte-identical to `data/processed/small_dataset_v2` (165 experiments, 1431 windows, quality PASS) |
| SMALL campaign runner commands | 162/162 identical |
| Clock gate, 120 s (`clock_gate_1.json`) | **FAIL.** RAW against host 0 ppm; MONOTONIC +0.146 %; 3 steps (max 0.20 s); a 4-s window 4.2 % off; loopback flow −5.3 %; tick 9166–10087 |
| Canary 1, NONE F1 at 5 Mb/s | 53/54 checks PASS, **`clock_integrity` FAIL**: rate deviation up to 1.87 %, one 84 ms step. Receiver 4.99 Mb/s |
| Canary 2, LINK_DELAY L1 +20 ms, F3 | 55/56 checks PASS, **`clock_integrity` FAIL**: rate deviation up to 1.41 %. Delay +39.96 ms against +40 configured; receiver 4.99 Mb/s |
| RSTP, clean-up | Start-up tree as declared; trees stable; 0 bridges, namespaces or Mininet processes after both runs |

**Reading the canaries:** under the previous auditor **both canaries would have passed**, and
their headline values look right. They are internally consistent because the shapers and the
measurements share the same distorted clock, but they are not tied to real time. The new check
is what keeps such runs out of the dataset.

One iproute2 message appeared once during the second canary's bring-up: "Dump was interrupted and
may be inconsistent". It is a netlink dump race while interfaces are being created. The run
completed, and all schema and inventory checks passed.

Canary evidence: `data/validation/large_phase4c/canary/` (2 runs, not part of any dataset).

## 7. Readiness

- **Tranche 1: BLOCKED.** It may start only after `scripts/check_clock.py` passes (exit 0), with
  the same command as before as a new campaign. Every run must then also pass `clock_integrity`.
- **Possible ways forward:** all are system-level, so they are for the user to decide. This
  report applies none of them.
  - A host whose clock is continuously disciplined to NTP, so the two guest references agree.
  - A single time discipline in the guest.
  - A native Linux host for the campaign.
- **Controlled diagnostic, 2026-11-30 (later the same day):** temporarily stopping Ubuntu's
  `systemd-timesyncd` made the clock gate PASS after about 5 min of settling. Restarting it
  brought the instability back (Case 1, competing disciplines). The original state was restored.
  The durable fix (disable timesyncd) is proposed and not applied:
  `data/validation/large_phase4c/repair/REPORT.md`.
- **Durable fix applied (approved), 2026-11-30 16:30 UTC:** `sudo systemctl disable --now systemd-timesyncd`.
  - **Initial state:** `enabled` / `active`.
  - **After:** `disabled` / `inactive`.
  - **Rollback:** `sudo systemctl enable --now systemd-timesyncd`.
  - Windows Time, Hyper-V, Docker, WSL configuration and the kernel were not changed. The log
    is `data/validation/large_phase4c/repair/fix.log`.
- **Validation after the fix (thresholds unchanged), after 7 min of settling:**

  | Gate (5 min, under load) | RAW vs host | MONOTONIC vs host | Realtime steps | Worst 4-s window | Loopback flow vs host | `tick` | Verdict |
  |---|---:|---:|---:|---:|---:|---|---|
  | `gate_fix_1` | 0 ppm | +118 ppm | **1 (−6.9 ms)** | 0.127 % | −0.03…+0.10 % | 10001–10009 | **FAIL** (step > 5 ms) |
  | `gate_fix_2` | 0 ppm | +93 ppm | 0 | 0.056 % | ±0.17 % | 10001 | PASS |

  - Compared with before the fix (steps up to 0.5 s, windows up to 8 % off, `tick` 9167–10834),
    the clock is now stable to within tens of ppm. Hyper-V time sync alone still slews the
    frequency (−77…+145 ppm, within normal NTP range) and produced one small step.
  - The requirement was two consecutive PASSes, which **was not met**, so validation stopped
    before the canaries. Docker: all 6 containers healthy before and after.
  - **Tranche 1 is not yet ready.** The open question is how often residual steps above 5 ms
    occur, which needs a longer read-only observation.
- **Final validation, 2026-11-30, 17:00–17:45 UTC, read-only (no system change since the fix):**
  - **30-min observation** (`repair/observe_30min.json`):
    - steady state: raw clock 0 ppm, kernel clock +99 ppm against host QPC; `tick` 9998–10027;
      frequency −134…+123 ppm; loopback traffic within −0.13…+0.26 % of host time;
    - **6 genuine realtime steps** above 5 ms, all backwards: 5.2, 5.3, 5.5, 6.6, 7.0 and 20 ms.
      Three came in a 30-s burst (1335/1365/1395 s), with one window of a genuine +0.27 % rate
      excursion right after the 20 ms step;
    - **reference jitter, not the clock:** the worst gate windows (±0.38 %, ±0.15 %) came in
      equal-and-opposite pairs within the host-read latency bound (15.6 ms and 6.4 ms round trip),
      that is, one slow reference read shifting a shared window boundary.

    The gate's verdict on this observation was FAIL.
  - **Two consecutive 5-min gates: both PASS** (`gate_final_1/2`): 0 steps; worst window 0.087 %
    and 0.164 %; kernel clock +117 and +84 ppm; traffic within ±0.13 %.

    For comparison, after the fix: `gate_fix_1` FAIL (one 6.9 ms step) and `gate_fix_2` PASS.
    Before the fix: up to 10 steps of up to 0.5 s, windows up to 8.3 % off, traffic up to 5.5 %
    off.
  - **Effect on the unchanged 5 ms criterion:** one step about every 300–430 s, and a run spends
    9 × ~4.4 s inside windows. So **about 9–12 % of runs would fail `clock_integrity`**: about 4–6
    of the 45 runs in tranche 1, and about 22–32 of the 225 in the campaign. Such runs are
    rejected, never silently accepted.
  - **Regression:**
    - 159 tests OK (5 skipped);
    - archive re-audit byte-identical to the Phase 4B baseline (192 audits; 190 PASS plus the 2
      known applicability rejections);
    - auditor `28ed72803c43`, unchanged since `7ce32c2`.
  - **Canaries** (`canary_after_fix/`):

    | Canary | Audit | `clock_integrity` | Other results |
    |---|---|---|---|
    | NONE, F1 at 5 Mb/s | **54/54 PASS** | max step 2.8 ms, max rate deviation 0.009 % | receiver 4.99 Mb/s |
    | LINK_DELAY L1 +20 ms, F3 | **56/56 PASS** | max step 2.0 ms, max rate deviation 0.008 % | RTT +39.90 ms for +40 configured; receiver 4.99 Mb/s |

    In both canaries:
    - RSTP: start-up tree as declared, constant inside windows, unchanged by the fault, restored;
    - the storm guard peaked at 742–766 pkt/s and never tripped;
    - teardown left 0 bridges, 0 namespaces and 0 Mininet processes.

    Before the fix, the same two canaries failed `clock_integrity` with rate deviations of up to
    1.9 %.
  - **Docker:** all 6 containers healthy throughout.
  - **Remaining limitations:**
    1. Occasional small Hyper-V time-sync steps (above) will reject about 10 % of runs.
    2. The campaign runner has no option to re-run rejected runs. Replacing them needs a small
       runner extension, for example re-running a list of failed conditions as a new,
       linked campaign. That is not implemented yet.
    3. Guest absolute time follows the Windows clock, which is not continuously NTP-disciplined.
       This does not affect durations or rates.
    4. After any Windows or WSL restart, let the clock settle for at least 5 min and pass the
       gate again before a campaign.
- **Tranche 1 readiness: READY, not launched.**
  - The clock gate passes, both canaries pass every audit, SMALL and LARGE audit compatibility
    is intact, and Docker is unaffected.
  - Before launching: run `scripts/check_clock.py --duration 300` once more, and expect roughly
    4–6 `clock_integrity` rejections to replace.
- **Independent of this:** the SMALL dataset and the LARGE pilot evidence remain valid, and
  Graph-AI work can proceed (`docs/GRAPH_AI_NEXT_PHASE_PLAN.md`).

## 8. Tranche 1 execution: retry support and pre-flight (2026-11-30)

**Targeted retries:** `25e232b`; dry run in `data/validation/large_phase4c/retry_dry_run.txt`.
- **Runner:** `--retry-of CAMPAIGN... [--conditions c_...] [--max-attempts N]`.
  - It runs a new linked campaign for the (condition_id, repetition) keys that have no PASS
    attempt, with the original seed, repetition and order. The config must match by SHA-256.
  - It refuses passed, unknown and exhausted keys (default 3 attempts, hard cap 5) and records
    the attempt number and prior attempts.
  - An auditor exception is recorded as `AUDIT_ERROR` and no longer aborts the campaign.
- **Builder:**
  - It accepts the earliest PASS attempt per key; later valid attempts are excluded as
    duplicates, and failed attempts stay excluded.
  - Runs without condition IDs (SMALL, earlier LARGE) are unaffected: SMALL rebuilds
    byte-identical and its 162 commands are identical.
  - It refuses any campaign listed in `configs/excluded_campaigns.json`, which lists attempt 1.
- 15 tests.

**Pre-flight, 17:55 UTC (`preflight_tranche1.txt`):**
- timesyncd `disabled`/`inactive`;
- 0 OVS bridges, namespaces and Mininet processes;
- C: has 27 GB free (the tranche needs about 34 MB);
- Docker: 6 containers healthy;
- dry run: 45 of 225 runs, about 82.5 min.
- **5-min gate: FAIL** (`gate_preflight_tranche1.json`).
  - The only failure was 2 "steps": −5.1 ms then +5.1 ms, 50 ms apart, net zero. This is a
    **measurement artifact**: the realtime-minus-monotonic offset came from two unbracketed
    calls, and a pre-emption of about 5 ms between them looked like a step that reverted on
    the next sample.
  - Everything else passed: kernel clock +69 ppm, `tick` 10001, worst window 0.14 %, traffic
    ±0.10 %.
  - Every step in all earlier gates is genuine (non-reverting); this is the only artifact.

As instructed, **tranche 1 was not launched**.

**Measurement fix (no threshold change):** `clockcheck.triplet()`, used by the runner at every
window boundary and by the gate, now brackets the realtime and raw reads between two monotonic
reads and reads again when the bracket exceeds 0.5 ms. Otherwise the same artifact could also
have rejected valid runs. One test was added (175 tests OK).

**Next:** rerun the 5-min gate with the corrected detector. If it passes, launch tranche 1.
This needs approval.

