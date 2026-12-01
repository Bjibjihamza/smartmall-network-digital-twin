# VMware M3 functional qualification

**V1 PASS and V2 PASS. GO for V3, followed by V4–V7 in order if each gate passes.** The existing thresholds were used on `smartmallVX` at toolchain checkpoint `dd14b50`. V3–V7 and LARGE collection were outside this run.

## V1 read-only environment gate

The privileged read-only checker returned **READY (equivalence validation required: V4–V6 mandatory)** with **35/35 blocking checks passed**. The guest was VMware, outside WSL, with Python 3.14.4 and Mininet 2.3.0 imports, active OVS services, the required commands and kernel modules, and one active time discipline, `chrony.service`. Its clocksource was `tsc`. Resource readings were **4 CPUs**, **11,861 MB available memory**, **15 GB free** in the checker's integer display, **0.00% CPU steal** and **3.2% CPU busy** over five seconds. Scheduling jitter was **0.111 ms median**, **0.346 ms p99**, and **3.28 ms maximum**. The unprivileged diagnostic had one blocker, privilege. Root execution satisfied that criterion without a sudo policy change.

Reference deviations are Ubuntu 26.04.1, Python 3.14.4, OVS 3.7.1, iproute2 6.19, iputils 20250605, and checksum-pinned standalone iperf3 3.22.1 at `/usr/local/bin/iperf3`. The checker reads iperf3's package version from dpkg, so its package field is empty for the standalone executable. [V1 output](env_readonly.json) · [Migration plan](../../../../../docs/LINUX_EXPERIMENT_ENVIRONMENT_MIGRATION.md)

## V2 live gate

The functional checker returned **47/47 blocking checks passed**, including all nine `parser:*` checks. The documented HTB receiver-goodput requirement was measured separately because this checker reads the configured HTB rate and removes HTB before its 5 Mb/s probe.

| Criterion | Observed | Verdict |
|---|---|---|
| Network namespaces and veth | Two namespaces connected by veth. Baseline ICMP 5/5 replies with 0.039 ms mean RTT. | PASS |
| Mininet under privileged system Python | Project SMALL smoke, four hosts, three OVS switches and six links. **12/12** directed host probes received, **0%** loss. | PASS |
| NetEm RTT increase, +18–23 ms | **+20.066 ms**, from a 0.039 ms baseline. The qdisc parser read 20.0 ms. | PASS |
| HTB at 20 Mb/s configured offered load, receiver range 8.5–10.5 Mb/s | With `-b 20M` and a 10 Mb/s class, the receiver measured **9.6322 Mb/s** over **4.07632 s**. Sender JSON measured **9.8135 Mb/s** under shaping. The class reported **4,088 overlimits** and zero drops. | PASS |
| iperf3 open veth pacing and JSON | At 5 Mb/s configured, sender **5.0004 Mb/s**, receiver **5.0013 Mb/s**, zero lost packets, **8/8** timestamped receiver intervals. | PASS |
| HTB flow JSON and intervals | **9/9** timestamped receiver intervals, zero rejected intervals. Receiver fallback used interval bytes when the final summary reported zero bytes with nonzero packets. | PASS |
| Collector and down-link parser | Collector parsed live interface counters and 10.0 Mb/s HTB configuration. Down-link ping parsed as `route_unreachable`. | PASS |
| OVS datapath and RSTP parser | A live RSTP bridge reported root state. Its test port parsed as Designated/Discarding during the startup sample. SMALL traffic passed through OVS; LARGE convergence remains a V4 check. | PASS |
| Cleanup | Checker reported zero named namespaces, bridges and links left. Independent pre/post snapshots matched, with only `ens33` and `lo`, no OVS bridges, and no Mininet or iperf3 processes. | PASS |
| Clock synchronization | `NTPSynchronized=yes` before and after. Chrony tracking reports about 0.55 ms slow in phase preflight and **0.505 ms slow** in the saved postcheck. The operator wrapper's in-band clock files retained the synchronization flags only because of a redirection issue. | PASS |

[V2 output](env_functional.json) · [SMALL smoke log](mininet.txt) · [HTB parsed measurements](htb-result.json) · [HTB sender JSON](htb-client.json) · [HTB receiver JSON](htb-server.json) · [Clock postcheck](clock-postcheck.txt)

## Commands

The operator ran a single console block using interactive sudo. From the repository root it ran:

```bash
/usr/bin/python3 -B scripts/check_environment.py --functional --print-only
sudo /usr/bin/python3 -B scripts/check_environment.py --python /usr/bin/python3 --out "$out/env_readonly.json"
sudo /usr/bin/python3 -B scripts/check_environment.py --python /usr/bin/python3 --functional --out "$out/env_functional.json"
sudo /usr/bin/python3 -B scripts/run_small_mininet.py
```

For the supplemental measurement it created `smqA` and `smqB`, with veth endpoints `smqa` and `smqb` and IPv4 addresses `10.254.0.1/30` and `10.254.0.2/30`. It brought up both veth and loopback devices, ran these commands as root, and deleted both namespaces in cleanup. The server was started first, with the client 0.5 seconds later.

```bash
ip netns exec smqA tc qdisc add dev smqa root handle 1: htb default 10
ip netns exec smqA tc class add dev smqa parent 1: classid 1:10 htb rate 10mbit
ip netns exec smqB iperf3 -s -1 -J -i 0.5 -p 5299
ip netns exec smqA iperf3 -c 10.254.0.2 -u -b 20M -l 1200 -t 4 -i 0.5 -p 5299 -J --connect-timeout 2000
ip netns exec smqA tc -s class show dev smqa
```

Cleanup used before/after comparisons of `ip netns list`, link names from `ip -j link show`, `ovs-vsctl list-br`, and Mininet and iperf3 process listings. Clock checks used `timedatectl show -p NTPSynchronized` and `chronyc tracking`.

## Remaining compatibility work

Mininet printed HTB quantum warnings at the 100 and 1,000 Mb/s link settings. Connectivity and cleanup passed. V4–V6 still need to establish forwarding, timing, and load equivalence with the WSL2 reference. The temporary smoke and isolated probes used no historical inputs or campaign outputs. No package, Chrony configuration, project code or acceptance threshold changed.
