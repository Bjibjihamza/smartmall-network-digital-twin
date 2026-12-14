# Live evaluation on the emulated network

These are **operational measurements** of the digital twin running against the live VM collector. They are not accuracy estimates: the reference evaluation of the model is tests A and B ([`METHODOLOGY.md`](METHODOLOGY.md) §5).

- **Fault used.** Every live fault is the same: *switch SW-SEC off* (`F-OFF-SW-SEC`), injected and restored by the operator.
- **What the diagnostic sees.** It only receives the windows. Operator actions are recorded in the VM journal and only used afterwards to compute delays.

## 1. Sessions and evidence

The evidence of every session is in [`data/results/live_sessions/`](../data/results/live_sessions/).

| Session | What was done | Evidence |
|---|---|---|
| Stage 7.2 (two runs) | healthy → SW-SEC off → restored; a lost window; suspend and resume | [`data/results/enterprise_7_2/`](../data/results/enterprise_7_2/), [`LIVE_7_2.md`](enterprise_study/LIVE_7_2.md) |
| Stage 7.3 (two runs, cold start) | the presentation demo, with fallback to replay when the VM is unreachable | [`data/results/enterprise_7_3/`](../data/results/enterprise_7_3/) |
| 2026-12-13, operator cycles | two cycles driven from the control room | `live_sessions/2026-12-13_operator_cycles/` |
| 2026-12-13, presentation session | chapter 5 of the guided presentation, then the session left running about 80 min | `live_sessions/2026-12-13_presentation/` |
| 2026-12-13, reference session | 2 h 10 min without injection (489 windows) | `live_sessions/2026-12-13_reference_no_fault/` |
| 2026-12-14, cycles | 45 min without injection; three SW-SEC cycles; suspend and resume; server restarted while the collector ran; clean stop | `live_sessions/2026-12-14_sw_sec_cycles/` |

**Analysis of the archived windows.** The windows of the last three sessions were re-diagnosed offline by [`scripts/analyse_live_session.py`](../scripts/analyse_live_session.py).

- It feeds each archived input through the same `Diagnostician`, in the pinned environment, with warnings treated as errors.
- The verdict and top cause matched the server's for every window that the server had recorded: 289/289 in the presentation session and 489/489 in the reference session.
- Per window it records the score and its margin to the threshold, the Top-3, unavailable measurements, the state of each usage flow, and the contribution of each variable to the detection score.

**Independent checks.** During the 2026-12-13 reference session and the 2026-12-14 session, [`scripts/check_live_session.py`](../scripts/check_live_session.py) checked over SSH every 5 min:

- the service processes;
- the camera and NVR progress;
- load, memory, disk and namespaces.

**Raw archives.** The raw VM archives (`/tmp/sml_72`) are not committed. Their SHA-256 sums are in each session's `SHA256SUMS`.

## 2. Delays of the SW-SEC cycles

**Method.** Each delay runs from the command as applied in the collector journal to the publication of the window concerned. It depends on where the command falls inside the 16-second window.

| Cycle (2026-12-14) | Offset in window | First alert | Top cause of that window | SW-SEC ranked first | Fault windows with SW-SEC first | Restoration → window without alert |
|---|---|---|---|---|---|---|
| 1 | 10.1 s | 7.2 s | NAT on R-EDGE | 23.2 s | 4 / 6 | 30.7 s |
| 2 | 3.2 s | 14.0 s | CAM-ENTREE video flow | 30.1 s | 4 / 6 | 29.5 s |
| 3 | 2.7 s | 14.5 s | CAM-ENTREE video flow | 30.6 s | 4 / 6 | 29.8 s |

- **Transition windows.** The first alert window is only partly faulty, and its top cause is not SW-SEC. The window of the restoration ranks a DSW-1 ACL first. These hypotheses are kept as observed.
- **Earlier sessions** used other reference points, so their figures are not directly comparable. They are consistent with these:

| Earlier session | First alert | SW-SEC first |
|---|---|---|
| Stage 7.2, to the browser | 13.5–14.0 s | 29.5–29.9 s |
| Stage 7.3 | 10.1–17.6 s | 17.6–26.3 s |
| 2026-12-13 operator cycles, from the start of the command | 5.7–5.9 s | — |

