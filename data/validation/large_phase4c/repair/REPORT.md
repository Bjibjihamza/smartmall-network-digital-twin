# WSL2 clock repair — controlled diagnostic (2026-11-30)

**Result:** the competing time-synchronisation hypothesis is **supported (Case 1)**.
- With `systemd-timesyncd` stopped, the guest clock became stable after about 5 min of
  settling, and the clock gate **PASSED** with the corrected gate.
- Restarting it brought the instability back within seconds.
- The original state was restored and verified. No permanent change was made.

## Phase A — read-only diagnosis (`phaseA_*.txt`)

| Item | Found |
|---|---|
| Windows Time | `w32time` RUNNING, start type DEMAND_START (unchanged). Source `time.windows.com,0x9`, NTP. Last successful sync 14:27:31, none since (poll interval 1024 s) |
| Windows offset vs NTP | **−0.363 s** (Windows behind), consensus of 4 servers, 7 ms spread. Since the manual step at 14:36, Windows Time has kept slewing away from NTP |
| WSL / kernel | WSL 2.6.1.0; kernel 6.6.87.2-microsoft-standard-WSL2; Windows 10.0.26300.9974 |
| Clocksource | `hyperv_clocksource_tsc_page` (available: tsc_page, msr, acpi_pm) |
| Hyper-V time sync | kernel `hv_utils.timesync_implicit=1` (`Y`); TimeSync IC v4.0; PTP clock `/dev/ptp0` → `hyperv` |
| Ubuntu `systemd-timesyncd` | **enabled, active**; server ntp.ubuntu.com; poll 32 s; offset seen **+365 ms** (= the Windows offset); default configuration, no drop-ins |
| Other disciplines | chrony, ntpd, ntpsec, openntpd: none. Docker Desktop distro: no time daemon |
| Docker | 6 containers healthy (MSW: api, web, admin, postgres, redis; kalamos-latex). They share the same kernel clock |
| Distro lifecycle | Ubuntu stops when idle and restarts on the next `wsl.exe`. timesyncd restarts with it and steps the clock at "initial synchronization" |

**Interpretation:** exactly two mechanisms adjust the one shared kernel clock, and they use
references 0.36 s apart:
- Hyper-V time sync → the Windows clock;
- timesyncd → NTP.

## Phase B — isolation test (`phaseB_isolation.sh`, `phaseB.log`, `gate_*.json`)

**Procedure** (one WSL session, so the distro could not restart mid-test):
1. Record the initial state: `enabled` / `active`.
2. Baseline gate, 300 s.
3. `systemctl stop systemd-timesyncd`. It was not disabled or masked, and no configuration
   changed. Hyper-V time sync and Windows were untouched.
4. 30 s pause, then 3 gates of 300 s each, with an automatic abort if any step exceeded 1 s or
   the rate error exceeded 10 %. The abort did not fire.
5. `systemctl start systemd-timesyncd`, by a trap that runs on any exit.
6. Post-restore gate, 120 s.

**Reference:** Windows QPC through a persistent helper, uncertainty 0.6–1.7 ppm. Load (2 CPU
burners plus 40 Mb/s loopback UDP) runs in the middle third of every gate.

The verdicts below are recomputed with the corrected loopback frame size, with thresholds
unchanged (`phaseB_verdicts_recomputed.json`).

| Gate | timesyncd | RAW vs host | MONOTONIC vs host | Realtime steps (max) | Worst 4-s window | Loopback flow vs host | Kernel `tick` | Verdict |
|---|---|---:|---:|---:|---:|---:|---|---|
| A baseline | active | 0 ppm | −0.060 % | 10 (0.345 s) | 4.32 % | −4.35…+3.47 % | 9167–10053 | FAIL |
| B1 (0.5–5.5 min after stop) | stopped | 0 ppm | −0.103 % | 8 (0.099 s) | 1.81 % | −1.34…+1.80 % | 9868–10691 | FAIL (settling) |
| B2 (5.5–10.5 min) | stopped | 0 ppm | **+0.003 %** | **0** | 0.213 % (2 loaded windows) | **±0.09 %** | 10000–10002 | FAIL, marginal (see below) |
| B3 (10.5–15.5 min) | stopped | 0 ppm | **+0.003 %** | **0** | **0.103 %** | **±0.04 %** | **10000** | **PASS** |
| C after restore | active | 0 ppm | −1.206 % | 8 (0.500 s) | 8.33 % | −5.54…+4.75 % | 9167–10834 | FAIL |

