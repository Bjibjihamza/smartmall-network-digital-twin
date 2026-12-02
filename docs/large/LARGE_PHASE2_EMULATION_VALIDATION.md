# LARGE Phase 2 — Safe emulation and forwarding validation

**Scope.** Make LARGE (35 nodes, 43 links, 9 independent Layer-2 cycles) run safely under Mininet,
and measure its actual forwarding behaviour: loop prevention, spanning tree, connectivity,
recovery, telemetry cost and traffic generation. Phase 2 ran no fault campaign, produced no
dataset rows, trained no model, and did not modify any raw data, audit or validated dataset.

**Outcome.**
- LARGE runs safely with OVS RSTP. In 10 LARGE start-ups (3 official sessions, 5 trial sessions, 2
  runner smoke tests) no storm occurred. The guard never tripped; start-up
  traffic peaked at 79 pkt/s per interface. Every session ended with no bridge, interface or
  Mininet shell left.
- The **measured** spanning tree is the same in every start-up and equals the Phase 1 assumption:
  root DSW-1, blocked L2, L5, L10, L15, L20, L25, L30, L35, L40. This was not assumed; it was
  read from ovs-vswitchd and confirmed with MAC-table paths and iperf3 byte counters. It is
  now the declared tree for fault expectations, and the runner re-checks it at every start-up.
- The 276 host pairs are all reachable with 0 % loss. All 72 directed probe paths measured from
  the MAC tables match the observed tree.
- Detected link failures reroute in under 0.11 s, with 1–3 pings lost at 10 ms intervals. Losing
  a blocked link has no effect at all. A switch black hole is **not** detected by RSTP and
  stays an outage until it is removed.
- Telemetry is feasible within the 4 s SMALL window. A full sample of the 86 interfaces takes
  0.3–0.5 s with the new batched collector and 0.4–0.8 s with the legacy one. There were no
  window overruns in 18 measured windows, and overruns are now detected and audited.
- iperf3 at 5, 40 and 80 Mb/s was verified at the receiver with 0 % loss in the official
  sessions, on the expected path.
- The test suite has 120 tests, passing on Windows (115, plus 5 skipped that need Mininet) and in
  WSL (all 120). SMALL is unchanged: 168/168 audits identical, the dataset rebuild is
  byte-identical, and the 162 campaign commands are identical.

---

## 1. Actual Mininet / OVS configuration

