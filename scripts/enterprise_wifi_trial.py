#!/usr/bin/env python3
"""SmartMall Enterprise, healthy-operation trial 4: visitor Wi-Fi and staff Wi-Fi (DHCP, DNS, Web, intranet filtering).

Builds only the planned paths of topology v1 for the two Wi-Fi accesses (docs/enterprise_study/HEALTHY_OPERATION.md §4,
TOPOLOGY_PROPOSAL.md F-WIFI), the access points and the clients being wired [HC-07] (no radio in the emulator, Q-18):

    GUEST-1 -- AP-GUEST-A --(VLAN 50 access)-- SW-WIFI ==(trunk)==+
    STAFF-1 -- AP-STAFF   --(VLAN 55 access)-- SW-ADM  ==(trunk)==+== DSW-1 (SVI 50, 55, 60; DHCP relay; ACL) --10.255.0.0/30-- R-EDGE (NAT)
    SRV-INFRA (DHCP, DNS), SRV-APP (intranet) --(VLAN 60)-- SW-SRV ==(trunk)==+        --198.51.100.0/30-- R-ISP --203.0.113.0/24-- SRV-EXTERNAL

with Linux network namespaces, veth pairs and Open vSwitch bridges, all named with the prefix "smw" so nothing
else on the machine is touched. Each access point is a plain L2 bridge (one per AP), on an access port of its switch.

The two clients start with no IPv4 address at all. Each one runs a DHCP client (busybox udhcpc); its broadcast is
relayed by DSW-1 (dnsmasq in relay mode, giaddr = the SVI address of the client's VLAN) to SRV-INFRA (dnsmasq), which
leases an address of the right subnet with the gateway .1 and the DNS server of that access. The client then resolves
names with the server it received, fetches the planned Web pages, and both clients request the same intranet page of
SRV-APP: the staff client must get it, the visitor must be refused by the access rule of DSW-1 (counters and captures).

Usage (root, on the experiment VM; see docs/enterprise_study/HEALTHY_OPERATION_TRIAL_WIFI.md):
    sudo python3 -B scripts/enterprise_wifi_trial.py preflight
    sudo python3 -B scripts/enterprise_wifi_trial.py trial --out <dir>
    sudo python3 -B scripts/enterprise_wifi_trial.py down
    sudo python3 -B scripts/enterprise_wifi_trial.py check-clean
    python3 scripts/enterprise_wifi_trial.py plan              # print every command, no root, no change
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

PREFIX = "smw"
OTHER_PREFIXES = ("sme", "smc", "smp")    # payment, camera and parking trials: must be absent too, for a clean VM
VLAN_GUEST, VLAN_STAFF, VLAN_SRV, VLAN_NATIVE = 50, 55, 60, 999

# --------------------------------------------------------------------------------------------- plan
# Provenance: F = documented fact (CDC / .pkt via the study), D = deduced from the design, T = choice of this trial.
ADDR = {
    "DSW-1.svi50":  {"ip": ["10.20.50.2/24", "10.20.50.1/24"], "src": "F (VLAN 50 /24) ; D (SVI .2, passerelle virtuelle .1)"},
    "DSW-1.svi55":  {"ip": ["10.20.55.2/27", "10.20.55.1/27"], "src": "F (VLAN 55 /27) ; D (SVI .2, passerelle .1)"},
    "DSW-1.svi60":  {"ip": ["10.20.60.2/27", "10.20.60.1/27"], "src": "F (VLAN 60 /27) ; D (SVI .2, passerelle .1)"},
    "DSW-1.gi01":   {"ip": "10.255.0.2/30", "src": "D (R-EDGE side is 10.255.0.1, F)"},
    "SRV-APP":      {"ip": "10.20.60.10/27", "gw": "10.20.60.1", "src": "T (host address; VLAN 60 /27: F)"},
    "SRV-INFRA":    {"ip": "10.20.60.11/27", "gw": "10.20.60.1", "src": "T (host address; VLAN 60 /27: F)"},
    "R-EDGE.gi01":  {"ip": "10.255.0.1/30", "src": "F"},
    "R-EDGE.wan":   {"ip": "198.51.100.2/30", "src": "T (subnet F)"},
    "R-ISP.cust":   {"ip": "198.51.100.1/30", "src": "T (subnet F)"},
    "R-ISP.srv":    {"ip": "203.0.113.1/24", "src": "T (subnet F)"},
    "SRV-EXTERNAL": {"ip": "203.0.113.10/24", "gw": "203.0.113.1", "src": "F (service address; Web/DNS usage)"},
}
CLIENTS = {
    "GUEST-1": {"ns": f"{PREFIX}-guest1", "dev": "guest1-eth0", "vlan": VLAN_GUEST, "subnet": "10.20.50.0/24", "gw": "10.20.50.1",
                "relay": "10.20.50.2", "dns": "203.0.113.10", "ap": "AP-GUEST-A", "switch": "SW-WIFI"},
    "STAFF-1": {"ns": f"{PREFIX}-staff1", "dev": "staff1-eth0", "vlan": VLAN_STAFF, "subnet": "10.20.55.0/27", "gw": "10.20.55.1",
                "relay": "10.20.55.2", "dns": "10.20.60.11", "ap": "AP-STAFF", "switch": "SW-ADM"},
}
# DHCP pools and lease time (T: the study fixes the subnets and the gateway, not the pools).
POOLS = {"GUEST-1": ("guest", "10.20.50.100", "10.20.50.199", "255.255.255.0"),
         "STAFF-1": ("staff", "10.20.55.10", "10.20.55.29", "255.255.255.224")}
LEASE = "10m"
# Names (T): internal zone of SRV-INFRA and the external test site published by SRV-EXTERNAL's DNS.
DOMAIN = "smartmall.lan"
INTRANET = {"name": f"intranet.{DOMAIN}", "ip": "10.20.60.10", "path": "/intranet/", "mark": "SMARTMALL-INTRANET-OK"}
EXTERNAL = {"name": "www.exterieur.test", "ip": "203.0.113.10", "path": "/", "mark": "SITE-EXTERIEUR-OK"}
# R-EDGE NAT: ACL 10 of the mock-up (F) ... plus SRV-INFRA alone (T, open choice C-02: its DNS forwarding needs a way out).
NAT_SOURCES = ["10.20.31.0/28", "10.20.32.0/28", "10.20.50.0/24", "10.20.55.0/27"]
NAT_EXTRA = ["10.20.60.11/32"]
NAT_TO = "198.51.100.2"
# Access rules on DSW-1, inbound on the SVI of each Wi-Fi VLAN (CDC §6.1, §7.1: visitors external only [F]; staff:
# intranet, DNS and authorised Web [F]). Form of the rules: T (the mock-up has no inter-VLAN ACL). (id, iptables match, target)
ACL = {
    "ACL_GUEST_IN": {"svi": "d1-svi50", "rules": [
        ("GUEST-05-permit-dhcp-srv-infra", ["-p", "udp", "-d", "10.20.60.11", "--dport", "67"], "ACCEPT"),
        ("GUEST-10-deny-reseaux-internes", ["-d", "10.0.0.0/8"], "REJECT"),
        ("GUEST-20-permit-exterieur", [], "ACCEPT")]},
    "ACL_STAFF_IN": {"svi": "d1-svi55", "rules": [
        ("STAFF-05-permit-dhcp-srv-infra", ["-p", "udp", "-d", "10.20.60.11", "--dport", "67"], "ACCEPT"),
        ("STAFF-10-permit-dns-srv-infra-udp", ["-p", "udp", "-d", "10.20.60.11", "--dport", "53"], "ACCEPT"),
        ("STAFF-11-permit-dns-srv-infra-tcp", ["-p", "tcp", "-d", "10.20.60.11", "--dport", "53"], "ACCEPT"),
        ("STAFF-20-permit-intranet-srv-app", ["-p", "tcp", "-d", "10.20.60.10", "--dport", "80"], "ACCEPT"),
        ("STAFF-30-deny-autres-internes", ["-d", "10.0.0.0/8"], "REJECT"),
        ("STAFF-40-permit-web-exterieur", [], "ACCEPT")]},
}
GUEST_DENY, STAFF_INTRANET = "GUEST-10-deny-reseaux-internes", "STAFF-20-permit-intranet-srv-app"

NS = {"GUEST-1": CLIENTS["GUEST-1"]["ns"], "STAFF-1": CLIENTS["STAFF-1"]["ns"], "SRV-INFRA": f"{PREFIX}-infra",
      "SRV-APP": f"{PREFIX}-app", "DSW-1": f"{PREFIX}-dsw1", "R-EDGE": f"{PREFIX}-redge", "R-ISP": f"{PREFIX}-risp",
      "SRV-EXTERNAL": f"{PREFIX}-ext"}
BR = {"AP-GUEST-A": f"{PREFIX}-apga", "AP-STAFF": f"{PREFIX}-apst", "SW-WIFI": f"{PREFIX}-swwifi",
      "SW-ADM": f"{PREFIX}-swadm", "SW-SRV": f"{PREFIX}-swsrv", "DSW-1": f"{PREFIX}-dsw1"}
trunk = lambda *v: ["vlan_mode=native-untagged", f"tag={VLAN_NATIVE}", "trunks=" + ",".join(map(str, (VLAN_NATIVE, *v)))]
# veth pairs: (name A, where A lives, name B, where B lives, link id of the shared inventory or None)
# where = ("ns", namespace) or ("br", bridge, ovs-port options). Client <-> AP stands for the radio link (Q-18): no id.
VETH = [
    ("guest1-eth0", ("ns", NS["GUEST-1"]), "apga-p1", ("br", BR["AP-GUEST-A"], []), None),
    ("apga-up", ("br", BR["AP-GUEST-A"], []), "swwf-p1", ("br", BR["SW-WIFI"], [f"tag={VLAN_GUEST}"]), "ACC-AP-GUEST-A"),
    ("swwf-up1", ("br", BR["SW-WIFI"], trunk(VLAN_GUEST)), "d1-dwifi", ("br", BR["DSW-1"], trunk(VLAN_GUEST)), "UP1-SW-WIFI"),
    ("staff1-eth0", ("ns", NS["STAFF-1"]), "apst-p1", ("br", BR["AP-STAFF"], []), None),
    ("apst-up", ("br", BR["AP-STAFF"], []), "sadm-p1", ("br", BR["SW-ADM"], [f"tag={VLAN_STAFF}"]), "ACC-AP-STAFF"),
    ("sadm-up1", ("br", BR["SW-ADM"], trunk(VLAN_STAFF)), "d1-dadm", ("br", BR["DSW-1"], trunk(VLAN_STAFF)), "UP1-SW-ADM"),
    ("infra-eth0", ("ns", NS["SRV-INFRA"]), "ssrv-p1", ("br", BR["SW-SRV"], [f"tag={VLAN_SRV}"]), "ACC-SRV-INFRA"),
    ("app-eth0", ("ns", NS["SRV-APP"]), "ssrv-p2", ("br", BR["SW-SRV"], [f"tag={VLAN_SRV}"]), "ACC-SRV-APP"),
    ("ssrv-up1", ("br", BR["SW-SRV"], trunk(VLAN_SRV)), "d1-dsrv", ("br", BR["DSW-1"], trunk(VLAN_SRV)), "UP1-SW-SRV"),
    ("d1-svi50", ("ns", NS["DSW-1"]), "d1-svi50b", ("br", BR["DSW-1"], [f"tag={VLAN_GUEST}"]), None),
    ("d1-svi55", ("ns", NS["DSW-1"]), "d1-svi55b", ("br", BR["DSW-1"], [f"tag={VLAN_STAFF}"]), None),
    ("d1-svi60", ("ns", NS["DSW-1"]), "d1-svi60b", ("br", BR["DSW-1"], [f"tag={VLAN_SRV}"]), None),
    ("d1-gi01", ("ns", NS["DSW-1"]), "re-gi01", ("ns", NS["R-EDGE"]), "EDGE-1"),
    ("re-wan", ("ns", NS["R-EDGE"]), "isp-cust", ("ns", NS["R-ISP"]), "WAN"),
    ("isp-srv", ("ns", NS["R-ISP"]), "srv-eth0", ("ns", NS["SRV-EXTERNAL"]), "EXT"),
]
# Capture points: (id, namespace or None for the root, interface, what it shows)
CAPTURES = [
    ("P1", None, "apga-p1", "GUEST-1 → AP-GUEST-A (liaison radio représentée en filaire)"),
    ("P2", None, "swwf-up1", "uplink SW-WIFI → DSW-1 (trunk, VLAN 50 étiqueté)"),
    ("P3", None, "apst-p1", "STAFF-1 → AP-STAFF (liaison radio représentée en filaire)"),
    ("P4", None, "sadm-up1", "uplink SW-ADM → DSW-1 (trunk, VLAN 55 étiqueté)"),
    ("P5", None, "ssrv-p1", "accès SRV-INFRA sur SW-SRV (VLAN 60)"),
    ("P6", None, "ssrv-p2", "accès SRV-APP sur SW-SRV (VLAN 60)"),
    ("P7", NS["R-EDGE"], "re-wan", "R-EDGE → R-ISP, après traduction"),
]
RUN = Path("/run/smw_wifi")
ETC_NETNS = Path("/etc/netns")


def ip_only(cidr: str) -> str:
    return cidr.split("/")[0]


def acl_commands() -> list[list[str]]:
    nsx = lambda *a: ["ip", "netns", "exec", NS["DSW-1"], *a]
    c = []
    for chain, spec in ACL.items():
        c.append(nsx("iptables", "-N", chain))
        for rid, match, target in spec["rules"]:
            extra = ["--reject-with", "icmp-admin-prohibited"] if target == "REJECT" else []
            c.append(nsx("iptables", "-A", chain, *match, "-m", "comment", "--comment", rid, "-j", target, *extra))
        c.append(nsx("iptables", "-A", "FORWARD", "-i", spec["svi"], "-j", chain))
    return c


def up_commands() -> list[list[str]]:
    """Ordered commands (argv lists) that build the network. Pure: used by `plan`, `trial` and the tests."""
    c: list[list[str]] = []
    nsx = lambda ns, *a: ["ip", "netns", "exec", ns, *a]
    for ns in NS.values():
        c.append(["ip", "netns", "add", ns])
        c.append(nsx(ns, "ip", "link", "set", "lo", "up"))
        c.append(nsx(ns, "sysctl", "-q", "-w", "net.ipv6.conf.all.disable_ipv6=1"))
        c.append(nsx(ns, "sysctl", "-q", "-w", "net.ipv6.conf.default.disable_ipv6=1"))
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
                c.append(["ip", "link", "set", name, "netns", where[1]])
                c.append(nsx(where[1], "ip", "link", "set", name, "up"))
            else:
                c.append(["ip", "link", "set", name, "up"])
    for br in BR.values():
        c.append(["sysctl", "-q", "-w", f"net.ipv6.conf.{br}.disable_ipv6=1"])
        c.append(["ip", "link", "set", br, "up"])
    # The clients get NO address and NO route here: DHCP gives them both.
    for host, dev in (("SRV-APP", "app-eth0"), ("SRV-INFRA", "infra-eth0"), ("SRV-EXTERNAL", "srv-eth0")):
        c.append(nsx(NS[host], "ip", "addr", "add", ADDR[host]["ip"], "dev", dev))
        c.append(nsx(NS[host], "ip", "route", "add", "default", "via", ADDR[host]["gw"]))
    for svi, dev in (("DSW-1.svi50", "d1-svi50"), ("DSW-1.svi55", "d1-svi55"), ("DSW-1.svi60", "d1-svi60")):
        for a in ADDR[svi]["ip"]:                       # .2 first: it is the primary address, used as giaddr
            c.append(nsx(NS["DSW-1"], "ip", "addr", "add", a, "dev", dev))
    c.append(nsx(NS["DSW-1"], "ip", "addr", "add", ADDR["DSW-1.gi01"]["ip"], "dev", "d1-gi01"))
    c.append(nsx(NS["DSW-1"], "ip", "route", "add", "default", "via", ip_only(ADDR["R-EDGE.gi01"]["ip"])))
    c.append(nsx(NS["R-EDGE"], "ip", "addr", "add", ADDR["R-EDGE.gi01"]["ip"], "dev", "re-gi01"))
    c.append(nsx(NS["R-EDGE"], "ip", "addr", "add", ADDR["R-EDGE.wan"]["ip"], "dev", "re-wan"))
    c.append(nsx(NS["R-EDGE"], "ip", "route", "add", "10.20.0.0/16", "via", ip_only(ADDR["DSW-1.gi01"]["ip"])))
    c.append(nsx(NS["R-EDGE"], "ip", "route", "add", "default", "via", ip_only(ADDR["R-ISP.cust"]["ip"])))
    c.append(nsx(NS["R-ISP"], "ip", "addr", "add", ADDR["R-ISP.cust"]["ip"], "dev", "isp-cust"))
    c.append(nsx(NS["R-ISP"], "ip", "addr", "add", ADDR["R-ISP.srv"]["ip"], "dev", "isp-srv"))
    # R-ISP has no route to 10.20.0.0/16: without the NAT nothing could come back.
    for r in ("DSW-1", "R-EDGE", "R-ISP"):
        c.append(nsx(NS[r], "sysctl", "-q", "-w", "net.ipv4.ip_forward=1"))
    for src in NAT_SOURCES + NAT_EXTRA:
        c.append(nsx(NS["R-EDGE"], "iptables", "-t", "nat", "-A", "POSTROUTING", "-o", "re-wan", "-s", src,
                     "-j", "SNAT", "--to-source", NAT_TO))
    c += acl_commands()
    return c


def down_commands() -> list[list[str]]:
    c = [["ovs-vsctl", "--timeout=10", *sum((["--", "--if-exists", "del-br", b] for b in BR.values()), [])]]
    c += [["ip", "netns", "delete", ns] for ns in NS.values()]
    for a, wa, b, wb, _ in VETH:
        c.append(["ip", "link", "delete", a])
    return c


def relay_command(log: Path) -> list[str]:
    """DSW-1's DHCP relay (ip helper-address on SVI 50 and 55): dnsmasq with DNS off, relaying to SRV-INFRA."""
    srv = ip_only(ADDR["SRV-INFRA"]["ip"])
    return ["ip", "netns", "exec", NS["DSW-1"], "dnsmasq", "--conf-file=/dev/null", "--keep-in-foreground", "--user=root",
            "--port=0", f"--pid-file={RUN}/relais.pid", f"--dhcp-leasefile={RUN}/relais.leases", f"--log-facility={log}", "--log-dhcp",
            "--interface=d1-svi50", "--interface=d1-svi55", "--interface=d1-svi60",
            f"--dhcp-relay={CLIENTS['GUEST-1']['relay']},{srv}", f"--dhcp-relay={CLIENTS['STAFF-1']['relay']},{srv}"]


