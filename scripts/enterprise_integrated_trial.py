#!/usr/bin/env python3
"""SmartMall Enterprise, first integrated healthy-operation trial: the four validated usages on ONE topology, at once.

Reuses the four validated trials (payment 2471f77, camera 67fe39d, parking 12d4c53, Wi-Fi 996c133): their plans,
their embedded programs (till, payment service, camera, NVR, PC-SEC viewer, IOT-GW controller, PC-SEC listener and
command, DHCP client handler, Web servers and client, dnsmasq command lines) and their analyses. What is new here
is one shared instance of topology v1 for all of them (one DSW-1 routing every SVI, one SW-SEC, one SW-SRV, one
R-EDGE NAT, one SRV-EXTERNAL serving both the payment service and the external test site) and a common time window:

    background  CAM-ENTREE sends an image to the NVR every 0.5 s; IOT-GW publishes the barrier position every 2 s
    + 1.0 s     GUEST-1 and STAFF-1 start without an address and ask DHCP (in parallel), then DNS and the external page
    + 4.0 s     PC-SEC asks the NVR for the latest image of CAM-ENTREE (while images keep arriving)
    + 4.5 s     PC-SEC sends a remote command to the barrier (acknowledgement, then position from the sensor)
    + 5.0 s     POS-A sends a test payment to SRV-EXTERNAL through the R-EDGE NAT
    then        STAFF-1 gets the intranet page; GUEST-1 asks for the same page and is refused by DSW-1

All links stay up (healthy reference): the parking trial's "network unavailable" case is not part of it.
Namespaces and bridges are named with the prefix "smi"; nothing else on the machine is touched.

Usage (root, on the experiment VM; see docs/enterprise_study/HEALTHY_OPERATION_TRIAL_INTEGRATED.md):
    sudo python3 -B scripts/enterprise_integrated_trial.py preflight
    sudo python3 -B scripts/enterprise_integrated_trial.py trial --out <dir>
    sudo python3 -B scripts/enterprise_integrated_trial.py down
    sudo python3 -B scripts/enterprise_integrated_trial.py check-clean
    python3 scripts/enterprise_integrated_trial.py plan           # every command, no root, no change
    python3 scripts/enterprise_integrated_trial.py divergences    # what differs between the four validated scripts
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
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
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


PAY = _load("smi_payment", "enterprise_payment_trial.py")
CAM = _load("smi_camera", "enterprise_camera_trial.py")
PARK = _load("smi_parking", "enterprise_parking_trial.py")
WIFI = _load("smi_wifi", "enterprise_wifi_trial.py")
TRIALS = {"paiement": PAY, "camera": CAM, "parking": PARK, "wifi": WIFI}

PREFIX = "smi"
OTHER_PREFIXES = ("sme", "smc", "smp", "smw")
RUN = Path("/run/smi_integre")
ETC_NETNS = Path("/etc/netns")
NATIVE = 999
IMAGES, IMAGE_INTERVAL_S = 30, 0.5             # T: a 15 s camera stream, the background of the window
START = {"wifi": 1.0, "consultation": 4.0, "commande": 4.5, "paiement": 5.0}   # T: offsets in the window (s)

# --------------------------------------------------------------------------------------------- plan
# Addresses: every value comes from one of the four validated trials (no new address).
ADDR = {
    "POS-A": PAY.ADDR["POS-A"], "SRV-EXTERNAL": PAY.ADDR["SRV-EXTERNAL"],
    "CAM-ENTREE": CAM.ADDR["CAM-ENTREE"], "NVR": CAM.ADDR["NVR"], "PC-SEC": CAM.ADDR["PC-SEC"],
    "IOT-GW": PARK.ADDR["IOT-GW"], "SRV-APP": WIFI.ADDR["SRV-APP"], "SRV-INFRA": WIFI.ADDR["SRV-INFRA"],
    "R-EDGE.gi01": PAY.ADDR["R-EDGE.gi01"], "R-EDGE.wan": PAY.ADDR["R-EDGE.wan"], "R-ISP.cust": PAY.ADDR["R-ISP.cust"],
    "R-ISP.srv": PAY.ADDR["R-ISP.srv"], "DSW-1.gi01": PAY.ADDR["DSW-1.gi01"],
}
SVI = {31: PAY.ADDR["DSW-1.svi31"]["ip"], 50: WIFI.ADDR["DSW-1.svi50"]["ip"], 55: WIFI.ADDR["DSW-1.svi55"]["ip"],
       60: WIFI.ADDR["DSW-1.svi60"]["ip"], 70: PARK.ADDR["DSW-1.svi70"]["ip"], 80: CAM.ADDR["DSW-1.svi80"]["ip"],
       81: CAM.ADDR["DSW-1.svi81"]["ip"]}
# Provisional choice (Wi-Fi trial C-02): SRV-INFRA alone is translated too, so that its DNS forwarding can go out.
NAT_SOURCES, NAT_EXTRA, NAT_TO = PAY.NAT_SOURCES, WIFI.NAT_EXTRA, PAY.NAT_TO
assert WIFI.NAT_SOURCES == PAY.NAT_SOURCES and WIFI.NAT_TO == PAY.NAT_TO

NS = {h: f"{PREFIX}-{s}" for h, s in (("POS-A", "posa"), ("CAM-ENTREE", "cam"), ("PC-SEC", "pcsec"), ("NVR", "nvr"),
                                      ("IOT-GW", "iotgw"), ("GUEST-1", "guest1"), ("STAFF-1", "staff1"), ("SRV-INFRA", "infra"),
                                      ("SRV-APP", "app"), ("DSW-1", "dsw1"), ("R-EDGE", "redge"), ("R-ISP", "risp"),
                                      ("SRV-EXTERNAL", "ext"))}
BR = {s: f"{PREFIX}-{n}" for s, n in (("SW-COM-N", "swcomn"), ("SW-SEC", "swsec"), ("SW-IOT", "swiot"), ("SW-SRV", "swsrv"),
                                      ("SW-WIFI", "swwifi"), ("SW-ADM", "swadm"), ("AP-GUEST-A", "apga"), ("AP-STAFF", "apst"),
                                      ("DSW-1", "dsw1"))}
trunk = lambda *v: ["vlan_mode=native-untagged", f"tag={NATIVE}", "trunks=" + ",".join(map(str, (NATIVE, *v)))]
TRUNKS = {"SW-COM-N": trunk(31), "SW-SEC": trunk(80, 81), "SW-IOT": trunk(70), "SW-SRV": trunk(60, 80),
          "SW-WIFI": trunk(50), "SW-ADM": trunk(55)}
ns_, br_ = (lambda h: ("ns", NS[h])), (lambda s, *o: ("br", BR[s], list(o)))
VETH = [
    ("posa-eth0", ns_("POS-A"), "swn-p1", br_("SW-COM-N", "tag=31"), "ACC-POS-A"),
    ("swn-up1", br_("SW-COM-N", *TRUNKS["SW-COM-N"]), "d1-dn1", br_("DSW-1", *TRUNKS["SW-COM-N"]), "UP1-SW-COM-N"),
    ("cam-eth0", ns_("CAM-ENTREE"), "ssec-p1", br_("SW-SEC", "tag=80"), "ACC-CAM-ENTREE"),
    ("pcsec-eth0", ns_("PC-SEC"), "ssec-p2", br_("SW-SEC", "tag=81"), "ACC-PC-SEC"),
    ("ssec-up1", br_("SW-SEC", *TRUNKS["SW-SEC"]), "d1-dsec", br_("DSW-1", *TRUNKS["SW-SEC"]), "UP1-SW-SEC"),
    ("iotgw-eth0", ns_("IOT-GW"), "siot-p1", br_("SW-IOT", "tag=70"), "ACC-IOT-GW"),
    ("d1-diot", br_("DSW-1", *TRUNKS["SW-IOT"]), "siot-up1", br_("SW-IOT", *TRUNKS["SW-IOT"]), "UP1-SW-IOT"),
    ("infra-eth0", ns_("SRV-INFRA"), "ssrv-p1", br_("SW-SRV", "tag=60"), "ACC-SRV-INFRA"),
    ("app-eth0", ns_("SRV-APP"), "ssrv-p2", br_("SW-SRV", "tag=60"), "ACC-SRV-APP"),
    ("nvr-eth0", ns_("NVR"), "ssrv-p3", br_("SW-SRV", "tag=80"), "ACC-NVR"),           # ssrv-p1 in the camera trial
    ("ssrv-up1", br_("SW-SRV", *TRUNKS["SW-SRV"]), "d1-dsrv", br_("DSW-1", *TRUNKS["SW-SRV"]), "UP1-SW-SRV"),
    ("guest1-eth0", ns_("GUEST-1"), "apga-p1", br_("AP-GUEST-A"), None),
    ("apga-up", br_("AP-GUEST-A"), "swwf-p1", br_("SW-WIFI", "tag=50"), "ACC-AP-GUEST-A"),
    ("swwf-up1", br_("SW-WIFI", *TRUNKS["SW-WIFI"]), "d1-dwifi", br_("DSW-1", *TRUNKS["SW-WIFI"]), "UP1-SW-WIFI"),
    ("staff1-eth0", ns_("STAFF-1"), "apst-p1", br_("AP-STAFF"), None),
    ("apst-up", br_("AP-STAFF"), "sadm-p1", br_("SW-ADM", "tag=55"), "ACC-AP-STAFF"),
    ("sadm-up1", br_("SW-ADM", *TRUNKS["SW-ADM"]), "d1-dadm", br_("DSW-1", *TRUNKS["SW-ADM"]), "UP1-SW-ADM"),
    *[(f"d1-svi{v}", ns_("DSW-1"), f"d1-svi{v}b", br_("DSW-1", f"tag={v}"), None) for v in SVI],
    ("d1-gi01", ns_("DSW-1"), "re-gi01", ns_("R-EDGE"), "EDGE-1"),
    ("re-wan", ns_("R-EDGE"), "isp-cust", ns_("R-ISP"), "WAN"),
    ("isp-srv", ns_("R-ISP"), "srv-eth0", ns_("SRV-EXTERNAL"), "EXT"),
]
HOSTS = {"POS-A": "posa-eth0", "CAM-ENTREE": "cam-eth0", "PC-SEC": "pcsec-eth0", "NVR": "nvr-eth0", "IOT-GW": "iotgw-eth0",
         "SRV-INFRA": "infra-eth0", "SRV-APP": "app-eth0", "SRV-EXTERNAL": "srv-eth0"}
# Capture points: (id, namespace or None, interface, what it shows). All captures run for the whole trial, unfiltered.
CAPTURES = [
    ("C1", None, "swn-p1", "accès POS-A"), ("C2", None, "swn-up1", "uplink SW-COM-N → DSW-1 (VLAN 31)"),
    ("V1", None, "ssec-p1", "accès CAM-ENTREE"), ("V2", None, "ssec-p2", "accès PC-SEC"),
    ("V3", None, "ssec-up1", "uplink SW-SEC → DSW-1 (VLAN 80 et 81)"),
    ("I1", None, "siot-up1", "uplink DSW-1 → SW-IOT (VLAN 70)"), ("I2", None, "siot-p1", "accès IOT-GW"),
    ("S1", None, "ssrv-p1", "accès SRV-INFRA"), ("S2", None, "ssrv-p2", "accès SRV-APP"), ("S3", None, "ssrv-p3", "accès NVR"),
    ("S4", None, "ssrv-up1", "uplink DSW-1 → SW-SRV (VLAN 60 et 80)"),
    ("W1", None, "apga-p1", "GUEST-1 → AP-GUEST-A"), ("W2", None, "swwf-up1", "uplink SW-WIFI → DSW-1 (VLAN 50)"),
    ("W3", None, "apst-p1", "STAFF-1 → AP-STAFF"), ("W4", None, "sadm-up1", "uplink SW-ADM → DSW-1 (VLAN 55)"),
    ("E1", "R-EDGE", "re-gi01", "DSW-1 → R-EDGE, avant traduction"), ("E2", "R-EDGE", "re-wan", "R-EDGE → R-ISP, après traduction"),
    ("E3", "SRV-EXTERNAL", "srv-eth0", "arrivée chez SRV-EXTERNAL"),
]
# Which integrated capture plays which point of each validated trial's analysis.
MAP = {"paiement": {"P1": "C1", "P2": "C2", "P3": "E1", "P4": "E2", "P5": "E3"},
       "camera": {"P1": "V1", "P2": "V2", "P3": "V3", "P4": "S4", "P5": "S3"},
       "parking": {"P1": "V2", "P2": "V3", "P3": "I1", "P4": "I2"},
       "wifi": {"P1": "W1", "P2": "W2", "P3": "W3", "P4": "W4", "P5": "S1", "P6": "S2", "P7": "E2"}}
FILTERS = {"paiement": "tcp port 80 or (vlan and tcp port 80)", "camera": f"tcp port {CAM.PORT} or (vlan and tcp port {CAM.PORT})"}


def ip_only(cidr: str) -> str:
    return cidr.split("/")[0]


def _bind_wifi() -> None:
    """The Wi-Fi trial's command builders read its module globals: point them at this trial's namespaces."""
    for h in ("GUEST-1", "STAFF-1", "SRV-INFRA", "SRV-APP", "DSW-1", "R-EDGE", "R-ISP", "SRV-EXTERNAL"):
        WIFI.NS[h] = NS[h]
    for c in WIFI.CLIENTS:
        WIFI.CLIENTS[c]["ns"] = NS[c]
    WIFI.RUN = RUN / "wifi"


_bind_wifi()


def up_commands() -> list[list[str]]:
    """Ordered commands (argv lists) that build the shared topology. Pure: used by `plan`, `trial` and the tests."""
    c: list[list[str]] = []
    nsx = lambda ns, *a: ["ip", "netns", "exec", ns, *a]
    for ns in NS.values():
        c += [["ip", "netns", "add", ns], nsx(ns, "ip", "link", "set", "lo", "up"),
              nsx(ns, "sysctl", "-q", "-w", "net.ipv6.conf.all.disable_ipv6=1"),
              nsx(ns, "sysctl", "-q", "-w", "net.ipv6.conf.default.disable_ipv6=1")]
    for a, wa, b, wb, _ in VETH:
        c.append(["ip", "link", "add", a, "type", "veth", "peer", "name", b])
    for a, wa, b, wb, _ in VETH:
        for name, where in ((a, wa), (b, wb)):
            if where[0] == "br":
                c.append(["sysctl", "-q", "-w", f"net.ipv6.conf.{name}.disable_ipv6=1"])
    for br in BR.values():
        tx = ["ovs-vsctl", "--timeout=10", "add-br", br, "--", "set", "bridge", br, "fail-mode=standalone",
              "stp_enable=false", "rstp_enable=false"]
        for a, wa, b, wb, _ in VETH:
            for name, where in ((a, wa), (b, wb)):
                if where[0] == "br" and where[1] == br:
                    tx += ["--", "add-port", br, name]
                    if where[2]:
                        tx += ["--", "set", "port", name, *where[2]]
        c.append(tx)
    for a, wa, b, wb, _ in VETH:
        for name, where in ((a, wa), (b, wb)):
            if where[0] == "ns":
                c += [["ip", "link", "set", name, "netns", where[1]], nsx(where[1], "ip", "link", "set", name, "up")]
            else:
                c.append(["ip", "link", "set", name, "up"])
    for br in BR.values():
        c += [["sysctl", "-q", "-w", f"net.ipv6.conf.{br}.disable_ipv6=1"], ["ip", "link", "set", br, "up"]]
    for host, dev in HOSTS.items():               # GUEST-1 and STAFF-1: no address, DHCP gives it
        c.append(nsx(NS[host], "ip", "addr", "add", ADDR[host]["ip"], "dev", dev))
        c.append(nsx(NS[host], "ip", "route", "add", "default", "via", ADDR[host]["gw"]))
    for v, addrs in SVI.items():
        for a in addrs:                            # .2 first: primary address (giaddr of the relay, source of ICMP)
            c.append(nsx(NS["DSW-1"], "ip", "addr", "add", a, "dev", f"d1-svi{v}"))
    c.append(nsx(NS["DSW-1"], "ip", "addr", "add", ADDR["DSW-1.gi01"]["ip"], "dev", "d1-gi01"))
    c.append(nsx(NS["DSW-1"], "ip", "route", "add", "default", "via", ip_only(ADDR["R-EDGE.gi01"]["ip"])))
    c.append(nsx(NS["R-EDGE"], "ip", "addr", "add", ADDR["R-EDGE.gi01"]["ip"], "dev", "re-gi01"))
    c.append(nsx(NS["R-EDGE"], "ip", "addr", "add", ADDR["R-EDGE.wan"]["ip"], "dev", "re-wan"))
    c.append(nsx(NS["R-EDGE"], "ip", "route", "add", "10.20.0.0/16", "via", ip_only(ADDR["DSW-1.gi01"]["ip"])))
    c.append(nsx(NS["R-EDGE"], "ip", "route", "add", "default", "via", ip_only(ADDR["R-ISP.cust"]["ip"])))
    c.append(nsx(NS["R-ISP"], "ip", "addr", "add", ADDR["R-ISP.cust"]["ip"], "dev", "isp-cust"))
    c.append(nsx(NS["R-ISP"], "ip", "addr", "add", ADDR["R-ISP.srv"]["ip"], "dev", "isp-srv"))
    for r in ("DSW-1", "R-EDGE", "R-ISP"):
        c.append(nsx(NS[r], "sysctl", "-q", "-w", "net.ipv4.ip_forward=1"))
    for src in NAT_SOURCES + NAT_EXTRA:
        c.append(nsx(NS["R-EDGE"], "iptables", "-t", "nat", "-A", "POSTROUTING", "-o", "re-wan", "-s", src,
                     "-j", "SNAT", "--to-source", NAT_TO))
    c += WIFI.acl_commands()                       # the Wi-Fi access rules, the only filtering of v1 emulated so far
    return c


def down_commands() -> list[list[str]]:
    c = [["ovs-vsctl", "--timeout=10", *sum((["--", "--if-exists", "del-br", b] for b in BR.values()), [])]]
    c += [["ip", "netns", "delete", ns] for ns in NS.values()]
    c += [["ip", "link", "delete", a] for a, *_ in VETH]
    return c


def external_http_code() -> str:
    """SRV-EXTERNAL serves both the payment service (POST, payment trial) and the external test site (GET, Wi-Fi
    trial) on port 80: one server built from the two validated programs, each handler unchanged."""
    def sub(s, a, b):
        assert s.count(a) >= 1, a
        return s.replace(a, b)
    pay = sub(sub(sub(PAY.SERVICE_CODE, "LOG = sys.argv[1]\n", "PAY_LOG = sys.argv[1]\n"), "open(LOG,", "open(PAY_LOG,"), "class H(", "class PayH(")
    web = sub(sub(sub(WIFI.HTTP_CODE, "LOG, PORT, TITLE, MARK = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]",
                      "WEB_LOG, PORT, TITLE, MARK = sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5]"),
                  "open(LOG,", "open(WEB_LOG,"), "class H(", "class WebH(")
    pay, web = pay.rsplit("HTTPServer((", 1)[0], web.rsplit("HTTPServer((", 1)[0]
    return (pay + web + "from http.server import ThreadingHTTPServer\nclass H(PayH, WebH): pass\n"
            "ThreadingHTTPServer((\"0.0.0.0\", PORT), H).serve_forever()\n")


# --------------------------------------------------------------------------------------------- divergences (pure)
def survey(mod) -> dict:
    """What one validated script builds, read from its own plan: addresses, routes, NAT, filtering, ports, IPv6."""
    up = mod.up_commands()
    inv = {v: k for k, v in mod.NS.items()}
    binv = {v: k for k, v in mod.BR.items()}
    out = {"adresses": {}, "routes": {}, "nat": [], "filtrage": [], "ports": {}, "trunks": {}, "ipv6_coupe": False}
    for argv in up:
        s = " ".join(argv)
        host = inv.get(argv[3]) if argv[:3] == ["ip", "netns", "exec"] else None
        if " ip addr add " in s:
            out["adresses"].setdefault(f"{host}:{argv[-1]}", []).append(argv[-3])
        elif " ip route add " in s:
            out["routes"].setdefault(host, []).append(" ".join(argv[argv.index("add") + 1:]))
        elif "-t nat" in s:
            out["nat"].append(argv[argv.index("-s") + 1])
        elif " iptables " in s:
            out["filtrage"].append(" ".join(argv[4:]))
        elif "disable_ipv6=1" in s:
            out["ipv6_coupe"] = True
    for a, wa, b, wb, link in mod.VETH:
        for name, where, other, owhere in ((a, wa, b, wb), (b, wb, a, wa)):
            if where[0] == "br":
                peer = inv.get(owhere[1]) if owhere[0] == "ns" else binv.get(owhere[1])
                out["ports"][name] = {"switch": binv.get(where[1]), "vers": peer, "options": where[2]}
                t = next((o for o in where[2] if o.startswith("trunks=")), None)
                if t:
                    out["trunks"].setdefault(binv.get(where[1]), set()).add(t.split("=")[1])
    out["trunks"] = {k: sorted(v) for k, v in out["trunks"].items()}
    return out


def divergences() -> dict:
    # Pristine copies: this module points the loaded Wi-Fi trial at its own namespaces (_bind_wifi).
    pristine = {k: _load(f"smi_survey_{k}", f.__file__.split("/")[-1].split("\\")[-1]) for k, f in TRIALS.items()}
    s = {k: survey(m) for k, m in pristine.items()}
    rows = []
    hosts = {}
    for k, v in s.items():
        for key, a in v["adresses"].items():
            hosts.setdefault(key, {})[k] = a
    for h, per in sorted(hosts.items()):
        if len(per) > 1:
            same = len({json.dumps(v) for v in per.values()}) == 1
            rows.append({"sujet": "adressage", "objet": h, "identique": same, "par_essai": per})
    svis = {k: sorted(key.split(":")[1] for key in v["adresses"] if key.startswith("DSW-1:d1-svi")) for k, v in s.items()}
    rows.append({"sujet": "routage", "objet": "DSW-1 : SVI construites", "par_essai": svis})
    rows.append({"sujet": "routage", "objet": "DSW-1 : route par défaut vers R-EDGE",
                 "par_essai": {k: [r for r in v["routes"].get("DSW-1", []) if r.startswith("default")] for k, v in s.items()}})
    rows.append({"sujet": "NAT", "objet": "R-EDGE : sources traduites", "par_essai": {k: v["nat"] for k, v in s.items()}})
    rows.append({"sujet": "filtrage", "objet": "DSW-1 : règles d'accès", "par_essai": {k: len(v["filtrage"]) for k, v in s.items()}})
    rows.append({"sujet": "commutation", "objet": "trunks des uplinks", "par_essai": {k: v["trunks"] for k, v in s.items()}})
    used = {}
    for k, v in s.items():
        for name, p in v["ports"].items():
            used.setdefault(name, {})[k] = f"{p['switch']} → {p['vers']}"
    rows.append({"sujet": "commutation", "objet": "même nom de port, raccordement différent",
                 "par_essai": {n: per for n, per in sorted(used.items()) if len(set(per.values())) > 1}})
    rows.append({"sujet": "services", "objet": "SRV-EXTERNAL 203.0.113.10:80",
                 "par_essai": {"paiement": f"POST /paiement (port {PAY.SERVICE_PORT})", "wifi": f"GET {WIFI.EXTERNAL['path']} (port 80) et DNS 53"}})
    rows.append({"sujet": "IPv6", "objet": "désactivé sur les interfaces de l'essai", "par_essai": {k: v["ipv6_coupe"] for k, v in s.items()}})
    return {"releve": rows}


# --------------------------------------------------------------------------------------------- execution
def run(argv, log=None, check=True, timeout=20, env=None):
    p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=env)
    if log is not None:
        log.append({"argv": argv, "rc": p.returncode, "out": p.stdout.strip()[-2000:], "err": p.stderr.strip()[-2000:]})
    if check and p.returncode != 0:
        raise RuntimeError(f"command failed ({p.returncode}): {' '.join(argv)}\n{p.stderr}")
    return p


def ovs_pid():
    for f in ("/var/run/openvswitch/ovs-vswitchd.pid", "/run/openvswitch/ovs-vswitchd.pid"):
        if os.path.exists(f):
            return Path(f).read_text().strip()
    return None


def preflight() -> dict:
    tools = {t: shutil.which(t) for t in ("ip", "ovs-vsctl", "tcpdump", "python3", "ss", "ping", "iptables", "dnsmasq", "busybox", "dig")}
    res = {"tools": tools, "euid": os.geteuid() if hasattr(os, "geteuid") else None, "ovs_pid": ovs_pid(),
           "kernel": os.uname().release if hasattr(os, "uname") else None}
    res["ovs"] = bool(tools["ovs-vsctl"]) and run(["ovs-vsctl", "--timeout=5", "show"], check=False).returncode == 0
    res["udhcpc"] = bool(tools["busybox"]) and "udhcpc" in run(["busybox", "--list"], check=False).stdout.split()
    res["missing"] = [t for t, p in tools.items() if not p] + ([] if res["udhcpc"] else ["busybox udhcpc"])
    res["ok"] = not res["missing"] and res["ovs"] and res["euid"] == 0
    return res


def leftovers() -> dict:
    prefixes = (PREFIX, *OTHER_PREFIXES)
    ns = run(["ip", "netns", "list"], check=False).stdout
    brs = run(["ovs-vsctl", "--timeout=5", "list-br"], check=False).stdout.split()
    links = run(["ip", "-br", "link"], check=False).stdout
    names = {n for a, _, b, _, _ in VETH for n in (a, b)}
    keys = ("smi_integre", "smw_wifi", "smp_parking_", "smc_camera_", "sme_payment_")
    return {"netns": [l.split()[0] for l in ns.splitlines() if l.split() and l.split()[0].split("-")[0] in prefixes],
            "bridges": [b for b in brs if b.split("-")[0] in prefixes],
            "links": [l.split()[0].split("@")[0] for l in links.splitlines() if l.split() and l.split()[0].split("@")[0] in names],
            "processes": [l for l in run(["ps", "-eo", "pid,args"], check=False).stdout.splitlines()
                          if any(k in l for k in keys) and "ps -eo" not in l],
            "etc_netns": sorted(p.name for p in ETC_NETNS.glob("sm?-*")) if ETC_NETNS.exists() else []}


def is_clean(lo: dict) -> bool:
    return not any(lo.values())


def down(log=None) -> None:
    for pidf in list(RUN.rglob("*.pid")) if RUN.exists() else []:
        try:
            os.kill(int(pidf.read_text().strip()), signal.SIGTERM)
        except (ProcessLookupError, ValueError, OSError):
            pass
    for argv in down_commands():
        run(argv, log, check=False)
    for d in ETC_NETNS.glob(f"{PREFIX}-*") if ETC_NETNS.exists() else []:
        shutil.rmtree(d, ignore_errors=True)
    if ETC_NETNS.exists() and not any(ETC_NETNS.iterdir()):
        ETC_NETNS.rmdir()
    shutil.rmtree(RUN, ignore_errors=True)


# --------------------------------------------------------------------------------------------- analysis (pure)
def _ts(iso: str) -> float:
    return dt.datetime.fromisoformat(iso).timestamp()


def camera_verdict(camlog, nvrlog, pclog, stored, caps, macs) -> dict:
    """Camera usage while the stream goes on: the image PC-SEC gets is the latest one recorded when the NVR serves it.
    Path checks reuse the camera trial's capture reading (packets, flow)."""
    cam_ip, nvr_ip, sec_ip = (ip_only(ADDR[h]["ip"]) for h in ("CAM-ENTREE", "NVR", "PC-SEC"))
    produced = {e["sequence"]: e for e in camlog if e.get("evenement") == "image_produite"}
    sent = {e["sequence"]: e for e in camlog if e.get("evenement") == "image_envoyee"}
    recorded = {e["sequence"]: e for e in nvrlog if e.get("evenement") == "image_enregistree" and e.get("camera") == CAM.CAMERA}
    served = next((e for e in nvrlog if e.get("evenement") == "consultation"), None)
    viewed = next((e for e in pclog if e.get("evenement") == "image_consultee"), None)
    seqs = list(range(1, IMAGES + 1))
    latest = max((s for s, r in recorded.items() if served and _ts(r["enregistre_a"]) <= _ts(served["horodatage"])), default=None)
    pk = {p: CAM.packets(caps.get(p, "")) for p in ("P1", "P2", "P3", "P4", "P5")}
    rec = {p: CAM.flow(pk[p], cam_ip, nvr_ip) for p in pk}
    con = {p: CAM.flow(pk[p], sec_ip, nvr_ip) for p in pk}
    checks = {
        "flux_complet": sorted(produced) == seqs and all(sent.get(s, {}).get("accuse_conforme") for s in seqs) and sorted(recorded) == seqs,
        "contenu_identique_camera_nvr_disque": all(s in stored and produced[s]["sha256"] == recorded[s]["sha256"] == stored[s] for s in seqs if s in produced and s in recorded) and len(stored) == IMAGES,
        "derniere_image_au_moment_de_la_demande": bool(viewed and served and latest and viewed["sequence"] == served["sequence_servie"] == latest),
        "contenu_consulte_identique": bool(viewed and latest and viewed["sha256"] == produced[latest]["sha256"] == recorded[latest]["sha256"]),
        "identite_lue_dans_l_image": bool(viewed and viewed["verification"]["identite_dans_l_image"]),
        "image_recente": bool(viewed and viewed["age_s"] <= CAM.FRESHNESS_S),
        "flux_continue_apres_la_consultation": bool(served and any(_ts(r["enregistre_a"]) > _ts(served["horodatage"]) for r in recorded.values())),
        "vlan80_sur_les_deux_uplinks": rec["P3"]["vlans_aller"] == [80] and rec["P4"]["vlans_aller"] == [80],
        "enregistrement_commute_sans_routage": rec["P4"]["smacs_aller"] == [macs.get("cam-eth0")] and rec["P5"]["ttls_aller"] == [64],
        "consultation_routee_81_vers_80_par_dsw1": con["P3"]["vlans_aller"] == [81] and con["P4"]["vlans_aller"] == [80]
                                                   and con["P4"]["smacs_aller"] == [macs.get("d1-svi80")] and con["P4"]["ttls_aller"] == [63],
        "memes_connexions_aux_points": bool(rec["P1"]["syn_seqs"]) and rec["P1"]["syn_seqs"] == rec["P3"]["syn_seqs"] == rec["P4"]["syn_seqs"] == rec["P5"]["syn_seqs"]
                                       and bool(con["P2"]["syn_seqs"]) and con["P2"]["syn_seqs"] == con["P3"]["syn_seqs"] == con["P4"]["syn_seqs"] == con["P5"]["syn_seqs"],
    }
    return {"ok": all(checks.values()), "checks": checks,
            "consultation": {"sequence": viewed and viewed["sequence"], "derniere_enregistree": latest, "age_s": viewed and viewed["age_s"],
                             "images_enregistrees": len(recorded)}}


