"""Mininet-specific emulation helpers (imported ONLY on Ubuntu/WSL2 with Mininet).

SmartMallTopo builds any validated topology JSON (smartmall.topology.validate_spec) with
the stable naming of smartmall.topology.mininet_names (switches s1.., hosts h1.., file
order) and per-link TCLink bandwidth/delay. It was generalised from the SMALL-only
SmartMallSmall (moved from scripts/run_small_mininet.py); for SMALL it adds the same nodes
and links in the same order, so names, addresses and interface numbering are unchanged.
SmartMallSmall remains as an alias.

Building the Topo object is harmless (pure description). Creating the Mininet network is
not: build_network() first checks the forwarding policy (smartmall.forwarding). Loop-free
topologies use plain OVSBridge (standalone MAC learning), exactly as validated on SMALL.
Topologies with Layer-2 cycles are instantiated ONLY with forwarding mode 'rstp' (LARGE
Phase 2): every bridge is an RSTPBridge whose RSTP settings are written in the SAME
ovs-vsctl transaction that creates the bridge and attaches its ports, so no bridge ever
exists without loop protection. start_network() runs a storm watchdog, waits (bounded) for
a stable spanning tree, and tears every bridge down if either check fails.
Never import this module from offline tools or unit tests that must run without Mininet.
"""

import json
import subprocess
import threading
import time

from mininet.node import OVSBridge
from mininet.topo import Topo

from . import forwarding as F
from . import l2safety as L2
from . import topology as T


class SmartMallTopo(Topo):
    """Translate component IDs to Mininet-safe switch and host names."""

    def build(self, spec):
        T.validate_spec(spec)
        self.component_to_mininet = T.mininet_names(spec)
        self.host_addresses = T.host_addresses(spec)
        for component in spec["nodes"]:
            node_name = self.component_to_mininet[component["id"]]
            if component["type"] == "switch":
                self.addSwitch(node_name)
            else:
                self.addHost(node_name, ip=self.host_addresses[component["id"]][1])
        for link in spec["links"]:
            self.addLink(
                self.component_to_mininet[link["source"]],
                self.component_to_mininet[link["target"]],
                bw=float(link["bandwidth_mbps"]),
                delay=f"{float(link['delay_ms']):g}ms",
            )


SmartMallSmall = SmartMallTopo      # backward-compatible name (SMALL scripts)


class RSTPBridge(OVSBridge):
    """OVSBridge (standalone, MAC learning) with RSTP configured atomically at creation.

    Mininet creates each bridge with ONE ovs-vsctl transaction (del-br, add-br, bridge
    options, add-port for every interface). bridgeOpts/intfOpts put rstp_enable and every
    RSTP bridge/port setting into that same transaction, so a port is never attached to a
    bridge without RSTP. Non-edge RSTP ports start Discarding, so no frame crosses between
    bridges before the protocol has assigned port roles. rstp_bridges / rstp_ports are bound
    per topology by make_rstp_bridge_class().
    """

    rstp_bridges = {}
    rstp_ports = {}

    def bridgeOpts(self):
        cfg = self.rstp_bridges.get(self.name)
        if cfg is None:
            raise L2.L2SafetyError(f"no RSTP settings for bridge {self.name}; refusing to create it")
        return (super().bridgeOpts() + " stp_enable=false rstp_enable=true"
                + f" other_config:rstp-priority={cfg['priority']}"
                + f" other_config:rstp-address={cfg['address']}")

    def intfOpts(self, intf):
        opts = super().intfOpts(intf)
        port = self.rstp_ports.get(str(intf))
        if port is None:
            raise L2.L2SafetyError(f"no RSTP port settings for {intf}; refusing to attach it")
        return (opts + f" -- set Port {intf}"
                + f" other_config:rstp-port-admin-edge={str(port['admin_edge']).lower()}"
                + f" other_config:rstp-port-auto-edge={str(port['auto_edge']).lower()}"
                + f" other_config:rstp-path-cost={port['path_cost']}")


def make_rstp_bridge_class(spec, fwd):
    """A RSTPBridge subclass bound to this topology's bridge and port settings."""
    cfg, _root = L2.bridge_config(spec, fwd.get("bridge_priorities"))
    bridges = {c["mininet_name"]: c for c in cfg.values()}
    return type("RSTPBridgeBound", (RSTPBridge,),
                {"rstp_bridges": bridges, "rstp_ports": L2.port_config(spec)})