def infra_command(log: Path, leases: Path) -> list[str]:
    """SRV-INFRA: DHCP for the two relayed subnets and DNS (internal zone, other names forwarded to SRV-EXTERNAL)."""
    c = ["ip", "netns", "exec", NS["SRV-INFRA"], "dnsmasq", "--conf-file=/dev/null", "--keep-in-foreground", "--user=root",
         f"--pid-file={RUN}/infra.pid", f"--log-facility={log}", "--log-dhcp", "--log-queries", "--interface=infra-eth0",
         "--no-resolv", "--no-hosts", f"--server={EXTERNAL['ip']}", f"--local=/{DOMAIN}/",
         f"--host-record={INTRANET['name']},{INTRANET['ip']}", f"--host-record=srv-infra.{DOMAIN},{ip_only(ADDR['SRV-INFRA']['ip'])}",
         f"--dhcp-leasefile={leases}", "--dhcp-authoritative"]
    for client, (tag, lo, hi, mask) in POOLS.items():
        k = CLIENTS[client]
        c += [f"--dhcp-range=set:{tag},{lo},{hi},{mask},{LEASE}", f"--dhcp-option=tag:{tag},option:router,{k['gw']}",
              f"--dhcp-option=tag:{tag},option:dns-server,{k['dns']}"]
    c.append(f"--dhcp-option=tag:staff,option:domain-name,{DOMAIN}")
    return c