PARKING_KEEP = ("recue_hors_coupure", "position_connue_a_jour_avant_la_commande", "position_connue_a_jour_en_fin_d_essai",
                "transport_routee_70_vers_81")


def parking_verdict(gw, pcsec, journal, caps, macs) -> dict:
    """The parking trial's own analysis, of which the remote command case and the periodic position apply here
    (the network-cut and refused-badge cases are not part of a healthy reference with links up)."""
    full = PARK.analyze(gw, pcsec, journal, caps, macs)
    rx = [e for e in pcsec if e.get("evenement") == "position_periodique_recue"]
    seqs = [e["seq"] for e in rx]
    periodic = {k: full["cases"]["retour_periodique"][k] for k in PARKING_KEEP}
    periodic["aucun_rapport_perdu"] = bool(seqs) and seqs == list(range(seqs[0], seqs[0] + len(seqs)))
    cases = {"commande_distante": full["cases"]["cas_3_commande_distante"], "retour_periodique": periodic}
    ok = all(all(c.values()) for c in cases.values()) and all(x["commande"] and x["accuse_et_position"] for x in full["passages"])
    return {"ok": ok, "cases": cases, "passages": full["passages"], "commande": full["timeline"]["cas_3"],
            "rapports_recus": len(rx), "ages_reception_s": [e["age_s"] for e in rx]}