**Reading the results**
- **Settling:** B1 still carries the `tick` and frequency that timesyncd left in the kernel.
  It took about 5 min to settle.
- **B2:** it misses only on two windows under load, at 0.213 % and 0.210 %, about 8.5 ms in
  4 s. That is the size of the jitter of a single host-reference read under CPU load. The gate
  now records each window's reference latency (`ref_rtt_s`), so the two can be told apart in
  future runs. No threshold was changed.
- **B3:** everything is within tolerance, and the kernel `tick` stayed at exactly 10000.
- **C (control):** restarting timesyncd immediately reproduced the fault, at an even larger
  size.

**Gate correction (bug, not tolerance):** `scripts/check_clock.py` assumed a 14-byte link header
in the loopback byte count. `/proc/net/dev` counts 1228 B per 1200-B payload on `lo`, consistent
with the 5.12 Mb/s measured for 5 Mb/s earlier the same day. The old constant produced a constant
−1.13 % "flow error" even with a perfect clock.

## Phase C — interpretation: Case 1

The conflict hypothesis is supported by a controlled A/B/A sequence on the same machine and
session.

The guest's hardware timebase (RAW) was exact throughout, at 0 ppm against host QPC. The
instability is produced entirely by two disciplines alternately adjusting the shared kernel
clock toward references that disagree. With one discipline left (Hyper-V time sync), the
following all reached SmartMall tolerances:
- the kernel rate, `tick` and frequency;
- realtime continuity;
- 4-s windows;
- timer-paced traffic.

## Restoration (verified twice)

- **At the end of the script:** `enabled=enabled active=active`, identical to the initial state.
- **Independently, in a fresh distro session** (`state_after_restore.txt`): `UnitFileState=enabled`,
  `ActiveState=active`, no mask (no `/etc/systemd/system/systemd-timesyncd.service`).
- **Docker:** all 6 containers healthy before and after; api 200, web 200, admin 307.

## Durable repair (proposed, NOT applied — needs approval)

**Smallest fix:** keep a single time discipline in the WSL VM by disabling Ubuntu's
`systemd-timesyncd`, so that Hyper-V time sync alone keeps the guest on the Windows clock.

```bash
sudo systemctl disable --now systemd-timesyncd     # reversible: sudo systemctl enable --now systemd-timesyncd
```

`disable` is enough, because no other unit pulls it in. `mask` is stronger and also reversible
(`unmask`). After applying it, run `scripts/check_clock.py --duration 300` until two consecutive
gates PASS. Allow at least 5 min of settling after the change, and after every Windows or WSL
restart.

**Optional, Windows side (separate decision):** guest absolute time will equal Windows time,
which is currently 0.36 s off NTP, because `w32time` is demand-start and rarely syncs. Experiment
validity does not depend on absolute accuracy: durations, rates and steps do. Traceability would
benefit from a Windows clock that stays disciplined. Any change of this kind (w32time automatic
start) is a permanent Windows configuration change, for you to decide.

## Risks

| Area | Risk with the durable fix | Mitigation |
|---|---|---|
| Docker (MSW, Kalamos) | Shared kernel clock follows Windows time (±0.4 s from NTP today) instead of being pulled toward NTP by Ubuntu. Containers become *more* stable (no more 0.1–0.7 s steps). Sub-second absolute error is irrelevant to the dev stack | none needed |
| Windows clock corrections | Any later step of the Windows clock (resync, manual change) is passed to the guest by Hyper-V time sync as a step | Don't resync or change Windows time during a campaign. `clock_integrity` rejects any affected run anyway |
| Distro restarts | No longer cause an initial NTP step | — |
| Mininet / experiments | None from the change itself. Gate before every campaign; per-run `clock_integrity` stays in force | `scripts/check_clock.py` |
| Reversal | Fully reversible with one command | `enable --now` |

**Not done:** no permanent change, no restart, no Windows administrator operation, no Hyper-V,
registry, `.wslconfig` or kernel change. No SmartMall experiment or campaign was run, and no
dataset or earlier evidence was modified.

## Follow-up: fix applied and validated (2026-11-30)

See `docs/LARGE_PHASE4C_TRANCHE1_VALIDATION.md` §7: fix applied at 16:30 UTC (`fix.log`), 30-min observation (`observe_30min.json`), two consecutive PASS gates (`gate_final_1/2.json`), canaries 54/54 and 56/56 PASS (`../canary_after_fix/`).