def external_dns_command(log: Path) -> list[str]:
    """SRV-EXTERNAL's DNS: publishes the external test site only."""
    return ["ip", "netns", "exec", NS["SRV-EXTERNAL"], "dnsmasq", "--conf-file=/dev/null", "--keep-in-foreground", "--user=root",
            f"--pid-file={RUN}/ext_dns.pid", f"--log-facility={log}", "--log-queries", "--interface=srv-eth0",
            "--no-resolv", "--no-hosts", f"--host-record={EXTERNAL['name']},{EXTERNAL['ip']}"]


# --------------------------------------------------------------------------------------------- execution
def run(argv: list[str], log: list | None = None, check: bool = True, timeout: float = 20, env: dict | None = None) -> subprocess.CompletedProcess:
    p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=env)
    if log is not None:
        log.append({"argv": argv, "rc": p.returncode, "out": p.stdout.strip()[-2000:], "err": p.stderr.strip()[-2000:]})
    if check and p.returncode != 0:
        raise RuntimeError(f"command failed ({p.returncode}): {' '.join(argv)}\n{p.stderr}")
    return p


def preflight() -> dict:
    tools = {t: shutil.which(t) for t in ("ip", "ovs-vsctl", "tcpdump", "python3", "ss", "iptables", "dnsmasq", "busybox", "dig")}
    res = {"tools": tools, "euid": os.geteuid() if hasattr(os, "geteuid") else None}
    res["ovs"] = run(["ovs-vsctl", "--timeout=5", "show"], check=False).returncode == 0 if tools["ovs-vsctl"] else False
    res["ovs_pid"] = ovs_pid()
    res["kernel"] = os.uname().release if hasattr(os, "uname") else None
    res["udhcpc"] = bool(tools["busybox"]) and "udhcpc" in run(["busybox", "--list"], check=False).stdout.split()
    res["dnsmasq"] = run(["dnsmasq", "--version"], check=False).stdout.splitlines()[0] if tools["dnsmasq"] else None
    res["missing"] = [t for t, p in tools.items() if not p] + ([] if res["udhcpc"] else ["busybox udhcpc"])
    res["ok"] = not res["missing"] and res["ovs"] and res["euid"] == 0
    return res


