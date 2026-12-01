# Phase M2.1 guest clock diagnosis

This directory contains VMware evidence for smartmallVX, separate from the WSL2 incident records. Chrony is enabled and active with Ubuntu NTS sources, `rtcsync` and `makestep 1 3`. The latter allows automatic stepping only in the first three clock updates. Both `chrony.service` and `chronyd.service` resolve to `chrony.service` with the same MainPID. The guest identifies as VMware, uses `tsc` and shows no active second guest time discipline.

Independent NTP measurements agreed with Chrony's remaining correction of about 4,159 seconds. The virtual CMOS RTC, configured in UTC, was already close to NTP at the time of measurement. Over 11.189798 RAW seconds, the disciplined monotonic and realtime clocks advanced about 12.1223 seconds, consistent with the kernel's reported tick of 10833 and Chrony slewing the outstanding correction. The boot log shows initial NTP source selection, followed about an hour into boot by sources going offline and coming back, then a recorded 4,514.059579-second error. This timing and the limited startup step allowance explain why the observed correction is being slewed. The event that produced the original offset remains unverified.

The checker now counts distinct active services by canonical systemd unit ID and conservatively preserves active names whose ID lookup fails. The Hyper-V check and exactly-one discipline criterion are intact. Reverting the checker and test diff restores the prior code. No package, Chrony configuration, clocksource, RTC setting or VMware configuration was changed by the audit.

## Operator verification if the offset returns

On the VMware host, verify UTC time against a trusted external reference and check host sleep/resume, VM suspend/resume, snapshot restore and manual host-clock adjustments against the affected boot interval. Guest access does not show the host wall clock, VM hardware configuration or host event history. In vSphere, inspect VM **Edit Settings → VM Options → VMware Tools → Synchronize Time with Host** and record both the periodic and startup/resume settings. In Workstation or Fusion, inspect the VM's VMware Tools periodic sync setting and have the host operator inspect the VM's configuration for `tools.syncTime` and Broadcom's documented one-off synchronization settings. Keep this inspection read-only unless evidence supports a change.

- [Chrony configuration reference](https://chrony-project.org/doc/4.8/chrony.conf.html)
- [Chronyc command reference](https://chrony-project.org/doc/4.8/chronyc.html)
- [Broadcom VMware time synchronization guidance](https://knowledge.broadcom.com/external/article?legacyId=1189)

## Applied correction

The operator ran `sudo chronyc makestep` after the process check and reported `200 OK`. The guest journal independently records a forward step of 4,151.031701 seconds. Chrony applied its outstanding correction once. The step changed the running clock and has no configuration to revert. Stepping back would reintroduce the measured error.

Immediately after the step, Chrony reported zero remaining correction. During the 35-second follow-up, the independent NTP median fell from +17.90 ms to +2.61 ms (NTP minus guest time), with round-trip delay recorded for each source. MONOTONIC advanced 0.967 ppm faster than RAW and realtime advanced 1.075 ppm faster. The kernel tick returned to 10000, and systemd subsequently reported synchronization. These short measurements establish that it was appropriate to start the portable clock gates. The original incident's trigger remains unknown.

## Gate results and decision

The two consecutive invocations of `scripts/check_clock.py --reference ntp --duration 300` exited zero with the repository thresholds. The measured reference intervals include endpoint sampling around the 300-second run.

| Metric | Gate 1 | Gate 2 |
|---|---:|---:|
| Reference elapsed (s) | 305.6877 | 305.7010 |
| RAW / MONOTONIC / realtime versus NTP (ppm) | -2 / -1 / -1 | +2 / +3 / +3 |
| NTP reference uncertainty (ppm) | 170.4 | 172.2 |
| Steps above 5 ms / recorded maximum (ms) | 0 / 0 | 0 / 0 |
| Four-second windows / worst absolute error | 74 / 0.0006% | 74 / 0.0001% |
| Unloaded loopback rate error | -0.025% to +0.077% | -0.046% to +0.061% |
| Kernel tick range / unbracketed reads | 10000–10000 / 0 | 10000–10000 / 0 |
| Verdict | PASS | PASS |

At 15:41:48 UTC the guest and the RTC showed the same displayed second. Systemd still reported synchronization and Chrony reported 0.172447 ms remaining correction. A follow-up independent check had two responders with a +2.960 ms median and one timeout. Neither gate loopback port remained bound. Persistence was verified in the running guest through both gates, about 11 minutes after the step. Cold boot and resume behavior were outside this test.

All eight environment checker tests passed. The offline suite discovered 193 tests, with 159 passing and 34 skips due to absent Mininet or historical evidence. The read-only checker now passes the single-discipline check and still reports 11 unrelated readiness failures.

**GO for experimental toolchain preparation.** Experimental collection still requires the remaining migration validations and a fresh preflight. This phase installed no packages and launched no Mininet experiments or campaigns.