def build_network(spec, forwarding=None):
    """Return (topo, net) for a topology, after the loop-safety check. net is not started.

    Mininet's constructor creates host namespaces and veth pairs but no OVS bridge; bridges
    appear in net.start() (call start_network()). Unattached veth pairs cannot loop.
    """
    from mininet.link import TCLink
    from mininet.net import Mininet
    fwd = (forwarding if isinstance(forwarding, dict) and "path_model" in forwarding
           else F.normalize_forwarding(spec, forwarding))
    F.assert_emulation_safe(spec, fwd)          # raises BEFORE any namespace or bridge exists
    switch_cls = make_rstp_bridge_class(spec, fwd) if fwd["mode"] == "rstp" else OVSBridge
    topo = SmartMallTopo(spec=spec)
    net = Mininet(topo=topo, controller=None, switch=switch_cls, link=TCLink)
    return topo, net


# --------------------------------------------------------------------------- RSTP bring-up
def _run(cmd, timeout=10):
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if out.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed rc={out.returncode}: {out.stderr.strip()}")
    return out.stdout


def rstp_snapshot(timeout=10):
    """(unix_time, raw_text, parsed) of ``ovs-appctl rstp/show`` (live ovs-vswitchd state)."""
    t = time.time()
    raw = _run(["ovs-appctl", "rstp/show"], timeout=timeout)
    return t, raw, L2.parse_rstp_show(raw)


def _ovs_map(value):
    return dict(value[1]) if isinstance(value, list) and value and value[0] == "map" else {}


def bridge_settings(bridge_names):
    """Configured OVSDB settings of our bridges and ports (evidence that protection is set)."""
    rows = json.loads(_run(["ovs-vsctl", "-f", "json",
                            "--columns=name,rstp_enable,stp_enable,fail_mode,other_config",
                            "list", "Bridge"]))
    out = {}
    for r in rows["data"]:
        d = dict(zip(rows["headings"], r))
        if d["name"] in bridge_names:
            other = _ovs_map(d["other_config"])
            out[d["name"]] = {"rstp_enable": d["rstp_enable"], "stp_enable": d["stp_enable"],
                              "fail_mode": d["fail_mode"] if isinstance(d["fail_mode"], str) else None,
                              "rstp_priority": other.get("rstp-priority"),
                              "rstp_address": other.get("rstp-address")}
    prow = json.loads(_run(["ovs-vsctl", "-f", "json", "--columns=name,other_config", "list", "Port"]))
    ports = {}
    for r in prow["data"]:
        d = dict(zip(prow["headings"], r))
        other = _ovs_map(d["other_config"])
        ports[d["name"]] = {k: other.get(k) for k in
                            ("rstp-port-admin-edge", "rstp-port-auto-edge", "rstp-path-cost")}
    return out, ports


def verify_rstp_config(spec, fwd):
    """Raise L2SafetyError unless every bridge and port carries the intended RSTP settings."""
    cfg, _ = L2.bridge_config(spec, fwd.get("bridge_priorities"))
    pcfg = L2.port_config(spec)
    bnames = {c["mininet_name"] for c in cfg.values()}
    bridges, ports = bridge_settings(bnames)
    problems = []
    for sw, c in cfg.items():
        b = bridges.get(c["mininet_name"])
        if b is None:
            problems.append(f"bridge {c['mininet_name']} ({sw}) missing")
            continue
        if b["rstp_enable"] is not True or b["stp_enable"] is not False:
            problems.append(f"{c['mininet_name']}: rstp_enable={b['rstp_enable']} stp_enable={b['stp_enable']}")
        if b["fail_mode"] != "standalone":
            problems.append(f"{c['mininet_name']}: fail_mode={b['fail_mode']}")
        if b["rstp_priority"] != str(c["priority"]) or (b["rstp_address"] or "").lower() != c["address"]:
            problems.append(f"{c['mininet_name']}: priority/address {b['rstp_priority']}/{b['rstp_address']}")
    for ifname, pc in pcfg.items():
        want = {"rstp-port-admin-edge": str(pc["admin_edge"]).lower(),
                "rstp-port-auto-edge": str(pc["auto_edge"]).lower(),
                "rstp-path-cost": str(pc["path_cost"])}
        if ports.get(ifname) != want:
            problems.append(f"port {ifname}: {ports.get(ifname)} != {want}")
    if problems:
        raise L2.L2SafetyError("RSTP configuration not in place: " + "; ".join(problems[:10]))
    return {"bridges": bridges, "ports_checked": len(pcfg)}


