# VMware M4 remediation and requalification

This work resumes the [preserved M4 checkpoint](../m4/README.md). The original V3–V5 outputs and all 151 original V6 files were preserved, and the 151-file manifest passed re-verification. The original precheck remains outside the qualification and production inputs.

## OVS teardown

Passwordless `sudo -n` was verified. OVSDB was empty while the kernel still held `system@ovs-system` with 105 flows and only the twelve internal ports `ovs-system` and `s1`–`s11`. After verifying there were no OVSDB bridges or experimental workloads, `sudo -n ovs-dpctl del-dp system@ovs-system` removed the orphaned datapath. Only `lo` and `ens33` remained. No named namespaces remained. The guest's OVS version stays Ubuntu 3.7.1-2.

Three crash logs share the same executable-relative backtrace. The fourth fault instruction is four bytes later in the same bundle-move code, with an added reconfigure frame. The apport core, symbolicated against the Ubuntu debug package with build ID `101a0f0f497732638d40f579a2d3ec7a74efb150`, lands in `bundle_move(old=NULL, new=NULL)` from `rstp_run()`. The journal and OVS logs place the crashes during teardown after backing veth devices went missing. The project now removes its RSTP bridges in a checked OVSDB transaction before Mininet deletes the links. New incidents record the checked cleanup result and whether the OVS daemon PID set changed. The audit rejects a daemon restart, residual project resources or failed cleanup. Historical incident audit criteria are unchanged.

The private crash copy, unpacked core and full daemon log are retained under `~/smartmall-m4/remediation`. The source apport report SHA-256 is `5bea819d85afc9c7a072941ebb95b2f64b8871bee12df1c97a4f09d3b606ff76`. The HTB quantum warnings also appeared in runs without crashes. No evidence connects them to this OVS stack trace.