**Environment** (recorded in every session's `provenance.json`): Ubuntu 22.04 on WSL2, kernel
6.6.87.2-microsoft-standard-WSL2, Open vSwitch 2.17.12 (kernel datapath), Mininet 2.3.0-1ubuntu1,
iperf3 3.9, iproute2-5.15, Python 3.10. Nothing outside the emulated network was changed: no
Windows/WSL network setting, no sysctl, no global OVS option. Every bridge, veth pair and namespace
is created by Mininet for the session and removed at the end (section 4.6).

**Topology instantiation.** `smartmall.emulation.SmartMallTopo` builds `topologies/large.json`
exactly as derived offline in Phase 1: 11 switches `s1..s11`, 24 hosts `h1..h24` (10.42.0.11–34/24),
43 `TCLink`s with the declared bandwidth (1000 Mb/s inter-switch, 100 Mb/s access) and 1 ms
`netem` delay on each end, 86 interfaces whose names equal `topology.interface_inventory` (checked
at every start-up).

**Bridges.** Every switch is an `RSTPBridge` (`emulation.py`), an `OVSBridge` in standalone mode
(OpenFlow `NORMAL` MAC learning, no controller) whose RSTP settings are part of the bridge's
**creating** `ovs-vsctl` transaction:

| Setting | Value | Why |
|---|---|---|
| `stp_enable` / `rstp_enable` | `false` / `true` | 802.1w, not 802.1D (section 2) |
| `fail_mode` | `standalone` | MAC learning without a controller (as on SMALL) |
| `other_config:rstp-priority` | DSW-1 4096, DSW-2 8192, others 32768 | root at the distribution layer, deterministic secondary root |
| `other_config:rstp-address` | `02:00:00:00:00:<switch index>` | deterministic bridge IDs (veth MACs are random per run) |
| port `rstp-path-cost` | 20 000 (1 Gb/s), 200 000 (100 Mb/s) | IEEE 802.1D-2004 costs from the **declared** speed (veth would give OVS 2 000 for every port); visible in `rstp/show` |
| port `rstp-port-admin-edge` | `true` on the 24 host-facing ports only | hosts never send BPDUs |
| port `rstp-port-auto-edge` | `false` everywhere | a switch-facing port can never become edge |
| hello / max age / forward delay | 2 s / 20 s / 15 s (802.1w defaults) | not tuned; measured instead |

**Loop protection before traffic.**
1. Mininet's constructor creates namespaces and veth pairs but **no bridge**, so nothing can loop yet.
2. A storm guard thread (`StormGuard`) starts **before** the first bridge exists. Every 0.25 s it
   reads `rx_packets`/`tx_packets` of all 62 switch interfaces from sysfs. If any interface
   exceeds 30 000 pkt/s, it deletes every bridge in one `ovs-vsctl` transaction, which stops all
   forwarding at once, and fails the session. For scale: a quiescent RSTP network carries about
   0.5 BPDU/s per port, the largest generated load (80 Mb/s of 1200-byte datagrams) is about
   8.3 kpkt/s, and a veth Layer-2 loop runs at more than 10⁵ pkt/s.
3. `net.start()` creates each bridge with RSTP already enabled. Non-edge RSTP ports start
   `Discarding`, so no frame crosses between bridges until RSTP has assigned port roles. Only
   host-facing edge ports forward at once, and a host port cannot close a loop.
4. The OVSDB settings of all 11 bridges and 62 ports are read back and compared with the intended
   configuration (`verify_rstp_config`). Any difference deletes the bridges.
5. `ovs-appctl rstp/show` is polled every 0.2 s until the observed tree has been stable and
   unchanged for 2 s, with a 60 s bound. "Stable" means: exactly one root that every bridge
   agrees on, no `Learning` port, every inter-switch link either forwarding on both ends or
   blocked (`Alternate`/`Backup`+`Discarding` facing `Designated`+`Forwarding`), and the
   forwarding links forming a spanning tree of all 35 nodes.
6. Only then is host traffic generated (pings, iperf3). The guard keeps running for the whole
   session.

**Bounded procedures.**
- Start-up and each recovery wait have a 60 s bound.
- Each event's observation is bounded (12 s of pings, then at most 45 s waiting for a stable tree).
- The session has a hard limit (`--max-runtime-s`, 1500 s, via SIGALRM).
- SIGINT and SIGTERM raise an exception, so the `finally` block always runs.

That block stops the guard, runs `net.stop()`, and checks that no bridge, `sN-ethM`/`hN-ethM`
interface or Mininet shell remains (`cleanup_report`). Only if something remains does it run
`mn -c` and record the result.

The scenario runner uses the same start-up (`Lab.start` → `start_network`). The validation
driver, `scripts/validate_large_forwarding.py`, reuses the runner's `Lab`, `Injector` and
`FlowSegment`, so the fault mechanisms and traffic generator measured here are exactly the
ones a fault campaign uses.

## 2. Forwarding technology selected and justification

**Selected: OVS RSTP (IEEE 802.1w), `forwarding.mode = "rstp"`.**

| Option | Assessment |
|---|---|
| plain MAC learning (`tree`) | Refused for any topology with cycles (broadcast storm). Kept for SMALL, unchanged. |
| 802.1D STP (`stp`) | Supported by OVS, but it converges only through listening/learning timers: 30 s after start-up and 30–50 s after a failure. Every LINK_FAILURE would then put a 30–50 s outage into the FAILED phase, which is unrealistic for a modern LAN and longer than the whole FAILED phase. Kept for dry runs only. |
| static tree (`static_tree`) | Simple and deterministic, but it never repairs a failure, so it would emulate a network without redundancy. Not implemented. |
| OpenFlow controller (shortest path or similar) | Adds a dependency and a controller failure domain, and changes the "switch" semantics of every fault family. Rejected for this project. |
| **RSTP** | Available in OVS 2.17 (`rstp_enable`, `ovs-appctl rstp/show`); state can be observed per port; failure-driven rerouting is sub-second (section 5); standard behaviour of enterprise access/distribution LANs. |

STP and RSTP cannot both be enabled on one bridge (`stp_enable=false` is set explicitly).
`forwarding.EMULATION_SUPPORTED_MODES = ("tree", "rstp")`. `static_tree` and `stp` remain
dry-run only, and plain bridges on a cyclic topology are refused before anything is created.

**Evidence.** Three official sessions, each on its own freshly started network:
- [`data/validation/large_phase2/p2_20261128T202532Z`](../../data/validation/large_phase2/p2_20261128T202532Z)
- `p2_20261128T202953Z`
- `p2_20261128T203415Z`

Each session ran `scripts/validate_large_forwarding.py --steps all` and took about 255 s. Each
folder holds:
- one JSON file per step and per event, plus the raw `rstp/show` text at convergence and in the
  middle of each event;
- the iperf3 client and server JSON;
- `run.log` and `provenance.json` (git commit `12bd117` plus the list of uncommitted files, tool
  versions, and the SHA-256 of every source involved, identical in all three sessions and equal
  to the committed sources);
- `SHA256SUMS.json`.

Runner smoke tests (section 8) are in
[`data/validation/large_phase2_runner_smoke/`](../../data/validation/large_phase2_runner_smoke).
Unless stated otherwise, figures below are the range over the three official sessions.

## 3. Observed spanning tree and blocked links

**Start-up convergence (measured).** `net.start()` takes 0.9–1.2 s. The tree is stable
22.4–22.7 s after start-up, with very little variation (22.4–22.9 s in all 10 start-ups). The
sequence was the same each time, as polled in `bringup.json`:

| t after start (s) | State |
|---|---|
| 0 | 6–8 bridges each still believe they are root; all inter-switch ports `Designated/Discarding` |
| ≈ 1.0–1.2 | single root DSW-1 agreed by all 11 bridges; most ports have their final roles |
| ≈ 5.1–5.3 | only 5 ports still `Designated/Discarding`: the four facing a blocked link from the distribution side (L5, L10, L20, L30) and one host-facing edge port, a different one in each run (L12 or L27) |
| ≈ 21.4–21.9 | those ports reach `Forwarding` by the forward-delay timer (15 s); tree stable |

Interpretation:
- **Faster parts.** Root election and most roles take about 1 s (proposal/agreement).
- **Ports facing a blocked link.** They get no agreement, because the other end is `Alternate`,
  so they use the 802.1w timer path. This affects no traffic: those links are blocked anyway.
- **Host edge port.** The one host edge port that waits for the timer seems to be a start-up race
  in OVS. Every host port is configured admin-edge, and this was verified in OVSDB. Its host is
  unreachable for about 21 s after start-up. Traffic starts only after the stable-tree check, so
  this is a start-up cost, not a measurement error.

**Measured tree (identical in all 10 start-ups).**

| | Measured | Phase 1 assumption |
|---|---|---|
| Root bridge | DSW-1 (priority 4096, system ID 02:00:00:00:00:01), agreed by all 11 bridges | DSW-1 |
| Forwarding links | 34 (19 inter-switch + 24 host − 9 blocked) | 34 |
| Blocked links | L2, L5, L10, L15, L20, L25, L30, L35, L40 | same |
| Components over forwarding links | 1 (spanning tree of all 35 nodes) | 1 |
| Root ports | DSW-2/DSW-3 → DSW-1 (L1/L3); every access switch → its DSW-1 uplink when present (L4, L9, L19, L29, L34), otherwise → DSW-2 (L14, L24, L39) | — |

**How the blocked links are blocked.** On each of the nine blocked links, the end that loses
(the access-switch end, or DSW-3 on L2) is `Alternate/Discarding`, and the other end is
`Designated/Forwarding` (`tree.json`, `blocked_port_detail`). These are healthy standby links,
physically up with carrier. They are reported as `blocked`, never as disconnected.

The DSW-2/DSW-3 tie-break (L39 forwarding, L40 blocked) is decided by the configured DSW-2
priority (8192 against 32768), not by chance.

**Comparison with Phase 1.** The measured tree equals the Phase 1 assumption exactly
(`compare_trees`: root and active set match, no difference in either direction). This was
measured, not assumed. Without the explicit priorities and system IDs, OVS derives the bridge ID
from interface MACs that are random on every run, so the root would not be reproducible.

**Consequences for expectations.**
- This tree is now the declared tree: `configs/large_phase2_smoke.json` and the runner's
  `--blocked-links`. `forwarding.path_model` is now `declared_spanning_tree`.
- The runner aborts if a start-up yields a different tree (`tree_check`, audited as
  `rstp_startup_tree_matches_declared`).
- With this tree, L3 (DSW-3–DSW-1) carries no host-to-host traffic and is on no probe path.

## 4. Connectivity validation

| Check | Result (all three sessions) |
|---|---|
| Nodes instantiated | 24 hosts + 11 switches = 35 |
| Links instantiated | 43 |
| Interfaces | 86, Mininet's map is exactly `topology.interface_inventory`; all admin-up with carrier |
| 36 `access_coverage` probe pairs (5 pings) | 36/36 reachable, 0 % loss (1.7 s) |
| All 276 host pairs (3 pings, 24 concurrent) | 276/276 reachable, 0 % loss (5.2–5.4 s) |
| Mininet `pingAll` (552 directed pings) | 0 % loss (6.2–6.5 s) |
| Paths from MAC tables (72 directed probe paths) | 72 complete, **0 mismatches** with the observed tree |
| Min RTT within [2·Σdelay − 0.5, 2·Σdelay + 3] ms of the observed tree path | 276/276 |

**Paths.** Each path was measured by walking `ovs-appctl fdb/show` from the source's access
switch, mapping OpenFlow port numbers to interfaces through OVSDB. The OpenFlow port number is
not the `ethN` index.

**RTT by observed hop count** (all 276 pairs; mean, with min–max in brackets):

| Hops | Pairs | Expected min | Session 1 | Session 2 | Session 3 |
|---:|---:|---:|---|---|---|
| 2 | 24 | 4 ms | 6.0 (4.1–11.0) | 5.3 (4.1–6.4) | 5.7 (4.1–12.8) |
| 4 | 117 | 8 ms | 12.8 (8.3–23.5) | 11.7 (8.2–17.2) | 12.1 (8.3–18.5) |
| 5 | 135 | 10 ms | 16.1 (10.3–27.4) | 14.8 (10.2–20.5) | 15.6 (10.3–28.1) |

**Reading the RTTs.**
- The minimum RTT is the netem floor (1 ms per interface egress, so 2 ms per link round trip)
  plus about 0.1–0.3 ms. This confirms the hop count of every pair.
- Mean and maximum are higher because the first ping of a pair includes ARP and MAC learning,
  and because 24 pairs are pinged at once. The baseline RTT for a LARGE probe pair is
  therefore about 5–16 ms, depending on the path. It is not one constant as on SMALL.

**No loops or anomalies.**
- No unintended loops: the storm guard sampled all 62 switch interfaces every 0.25 s for the
  whole of each session, about 990 samples. The peak was 9.9–11.9 kpkt/s, on `s1-eth1` during
  the 80 Mb/s iperf3 run (expected: about 8.3 kpkt/s of data plus ICMP), against a 30 kpkt/s
  threshold. It was 43–79 pkt/s during start-up.
- No persistent forwarding anomaly: after all events, the tree equals the start-up tree, and the
  36 probe pairs are reachable 0.9 s after the last event.

**Clean-up.** `net.stop()` took 2.4 s. Afterwards there were no `sN` bridges, no `sN-ethM` or
`hN-ethM` interfaces and no Mininet shells, in all sessions, smoke tests and trials (`mn -c` was
never needed). The other WSL interfaces and settings were untouched.

## 5. Measured reconvergence behaviour

Four targeted cases, each applied and then restored on the running network, in all three
sessions (24 events). The mechanisms are the runner's own `Injector` mechanisms:
- `LINK_FAILURE` = `configLinkStatus down` on both ends;
- `SWITCH_BLACKHOLE` = `fail_mode secure` plus `del-flows`.

**Measurement method.** For each event, three independent measurements ran at the same time:
- `ovs-appctl rstp/show` polled every 0.1 s (each poll takes about 10 ms);
- a continuous `ping -D -O -i 0.01` per pair. An outage is the gap between the last reply before
  the loss and the first reply after it;
- a fresh single-packet ping per pair every 0.25 s (the reachability timeline). This makes it
  immune to iputils' error back-off, which made the continuous ping useless during black holes.

Each event measured 3–4 pairs: up to 3 whose pre-event path used the target, plus one control
pair that did not. MAC-table snapshots were taken at +0.3, +1 and +2 s.

| Case (target) | First tree change | Tree stable again | Traffic effect on pairs through the target (3 sessions × 3 pairs) | Control pair |
|---|---|---|---|---|
| Active uplink **L9 down** (SW-RETAIL-A → DSW-1) | +0.01–0.11 s: L9 down, L10 Alternate → Root | same poll | 1–3 lost pings, outage 32–67 ms; timeline never saw the pair down | 0 lost |
| **L9 restored** | +0.005–0.10 s | +0.005–1.9 s | 7 of 9 pair-events: 1 lost ping (22–26 ms). CAMERA-01↔PC-SHOP-02: 0.44 s (session 1), 1.58 s (session 2), 26 ms (session 3) | 0 lost |
| Blocked link **L10 down** | +0.04–0.10 s (L10 → down) | same poll | **0 lost** in all sessions | 0 lost |
| **L10 restored** | +0.09–0.12 s | +21.6–22.1 s (DSW-3 port waits for the forward-delay timer) | **0 lost** | 0 lost |
| Distribution link **L1 down** (DSW-1–DSW-2) | +0.09–0.11 s: DSW-2 re-roots through L2 and DSW-3; blocked set becomes L5, L10, L14, L20, L24, L30, L35, L39 | +18.9–19.8 s (timer-path ports) | 2–3 lost pings, outage 41–64 ms; timeline never down | 0 lost |
| **L1 restored** | +0.02–0.09 s | +17.3 s | 0–2 lost pings (29–46 ms) | 0 lost |
| **DSW-2 black hole** (transit switch on the flow path) | **none** | — (the tree never changes) | **total outage for the whole observation** (51/51 timeline probes failed from +0.25 s, all three sessions) | 0 lost |
| **Black hole removed** | none | — | reachable again +0.75–0.77 s after restore (fresh probes) | 0 lost |

**Findings.**
1. **Detected failures on an active link reroute in under 0.11 s**: carrier loss, then an
   Alternate port becomes Root. Traffic loses at most about 70 ms. The FAILED-phase windows start
   1 s after injection (`settle_s`), so for `LINK_FAILURE` on an active link with a standby,
   the expectation "no pair disrupted" holds without any grace window. The runner smoke test
   confirmed this: 0 unreachable pairs in 3 FAILED windows, and the 5 Mb/s flow lost 5
   datagrams. Unlike SMALL, where every link failure disconnects pairs, a LARGE link failure is
   usually a short loss burst.
2. **"Tree stable" and "traffic restored" differ by up to 20 s.** After some events (L10 restore,
   L1 down/up), a few designated ports facing a newly Alternate port wait for the 15 s
   forward-delay timer. Traffic is unaffected, since they lead only to discarding ports, but
   the RSTP state is still transitional. The runner therefore waits, with a 60 s bound, for the
   start-up tree to return before the RECOVERED windows (`recovery.rstp`, audited).
3. **Restoring a link can cost more than failing it.** When L9 comes back, SW-RETAIL-A moves its
   root port from L10 back to L9. This triggers a topology change and a MAC-table flush. Usually
   it costs one ping. In 2 of 3 sessions, one pair (CAMERA-01↔PC-SHOP-02) lost 0.44 s or 1.58 s.
   In the 1.58 s case, the rstp/show trace shows L9 still transitional for 1.8 s before the
   handover, and the MAC snapshots show SW-RETAIL-A still forwarding through L10 until then.
   This is consistent with a proposal that went unanswered until the next hello (2 s);
   interpretation, not verified further. Restoration can therefore create a short transient
   disruption that the RECOVERED phase must not include. The tree wait above covers it.
4. **A data-plane black hole is invisible to RSTP.** A black-holed DSW-2 keeps exchanging BPDUs:
   rstp/show in the middle of the event equals the healthy tree, and OVSDB shows
   `fail_mode=secure` with 0 flows. Every pair through DSW-2 is down for the whole fault, with
   no rerouting, even though a path through DSW-3 exists. The Phase 1 hypothesis
   (`reachability_links`: black hole stays on the pre-failure tree) is now **measured**: pairs
   whose tree path crosses the switch are disrupted.
5. **Blocked or standby link failures have no traffic effect.** A model must not expect symptoms
   from them. They are visible only in the interface counters (carrier, admin state).

**Not measured in Phase 2** (section 9): `NODE_FAILURE` of a distribution switch, `LINK_LOSS`
at high loss rates (netem also drops BPDUs; 3 consecutive lost hellos age out a port), delay and
bandwidth faults on inter-switch links, and repetitions beyond 3 per case.

## 6. Telemetry scalability findings

**Real cost, not the Phase 1 estimate.** Phase 1 estimated about 344 commands per window. The
real count is lower:
- the legacy sampler runs 197 commands per sample: one `ip -j -s link` per namespace (25)
  plus two `tc` per interface (172);
- it runs twice per window, so 394 per window.

What was measured is the elapsed time, in `telemetry.json` and `iperf.json`. The tc commands are
run through each node's shell; sampling takes well under a second, not seconds.

| Collector (one sample, all 86 interfaces) | Idle network | Under an 80 Mb/s flow |
|---|---|---|
| legacy (`node.cmd`, SMALL v2) | 0.40–0.75 s | 0.48–0.82 s |
| batched, 1 worker | 0.45–0.86 s | — |
| batched, 4 workers | 0.27–0.48 s | — |
| **batched, 8 workers (default)** | **0.28–0.41 s** | **0.30–0.49 s** |
| batched, 16 workers | 0.29–0.57 s | — |
| 36 concurrent probes (3 × 0.2 s, 2 s wait) | 0.44–0.49 s | 0.45–0.47 s |

**Batched collector** (`collector.py`, `Lab.collect`).
- It runs *the same commands* (`ip -j -s link show`, `tc -s qdisc show dev X`,
  `tc class show dev X`) and parses them with *the same parsers* as the legacy one. Only the
  transport changes: one bash per namespace group, entered with `nsenter -t <pid> -n`, with up
  to 8 groups in parallel.
- Every group records `$EPOCHREALTIME` immediately before its `ip` call and before each
  interface's tc calls, so every row carries its own measured sample time. The spread between
  groups is recorded per sample (`link_sample_spread_s`).
- Measured back to back against the legacy collector: the same interfaces, identical
  configuration fields (rate, delay, loss, limit) and states (admin, carrier, operstate), and no
  counter decrease, in all three sessions.
- Missing output, a missing marker or a missing interface raises an error; nothing is guessed.

**Window timing and overruns.**
- Each window now records its measured breakdown:
  - collection before;
  - probes;
  - collection after;
  - counter interval;
  - lateness of the "after" sample.
- A window is flagged `overrun` when the "after" sample starts later than
  `t0 + window_s + 5 %`, because sampling and probes took longer than the window. It is never
  absorbed silently. The audit check `no_sampling_overrun` fails such an experiment, and the
  check applies only to incidents that carry timing.
- Collection time is reported separately from probe time, so measurement overhead can be
  separated from network effects.

Measured on LARGE with 4 s windows (9 windows) and 5 s windows (9 windows):

| | 4 s window | 5 s window |
|---|---|---|
| before + probes | 0.71–0.85 s | 0.71–0.97 s |
| after sample | 0.28–0.43 s | 0.27–0.50 s |
| total window | 4.28–4.43 s | 5.27–5.50 s |
| overruns | 0 / 9 | 0 / 9 |

The runner smoke tests (18 LARGE windows, 4 s) had no overrun either. Their total window length
was 4.27–4.83 s; the counter interval is the nominal 4 s plus about 0.3–0.8 s of "after" sampling.

**Assessment.**
- **A 4 s window is feasible for LARGE**, with about 2.9–3.2 s of slack before an overrun. The
  SMALL value was re-checked, not carried over.
- Batching halves collection time and makes it less sensitive to load. Batched is the default for
  every non-SMALL-v2 protocol (`--telemetry auto`). SMALL v2 keeps the legacy collector, so its
  measurements are unchanged.
- Remaining sensitivity: WSL host load. Session 2's legacy sampler took 0.65–0.75 s against
  0.40–0.45 s in session 1. That is why overruns are detected rather than assumed impossible.

## 7. Verified traffic generation results

**Flow.** PC-SHOP-01 (retail, SW-RETAIL-A) → SRV-WEB (services, SW-SERVICES), UDP with 1200-byte
payloads. It uses the runner's own `FlowSegment` with receiver-side (`iperf3 -s -J`) measurement,
as in SMALL Stage A. Each run lasted 8 s and was bounded.

| Offered | Receiver goodput (3 sessions) | Receiver loss | Measured path (links with >50 % of the flow's bytes) | Equals observed tree path |
|---:|---|---|---|---|
| 5 Mb/s | 4.967–4.970 Mb/s | 0 % | L11, L9, L1, L39, L42 | yes (3/3) |
| 40 Mb/s | 39.73–39.75 Mb/s | 0 % | same | yes (3/3) |
| 80 Mb/s | 79.49–79.50 Mb/s | 0 % | same | yes (3/3) |

**Details.**
- The goodput is about 0.6 % below the offered rate. That is the iperf3 interval accounting
  already characterised in SMALL Stage A, not loss.
- In two earlier trial sessions, the 80 Mb/s run lost 14 and 55 datagrams (0.02 % and 0.08 %).
  The 100 Mb/s access links run at 83 % of capacity including headers. 80 Mb/s should be treated
  as the upper end, where small queue drops can occur.
- The flow's path was measured from per-interface transmit byte counters during the flow. It
  crosses the root, DSW-1, and DSW-2 (through L1). It does **not** use L40 or L10, which are
  blocked.
- No reconvergence happened during these runs: the tree was stable, the guard stayed quiet, and
  the loss was 0. Their loss figures are therefore not affected by any reconvergence.
- In the L9-failure smoke test, the 5 Mb/s flow lost 5 datagrams at the switchover. That is
  consistent with the roughly 50 ms ping outage and is reconvergence loss, not congestion.

## 8. Automated tests and audit outcomes

**Test suite.**
- 120 tests: the 91 from Phase 1, plus 29 new ones in `tests/test_phase2_forwarding.py`; one
  Phase 1 test was renamed and updated.
- Windows `cenv`: 115 OK, 5 skipped (need Mininet). WSL `python3`: **120 OK**, 0 skipped.

| Area | Tests (new) |
|---|---|
| Safe forwarding configuration | deterministic priorities and system IDs, priority validation, port settings (62 switch ports, 24 admin-edge, no auto-edge, 802.1D costs); `rstp` policy, `stp`/`static_tree` still refused, plain bridges on loops refused; LARGE RSTP plan ready only with a declared tree where the expectation needs it |
| Loop-protection requirements (WSL) | RSTP options are inside the bridge-creating transaction (`bridgeOpts`/`intfOpts`), an unknown bridge is refused, `build_network` refuses unvalidated modes, emergency stop |
| Forwarding-state parsing | real LARGE `rstp/show` fixtures: converged tree, L9 down, DSW-2 black hole; Learning, missing bridge and dual-root states are not stable; format drift raises |
| Topology / interface inventory | 62 switch ports from `interface_inventory`; MAC-table path walk with OVSDB OpenFlow-port mapping equals the tree path |
| Deterministic probe selection | unchanged Phase 1 tests, plus the probe paths measured live (section 4) |
| Telemetry duration and overruns | batched script uses the legacy commands; parsing equals the legacy fields; incomplete output raises; deterministic worker split; `window_timing` overrun and tolerance; fast-ping parser with sender-stall detection |
| Fault and recovery metadata, audit | `no_sampling_overrun` only with timing; `rstp_startup_tree_matches_declared`, `rstp_tree_restored_before_recovered_phase`, `storm_guard_never_tripped` pass and fail correctly |
| Runner and campaign options | `--bridge-priorities`, `--telemetry auto` (SMALL → legacy, LARGE → batched), campaign passes the RSTP options, SMALL campaign commands carry no new flags |
| Clean-up | `cleanup_report` evidence in every live session (section 4); emergency stop path |

**SMALL backward compatibility**, re-verified after all Phase 2 changes:
- 168/168 archived v2 experiments re-audit with the new auditor (`da2e52dcb128`) with results
  identical to the Phase 1 baseline, apart from the auditor hash. The new checks apply only to
  incidents that carry timing or RSTP data.
- The dataset rebuild (165 experiments, 1,431 windows, quality PASS) is byte-identical to the
  committed `data/processed/small_dataset_v2/` (all files except `build_manifest.json`).
- The 6 SMALL campaign configurations produce identical runner commands (162) against both
  `12bd117` and `668d617`.
- SMALL still uses plain `OVSBridge`, the legacy sampler and protocol `small_scenario_v2`. Its
  forwarding descriptor is unchanged.

**Live runner smoke tests.** These are the refactored runner's first live runs; the gap was noted
in Phase 1. They were written outside the evidence tree and are kept in
`data/validation/large_phase2_runner_smoke/`.

| Run | Topology, fault, load | Collector | Audit |
|---|---|---|---|
| `scn_20261128T202011Z_abf8d5` | SMALL, LINK_FAILURE L5, 5 Mb/s | legacy | **PASS** 47/47 |
| `scn_20261128T202136Z_3570bf` | LARGE (RSTP), NONE, 5 Mb/s | batched | **PASS** 50/50 |
| `scn_20261128T202320Z_456cc5` | LARGE (RSTP), LINK_FAILURE L9, 5 Mb/s | batched | **PASS** 50/50 |

What the LARGE incidents record:
- start-up tree check (matches);
- tree after injection: L9 down, L10 forwarding;
- tree restored before the RECOVERED phase;
- storm guard peak of 705–994 pkt/s, never tripped;
- per-window timing with no overrun.

## 9. Limitations and unresolved issues

1. **Start-up takes about 23 s** because of forward-delay timers on ports facing blocked links,
   plus one host edge port per start-up (a different one each time) that waits for the timer
   despite admin-edge, which looks like a race in OVS. Start-up is bounded and verified, but
   each experiment pays about 23 s, roughly 1.2 h over 200 experiments. Possible mitigation,
   **not applied** because it changes RSTP behaviour and would need its own validation: lower
   `rstp-forward-delay` (minimum 4 s).
2. **The restoration transient is pair- and run-dependent** (0.03–1.6 s, section 5). The cause is
   only partly established; it is consistent with a delayed agreement. Labels for RECOVERED
   windows are protected by the tree wait. Phase 3 must not interpret restoration losses as a
   fault signature.
3. **Fault families not yet characterised on LARGE**:
   - `NODE_FAILURE` of DSW-2 (multi-port failure, root-port changes on 3 access switches);
   - `LINK_LOSS` on inter-switch links. netem drops BPDUs too, so at high loss rates RSTP may
     age out a port (3 missed hellos, 6 s) and flap the tree. The Phase 1 dry-run 5 % is very
     unlikely to; this was not measured;
   - `LINK_DELAY` / `LINK_BANDWIDTH` on the tree (expected to be pure data-plane effects).

   These are exactly what the Phase 3 pilot should measure first.
4. **The black hole is detectable only through traffic.** RSTP never sees it, so its
   expectations stay on the pre-fault tree. This matches the model, but a black-holed **root**
   (DSW-1) would cut most pairs. Pick targets deliberately.
5. **Probe coverage.** L3 is on no probe path and carries no host traffic with this tree. A fault
   on L3 is visible only through interface counters and RSTP, not in ICMP. This is by topology,
   not by tooling.
6. **Small samples.** 3 repetitions per event: the ranges above are observed ranges, not
   distributions.
7. **Measurement tools.**
   - The 0.1 s RSTP poll limits the resolution of "first tree change" to about 0.1 s.
   - The 10 ms ping resolves outages to about 10–20 ms.
   - The continuous ping is unreliable during long outages (iputils back-off). The 0.25 s
     reachability timeline is the reference there.
8. **Host load.** The collector timing is sensitive to WSL host load (a factor of 1.6 between
   sessions). Overruns are detected and audited, not prevented.
9. **WSL lifecycle.** The WSL VM shut down once between two commands, clearing `/tmp`. No network
   was running at the time. Raw outputs are kept on the Windows file system.

## 10. Readiness decision for Phase 3

**Ready for controlled fault-campaign pilots on LARGE**, with these conditions:

| Definition of done | Status |
|---|---|
| LARGE runs safely under Mininet | ✔ RSTP in the creating transaction, storm guard, bounded start-up, waits and session; clean-up verified; no storm in 10 start-ups |
| Actual forwarding behaviour understood | ✔ measured root, blocked ports and paths, deterministic; equals the declared tree; enforced at every run |
| Connectivity checked | ✔ 276/276 pairs, 72/72 MAC-table paths, RTT consistent with hop counts |
| Recovery checked | ✔ active and blocked link failures and restores, core link, black hole; measured outage and stabilisation times |
| Telemetry feasible | ✔ batched collector 0.3–0.5 s per sample; 4 s window with no overrun; overruns audited |
| Traffic verified | ✔ 5/40/80 Mb/s receiver-verified on the measured path |
| Runner integrated | ✔ 2 LARGE runs (and 1 SMALL) pass the audit end to end |

**Recommended Phase 3 pilot conditions.**
- Use `configs/large_phase2_smoke.json`'s forwarding block (RSTP, DSW-1 4096 / DSW-2 8192,
  declared tree as above), `access_coverage` probing and 4 s windows.
- Keep `transient_grace_windows = 0` for link failures with a standby. Characterise first:
  `NODE_FAILURE` DSW-2, `LINK_LOSS` at increasing rates on an inter-switch link, and `LINK_FAILURE`
  without a standby (an access link).
- Budget about 2.5 min per experiment (about 23 s of start-up plus up to 20 s of tree
  restoration).

Not done, as instructed: no fault campaign, no dataset, no GNN work, nothing pushed.