def activity(logs: dict) -> dict:
    """Interval of each usage and of each punctual action, from the logs (shared clock of the VM)."""
    t = lambda e: _ts(e["horodatage"])
    ev = lambda lst, name: [e for e in lst if e.get("evenement") == name]
    cam, nvr, pcc = logs["camera"], logs["nvr"], logs["pcsec_camera"]
    rec = sorted(t(e) for e in ev(nvr, "image_enregistree"))
    per = sorted(t(e) for e in ev(logs["pcsec_parking"], "position_periodique_recue"))
    till, pk = logs["till"], logs["pcsec_parking"]
    wj = logs["wifi_journal"]
    one = lambda lst, name: (ev(lst, name) or [None])[0]
    acts = {
        "paiement": (one(till, "demande_envoyee"), one(till, "reponse_recue")),
        "consultation": (one(pcc, "demande_derniere_image"), one(pcc, "image_consultee")),
        "commande": (one(pk, "commande_envoyee"), one(pk, "verification")),
    }
    acts = {k: (t(a), t(b)) for k, (a, b) in acts.items() if a and b}
    for e in wj:
        if e.get("evenement") == "dhcp":
            acts[f"bail_{e['client']}"] = (e["t_debut"], e["t_fin"])
        if e.get("evenement") == "http" and e.get("cible") == "intranet":
            acts[f"intranet_{e['client']}"] = (e["t_debut"], e["t_fin"])
    wifi_t = [e["t_debut"] for e in wj if "t_debut" in e] + [e["t_fin"] for e in wj if "t_fin" in e]
    usages = {"camera": (min(t(e) for e in ev(cam, "image_produite")), rec[-1]) if rec and ev(cam, "image_produite") else None,
              "parking": acts.get("commande"), "paiement": acts.get("paiement"),
              "wifi": (min(wifi_t), max(wifi_t)) if wifi_t else None}
    return {"usages": usages, "actions": acts, "images": rec, "positions": per}