- **Display latency.** From window close to the browser, the median was 1.38 s and the maximum 1.61 s (stage 7.2). One second of that is the collector's grace period.

## 3. Persistent alerts: a collector defect, found and fixed

**Observation.** In the 2026-12-13 presentation session, which had been left running, the twin switched to a continuous alert about 37 minutes after the session started, with no fault injected at that time.

- From then on, every window alerted.
- The top cause alternated between *CAM-ENTREE video flow stopped* and a DSW-1 ACL (81→80), whose scores were almost tied.

**Cause, demonstrated.**

- `scripts/enterprise_campaign.py` started the emulated camera with a limit of 4,000 images. That limit was sized for campaign trials, which last about one minute. The continuous collector reused it unchanged, so after 4,000 images (about 33 minutes at 0.5 s) the camera really stopped.
- The model detected a real stopped video stream. Its first hypothesis was the catalogue fault for exactly that mechanism, *camera image sender stopped*. These alerts were not false positives.
- **Reproduction.** In the 2 h 10 min reference session without injection, image 4,000 was produced at 22:53:52. All 364 windows after it alerted, with viewing from PC-SEC failing.
  - A timing prediction written beforehand (22:58) was wrong. It had used the image interval of the earlier session, which was lengthened by send failures during the fault; the interval is exactly 0.5 s without injection.

**Fix (live mode only).**

- `camera_images(live)` returns 4,000 in campaign mode, so the protocol is unchanged, and 10,000,000 in live mode.
- Neither the model, the threshold, the data nor the contract changed. This file is not part of the frozen code. Covered by [`tests/test_live_camera.py`](../tests/test_live_camera.py).
- **Verified on the VM** on 2026-12-14: the camera passed 4,000 images (6,406 at the stop), with no persistent alert.

## 4. Isolated marginal alerts: a documented model limit

**Facts.**

- Some fault-free windows alert with a score only 1 to 3 times the threshold. In those windows, all service probes are good and no measurement is unavailable.
- Frequency: 12 of 74 windows in the presentation session, 22 of 124 in the reference session before the camera stopped (17.7 %), and 6 of 186 on 2026-12-14 (3.2 %).
- In the reference session they came in bursts every 35–36 windows (about 9.5 min), each lasting 4–7 windows.
- During the bursts, the IOT-GW switch port counted exactly 88 packets received and 51 sent per window, instead of 123–143 and 72–84. Parking measurements were unchanged.
- **Distribution shift.** Compared with the healthy training windows:
  - the live median detection score is 0.00056, against 0.00021;
  - low IOT-GW port traffic occurs in 0.74 % of training windows, against 17 % live;
  - video acknowledgements are faster live (median 1 ms, against 5 ms).

**Hypotheses, not demonstrated.**

- The periodic traffic drop probably comes from a periodic mechanism of the emulated network, such as MAC learning and ageing in Open vSwitch or neighbour refresh. One-minute campaign trials rarely captured it.
- The very low threshold, chosen for at most 1 % false alarms in training, makes the detector sensitive to this shift.
- Why the 2026-12-14 session showed far fewer such alerts (3.2 % against 17.7 %) is **not explained**.

**Decision.** This is documented as a limit of the frozen model on live data. The threshold was not raised, no window was filtered and the model was not retrained. Understanding the IOT-GW traffic drop is left for future work. It does not change the frozen results on tests A and B.

## 5. Session reliability (2026-12-14)

| Check | Result |
|---|---|
| Windows published | 206 in 57 min; the only two missing windows fall exactly inside the requested suspension |
| Suspend → *interrupted* shown | 6 s |
| Resume → next valid window | 10.6 s |
| Server killed and restarted during the session | reattached to the running collector without restarting it; state and history correct |
| Clean stop (`smartmall.ps1 -Arreter`) | collector stopped; 0 namespaces, 0 OVS bridges, 0 veth, 0 SmartMall processes left on the VM |
| Guided presentation, 53 sequences | all reached without error; navigation never sent an operator action (only display acknowledgements) |
