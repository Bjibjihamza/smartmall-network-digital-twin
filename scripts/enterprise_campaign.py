#!/usr/bin/env python3
"""SmartMall Enterprise, phase 5.1: preproduction of the campaign. One essai = a fresh integrated topology, three windows.

What is new compared with the pilots of phase 4.3 (scripts/enterprise_fault_pilots.py):

  collector     a namespace COLLECTEUR on SW-SRV (VLAN 60, 10.20.60.20). Every end device and server runs a forwarder
                that ships its journal lines over the emulated network (TCP 5140), with a heartbeat every second.
                Lines that do not reach it during the window are not used: what arrives is what is available.
  management    a separate network (bridge smi-mgmt, 10.99.0.0/24): one agent per network device (switches, AP bridges,
                DSW-1, R-EDGE) serves its interface counters, NAT or access-rule counters and the relay journal. The
                collector polls every agent every second. A device that is off has its agent stopped.
  injector      generic, from the catalogue scenario (`injection()`), for every scenario of the phase 5 plan.
  probes        the same in every window: a visitor who arrives (new MAC), a member of staff who keeps the lease taken
                before the first window and renews it, payment, video, consultation, barrier, badge.
  activity      two levels: `bas` (one action of each usage per window) and `haut` (repeated payments, consultations,
                staff requests).

    python3 scripts/enterprise_campaign.py plan F-SVI-DSW-1-SVI_81          # injection and restore, no root
    sudo python3 scripts/enterprise_campaign.py essai F-SVI-DSW-1-SVI_81 --profil bas --out DIR
    sudo python3 scripts/enterprise_campaign.py essai SAIN --profil haut --out DIR
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


FP = _load("pilots_for_campaign", "enterprise_fault_pilots.py")
IT = FP.IT
PAY, CAM, PARK, WIFI = IT.PAY, IT.CAM, IT.PARK, IT.WIFI
NS, BR, ADDR, RUN = IT.NS, IT.BR, IT.ADDR, IT.RUN
ip_only = IT.ip_only
# Images the camera of an essai sends before it stops (scripts/enterprise_camera_trial.py, CAMERA_CODE). A campaign essai
# lasts three windows and never reaches 4000. The continuous live collector (phase 7.2) reused the same bound: after about
# 37.6 min the camera stopped by itself, which is the "flux vidéo arrêté" fault of the catalogue (DT-06,
# dt06_review/LIVE_RELIABILITY_ANALYSIS.md). In live mode the camera runs until the session stops.
CAMERA_IMAGES = 4000
CAMERA_IMAGES_LIVE = 10_000_000


def camera_images(live) -> int:
    return CAMERA_IMAGES if live is None else CAMERA_IMAGES_LIVE

WINDOW_MIN_S = 16.0
QUIET_S = 1.0                 # nothing starts in the first second of a window and nothing runs in its last second
SETTLE_S = 1.5
GRACE_S = 1.0                 # a line received later than the end of its window + this is not available for it
COLL = {"ns": "smi-coll", "if": "coll-eth0", "port": "ssrv-p4", "ip": "10.20.60.20/27", "gw": "10.20.60.1", "tcp": 5140}
MGMT = {"br": "smi-mgmt", "root": "mgmt-root", "rootp": "mgmt-rootp", "coll": "coll-mgmt", "collp": "coll-mgmtp",
        "root_ip": "10.99.0.1/24", "coll_ip": "10.99.0.20/24"}
EQUIPMENT = sorted(set(BR) | {"R-EDGE"})                      # DSW-1 is in BR (its bridge) and has a namespace
AGENT_PORT = {e: 6100 + i for i, e in enumerate(EQUIPMENT)}
LOSS = "5%"                                                   # campaign intensity (FAULT_PROTOCOL_4_4.md §4.1)
PROFILES = ("bas", "haut")

# journals shipped by each node: local file under the evidence folder -> path at the collector
SHIPPED = {"POS-A": ["paiement/caisse_POS-A.jsonl"], "CAM-ENTREE": ["camera/camera_CAM-ENTREE.jsonl"],
           "NVR": ["camera/nvr_NVR.jsonl"], "PC-SEC": ["camera/poste_PC-SEC.jsonl", "parking/poste_PC-SEC.jsonl"],
           "IOT-GW": ["parking/iot-gw_controleur.jsonl"], "GUEST-1": ["wifi/visiteur.jsonl"],
           "STAFF-1": ["wifi/personnel.jsonl"], "SRV-INFRA": ["wifi/srv-infra_dnsmasq.log"], "SRV-APP": ["wifi/srv-app_http.jsonl"]}
SERVICES_OF = {"SRV-INFRA": ["infra"], "SRV-APP": ["app_http"], "NVR": ["nvr"], "IOT-GW": ["park_gw"],
               "PC-SEC": ["park_listen"], "CAM-ENTREE": ["camera"], "DSW-1": ["relais"]}
NAT_SRC = {"NAT VLAN 31": "10.20.31.0/28", "NAT VLAN 50": "10.20.50.0/24", "NAT VLAN 55": "10.20.55.0/27",
           "NAT SRV-INFRA": "10.20.60.11/32"}


def nsx(host: str, *a) -> list[str]:
    return ["ip", "netns", "exec", NS[host], *map(str, a)]


def owner(name: str) -> tuple[str, str | None]:
    """(node, namespace or None) of a VM interface."""
    for a, wa, b, wb, _ in IT.VETH:
        for n, w in ((a, wa), (b, wb)):
            if n == name:
                inv = {v: k for k, v in (NS if w[0] == "ns" else BR).items()}
                return inv[w[1]], (w[1] if w[0] == "ns" else None)
    raise KeyError(name)


def link_cmd(name: str, state: str) -> list[str]:
    node, ns = owner(name)
    return ["ip", "-n", ns, "link", "set", name, state] if ns else ["ip", "link", "set", name, state]


def tc_cmd(name: str, *a) -> list[str]:
    node, ns = owner(name)
    return (["ip", "netns", "exec", ns] if ns else []) + ["tc", "qdisc", *a[:1], "dev", name, *a[1:]]


def ifaces_of(node: str) -> list[str]:
    """Data-plane interfaces carried by a node (bridge ports, or interfaces of its namespace)."""
    out = []
    for a, wa, b, wb, _ in IT.VETH:
        for n, w in ((a, wa), (b, wb)):
            inv = {v: k for k, v in (NS if w[0] == "ns" else BR).items()}
            if inv.get(w[1]) == node:
                out.append(n)
    return sorted(set(out))


def cable_end(cable: str) -> str:
    """The end of a cable that the injector acts on: DSW-1's side, else the switch side, else R-EDGE's."""
    for a, wa, b, wb, c in IT.VETH:
        if c == cable:
            ends = [(a, owner(a)[0]), (b, owner(b)[0])]
            for pref in ("DSW-1", *[s for s in BR if s != "DSW-1"], "R-EDGE"):
                for n, node in ends:
                    if node == pref:
                        return n
    raise KeyError(cable)


def cable_ends(cable: str) -> list[str]:
    return next([a, b] for a, _, b, _, c in IT.VETH if c == cable)


# --------------------------------------------------------------------------------------------- the injector (pure)
def injection(sid: str, cat: dict | None = None) -> dict:
    """Injection and restore steps of a catalogue scenario, for the VM of the integrated trial plus the collector.

    Step kinds: cmd (argv), stop / start (a service), infra (variant of SRV-INFRA's dnsmasq), agent_stop / agent_start
    (management agent of a network device), fwd_stop / fwd_start (forwarder of a node), routes (re-apply the reference
    routes of every namespace), table (restore a saved iptables table of a namespace)."""
    cat = cat or FP.catalog()
    s = next(x for x in cat["scenarios"] if x["id"] == sid)
    vt = s["verite_terrain"]
    fam, t, obj = vt["famille"], vt["cible"], vt["objet"]
    inj, res, off = [], [], []
    if fam == "COUPURE":
        e = cable_end(t)
        inj.append({"cmd": link_cmd(e, "down")})
        res += [{"cmd": link_cmd(e, "up")}, {"routes": True}]
    elif fam == "PERTE":
        for e in cable_ends(t):
            inj.append({"cmd": tc_cmd(e, "add", "root", "netem", "loss", LOSS)})
            res.append({"cmd": tc_cmd(e, "del", "root")})
    elif fam == "EXTINCTION":
        off = [t]
        for svc in SERVICES_OF.get(t, []):
            inj.append({"stop": svc})
        if t in SHIPPED:
            inj.append({"fwd_stop": t})
        if t in EQUIPMENT:
            inj.append({"agent_stop": t})
        inj += [{"cmd": link_cmd(i, "down")} for i in ifaces_of(t)]
        res += [{"cmd": link_cmd(i, "up")} for i in ifaces_of(t)] + [{"routes": True}]
        res += [{"start": svc} for svc in SERVICES_OF.get(t, [])]
        if t in SHIPPED:
            res.append({"fwd_start": t})
        if t in EQUIPMENT:
            res.append({"agent_start": t})
    elif fam == "TROU_NOIR":
        inj.append({"cmd": ["ovs-ofctl", "add-flow", BR[t], "priority=100,actions=drop"]})
        res.append({"cmd": ["ovs-ofctl", "--strict", "del-flows", BR[t], "priority=100"]})
    elif fam == "VLAN_TRUNK":
        e = cable_end(t)
        sw = t.removeprefix("UP1-")
        full = next(o for o in IT.TRUNKS[sw] if o.startswith("trunks="))
        v = obj.split()[-1]
        kept = ",".join(x for x in full.split("=")[1].split(",") if x != v)
        inj.append({"cmd": ["ovs-vsctl", "set", "port", e, f"trunks={kept}"]})
        res.append({"cmd": ["ovs-vsctl", "set", "port", e, full]})
    elif fam == "SVI":
        v = obj.split()[-1]
        inj.append({"cmd": ["ip", "-n", NS["DSW-1"], "link", "set", f"d1-svi{v}", "down"]})
        res += [{"cmd": ["ip", "-n", NS["DSW-1"], "link", "set", f"d1-svi{v}", "up"]}, {"routes": True}]
    elif fam == "ROUTE":
        if t == "DSW-1":
            inj.append({"cmd": ["ip", "-n", NS["DSW-1"], "route", "del", "default"]})
        else:
            inj.append({"cmd": ["ip", "-n", NS["R-EDGE"], "route", "del", "10.20.0.0/16"]})
        res.append({"routes": True})
    elif fam == "NAT":
        src = NAT_SRC[obj]
        inj.append({"cmd": nsx("R-EDGE", "iptables", "-t", "nat", "-D", "POSTROUTING", "-o", "re-wan", "-s", src,
                               "-j", "SNAT", "--to-source", IT.NAT_TO)})
        res.append({"table": ["R-EDGE", "nat"]})
    elif fam == "ACL":
        rule = {"ACL 81 vers 80": ["FORWARD", "-i", "d1-svi81", "-s", "10.20.81.0/27", "-d", "10.20.80.0/27"],
                "ACL 81 vers 70": ["FORWARD", "-i", "d1-svi81", "-s", "10.20.81.0/27", "-d", "10.20.70.0/27"],
                "ACL personnel, intranet": ["ACL_STAFF_IN", "-p", "tcp", "-d", "10.20.60.10", "--dport", "80"],
                "ACL visiteurs, DHCP": ["ACL_GUEST_IN", "-p", "udp", "--dport", "67"]}[obj]
        inj.append({"cmd": nsx("DSW-1", "iptables", "-I", rule[0], "1", *rule[1:], "-m", "comment", "--comment",
                               "SEC-05-deny", "-j", "REJECT", "--reject-with", "icmp-admin-prohibited")})
        if obj == "ACL visiteurs, DHCP":
            # an inbound ACL on an SVI also filters what is addressed to the router itself: the visitor's DHCPDISCOVER
            # is a broadcast taken by the relay of DSW-1 (INPUT), never routed (FORWARD) (correction 5.1)
            inj.append({"cmd": nsx("DSW-1", "iptables", "-I", "INPUT", "1", "-i", "d1-svi50", "-p", "udp", "--dport", "67",
                                   "-m", "comment", "--comment", "SEC-05-deny", "-j", "DROP")})
        res.append({"table": ["DSW-1", "filter"]})
    elif fam == "SERVICE":
        if (t, obj) == ("SRV-INFRA", "DHCP"):
            inj.append({"infra": "sans_dhcp"}); res.append({"infra": "normal"})
        elif (t, obj) == ("SRV-INFRA", "DNS"):
            inj.append({"infra": "sans_dns"}); res.append({"infra": "normal"})
        else:
            svc = {("DSW-1", "relais DHCP"): "relais", ("SRV-APP", "Web"): "app_http", ("NVR", "service d'enregistrement"): "nvr",
                   ("IOT-GW", "application du contrôleur"): "park_gw", ("CAM-ENTREE", "flux vidéo"): "camera"}[(t, obj)]
            inj.append({"stop": svc}); res.append({"start": svc})
    else:
        raise ValueError(f"{sid}: family {fam} is not in the first campaign")
    return {"scenario": sid, "famille": fam, "cible": t, "objet": obj, "inject": inj, "restore": res, "off": off}


# --------------------------------------------------------------------------------------------- collector, agents, forwarders
FORWARDER = r'''
import json, re, socket, sys, time
# syslog rule of the forwarder: only DHCP transactions and DNS queries and answers leave the device
# (daemon start, stop and configuration messages are not shipped)
KEEP = re.compile(r"dnsmasq-dhcp(\[\d+\])?: (?!DHCP, )|dnsmasq(\[\d+\])?: (query\[|reply |forwarded |config |cached )")
src, host, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
files = [a.split("::", 1) for a in sys.argv[4:]]
pos = {l: 0 for l, _ in files}; buf = {l: "" for l, _ in files}
retry_at, last_hb, queue = 0.0, 0.0, []
QMAX = 5000
def ship(batch):
    # one short connection per batch: a client that changed address never keeps a stale socket.
    # Lines wait in a bounded queue until they can be delivered (like a syslog forwarder's disk queue);
    # the collector stamps the reception time, so a line delivered late is still late for its window.
    # Heartbeats are never queued: an old heartbeat says nothing about now.
    global retry_at, queue
    now = time.monotonic()
    queue = (queue + [m for m in batch if m["type"] == "line"])[-QMAX:]
    hb = [m for m in batch if m["type"] == "hb"]
    if now < retry_at or not (queue or hb):
        return
    try:
        with socket.create_connection((host, port), timeout=0.5) as c:
            c.settimeout(0.5)
            c.sendall("".join(json.dumps(m, ensure_ascii=False) + "\n" for m in hb + queue).encode())
        queue = []
    except OSError:
        retry_at = now + 0.5
while True:
    now = time.monotonic()
    batch = []
    if now - last_hb >= 1.0:
        batch.append({"type": "hb", "src": src, "t": time.time()}); last_hb = now
    for local, rel in files:
        try:
            with open(local, "rb") as f:
                f.seek(pos[local]); chunk = f.read()
        except OSError:
            continue
        if not chunk:
            continue
        pos[local] += len(chunk)
        text = buf[local] + chunk.decode("utf-8", "replace"); lines = text.split("\n"); buf[local] = lines.pop()
        batch += [{"type": "line", "src": src, "path": rel, "l": line, "t": time.time()} for line in lines
                  if line.strip() and (not rel.endswith(".log") or KEEP.search(line))]
    ship(batch)
    time.sleep(0.2)
'''

AGENT = r'''
import json, re, socket, subprocess, sys, time
KEEP = re.compile(r"dnsmasq-dhcp(\[\d+\])?: (?!DHCP, )|dnsmasq(\[\d+\])?: (query\[|reply |forwarded |config |cached )")
equip, ip, port, spec = sys.argv[1], sys.argv[2], int(sys.argv[3]), json.loads(sys.argv[4])
relay_pos = 0
def stats_root(n):
    d = {}
    for k in ("rx_packets", "rx_bytes", "rx_errors", "tx_packets", "tx_bytes", "tx_errors"):
        try:
            d[k] = int(open(f"/sys/class/net/{n}/statistics/{k}").read())
        except OSError:
            return None
    return d
def stats_ns(ns, names):
    out = {}
    p = subprocess.run(["ip", "-n", ns, "-s", "-j", "link", "show"], capture_output=True, text=True)
    for x in json.loads(p.stdout or "[]"):
        if x["ifname"] in names:
            s = x.get("stats64", {}); r, t = s.get("rx", {}), s.get("tx", {})
            out[x["ifname"]] = {"rx_packets": r.get("packets", 0), "rx_bytes": r.get("bytes", 0), "rx_errors": r.get("errors", 0),
                                "tx_packets": t.get("packets", 0), "tx_bytes": t.get("bytes", 0), "tx_errors": t.get("errors", 0)}
    return out
def snapshot():
    global relay_pos
    res = {"interfaces": {}}
    for n in spec.get("root", []):
        s = stats_root(n)
        if s is not None:
            res["interfaces"][n] = s
    for ns, names in spec.get("ns", {}).items():
        res["interfaces"].update(stats_ns(ns, names))
    if spec.get("nat"):
        nat = {}
        p = subprocess.run(["ip", "netns", "exec", spec["nat"], "iptables", "-t", "nat", "-L", "POSTROUTING", "-v", "-x", "-n"],
                           capture_output=True, text=True)
        for line in p.stdout.splitlines():
            q = line.split()
            if len(q) > 8 and q[2] == "SNAT":
                nat[q[7]] = int(q[0])
        res["nat"] = nat
    if spec.get("acl"):
        acl = {}
        p = subprocess.run(["ip", "netns", "exec", spec["acl"], "iptables", "-L", "-v", "-x", "-n"], capture_output=True, text=True)
        for line in p.stdout.splitlines():
            if "/*" in line and line.split() and line.split()[0].isdigit():
                acl[line.split("/*")[1].split("*/")[0].strip()] = int(line.split()[0])
        res["acl"] = acl
    if spec.get("relay"):
        try:
            with open(spec["relay"], "rb") as f:
                f.seek(relay_pos); chunk = f.read()
            relay_pos += len(chunk)
            res["relais"] = [l for l in chunk.decode("utf-8", "replace").splitlines() if l.strip() and KEEP.search(l)]
        except OSError:
            res["relais"] = []
    return res
srv = socket.create_server((ip, port), reuse_port=False)
while True:
    c, _ = srv.accept()
    try:
        c.settimeout(2.0)
        c.sendall((json.dumps(snapshot()) + "\n").encode())
    except OSError:
        pass
    finally:
        c.close()
'''

COLLECTOR = r'''
import json, socket, socketserver, sys, threading, time
out, port, mgmt_ip, agents = sys.argv[1], int(sys.argv[2]), sys.argv[3], json.loads(sys.argv[4])
lock = threading.Lock()
F = {k: open(f"{out}/{k}.jsonl", "a", encoding="utf-8") for k in ("flux", "battements", "sondages")}
def write(k, obj):
    with lock:
        F[k].write(json.dumps(obj, ensure_ascii=False) + "\n"); F[k].flush()
class H(socketserver.StreamRequestHandler):
    def handle(self):
        for raw in self.rfile:
            try:
                m = json.loads(raw)
            except ValueError:
                continue
            t = time.time()
            if m.get("type") == "hb":
                write("battements", {"src": m["src"], "t_recu": t})
            else:
                write("flux", {"src": m["src"], "path": m["path"], "l": m["l"], "t_recu": t})
class S(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True
def poll(equip, p):
    while True:
        t, m0 = time.time(), time.monotonic()
        try:
            with socket.create_connection((mgmt_ip, p), timeout=1.0) as c:
                c.settimeout(2.0)
                data = c.makefile().readline()
            d = json.loads(data)
            rel = d.pop("relais", [])
            write("sondages", {"equipement": equip, "t_recu": time.time(), "ok": True, "t_demande": t, "duree_s": round(time.monotonic() - m0, 3), "donnees": d})
            for l in rel:
                write("flux", {"src": equip, "path": "wifi/dsw1_relais_dhcp.log", "l": l, "t_recu": time.time()})
        except (OSError, ValueError) as e:
            write("sondages", {"equipement": equip, "t_recu": time.time(), "ok": False, "erreur": repr(e)[:80]})
        time.sleep(max(0.0, 1.0 - (time.monotonic() - m0)))
for equip, p in agents.items():
    threading.Thread(target=poll, args=(equip, p), daemon=True).start()
S(("0.0.0.0", port), H).serve_forever()
'''


# the NVR of the camera trial serves the highest sequence number as "latest"; a restarted camera counts from 1 again,
# so after the flux vidéo scenario it served an image from before the stop. Here: the most recently produced (5.1).
_OLD_LATEST = "rec = INDEX[m.group(1)][max(INDEX[m.group(1)])]"
assert CAM.NVR_CODE.count(_OLD_LATEST) == 1
NVR_CODE = CAM.NVR_CODE.replace(_OLD_LATEST, 'rec = max(INDEX[m.group(1)].values(), key=lambda r: r.get("produit_a") or "")')


def extra_up_commands() -> list[list[str]]:
    """The collector on SW-SRV, and the management network apart from the data plane."""
    c = []
    cx = lambda *a: ["ip", "netns", "exec", COLL["ns"], *a]
    c += [["ip", "netns", "add", COLL["ns"]], cx("ip", "link", "set", "lo", "up"),
          cx("sysctl", "-q", "-w", "net.ipv6.conf.all.disable_ipv6=1")]
    # fixed MAC addresses: udev replaces a random MAC a few seconds after creation (MACAddressPolicy), which left the
    # collector talking to a stale address on the management network in the first smoke essai
    c += [["ip", "link", "add", COLL["if"], "address", "02:5c:00:00:00:01", "type", "veth", "peer", "name", COLL["port"],
           "address", "02:5c:00:00:00:02"],
          ["ovs-vsctl", "--timeout=10", "add-port", BR["SW-SRV"], COLL["port"], "--", "set", "port", COLL["port"], "tag=60"],
          ["ip", "link", "set", COLL["if"], "netns", COLL["ns"]], ["ip", "link", "set", COLL["port"], "up"],
          cx("ip", "link", "set", COLL["if"], "up"), cx("ip", "addr", "add", COLL["ip"], "dev", COLL["if"]),
          cx("ip", "route", "add", "default", "via", COLL["gw"])]
    c += [["ovs-vsctl", "--timeout=10", "add-br", MGMT["br"], "--", "set", "bridge", MGMT["br"], "fail-mode=standalone"],
          ["ip", "link", "add", MGMT["root"], "address", "02:5d:00:00:00:01", "type", "veth", "peer", "name", MGMT["rootp"],
           "address", "02:5d:00:00:00:02"],
          ["ip", "link", "add", MGMT["coll"], "address", "02:5d:00:00:00:03", "type", "veth", "peer", "name", MGMT["collp"],
           "address", "02:5d:00:00:00:04"],
          ["ovs-vsctl", "--timeout=10", "add-port", MGMT["br"], MGMT["rootp"], "--", "add-port", MGMT["br"], MGMT["collp"]],
          ["ip", "link", "set", MGMT["coll"], "netns", COLL["ns"]],
          ["ip", "link", "set", MGMT["br"], "up"], ["ip", "link", "set", MGMT["rootp"], "up"], ["ip", "link", "set", MGMT["collp"], "up"],
          ["ip", "addr", "add", MGMT["root_ip"], "dev", MGMT["root"]], ["ip", "link", "set", MGMT["root"], "up"],
          cx("ip", "addr", "add", MGMT["coll_ip"], "dev", MGMT["coll"]), cx("ip", "link", "set", MGMT["coll"], "up")]
    # the Wi-Fi probes report to the collector: a monitoring exception at the top of both access lists
    for chain in ("ACL_GUEST_IN", "ACL_STAFF_IN"):
        c.append(nsx("DSW-1", "iptables", "-I", chain, "1", "-p", "tcp", "-d", ip_only(COLL["ip"]), "--dport", str(COLL["tcp"]),
                     "-m", "comment", "--comment", "SUP-01-permit-collecteur", "-j", "ACCEPT"))
    return c


def extra_down() -> None:
    IT.run(["ovs-vsctl", "--timeout=10", "--if-exists", "del-br", MGMT["br"]], check=False)
    IT.run(["ip", "netns", "delete", COLL["ns"]], check=False)
    # a deleted namespace can outlive its deletion while sockets close: delete every end still in the root namespace
    names = {n for a, _, b, _, _ in IT.VETH for n in (a, b)} | {MGMT["root"], MGMT["rootp"], MGMT["collp"], COLL["port"]}
    present = {l.split()[0].split("@")[0] for l in IT.run(["ip", "-br", "link"], check=False).stdout.splitlines() if l.split()}
    for n in sorted(names & present):
        IT.run(["ip", "link", "delete", n], check=False)


def leftovers() -> dict:
    lo = IT.leftovers()
    ns = IT.run(["ip", "netns", "list"], check=False).stdout
    lo["collecteur"] = [x for x in (COLL["ns"],) if x in ns]
    lo["gestion"] = [b for b in IT.run(["ovs-vsctl", "--timeout=5", "list-br"], check=False).stdout.split() if b == MGMT["br"]]
    links = {l.split()[0].split("@")[0] for l in IT.run(["ip", "-br", "link"], check=False).stdout.splitlines() if l.split()}
    lo["liens_gestion"] = sorted(links & {MGMT["root"], MGMT["rootp"], MGMT["collp"], COLL["port"]})
    return lo


def agent_spec(equip: str, relay_log: Path) -> dict:
    root, nsd = [], {}
    for i in ifaces_of(equip):
        node, ns = owner(i)
        if ns:
            nsd.setdefault(ns, []).append(i)
        else:
            root.append(i)
    sp = {"root": root, "ns": nsd}
    if equip == "R-EDGE":
        sp["nat"] = NS["R-EDGE"]
    if equip == "DSW-1":
        sp["acl"] = NS["DSW-1"]
        sp["relay"] = str(relay_log)
    return sp


# --------------------------------------------------------------------------------------------- one essai (root)
def essai(sid: str, profil: str, out: Path, live=None) -> int:
    """One essai: three windows (sain, panne, rétabli). With `live` (phase 7.2, scripts/live_vm_7_2.py), the same
    set-up and teardown, but the windows follow one another until `live` returns; it gets window(), apply(), off."""
    cat = FP.catalog()
    fault = injection(sid, cat) if sid != "SAIN" else None
    labels = ["sain", "panne", "retabli"] if fault else ["sain", "sain", "sain"]
    out.mkdir(parents=True, exist_ok=True)
    M, C = out / "mesures", out / "collecte"
    for d in (M, C):
        shutil.rmtree(d, ignore_errors=True)
    for sub in ("paiement", "camera", "parking", "wifi", "compteurs"):
        (M / sub).mkdir(parents=True)
    C.mkdir()
    t_start = time.monotonic()
    gt = {"essai": out.name, "scenario": None if not fault else sid, "profil": profil,
          "injection": fault, "fenetres": [], "injections": [], "preflight": IT.preflight(), "chronometre": {}}
    gt_file = out / "verite_terrain.json"
    save = lambda: gt_file.write_text(json.dumps(gt, indent=1, ensure_ascii=False, default=list), encoding="utf-8")
    save()
    if not gt["preflight"]["ok"]:
        return 2
    gt["propre_avant"] = leftovers()
    if not IT.is_clean(gt["propre_avant"]):
        save(); print("environment not clean", gt["propre_avant"], file=sys.stderr); return 2
    cmdlog, procs, argvs, lock = [], {}, {}, threading.Lock()
    F = {"till": M / "paiement" / "caisse_POS-A.jsonl", "service": M / "paiement" / "service_SRV-EXTERNAL.jsonl",
         "camera": M / "camera" / "camera_CAM-ENTREE.jsonl", "nvr": M / "camera" / "nvr_NVR.jsonl",
         "pcsec_camera": M / "camera" / "poste_PC-SEC.jsonl", "gw": M / "parking" / "iot-gw_controleur.jsonl",
         "pcsec_parking": M / "parking" / "poste_PC-SEC.jsonl", "visiteur": M / "wifi" / "visiteur.jsonl",
         "personnel": M / "wifi" / "personnel.jsonl", "app_http": M / "wifi" / "srv-app_http.jsonl",
         "ext_http": M / "wifi" / "srv-external_http.jsonl", "fenetres": M / "fenetres.jsonl"}
    RUN.mkdir(parents=True, exist_ok=True); WIFI.RUN.mkdir(parents=True, exist_ok=True)
    dns = {"infra": M / "wifi" / "srv-infra_dnsmasq.log", "relay": M / "wifi" / "dsw1_relais_dhcp.log",
           "ext_dns": M / "wifi" / "srv-external_dns.log", "leases": WIFI.RUN / "srv-infra_baux.leases"}
    off: set = set()
    RT: dict = {}

    def run(argv, check=False, timeout=30, env=None):
        try:
            return IT.run(argv, cmdlog, check=check, timeout=timeout, env=env)
        except subprocess.TimeoutExpired:
            cmdlog.append({"argv": argv, "rc": 124, "out": "", "err": f"délai de {timeout:.1f} s dépassé"})
            return subprocess.CompletedProcess(argv, 124, "", "délai dépassé")

    # every usage of a window must finish before its quiet last second: the window length never depends on the fault
    deadline = {"t": None}

    def budget(want):
        if deadline["t"] is None:
            return want
        left = deadline["t"] - time.monotonic()
        return None if left < 0.5 else min(want, left)

    SKIPPED = lambda argv: subprocess.CompletedProcess(argv, 125, "", "non tenté : fin de fenêtre")

    def jlog(path, **k):
        k = {"horodatage": dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds"), **k}
        with lock, path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")

    def start(name, argv=None):
        argv = argv or argvs[name]
        argvs[name] = argv
        p = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        procs[name] = p
        (RUN / f"{name}.proc.pid").write_text(str(p.pid))

    def stop(name):
        p = procs.pop(name, None)
        if p and p.poll() is None:
            p.send_signal(signal.SIGTERM)
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()

    def infra_argv(variant):
        a = WIFI.infra_command(dns["infra"], dns["leases"])
        if variant == "sans_dhcp":
            a = [x for x in a if not (x.startswith("--dhcp") or x == "--log-dhcp")]
        if variant == "sans_dns":
            a = a + ["--port=0"]
        return a

    def py(host, name, *args, timeout=40):
        argv = nsx(host, sys.executable, "-B", str(RUN / name), *args)
        t = budget(timeout)
        return SKIPPED(argv) if t is None else run(argv, timeout=t)

    def wait_port(host, proto, port, timeout=10.0, ns=None):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            argv = ["ip", "netns", "exec", ns, "ss", f"-l{proto}n"] if ns else nsx(host, "ss", f"-l{proto}n")
            if f":{port} " in run(argv).stdout:
                return True
            time.sleep(0.1)
        return False

    def gwlog():
        return FP._jl(F["gw"])

    def wait_closed(after, timeout=10.0):
        end = time.monotonic() + (budget(timeout) or 0.0)
        while time.monotonic() < end:
            if any(e.get("evenement") == "capteur" and e.get("position") == "fermée" and IT._ts(e["horodatage"]) > after + PARK.TRAVEL_S
                   for e in gwlog()):
                return True
            time.sleep(0.1)
        return False

    def forwarder(node):
        files = [f"{(dns['infra'] if rel.endswith('dnsmasq.log') else M / rel)}::{rel}" for rel in SHIPPED[node]]
        start(f"fwd_{node}", nsx(node, sys.executable, "-B", str(RUN / "forwarder.py"), node, ip_only(COLL["ip"]), COLL["tcp"], *files))

    def agent(equip):
        start(f"agent_{equip}", [sys.executable, "-B", str(RUN / "agent.py"), equip, ip_only(MGMT["root_ip"]), str(AGENT_PORT[equip]),
                                 json.dumps(agent_spec(equip, dns["relay"]))])

    def routes_snapshot():
        for h, ns in NS.items():
            RT[ns] = [l for l in run(["ip", "-n", ns, "-4", "route", "show"]).stdout.splitlines() if l.strip()]
        RT[COLL["ns"]] = [l for l in run(["ip", "-n", COLL["ns"], "-4", "route", "show"]).stdout.splitlines() if l.strip()]

    def routes_apply():
        for ns, lines in RT.items():
            for l in lines:
                if "proto kernel" in l:
                    continue
                run(["ip", "-n", ns, "route", "replace", *l.split()])

    TABLES = {}

    def apply(steps, what):
        for s in steps:
            rec = {"etape": what, "t": time.time(), "t_mono": time.monotonic(), "pas": s}
            if "cmd" in s:
                r = run(s["cmd"]); rec.update(rc=r.returncode, err=r.stderr.strip()[-300:])
            elif "stop" in s:
                stop(s["stop"])
            elif "start" in s:
                start(s["start"])
            elif "infra" in s:
                stop("infra"); time.sleep(0.3); start("infra", infra_argv(s["infra"]))
                rec["dns_pret"] = wait_port("SRV-INFRA", "u", 53, 5.0) if s["infra"] != "sans_dns" else None
            elif "agent_stop" in s:
                stop(f"agent_{s['agent_stop']}")
            elif "agent_start" in s:
                agent(s["agent_start"])
            elif "fwd_stop" in s:
                stop(f"fwd_{s['fwd_stop']}")
            elif "fwd_start" in s:
                forwarder(s["fwd_start"])
            elif "routes" in s:
                routes_apply()
            elif "table" in s:
                h, tb = s["table"]
                r = subprocess.run(nsx(h, "iptables-restore", "-T", tb), input=TABLES[(h, tb)], capture_output=True, text=True)
                rec.update(rc=r.returncode, err=r.stderr.strip()[-300:])
            gt["injections"].append(rec)
        save()

    # ---- usages
    def payment(win):
        if "POS-A" in off:
            return
        n = 1 if profil == "bas" else 4
        t0 = time.monotonic()
        for k in range(n):
            if k and time.monotonic() > t0 + 10:
                break
            py("POS-A", "pay_till.py", F["till"], f"http://{ip_only(ADDR['SRV-EXTERNAL']['ip'])}:{PAY.SERVICE_PORT}/paiement",
               PAY.new_ref().replace("TX-POSA-", "TX-"), timeout=30)
            time.sleep(max(0.0, t0 + 3.0 * (k + 1) - time.monotonic()))

    def consult(win):
        if "PC-SEC" in off:
            return
        n = 1 if profil == "bas" else 3
        t0 = time.monotonic()
        for k in range(n):
            if k and time.monotonic() > t0 + 10:
                break
            py("PC-SEC", "cam_pcsec.py", F["pcsec_camera"], f"http://{ip_only(ADDR['NVR']['ip'])}:{CAM.PORT}/cameras/{CAM.CAMERA}/latest",
               CAM.CAMERA, M / "camera" / f"pc-sec_image_{win}_{k}.png", CAM.FRESHNESS_S, timeout=30)
            time.sleep(max(0.0, t0 + 4.0 * (k + 1) - time.monotonic()))

    def parking(win):
        if "PC-SEC" not in off:
            py("PC-SEC", "park_known.py", F["pcsec_parking"], RUN / "pcsec_position.json", "avant", PARK.FRESH_S)
            t = time.time()
            py("PC-SEC", "park_cmd.py", F["pcsec_parking"], ip_only(ADDR["IOT-GW"]["ip"]), PARK.CMD_PORT, PARK.CONFIRM_TIMEOUT_S + 2)
            wait_closed(t)
        if "IOT-GW" not in off:
            t = time.time()
            # the badge reader is a FIFO read by the controller application: with the application stopped, a
            # blocking open never returns (5.1). Non-blocking open, retried until the window budget is spent.
            fd = None
            while fd is None and budget(1.0) is not None:
                try:
                    fd = os.open(RUN / "lecteur_badge", os.O_WRONLY | os.O_NONBLOCK)
                except OSError:
                    time.sleep(0.2)
            if fd is not None:
                try:
                    os.write(fd, (PARK.BADGE_OK + "\n").encode())
                finally:
                    os.close(fd)
                wait_closed(t)
        if "PC-SEC" not in off:
            py("PC-SEC", "park_known.py", F["pcsec_parking"], RUN / "pcsec_position.json", "apres", PARK.FRESH_S)

    def dhcp(client, script, extra=()):
        k = WIFI.CLIENTS[client]
        env = dict(os.environ, SMW_EVENTS=str(WIFI.RUN / client), SMW_RESOLV=str(IT.ETC_NETNS / k["ns"] / "resolv.conf"))
        for f in (WIFI.RUN / client).glob("*.env"):
            f.unlink()
        t0, m0 = time.time(), time.monotonic()
        argv = nsx(client, "busybox", "udhcpc", "-i", k["dev"], "-f", "-q", "-n", "-t", "4", "-T", "2", "-A", "1",
                   "-s", str(script), "-x", f"hostname:{client}", *extra)
        b = budget(40)
        p = SKIPPED(argv) if b is None else run(argv, timeout=b, env=env)
        ev = [WIFI.env_parse(f.read_text()) for f in sorted((WIFI.RUN / client).glob("*.env"))]
        return {"rc": p.returncode, "t_debut": t0, "t_fin": time.time(), "duree_s": round(time.monotonic() - m0, 3),
                "evenements_udhcpc": ev,
                "bail": next((e.get("ip") for e in ev if e.get("event") == "bound"), None)}

    def addr(client):
        k = WIFI.CLIENTS[client]
        a = json.loads(run(nsx(client, "ip", "-4", "-j", "addr", "show", "dev", k["dev"])).stdout or "[]")
        return [i["local"] for x in a for i in x.get("addr_info", []) if i.get("family") == "inet"]

    def dig(client, name):
        t0 = time.monotonic()
        argv = nsx(client, "dig", "+tries=1", "+time=3", "A", name)
        b = budget(4)
        q = SKIPPED(argv) if b is None else run(argv, timeout=b)
        return {"nom": name, "rc": q.returncode, "duree_s": round(time.monotonic() - t0, 3), **WIFI.dig_parse(q.stdout)}

    def http(client, ip, spec):
        p = py(client, "wifi_client.py", ip, spec["name"], spec["path"], spec["mark"], timeout=15)
        try:
            return json.loads(p.stdout)
        except json.JSONDecodeError:
            return {"statut": None, "erreur": "client"}

    def wifi(win):
        k = WIFI.CLIENTS["GUEST-1"]
        run(nsx("GUEST-1", "ip", "-4", "addr", "flush", "dev", k["dev"]))
        mac = "02:50:" + ":".join(f"{x:02x}" for x in os.urandom(4))
        for argv in (("down",), ("address", mac), ("up",)):      # (instant link commands, outside the budget)
            run(nsx("GUEST-1", "ip", "link", "set", "dev", k["dev"], *argv))
        (IT.ETC_NETNS / k["ns"] / "resolv.conf").write_text("")
        g = {"fenetre": win, "dhcp": dhcp("GUEST-1", RUN / "udhcpc.sh")}
        g["adresse"] = addr("GUEST-1")
        g["dns_externe"] = dig("GUEST-1", WIFI.EXTERNAL["name"])
        g["http_externe"] = http("GUEST-1", (g["dns_externe"].get("reponses") or [WIFI.EXTERNAL["ip"]])[0], WIFI.EXTERNAL)
        g["http_intranet"] = http("GUEST-1", WIFI.INTRANET["ip"], WIFI.INTRANET)
        jlog(F["visiteur"], **g)
        s = {"fenetre": win, "adresse": addr("STAFF-1")}
        s["renouvellement"] = dhcp("STAFF-1", RUN / "udhcpc_journal.sh", ("-r", s["adresse"][0])) if s["adresse"] else None
        reps = []
        for _ in range(1 if profil == "bas" else 3):
            r = {"dns_intranet": dig("STAFF-1", WIFI.INTRANET["name"]), "dns_externe": dig("STAFF-1", WIFI.EXTERNAL["name"])}
            r["http_intranet"] = http("STAFF-1", (r["dns_intranet"].get("reponses") or [WIFI.INTRANET["ip"]])[0], WIFI.INTRANET)
            r["http_externe"] = http("STAFF-1", (r["dns_externe"].get("reponses") or [WIFI.EXTERNAL["ip"]])[0], WIFI.EXTERNAL)
            reps.append(r)
        s.update(reps[0]); s["repetitions"] = reps
        jlog(F["personnel"], **s)

    def window(win):
        jlog(F["fenetres"], fenetre=win, evenement="debut", t=time.time(), t_mono=time.monotonic())
        t0 = time.monotonic()
        deadline["t"] = t0 + WINDOW_MIN_S - QUIET_S
        errors = []

        def guard(name, fn):
            def go():
                try:
                    fn(win)
                except Exception as e:                       # noqa: BLE001
                    errors.append({"usage": name, "erreur": repr(e)})
            return go
        ths = []
        for name, fn, delay in (("wifi", wifi, QUIET_S), ("consultation", consult, 1.0), ("parking", parking, 1.5), ("paiement", payment, 2.0)):
            time.sleep(max(0.0, t0 + delay - time.monotonic()))
            th = threading.Thread(target=guard(name, fn)); th.start(); ths.append(th)
        for th in ths:
            th.join(max(0.1, deadline["t"] + 2.0 - time.monotonic()))
        late = [n for n, th in zip(("wifi", "consultation", "parking", "paiement"), ths) if th.is_alive()]
        # a quiet second before the window closes: a log stamped to the second is then never split by an edge
        time.sleep(max(0.0, t0 + WINDOW_MIN_S - time.monotonic(), QUIET_S))
        end = (time.time(), time.monotonic())
        jlog(F["fenetres"], fenetre=win, evenement="fin", t=end[0], t_mono=end[1])
        deadline["t"] = None
        for th in ths:
            th.join(120)                                      # outside the window: nothing of a usage spills into the next one
        return errors + [{"usage": n, "erreur": "au-delà de la fin de fenêtre"} for n in late], end

    rc = 1
    try:
        t = time.monotonic()
        for argv in IT.up_commands() + extra_up_commands():
            IT.run(argv, cmdlog)
        code = {"pay_till.py": PAY.TILL_CODE, "ext_http.py": IT.external_http_code(), "cam_nvr.py": NVR_CODE,
                "cam_camera.py": CAM.CAMERA_CODE, "cam_pcsec.py": CAM.PCSEC_CODE, "park_gw.py": PARK.CONTROLLER_CODE,
                "park_listen.py": PARK.LISTEN_CODE, "park_known.py": PARK.KNOWN_CODE, "park_cmd.py": PARK.COMMAND_CODE,
                "wifi_http.py": WIFI.HTTP_CODE, "wifi_client.py": WIFI.CLIENT_CODE, "udhcpc.sh": WIFI.UDHCPC_SCRIPT,
                "udhcpc_journal.sh": '#!/bin/sh\nf="$SMW_EVENTS/$(date +%s.%N)_$1.env"\n{ echo "event=$1"; env | grep -E \'^(ip|lease|serverid|message)=\' | sort; } > "$f"\nexit 0\n',
                "forwarder.py": FORWARDER, "agent.py": AGENT, "collector.py": COLLECTOR}
        for name, src in code.items():
            (RUN / name).write_text(src)
        for s in ("udhcpc.sh", "udhcpc_journal.sh"):
            (RUN / s).chmod(0o755)
        for fifo in ("lecteur_badge", "console"):
            os.mkfifo(RUN / fifo)
        for client, k in WIFI.CLIENTS.items():
            nd = IT.ETC_NETNS / k["ns"]; nd.mkdir(parents=True, exist_ok=True); (nd / "resolv.conf").write_text("")
            (WIFI.RUN / client).mkdir(exist_ok=True)
        (M / "camera" / "nvr_stockage").mkdir()
        for f in list(F.values()) + [dns["infra"], dns["relay"]]:
            f.touch()
        start("collector", ["ip", "netns", "exec", COLL["ns"], sys.executable, "-B", str(RUN / "collector.py"), str(C), str(COLL["tcp"]),
                            ip_only(MGMT["root_ip"]), json.dumps(AGENT_PORT)])
        for e in EQUIPMENT:
            agent(e)
        start("nvr", nsx("NVR", sys.executable, "-B", str(RUN / "cam_nvr.py"), F["nvr"], M / "camera" / "nvr_stockage", CAM.PORT))
        start("ext_http", nsx("SRV-EXTERNAL", sys.executable, "-B", str(RUN / "ext_http.py"), F["service"], F["ext_http"], 80,
                              "Site extérieur de test", WIFI.EXTERNAL["mark"]))
        start("app_http", nsx("SRV-APP", sys.executable, "-B", str(RUN / "wifi_http.py"), F["app_http"], 80, "Intranet SmartMall", WIFI.INTRANET["mark"]))
        start("dns_ext", WIFI.external_dns_command(dns["ext_dns"]))
        start("infra", infra_argv("normal"))
        start("relais", WIFI.relay_command(dns["relay"]))
        start("park_listen", nsx("PC-SEC", sys.executable, "-B", str(RUN / "park_listen.py"), F["pcsec_parking"], RUN / "pcsec_position.json", PARK.POS_PORT))
        start("park_gw", nsx("IOT-GW", sys.executable, "-B", str(RUN / "park_gw.py"), F["gw"], RUN / "lecteur_badge", RUN / "console", PARK.CMD_PORT,
                             ip_only(ADDR["PC-SEC"]["ip"]), PARK.POS_PORT, PARK.PERIOD_S, PARK.TRAVEL_S, PARK.HOLD_S,
                             PARK.CONFIRM_TIMEOUT_S, PARK.BADGE_OK, ip_only(ADDR["PC-SEC"]["ip"])))
        ready = {"collecteur": wait_port(None, "t", COLL["tcp"], ns=COLL["ns"]), "nvr": wait_port("NVR", "t", CAM.PORT),
                 "ext": wait_port("SRV-EXTERNAL", "t", 80), "app": wait_port("SRV-APP", "t", 80), "infra": wait_port("SRV-INFRA", "u", 67),
                 "relais": wait_port("DSW-1", "u", 67), "gw": wait_port("IOT-GW", "t", PARK.CMD_PORT),
                 "pcsec": wait_port("PC-SEC", "u", PARK.POS_PORT), "dns_ext": wait_port("SRV-EXTERNAL", "u", 53)}
        gt["services_prets"] = ready
        if not all(ready.values()):
            raise RuntimeError(f"services not ready: {ready}")
        staff = dhcp("STAFF-1", RUN / "udhcpc.sh")              # the member of staff takes its lease before the first window
        gt["bail_personnel_initial"] = bool(staff["bail"])
        for node in SHIPPED:
            forwarder(node)
        start("camera", nsx("CAM-ENTREE", sys.executable, "-B", str(RUN / "cam_camera.py"), F["camera"],
                            f"http://{ip_only(ADDR['NVR']['ip'])}:{CAM.PORT}/images/{CAM.CAMERA}", CAM.CAMERA, camera_images(live),
                            IT.IMAGE_INTERVAL_S, RUN / "camera_images"))
        time.sleep(2 * PARK.PERIOD_S)
        routes_snapshot()
        for h, tb in (("R-EDGE", "nat"), ("DSW-1", "filter")):
            TABLES[(h, tb)] = run(nsx(h, "iptables-save", "-t", tb)).stdout
        gt["configuration_reference"] = FP.config_snapshot()
        gt["chronometre"]["mise_en_place_s"] = round(time.monotonic() - t, 1)
        errors = []
        if live is not None:
            errors += live(window=window, apply=apply, off=off, fault=fault, gt=gt, save=save, out=out)
            labels = []
        for i, lab in enumerate(labels, 1):
            win = f"w{i:02d}"
            w = {"fenetre": win, "label": lab, "scenario": sid if lab != "sain" else None}
            if lab == "panne":
                apply(fault["inject"], "injection")
                off.update(fault["off"])
                time.sleep(SETTLE_S)
            elif lab == "retabli":
                apply(fault["restore"], "retablissement")
                off.clear()
                time.sleep(SETTLE_S)
                snap = FP.config_snapshot()
                w["configuration_retablie"] = snap == gt["configuration_reference"]
                if not w["configuration_retablie"]:
                    w["ecarts_configuration"] = sorted(k for k in snap if snap[k] != gt["configuration_reference"][k])
            w["t_debut"], w["t_debut_mono"] = time.time(), time.monotonic()
            errs, (w["t_fin"], w["t_fin_mono"]) = window(win)
            errors += errs
            gt["fenetres"].append(w)
            save()
        time.sleep(GRACE_S + 0.5)                                 # the last lines and polls reach the collector
        gt["erreurs"] = errors
        rc = 0 if not errors else 1
    finally:
        t = time.monotonic()
        for name in list(procs):
            stop(name)
        IT.down(cmdlog)
        extra_down()
        gt["propre_apres"] = leftovers()
        gt["chronometre"]["demontage_s"] = round(time.monotonic() - t, 1)
        gt["chronometre"]["essai_s"] = round(time.monotonic() - t_start, 1)
        gt["chronometre"]["horloge"] = "time.monotonic (durées) ; time.time (horodatages communs aux processus)"
        save()
        (out / "commandes.json").write_text(json.dumps(cmdlog, indent=1, ensure_ascii=False), encoding="utf-8")
        for p in (M / "camera" / "nvr_stockage").rglob("*.png") if (M / "camera" / "nvr_stockage").exists() else []:
            p.unlink()
        for p in (M / "camera").glob("pc-sec_image_*.png"):
            p.unlink()
    return rc if IT.is_clean(gt["propre_apres"]) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", choices=["plan", "essai", "down"])
    ap.add_argument("scenario", nargs="?")
    ap.add_argument("--profil", choices=PROFILES, default="bas")
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    if a.action == "plan":
        print(json.dumps(injection(a.scenario), indent=1, ensure_ascii=False)); return 0
    if a.action == "down":
        IT.down(); extra_down(); return 0 if IT.is_clean(leftovers()) else 1
    return essai(a.scenario, a.profil, a.out)


if __name__ == "__main__":
    sys.exit(main())