def simultaneity(logs: dict, caps_full: dict) -> dict:
    a = activity(logs)
    u = a["usages"]
    ok_u = all(u.values())
    lo = max(v[0] for v in u.values()) if ok_u else None
    hi = min(v[1] for v in u.values()) if ok_u else None
    near = lambda xs, t0, t1: [x for x in xs if t0 <= x <= t1]
    brackets = {}
    for name, (s, e) in sorted(a["actions"].items()):
        brackets[name] = {
            "image_avant": bool(near(a["images"], s - 1.0, s)), "image_apres": bool(near(a["images"], e, e + 1.0)),
            "position_avant": bool(near(a["positions"], s - PARK.FRESH_S, s)), "position_apres": bool(near(a["positions"], e, e + PARK.FRESH_S)),
        }
    # On the wire, around the common instant: packets of the four usages in the same 2-second span.
    wire = {}
    if lo is not None:
        w0, w1 = (lo + hi) / 2 - 1.0, (lo + hi) / 2 + 1.0
        pk = {p: WIFI.packets(caps_full.get(p, "")) for p in ("V3", "I1", "C2", "W2", "W4")}
        inwin = lambda p, f: sum(1 for x in pk[p] if w0 <= x["ts"] <= w1 and f(x))
        wire = {"fenetre": [w0, w1],
                "camera_V3": inwin("V3", lambda x: CAM.PORT in (x["sport"], x["dport"])),
                "parking_I1": inwin("I1", lambda x: PARK.POS_PORT in (x["sport"], x["dport"]) or PARK.CMD_PORT in (x["sport"], x["dport"])),
                "paiement_C2": inwin("C2", lambda x: 80 in (x["sport"], x["dport"])),
                "wifi_W2_W4": inwin("W2", lambda x: x["vlan"] == 50 and x["proto"] is not None) + inwin("W4", lambda x: x["vlan"] == 55 and x["proto"] is not None)}
    checks = {
        "instant_commun_aux_quatre_usages": ok_u and hi > lo,
        "actions_pendant_les_flux_de_fond": bool(brackets) and all(all(b.values()) for b in brackets.values()),
        "quatre_usages_sur_le_fil_dans_les_memes_2_s": bool(wire) and all(v > 0 for k, v in wire.items() if k != "fenetre"),
    }
    return {"ok": all(checks.values()), "checks": checks, "intervalle_commun": [lo, hi], "usages": u, "actions": a["actions"],
            "encadrement": brackets, "sur_le_fil": wire}