class StormGuard(threading.Thread):
    """Watchdog over every switch interface's packet counters (root-namespace sysfs reads).

    If any interface exceeds ``max_pps`` (rx or tx) between two samples, all our bridges are
    deleted in one ovs-vsctl transaction (forwarding stops at once) and the event is kept in
    ``tripped``. Callers must check ``tripped`` and abort.
    """

    def __init__(self, interfaces, bridges, max_pps=L2.DEFAULT_MAX_PPS, period_s=0.25):
        super().__init__(daemon=True, name="storm-guard")
        self.interfaces = list(interfaces)
        self.bridges = list(bridges)
        self.max_pps = max_pps
        self.period_s = period_s
        self.tripped = None
        self.samples = 0
        self.peak_pps = 0.0
        self.peak_interface = None
        self._halt = threading.Event()

    @staticmethod
    def _read(ifname):
        base = f"/sys/class/net/{ifname}/statistics/"
        try:
            with open(base + "rx_packets") as f1, open(base + "tx_packets") as f2:
                return int(f1.read()), int(f2.read())
        except (OSError, ValueError):
            return None

    def sample(self):
        out = {}
        for name in self.interfaces:
            v = self._read(name)
            if v is not None:
                out[name] = v
        return out

    def run(self):
        prev, t_prev = self.sample(), time.time()
        while not self._halt.wait(self.period_s):
            cur, t = self.sample(), time.time()
            self.samples += 1
            dt = t - t_prev
            for name, (rx1, tx1) in cur.items():
                if name in prev and dt > 0:
                    pps = max(rx1 - prev[name][0], tx1 - prev[name][1]) / dt
                    if pps > self.peak_pps:
                        self.peak_pps, self.peak_interface = pps, name
            bad = L2.storm_check(prev, cur, dt, self.max_pps)
            if bad:
                self.tripped = {"time_unix": round(t, 4), "violations": bad[:20], "max_pps": self.max_pps}
                emergency_stop_bridges(self.bridges)
                return
            prev, t_prev = cur, t

    def stop(self):
        self._halt.set()
        if self.is_alive():
            self.join(timeout=5)

    def report(self):
        return {"max_pps_threshold": self.max_pps, "period_s": self.period_s, "samples": self.samples,
                "peak_pps": round(self.peak_pps, 1), "peak_interface": self.peak_interface,
                "tripped": self.tripped}