[Symbolicated stack](ovs-crash-stack.txt) · [Verified cleanup](residual-after.txt) · [OVS RSTP source](https://github.com/openvswitch/ovs/blob/v3.7.1/ofproto/ofproto-dpif.c)

## Collector profile

The diagnostic lab instantiated the same 86 qdisc-configured veth endpoints without starting OVS bridges. It had 25 namespace groups. The root group owned 62 interfaces, so the old serial root batch started 124 separate `tc` processes. An eight-worker executor could not hide that critical path. Each case used seven measurements. The second profile interleaved the original and candidate cases to reduce differences from load over time.

| Measurement | Median |
|---|---:|
| First profile, old collector / root subprocess | 1.620 / 1.612 s |
| First profile, link query only / matched process-count control | 0.109 / 0.509 s |
| First profile, splitting only old root commands into four jobs | 0.382 s |
| Interleaved old / persistent tc batch | 0.805 / 0.207 s |
| Old / persistent tc batch, child system CPU | 0.747 / 0.312 s |
| Old / persistent tc batch, parent Python CPU | 0.047 / 0.032 s |
| Old / persistent tc batch, summed parsing wall time | 0.0069 / 0.0038 s |
| Individual `tc` qdisc / class query in the interleaved profile | 0.00445 / 0.00482 s |
| Individual OVSDB / OVS appctl query in the interleaved profile | 0.00681 / 0.00441 s |
| Prior V6 / accepted WSL2 median across per-run RSTP poll medians | 0.00615 / 0.00440 s |

Higher involuntary child context switches and a variable baseline show scheduling contributed to the spread. The expensive path remained present without active OVS bridges and shrank when process creation was removed. Python parsing and standalone OVS latency are small relative to the original collection time. The collector keeps the same namespace groups, worker count, kernel queries, CSV fields and timestamps before individual queries. It reuses one line-buffered `tc -j -s -batch -` process per namespace and converts JSON units into the existing telemetry fields. The legacy text sampler remains available. The simpler unsplit root batch met the target in the diagnostic. The live precheck still has to meet the accepted WSL2 **0.29070 s** median.

[First profile](profile.json) · [Interleaved profile](profile-batch.json)

## Requalification scope

The patched code requires V0 and the V2 collector check again, and changes code used by V4–V6. V1 and the two V3 clock gates retain their original results because no system tool, clock service, kernel or threshold changed. V0 passed 196 tests with zero skips. The V2 functional rerun passed every blocking check, including the new batch parser.

V4 and V5 must pass before restarting V6 from its original 16-condition plan. The failed partial VMware precheck is preserved as diagnosis. It cannot contribute runs to the new validation.

### V4 rerun

**PASS.** The complete Phase 2 smoke reproduced root DSW-1, the nine blocked links, the 35/43/86 inventory and all 72 forwarding directions. All 276 host pairs were reachable without loss. The eight events reproduced their expected final state, and the final tree and reachability recovered. The OVS daemon identity was unchanged, the independent pre/post resource snapshots matched, and the storm guard stayed below its threshold.

The new batched output matched the legacy sampler's interface state and qdisc configuration, with zero counter decreases. Eight-worker samples were `0.1503`, `0.1492` and `0.1695` s. At 5, 40 and 80 Mb/s configured, iperf3 delivered `4.9932`, `39.9437` and `79.8843` Mb/s with zero loss and the expected path. The existing window-overrun check recorded zero overruns. Startup to stable was 23.985 s versus 22.429–22.684 s in the WSL2 reference.

[V4 criteria and convergence](v4-criteria.txt) · [Smoke output](p2_smoke/summary.json) · [Clock observer](v4-clock-observer.json)

### V5 rerun

**PASS.** The preserved V5 commands and seeds were rerun under the corrected collector with a separate output root. The NONE F1 and LINK_DELAY L1 F3 canaries passed **55/55** and **57/57** checks, including clock integrity and the new OVS daemon/resource check. NONE receiver rates were **4.9985 / 4.9968 Mb/s**. The delay case was **+40.063 ms** and its receiver rates were **4.9954 / 4.9970 Mb/s**. Both clock snapshots remained synchronized and both pre/post resource inventories matched.

[NONE criteria](canary/none/criteria.txt) · [Delay criteria](canary/delay/criteria.txt)

### V6 stopped attempt, independent verification

The corrected attempt `campaign_LARGE_phase4_precheck_20261201T173025Z_861dc0` stopped by operator request after 15 runs. Its 226 file hashes were reverified. A derived offline inventory ([v6-stopped-inventory](v6-stopped-inventory/manifest.json)) holds the 14 unchanged manifest rows plus row 15, reconstructed from its incident and standalone audit. The independent re-audit passed **15/15** and **15/15** predictions agree. The original manifest is unchanged. This attempt is preserved as evidence and does not contribute runs to V6.

### V6 rerun

**PASS.** This was a full clean rerun with the same config SHA-256, seed 2026112902 and original order, using source byte-identical to the stopped attempt. The campaign is `campaign_LARGE_phase4_precheck_20261201T181015Z_5eb079`, all 16 runs at 120–138 s each. Results:

- Collection audits **16/16**, independent re-audit **16/16** including clock, predictions **16/16**, storm guard peak **4,554.6 pps**.
- Zero cleanup diff, unchanged `ovs-vswitchd` PID and start time, Chrony synchronized.
- Overruns **0/144** windows. Collection median **0.1387 s** versus **0.2907 s** WSL2 (p95 0.1886, max 0.3043). Windows were **4.1127–4.3045 s** versus 4.2386–4.8454 s. The maximum clock step was 0.01 ms.
- L1 delay **+40.028 ms** on the same 15 pairs. L14 reroute **+4.136/+4.106 ms** versus WSL2 4.154/4.076 on the same two pairs. L4 reroute **±2.08–2.18 ms** on the same five pairs, signs matching.
- L14 5% loss: receiver loss **4.858%** versus 4.795% WSL2, impaired ICMP 4/63, qdisc drops 323 versus 319.
- L28 10 Mb/s cap: **9.8813** versus 9.5019 Mb/s, drops 38,034 versus 38,731. L6 20 Mb/s cap: **19.4163** versus 19.1481 Mb/s, drops 25,904 versus 26,149.

[Criteria](v6-run2/v6-criteria.txt) · [Analysis](v6-run2/v6-analysis.json) · [Re-audit](v6-run2/v6-audit.txt) · [Console](v6-run2/v6-console.txt)