def chronology(logs: dict, t0: float) -> list[dict]:
    """A common timeline of the main events of the four usages, in seconds from the start of the window."""
    rows = []
    add = lambda t, usage, what: rows.append({"t_s": round(t - t0, 3), "usage": usage, "evenement": what})
    for e in logs["nvr"]:
        if e.get("evenement") == "image_enregistree":
            add(_ts(e["horodatage"]), "caméra", f"image {e['sequence']:03d} enregistrée par le NVR")
        if e.get("evenement") == "consultation":
            add(_ts(e["horodatage"]), "caméra", f"NVR sert l'image {e['sequence_servie']:03d} à PC-SEC")
    for e in logs["pcsec_camera"]:
        if e.get("evenement") in ("demande_derniere_image", "image_consultee"):
            add(_ts(e["horodatage"]), "caméra", {"demande_derniere_image": "PC-SEC demande la dernière image",
                                                 "image_consultee": f"PC-SEC affiche l'image {e.get('sequence')} (âge {e.get('age_s')} s)"}[e["evenement"]])
    for e in logs["pcsec_parking"]:
        k = e.get("evenement")
        if k == "position_periodique_recue":
            add(_ts(e["horodatage"]), "parking", f"position périodique n° {e['seq']} reçue ({e['position']})")
        elif k in ("commande_envoyee", "accuse_recu", "position_recue"):
            add(_ts(e["horodatage"]), "parking", {"commande_envoyee": "PC-SEC envoie la commande", "accuse_recu": "Commande reçue (accusé)",
                                                  "position_recue": "Ouverture confirmée par le capteur"}[k])
    for e in logs["till"]:
        if e.get("evenement") in ("demande_envoyee", "reponse_recue"):
            add(_ts(e["horodatage"]), "paiement", "POS-A envoie le paiement" if e["evenement"] == "demande_envoyee" else e.get("etat", "réponse"))
    for e in logs["wifi_journal"]:
        k = e.get("evenement")
        if k == "dhcp":
            add(e["t_debut"], "wifi", f"{e['client']} démarre sans adresse, demande DHCP")
            ip = next((x.get("ip") for x in e.get("evenements_udhcpc", []) if x.get("event") == "bound"), None)
            add(e["t_fin"], "wifi", f"{e['client']} reçoit le bail {ip}")
        elif k == "dns":
            add(e["t_fin"], "wifi", f"{e['client']} résout {e['nom']} : {e.get('statut')} {' '.join(e.get('reponses') or [])}".strip())
        elif k == "http":
            res = f"statut {e['statut']}" if e.get("statut") else f"refusé ({e.get('errno')})"
            add(e["t_fin"], "wifi", f"{e['client']} demande la page {e['cible']} : {res}")
    return sorted(rows, key=lambda r: r["t_s"])