def ovs_pid() -> str | None:
    for f in ("/var/run/openvswitch/ovs-vswitchd.pid", "/run/openvswitch/ovs-vswitchd.pid"):
        if os.path.exists(f):
            return Path(f).read_text().strip()
    return None


def leftovers() -> dict:
    prefixes = (PREFIX, *OTHER_PREFIXES)
    ns = run(["ip", "netns", "list"], check=False).stdout
    brs = run(["ovs-vsctl", "--timeout=5", "list-br"], check=False).stdout.split()
    links = run(["ip", "-br", "link"], check=False).stdout
    names = {n for a, _, b, _, _ in VETH for n in (a, b)}
    return {"netns": [l.split()[0] for l in ns.splitlines() if l.split() and l.split()[0].split("-")[0] in prefixes],
            "bridges": [b for b in brs if b.split("-")[0] in prefixes],
            "links": [l.split()[0].split("@")[0] for l in links.splitlines() if l.split() and l.split()[0].split("@")[0] in names],
            "processes": [l for l in run(["ps", "-eo", "pid,args"], check=False).stdout.splitlines()
                          if any(k in l for k in ("smw_wifi", "smp_parking_", "smc_camera_", "sme_payment_")) and "ps -eo" not in l],
            "etc_netns": sorted(p.name for p in ETC_NETNS.glob(f"{PREFIX}-*")) if ETC_NETNS.exists() else []}


def is_clean(lo: dict) -> bool:
    return not any(lo.values())


def down(log: list | None = None) -> None:
    for pidf in list(RUN.glob("*.pid")) if RUN.exists() else []:
        try:
            os.kill(int(pidf.read_text().strip()), signal.SIGTERM)
        except (ProcessLookupError, ValueError, OSError):
            pass
    for argv in down_commands():
        run(argv, log, check=False)
    for d in ETC_NETNS.glob(f"{PREFIX}-*") if ETC_NETNS.exists() else []:
        shutil.rmtree(d, ignore_errors=True)
    if ETC_NETNS.exists() and not any(ETC_NETNS.iterdir()):
        ETC_NETNS.rmdir()                                   # it did not exist before the trial: leave /etc as it was
    shutil.rmtree(RUN, ignore_errors=True)


# --------------------------------------------------------------------------------------------- embedded programs
# udhcpc event handler: records the variables of each event, then configures the interface as a DHCP client does.
UDHCPC_SCRIPT = r'''#!/bin/sh
f="$SMW_EVENTS/$(date +%s.%N)_$1.env"
{ echo "event=$1"; env | grep -E '^(interface|ip|subnet|mask|broadcast|router|dns|domain|hostname|serverid|lease|message)=' | sort; } > "$f"
case "$1" in
  deconfig)
    ip -4 addr flush dev "$interface"; ip link set "$interface" up ;;
  bound|renew)
    ip -4 addr flush dev "$interface"
    ip addr add "$ip/$mask" broadcast + dev "$interface"
    for r in $router; do ip route replace default via "$r" dev "$interface"; break; done
    : > "$SMW_RESOLV"
    [ -n "$domain" ] && echo "search $domain" >> "$SMW_RESOLV"
    for d in $dns; do echo "nameserver $d" >> "$SMW_RESOLV"; done ;;
esac
exit 0
'''

HTTP_CODE = r'''
import datetime, json, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
LOG, PORT, TITLE, MARK = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        body = f"<!doctype html><meta charset=utf-8><title>{TITLE}</title><h1>{TITLE}</h1><p>{MARK}</p>\n".encode()
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"horodatage": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
                                "evenement": "requete_http", "source": self.client_address[0], "port_source": self.client_address[1],
                                "hote": self.headers.get("Host"), "chemin": self.path, "statut": 200, "octets": len(body)},
                               ensure_ascii=False) + "\n")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers(); self.wfile.write(body)
HTTPServer(("0.0.0.0", PORT), H).serve_forever()
'''

# The client's Web request: one GET to the given address with the given Host, as a browser would after resolving the name.
CLIENT_CODE = r'''
import errno, hashlib, http.client, json, sys, time
ip, host, path, mark = sys.argv[1:5]
t0 = time.time()
r = {"url": f"http://{host}{path}", "ip": ip, "hote": host, "chemin": path, "t_debut": t0}
try:
    c = http.client.HTTPConnection(ip, 80, timeout=5)
    c.request("GET", path, headers={"Host": host, "User-Agent": "smw-wifi-client"})
    resp = c.getresponse(); body = resp.read(); c.close()
    text = body.decode("utf-8", "replace")
    r.update(statut=resp.status, octets=len(body), sha256=hashlib.sha256(body).hexdigest(), marqueur=mark in text, page=text.strip())
except OSError as e:
    r.update(statut=None, erreur=type(e).__name__, errno=errno.errorcode.get(e.errno) if e.errno else None, message=str(e))
r["t_fin"] = time.time(); r["duree_ms"] = round((r["t_fin"] - t0) * 1000, 1)
print(json.dumps(r, ensure_ascii=False))
'''


