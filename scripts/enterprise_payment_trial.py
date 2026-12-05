#!/usr/bin/env python3
"""SmartMall Enterprise, first healthy-operation trial: a test payment from POS-A to SRV-EXTERNAL.

Builds only the planned main path of topology v1 (docs/enterprise_study/TOPOLOGY_PROPOSAL.md §5.1):

    POS-A --(VLAN 31 access)-- SW-COM-N ==(trunk, native 999)== DSW-1 --10.255.0.0/30-- R-EDGE (NAT)
          --198.51.100.0/30-- R-ISP --203.0.113.0/24-- SRV-EXTERNAL (203.0.113.10)

with Linux network namespaces, veth pairs and two Open vSwitch bridges, all named with the prefix
"sme" so nothing else on the machine is touched. Then POS-A sends one HTTP test transaction (till
identifier + unique reference), the service logs it and answers "acceptée" with the reference it
received, and POS-A declares the payment confirmed only after checking that answer. tcpdump captures
at five points tell which passages were directly observed.

Usage (root, on the experiment VM; see docs/enterprise_study/HEALTHY_OPERATION_TRIAL_POS_A.md):
    sudo -n /usr/bin/python3 -B scripts/enterprise_payment_trial.py preflight
    sudo -n /usr/bin/python3 -B scripts/enterprise_payment_trial.py trial --out <dir> [--ref REF]
    sudo -n /usr/bin/python3 -B scripts/enterprise_payment_trial.py down
    sudo -n /usr/bin/python3 -B scripts/enterprise_payment_trial.py check-clean
    python3 scripts/enterprise_payment_trial.py plan            # print every command, no root, no change

`trial` = check-clean, up, captures, transaction, NAT evidence, down, check-clean, analysis.
The service address is used directly: the tills' DNS server is still open in the study (Q-22).
Nothing here measures latency or injects faults.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

PREFIX = "sme"
SERVICE_PORT = 80

# --------------------------------------------------------------------------------------------- plan
# Every value carries its provenance: F = documented fact (CDC / .pkt via the study),
# D = deduced from the design, T = choice made for this trial (not documented).
ADDR = {
    "POS-A":        {"ip": "10.20.31.10/28", "gw": "10.20.31.1", "src": "T (host address; VLAN 31 /28 and gateway .1: F)"},
    "DSW-1.svi31":  {"ip": ["10.20.31.2/28", "10.20.31.1/28"], "src": "F (SVI .2; .1 virtual gateway, DSW-1 HSRP active)"},
    "DSW-1.gi01":   {"ip": "10.255.0.2/30", "src": "D (R-EDGE side is 10.255.0.1, F)"},
    "R-EDGE.gi01":  {"ip": "10.255.0.1/30", "src": "F (DSW default route 10.255.0.1)"},
    "R-EDGE.wan":   {"ip": "198.51.100.2/30", "src": "T (subnet 198.51.100.0/30: F; host order: T)"},
    "R-ISP.cust":   {"ip": "198.51.100.1/30", "src": "T (subnet F)"},
    "R-ISP.srv":    {"ip": "203.0.113.1/24", "src": "T (subnet 203.0.113.0/24: F)"},
    "SRV-EXTERNAL": {"ip": "203.0.113.10/24", "gw": "203.0.113.1", "src": "F (service address)"},
}
# ACL 10 of the mock-up: sources translated by R-EDGE (VLAN 31, 32, 50, 55) [F]; 33, 34 to add [HC-01].
NAT_SOURCES = ["10.20.31.0/28", "10.20.32.0/28", "10.20.50.0/24", "10.20.55.0/27"]
NAT_TO = "198.51.100.2"
VLAN_POS_A, VLAN_NATIVE = 31, 999

NS = {"POS-A": f"{PREFIX}-posa", "DSW-1": f"{PREFIX}-dsw1", "R-EDGE": f"{PREFIX}-redge",
      "R-ISP": f"{PREFIX}-risp", "SRV-EXTERNAL": f"{PREFIX}-srv"}
BR = {"SW-COM-N": f"{PREFIX}-swcomn", "DSW-1": f"{PREFIX}-dsw1"}
# veth pairs: (name A, where A lives, name B, where B lives, link id of the shared inventory)
# where = ("ns", namespace) or ("br", bridge, ovs-port options)
VETH = [
    ("posa-eth0", ("ns", NS["POS-A"]), "swn-p1", ("br", BR["SW-COM-N"], [f"tag={VLAN_POS_A}"]), "ACC-POS-A"),
    ("swn-up1", ("br", BR["SW-COM-N"], ["vlan_mode=native-untagged", f"tag={VLAN_NATIVE}", f"trunks={VLAN_NATIVE},{VLAN_POS_A}"]),
     "d1-dn1", ("br", BR["DSW-1"], ["vlan_mode=native-untagged", f"tag={VLAN_NATIVE}", f"trunks={VLAN_NATIVE},{VLAN_POS_A}"]), "UP1-SW-COM-N"),
    ("d1-svi31", ("ns", NS["DSW-1"]), "d1-svi31b", ("br", BR["DSW-1"], [f"tag={VLAN_POS_A}"]), None),   # SVI 31 inside DSW-1
    ("d1-gi01", ("ns", NS["DSW-1"]), "re-gi01", ("ns", NS["R-EDGE"]), "EDGE-1"),
    ("re-wan", ("ns", NS["R-EDGE"]), "isp-cust", ("ns", NS["R-ISP"]), "WAN"),
    ("isp-srv", ("ns", NS["R-ISP"]), "srv-eth0", ("ns", NS["SRV-EXTERNAL"]), "EXT"),
]
# Capture points, in path order: (id, namespace or None for the root, interface, what it shows)
CAPTURES = [
    ("P1", None, "swn-p1", "accès POS-A → SW-COM-N (VLAN 31, trame non étiquetée côté caisse)"),
    ("P2", None, "swn-up1", "uplink SW-COM-N → DSW-1 (trame étiquetée 802.1Q VLAN 31)"),
    ("P3", NS["R-EDGE"], "re-gi01", "DSW-1 → R-EDGE, côté intérieur, avant traduction"),
    ("P4", NS["R-EDGE"], "re-wan", "R-EDGE → R-ISP, côté extérieur, après traduction"),
    ("P5", NS["SRV-EXTERNAL"], "srv-eth0", "R-ISP → SRV-EXTERNAL, arrivée au service"),
]
HOPS = [("POS-A", "SW-COM-N", "P1"), ("SW-COM-N", "DSW-1", "P2"), ("DSW-1", "R-EDGE", "P3"),
        ("R-EDGE", "R-ISP", "P4"), ("R-ISP", "SRV-EXTERNAL", "P5")]


def ip_only(cidr: str) -> str:
    return cidr.split("/")[0]


def up_commands(nat_tool: str = "iptables") -> list[list[str]]:
    """Ordered commands (argv lists) that build the path. Pure: used by `plan`, `up` and the tests."""
    c: list[list[str]] = []
    nsx = lambda ns, *a: ["ip", "netns", "exec", ns, *a]
    for ns in NS.values():
        c.append(["ip", "netns", "add", ns])
        c.append(nsx(ns, "ip", "link", "set", "lo", "up"))
    # Bridges are created with their ports in one OVS transaction each (as the main runner does).
    for a, wa, b, wb, _ in VETH:
        c.append(["ip", "link", "add", a, "type", "veth", "peer", "name", b])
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
        c.append(["ip", "link", "set", br, "up"])
    # Addresses and routes.
    c.append(nsx(NS["POS-A"], "ip", "addr", "add", ADDR["POS-A"]["ip"], "dev", "posa-eth0"))
    c.append(nsx(NS["POS-A"], "ip", "route", "add", "default", "via", ADDR["POS-A"]["gw"]))
    for a in ADDR["DSW-1.svi31"]["ip"]:
        c.append(nsx(NS["DSW-1"], "ip", "addr", "add", a, "dev", "d1-svi31"))
    c.append(nsx(NS["DSW-1"], "ip", "addr", "add", ADDR["DSW-1.gi01"]["ip"], "dev", "d1-gi01"))
    c.append(nsx(NS["DSW-1"], "ip", "route", "add", "default", "via", ip_only(ADDR["R-EDGE.gi01"]["ip"])))
    c.append(nsx(NS["R-EDGE"], "ip", "addr", "add", ADDR["R-EDGE.gi01"]["ip"], "dev", "re-gi01"))
    c.append(nsx(NS["R-EDGE"], "ip", "addr", "add", ADDR["R-EDGE.wan"]["ip"], "dev", "re-wan"))
    c.append(nsx(NS["R-EDGE"], "ip", "route", "add", "10.20.0.0/16", "via", ip_only(ADDR["DSW-1.gi01"]["ip"])))
    c.append(nsx(NS["R-EDGE"], "ip", "route", "add", "default", "via", ip_only(ADDR["R-ISP.cust"]["ip"])))
    c.append(nsx(NS["R-ISP"], "ip", "addr", "add", ADDR["R-ISP.cust"]["ip"], "dev", "isp-cust"))
    c.append(nsx(NS["R-ISP"], "ip", "addr", "add", ADDR["R-ISP.srv"]["ip"], "dev", "isp-srv"))
    # R-ISP deliberately has no route to 10.20.0.0/16: without the NAT nothing could come back.
    c.append(nsx(NS["SRV-EXTERNAL"], "ip", "addr", "add", ADDR["SRV-EXTERNAL"]["ip"], "dev", "srv-eth0"))
    c.append(nsx(NS["SRV-EXTERNAL"], "ip", "route", "add", "default", "via", ADDR["SRV-EXTERNAL"]["gw"]))
    for r in ("DSW-1", "R-EDGE", "R-ISP"):
        c.append(nsx(NS[r], "sysctl", "-q", "-w", "net.ipv4.ip_forward=1"))
    # NAT overload on the WAN interface for the ACL 10 sources only.
    if nat_tool == "iptables":
        for src in NAT_SOURCES:
            c.append(nsx(NS["R-EDGE"], "iptables", "-t", "nat", "-A", "POSTROUTING", "-o", "re-wan", "-s", src,
                         "-j", "SNAT", "--to-source", NAT_TO))
    else:
        c.append(nsx(NS["R-EDGE"], "nft", "add", "table", "ip", "sme_nat"))
        c.append(nsx(NS["R-EDGE"], "nft", "add", "chain", "ip", "sme_nat", "post",
                     "{ type nat hook postrouting priority 100 ; }"))
        for src in NAT_SOURCES:
            c.append(nsx(NS["R-EDGE"], "nft", "add", "rule", "ip", "sme_nat", "post", "oifname", "re-wan",
                         "ip", "saddr", src, "counter", "snat", "to", NAT_TO))
    return c


def down_commands() -> list[list[str]]:
    """Bridges first in one checked transaction (lesson of the M4 OVS crash), then namespaces;
    deleting a namespace removes its veth ends, and the peers go with them."""
    c = [["ovs-vsctl", "--timeout=10", *sum((["--", "--if-exists", "del-br", b] for b in BR.values()), [])]]
    c += [["ip", "netns", "delete", ns] for ns in NS.values()]
    for a, wa, b, wb, _ in VETH:            # root-side leftovers, if any
        c.append(["ip", "link", "delete", a])
    return c


# --------------------------------------------------------------------------------------------- execution
def run(argv: list[str], log: list | None = None, check: bool = True, timeout: float = 20) -> subprocess.CompletedProcess:
    p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    if log is not None:
        log.append({"argv": argv, "rc": p.returncode, "out": p.stdout.strip()[-2000:], "err": p.stderr.strip()[-2000:]})
    if check and p.returncode != 0:
        raise RuntimeError(f"command failed ({p.returncode}): {' '.join(argv)}\n{p.stderr}")
    return p


def nat_tool() -> str:
    return "iptables" if shutil.which("iptables") else "nft"


def preflight() -> dict:
    tools = {t: shutil.which(t) for t in ("ip", "ovs-vsctl", "ovs-appctl", "iptables", "nft", "tcpdump", "conntrack", "python3")}
    res = {"tools": tools, "euid": os.geteuid() if hasattr(os, "geteuid") else None}
    res["ovs"] = run(["ovs-vsctl", "--timeout=5", "show"], check=False).returncode == 0 if tools["ovs-vsctl"] else False
    res["ovs_pid"] = ovs_pid()
    res["kernel"] = os.uname().release if hasattr(os, "uname") else None
    missing = [t for t in ("ip", "ovs-vsctl", "tcpdump", "python3") if not tools[t]]
    if not (tools["iptables"] or tools["nft"]):
        missing.append("iptables|nft")
    res["missing"] = missing
    res["ok"] = not missing and res["ovs"] and res["euid"] == 0
    return res


def ovs_pid() -> str | None:
    for f in ("/var/run/openvswitch/ovs-vswitchd.pid", "/run/openvswitch/ovs-vswitchd.pid"):
        if os.path.exists(f):
            return Path(f).read_text().strip()
    return None


def leftovers() -> dict:
    ns = run(["ip", "netns", "list"], check=False).stdout
    brs = run(["ovs-vsctl", "--timeout=5", "list-br"], check=False).stdout.split()
    links = run(["ip", "-br", "link"], check=False).stdout
    names = {n for a, _, b, _, _ in VETH for n in (a, b)}
    return {"netns": [l.split()[0] for l in ns.splitlines() if l.startswith(PREFIX + "-")],
            "bridges": [b for b in brs if b.startswith(PREFIX + "-")],
            "links": [l.split()[0].split("@")[0] for l in links.splitlines() if l.split() and l.split()[0].split("@")[0] in names],
            "processes": [l for l in run(["ps", "-eo", "pid,args"], check=False).stdout.splitlines() if "sme_payment_" in l and "ps -eo" not in l]}


def is_clean(lo: dict) -> bool:
    return not any(lo.values())


def down(log: list | None = None) -> None:
    for pidf in Path("/run").glob("sme_payment_*.pid"):
        try:
            os.kill(int(pidf.read_text().strip()), signal.SIGTERM)
        except (ProcessLookupError, ValueError):
            pass
        pidf.unlink(missing_ok=True)
    for argv in down_commands():
        run(argv, log, check=False)


# --------------------------------------------------------------------------------------------- service and till
SERVICE_CODE = r'''
import json, sys, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
LOG = sys.argv[1]
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds")
        try:
            req = json.loads(body)
            ok = self.path == "/paiement" and req.get("caisse") and req.get("reference")
        except Exception:
            req, ok = {"brut": body.decode("utf-8", "replace")}, False
        resp = {"reference": req.get("reference"), "caisse": req.get("caisse"),
                "resultat": "acceptée" if ok else "refusée", "service": "paiement simulé SRV-EXTERNAL"}
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"horodatage": now, "evenement": "requete_recue", "source": f"{self.client_address[0]}:{self.client_address[1]}",
                                "chemin": self.path, "requete": req, "reponse": resp}, ensure_ascii=False) + "\n")
        out = json.dumps(resp, ensure_ascii=False).encode()
        self.send_response(200 if ok else 400)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers(); self.wfile.write(out)
HTTPServer(("0.0.0.0", int(sys.argv[2])), H).serve_forever()
'''

TILL_CODE = r'''
import json, sys, datetime, urllib.request
LOG, URL, REF = sys.argv[1], sys.argv[2], sys.argv[3]
now = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds")
def log(**k):
    with open(LOG, "a", encoding="utf-8") as f: f.write(json.dumps({"horodatage": now(), **k}, ensure_ascii=False) + "\n")
req = {"caisse": "POS-A", "reference": REF, "montant": "1.00", "devise": "MAD", "nature": "transaction de test"}
log(evenement="demande_envoyee", etat="En attente de confirmation", url=URL, requete=req)
try:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # straight to the service, no proxy
    r = opener.open(urllib.request.Request(URL, data=json.dumps(req).encode(), method="POST",
                    headers={"Content-Type": "application/json"}), timeout=10)
    status, body = r.status, json.loads(r.read())
except Exception as e:
    log(evenement="echec", etat="Paiement non confirmé", erreur=repr(e)); sys.exit(2)
ok = status == 200 and body.get("resultat") == "acceptée" and body.get("reference") == REF and body.get("caisse") == "POS-A"
log(evenement="reponse_recue", statut_http=status, reponse=body,
    verification={"resultat_accepte": body.get("resultat") == "acceptée", "meme_reference": body.get("reference") == REF,
                  "meme_caisse": body.get("caisse") == "POS-A"},
    etat="Paiement confirmé" if ok else "Paiement non confirmé")
sys.exit(0 if ok else 3)
'''


def new_ref() -> str:
    return "TX-POSA-" + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + secrets.token_hex(3).upper()


# --------------------------------------------------------------------------------------------- analysis (pure)
PKT = re.compile(r"(?P<src>\d+\.\d+\.\d+\.\d+)\.(?P<sport>\d+) > (?P<dst>\d+\.\d+\.\d+\.\d+)\.(?P<dport>\d+):")


def parse_capture(text: str) -> dict:
    """Summarise a `tcpdump -nn -e -r` text dump of port-80 traffic: directions, addresses, VLAN tag."""
    out = {"requests": set(), "responses": set(), "vlans": set(), "lines": 0, "payload_ref": False}
    for line in text.splitlines():
        m = PKT.search(line)
        if not m:
            continue
        out["lines"] += 1
        v = re.search(r"vlan (\d+)", line)
        if v:
            out["vlans"].add(int(v.group(1)))
        if m["dport"] == str(SERVICE_PORT):
            out["requests"].add((m["src"], m["dst"]))
        elif m["sport"] == str(SERVICE_PORT):
            out["responses"].add((m["src"], m["dst"]))
    return {k: (sorted(v) if isinstance(v, set) else v) for k, v in out.items()}


def analyze(till: list[dict], service: list[dict], captures: dict[str, str], nat: dict, ref: str) -> dict:
    """Verdict and per-passage evidence. `captures`: point id -> tcpdump text (may be missing)."""
    pos_ip, srv_ip = ip_only(ADDR["POS-A"]["ip"]), ip_only(ADDR["SRV-EXTERNAL"]["ip"])
    expect_src = {"P1": pos_ip, "P2": pos_ip, "P3": pos_ip, "P4": NAT_TO, "P5": NAT_TO}
    caps = {p: parse_capture(captures.get(p, "")) for p, *_ in CAPTURES}
    for p, c in caps.items():
        c["request_seen"] = (expect_src[p], srv_ip) in [tuple(x) for x in c["requests"]]
        c["response_seen"] = (srv_ip, expect_src[p]) in [tuple(x) for x in c["responses"]]
    sent = next((e for e in till if e.get("evenement") == "demande_envoyee"), None)
    got = next((e for e in till if e.get("evenement") == "reponse_recue"), None)
    svc = [e for e in service if (e.get("requete") or {}).get("reference") == ref]
    checks = {
        "till_sent_ref": bool(sent and sent["requete"]["reference"] == ref and sent["requete"]["caisse"] == "POS-A"),
        "service_logged_ref": len(svc) == 1,
        "service_accepted_same_ref": bool(svc and svc[0]["reponse"]["resultat"] == "acceptée" and svc[0]["reponse"]["reference"] == ref),
        "service_saw_nat_source": bool(svc and svc[0]["source"].split(":")[0] == NAT_TO),
        "till_confirmed_after_check": bool(got and got.get("etat") == "Paiement confirmé" and all(got["verification"].values())
                                           and got["reponse"]["reference"] == ref),
        "vlan31_on_trunk": VLAN_POS_A in caps["P2"]["vlans"],
        "untagged_on_access": caps["P1"]["lines"] > 0 and not caps["P1"]["vlans"],
        "nat_translation": caps["P3"]["request_seen"] and caps["P4"]["request_seen"] and bool(nat.get("observed")),
    }
    observed = []
    for a, b, p in HOPS:
        observed.append({"passage": f"{a} → {b}", "point": p, "aller": caps[p]["request_seen"], "retour": caps[p]["response_seen"]})
    last = None
    for h in observed:
        if h["aller"]:
            last = h["passage"]
    if checks["service_logged_ref"]:
        last = "SRV-EXTERNAL (journal du service)"
    if checks["till_confirmed_after_check"]:
        last = "POS-A (réponse vérifiée)"
    return {"reference": ref, "ok": all(checks.values()) and all(h["aller"] and h["retour"] for h in observed),
            "checks": checks, "passages": observed, "last_observed": last, "captures": caps}


# --------------------------------------------------------------------------------------------- trial
def trial(out: Path, ref: str | None) -> int:
    out.mkdir(parents=True, exist_ok=True)
    ref = ref or new_ref()
    cmdlog: list = []
    meta = {"reference": ref, "started_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
            "preflight": preflight()}
    if not meta["preflight"]["ok"]:
        (out / "trial.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
        print("preflight failed:", meta["preflight"]["missing"], file=sys.stderr)
        return 2
    meta["clean_before"] = leftovers()
    if not is_clean(meta["clean_before"]):
        print("environment not clean, run `down` first:", meta["clean_before"], file=sys.stderr)
        (out / "trial.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
        return 2
    tool = nat_tool()
    meta["nat_tool"] = tool
    procs = []
    till_log, svc_log = out / "caisse_POS-A.jsonl", out / "service_SRV-EXTERNAL.jsonl"
    for f in (till_log, svc_log):
        f.unlink(missing_ok=True)
    rc = 1
    try:
        for argv in up_commands(tool):
            run(argv, cmdlog)
        meta["ovs_show"] = run(["ovs-vsctl", "show"], cmdlog).stdout
        # Service in SRV-EXTERNAL.
        code_dir = Path("/run/sme_payment"); code_dir.mkdir(exist_ok=True)
        (code_dir / "sme_payment_service.py").write_text(SERVICE_CODE)
        (code_dir / "sme_payment_till.py").write_text(TILL_CODE)
        svc = subprocess.Popen(["ip", "netns", "exec", NS["SRV-EXTERNAL"], sys.executable, "-B", str(code_dir / "sme_payment_service.py"),
                                str(svc_log), str(SERVICE_PORT)])
        Path("/run/sme_payment_service.pid").write_text(str(svc.pid)); procs.append(svc)
        # Captures.
        for p, ns, ifname, _ in CAPTURES:
            argv = ["tcpdump", "-i", ifname, "-nn", "-U", "-s", "256", "-w", str(out / f"{p}.pcap"), "tcp", "port", str(SERVICE_PORT),
                    "or", "(vlan and tcp port", str(SERVICE_PORT) + ")"]
            argv = (["ip", "netns", "exec", ns] if ns else []) + argv
            cp = subprocess.Popen(argv, stderr=subprocess.DEVNULL)
            Path(f"/run/sme_payment_cap_{p}.pid").write_text(str(cp.pid)); procs.append(cp)
        for _ in range(50):                                  # wait for the service to listen
            if run(["ip", "netns", "exec", NS["SRV-EXTERNAL"], "ss", "-ltn"], check=False).stdout.find(f":{SERVICE_PORT} ") >= 0:
                break
            time.sleep(0.1)
        time.sleep(1.0)                                      # captures armed
        nat_before = nat_counters(tool, cmdlog)
        url = f"http://{ip_only(ADDR['SRV-EXTERNAL']['ip'])}:{SERVICE_PORT}/paiement"
        t = run(["ip", "netns", "exec", NS["POS-A"], sys.executable, "-B", str(code_dir / "sme_payment_till.py"), str(till_log), url, ref],
                cmdlog, check=False, timeout=30)
        meta["till_exit"] = t.returncode
        conn = run(["ip", "netns", "exec", NS["R-EDGE"], "conntrack", "-L", "-p", "tcp", "--dport", str(SERVICE_PORT)], cmdlog, check=False) \
            if shutil.which("conntrack") else None
        nat_after = nat_counters(tool, cmdlog)
        nat = {"tool": tool, "counters_before": nat_before, "counters_after": nat_after,
               "conntrack": conn.stdout if conn and conn.returncode == 0 else None}
        nat["observed"] = nat_after["pos31_packets"] > nat_before["pos31_packets"] or bool(nat["conntrack"] and NAT_TO in nat["conntrack"])
        (out / "nat_R-EDGE.json").write_text(json.dumps(nat, indent=2, ensure_ascii=False))
        time.sleep(1.0)
        rc = 0
    finally:
        for p in procs:
            p.send_signal(signal.SIGTERM)
        for p in procs:
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                p.kill()
        down(cmdlog)
        meta["clean_after"] = leftovers()
        meta["ovs_pid_after"] = ovs_pid()
        meta["finished_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        (out / "commands.json").write_text(json.dumps(cmdlog, indent=1, ensure_ascii=False))
    # Text dumps of the captures, then the analysis.
    caps = {}
    for p, ns, ifname, desc in CAPTURES:
        pc = out / f"{p}.pcap"
        txt = run(["tcpdump", "-nn", "-e", "-r", str(pc)], check=False).stdout if pc.exists() else ""
        (out / f"{p}_{ifname}.txt").write_text(txt)
        caps[p] = txt
    read = lambda f: [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()] if f.exists() else []
    nat = json.loads((out / "nat_R-EDGE.json").read_text()) if (out / "nat_R-EDGE.json").exists() else {}
    res = analyze(read(till_log), read(svc_log), caps, nat, ref)
    res["clean_after"] = is_clean(meta["clean_after"])
    res["ovs_pid_unchanged"] = meta["preflight"]["ovs_pid"] == meta["ovs_pid_after"]
    res["ok"] = res["ok"] and rc == 0 and res["clean_after"] and res["ovs_pid_unchanged"]
    meta["result"] = res
    (out / "trial.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(json.dumps({"reference": ref, "ok": res["ok"], "checks": res["checks"], "last_observed": res["last_observed"],
                      "clean_after": res["clean_after"], "ovs_pid_unchanged": res["ovs_pid_unchanged"]}, indent=2, ensure_ascii=False))
    return 0 if res["ok"] else 1


def nat_counters(tool: str, log: list) -> dict:
    if tool == "iptables":
        o = run(["ip", "netns", "exec", NS["R-EDGE"], "iptables", "-t", "nat", "-L", "POSTROUTING", "-v", "-n", "-x"], log, check=False).stdout
        pk = 0
        for line in o.splitlines():
            if "10.20.31.0/28" in line and "SNAT" in line:
                pk = int(line.split()[0])
        return {"raw": o, "pos31_packets": pk}
    o = run(["ip", "netns", "exec", NS["R-EDGE"], "nft", "list", "table", "ip", "sme_nat"], log, check=False).stdout
    m = re.search(r"10\.20\.31\.0/28.*?packets (\d+)", o)
    return {"raw": o, "pos31_packets": int(m.group(1)) if m else 0}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", choices=["plan", "preflight", "trial", "down", "check-clean"])
    ap.add_argument("--out", type=Path, default=Path("/tmp/sme_payment_trial"))
    ap.add_argument("--ref")
    a = ap.parse_args(argv)
    if a.action == "plan":
        for argv_ in up_commands(nat_tool() if shutil.which("ip") else "iptables"):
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
    return trial(a.out, a.ref)


if __name__ == "__main__":
    sys.exit(main())