def analyze(logs: dict, caps_full: dict, caps_pay: dict, caps_cam: dict, stored: dict, nat: dict, ref: str, macs: dict) -> dict:
    """Verdict per usage (each by the analysis of its validated trial, or its adaptation), then simultaneity."""
    pick = lambda usage, src: {p: src.get(c, "") for p, c in MAP[usage].items()}
    pay = PAY.analyze(logs["till"], logs["service"], {p: caps_pay.get(c, "") for p, c in MAP["paiement"].items()}, nat, ref)
    cam = camera_verdict(logs["camera"], logs["nvr"], logs["pcsec_camera"], stored, {p: caps_cam.get(c, "") for p, c in MAP["camera"].items()}, macs)
    park = parking_verdict(logs["gw"], logs["pcsec_parking"], logs["parking_journal"], pick("parking", caps_full), macs)
    wifi = WIFI.analyze(logs["wifi_journal"], logs["wifi_logs"], pick("wifi", caps_full), macs)
    sim = simultaneity(logs, caps_full)
    usages = {"paiement": {"ok": pay["ok"], "checks": pay["checks"], "passages": pay["passages"]},
              "camera": cam, "parking": park, "wifi": {"ok": wifi["ok"], "cases": wifi["cases"], "observations": wifi["observations"]}}
    return {"ok": all(v["ok"] for v in usages.values()) and sim["ok"], "usages": usages, "simultaneite": sim}