class RstpTimeline(threading.Thread):
    """Polls rstp/show every ``period_s`` for a whole experiment; keeps every tree change.

    Each change: unix time, root, forwarding / blocked / down / transitional links, stable flag.
    The first entry is the state when monitoring started. Changes shorter than one polling
    period can be missed (documented limitation).
    """

    def __init__(self, spec, names, period_s=0.25):
        super().__init__(daemon=True, name="rstp-timeline")
        self.spec, self.names, self.period_s = spec, names, period_s
        self.changes = []
        self.polls = 0
        self.errors = 0
        self.poll_s = []
        self._halt = threading.Event()

    def run(self):
        last = None
        while not self._halt.is_set():
            t0 = time.time()
            try:
                t, _raw, parsed = rstp_snapshot()
                obs = L2.observe_tree(self.spec, parsed, self.names)
            except Exception:            # recorded; a failed poll is not a tree change
                self.errors += 1
                self._halt.wait(self.period_s)
                continue
            self.polls += 1
            self.poll_s.append(time.time() - t0)
            sig = L2.tree_signature(obs)
            if sig != last:
                self.changes.append({"t": round(t, 4), "stable": obs["stable"], "root": obs["root_bridges"],
                                     "active": obs["active_links"], "blocked": obs["blocked_links"],
                                     "down": obs["down_links"], "transitional": obs["transitional_links"]})
                last = sig
            self._halt.wait(max(0.0, self.period_s - (time.time() - t0)))

    def stop(self):
        self._halt.set()
        if self.is_alive():
            self.join(timeout=5)

    def report(self):
        d = sorted(self.poll_s)
        return {"period_s": self.period_s, "polls": self.polls, "poll_errors": self.errors,
                "poll_median_s": round(d[len(d) // 2], 4) if d else None,
                "poll_max_s": round(d[-1], 4) if d else None, "changes": self.changes}


def bpdu_stats(ports):
    """OVSDB rstp_statistics (BPDU rx/tx/error counters, refreshed by OVS every ~5 s) per port."""
    rows = json.loads(_run(["ovs-vsctl", "-f", "json", "--columns=name,rstp_statistics", "list", "Port"]))
    out = {}
    for name, stats in rows["data"]:
        if name in ports:
            s = _ovs_map(stats)
            out[name] = {k.replace("rstp_", ""): int(v) for k, v in s.items()}
    return {"time_unix": round(time.time(), 4), "ports": out}


def _delete_bridges_command(bridges):
    cmd = ["ovs-vsctl"]
    for b in bridges:
        cmd += ["--", "--if-exists", "del-br", b]
    return cmd


def emergency_stop_bridges(bridges):
    """Delete the given OVS bridges in one transaction (stops all forwarding at once)."""
    if bridges:
        subprocess.run(_delete_bridges_command(bridges), capture_output=True, text=True, timeout=20)


def stop_network(net, rstp_bridges=()):
    """Detach RSTP bridges before Mininet deletes their backing veth ports."""
    try:
        if rstp_bridges:
            # Mininet normally deletes links first. During RSTP teardown this can
            # leave OVS processing a root-port change with missing port bundles.
            _run(_delete_bridges_command(rstp_bridges), timeout=20)
    finally:
        net.stop()


def wait_rstp_stable(spec, names, timeout_s=60.0, hold_s=2.0, poll_s=0.2, guard=None):
    """Poll rstp/show until the observed tree is stable and unchanged for ``hold_s`` seconds.

    Bounded by ``timeout_s``. ``transitions`` lists every change of the observed tree with its
    time relative to the call (measured, not assumed).
    """
    t0 = time.time()
    first_stable = last_sig = None
    transitions = []
    polls = 0
    while True:
        if guard is not None and guard.tripped:
            raise L2.L2SafetyError(f"storm guard tripped: {guard.tripped}")
        t, raw, parsed = rstp_snapshot()
        polls += 1
        observed = L2.observe_tree(spec, parsed, names)
        sig = L2.tree_signature(observed)
        if sig != last_sig:
            pending = {i: f"{p['role']}/{p['state']}" for b in parsed.values() for i, p in b["ports"].items()
                       if not ((p["state"] == "Forwarding" and p["role"] in L2.FORWARDING_ROLES)
                               or (p["state"] == "Discarding" and p["role"] in L2.BLOCKING_ROLES))}
            transitions.append({"t_rel_s": round(t - t0, 3), "stable": observed["stable"],
                                "root": observed["root_bridges"],
                                "forwarding": len(observed["active_links"]),
                                "blocked": observed["blocked_links"], "down": observed["down_links"],
                                "transitional": observed["transitional_links"],
                                "pending_ports": pending})
            last_sig = sig
            first_stable = t if observed["stable"] else None
        if first_stable is not None and t - first_stable >= hold_s:
            return {"converged": True, "start_unix": round(t0, 4), "first_stable_unix": round(first_stable, 4),
                    "converged_after_s": round(first_stable - t0, 3), "elapsed_s": round(t - t0, 3),
                    "polls": polls, "observed": observed, "raw": raw, "transitions": transitions}
        if t - t0 > timeout_s:
            return {"converged": False, "start_unix": round(t0, 4), "first_stable_unix": None,
                    "converged_after_s": None, "elapsed_s": round(t - t0, 3), "polls": polls,
                    "observed": observed, "raw": raw, "transitions": transitions}
        time.sleep(poll_s)


def switch_interfaces(spec):
    return [p["interface_name"] for p in T.interface_inventory(spec)
            if p["node_id"] in set(T.switches(spec))]


def start_network(net, spec, fwd, names, max_pps=L2.DEFAULT_MAX_PPS, converge_timeout_s=60.0, hold_s=2.0):
    """Start the network safely. Returns (bring-up report, guard or None).

    tree: net.start() exactly as on SMALL (no guard, no RSTP).
    rstp: the storm guard starts BEFORE net.start(); bridges are created with RSTP in their
          creating transaction; the OVSDB settings are verified; the tree must become stable
          within ``converge_timeout_s``. Any failure deletes the bridges and raises
          L2SafetyError. On success the guard keeps running; stop it before net.stop().
    """
    if fwd["mode"] != "rstp":
        net.start()
        return {"mode": fwd["mode"]}, None
    bridges = sorted({names[s] for s in T.switches(spec)}, key=lambda n: int(n[1:]))
    pre = _run(["ovs-vsctl", "list-br"]).split()
    guard = StormGuard(switch_interfaces(spec), bridges, max_pps=max_pps)
    guard.start()
    report = {"mode": "rstp", "preexisting_bridges": pre,
              "leftover_bridges_replaced": sorted(set(pre) & set(bridges))}
    t0 = time.time()
    try:
        net.start()
        report["net_start_s"] = round(time.time() - t0, 3)
        report["config"] = verify_rstp_config(spec, fwd)
        conv = wait_rstp_stable(spec, names, timeout_s=converge_timeout_s, hold_s=hold_s, guard=guard)
        report["convergence"] = {k: v for k, v in conv.items() if k != "raw"}
        report["rstp_show_at_convergence"] = conv["raw"]
        report["start_to_stable_s"] = (round(conv["first_stable_unix"] - t0, 3) if conv["converged"] else None)
        if guard.tripped:
            raise L2.L2SafetyError(f"storm guard tripped: {guard.tripped}")
        if not conv["converged"]:
            raise L2.L2SafetyError(f"RSTP did not converge within {converge_timeout_s}s: "
                                   f"transitional={conv['observed']['transitional_links']}")
        report["guard_during_startup"] = guard.report()
        return report, guard
    except BaseException:
        guard.stop()
        emergency_stop_bridges(bridges)
        raise


def cleanup_report(spec, names):
    """Evidence that nothing of ours is left after net.stop(): bridges, interfaces, shells."""
    ours = set(names.values())
    switch_names = {names[s] for s in T.switches(spec)}
    brs = _run(["ovs-vsctl", "list-br"]).split()
    links = json.loads(_run(["ip", "-j", "link", "show"]))
    left = sorted(l["ifname"] for l in links
                  if l["ifname"] in switch_names
                  or ("-eth" in l["ifname"] and l["ifname"].split("-eth")[0] in ours))
    procs = subprocess.run(["pgrep", "-f", "mininet:"], capture_output=True, text=True).stdout.split()
    return {"bridges_left": sorted(set(brs) & switch_names), "all_bridges": brs,
            "interfaces_left": left, "mininet_shells_left": len(procs),
            "clean": not (set(brs) & switch_names) and not left and not procs}


def read_interface(net, node_name, interface_name):
    """Read Linux kernel interface flags and counters in the proper namespace."""
    node = net.get(node_name)
    output = node.cmd(f"ip -j -s link show dev {interface_name}")
    try:
        rows = json.loads(output)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Could not read interface {node_name}/{interface_name} with iproute2: "
            f"{output.strip()}"
        ) from exc
    if len(rows) != 1:
        raise RuntimeError(f"Unexpected interface data for {node_name}/{interface_name}: {output}")

    entry = rows[0]
    statistics = entry.get("stats64") or entry.get("stats")
    if not statistics or "rx" not in statistics or "tx" not in statistics:
        raise RuntimeError(f"Missing interface counters for {node_name}/{interface_name}")

    flags = entry.get("flags", [])
    rx = statistics["rx"]
    tx = statistics["tx"]
    return {
        "admin_up": int("UP" in flags),
        "operstate": entry.get("operstate", "UNKNOWN"),
        "rx_bytes": rx.get("bytes", ""),
        "rx_packets": rx.get("packets", ""),
        "rx_errors": rx.get("errors", ""),
        "rx_dropped": rx.get("dropped", ""),
        "tx_bytes": tx.get("bytes", ""),
        "tx_packets": tx.get("packets", ""),
        "tx_errors": tx.get("errors", ""),
        "tx_dropped": tx.get("dropped", ""),
    }


def map_interfaces(net, spec, names):
    """Find each JSON link's TWO actual Mininet interfaces by endpoints."""
    mapping = []
    for link_spec in spec["links"]:
        source_id = link_spec["source"]
        target_id = link_spec["target"]
        source_mn = names[source_id]
        target_mn = names[target_id]
        matching = [
            link for link in net.links
            if {link.intf1.node.name, link.intf2.node.name} == {source_mn, target_mn}
        ]
        if len(matching) != 1:
            raise RuntimeError(
                f"Expected one Mininet link for {link_spec['id']} "
                f"({source_mn}-{target_mn}), found {len(matching)}"
            )
        link = matching[0]
        for interface in (link.intf1, link.intf2):
            node_name = interface.node.name
            if node_name == source_mn:
                node_id, peer_id = source_id, target_id
            else:
                node_id, peer_id = target_id, source_id
            mapping.append({
                "link_id": link_spec["id"],
                "node_id": node_id,
                "peer_node_id": peer_id,
                "node_name": node_name,
                "interface_name": interface.name,
            })
    return mapping
