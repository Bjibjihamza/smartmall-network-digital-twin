#!/usr/bin/env python3
"""LARGE Phase 2: safe RSTP emulation and forwarding validation (Ubuntu/WSL2, root).

Usage (from the repository, inside WSL):
    sudo python3 scripts/validate_large_forwarding.py --steps all
    sudo python3 scripts/validate_large_forwarding.py --steps bringup,tree,cleanup   # start-up only

One bounded session on ONE network instance:
  bringup       storm guard first, bridges created with RSTP in their creating transaction,
                OVSDB settings verified, bounded wait for a stable spanning tree
  inventory     35 nodes, 43 links, 86 interfaces equal to the topology-derived inventory
  tree          measured root, forwarding / blocked links, components, vs the Phase 1 assumption
  connectivity  36 access_coverage pairs and all 276 host pairs, RTT and loss
  paths         actual host-to-host paths from the bridges' MAC tables + RTT hop check
  events        a few targeted forwarding tests: active link down/up, blocked link down/up,
                switch black hole on a transit switch; continuous 10 ms pings + 100 ms RSTP
                polling measure outage and reconvergence (nothing is assumed)
  telemetry     legacy vs batched sampler cost on LARGE, value equivalence, probe duration,
                window timing with overrun detection
  iperf         bounded receiver-side iperf3 checks on the LARGE flow, with the path measured
                from per-interface byte counters
  cleanup       net.stop(), then evidence that no bridge, interface or shell is left

Everything is written to --out (default data/validation/large_phase2/<run_id>/) with
provenance (git commit, tool versions, SHA-256 of sources). This is not an experiment
campaign: no dataset rows are produced and no evidence tree is touched.
"""

import argparse
import hashlib
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from smartmall import collector as C  # noqa: E402
from smartmall import forwarding as F  # noqa: E402
from smartmall import l2safety as L2  # noqa: E402
from smartmall import probes as P  # noqa: E402
from smartmall import telemetry as TEL  # noqa: E402
from smartmall import topology as T  # noqa: E402

STEPS = ("bringup", "inventory", "tree", "connectivity", "paths", "events", "telemetry", "iperf", "cleanup")
PHASE1_BLOCKED = ["L2", "L5", "L10", "L15", "L20", "L25", "L30", "L35", "L40"]
PHASE1_ROOT = "DSW-1"
SOURCES = ("scripts/validate_large_forwarding.py", "scripts/run_small_scenario.py",
           "src/smartmall/emulation.py", "src/smartmall/l2safety.py", "src/smartmall/forwarding.py",
           "src/smartmall/collector.py", "src/smartmall/telemetry.py", "src/smartmall/topology.py",
           "src/smartmall/probes.py", "src/smartmall/iperf_receiver.py")


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sh(cmd, timeout=20):
    out = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True, timeout=timeout)
    return out.stdout.strip()


