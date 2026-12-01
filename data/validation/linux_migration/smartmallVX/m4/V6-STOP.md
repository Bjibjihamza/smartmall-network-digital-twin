# V6 precheck stopped safely at a campaign boundary

**FAIL. V6 is incomplete and the guest needs privileged OVS cleanup before qualification resumes.** The VMware precheck campaign was `campaign_LARGE_phase4_precheck_20261201T164655Z_da8e54`. It ran the unmodified `configs/large_phase4_precheck.json` using `sudo /usr/bin/python3 -B -u scripts/run_small_scenario_campaign.py configs/large_phase4_precheck.json --stop-on-fail`. Ten experiments finished. The six remaining experiments never started.

## Timing and results

After eight runs, the 144 measured collection samples were all at least 0.6216 s. Even if the remaining 144 samples had been zero, the final median would have been at least **0.31080 s**, above the accepted WSL2 median **0.29070 s**. The approved boundary guard attempted to stop the campaign at that point. A child was already running. The guard subsequently exited with the campaign still active, and the console relay was suspended. The exact reason the guard exited was not captured.

When the stop request arrived, run 10 was already active. At 17:07:36 UTC the campaign metadata directory was temporarily renamed within the same filesystem while the child ran. When run 10 returned, the parent saved the raw runner log and standalone audit, then exited on the missing campaign metadata path before starting run 11. No experiment process was signaled. After the parent exited, the original directory was restored, its console output was flushed, and the stopped console wrapper was closed. The original manifest has nine rows and retains `status: running` as it was written. A separate, derived offline inventory links the tenth completed incident and its standalone audit without changing the original manifest.

| Check | VMware partial precheck | Accepted WSL2 or required criterion |
|---|---|---|
| Coverage | 10 finished, 6 unattempted. Nine in original manifest, tenth captured separately. | 16 completed |
| Independent audits and predicted observability | **10/10 PASS**, **10/10 agree**. All ten re-audits agree with original collection audit files. | 16/16 for both |
| Median / p95 / max collection | **0.7121 / 1.0035 / 1.4438 s** across 180 samples. Final best-case median after ten was **0.67625 s**. | **0.2907 / 0.4863 / 0.8422 s** across 288 samples |
| Window duration | **4.6424–5.4319 s**, median **4.71095 s**, **0/90 overruns** under the existing audit definition. | **4.2386–4.8454 s**, median **4.2865 s**, zero overruns |
| Clock and storm guard | All clock audits passed, max recorded step **6 µs**, max rate deviation **3 ppm**. Chrony synchronized after stop. Guard never tripped, max **5,313.5 pkt/s**. | No failed clock audit or guard trips |

For the bandwidth measurements already obtained, L6 received **19.3542 Mb/s** under the 20 Mb/s cap with **+48.565 ms** congestion RTT, versus **19.1481 Mb/s** and **+50.333 ms** in the tracked WSL2 analysis. L28 received **9.6685 Mb/s** under the 10 Mb/s cap with **+99.316 ms**, versus **9.5019 Mb/s** and **+108.374 ms**. These are partial engineering measurements. The completed runs cannot qualify the failed precheck and are outside production dataset inputs.

## Cleanup and OVS findings

No campaign, scenario, Mininet shell, iperf3 workload or named test namespace remained after the stop. OVS units are active after service recovery. The host link inventory still contained down interfaces **s1–s11** and **ovs-system**. The systemd journal shows four `ovs-vswitchd` segmentation faults with automatic restarts during the teardown intervals of runs **2, 4, 7 and 10**. The runner's existing cleanup field can report an empty list when the OVS query itself fails because it records stdout without checking command status. The journal and independent interface inventory therefore take precedence over the passing per-run cleanup audit. The retained apport crash file and OVS daemon log are root-owned. The HTB quantum warning appeared in all ten runs, including the ones without an observed crash. There is no established causal link between these warnings, segfaults or collection overhead.

Privilege is still required to inspect OVSDB and remove or otherwise resolve the residual test interfaces. No further privileged command was requested or attempted interactively. The campaign remains stopped. Once privileges are available, diagnose OVS and verify cleanup before any new execution. Preserve V3–V5 as the passed checkpoint and reassess any gate affected by a remediation. V6 requires a complete passing precheck on the qualified configuration before V7.

[Partial analysis](v6-analysis-partial.json) · [Measurements](v6-measurements.json) · [Boundary guard log](v6-boundary-guard.txt) · [Cleanup evidence](v6-stop-cleanup.txt) · [OVS service events](v6-ovs-service-events.txt) · [Evidence manifest](v6-evidence-sha256.json)