# --------------------------------------------------------------------------------------------- evidence parsing (pure)
HEAD = re.compile(r"^(?P<ts>\d+\.\d+) (?P<smac>[0-9a-f:]{17}) > (?P<dmac>[0-9a-f:]{17}), (?P<rest>.*)$")
L3 = re.compile(r"^\s+(?P<src>\d+\.\d+\.\d+\.\d+)(?:\.(?P<sport>\d+))? > (?P<dst>\d+\.\d+\.\d+\.\d+)(?:\.(?P<dport>\d+))?: (?P<what>.*)$")


def packets(text: str) -> list[dict]:
    """Packets of `tcpdump -nn -e -v -tt -A`: header fields, the L3/L4 line and every following line (`body`)."""
    out, cur = [], None
    for line in text.splitlines():
        m = HEAD.match(line)
        if m:
            rest = m["rest"]
            v, t = re.search(r"vlan (\d+)", rest), re.search(r"ttl (\d+)", rest)
            proto = next((p for k, p in (("proto TCP", "tcp"), ("proto UDP", "udp"), ("proto ICMP", "icmp"), ("ARP", "arp")) if k in rest), None)
            cur = {"ts": float(m["ts"]), "smac": m["smac"], "dmac": m["dmac"], "vlan": int(v.group(1)) if v else None,
                   "ttl": int(t.group(1)) if t else None, "proto": proto, "src": None, "sport": None, "dst": None, "dport": None,
                   "l4": "", "body": []}
            out.append(cur)
        elif cur is not None:
            if not cur["l4"]:
                l3 = L3.match(line)
                if l3:
                    cur.update(src=l3["src"], dst=l3["dst"], sport=int(l3["sport"]) if l3["sport"] else None,
                               dport=int(l3["dport"]) if l3["dport"] else None, l4=line.strip())
                    continue
            cur["body"].append(line)
    for p in out:
        p["body"] = "\n".join(p["body"])
    return out


def window(pk: list[dict], t0: float, t1: float) -> list[dict]:
    return [p for p in pk if t0 <= p["ts"] <= t1]


def dig_parse(text: str) -> dict:
    st = re.search(r"status: (\w+)", text)
    srv = re.search(r";; SERVER: ([\d.]+)#(\d+)", text)
    ans = re.findall(r"^\S+\s+\d+\s+IN\s+A\s+([\d.]+)\s*$", text.split("ANSWER SECTION:")[1] if "ANSWER SECTION:" in text else "", re.M)
    return {"statut": st.group(1) if st else None, "serveur": srv.group(1) if srv else None, "reponses": ans}