def load_runner():
    spec = importlib.util.spec_from_file_location("smartmall_runner", ROOT / "scripts" / "run_small_scenario.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Recorder:
    def __init__(self, out):
        self.out = out
        out.mkdir(parents=True, exist_ok=False)
        self.log_handle = (out / "run.log").open("w", encoding="utf-8")
        self.results = {}

    def log(self, msg):
        line = f"{utc_now()} {msg}"
        print(line, flush=True)
        self.log_handle.write(line + "\n")
        self.log_handle.flush()

    def save(self, name, data):
        (self.out / name).write_text(json.dumps(data, indent=1, default=str) + "\n", encoding="utf-8")

    def text(self, name, text):
        (self.out / name).write_text(text, encoding="utf-8")


# --------------------------------------------------------------------------- measurement tools
class RstpMonitor(threading.Thread):
    """Polls rstp/show (~every poll_s) and keeps every change of the observed tree."""

    def __init__(self, spec, names, poll_s=0.1):
        super().__init__(daemon=True, name="rstp-monitor")
        from smartmall.emulation import rstp_snapshot
        self.snapshot = rstp_snapshot
        self.spec, self.names, self.poll_s = spec, names, poll_s
        self.changes = []
        self.polls = 0
        self.poll_durations = []
        self._halt = threading.Event()

    def run(self):
        last = None
        while not self._halt.is_set():
            t_req = time.time()
            try:
                t, raw, parsed = self.snapshot()
            except Exception as exc:          # pragma: no cover - recorded, not fatal
                self.changes.append({"t": time.time(), "error": str(exc)})
                time.sleep(self.poll_s)
                continue
            self.poll_durations.append(time.time() - t_req)
            self.polls += 1
            obs = L2.observe_tree(self.spec, parsed, self.names)
            sig = L2.tree_signature(obs)
            if sig != last:
                self.changes.append({"t": t, "stable": obs["stable"], "root": obs["root_bridges"],
                                     "active": obs["active_links"], "blocked": obs["blocked_links"],
                                     "down": obs["down_links"], "transitional": obs["transitional_links"],
                                     "learning_ports": obs["learning_ports"]})
                last = sig
            self._halt.wait(self.poll_s)

    def stop(self):
        self._halt.set()
        self.join(timeout=5)


_PING_REPLY = re.compile(r"^\[(\d+\.\d+)\] \d+ bytes from .*icmp_seq=(\d+) .*time=([\d.]+) ms")
_PING_NOANS = re.compile(r"^\[(\d+\.\d+)\] no answer yet for icmp_seq=(\d+)")


def parse_fast_ping(text, interval):
    """Parse `ping -D -O` output: replies, losses and outage intervals (measured)."""
    replies, noans = {}, {}
    for line in text.splitlines():
        m = _PING_REPLY.match(line)
        if m:
            replies[int(m.group(2))] = (float(m.group(1)), float(m.group(3)))
            continue
        m = _PING_NOANS.match(line)
        if m:
            noans[int(m.group(2))] = float(m.group(1))
    sent = max(list(replies) + list(noans) + [0])
    lost = sorted(s for s in range(1, sent + 1) if s not in replies)
    runs = []
    for s in lost:
        if runs and s == runs[-1][1] + 1:
            runs[-1][1] = s
        else:
            runs.append([s, s])
    outages = []
    for a, b in runs:
        before = max((replies[s][0] for s in replies if s < a), default=None)
        after = min((replies[s][0] for s in replies if s > b), default=None)
        gap = round(after - before, 3) if before and after else None
        outages.append({"first_lost_seq": a, "last_lost_seq": b, "lost": b - a + 1,
                        "approx_duration_s": round((b - a + 1) * interval, 3),
                        "last_reply_before_unix": before, "first_reply_after_unix": after,
                        "reply_gap_s": gap,
                        # the reply gap is far longer than the lost requests can explain:
                        # the ping process stopped sending (iputils error back-off), so the
                        # gap is NOT a network outage measurement
                        "sender_stall_suspected": bool(gap is not None and gap > 3 * (b - a + 2) * interval + 0.5)})
    rtts = [v[1] for v in replies.values()]
    return {"sent": sent, "received": len(replies), "lost": len(lost), "outages": outages,
            "rtt_median_ms": round(sorted(rtts)[len(rtts) // 2], 3) if rtts else None,
            "rtt_max_ms": max(rtts) if rtts else None}


class FastPing:
    def __init__(self, lab, src, dst, duration_s, interval=0.01):
        self.src, self.dst, self.interval = src, dst, interval
        h_src, h_dst = lab.node(src), lab.node(dst)
        self.proc = h_src.popen(["ping", "-n", "-D", "-O", "-i", str(interval), "-W", "1",
                                 "-w", str(int(duration_s)), h_dst.IP()],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def result(self):
        out, _ = self.proc.communicate(timeout=120)
        r = parse_fast_ping(out.decode(errors="replace"), self.interval)
        r.update({"source": self.src, "target": self.dst, "interval_s": self.interval})
        return r


class ReachabilityTimeline(threading.Thread):
    """Fresh 1-packet pings per pair every ``period_s`` (no iputils back-off carries over).

    Gives, per pair, the time series of reachable / unreachable with ~period_s resolution,
    independent of the long-running FastPing processes.
    """

    def __init__(self, lab, pairs, period_s=0.25, wait_s=0.2):
        super().__init__(daemon=True, name="reach-timeline")
        self.lab, self.pairs, self.period_s, self.wait_s = lab, pairs, period_s, wait_s
        self.samples = {f"{a}~{b}": [] for a, b in pairs}
        self._halt = threading.Event()

    def run(self):
        while not self._halt.is_set():
            t = time.time()
            procs = []
            for a, b in self.pairs:
                procs.append((f"{a}~{b}", self.lab.node(a).popen(
                    ["ping", "-n", "-c", "1", "-W", str(self.wait_s), self.lab.node(b).IP()],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)))
            for key, proc in procs:
                try:
                    rc = proc.wait(timeout=self.wait_s + 2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    rc = -1
                self.samples[key].append((round(t, 3), int(rc == 0)))
            self._halt.wait(max(0.0, self.period_s - (time.time() - t)))

    def stop(self):
        self._halt.set()
        self.join(timeout=10)

    def summary(self, t_act):
        out = {}
        for key, rows in self.samples.items():
            down = [t for t, ok in rows if not ok and t >= t_act]
            after_fail = [t for t, ok in rows if ok and down and t > down[0]]
            last_down = max(down) if down else None
            out[key] = {"probes": len(rows), "unreachable_probes_after_action": len(down),
                        "first_unreachable_rel_s": round(down[0] - t_act, 3) if down else None,
                        "last_unreachable_rel_s": round(last_down - t_act, 3) if down else None,
                        "reachable_again_rel_s": (round(min(t for t in after_fail if t > last_down) - t_act, 3)
                                                  if down and any(t > last_down for t in after_fail) else None),
                        "reachable_at_end": bool(rows and rows[-1][1]),
                        "series_rel": [(round(t - t_act, 2), ok) for t, ok in rows]}
        return out


# --------------------------------------------------------------------------- the session
class Session:
    def __init__(self, args, rec):
        self.args, self.rec = args, rec
        self.spec_path = Path(args.topology).resolve()
        self.spec = T.load_topology(self.spec_path)
        policy = {"mode": "rstp"}
        if args.bridge_priorities:
            policy["bridge_priorities"] = args.bridge_priorities
        self.fwd = F.normalize_forwarding(self.spec, policy)
        self.runner = load_runner()
        self.lab = None
        self.pairs, self.probe_desc = P.select_probe_pairs(self.spec, {"policy": "access_coverage"})
        self.observed = None
        self.summary = {}

    # -- helpers
    def snapshot_tree(self):
        from smartmall.emulation import rstp_snapshot
        t, raw, parsed = rstp_snapshot()
        return t, raw, L2.observe_tree(self.spec, parsed, self.lab.names)

    def ofport_names(self):
        rows = json.loads(sh(["ovs-vsctl", "-f", "json", "--columns=name,ofport", "list", "Interface"]))
        out = {}
        for name, ofport in rows["data"]:
            if "-eth" in name and isinstance(ofport, int):
                out.setdefault(name.split("-eth")[0], {})[ofport] = name
        return out

    def fdb_tables(self):
        return {self.lab.names[s]: L2.parse_fdb_show(sh(["ovs-appctl", "fdb/show", self.lab.names[s]]))
                for s in T.switches(self.spec)}

    def host_macs(self):
        return {h: self.lab.node(h).MAC() for h in T.hosts(self.spec)}

    def ping_pairs(self, pairs, count=3, interval=0.2, wait=2, batch=24):
        results = []
        for i in range(0, len(pairs), batch):
            results += self.lab.concurrent_probes(pairs[i:i + batch], count, interval, wait)
        return results

    # -- steps
    def bringup(self):
        a = self.args
        self.rec.log(f"build network {self.spec['topology_id']} forwarding={self.fwd['mode']} "
                     f"priorities={self.fwd['bridge_priorities']} expected_root={self.fwd['expected_root']}")
        self.lab = self.runner.Lab(self.spec, self.fwd, telemetry="batched", workers=a.workers)
        t0 = time.time()
        self.lab.start()
        rep = dict(self.lab.bringup)
        self.rec.text("rstp_show_at_convergence.txt", rep.pop("rstp_show_at_convergence"))
        rep["lab_start_total_s"] = round(time.time() - t0, 3)
        self.rec.save("bringup.json", rep)
        conv = rep["convergence"]
        self.observed = conv["observed"]
        self.rec.log(f"bring-up: net.start {rep['net_start_s']} s, stable after {conv['converged_after_s']} s "
                     f"(start->stable {rep['start_to_stable_s']} s), {conv['polls']} polls, "
                     f"guard peak {rep['guard_during_startup']['peak_pps']} pkt/s")
        self.summary["bringup"] = {"net_start_s": rep["net_start_s"], "start_to_stable_s": rep["start_to_stable_s"],
                                   "polls": conv["polls"], "transitions": len(conv["transitions"]),
                                   "guard_peak_pps": rep["guard_during_startup"]["peak_pps"],
                                   "guard_tripped": rep["guard_during_startup"]["tripped"]}

    def inventory(self):
        net, spec = self.lab.net, self.spec
        links_ok = len(net.links) == len(spec["links"])
        inv = T.interface_inventory(spec)
        present = json.loads(sh(["ip", "-j", "link", "show"]))
        root_ifs = {e["ifname"]: e for e in present}
        problems = []
        for port in inv:
            if port["node_id"] in set(T.switches(spec)):
                e = root_ifs.get(port["interface_name"])
                if e is None or "UP" not in e.get("flags", []) or "NO-CARRIER" in e.get("flags", []):
                    problems.append(port["interface_name"])
            else:
                node = self.lab.node(port["node_id"])
                out = node.cmd(f"ip -j link show dev {port['interface_name']}")
                try:
                    e = json.loads(out)[0]
                except (json.JSONDecodeError, IndexError):
                    problems.append(port["interface_name"])
                    continue
                if "UP" not in e.get("flags", []) or "NO-CARRIER" in e.get("flags", []):
                    problems.append(port["interface_name"])
        r = {"nodes_expected": len(spec["nodes"]), "hosts": len(net.hosts), "switches": len(net.switches),
             "links_expected": len(spec["links"]), "links_instantiated": len(net.links), "links_ok": links_ok,
             "interfaces_expected": len(inv), "interface_map_equals_inventory": self.lab.port_map == inv,
             "interfaces_not_up_with_carrier": problems,
             "ok": (len(net.hosts) + len(net.switches) == len(spec["nodes"]) and links_ok
                    and self.lab.port_map == inv and not problems)}
        self.rec.save("inventory.json", r)
        self.rec.log(f"inventory: {r['hosts']}+{r['switches']} nodes, {r['links_instantiated']} links, "
                     f"{r['interfaces_expected']} interfaces, map==inventory {r['interface_map_equals_inventory']}, "
                     f"not-up {problems}")
        self.summary["inventory"] = r
        if not r["ok"]:
            raise RuntimeError("inventory check failed")

    def tree(self):
        obs = self.observed
        cmp = L2.compare_trees(self.spec, obs, PHASE1_BLOCKED, PHASE1_ROOT)
        cfg, root = L2.bridge_config(self.spec, self.fwd.get("bridge_priorities"))
        roots_by_bridge = {}
        raw = (self.rec.out / "rstp_show_at_convergence.txt").read_text(encoding="utf-8")
        parsed = L2.parse_rstp_show(raw)
        by_mn = {v: k for k, v in self.lab.names.items()}
        for b, v in parsed.items():
            rp = [i for i, p in v["ports"].items() if p["role"] == "Root"]
            roots_by_bridge[by_mn[b]] = {"root_port": rp[0] if rp else None,
                                         "root_id": v["root"], "bridge_id": v["bridge"]}
        ports = {i: p for v in parsed.values() for i, p in v["ports"].items()}
        r = {"configured": {"bridges": cfg, "expected_root_by_config": root},
             "observed": obs, "per_bridge": roots_by_bridge, "port_table": ports,
             "phase1_comparison": cmp,
             "blocked_port_detail": {l: obs["links"][l] for l in obs["blocked_links"]}}
        self.rec.save("tree.json", r)
        self.rec.log(f"tree: root {obs['root_bridges']} forwarding {len(obs['active_links'])} "
                     f"blocked {obs['blocked_links']} components {len(obs['components'])} "
                     f"spanning {obs['spanning_tree']}; phase1 blocked-set match "
                     f"{not cmp['blocked_only_in_declared'] and not cmp['blocked_only_in_observed']}")
        self.summary["tree"] = {"root": obs["root_bridges"], "blocked_links": obs["blocked_links"],
                                "active_links": len(obs["active_links"]), "components": len(obs["components"]),
                                "phase1": cmp}

    def connectivity(self):
        t0 = time.time()
        probe = self.ping_pairs(self.pairs, count=5, interval=0.2, wait=2)
        t_probe = time.time() - t0
        all_pairs = [list(p) for p in T.host_pairs(self.spec)]
        t1 = time.time()
        full = self.ping_pairs(all_pairs, count=3, interval=0.2, wait=2, batch=24)
        t_full = time.time() - t1
        t2 = time.time()
        loss = self.lab.net.pingAll(timeout=2)
        t_pingall = time.time() - t2
        hop = {}
        active = self.observed["active_links"]
        for row in full:
            path = T.path_links(self.spec, row["source_node_id"], row["target_node_id"], active)
            expected_rtt = sum(2 * float(T.links_by_id(self.spec)[l]["delay_ms"]) for l in path)
            hop[f"{row['source_node_id']}~{row['target_node_id']}"] = {
                "hops": len(path), "expected_min_rtt_ms": expected_rtt, "rtt_avg_ms": row["rtt_avg_ms"],
                "rtt_min_ms": row.get("rtt_min_ms"), "loss_pct": row.get("loss_pct"),
                "reachable": row["reachable"]}
        unreachable = [k for k, v in hop.items() if v["reachable"] != 1]
        lossy = [k for k, v in hop.items() if v["loss_pct"] not in (0, 0.0, "0", "")]
        rtt_vs_tree = [k for k, v in hop.items() if v["rtt_min_ms"] not in ("", None)
                       and not (v["expected_min_rtt_ms"] - 0.5 <= float(v["rtt_min_ms"]) <= v["expected_min_rtt_ms"] + 3.0)]
        r = {"probe_pairs": {"n": len(self.pairs), "results": probe, "duration_s": round(t_probe, 2),
                             "unreachable": [f"{p['source_node_id']}~{p['target_node_id']}" for p in probe if p["reachable"] != 1]},
             "all_pairs": {"n": len(all_pairs), "duration_s": round(t_full, 2), "unreachable": unreachable,
                           "with_loss": lossy, "rtt_min_outside_tree_band": rtt_vs_tree,
                           "per_pair": hop},
             "mininet_pingall": {"loss_pct": loss, "duration_s": round(t_pingall, 2)}}
        rtts = [float(v["rtt_avg_ms"]) for v in hop.values() if v["rtt_avg_ms"] not in ("", None)]
        by_hops = {}
        for v in hop.values():
            if v["rtt_avg_ms"] not in ("", None):
                by_hops.setdefault(v["hops"], []).append(float(v["rtt_avg_ms"]))
        r["rtt_by_hops"] = {h: {"pairs": len(x), "mean_ms": round(sum(x) / len(x), 3),
                                "min_ms": min(x), "max_ms": max(x)} for h, x in sorted(by_hops.items())}
        self.rec.save("connectivity.json", r)
        self.rec.log(f"connectivity: probe pairs unreachable {r['probe_pairs']['unreachable']} "
                     f"({t_probe:.1f}s); all {len(all_pairs)} pairs unreachable {len(unreachable)} lossy {len(lossy)} "
                     f"rtt-outside-band {len(rtt_vs_tree)} ({t_full:.1f}s); pingAll loss {loss}% ({t_pingall:.1f}s); "
                     f"mean RTT {sum(rtts) / len(rtts):.2f} ms")
        self.summary["connectivity"] = {"probe_unreachable": r["probe_pairs"]["unreachable"],
                                        "all_pairs_unreachable": unreachable, "all_pairs_lossy": lossy,
                                        "rtt_outside_tree_band": rtt_vs_tree, "rtt_by_hops": r["rtt_by_hops"],
                                        "pingall_loss_pct": loss, "pingall_s": round(t_pingall, 2),
                                        "all_pairs_s": round(t_full, 2)}

    def paths(self):
        self.ping_pairs(self.pairs, count=2, interval=0.2, wait=1)       # refresh MAC learning
        fdb, ofp, macs = self.fdb_tables(), self.ofport_names(), self.host_macs()
        active = self.observed["active_links"]
        rows, mismatch, incomplete = [], [], []
        for s, d in self.pairs:
            for a, b in ((s, d), (d, s)):
                walk = L2.fdb_path(self.spec, fdb, macs, a, b, ofp, self.lab.names)
                tree_path = T.path_links(self.spec, a, b, active)
                rows.append({"source": a, "target": b, "fdb_path": walk["links"], "complete": walk["complete"],
                             "reason": walk["reason"], "tree_path": tree_path,
                             "match": walk["complete"] and walk["links"] == tree_path})
                if not walk["complete"]:
                    incomplete.append(f"{a}->{b}")
                elif walk["links"] != tree_path:
                    mismatch.append(f"{a}->{b}")
        used = sorted({l for r in rows for l in r["fdb_path"]}, key=T._link_sort_key)
        cov = {"links_on_measured_probe_paths": used,
               "active_links_not_on_any_probe_path": sorted(set(active) - set(used), key=T._link_sort_key)}
        r = {"method": "ovs-appctl fdb/show walk from the source's access switch; OpenFlow port -> interface from OVSDB",
             "directions": len(rows), "incomplete": incomplete, "mismatch_vs_observed_tree": mismatch,
             "coverage": cov, "rows": rows}
        self.rec.save("paths.json", r)
        self.rec.log(f"paths: {len(rows)} directed probe paths, incomplete {len(incomplete)}, "
                     f"mismatch vs observed tree {len(mismatch)}; active links not on any probe path "
                     f"{cov['active_links_not_on_any_probe_path']}")
        self.summary["paths"] = {"directions": len(rows), "incomplete": incomplete, "mismatch": mismatch,
                                 "active_links_not_probed": cov["active_links_not_on_any_probe_path"]}

    # -- events
    def _pairs_using(self, link_id, k=3):
        active = self.observed["active_links"]
        use, other = [], []
        for s, d in self.pairs:
            (use if link_id in T.path_links(self.spec, s, d, active) else other).append([s, d])
        return use[:k], other[:1]

    def _event(self, label, act, pairs, observe_s):
        monitor = RstpMonitor(self.spec, self.lab.names, poll_s=0.1)
        pre_s = 2.0
        pings = [FastPing(self.lab, s, d, pre_s + observe_s + 1) for s, d in pairs]
        timeline = ReachabilityTimeline(self.lab, pairs)
        timeline.start()
        monitor.start()
        time.sleep(pre_s)
        t_act = time.time()
        evidence = act()
        t_act_done = time.time()
        # MAC-table snapshots: where each bridge forwards frames for the event hosts' MACs
        macs = self.host_macs()
        ofp = self.ofport_names()
        inv = {p["interface_name"]: p for p in T.interface_inventory(self.spec)}
        event_hosts = sorted({h for pair in pairs for h in pair})
        fdb_snaps = []
        for offset in (0.3, 1.0, 2.0):
            time.sleep(max(0.0, offset - (time.time() - t_act)))
            t_snap = time.time()
            tables = self.fdb_tables()
            view = {}
            for br, table in tables.items():
                row = {}
                for h in event_hosts:
                    port = table.get(macs[h].lower())
                    ifname = ofp.get(br, {}).get(port) if port is not None else None
                    row[h] = inv[ifname]["link_id"] if ifname in inv else (None if port is None else str(port))
                view[br] = row
            fdb_snaps.append({"t_rel_action_s": round(t_snap - t_act, 3), "next_link_by_bridge": view})
        time.sleep(max(0.0, observe_s / 2 - (time.time() - t_act)))
        mid = self.snapshot_tree()          # state in the middle of the event (raw kept)
        time.sleep(max(0.0, observe_s - (time.time() - t_act)))
        res = [p.result() for p in pings]
        timeline.stop()
        # keep polling (bounded) until the tree is stable and unchanged for 2 s
        settle_deadline = t_act + self.args.settle_max_s
        while time.time() < settle_deadline:
            last = monitor.changes[-1] if monitor.changes else None
            if last and last.get("stable") and time.time() - last["t"] >= 2.0:
                break
            time.sleep(0.2)
        monitor.stop()
        self.lab.check_guard()
        changes = monitor.changes
        before = [c for c in changes if c["t"] < t_act]
        after = [c for c in changes if c["t"] >= t_act]
        final = changes[-1] if changes else None
        first_change = after[0]["t"] - t_act if after else None
        stable_after = None
        if after and final and final.get("stable"):
            stable_after = final["t"] - t_act
        for r in res:
            for o in r["outages"]:
                o["start_rel_to_action_s"] = (round(o["last_reply_before_unix"] - t_act, 3)
                                              if o["last_reply_before_unix"] else None)
                o["end_rel_to_action_s"] = (round(o["first_reply_after_unix"] - t_act, 3)
                                            if o["first_reply_after_unix"] else None)
        for c in changes:
            c["t_rel_action_s"] = round(c["t"] - t_act, 3)
        out = {"label": label, "action_unix": round(t_act, 4), "action_call_s": round(t_act_done - t_act, 3),
               "observe_s": observe_s, "evidence": evidence,
               "tree_before": before[-1] if before else None, "tree_final": final,
               "first_tree_change_after_s": round(first_change, 3) if first_change is not None else None,
               "final_stable_tree_after_s": round(stable_after, 3) if stable_after is not None else None,
               "final_tree_stable": bool(final and final.get("stable")),
               "settle_bound_s": self.args.settle_max_s,
               "fdb_snapshots": fdb_snaps,
               "mid_event": {"t_rel_action_s": round(mid[0] - t_act, 3), "rstp_show": mid[1],
                             "observed": {k: mid[2][k] for k in ("root_bridges", "active_links", "blocked_links",
                                                                 "down_links", "transitional_links",
                                                                 "learning_ports", "stable")}},
               "rstp_changes": changes, "rstp_polls": monitor.polls,
               "rstp_poll_median_s": round(sorted(monitor.poll_durations)[len(monitor.poll_durations) // 2], 4)
               if monitor.poll_durations else None,
               "pings": res, "reachability_timeline": timeline.summary(t_act)}
        tl = out["reachability_timeline"]
        lost = {f"{r['source']}~{r['target']}": (r["lost"], tl[f"{r['source']}~{r['target']}"]["unreachable_probes_after_action"])
                for r in res}
        gaps = {f"{r['source']}~{r['target']}": [o["reply_gap_s"] for o in r["outages"]] for r in res}
        self.rec.log(f"event {label}: first tree change +{out['first_tree_change_after_s']} s, final stable "
                     f"+{out['final_stable_tree_after_s']} s (stable={out['final_tree_stable']}), lost {lost}, gaps {gaps}")
        return out

    def events(self):
        spec, obs = self.spec, self.observed
        links = T.links_by_id(spec)
        # 1/2: the flow source's access switch uplink that is forwarding, and its standby uplink
        acc = T.access_switch(spec, "PC-SHOP-01")
        uplinks = [l for l in T.incident_links(spec, acc)
                   if all(T.node_types(spec)[n] == "switch" for n in (links[l]["source"], links[l]["target"]))]
        active_up = [l for l in uplinks if l in obs["active_links"]]
        blocked_up = [l for l in uplinks if l in obs["blocked_links"]]
        results = []
        inj_cls = self.runner.Injector

        def link_case(link_id, kind):
            use, ctrl = self._pairs_using(link_id)
            if kind == "blocked":
                # pairs through the same access switch (the standby link must not matter)
                use = [p for p in ([["PC-SHOP-01", "SRV-WEB"]] + [list(x) for x in self.pairs]) if acc in
                       (T.access_switch(spec, p[0]), T.access_switch(spec, p[1]))][:3]
            pairs = use + ctrl
            inj = inj_cls(self.lab, {"fault_type": "LINK_FAILURE", "target": link_id, "params": {}})
            down = self._event(f"{kind}_link_{link_id}_down",
                               lambda: (inj.inject(), inj.evidence["after_inject"])[1], pairs, self.args.observe_s)
            down["pairs_role"] = {"through_link": use, "control": ctrl}
            up = self._event(f"{kind}_link_{link_id}_restore",
                             lambda: (inj.restore(), inj.evidence["after_restore"])[1], pairs, self.args.observe_s)
            up["pairs_role"] = down["pairs_role"]
            return [down, up]

        if active_up:
            results += link_case(active_up[0], "active")
        if blocked_up:
            results += link_case(blocked_up[0], "blocked")
        # 3: distribution-layer link between the root and another distribution switch, if forwarding
        core = [l["id"] for l in spec["links"] if l["id"] in obs["active_links"]
                and {l["source"], l["target"]} <= {"DSW-1", "DSW-2", "DSW-3"}]
        if core:
            results += link_case(core[0], "core")
        # 4: switch black hole (runner's SWITCH_BLACKHOLE mechanism) on a transit switch of the flow path
        flow_path_nodes = T.path_nodes(spec, "PC-SHOP-01", "SRV-WEB", obs["active_links"])
        root = obs["root_bridges"][0]
        transit = [n for n in flow_path_nodes if n in T.switches(spec) and n != root
                   and n not in (acc, T.access_switch(spec, "SRV-WEB"))]
        if transit:
            target = transit[0]
            use = [p for p in [["PC-SHOP-01", "SRV-WEB"]] + [list(x) for x in self.pairs]
                   if target in T.path_nodes(spec, p[0], p[1], obs["active_links"])][:3]
            ctrl = [list(p) for p in self.pairs
                    if target not in T.path_nodes(spec, p[0], p[1], obs["active_links"])][:1]
            inj = inj_cls(self.lab, {"fault_type": "SWITCH_BLACKHOLE", "target": target, "params": {}})
            down = self._event(f"blackhole_{target}", lambda: (inj.inject(), inj.evidence["after_inject"])[1],
                               use + ctrl, self.args.observe_s)
            down["pairs_role"] = {"through_switch": use, "control": ctrl}
            up = self._event(f"blackhole_{target}_restore",
                             lambda: (inj.restore(), inj.evidence["after_restore"])[1], use + ctrl, self.args.observe_s)
            up["pairs_role"] = down["pairs_role"]
            results += [down, up]
        _, _, final = self.snapshot_tree()
        back = L2.tree_signature(final) == L2.tree_signature(self.observed)
        for e in results:
            self.rec.save(f"event_{e['label']}.json", e)
        summ = []
        for e in results:
            summ.append({"label": e["label"], "first_change_s": e["first_tree_change_after_s"],
                         "stable_after_s": e["final_stable_tree_after_s"], "final_stable": e["final_tree_stable"],
                         "final_blocked": (e["tree_final"] or {}).get("blocked"),
                         "final_down": (e["tree_final"] or {}).get("down"),
                         "pings": [{"pair": f"{p['source']}~{p['target']}", "lost": p["lost"], "sent": p["sent"],
                                    "outages": [{k: o[k] for k in ("lost", "reply_gap_s", "start_rel_to_action_s",
                                                                   "end_rel_to_action_s", "sender_stall_suspected")}
                                                for o in p["outages"]]}
                                   for p in e["pings"]],
                         "timeline": {k: {x: v[x] for x in v if x != "series_rel"}
                                      for k, v in e["reachability_timeline"].items()},
                         "roles": e.get("pairs_role")})
        self.summary["events"] = {"cases": summ, "tree_restored_to_baseline": back}
        self.rec.save("events_summary.json", self.summary["events"])
        self.rec.log(f"events: final tree equals baseline tree: {back}")
        t0 = time.time()
        attempts = []
        while True:
            probe = self.ping_pairs(self.pairs, count=3, interval=0.2, wait=1)
            bad = [f"{p['source_node_id']}~{p['target_node_id']}" for p in probe if p["reachable"] != 1]
            attempts.append({"t_rel_s": round(time.time() - t0, 2), "unreachable": bad})
            if not bad or time.time() - t0 > 30:
                break
            time.sleep(1.0)
        self.summary["events"]["post_events_connectivity"] = attempts
        self.rec.save("events_summary.json", self.summary["events"])
        self.rec.log(f"events: post-event probe-pair check {attempts}")

    def telemetry(self):
        lab = self.lab
        r = {"interfaces": len(lab.port_map), "namespaces": len(lab.groups)}
        # legacy
        lab.telemetry = "legacy"
        leg = []
        for _ in range(3):
            ports_l, tcs_l = lab.sample()
            leg.append(lab.last_collect["duration_s"])
        # batched, several worker counts
        lab.telemetry = "batched"
        bat = {}
        for w in (1, 4, 8, 16):
            lab.workers = w
            d = []
            for _ in range(3):
                ports_b, tcs_b = lab.sample()
                d.append(lab.last_collect["duration_s"])
            bat[w] = {"durations_s": d, "spread_s": lab.last_collect["link_sample_spread_s"]}
        lab.workers = self.args.workers
        # equivalence: legacy then batched, back to back
        lab.telemetry = "legacy"
        ports_l, tcs_l = lab.sample()
        lab.telemetry = "batched"
        ports_b, tcs_b = lab.sample()
        cfg_keys = ("cfg_rate_mbps", "cfg_delay_ms", "cfg_loss_pct", "cfg_limit_pkts")
        state_keys = ("admin_up", "carrier", "operstate")
        diff_cfg = [i for i in tcs_l if tuple(tcs_l[i][k] for k in cfg_keys) != tuple(tcs_b[i][k] for k in cfg_keys)]
        diff_state = [i for i in ports_l if tuple(ports_l[i][k] for k in state_keys) != tuple(ports_b[i][k] for k in state_keys)]
        nonmono = [i for i in ports_l for k in TEL.COUNTERS if int(ports_b[i][k]) < int(ports_l[i][k])]
        r.update({"legacy_durations_s": leg, "batched": bat,
                  "equivalence": {"same_interfaces": set(ports_l) == set(ports_b) == set(tcs_l) == set(tcs_b),
                                  "cfg_differences": diff_cfg, "state_differences": diff_state,
                                  "counter_decreases": nonmono}})
        # probe duration with the SMALL protocol on the 36 access_coverage pairs
        pd = []
        for _ in range(3):
            t = time.time()
            lab.concurrent_probes(self.pairs, 3, 0.2, 2.0)
            pd.append(round(time.time() - t, 3))
        r["probe_durations_s"] = pd
        # windows exactly like the runner's _phase (batched), for window_s candidates
        wins = {}
        for window_s in (4.0, 5.0):
            rows = []
            for _ in range(3):
                t0 = time.time()
                lab.sample()
                tb = time.time()
                lab.concurrent_probes(self.pairs, 3, 0.2, 2.0)
                tp = time.time()
                if window_s - (tp - t0) > 0:
                    time.sleep(window_s - (tp - t0))
                ta = time.time()
                lab.sample()
                t1 = time.time()
                rows.append(C.window_timing(t0, tb, tp, ta, t1, window_s))
            wins[str(window_s)] = rows
        r["windows"] = wins
        self.rec.save("telemetry.json", r)
        b8 = bat[8]["durations_s"]
        self.rec.log(f"telemetry: legacy {leg} s; batched w=1 {bat[1]['durations_s']} w=8 {b8} w=16 "
                     f"{bat[16]['durations_s']}; probes {pd}; equivalence cfg-diff {len(diff_cfg)} "
                     f"state-diff {len(diff_state)} decreases {len(nonmono)}; overruns "
                     f"{ {k: sum(x['overrun'] for x in v) for k, v in wins.items()} }")
        self.summary["telemetry"] = {"legacy_s": leg, "batched": {w: v["durations_s"] for w, v in bat.items()},
                                     "probes_s": pd, "equivalence": r["equivalence"],
                                     "windows": {k: [{x: y for x, y in w.items() if x in
                                                      ("before_collect_s", "probes_s", "after_collect_s",
                                                       "total_s", "after_start_lateness_s", "overrun")}
                                                     for w in v] for k, v in wins.items()}}

    def _sample_under_load(self):
        lab = self.lab
        time.sleep(1.0)
        out = {}
        for mode in ("legacy", "batched"):
            lab.telemetry = mode
            d = []
            for _ in range(2):
                lab.sample()
                d.append(lab.last_collect["duration_s"])
            out[mode] = d
        lab.telemetry = "batched"
        t = time.time()
        lab.concurrent_probes(self.pairs, 3, 0.2, 2.0)
        out["probes_s"] = round(time.time() - t, 3)
        return out

    def iperf(self):
        lab = self.lab
        src, dst = "PC-SHOP-01", "SRV-WEB"
        tree_path = T.path_links(self.spec, src, dst, self.observed["active_links"])
        out_dir = self.rec.out / "iperf"
        out_dir.mkdir()
        rows = []
        for i, rate in enumerate(self.args.iperf_rates):
            dur = self.args.iperf_seconds
            before = lab.read_ports()
            seg = self.runner.FlowSegment(lab, f"r{rate}", rate, dur, 5701 + i, out_dir, src, dst)
            t0 = time.time()
            seg.start()
            under_load = None
            try:
                if rate == max(self.args.iperf_rates) and dur >= 6:
                    under_load = self._sample_under_load()
                seg.finish()
            finally:
                seg.kill()
            t1 = time.time()
            after = lab.read_ports()
            lab.check_guard()
            # per-link bytes (max over the two directions/ends) during the flow
            per_link = {}
            for port in lab.port_map:
                b, a = before[port["interface_name"]], after[port["interface_name"]]
                tx = int(a["tx_bytes"]) - int(b["tx_bytes"])
                per_link[port["link_id"]] = max(per_link.get(port["link_id"], 0), tx)
            expected_bytes = rate * 1e6 / 8 * dur
            carrying = sorted((l for l, v in per_link.items() if v > 0.5 * expected_bytes), key=T._link_sort_key)
            m = seg.meta
            rows.append({"offered_mbps": rate, "duration_s": dur, "elapsed_s": round(t1 - t0, 2),
                         "telemetry_under_load": under_load,
                         "client_rc": m.get("client_rc"), "sender": m.get("sender"), "receiver": m.get("receiver"),
                         "links_carrying_flow": carrying, "observed_tree_path": tree_path,
                         "path_matches_tree": sorted(carrying, key=T._link_sort_key) == sorted(tree_path, key=T._link_sort_key),
                         "per_link_tx_bytes": per_link})
            rv = m.get("receiver") or {}
            self.rec.log(f"iperf {rate} Mb/s: receiver {rv.get('status')} {rv.get('receiver_mbps')} Mb/s "
                         f"lost {rv.get('lost_packets')} ({rv.get('loss_pct')}%), path {carrying} "
                         f"matches tree {rows[-1]['path_matches_tree']}")
        self.rec.save("iperf.json", {"source": src, "target": dst, "payload_bytes": self.runner.PAYLOAD, "runs": rows})
        self.summary["iperf"] = [{k: r[k] for k in ("offered_mbps", "client_rc", "links_carrying_flow",
                                                     "path_matches_tree")}
                                 | {"receiver_mbps": (r["receiver"] or {}).get("receiver_mbps"),
                                    "loss_pct": (r["receiver"] or {}).get("loss_pct"),
                                    "status": (r["receiver"] or {}).get("status")} for r in rows]

    def stop(self):
        from smartmall.emulation import cleanup_report
        if self.lab is None:
            return
        guard = self.lab.guard.report() if self.lab.guard else None
        t = time.time()
        self.lab.stop()
        rep = cleanup_report(self.spec, self.lab.names)
        rep["stop_s"] = round(time.time() - t, 3)
        rep["storm_guard_whole_session"] = guard
        if not rep["clean"]:
            subprocess.run(["mn", "-c"], capture_output=True, text=True, timeout=120)
            rep["after_mn_c"] = cleanup_report(self.spec, self.lab.names)
        self.rec.save("cleanup.json", rep)
        self.rec.log(f"cleanup: clean={rep['clean']} bridges_left={rep['bridges_left']} "
                     f"interfaces_left={len(rep['interfaces_left'])} shells_left={rep['mininet_shells_left']} "
                     f"guard peak {guard and guard['peak_pps']} pkt/s tripped {guard and guard['tripped']}")
        self.summary["cleanup"] = {k: rep[k] for k in ("clean", "bridges_left", "interfaces_left",
                                                       "mininet_shells_left", "stop_s")}
        self.summary["storm_guard_session"] = guard


def provenance(args):
    git = lambda *a: sh(["git", "-C", str(ROOT)] + list(a))  # noqa: E731
    return {
        "started_at_utc": utc_now(), "argv": sys.argv,
        "git_commit": git("rev-parse", "HEAD"), "git_dirty_files": git("status", "--porcelain").splitlines(),
        "tools": {"ovs": sh(["ovs-vsctl", "--version"]).splitlines()[0],
                  "mininet": sh("dpkg-query -W -f='${Version}' mininet"),
                  "kernel": sh(["uname", "-r"]), "iperf3": sh(["iperf3", "--version"]).splitlines()[0],
                  "iproute2": sh(["ip", "-V"]), "python": sys.version.split()[0]},
        "source_sha256": {p: sha256(ROOT / p) for p in SOURCES + (os.path.relpath(args.topology, ROOT),)
                          if (ROOT / p).exists()},
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--topology", default=str(ROOT / "topologies" / "large.json"))
    ap.add_argument("--bridge-priorities", default="DSW-1=4096,DSW-2=8192")
    ap.add_argument("--steps", default="all", help="comma list of " + ",".join(STEPS) + " or 'all'")
    ap.add_argument("--out", default=None)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--observe-s", type=float, default=12.0, help="observation after each event action")
    ap.add_argument("--settle-max-s", type=float, default=45.0,
                    help="bound on waiting for a stable tree after each event action")
    ap.add_argument("--iperf-rates", default="5,40,80")
    ap.add_argument("--iperf-seconds", type=int, default=8)
    ap.add_argument("--max-runtime-s", type=int, default=1500, help="hard bound for the whole session")
    args = ap.parse_args()
    if os.geteuid() != 0:
        ap.error("run as root inside WSL (sudo)")
    pri = {}
    for item in args.bridge_priorities.split(","):
        if item.strip():
            k, _, v = item.partition("=")
            pri[k.strip()] = int(v)
    args.bridge_priorities = pri
    args.iperf_rates = [int(x) for x in args.iperf_rates.split(",") if x.strip()]
    steps = STEPS if args.steps == "all" else tuple(s.strip() for s in args.steps.split(","))
    bad = set(steps) - set(STEPS)
    if bad:
        ap.error(f"unknown steps {sorted(bad)}")
    run_id = "p2_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = Path(args.out) if args.out else ROOT / "data" / "validation" / "large_phase2" / run_id
    rec = Recorder(out)
    prov = provenance(args)
    prov["steps"] = list(steps)
    rec.save("provenance.json", prov)

    def on_signal(signum, _frame):
        raise KeyboardInterrupt(f"signal {signum}")
    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGALRM, lambda s, f: (_ for _ in ()).throw(TimeoutError("max runtime exceeded")))
    signal.alarm(args.max_runtime_s)

    from mininet.log import setLogLevel
    setLogLevel("error")
    sess = Session(args, rec)
    status, error = "completed", None
    t0 = time.time()
    try:
        sess.bringup()
        for step in steps:
            if step in ("bringup", "cleanup"):
                continue
            rec.log(f"--- step {step}")
            getattr(sess, step)()
    except BaseException as exc:             # includes KeyboardInterrupt / TimeoutError
        status, error = "failed", f"{type(exc).__name__}: {exc}"
        rec.log(f"FAILED: {error}")
    finally:
        signal.alarm(0)
        try:
            sess.stop()
        except BaseException as exc:          # pragma: no cover
            rec.log(f"cleanup error: {exc}")
            sess.summary["cleanup_error"] = str(exc)
        sess.summary.update({"status": status, "error": error, "run_id": run_id,
                             "duration_s": round(time.time() - t0, 1), "finished_at_utc": utc_now(),
                             "forwarding": {k: sess.fwd[k] for k in ("mode", "bridge_priorities", "expected_root",
                                                                    "switch_mode")}})
        rec.save("summary.json", sess.summary)
        hashes = {p.relative_to(out).as_posix(): sha256(p) for p in sorted(out.rglob("*"))
                  if p.is_file() and p.name != "SHA256SUMS.json"}
        rec.save("SHA256SUMS.json", hashes)
        rec.log(f"session {status} in {time.time() - t0:.1f} s -> {out}")
    return 0 if status == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
