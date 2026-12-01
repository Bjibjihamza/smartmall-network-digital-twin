#!/usr/bin/env python3
"""SmartMall — one scenario experiment on any supported topology.

HEALTHY -> FAILED (fault/impairment active) -> RECOVERED, fixed-duration windows,
optional background UDP flow that genuinely spans the injection.

The historical file name is kept; the engine is topology-independent since LARGE Phase 1.
--topology selects the JSON (default topologies/small.json). With the SMALL defaults (all
host pairs, loop-free 'tree' forwarding, flow PC-SHOP -> SRV-LOCAL) the run is protocol
small_scenario_v2, exactly as validated; any other topology/probe/forwarding choice is
recorded as scenario_v3. Topologies with Layer-2 cycles are prepared by --dry-run only:
instantiating them is refused until loop prevention is validated (LARGE Phase 2).

Ubuntu / WSL2, project root:
    sudo /usr/bin/python3 scripts/run_small_scenario.py --fault-type LINK_FAILURE --target L2 --load-mbps 5 --dry-run
    sudo /usr/bin/python3 scripts/run_small_scenario.py --fault-type LINK_FAILURE --target L2 --load-mbps 5
    sudo /usr/bin/python3 scripts/run_small_scenario.py --fault-type LINK_DELAY --target L5 --added-delay-ms 20
    sudo /usr/bin/python3 scripts/run_small_scenario.py --fault-type LINK_BANDWIDTH --target L5 --bw-mbps 10 --queue-pkts 100 --load-mbps 40
    sudo /usr/bin/python3 scripts/run_small_scenario.py --fault-type NODE_FAILURE --target SW-COM
    sudo /usr/bin/python3 scripts/run_small_scenario.py --fault-type SWITCH_BLACKHOLE --target DSW-1
    python3 scripts/run_small_scenario.py --topology topologies/large.json --forwarding stp \
        --blocked-links L2,L5,L10,L15,L20,L25,L30,L35,L40 --probe-policy access_coverage \
        --flow-source PC-SHOP-01 --flow-target SRV-WEB --fault-type LINK_FAILURE --target L9 --dry-run

Output: data/raw/<topology_id>/<experiment_id>/ (new folder; never overwrites)
  icmp_probes.csv        concurrent ICMP probes per window          (telemetry, no labels)
  port_samples.csv       cumulative interface counters/states       (telemetry, no labels)
  port_window_deltas.csv per-window counter deltas (derived from port_samples.csv)
  tc_samples.csv         qdisc counters + configured tc params      (configured params = leakage!)
  receiver_intervals.csv iperf3 server per-interval receiver data   (telemetry)
  traffic/               raw iperf3 client/server JSON per flow segment
  incident.json          GROUND TRUTH: scenario, phases, timings, expectations, status
"""

import argparse
import csv
import hashlib
import json
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from smartmall import clockcheck as CK  # noqa: E402
from smartmall import collector as C  # noqa: E402
from smartmall import experiment as X  # noqa: E402
from smartmall import forwarding as F  # noqa: E402
from smartmall import scenarios as S  # noqa: E402
from smartmall import telemetry as T  # noqa: E402
from smartmall import topology as topo  # noqa: E402
from smartmall.iperf_receiver import receiver_interval_rows, receiver_udp_stats, sender_udp_stats  # noqa: E402

PAYLOAD = 1200
ICMP_FIELDS = ["experiment_id", "window_id", "source_node_id", "target_node_id",
               "probe_start_utc", "probe_end_utc", "packets_sent", "packets_received",
               "loss_pct", "rtt_min_ms", "rtt_avg_ms", "rtt_max_ms", "rtt_mdev_ms",
               "icmp_errors", "reachable", "probe_status"]
PORT_FIELDS = ["experiment_id", "window_id", "sample_position", "sample_time_utc",
               "sample_unix", "link_id", "node_id", "peer_node_id", "interface_name",
               "admin_up", "carrier", "operstate"] + list(T.COUNTERS)
DELTA_FIELDS = ["experiment_id", "window_id", "link_id", "node_id", "peer_node_id",
                "interface_name", "duration_s", "admin_up_before", "admin_up_after",
                "carrier_before", "carrier_after", "operstate_after"] + \
               [c + "_delta" for c in T.COUNTERS] + ["counter_reset", "rx_mbps", "tx_mbps"]
TC_FIELDS = ["experiment_id", "window_id", "sample_position", "sample_unix", "link_id",
             "node_id", "interface_name", "cfg_rate_mbps", "cfg_delay_ms", "cfg_loss_pct",
             "cfg_limit_pkts", "htb_sent_pkts", "htb_dropped", "htb_overlimits",
             "netem_sent_pkts", "netem_dropped", "netem_backlog_pkts"]
RX_FIELDS = ["experiment_id", "segment_id", "interval_index", "rel_start_s", "rel_end_s",
             "abs_start_unix", "abs_end_unix", "seconds", "bytes", "packets",
             "lost_packets", "jitter_ms", "omitted"]


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).isoformat(timespec="milliseconds")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_hashes(spec_path):
    files = [Path(spec_path), Path(__file__)]
    files += sorted((ROOT / "src" / "smartmall").glob("*.py"))
    return {X.relative(p): sha256(p) for p in files}