def counters_parse(text: str) -> dict:
    """`iptables -L <chain> -v -x -n` -> {rule id (comment): packets}."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"^\s*(\d+)\s+(\d+)\s+(\S+)\s.*/\* (\S+) \*/", line)
        if m:
            out[m.group(4)] = int(m.group(1))
    return out


def env_parse(text: str) -> dict:
    return dict(l.split("=", 1) for l in text.splitlines() if "=" in l)


def _in_subnet(ip: str, cidr: str) -> bool:
    import ipaddress
    try:
        return ipaddress.ip_address(ip) in ipaddress.ip_network(cidr)
    except ValueError:
        return False


def analyze(journal: list[dict], logs: dict[str, str], captures: dict[str, str], macs: dict) -> dict:
    """Verdict from the evidence alone. journal = deroulement.jsonl; logs = {"infra", "relay", "ext_dns", "app_http",
    "ext_http", "leases"} file contents; captures = {"P1".."P7": tcpdump text}; macs = interface -> MAC."""
    pk = {p: packets(t) for p, t in captures.items()}
    ev = lambda kind, **k: [e for e in journal if e.get("evenement") == kind and all(e.get(a) == b for a, b in k.items())]
    one = lambda kind, **k: (ev(kind, **k) or [None])[0]
    http_log = lambda key: [json.loads(l) for l in logs.get(key, "").splitlines() if l.strip()]
    app_log, ext_log = http_log("app_http"), http_log("ext_http")
    cases, obs = {}, {}
    leased = {}
    for client, k in CLIENTS.items():
        before, dhcp, after = one("adresse_avant", client=client), one("dhcp", client=client), one("adresse_apres", client=client)
        bound = next((e for e in (dhcp or {}).get("evenements_udhcpc", []) if e.get("event") == "bound"), {})
        ip, mac = bound.get("ip"), macs.get(k["dev"])
        leased[client] = ip
        pool = POOLS[client]
        relay_pk = [p for p in pk.get("P5", []) if p["proto"] == "udp" and p["dport"] == 67 and p["src"] == k["relay"]
                    and f"Gateway-IP {k['relay']}" in p["body"] and mac and f"Client-Ethernet-Address {mac}" in p["body"]]
        access = "P1" if client == "GUEST-1" else "P3"
        disc = [p for p in pk.get(access, []) if p["src"] == "0.0.0.0" and p["sport"] == 68 and p["dport"] == 67 and p["smac"] == mac]
        ack_line = re.search(rf"DHCPACK\(infra-eth0\) {re.escape(ip or '-')} {re.escape(mac or '-')}", logs.get("infra", ""))
        lease_line = bool(ip and mac and re.search(rf"^\d+ {re.escape(mac)} {re.escape(ip)} ", logs.get("leases", ""), re.M))
        relay_line = bool(re.search(rf"DHCP relay(?: at)? {re.escape(k['relay'])} -> {re.escape(ip_only(ADDR['SRV-INFRA']['ip']))}",
                                    logs.get("relay", "")))
        resolv = (after or {}).get("resolv", "")
        cases[f"bail_{client}"] = {
            "demarre_sans_adresse_ipv4": bool(before) and before.get("ipv4") == [] and before.get("route_defaut") is None,
            "bail_obtenu_par_dhcp": bool(dhcp) and dhcp.get("rc") == 0 and bool(ip),
            "adresse_du_bon_sous_reseau": bool(ip) and _in_subnet(ip, k["subnet"]) and _ip_between(ip, pool[1], pool[2])
                                          and bound.get("mask") == k["subnet"].split("/")[1],
            "passerelle_recue": bound.get("router") == k["gw"],
            "dns_recu": bound.get("dns") == k["dns"],
            "serveur_dhcp_srv_infra": bound.get("serverid") == ip_only(ADDR["SRV-INFRA"]["ip"]),
            "interface_configuree": bool(after) and {"local": ip, "prefixlen": int(k["subnet"].split("/")[1])} in after.get("ipv4", [])
                                    and after.get("route_defaut") == k["gw"] and f"nameserver {k['dns']}" in resolv,
            "demande_diffusee_sans_adresse": bool(disc),
            "relais_dsw1_vlan_observe": bool(relay_pk) and relay_line,
            "journal_et_bail_srv_infra": bool(ack_line) and lease_line,
        }
        obs[f"bail_{client}"] = {"ip": ip, "masque": bound.get("mask"), "passerelle": bound.get("router"), "dns": bound.get("dns"),
                                 "serveur": bound.get("serverid"), "duree_s": bound.get("lease"), "domaine": bound.get("domain"),
                                 "mac": mac, "giaddr": k["relay"], "paquets_relayes_P5": len(relay_pk), "resolv": resolv}

    # DNS
    def dns(client, name):
        e = one("dns", client=client, nom=name)
        return (e or {}), dig_parse((e or {}).get("sortie", ""))
    g_ext, g_ext_p = dns("GUEST-1", EXTERNAL["name"])
    s_int, s_int_p = dns("STAFF-1", INTRANET["name"])
    s_ext, s_ext_p = dns("STAFF-1", EXTERNAL["name"])
    g_int, g_int_p = dns("GUEST-1", INTRANET["name"])
    ext_dns, infra_dns = logs.get("ext_dns", ""), logs.get("infra", "")
    cases["dns_GUEST-1"] = {
        "nom_externe_resolu": g_ext_p["statut"] == "NOERROR" and g_ext_p["reponses"] == [EXTERNAL["ip"]],
        "par_le_dns_du_bail": g_ext_p["serveur"] == CLIENTS["GUEST-1"]["dns"],
        "requete_vue_par_srv_externe_apres_nat": f"query[A] {EXTERNAL['name']} from {NAT_TO}" in ext_dns,
    }
    cases["dns_STAFF-1"] = {
        "nom_intranet_resolu": s_int_p["statut"] == "NOERROR" and s_int_p["reponses"] == [INTRANET["ip"]],
        "nom_externe_resolu": s_ext_p["statut"] == "NOERROR" and s_ext_p["reponses"] == [EXTERNAL["ip"]],
        "par_le_dns_du_bail": s_int_p["serveur"] == s_ext_p["serveur"] == CLIENTS["STAFF-1"]["dns"],
        "srv_infra_repond_et_relaie": bool(leased["STAFF-1"]) and f"query[A] {INTRANET['name']} from {leased['STAFF-1']}" in infra_dns
                                      and f"forwarded {EXTERNAL['name']} to {EXTERNAL['ip']}" in infra_dns,
    }
    obs["dns"] = {"GUEST-1": {EXTERNAL["name"]: g_ext_p, INTRANET["name"]: g_int_p},
                  "STAFF-1": {INTRANET["name"]: s_int_p, EXTERNAL["name"]: s_ext_p}}

    # Web
    def http(client, target):
        return one("http", client=client, cible=target) or {}
    g_web, s_web, s_int_web, g_int_web = http("GUEST-1", "externe"), http("STAFF-1", "externe"), http("STAFF-1", "intranet"), http("GUEST-1", "intranet")
    ext_from_nat = [e for e in ext_log if e["source"] == NAT_TO and e["hote"] == EXTERNAL["name"]]
    def nat_seen(client, req):
        t0, t1 = req.get("t_debut", 0), req.get("t_fin", 0) + 0.5
        inside = [p for p in window(pk.get("P2" if client == "GUEST-1" else "P4", []), t0, t1)
                  if p["src"] == leased[client] and p["dst"] == EXTERNAL["ip"] and p["dport"] == 80 and "GET " in p["body"]]
        outside = [p for p in window(pk.get("P7", []), t0, t1) if p["src"] == NAT_TO and p["dst"] == EXTERNAL["ip"] and p["dport"] == 80 and "GET " in p["body"]]
        return bool(inside) and bool(outside) and inside[0]["vlan"] == CLIENTS[client]["vlan"]
    cases["web_GUEST-1"] = {
        "page_externe_recue": g_web.get("statut") == 200 and g_web.get("marqueur") is True,
        "via_nat_de_r_edge": nat_seen("GUEST-1", g_web) and any(abs(_ts(e["horodatage"]) - g_web.get("t_debut", 0)) < 5 for e in ext_from_nat),
    }
    cases["web_STAFF-1"] = {
        "page_externe_recue": s_web.get("statut") == 200 and s_web.get("marqueur") is True,
        "via_nat_de_r_edge": nat_seen("STAFF-1", s_web),
        "page_intranet_recue": s_int_web.get("statut") == 200 and s_int_web.get("marqueur") is True,
        "intranet_a_l_adresse_resolue": s_int_web.get("ip") == (s_int_p["reponses"] or [None])[0] == INTRANET["ip"],
        "srv_app_a_servi_le_personnel": any(e["source"] == leased["STAFF-1"] and e["chemin"] == INTRANET["path"] for e in app_log),
    }

    # Intranet refused to the visitor, by the planned access rule
    snaps = {e["moment"]: e for e in ev("compteurs")}
    s0, s1, s2 = snaps.get("avant_intranet_personnel"), snaps.get("apres_intranet_personnel"), snaps.get("apres_intranet_visiteur")
    delta = lambda a, b, rid: (b["regles"].get(rid, 0) - a["regles"].get(rid, 0)) if a and b else None
    gip = leased["GUEST-1"]
    gw2 = window(pk.get("P2", []), s1["t"], s2["t"]) if s1 and s2 else []
    syn = [p for p in gw2 if p["proto"] == "tcp" and p["src"] == gip and p["dst"] == INTRANET["ip"] and p["dport"] == 80 and "Flags [S]," in p["l4"]]
    icmp = [p for p in gw2 if p["proto"] == "icmp" and p["src"] == CLIENTS["GUEST-1"]["relay"] and p["dst"] == gip
            and "admin prohibited" in p["l4"] and p["smac"] == macs.get("d1-svi50")]
    sw4 = window(pk.get("P4", []), s0["t"], s1["t"]) if s0 and s1 else []
    staff_to_app = [p for p in sw4 if p["proto"] == "tcp" and p["src"] == leased["STAFF-1"] and p["dst"] == INTRANET["ip"] and p["dport"] == 80]
    other_rules_g = {rid: delta(s1, s2, rid) for rid in (s2 or {}).get("regles", {}) if rid != GUEST_DENY}
    cases["intranet_refuse_GUEST-1"] = {
        "meme_service_que_le_personnel": bool(g_int_web) and all(g_int_web.get(f) == s_int_web.get(f) for f in ("ip", "hote", "chemin")),
        "client_sans_page": g_int_web.get("statut") is None and g_int_web.get("errno") == "EHOSTUNREACH",
        "requete_arrivee_a_dsw1": len(syn) >= 1 and all(p["vlan"] == VLAN_GUEST for p in syn),
        "refus_icmp_admin_par_dsw1": len(icmp) >= 1,
        "compteur_regle_de_refus": delta(s1, s2, GUEST_DENY) == len(syn) >= 1,
        "aucune_autre_regle_touchee": bool(other_rules_g) and all(v == 0 for v in other_rules_g.values()),
        "le_personnel_passe_par_sa_regle": delta(s0, s1, STAFF_INTRANET) == len(staff_to_app) >= 1 and delta(s0, s1, GUEST_DENY) == 0,
        "aucune_trace_sur_srv_app": bool(gip) and not any(e["source"] == gip for e in app_log)
                                    and not any(p["src"] == gip for p in pk.get("P6", [])),
    }
    obs["http"] = {"GUEST-1": {"externe": g_web, "intranet": g_int_web}, "STAFF-1": {"externe": s_web, "intranet": s_int_web}}
    obs["filtrage"] = {"syn_visiteur_P2": len(syn), "icmp_refus_P2": len(icmp), "delta_refus_visiteur": delta(s1, s2, GUEST_DENY),
                       "delta_intranet_personnel": delta(s0, s1, STAFF_INTRANET), "paquets_personnel_vers_srv_app_P4": len(staff_to_app),
                       "icmp": icmp[0]["l4"] if icmp else None}
    ok = all(all(v.values()) for v in cases.values())
    return {"ok": ok, "cases": cases, "observations": obs}


def _ip_between(ip: str, lo: str, hi: str) -> bool:
    import ipaddress
    try:
        return ipaddress.ip_address(lo) <= ipaddress.ip_address(ip) <= ipaddress.ip_address(hi)
    except ValueError:
        return False


def _ts(iso: str) -> float:
    return dt.datetime.fromisoformat(iso).timestamp()


# --------------------------------------------------------------------------------------------- the trial
def trial(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    cmdlog: list = []
    meta = {"clients": CLIENTS, "pools": POOLS, "bail": LEASE, "noms": {"intranet": INTRANET, "externe": EXTERNAL},
            "nat": {"sources": NAT_SOURCES, "en_plus": NAT_EXTRA, "vers": NAT_TO},
            "acl": {c: {"svi": s["svi"], "regles": [r[0] for r in s["rules"]]} for c, s in ACL.items()},
            "started_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "preflight": preflight()}
    if not meta["preflight"]["ok"]:
        (out / "trial.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
        print("preflight failed:", meta["preflight"]["missing"], file=sys.stderr)
        return 2
    meta["clean_before"] = leftovers()
    if not is_clean(meta["clean_before"]):
        print("environment not clean, run `down` first:", meta["clean_before"], file=sys.stderr)
        (out / "trial.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
        return 2
    files = {"journal": out / "deroulement.jsonl", "infra": out / "srv-infra_dnsmasq.log", "relay": out / "dsw1_relais_dhcp.log",
             "ext_dns": out / "srv-external_dns.log", "app_http": out / "srv-app_http.jsonl", "ext_http": out / "srv-external_http.jsonl",
             "leases": out / "srv-infra_baux.leases"}
    for f in files.values():
        f.unlink(missing_ok=True)
    RUN.mkdir(parents=True, exist_ok=True)
    # dnsmasq runs from / : it writes under RUN, and its files are copied into `out` once it has stopped.
    dns_files = {k: RUN / files[k].name for k in ("infra", "relay", "ext_dns", "leases")}

    def jlog(**k):
        k = {"horodatage": dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds"), **k}
        with files["journal"].open("a", encoding="utf-8") as f:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")
        return k

    procs, rc, macs = [], 1, {}
    nsx = lambda host, *a: ["ip", "netns", "exec", NS[host], *a]

    def start(name, argv):
        p = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        (RUN / f"{name}.proc.pid").write_text(str(p.pid)); procs.append(p)
        return p

    def wait_port(host, proto, port, timeout=10.0):
        end = time.time() + timeout
        while time.time() < end:
            if f":{port} " in run(nsx(host, "ss", f"-l{proto}n"), check=False).stdout:
                return True
            time.sleep(0.1)
        return False

    def addr_state(client):
        k = CLIENTS[client]
        a = json.loads(run(nsx(client, "ip", "-4", "-j", "addr", "show", "dev", k["dev"]), cmdlog).stdout or "[]")
        v4 = [{"local": i["local"], "prefixlen": i["prefixlen"]} for x in a for i in x.get("addr_info", []) if i.get("family") == "inet"]
        r = json.loads(run(nsx(client, "ip", "-4", "-j", "route", "show", "default"), cmdlog).stdout or "[]")
        resolv = Path(ETC_NETNS / k["ns"] / "resolv.conf")
        return {"interface": k["dev"], "ipv4": v4, "route_defaut": r[0].get("gateway") if r else None,
                "resolv": resolv.read_text() if resolv.exists() else None}

    def counters(moment):
        raw = {ch: run(nsx("DSW-1", "iptables", "-L", ch, "-v", "-x", "-n"), cmdlog).stdout for ch in ACL}
        regles = {}
        for t in raw.values():
            regles.update(counters_parse(t))
        e = jlog(evenement="compteurs", moment=moment, t=time.time(), regles=regles, brut=raw)
        return e

    try:
        for argv in up_commands():
            run(argv, cmdlog)
        meta["ovs_show"] = run(["ovs-vsctl", "show"], cmdlog).stdout
        for host, dev in (("GUEST-1", "guest1-eth0"), ("STAFF-1", "staff1-eth0"), ("SRV-INFRA", "infra-eth0"), ("SRV-APP", "app-eth0"),
                          ("DSW-1", "d1-svi50"), ("DSW-1", "d1-svi55"), ("DSW-1", "d1-svi60"), ("DSW-1", "d1-gi01"), ("R-EDGE", "re-wan")):
            macs[dev] = json.loads(run(nsx(host, "ip", "-j", "link", "show", dev), cmdlog).stdout)[0]["address"]
        (out / "macs.json").write_text(json.dumps(macs, indent=2))
        meta["acl_dsw1"] = run(nsx("DSW-1", "iptables", "-S"), cmdlog).stdout
        meta["nat_r_edge"] = run(nsx("R-EDGE", "iptables", "-t", "nat", "-S", "POSTROUTING"), cmdlog).stdout
        (RUN / "udhcpc.sh").write_text(UDHCPC_SCRIPT); (RUN / "udhcpc.sh").chmod(0o755)
        (RUN / "smw_wifi_http.py").write_text(HTTP_CODE)
        (RUN / "smw_wifi_client.py").write_text(CLIENT_CODE)
        for client, k in CLIENTS.items():                    # per-namespace resolv.conf, filled by the DHCP client only
            d = ETC_NETNS / k["ns"]; d.mkdir(parents=True, exist_ok=True); (d / "resolv.conf").write_text("")
            (RUN / client).mkdir(exist_ok=True)
        for p, ns, ifname, _ in CAPTURES:
            argv = ["tcpdump", "-i", ifname, "-nn", "-U", "-s", "1024", "-w", str(out / f"{p}.pcap")]
            start(f"cap_{p}", (["ip", "netns", "exec", ns] if ns else []) + argv)
        time.sleep(1.0)
        start("http_app", nsx("SRV-APP", sys.executable, "-B", str(RUN / "smw_wifi_http.py"), str(files["app_http"]), "80",
                              "Intranet SmartMall", INTRANET["mark"]))
        start("http_ext", nsx("SRV-EXTERNAL", sys.executable, "-B", str(RUN / "smw_wifi_http.py"), str(files["ext_http"]), "80",
                              "Site extérieur de test", EXTERNAL["mark"]))
        start("dns_ext", external_dns_command(dns_files["ext_dns"]))
        start("infra", infra_command(dns_files["infra"], dns_files["leases"]))
        start("relais", relay_command(dns_files["relay"]))
        meta["services_prets"] = {"srv-app:80": wait_port("SRV-APP", "t", 80), "srv-external:80": wait_port("SRV-EXTERNAL", "t", 80),
                                  "srv-external:53": wait_port("SRV-EXTERNAL", "u", 53), "srv-infra:53": wait_port("SRV-INFRA", "u", 53),
                                  "srv-infra:67": wait_port("SRV-INFRA", "u", 67), "dsw-1:67": wait_port("DSW-1", "u", 67)}
        if not all(meta["services_prets"].values()):
            raise RuntimeError(f"services not ready: {meta['services_prets']}")
        time.sleep(0.5)

        # ---- DHCP: each client starts with no address
        for client, k in CLIENTS.items():
            jlog(evenement="adresse_avant", client=client, **addr_state(client))
            env = dict(os.environ, SMW_EVENTS=str(RUN / client), SMW_RESOLV=str(ETC_NETNS / k["ns"] / "resolv.conf"))
            t0 = time.time()
            p = run(nsx(client, "busybox", "udhcpc", "-i", k["dev"], "-f", "-q", "-n", "-t", "5", "-T", "2", "-A", "1",
                        "-s", str(RUN / "udhcpc.sh"), "-x", f"hostname:{client}"), cmdlog, check=False, timeout=40, env=env)
            evs = [env_parse(f.read_text()) for f in sorted((RUN / client).glob("*.env"))]
            (out / f"{client}_bail_udhcpc.env").write_text("\n".join(f.read_text() for f in sorted((RUN / client).glob("*.env"))))
            jlog(evenement="dhcp", client=client, t_debut=t0, t_fin=time.time(), rc=p.returncode, evenements_udhcpc=evs,
                 sortie=(p.stdout + p.stderr).strip()[-1500:])
            jlog(evenement="adresse_apres", client=client, **addr_state(client))

        # ---- DNS with the server each client received (dig reads the namespace's resolv.conf)
        for client, names in (("GUEST-1", (EXTERNAL["name"], INTRANET["name"])), ("STAFF-1", (INTRANET["name"], EXTERNAL["name"]))):
            for name in names:
                t0 = time.time()
                p = run(nsx(client, "dig", "+tries=1", "+time=3", "A", name), cmdlog, check=False)
                jlog(evenement="dns", client=client, nom=name, t_debut=t0, t_fin=time.time(), rc=p.returncode, sortie=p.stdout,
                     **dig_parse(p.stdout))
        state = lambda client, name: next((json.loads(l) for l in files["journal"].read_text(encoding="utf-8").splitlines()
                                           if '"dns"' in l and json.loads(l).get("client") == client and json.loads(l).get("nom") == name), {})

        def http(client, target, ip, spec):
            p = run(nsx(client, sys.executable, "-B", str(RUN / "smw_wifi_client.py"), ip, spec["name"], spec["path"], spec["mark"]),
                    cmdlog, check=False, timeout=15)
            try:
                r = json.loads(p.stdout)
            except json.JSONDecodeError:
                r = {"statut": None, "erreur": "client", "message": (p.stdout + p.stderr)[-500:]}
            return jlog(evenement="http", client=client, cible=target, **r)

        # ---- Web: the external page, at the address each client resolved
        for client in CLIENTS:
            ans = state(client, EXTERNAL["name"]).get("reponses") or [EXTERNAL["ip"]]
            http(client, "externe", ans[0], EXTERNAL)
            time.sleep(0.3)

        # ---- Intranet: the same service for both. STAFF-1 resolved its name; GUEST-1 asks the very same address.
        time.sleep(0.5)
        counters("avant_intranet_personnel")
        staff_ip = (state("STAFF-1", INTRANET["name"]).get("reponses") or [None])[0]
        r = http("STAFF-1", "intranet", staff_ip or INTRANET["ip"], INTRANET)
        time.sleep(0.7)
        counters("apres_intranet_personnel")
        http("GUEST-1", "intranet", r["ip"], INTRANET)
        time.sleep(0.7)
        counters("apres_intranet_visiteur")
        time.sleep(0.5)
        rc = 0
    finally:
        for p in procs:
            p.send_signal(signal.SIGTERM)
        for p in procs:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        for k, f in dns_files.items():
            if f.exists():
                shutil.copyfile(f, files[k])
        down(cmdlog)
        meta["clean_after"] = leftovers()
        meta["ovs_pid_after"] = ovs_pid()
        meta["finished_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        (out / "commands.json").write_text(json.dumps(cmdlog, indent=1, ensure_ascii=False))
        for f in files.values():                             # dnsmasq creates its logs 0640
            if f.exists():
                f.chmod(0o644)
    caps = {}
    for p, ns, ifname, _ in CAPTURES:
        pc = out / f"{p}.pcap"
        txt = run(["tcpdump", "-nn", "-e", "-v", "-tt", "-A", "-r", str(pc)], check=False).stdout if pc.exists() else ""
        (out / f"{p}_{ifname}.txt").write_text(txt)
        caps[p] = txt
    read = lambda f: f.read_text(encoding="utf-8", errors="replace") if f.exists() else ""
    journal = [json.loads(l) for l in read(files["journal"]).splitlines() if l.strip()]
    res = analyze(journal, {k: read(f) for k, f in files.items() if k != "journal"}, caps, macs)
    res["clean_after"] = is_clean(meta["clean_after"])
    res["ovs_pid_unchanged"] = meta["preflight"]["ovs_pid"] == meta["ovs_pid_after"]
    res["ok"] = res["ok"] and rc == 0 and res["clean_after"] and res["ovs_pid_unchanged"]
    meta["result"] = res
    (out / "trial.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(json.dumps({"ok": res["ok"], "cases": res["cases"], "clean_after": res["clean_after"],
                      "ovs_pid_unchanged": res["ovs_pid_unchanged"]}, indent=1, ensure_ascii=False))
    return 0 if res["ok"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", choices=["plan", "preflight", "trial", "down", "check-clean"])
    ap.add_argument("--out", type=Path, default=Path("/tmp/smw_wifi_trial"))
    a = ap.parse_args(argv)
    if a.action == "plan":
        for argv_ in up_commands():
            print(" ".join(argv_))
        print("# services")
        for argv_ in (relay_command(Path("<out>/dsw1_relais_dhcp.log")), infra_command(Path("<out>/srv-infra_dnsmasq.log"), Path("<out>/srv-infra_baux.leases")),
                      external_dns_command(Path("<out>/srv-external_dns.log"))):
            print(" ".join(argv_))
        print("# teardown")
        for argv_ in down_commands():
            print(" ".join(argv_))
        return 0
    if a.action == "preflight":
        r = preflight(); print(json.dumps(r, indent=2)); return 0 if r["ok"] else 1
    if a.action == "down":
        down(); lo = leftovers(); print(json.dumps(lo)); return 0 if is_clean(lo) else 1
    if a.action == "check-clean":
        lo = leftovers(); print(json.dumps(lo)); return 0 if is_clean(lo) else 1
    return trial(a.out)


if __name__ == "__main__":
    sys.exit(main())