# --------------------------------------------------------------------------------------------- the trial
def trial(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    d = {k: out / k for k in ("paiement", "camera", "parking", "wifi", "captures")}
    cmdlog: list = []
    ref = PAY.new_ref().replace("TX-POSA-", "TX-POSA-INT-")
    meta = {"reference_paiement": ref, "images": IMAGES, "intervalle_images_s": IMAGE_INTERVAL_S, "depart_s": START,
            "nat": {"sources": NAT_SOURCES, "en_plus": NAT_EXTRA, "vers": NAT_TO}, "divergences": divergences(),
            "started_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "preflight": preflight()}
    if not meta["preflight"]["ok"]:
        (out / "trial.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False, default=list))
        print("preflight failed:", meta["preflight"]["missing"], file=sys.stderr)
        return 2
    meta["clean_before"] = leftovers()
    if not is_clean(meta["clean_before"]):
        print("environment not clean, run `down` first:", meta["clean_before"], file=sys.stderr)
        (out / "trial.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False, default=list))
        return 2
    for x in d.values():
        shutil.rmtree(x, ignore_errors=True); x.mkdir()
    F = {"journal": out / "deroulement.jsonl",
         "till": d["paiement"] / "caisse_POS-A.jsonl", "service": d["paiement"] / "service_SRV-EXTERNAL.jsonl",
         "camera": d["camera"] / "camera_CAM-ENTREE.jsonl", "nvr": d["camera"] / "nvr_NVR.jsonl",
         "pcsec_camera": d["camera"] / "poste_PC-SEC.jsonl",
         "gw": d["parking"] / "iot-gw_controleur.jsonl", "pcsec_parking": d["parking"] / "poste_PC-SEC.jsonl",
         "parking_journal": d["parking"] / "deroulement.jsonl",
         "wifi_journal": d["wifi"] / "deroulement.jsonl"}
    WF = {"infra": d["wifi"] / "srv-infra_dnsmasq.log", "relay": d["wifi"] / "dsw1_relais_dhcp.log",
          "ext_dns": d["wifi"] / "srv-external_dns.log", "app_http": d["wifi"] / "srv-app_http.jsonl",
          "ext_http": d["wifi"] / "srv-external_http.jsonl", "leases": d["wifi"] / "srv-infra_baux.leases"}
    RUN.mkdir(parents=True, exist_ok=True); WIFI.RUN.mkdir(parents=True, exist_ok=True)
    dns_files = {k: WIFI.RUN / WF[k].name for k in ("infra", "relay", "ext_dns", "leases")}
    lock = threading.Lock()

    def logger(path):
        def log(**k):
            k = {"horodatage": dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds"), **k}
            with lock, path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(k, ensure_ascii=False) + "\n")
            return k
        return log
    jlog, plog, wlog = logger(F["journal"]), logger(F["parking_journal"]), logger(F["wifi_journal"])
    nsx = lambda host, *a: ["ip", "netns", "exec", NS[host], *map(str, a)]
    procs, rc, macs, errors = [], 1, {}, []

    def start(name, argv, **kw):
        p = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        (RUN / f"{name}.proc.pid").write_text(str(p.pid)); procs.append(p)
        return p

    def wait_port(host, proto, port, timeout=10.0):
        end = time.time() + timeout
        while time.time() < end:
            if f":{port} " in run(nsx(host, "ss", f"-l{proto}n"), check=False).stdout:
                return True
            time.sleep(0.1)
        return False

    def py(host, name, *args, timeout=40):
        return run(nsx(host, sys.executable, "-B", str(RUN / name), *map(str, args)), cmdlog, check=False, timeout=timeout)

    # ---- the four usages' actions (each one the validated trial's program, in its own thread)
    def wifi_usage():
        def addr_state(client):
            k = WIFI.CLIENTS[client]
            a = json.loads(run(nsx(client, "ip", "-4", "-j", "addr", "show", "dev", k["dev"]), cmdlog).stdout or "[]")
            v4 = [{"local": i["local"], "prefixlen": i["prefixlen"]} for x in a for i in x.get("addr_info", []) if i.get("family") == "inet"]
            r = json.loads(run(nsx(client, "ip", "-4", "-j", "route", "show", "default"), cmdlog).stdout or "[]")
            rv = ETC_NETNS / k["ns"] / "resolv.conf"
            return {"interface": k["dev"], "ipv4": v4, "route_defaut": r[0].get("gateway") if r else None,
                    "resolv": rv.read_text() if rv.exists() else None}

        def counters(moment):
            raw = {ch: run(nsx("DSW-1", "iptables", "-L", ch, "-v", "-x", "-n"), cmdlog).stdout for ch in WIFI.ACL}
            regles = {}
            for t in raw.values():
                regles.update(WIFI.counters_parse(t))
            wlog(evenement="compteurs", moment=moment, t=time.time(), regles=regles, brut=raw)

        def http(client, target, ip, spec):
            p = py(client, "wifi_client.py", ip, spec["name"], spec["path"], spec["mark"], timeout=15)
            try:
                r = json.loads(p.stdout)
            except json.JSONDecodeError:
                r = {"statut": None, "erreur": "client", "message": (p.stdout + p.stderr)[-500:]}
            return wlog(evenement="http", client=client, cible=target, **r)

        answers = {}

        def client_flow(client):
            k = WIFI.CLIENTS[client]
            wlog(evenement="adresse_avant", client=client, **addr_state(client))
            env = dict(os.environ, SMW_EVENTS=str(WIFI.RUN / client), SMW_RESOLV=str(ETC_NETNS / k["ns"] / "resolv.conf"))
            t0 = time.time()
            p = run(nsx(client, "busybox", "udhcpc", "-i", k["dev"], "-f", "-q", "-n", "-t", "5", "-T", "2", "-A", "1",
                        "-s", str(RUN / "udhcpc.sh"), "-x", f"hostname:{client}"), cmdlog, check=False, timeout=40, env=env)
            files = sorted((WIFI.RUN / client).glob("*.env"))
            (d["wifi"] / f"{client}_bail_udhcpc.env").write_text("\n".join(f.read_text() for f in files))
            wlog(evenement="dhcp", client=client, t_debut=t0, t_fin=time.time(), rc=p.returncode,
                 evenements_udhcpc=[WIFI.env_parse(f.read_text()) for f in files], sortie=(p.stdout + p.stderr).strip()[-1500:])
            wlog(evenement="adresse_apres", client=client, **addr_state(client))
            names = (WIFI.EXTERNAL["name"], WIFI.INTRANET["name"]) if client == "GUEST-1" else (WIFI.INTRANET["name"], WIFI.EXTERNAL["name"])
            for name in names:
                t1 = time.time()
                q = run(nsx(client, "dig", "+tries=1", "+time=3", "A", name), cmdlog, check=False)
                r = WIFI.dig_parse(q.stdout)
                answers[(client, name)] = r
                wlog(evenement="dns", client=client, nom=name, t_debut=t1, t_fin=time.time(), rc=q.returncode, sortie=q.stdout, **r)
            http(client, "externe", (answers[(client, WIFI.EXTERNAL["name"])]["reponses"] or [WIFI.EXTERNAL["ip"]])[0], WIFI.EXTERNAL)

        ths = [threading.Thread(target=client_flow, args=(c,)) for c in WIFI.CLIENTS]
        for t in ths:
            t.start()
        for t in ths:
            t.join()
        time.sleep(0.3)
        counters("avant_intranet_personnel")
        ip = (answers.get(("STAFF-1", WIFI.INTRANET["name"]), {}).get("reponses") or [WIFI.INTRANET["ip"]])[0]
        r = http("STAFF-1", "intranet", ip, WIFI.INTRANET)
        time.sleep(0.7)
        counters("apres_intranet_personnel")
        http("GUEST-1", "intranet", r["ip"], WIFI.INTRANET)
        time.sleep(0.7)
        counters("apres_intranet_visiteur")

    def payment_usage():
        before = nat_pos31()
        url = f"http://{ip_only(ADDR['SRV-EXTERNAL']['ip'])}:{PAY.SERVICE_PORT}/paiement"
        meta["paiement_exit"] = py("POS-A", "pay_till.py", F["till"], url, ref, timeout=30).returncode
        after = nat_pos31()
        nat = {"tool": "iptables", "counters_before": before, "counters_after": after,
               "observed": after["pos31_packets"] > before["pos31_packets"]}
        (d["paiement"] / "nat_R-EDGE.json").write_text(json.dumps(nat, indent=2, ensure_ascii=False))

    def consult_usage():
        nvr_ip = ip_only(ADDR["NVR"]["ip"])
        meta["consultation_exit"] = py("PC-SEC", "cam_pcsec.py", F["pcsec_camera"], f"http://{nvr_ip}:{CAM.PORT}/cameras/{CAM.CAMERA}/latest",
                                       CAM.CAMERA, d["camera"] / "pc-sec_derniere_image.png", CAM.FRESHNESS_S, timeout=30).returncode

    def command_usage():
        plog(evenement="phase_debut", cas=3, titre="Commande distante, pendant les autres usages")
        py("PC-SEC", "park_known.py", F["pcsec_parking"], RUN / "pcsec_position.json", "avant_commande", PARK.FRESH_S)
        t_cmd = time.time()
        meta["commande_exit"] = py("PC-SEC", "park_cmd.py", F["pcsec_parking"], ip_only(ADDR["IOT-GW"]["ip"]), PARK.CMD_PORT,
                                   PARK.CONFIRM_TIMEOUT_S + 2).returncode
        end = time.time() + 10
        while time.time() < end:                               # the barrier closes again by itself
            gw = [json.loads(l) for l in F["gw"].read_text(encoding="utf-8").splitlines() if l.strip()]
            if any(e["evenement"] == "capteur" and e["position"] == "fermée" and _ts(e["horodatage"]) > t_cmd + PARK.TRAVEL_S for e in gw):
                break
            time.sleep(0.05)
        time.sleep(PARK.PERIOD_S + 0.5)
        py("PC-SEC", "park_known.py", F["pcsec_parking"], RUN / "pcsec_position.json", "fin_essai", PARK.FRESH_S)
        plog(evenement="phase_fin", cas=3)

    def nat_pos31():
        o = run(nsx("R-EDGE", "iptables", "-t", "nat", "-L", "POSTROUTING", "-v", "-n", "-x"), cmdlog, check=False).stdout
        pk = next((int(l.split()[0]) for l in o.splitlines() if "10.20.31.0/28" in l and "SNAT" in l), 0)
        return {"raw": o, "pos31_packets": pk}

    def guarded(name, fn):
        def go():
            try:
                fn()
            except Exception as e:                             # recorded; the analysis then fails on that usage
                errors.append({"usage": name, "erreur": repr(e)})
        return go

    try:
        for argv in up_commands():
            run(argv, cmdlog)
        meta["ovs_show"] = run(["ovs-vsctl", "show"], cmdlog).stdout
        meta["acl_dsw1"] = run(nsx("DSW-1", "iptables", "-S"), cmdlog).stdout
        meta["nat_r_edge"] = run(nsx("R-EDGE", "iptables", "-t", "nat", "-S", "POSTROUTING"), cmdlog).stdout
        meta["routes_dsw1"] = run(nsx("DSW-1", "ip", "-4", "route"), cmdlog).stdout
        for host, dev in [*HOSTS.items(), ("GUEST-1", "guest1-eth0"), ("STAFF-1", "staff1-eth0"), ("DSW-1", "d1-gi01"), ("R-EDGE", "re-wan"),
                          *[("DSW-1", f"d1-svi{v}") for v in SVI]]:
            macs[dev] = json.loads(run(nsx(host, "ip", "-j", "link", "show", dev), cmdlog).stdout)[0]["address"]
        (out / "macs.json").write_text(json.dumps(macs, indent=2))
        code = {"pay_till.py": PAY.TILL_CODE, "ext_http.py": external_http_code(), "cam_nvr.py": CAM.NVR_CODE,
                "cam_camera.py": CAM.CAMERA_CODE, "cam_pcsec.py": CAM.PCSEC_CODE, "park_gw.py": PARK.CONTROLLER_CODE,
                "park_listen.py": PARK.LISTEN_CODE, "park_known.py": PARK.KNOWN_CODE, "park_cmd.py": PARK.COMMAND_CODE,
                "wifi_http.py": WIFI.HTTP_CODE, "wifi_client.py": WIFI.CLIENT_CODE, "udhcpc.sh": WIFI.UDHCPC_SCRIPT}
        for name, src in code.items():
            (RUN / name).write_text(src)
        (RUN / "udhcpc.sh").chmod(0o755)
        reader, console = RUN / "lecteur_badge", RUN / "console"     # local to IOT-GW; no badge in this trial
        for fifo in (reader, console):
            os.mkfifo(fifo)
        for client, k in WIFI.CLIENTS.items():
            nd = ETC_NETNS / k["ns"]; nd.mkdir(parents=True, exist_ok=True); (nd / "resolv.conf").write_text("")
            (WIFI.RUN / client).mkdir(exist_ok=True)
        for cid, host, ifname, _ in CAPTURES:
            argv = ["tcpdump", "-i", ifname, "-nn", "-U", "-s", "1024", "-w", str(d["captures"] / f"{cid}.pcap")]
            start(f"cap_{cid}", (nsx(host) if host else []) + argv)
        time.sleep(1.0)
        # ---- shared services, each the program of its validated trial
        (d["camera"] / "nvr_stockage").mkdir()
        start("nvr", nsx("NVR", sys.executable, "-B", str(RUN / "cam_nvr.py"), F["nvr"], d["camera"] / "nvr_stockage", CAM.PORT))
        start("ext_http", nsx("SRV-EXTERNAL", sys.executable, "-B", str(RUN / "ext_http.py"), F["service"], WF["ext_http"], 80,
                              "Site extérieur de test", WIFI.EXTERNAL["mark"]))
        start("app_http", nsx("SRV-APP", sys.executable, "-B", str(RUN / "wifi_http.py"), WF["app_http"], 80, "Intranet SmartMall", WIFI.INTRANET["mark"]))
        start("dns_ext", WIFI.external_dns_command(dns_files["ext_dns"]))
        start("infra", WIFI.infra_command(dns_files["infra"], dns_files["leases"]))
        start("relais", WIFI.relay_command(dns_files["relay"]))
        start("park_listen", nsx("PC-SEC", sys.executable, "-B", str(RUN / "park_listen.py"), F["pcsec_parking"], RUN / "pcsec_position.json", PARK.POS_PORT))
        start("park_gw", nsx("IOT-GW", sys.executable, "-B", str(RUN / "park_gw.py"), F["gw"], reader, console, PARK.CMD_PORT,
                             ip_only(ADDR["PC-SEC"]["ip"]), PARK.POS_PORT, PARK.PERIOD_S, PARK.TRAVEL_S, PARK.HOLD_S,
                             PARK.CONFIRM_TIMEOUT_S, PARK.BADGE_OK, ip_only(ADDR["PC-SEC"]["ip"])))
        meta["services_prets"] = {"nvr:8080": wait_port("NVR", "t", CAM.PORT), "srv-external:80": wait_port("SRV-EXTERNAL", "t", 80),
                                  "srv-external:53": wait_port("SRV-EXTERNAL", "u", 53), "srv-app:80": wait_port("SRV-APP", "t", 80),
                                  "srv-infra:53": wait_port("SRV-INFRA", "u", 53), "srv-infra:67": wait_port("SRV-INFRA", "u", 67),
                                  "dsw-1:67": wait_port("DSW-1", "u", 67), "iot-gw:7000": wait_port("IOT-GW", "t", PARK.CMD_PORT),
                                  "pc-sec:7001": wait_port("PC-SEC", "u", PARK.POS_PORT)}
        if not all(meta["services_prets"].values()):
            raise RuntimeError(f"services not ready: {meta['services_prets']}")
        time.sleep(2 * PARK.PERIOD_S)                              # the periodic position flows before the window
        py("PC-SEC", "park_known.py", F["pcsec_parking"], RUN / "pcsec_position.json", "initial", PARK.FRESH_S)

        # ---- the common window
        t0 = time.time()
        jlog(evenement="fenetre_debut", t=t0, depart_s=START)
        cam = start("camera", nsx("CAM-ENTREE", sys.executable, "-B", str(RUN / "cam_camera.py"), F["camera"],
                                  f"http://{ip_only(ADDR['NVR']['ip'])}:{CAM.PORT}/images/{CAM.CAMERA}", CAM.CAMERA, IMAGES,
                                  IMAGE_INTERVAL_S, d["camera"] / "camera_images"))
        jobs = {"wifi": wifi_usage, "consultation": consult_usage, "commande": command_usage, "paiement": payment_usage}
        threads = []
        for name in sorted(jobs, key=lambda n: START[n]):
            time.sleep(max(0.0, t0 + START[name] - time.time()))
            jlog(evenement="action_lancee", action=name, t=time.time())
            th = threading.Thread(target=guarded(name, jobs[name])); th.start(); threads.append((name, th))
        for name, th in threads:
            th.join(90)
            jlog(evenement="action_terminee", action=name, t=time.time())
        meta["camera_exit"] = cam.wait(60)
        jlog(evenement="fenetre_fin", t=time.time())
        time.sleep(1.0)
        rc = 0 if not errors else 1
    finally:
        meta["erreurs"] = errors
        for p in procs:
            if p.poll() is None:
                p.send_signal(signal.SIGTERM)
        for p in procs:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        for k, f in dns_files.items():
            if f.exists():
                shutil.copyfile(f, WF[k]); WF[k].chmod(0o644)
        down(cmdlog)
        meta["clean_after"] = leftovers()
        meta["ovs_pid_after"] = ovs_pid()
        meta["finished_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        (out / "commands.json").write_text(json.dumps(cmdlog, indent=1, ensure_ascii=False))
    # ---- text renderings of the captures: the full one, and the ones the payment and camera analyses read
    caps_full, caps_pay, caps_cam = {}, {}, {}
    for cid, host, ifname, _ in CAPTURES:
        pc = d["captures"] / f"{cid}.pcap"
        if not pc.exists():
            continue
        caps_full[cid] = run(["tcpdump", "-nn", "-e", "-v", "-tt", "-A", "-r", str(pc)], check=False).stdout
        (d["captures"] / f"{cid}_{ifname}.txt").write_text(caps_full[cid])
        if cid in MAP["paiement"].values():
            caps_pay[cid] = run(["tcpdump", "-nn", "-e", "-r", str(pc), *FILTERS["paiement"].split()], check=False).stdout
            (d["paiement"] / f"{cid}_{ifname}_port80.txt").write_text(caps_pay[cid])
        if cid in MAP["camera"].values():
            caps_cam[cid] = run(["tcpdump", "-nn", "-e", "-v", "-r", str(pc), *FILTERS["camera"].split()], check=False).stdout
            (d["camera"] / f"{cid}_{ifname}_port{CAM.PORT}.txt").write_text(caps_cam[cid])
    stored = {int(f.stem): hashlib.sha256(f.read_bytes()).hexdigest()
              for f in sorted((d["camera"] / "nvr_stockage" / CAM.CAMERA).glob("*.png"))} if (d["camera"] / "nvr_stockage" / CAM.CAMERA).exists() else {}
    (d["camera"] / "nvr_stockage_empreintes.json").write_text(json.dumps({str(k): v for k, v in stored.items()}, indent=1))
    logs = load_logs(out)
    nat = json.loads((d["paiement"] / "nat_R-EDGE.json").read_text()) if (d["paiement"] / "nat_R-EDGE.json").exists() else {}
    res = analyze(logs, caps_full, caps_pay, caps_cam, stored, nat, ref, macs)
    t0 = next((e["t"] for e in logs["journal"] if e.get("evenement") == "fenetre_debut"), None)
    chrono = chronology(logs, t0) if t0 else []
    (out / "chronologie.json").write_text(json.dumps(chrono, indent=1, ensure_ascii=False))
    res["clean_after"] = is_clean(meta["clean_after"])
    res["ovs_pid_unchanged"] = meta["preflight"]["ovs_pid"] == meta["ovs_pid_after"]
    res["ok"] = res["ok"] and rc == 0 and res["clean_after"] and res["ovs_pid_unchanged"]
    meta["result"] = res
    (out / "trial.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False, default=list))
    print(json.dumps({"ok": res["ok"], "usages": {k: v["ok"] for k, v in res["usages"].items()},
                      "simultaneite": res["simultaneite"]["checks"], "erreurs": errors,
                      "clean_after": res["clean_after"], "ovs_pid_unchanged": res["ovs_pid_unchanged"]}, indent=1, ensure_ascii=False))
    return 0 if res["ok"] else 1


def load_logs(out: Path) -> dict:
    """Every log of one integrated trial, as the analysis reads them (also used by the tests)."""
    jl = lambda f: [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()] if f.exists() else []
    tx = lambda f: f.read_text(encoding="utf-8", errors="replace") if f.exists() else ""
    w = out / "wifi"
    return {"journal": jl(out / "deroulement.jsonl"),
            "till": jl(out / "paiement" / "caisse_POS-A.jsonl"), "service": jl(out / "paiement" / "service_SRV-EXTERNAL.jsonl"),
            "camera": jl(out / "camera" / "camera_CAM-ENTREE.jsonl"), "nvr": jl(out / "camera" / "nvr_NVR.jsonl"),
            "pcsec_camera": jl(out / "camera" / "poste_PC-SEC.jsonl"),
            "gw": jl(out / "parking" / "iot-gw_controleur.jsonl"), "pcsec_parking": jl(out / "parking" / "poste_PC-SEC.jsonl"),
            "parking_journal": jl(out / "parking" / "deroulement.jsonl"), "wifi_journal": jl(w / "deroulement.jsonl"),
            "wifi_logs": {"infra": tx(w / "srv-infra_dnsmasq.log"), "relay": tx(w / "dsw1_relais_dhcp.log"),
                          "ext_dns": tx(w / "srv-external_dns.log"), "app_http": tx(w / "srv-app_http.jsonl"),
                          "ext_http": tx(w / "srv-external_http.jsonl"), "leases": tx(w / "srv-infra_baux.leases")}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", choices=["plan", "divergences", "preflight", "trial", "down", "check-clean"])
    ap.add_argument("--out", type=Path, default=Path("/tmp/smi_integrated_trial"))
    a = ap.parse_args(argv)
    if a.action == "plan":
        for argv_ in up_commands():
            print(" ".join(argv_))
        print("# teardown")
        for argv_ in down_commands():
            print(" ".join(argv_))
        return 0
    if a.action == "divergences":
        print(json.dumps(divergences(), indent=1, ensure_ascii=False, default=list)); return 0
    if a.action == "preflight":
        r = preflight(); print(json.dumps(r, indent=2)); return 0 if r["ok"] else 1
    if a.action == "down":
        down(); lo = leftovers(); print(json.dumps(lo)); return 0 if is_clean(lo) else 1
    if a.action == "check-clean":
        lo = leftovers(); print(json.dumps(lo)); return 0 if is_clean(lo) else 1
    return trial(a.out)


if __name__ == "__main__":
    sys.exit(main())