# --------------------------------------------------------------------------- Mininet layer
class Lab:
    """Mininet instance of a topology with interface map, sampling and fault primitives."""

    def __init__(self, spec, fwd, telemetry="legacy", workers=8):
        from smartmall.emulation import build_network, map_interfaces
        if telemetry not in ("legacy", "batched"):
            raise ValueError(f"unknown telemetry collector {telemetry!r}")
        self.spec = spec
        self.fwd = fwd
        self.telemetry = telemetry
        self.workers = workers
        self.links = topo.links_by_id(spec)
        self.topo, self.net = build_network(spec, fwd)     # loop-safety check first
        self.names = self.topo.component_to_mininet
        self.switch_names = {self.names[s] for s in topo.switches(spec)}
        self._map_interfaces = map_interfaces
        self.port_map = []
        self.intf_obj = {}
        self.groups = []
        self.bringup = None
        self.guard = None
        self.last_collect = None

    def start(self):
        """Start safely (smartmall.emulation.start_network), then check interfaces and tree."""
        from smartmall.emulation import start_network
        self.bringup, self.guard = start_network(self.net, self.spec, self.fwd, self.names)
        self.port_map = self._map_interfaces(self.net, self.spec, self.names)
        if len(self.port_map) != 2 * len(self.spec["links"]):
            raise RuntimeError("Interface map incomplete")
        if self.port_map != topo.interface_inventory(self.spec):
            raise RuntimeError("Mininet interfaces differ from the topology-derived inventory")
        for link in self.net.links:
            for intf in (link.intf1, link.intf2):
                self.intf_obj[intf.name] = intf
        self.groups = self._groups()
        if self.fwd["mode"] == "rstp":
            observed = self.bringup["convergence"]["observed"]
            check = {"declared_blocked_links": self.fwd["blocked_links"],
                     "observed_blocked_links": observed["blocked_links"],
                     "observed_root": observed["root_bridges"],
                     "expected_root": self.fwd["expected_root"]}
            check["matches"] = (check["declared_blocked_links"] == check["observed_blocked_links"]
                                and check["observed_root"] == [check["expected_root"]])
            self.bringup["tree_check"] = check
            if self.fwd["runtime_tree_check"] and not check["matches"]:
                raise RuntimeError(f"Observed RSTP tree differs from the declared tree: {check}; "
                                   "expectations derived from the declared tree would be wrong")

    def stop(self):
        from smartmall.emulation import stop_network

        if self.guard is not None:
            self.guard.stop()
        bridges = sorted(self.switch_names) if self.fwd["mode"] == "rstp" else ()
        stop_network(self.net, bridges)

    def check_guard(self):
        if self.guard is not None and self.guard.tripped:
            raise RuntimeError(f"storm guard tripped (bridges deleted): {self.guard.tripped}")

    def start_timeline(self, period_s=0.25):
        from smartmall.emulation import RstpTimeline
        self.timeline = RstpTimeline(self.spec, self.names, period_s=period_s)
        self.timeline.start()

    def stop_timeline(self):
        tl = getattr(self, "timeline", None)
        if tl is None:
            return None
        tl.stop()
        self.timeline = None
        return tl.report()

    def target_switch_ports(self, scenario):
        """Switch-side interfaces of the fault target (BPDU evidence)."""
        target = scenario.get("target")
        if not target:
            return []
        if target in self.links:
            return [p["interface_name"] for p in self.port_map
                    if p["link_id"] == target and p["node_name"] in self.switch_names]
        return [p["interface_name"] for p in self.port_map
                if target in (p["node_id"], p["peer_node_id"]) and p["node_name"] in self.switch_names]

    def bpdu(self, ports):
        from smartmall.emulation import bpdu_stats
        return bpdu_stats(set(ports))

    def rstp_state(self, ref_unix):
        """Measured RSTP tree now (evidence for fault-phase ground truth)."""
        from smartmall import l2safety as L2
        from smartmall.emulation import rstp_snapshot
        t, _raw, parsed = rstp_snapshot()
        obs = L2.observe_tree(self.spec, parsed, self.names)
        return {"t_rel_inject_s": round(t - ref_unix, 3), "stable": obs["stable"],
                "root": obs["root_bridges"], "active_links": obs["active_links"],
                "blocked_links": obs["blocked_links"], "down_links": obs["down_links"],
                "transitional_links": obs["transitional_links"]}

    def wait_tree_restored(self, timeout_s=60.0):
        """Bounded wait for a stable tree, compared with the start-up tree."""
        from smartmall import l2safety as L2
        from smartmall.emulation import wait_rstp_stable
        conv = wait_rstp_stable(self.spec, self.names, timeout_s=timeout_s, hold_s=2.0, guard=self.guard)
        start = self.bringup["convergence"]["observed"]
        obs = conv["observed"]
        return {"converged": conv["converged"], "converged_after_s": conv["converged_after_s"],
                "transitions": len(conv["transitions"]),
                "restored_to_startup_tree": conv["converged"] and L2.tree_signature(obs) == L2.tree_signature(start)}

    def node(self, component_id):
        return self.net.get(self.names[component_id])

    # ---------------- sampling
    def _groups(self):
        """Namespace groups for the batched collector: root (all switch ports), then each host."""
        groups = [("root", None, [p["interface_name"] for p in self.port_map
                                  if p["node_name"] in self.switch_names])]
        hosts = {}
        for p in self.port_map:
            if p["node_name"] not in self.switch_names:
                hosts.setdefault(p["node_name"], []).append(p["interface_name"])
        for name, ifs in hosts.items():
            groups.append((name, self.net.get(name).pid, ifs))
        return groups

    def collect(self):
        """Batched sample of every interface -> the same port and tc fields as legacy."""
        from concurrent.futures import ThreadPoolExecutor

        def run_group(group):
            key, pid, ifs = group
            out = subprocess.run(C.group_command(pid, C.group_script(key, ifs, tc_batch=True)),
                                 capture_output=True, text=True, timeout=30)
            if out.returncode != 0:
                raise RuntimeError(f"collector group {key} failed rc={out.returncode}: {out.stderr.strip()[:300]}")
            return key, C.parse_group_output(out.stdout, ifs, tc_batch=True)

        t_start = time.time()
        with ThreadPoolExecutor(max_workers=max(1, self.workers)) as pool:
            results = list(pool.map(run_group, self.groups))
        ports, tcs, timing = {}, {}, {}
        for key, (p, t, tm) in results:
            ports.update(p)
            tcs.update(t)
            timing[key] = tm
        t_end = time.time()
        stamps = [v["link_sample_unix"] for v in timing.values()]
        self.last_collect = {"collector": "batched", "workers": self.workers,
                             "start_unix": round(t_start, 4), "duration_s": round(t_end - t_start, 4),
                             "link_sample_spread_s": round(max(stamps) - min(stamps), 4)}
        return ports, tcs

    def sample(self):
        """(ports, tcs) with the configured collector; records collection timing."""
        if self.telemetry == "batched":
            return self.collect()
        t_start = time.time()
        ports = self.read_ports(_legacy=True)
        tcs = self.read_tc(_legacy=True)
        self.last_collect = {"collector": "legacy", "start_unix": round(t_start, 4),
                             "duration_s": round(time.time() - t_start, 4)}
        return ports, tcs

    def read_ports(self, _legacy=False):
        """Every link interface (2 per link); one `ip -j -s link` per namespace (switches share root ns)."""
        if self.telemetry == "batched" and not _legacy:
            return self.collect()[0]
        by_node = {}
        for port in self.port_map:
            by_node.setdefault(port["node_name"], []).append(port)
        rows = {}
        root_cache = None
        for node_name, ports in by_node.items():
            node = self.net.get(node_name)
            is_switch = node_name in self.switch_names
            if is_switch and root_cache is not None:
                data, stamp = root_cache
            else:
                stamp = time.time()
                data = {e["ifname"]: e for e in json.loads(node.cmd("ip -j -s link show"))}
                if is_switch:
                    root_cache = (data, stamp)
            for port in ports:
                entry = data.get(port["interface_name"])
                if entry is None:
                    raise RuntimeError(f"Interface {port['interface_name']} not found")
                stats = entry.get("stats64") or entry.get("stats")
                flags = entry.get("flags", [])
                rows[port["interface_name"]] = {
                    "sample_unix": stamp,
                    "admin_up": int("UP" in flags),
                    "carrier": int("NO-CARRIER" not in flags and "UP" in flags),
                    "operstate": entry.get("operstate", "UNKNOWN"),
                    "rx_bytes": stats["rx"]["bytes"], "rx_packets": stats["rx"]["packets"],
                    "rx_errors": stats["rx"]["errors"], "rx_dropped": stats["rx"]["dropped"],
                    "tx_bytes": stats["tx"]["bytes"], "tx_packets": stats["tx"]["packets"],
                    "tx_errors": stats["tx"]["errors"], "tx_dropped": stats["tx"]["dropped"],
                }
        return rows

    def read_tc(self, _legacy=False):
        if self.telemetry == "batched" and not _legacy:
            return self.collect()[1]
        out = {}
        for port in self.port_map:
            node = self.net.get(port["node_name"])
            name = port["interface_name"]
            q = T.parse_tc_qdisc(node.cmd(f"tc -s qdisc show dev {name}"))
            rate = T.parse_tc_class_rate_mbps(node.cmd(f"tc class show dev {name}"))
            htb = next((x for x in q if x["kind"] == "htb"), {})
            netem = next((x for x in q if x["kind"] == "netem"), {})
            out[name] = {
                "sample_unix": time.time(), "cfg_rate_mbps": rate,
                "cfg_delay_ms": netem.get("delay_ms"), "cfg_loss_pct": netem.get("loss_pct"),
                "cfg_limit_pkts": netem.get("limit"),
                "htb_sent_pkts": htb.get("sent_pkts"), "htb_dropped": htb.get("dropped"),
                "htb_overlimits": htb.get("overlimits"),
                "netem_sent_pkts": netem.get("sent_pkts"), "netem_dropped": netem.get("dropped"),
                "netem_backlog_pkts": netem.get("backlog_pkts"),
            }
        return out

    def tc_config_signature(self):
        tc = self.read_tc()
        return {k: (v["cfg_rate_mbps"], v["cfg_delay_ms"], v["cfg_loss_pct"], v["cfg_limit_pkts"])
                for k, v in tc.items()}

    def link_interfaces(self, link_id):
        return [p for p in self.port_map if p["link_id"] == link_id]

    def concurrent_probes(self, pairs, packets, interval, wait):
        procs = []
        for src, dst in pairs:
            h_src, h_dst = self.node(src), self.node(dst)
            start = time.time()
            proc = h_src.popen(["ping", "-n", "-c", str(packets), "-i", str(interval),
                                "-W", str(wait), h_dst.IP()],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            procs.append((src, dst, start, proc))
        results = []
        for src, dst, start, proc in procs:
            try:
                out, _ = proc.communicate(timeout=packets * interval + wait + 10)
            except subprocess.TimeoutExpired:
                proc.kill()
                out, _ = proc.communicate()
            end = time.time()
            parsed = T.parse_ping(out.decode(errors="replace"))
            results.append({"source_node_id": src, "target_node_id": dst,
                            "probe_start_utc": iso(start), "probe_end_utc": iso(end), **parsed})
        return results


# --------------------------------------------------------------------------- fault injectors
class Injector:
    """Applies and reverts one validated scenario; returns verification evidence."""

    def __init__(self, lab, scenario):
        self.lab = lab
        self.sc = scenario
        self.active = False
        self.evidence = {}

    def _link_ends(self):
        link = self.lab.links[self.sc["target"]]
        return self.lab.names[link["source"]], self.lab.names[link["target"]], link

    def _config_link(self, link, **kw):
        for port in self.lab.link_interfaces(link["id"]):
            self.lab.intf_obj[port["interface_name"]].config(**kw)

    def _baseline_kwargs(self, link):
        return {"bw": float(link["bandwidth_mbps"]), "delay": f"{float(link['delay_ms']):g}ms"}

    def inject(self):
        ft, target, p = self.sc["fault_type"], self.sc["target"], self.sc["params"]
        if ft == "NONE":
            pass
        elif ft == "LINK_FAILURE":
            a, b, _ = self._link_ends()
            self.lab.net.configLinkStatus(a, b, "down")
        elif ft in ("LINK_DELAY", "LINK_LOSS", "LINK_BANDWIDTH"):
            _, _, link = self._link_ends()
            kw = self._baseline_kwargs(link)
            if ft == "LINK_DELAY":
                kw["delay"] = f"{float(link['delay_ms']) + p['added_delay_ms']:g}ms"
            elif ft == "LINK_LOSS":
                kw["loss"] = p["loss_pct"]
            else:
                kw["bw"] = p["bw_mbps"]
                kw["max_queue_size"] = p["queue_pkts"]
            self._config_link(link, **kw)
        elif ft == "NODE_FAILURE":
            for port in self.lab.port_map:
                if port["node_id"] == target:
                    self.lab.intf_obj[port["interface_name"]].ifconfig("down")
        elif ft == "SWITCH_BLACKHOLE":
            br = self.lab.names[target]
            self.lab.net.get(br).cmd(f"ovs-vsctl set-fail-mode {br} secure")
            self.lab.net.get(br).cmd(f"ovs-ofctl del-flows {br}")
        self.active = ft != "NONE"
        self.applied_unix = time.time()          # mechanism applied (before verification)
        self.evidence["after_inject"] = self.verify_state()

    def restore(self):
        ft, target = self.sc["fault_type"], self.sc["target"]
        if ft == "LINK_FAILURE":
            a, b, _ = self._link_ends()
            self.lab.net.configLinkStatus(a, b, "up")
        elif ft in ("LINK_DELAY", "LINK_LOSS", "LINK_BANDWIDTH"):
            _, _, link = self._link_ends()
            self._config_link(link, **self._baseline_kwargs(link))
        elif ft == "NODE_FAILURE":
            for port in self.lab.port_map:
                if port["node_id"] == target:
                    self.lab.intf_obj[port["interface_name"]].ifconfig("up")
        elif ft == "SWITCH_BLACKHOLE":
            br = self.lab.names[target]
            self.lab.net.get(br).cmd(f"ovs-vsctl set-fail-mode {br} standalone")
        self.active = False
        self.reverted_unix = time.time()
        self.evidence["after_restore"] = self.verify_state()

    def verify_state(self):
        """Direct evidence that the mechanism is (not) in effect."""
        ft, target = self.sc["fault_type"], self.sc["target"]
        ev = {"time_utc": utc_now()}
        if ft in ("LINK_FAILURE", "LINK_DELAY", "LINK_LOSS", "LINK_BANDWIDTH"):
            names = [p["interface_name"] for p in self.lab.link_interfaces(target)]
        elif ft in ("NODE_FAILURE", "SWITCH_BLACKHOLE"):
            names = [p["interface_name"] for p in self.lab.port_map
                     if target in (p["node_id"], p["peer_node_id"])]
        else:
            names = []
        if names:
            ports = self.lab.read_ports()
            tc = self.lab.read_tc()
            ev["interfaces"] = {n: {"admin_up": ports[n]["admin_up"], "carrier": ports[n]["carrier"],
                                    "operstate": ports[n]["operstate"],
                                    "rate_mbps": tc[n]["cfg_rate_mbps"],
                                    "delay_ms": tc[n]["cfg_delay_ms"],
                                    "loss_pct": tc[n]["cfg_loss_pct"],
                                    "limit_pkts": tc[n]["cfg_limit_pkts"]} for n in names}
        if ft == "SWITCH_BLACKHOLE":
            br = self.lab.names[target]
            sw = self.lab.net.get(br)
            ev["fail_mode"] = sw.cmd(f"ovs-vsctl get-fail-mode {br}").strip()
            flows = [l for l in sw.cmd(f"ovs-ofctl dump-flows {br}").splitlines()
                     if "actions=" in l]
            ev["flow_count"] = len(flows)
        return ev


# --------------------------------------------------------------------------- traffic
class FlowSegment:
    def __init__(self, lab, seg_id, rate_mbps, duration_s, port, out_dir, source, target):
        self.lab, self.seg_id, self.rate, self.duration = lab, seg_id, rate_mbps, duration_s
        self.port, self.out_dir = port, out_dir
        self.source, self.target = source, target
        self.server = self.client = None
        self.meta = {"segment_id": seg_id, "offered_mbps": rate_mbps, "duration_s": duration_s,
                     "port": port}

    def start(self):
        snd, rcv = self.lab.node(self.source), self.lab.node(self.target)
        self.server = rcv.popen(["iperf3", "-s", "-1", "-J", "-i", "0.5", "-p", str(self.port)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        time.sleep(0.4)
        if self.server.poll() is not None:
            raise RuntimeError(f"iperf3 server for {self.seg_id} exited early")
        stat = f"/sys/class/net/{rcv.defaultIntf().name}/statistics/rx_packets"
        rx0 = int(rcv.cmd(f"cat {stat}").strip() or 0)
        self.meta["client_launch_unix"] = time.time()
        self.client = snd.popen(["iperf3", "-c", rcv.IP(), "-u", "-b", f"{self.rate}M",
                                 "-l", str(PAYLOAD), "-t", str(self.duration), "-i", "0.5",
                                 "-p", str(self.port), "-J", "--connect-timeout", "2000"],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        # Measure the alignment base: first burst of datagrams at the receiver NIC.
        # (iperf3 JSON only carries integer-second timestamps.)
        threshold = 15          # > TCP control-channel handshake packets
        deadline = time.time() + 3.0
        while time.time() < deadline:
            now_rx = int(rcv.cmd(f"cat {stat}").strip() or 0)
            if now_rx - rx0 >= threshold:
                self.meta["first_data_unix"] = time.time()
                break
        self.meta["alignment_probe"] = {"method": "receiver NIC rx_packets polling",
                                        "threshold_packets": threshold,
                                        "detected": "first_data_unix" in self.meta}

    def client_alive(self):
        return self.client is not None and self.client.poll() is None

    def finish(self):
        meta = self.meta
        try:
            cout, cerr = self.client.communicate(timeout=self.duration + 30)
        except subprocess.TimeoutExpired:
            self.client.kill()
            cout, cerr = self.client.communicate()
            meta["client_killed"] = True
        meta["client_exit_unix"] = meta.get("client_exit_unix") or time.time()
        meta["client_rc"] = self.client.returncode
        try:
            sout, serr = self.server.communicate(timeout=8)
        except subprocess.TimeoutExpired:
            self.server.kill()
            sout, serr = self.server.communicate()
            meta["server_killed"] = True
        meta["server_rc"] = self.server.returncode
        client_json, server_json = self._json(cout), self._json(sout)
        (self.out_dir / f"iperf3_client_{self.seg_id}.json").write_text(
            json.dumps(client_json if client_json is not None else
                       {"unparsed_stdout": cout.decode(errors="replace")[-4000:]}, indent=1) + "\n",
            encoding="utf-8")
        (self.out_dir / f"iperf3_server_{self.seg_id}.json").write_text(
            json.dumps(server_json if server_json is not None else
                       {"unparsed_stdout": sout.decode(errors="replace")[-4000:]}, indent=1) + "\n",
            encoding="utf-8")
        meta["client_stderr_tail"] = cerr.decode(errors="replace")[-300:]
        meta["client_error"] = (client_json or {}).get("error")
        meta["server_error"] = (server_json or {}).get("error")
        meta["sender"] = sender_udp_stats(client_json) if client_json else {"status": "unavailable"}
        clean = {k: v for k, v in (server_json or {}).items() if k != "error"}
        rec = receiver_udp_stats(clean) if server_json else {"status": "unavailable"}
        meta["receiver"] = {k: rec.get(k) for k in ("status", "reason", "receiver_mbps",
                                                     "received_packets", "lost_packets",
                                                     "loss_pct", "measured_seconds", "warnings")}
        rows = receiver_interval_rows(clean) if server_json else []
        # Align server-relative times: server test start ~= first data arrival at the NIC
        # (minus the polling granularity, ~10 ms per namespace command).
        base = meta.get("first_data_unix") or meta["client_launch_unix"]
        meta["alignment_base_unix"] = base
        meta["alignment"] = ("first_data_unix (NIC polling, ~0.01-0.03 s granularity)"
                             if "first_data_unix" in meta else
                             "client_launch_unix fallback (+0.1-0.2 s setup uncertainty)")
        for row in rows:
            row["abs_start_unix"] = base + row["rel_start_s"] if row["rel_start_s"] is not None else None
            row["abs_end_unix"] = base + row["rel_end_s"] if row["rel_end_s"] is not None else None
        return rows

    @staticmethod
    def _json(raw):
        try:
            return json.loads(raw.decode("utf-8")) if raw.strip() else None
        except (json.JSONDecodeError, UnicodeDecodeError):
            return None

    def kill(self):
        for proc in (self.client, self.server):
            if proc is not None and proc.poll() is None:
                proc.kill()


# --------------------------------------------------------------------------- experiment
class Experiment:
    def __init__(self, args, spec, plan, spec_path):
        self.args, self.spec, self.plan, self.sc = args, spec, plan, plan["scenario"]
        self.spec_path = Path(spec_path)
        self.fwd = plan["forwarding"]
        self.flow_source, self.flow_target = plan["flow_source"], plan["flow_target"]
        self.exp_id = ("scn_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
                       + "_" + uuid.uuid4().hex[:6])
        self.folder = Path(args.raw_root) / self.exp_id
        self.pairs = plan["probe_pairs"]
        self.window_counter = 0
        self.receiver_rows = []
        self.windows = []
        self.telemetry = telemetry_mode(args, plan)

    def run(self):
        args = self.args
        self.folder.mkdir(parents=True, exist_ok=False)
        (self.folder / "traffic").mkdir()
        (self.folder / "topology.json").write_bytes(self.spec_path.read_bytes())
        plan = self.plan
        gt = {
            "experiment_id": self.exp_id, "protocol_version": plan["protocol_version"],
            "topology_id": self.spec["topology_id"], "campaign_id": args.campaign_id,
            "repetition": args.repetition, "seed": args.seed, "status": "running",
            **({"condition": {"condition_id": args.condition_id, "flow_id": args.flow_id}}
               if args.condition_id else {}),
            "started_at_utc": utc_now(),
            "scenario": self.sc,
            "topology_file": X.relative(self.spec_path),
            "expected": plan["expected"],
            "traffic": {"offered_mbps": args.load_mbps, "flow_source": self.flow_source,
                        "flow_target": self.flow_target, "payload_bytes": PAYLOAD,
                        "flow_relation": plan["flow_relation"],
                        "segments": []},
            "protocol": {"rounds_per_phase": args.rounds, "window_s": args.window_s,
                         "icmp_packets": args.packets, "icmp_interval_s": args.ping_interval,
                         "icmp_wait_s": args.ping_wait, "probe_pairs": [list(p) for p in self.pairs],
                         "probe_mode": "concurrent (all pairs launched together each window)",
                         "probe_policy": plan["probe_policy"],
                         "forwarding": {k: self.fwd[k] for k in ("mode", "blocked_links", "path_model")},
                         "transient_grace_windows": args.transient_grace_windows,
                         "switch_mode": self.fwd["switch_mode"],
                         "telemetry": {"collector": self.telemetry,
                                       "workers": args.telemetry_workers if self.telemetry == "batched" else None},
                         "warmup_s": args.warmup_s,
                         "settle_s": args.settle_s},
            "injected_at_utc": None, "restored_at_utc": None, "recovery": None,
            "injector_evidence": {}, "cleanup": {}, "windows": [],
            "clock": {"start": CK.environment()},   # clocksource + kernel discipline + triplet
            "source_sha256": source_hashes(self.spec_path),
            "tool_versions": {"iperf3": subprocess.run(["iperf3", "--version"], capture_output=True,
                                                       text=True).stdout.splitlines()[0],
                              "python": sys.version.split()[0]},
            "leakage_notes": [
                "admin_up/carrier/operstate directly reveal admin-down mechanisms (LINK_FAILURE, NODE_FAILURE)",
                "tc_samples cfg_* columns are CONFIGURATION, i.e. ground truth for impairments; never model inputs",
                "window_id order encodes phase order; experiment_id/timestamps are identifiers, not features",
            ],
        }
        self.gt = gt
        print(f"Experiment {self.exp_id}: {self.sc['fault_type']} {self.sc['target'] or ''} "
              f"{self.sc['params'] or ''} load={args.load_mbps} Mb/s", flush=True)
        ovs_before = subprocess.check_output(["pgrep", "-x", "ovs-vswitchd"], text=True).split()
        lab = Lab(self.spec, self.fwd, telemetry=self.telemetry, workers=args.telemetry_workers)
        injector = Injector(lab, self.sc)
        segment = None
        started = False
        files = {}
        try:
            files = self._open_files()
            started = True              # set first: a failed start must still stop the network
            lab.start()
            if lab.bringup.get("mode") == "rstp":
                gt["bringup"] = {k: v for k, v in lab.bringup.items() if k != "rstp_show_at_convergence"}
                (self.folder / "rstp_show_at_start.txt").write_text(
                    lab.bringup["rstp_show_at_convergence"], encoding="utf-8")
                lab.start_timeline()
                self.bpdu_ports = lab.target_switch_ports(self.sc)
                gt["bpdu_stats"] = {"ports": self.bpdu_ports,
                                    "refresh_note": "OVSDB rstp_statistics, refreshed by OVS about every 5 s",
                                    "at_start": lab.bpdu(self.bpdu_ports)}
            self.baseline_tc = lab.tc_config_signature()
            if lab.net.pingAll() != 0:
                raise RuntimeError("Baseline pingAll not fully connected")
            port_base = 5500 + (args.seed % 200) * 2

            # ---- segment 1: spans HEALTHY + FAILED
            if args.load_mbps > 0:
                # Generous: sampling overhead lengthens windows; coverage is audited afterwards.
                dur = int(round(args.warmup_s + 2 * args.rounds * (args.window_s + 1.0)
                                + args.settle_s + 4))
                segment = FlowSegment(lab, "seg1", args.load_mbps, dur, port_base, self.folder / "traffic",
                                      self.flow_source, self.flow_target)
                segment.start()
                time.sleep(args.warmup_s)
            self._phase(lab, files, "healthy", segment)
            t_inj = time.time()
            injector.inject()
            gt["injected_at_utc"] = iso(injector.applied_unix)
            gt["injected_at_unix"] = round(injector.applied_unix, 4)
            gt["inject_call_started_unix"] = round(t_inj, 4)
            gt["injector_evidence"]["after_inject"] = injector.evidence["after_inject"]
            time.sleep(args.settle_s)
            if self.fwd["mode"] == "rstp":
                gt["rstp_failed_phase"] = lab.rstp_state(injector.applied_unix)
            self._phase(lab, files, "failed", segment)
            if self.fwd["mode"] == "rstp":
                gt["rstp_end_of_failed_phase"] = lab.rstp_state(injector.applied_unix)
                gt["bpdu_stats"]["end_of_failed_phase"] = lab.bpdu(self.bpdu_ports)
            injector.restore()
            gt["restored_at_utc"] = iso(injector.reverted_unix)
            gt["restored_at_unix"] = round(injector.reverted_unix, 4)
            gt["injector_evidence"]["after_restore"] = injector.evidence["after_restore"]
            if segment is not None:
                self._close_segment(segment, files)
                segment = None
            gt["recovery"] = self._await_recovery(lab)
            if not gt["recovery"]["all_pairs_reachable"]:
                raise RuntimeError("Network did not recover within the recovery timeout")
            if self.fwd["mode"] == "rstp":
                # RECOVERED windows start only once the spanning tree is stable again and equal
                # to the start-up tree (restored designated ports wait for RSTP timers, ~20 s)
                gt["recovery"]["rstp"] = lab.wait_tree_restored(timeout_s=60.0)
                gt["bpdu_stats"]["after_recovery"] = lab.bpdu(self.bpdu_ports)
                if not gt["recovery"]["rstp"]["restored_to_startup_tree"]:
                    raise RuntimeError(f"RSTP tree not restored: {gt['recovery']['rstp']}")

            # ---- segment 2: RECOVERED
            if args.load_mbps > 0:
                dur = int(round(args.warmup_s + args.rounds * (args.window_s + 1.0) + 3))
                segment = FlowSegment(lab, "seg2", args.load_mbps, dur, port_base + 1,
                                      self.folder / "traffic", self.flow_source, self.flow_target)
                segment.start()
                time.sleep(args.warmup_s)
            self._phase(lab, files, "recovered", segment)
            if segment is not None:
                self._close_segment(segment, files)
                segment = None
            gt["cleanup"]["tc_restored_to_baseline"] = lab.tc_config_signature() == self.baseline_tc
            ports = lab.read_ports()
            gt["cleanup"]["all_ports_admin_up_with_carrier"] = all(
                v["admin_up"] == 1 and v["carrier"] == 1 for v in ports.values())
            if not gt["cleanup"]["tc_restored_to_baseline"]:
                raise RuntimeError("tc configuration not restored to baseline")
            if not gt["cleanup"]["all_ports_admin_up_with_carrier"]:
                raise RuntimeError("Some interfaces not restored")
            gt["clock"]["end"] = CK.environment()
            gt["status"] = "completed"
        except Exception as exc:
            gt["status"] = "failed"
            gt["error"] = f"{type(exc).__name__}: {exc}"
            print(f"EXPERIMENT FAILED: {exc}", file=sys.stderr, flush=True)
            raise
        finally:
            if segment is not None:
                segment.kill()
            if injector.active and started:
                try:
                    injector.restore()
                    gt["cleanup"]["emergency_restore"] = True
                except Exception as exc:  # pragma: no cover
                    gt["cleanup"]["emergency_restore_error"] = str(exc)
            for handle in files.values():
                handle.close()
            if started:
                tl = lab.stop_timeline()
                if tl is not None:
                    gt["rstp_timeline"] = tl
                if lab.guard is not None:
                    gt["cleanup"]["storm_guard"] = lab.guard.report()
                try:
                    lab.stop()
                except Exception as exc:
                    gt["cleanup"]["stop_error"] = str(exc)
            try:
                from smartmall.emulation import cleanup_report

                resources = cleanup_report(self.spec, lab.names)
                ovs_after = subprocess.check_output(["pgrep", "-x", "ovs-vswitchd"], text=True).split()
                resources["ovs_daemon_unchanged"] = sorted(ovs_after) == sorted(ovs_before)
                gt["cleanup"]["resources_after_stop"] = resources
                gt["cleanup"]["ovs_bridges_after_stop"] = resources["all_bridges"]
            except Exception as exc:
                gt["cleanup"]["resources_after_stop"] = {"clean": False, "error": str(exc)}
            gt["windows"] = self.windows
            gt["finished_at_utc"] = utc_now()
            (self.folder / "incident.json").write_text(
                json.dumps(gt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"Saved: {self.folder} [{gt['status']}]", flush=True)
        return self.folder

    # ---------------- helpers
    def _open_files(self):
        spec = {"icmp": ("icmp_probes.csv", ICMP_FIELDS), "port": ("port_samples.csv", PORT_FIELDS),
                "delta": ("port_window_deltas.csv", DELTA_FIELDS), "tc": ("tc_samples.csv", TC_FIELDS),
                "rx": ("receiver_intervals.csv", RX_FIELDS)}
        handles, self.writers = {}, {}
        for key, (name, fields) in spec.items():
            handles[key] = (self.folder / name).open("w", newline="", encoding="utf-8")
            self.writers[key] = csv.DictWriter(handles[key], fieldnames=fields)
            self.writers[key].writeheader()
        return handles

    def _close_segment(self, segment, files):
        rows = segment.finish()
        for row in rows:
            self.writers["rx"].writerow({"experiment_id": self.exp_id, "segment_id": segment.seg_id,
                                         **{k: row.get(k) for k in RX_FIELDS if k in row}})
        files["rx"].flush()
        self.receiver_rows += [dict(r, segment_id=segment.seg_id) for r in rows]
        self.gt["traffic"]["segments"].append(segment.meta)
        print(f"  flow {segment.seg_id}: client rc={segment.meta['client_rc']} "
              f"receiver={segment.meta['receiver']['status']} "
              f"{segment.meta['receiver'].get('receiver_mbps')} Mb/s "
              f"lost={segment.meta['receiver'].get('lost_packets')}", flush=True)

    def _phase(self, lab, files, phase, segment):
        for _ in range(self.args.rounds):
            self.window_counter += 1
            wid = f"w{self.window_counter:02d}"
            lab.check_guard()
            clk_start = CK.triplet()        # realtime + monotonic + raw, for the clock-integrity audit
            t0 = clk_start["real"]          # absolute timestamp (traceability, cross-process alignment)
            m0 = clk_start["mono"]          # elapsed-time base: scheduling must not follow realtime steps
            ports_before, tc_before = lab.sample()
            collect_before = lab.last_collect
            t_before_end = time.time()
            probes = lab.concurrent_probes(self.pairs, self.args.packets, self.args.ping_interval,
                                           self.args.ping_wait)
            t_probes_end = time.time()
            remaining = self.args.window_s - (time.monotonic() - m0)
            if remaining > 0:
                time.sleep(remaining)
            t_after_start = time.time()
            ports_after, tc_after = lab.sample()
            collect_after = lab.last_collect
            clk_end = CK.triplet()
            t1 = clk_end["real"]
            timing = C.window_timing(t0, t_before_end, t_probes_end, t_after_start, t1, self.args.window_s)
            timing["clock"] = {"start": clk_start, "end": clk_end, **CK.interval(clk_start, clk_end)}
            timing["collect_before"] = collect_before
            timing["collect_after"] = collect_after
            lab.check_guard()
            for probe in probes:
                self.writers["icmp"].writerow({"experiment_id": self.exp_id, "window_id": wid, **probe})
            for pos, snapshot, tcs in (("before", ports_before, tc_before), ("after", ports_after, tc_after)):
                for port in lab.port_map:
                    v = snapshot[port["interface_name"]]
                    self.writers["port"].writerow({
                        "experiment_id": self.exp_id, "window_id": wid, "sample_position": pos,
                        "sample_time_utc": iso(v["sample_unix"]), "sample_unix": round(v["sample_unix"], 4),
                        "link_id": port["link_id"], "node_id": port["node_id"],
                        "peer_node_id": port["peer_node_id"], "interface_name": port["interface_name"],
                        **{k: v[k] for k in ("admin_up", "carrier", "operstate") + T.COUNTERS}})
                    t = tcs[port["interface_name"]]
                    self.writers["tc"].writerow({
                        "experiment_id": self.exp_id, "window_id": wid, "sample_position": pos,
                        "sample_unix": round(t["sample_unix"], 4), "link_id": port["link_id"],
                        "node_id": port["node_id"], "interface_name": port["interface_name"],
                        **{k: t[k] for k in TC_FIELDS[7:]}})
            for port in lab.port_map:
                b, a = ports_before[port["interface_name"]], ports_after[port["interface_name"]]
                dur = a["sample_unix"] - b["sample_unix"]
                self.writers["delta"].writerow({
                    "experiment_id": self.exp_id, "window_id": wid, "link_id": port["link_id"],
                    "node_id": port["node_id"], "peer_node_id": port["peer_node_id"],
                    "interface_name": port["interface_name"], "duration_s": round(dur, 4),
                    "admin_up_before": b["admin_up"], "admin_up_after": a["admin_up"],
                    "carrier_before": b["carrier"], "carrier_after": a["carrier"],
                    "operstate_after": a["operstate"], **T.counter_deltas(b, a, dur)})
            for handle in files.values():
                handle.flush()
            flow_state = None
            if segment is not None:
                flow_state = {"segment_id": segment.seg_id, "client_alive_at_window_end": segment.client_alive()}
            self.windows.append({"window_id": wid, "phase": phase, "start_unix": round(t0, 4),
                                 "end_unix": round(t1, 4), "start_utc": iso(t0), "end_utc": iso(t1),
                                 "flow": flow_state, "timing": timing})
            unreach = sum(1 for p in probes if p["reachable"] == 0)
            route = sum(1 for p in probes if p["probe_status"] == "route_unreachable")
            rtts = [p["rtt_avg_ms"] for p in probes if p["rtt_avg_ms"] != ""]
            mean_rtt = round(sum(rtts) / len(rtts), 2) if rtts else None
            print(f"  {wid} {phase:9s} unreachable={unreach} route_unreachable={route} "
                  f"mean_rtt={mean_rtt} ms dur={t1 - t0:.2f}s"
                  + (" OVERRUN" if timing["overrun"] else "")
                  + (f" flow_alive={flow_state['client_alive_at_window_end']}" if flow_state else ""),
                  flush=True)

    def _await_recovery(self, lab):
        t_restore = time.time()
        for attempt in range(1, 11):
            time.sleep(self.args.settle_s)
            probes = lab.concurrent_probes(self.pairs, 1, 0.2, 1)
            ok = all(p["reachable"] == 1 for p in probes)
            if ok:
                return {"all_pairs_reachable": True, "attempts": attempt,
                        "seconds_after_restore": round(time.time() - t_restore, 3)}
        return {"all_pairs_reachable": False, "attempts": 10,
                "seconds_after_restore": round(time.time() - t_restore, 3)}


def build_parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--topology", default=X.DEFAULT_TOPOLOGY,
                   help="Topology JSON (default topologies/small.json)")
    p.add_argument("--fault-type", required=True, choices=sorted(S.FAULT_FAMILIES))
    p.add_argument("--target", default=None, help="Link ID or node ID")
    p.add_argument("--added-delay-ms", type=float, default=None)
    p.add_argument("--loss-pct", type=float, default=None)
    p.add_argument("--bw-mbps", type=float, default=None)
    p.add_argument("--queue-pkts", type=int, default=None)
    p.add_argument("--load-mbps", type=int, default=0, choices=range(0, X.MAX_LOAD_MBPS + 1), metavar="0..80")
    p.add_argument("--flow-source", default=None, help="Background-flow sender host (default: topology default)")
    p.add_argument("--flow-target", default=None, help="Background-flow receiver host")
    p.add_argument("--probe-policy", default="all_pairs", choices=["all_pairs", "explicit", "access_coverage"])
    p.add_argument("--probe-pairs", default=None, help="explicit policy: 'HOST_A~HOST_B,HOST_C~HOST_D'")
    p.add_argument("--forwarding", default="tree", choices=list(F.MODES),
                   help="Layer-2 forwarding policy (only 'tree' can be instantiated in Phase 1)")
    p.add_argument("--blocked-links", default=None,
                   help="static_tree / declared rstp tree: comma-separated link IDs that do not forward "
                        "(rstp: verified against the measured tree at start-up)")
    p.add_argument("--bridge-priorities", default=None,
                   help="rstp only: 'SWITCH=PRIORITY,...' (multiples of 4096; default 32768)")
    p.add_argument("--telemetry", default="auto", choices=["auto", "legacy", "batched"],
                   help="interface/tc sampler: legacy (SMALL v2 protocol) or batched; auto picks "
                        "legacy for small_scenario_v2 and batched otherwise")
    p.add_argument("--telemetry-workers", type=int, default=8,
                   help="parallel namespace groups for the batched sampler (default 8)")
    p.add_argument("--rounds", type=int, default=3, help="Windows per phase (default 3)")
    p.add_argument("--window-s", type=float, default=4.0, help="Window duration (default 4 s)")
    p.add_argument("--packets", type=int, default=3, help="ICMP requests per probe (default 3)")
    p.add_argument("--ping-interval", type=float, default=0.2)
    p.add_argument("--ping-wait", type=float, default=2.0)
    p.add_argument("--warmup-s", type=float, default=2.0)
    p.add_argument("--settle-s", type=float, default=1.0)
    p.add_argument("--transient-grace-windows", type=int, default=0,
                   help="FAILED windows (from the first) in which unexpected unreachability is tolerated "
                        "as reconvergence (default 0 = strict, as validated on SMALL)")
    p.add_argument("--seed", type=int, default=0, help="Recorded for lineage; sets iperf3 port block")
    p.add_argument("--campaign-id", default=None)
    p.add_argument("--condition-id", default=None,
                   help="experimental condition (campaign design); recorded in incident.json")
    p.add_argument("--flow-id", default=None, help="named traffic flow of the campaign design")
    p.add_argument("--repetition", type=int, default=None)
    p.add_argument("--raw-root", default=None,
                   help="Output root for the experiment folder (default data/raw/<topology_id>; "
                        "use a temporary directory for smoke tests)")
    p.add_argument("--dry-run", action="store_true")
    return p


def params_from_args(args):
    params = {}
    if args.added_delay_ms is not None:
        params["added_delay_ms"] = args.added_delay_ms
    if args.loss_pct is not None:
        params["loss_pct"] = args.loss_pct
    if args.bw_mbps is not None:
        params["bw_mbps"] = args.bw_mbps
    if args.queue_pkts is not None:
        params["queue_pkts"] = args.queue_pkts
    return params


def parse_priorities(text):
    """'DSW-1=4096,DSW-2=8192' -> {'DSW-1': 4096, 'DSW-2': 8192}."""
    out = {}
    for item in (text or "").split(","):
        item = item.strip()
        if not item:
            continue
        name, sep, value = item.partition("=")
        if not sep:
            raise X.ConfigError(f"bridge priority {item!r} must be 'SWITCH=PRIORITY'")
        try:
            out[name.strip()] = int(value)
        except ValueError as exc:
            raise X.ConfigError(f"bridge priority {item!r}: not an integer") from exc
    return out


def telemetry_mode(args, plan):
    if args.telemetry != "auto":
        return args.telemetry
    return "legacy" if plan["protocol_version"] == S.PROTOCOL_VERSION else "batched"


def plan_from_args(spec, args):
    probe = {"policy": args.probe_policy}
    if args.probe_policy == "explicit":
        probe["pairs"] = X.parse_pairs(args.probe_pairs)
    elif args.probe_pairs:
        raise X.ConfigError("--probe-pairs requires --probe-policy explicit")
    fwd = {"mode": args.forwarding}
    if args.blocked_links:
        fwd["blocked_links"] = [x.strip() for x in args.blocked_links.split(",") if x.strip()]
    if args.bridge_priorities:
        fwd["bridge_priorities"] = parse_priorities(args.bridge_priorities)
    protocol = {"rounds": args.rounds, "window_s": args.window_s, "packets": args.packets,
                "ping_interval": args.ping_interval, "ping_wait": args.ping_wait,
                "warmup_s": args.warmup_s, "settle_s": args.settle_s,
                "transient_grace_windows": args.transient_grace_windows}
    return X.build_plan(spec, args.fault_type, args.target, params_from_args(args), args.load_mbps,
                        args.flow_source, args.flow_target, probe, fwd, protocol)


def main():
    parser = build_parser()
    args = parser.parse_args()
    spec_path = X.topology_path(args.topology)
    try:
        spec = topo.load_topology(spec_path)
        plan = plan_from_args(spec, args)
    except (OSError, topo.TopologyError, X.ConfigError) as exc:
        parser.error(str(exc))
    if args.raw_root is None:
        args.raw_root = str(ROOT / "data" / "raw" / spec["topology_id"])
    printed = {"scenario": plan["scenario"], "load_mbps": args.load_mbps,
               "expected": plan["expected"], "flow_relation": plan["flow_relation"],
               "windows": 3 * args.rounds,
               "approx_duration_s": round(25 + 3 * args.rounds * args.window_s + 3 * args.warmup_s, 1),
               "topology": {"file": X.relative(spec_path), **topo.summary(spec)},
               "protocol_version": plan["protocol_version"],
               "flow": {"source": plan["flow_source"], "target": plan["flow_target"]},
               "probe_policy": plan["probe_policy"], "forwarding": plan["forwarding"],
               "telemetry": telemetry_mode(args, plan),
               "inventory": plan["inventory"], "emulation_ready": plan["emulation_ready"]}
    print(json.dumps(printed, indent=1))
    if args.dry_run:
        print("DRY RUN: no Mininet, no files")
        return
    if not plan["emulation_ready"]["ready"]:
        parser.error("refusing to run: " + plan["emulation_ready"]["reason"])
    from mininet.log import setLogLevel
    setLogLevel("error")
    Experiment(args, spec, plan, spec_path).run()


if __name__ == "__main__":
    main()
