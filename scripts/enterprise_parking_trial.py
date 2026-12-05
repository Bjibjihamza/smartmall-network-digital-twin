#!/usr/bin/env python3
"""SmartMall Enterprise, healthy-operation trial 3: the parking barrier, by badge (local) and from PC-SEC (remote).

Builds only the planned main path of topology v1 between the command post and the IoT controller
(docs/enterprise_study/TOPOLOGY_PROPOSAL.md §5, F-PARK; HEALTHY_OPERATION.md §3):

    PC-SEC --(VLAN 81 access)-- SW-SEC ==(trunk)== DSW-1 (routes 81 <-> 70) ==(trunk)== SW-IOT --(VLAN 70 access)-- IOT-GW

with Linux network namespaces, veth pairs and three Open vSwitch bridges, all named with the prefix "smp"
so nothing else on the machine is touched. The badge reader (BADGE-PARKING), the barrier (DOOR-PARKING)
and its position sensor (CAPTEUR-PARKING) are NOT on the network [HC-12]: they are objects of the controller
program running in the IOT-GW namespace. A driver presents badges through a local FIFO (the reader), the
barrier is a motor with a travel time, and the sensor samples the barrier and reports what it reads.

Three cases, in this order, then a clean teardown:
  1. authorised badge while the network is unavailable (DSW-1's end of the SW-IOT uplink is taken down;
     the backup uplink to DSW-2 is not built): the barrier opens locally, the sensor reads "ouverte", then
     the barrier closes again; PC-SEC tries to reach IOT-GW before and after the badge and must fail;
  2. refused badge, barrier closed, network back: the sensor still reads "fermée" afterwards;
  3. remote command from PC-SEC: IOT-GW acknowledges it, orders the barrier, and when the sensor reads
     "ouverte" sends the position for that command on the same connection. IOT-GW also sends the sensor
     position to PC-SEC every PERIOD_S seconds; PC-SEC logs the age of the last known position.

Usage (root, on the experiment VM; see docs/enterprise_study/HEALTHY_OPERATION_TRIAL_PARKING.md):
    sudo python3 -B scripts/enterprise_parking_trial.py preflight
    sudo python3 -B scripts/enterprise_parking_trial.py trial --out <dir>
    sudo python3 -B scripts/enterprise_parking_trial.py down
    sudo python3 -B scripts/enterprise_parking_trial.py check-clean
    python3 scripts/enterprise_parking_trial.py plan             # print every command, no root, no change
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

PREFIX = "smp"
OTHER_PREFIXES = ("sme", "smc")     # the payment and camera trials: must be absent too, for a clean VM
CMD_PORT, POS_PORT = 7000, 7001     # T: command over TCP, periodic position over UDP (O-03 open)
PERIOD_S = 2.0                      # T: periodic position report every 2 s (HC-12 says "every N s")
TRAVEL_S = 1.0                      # T: time the barrier takes to open or close
HOLD_S = 2.0                        # T: the barrier closes again by itself 2 s after it is open
CONFIRM_TIMEOUT_S = 5.0             # T: IOT-GW waits at most 5 s for the sensor before answering "non confirmée"
FRESH_S = PERIOD_S + 0.5            # T: a known position is "fresh" on PC-SEC if younger than one period + 0.5 s
BADGE_OK, BADGE_KO = "BADGE-0042", "BADGE-9999"   # T: one authorised badge, one unknown badge

# --------------------------------------------------------------------------------------------- plan
# Provenance: F = documented fact (CDC / .pkt via the study), D = deduced from the design,
# HC = design hypothesis of the v1 proposal, T = choice made for this trial (not documented).
ADDR = {
    "PC-SEC":      {"ip": "10.20.81.10/27", "gw": "10.20.81.1", "src": "F (.pkt)"},
    "IOT-GW":      {"ip": "10.20.70.10/27", "gw": "10.20.70.1", "src": "F (address: target catalogue; VLAN 70 /27 and gateway .1: F)"},
    "DSW-1.svi81": {"ip": ["10.20.81.2/27", "10.20.81.1/27"], "src": "F (SVI .2; .1 virtual gateway, DSW-1 HSRP active: D)"},
    "DSW-1.svi70": {"ip": ["10.20.70.2/27", "10.20.70.1/27"], "src": "F (SVI .2; .1 virtual gateway, DSW-1 HSRP active: D)"},
}
VLAN_IOT, VLAN_SEC, VLAN_CAM, VLAN_NATIVE = 70, 81, 80, 999

NS = {"PC-SEC": f"{PREFIX}-pcsec", "IOT-GW": f"{PREFIX}-iotgw", "DSW-1": f"{PREFIX}-dsw1"}
BR = {"SW-SEC": f"{PREFIX}-swsec", "DSW-1": f"{PREFIX}-dsw1", "SW-IOT": f"{PREFIX}-swiot"}
TRUNK_SEC = ["vlan_mode=native-untagged", f"tag={VLAN_NATIVE}", f"trunks={VLAN_NATIVE},{VLAN_CAM},{VLAN_SEC}"]   # SW-SEC carries 80 and 81
TRUNK_IOT = ["vlan_mode=native-untagged", f"tag={VLAN_NATIVE}", f"trunks={VLAN_NATIVE},{VLAN_IOT}"]              # minimal list
VETH = [
    ("pcsec-eth0", ("ns", NS["PC-SEC"]), "ssec-p2", ("br", BR["SW-SEC"], [f"tag={VLAN_SEC}"]), "ACC-PC-SEC"),
    ("ssec-up1", ("br", BR["SW-SEC"], TRUNK_SEC), "d1-dsec", ("br", BR["DSW-1"], TRUNK_SEC), "UP1-SW-SEC"),
    ("d1-diot", ("br", BR["DSW-1"], TRUNK_IOT), "siot-up1", ("br", BR["SW-IOT"], TRUNK_IOT), "UP1-SW-IOT"),
    ("iotgw-eth0", ("ns", NS["IOT-GW"]), "siot-p1", ("br", BR["SW-IOT"], [f"tag={VLAN_IOT}"]), "ACC-IOT-GW"),
    ("d1-svi81", ("ns", NS["DSW-1"]), "d1-svi81b", ("br", BR["DSW-1"], [f"tag={VLAN_SEC}"]), None),   # SVI 81 inside DSW-1
    ("d1-svi70", ("ns", NS["DSW-1"]), "d1-svi70b", ("br", BR["DSW-1"], [f"tag={VLAN_IOT}"]), None),   # SVI 70 inside DSW-1
]
CUT = "d1-diot"                     # network unavailable = DSW-1's end of UP1-SW-IOT down (UP2 to DSW-2 not built)
CAPTURES = [
    ("P1", "ssec-p2", "accès PC-SEC → SW-SEC (VLAN 81, non étiqueté)"),
    ("P2", "ssec-up1", "uplink SW-SEC → DSW-1 (trunk)"),
    ("P3", "siot-up1", "uplink DSW-1 → SW-IOT (trunk : VLAN 70), coupé au cas 1"),
    ("P4", "siot-p1", "accès IOT-GW (VLAN 70, non étiqueté)"),
]
# The remote path, hop by hop, with its capture point and the VLAN expected there (None = untagged access).
PATH = [("PC-SEC", "SW-SEC", "P1", None), ("SW-SEC", "DSW-1", "P2", VLAN_SEC),
        ("DSW-1", "SW-IOT", "P3", VLAN_IOT), ("SW-IOT", "IOT-GW", "P4", None)]
RUN = Path("/run/smp_parking")


def ip_only(cidr: str) -> str:
    return cidr.split("/")[0]


def up_commands() -> list[list[str]]:
    """Ordered commands (argv lists) that build the path. Pure: used by `plan`, `trial` and the tests."""
    c: list[list[str]] = []
    nsx = lambda ns, *a: ["ip", "netns", "exec", ns, *a]
    for ns in NS.values():
        c.append(["ip", "netns", "add", ns])
        c.append(nsx(ns, "ip", "link", "set", "lo", "up"))
        c.append(nsx(ns, "sysctl", "-q", "-w", "net.ipv6.conf.all.disable_ipv6=1"))   # keep the captures to the trial's IPv4
        c.append(nsx(ns, "sysctl", "-q", "-w", "net.ipv6.conf.default.disable_ipv6=1"))
    for a, wa, b, wb, _ in VETH:
        c.append(["ip", "link", "add", a, "type", "veth", "peer", "name", b])
    for a, wa, b, wb, _ in VETH:              # root-side ends: no IPv6 either (no router solicitations in the captures)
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
        c.append(["ip", "link", "set", br, "up"])
    for host, dev in (("PC-SEC", "pcsec-eth0"), ("IOT-GW", "iotgw-eth0")):
        c.append(nsx(NS[host], "ip", "addr", "add", ADDR[host]["ip"], "dev", dev))
        c.append(nsx(NS[host], "ip", "route", "add", "default", "via", ADDR[host]["gw"]))
    for svi, dev in (("DSW-1.svi81", "d1-svi81"), ("DSW-1.svi70", "d1-svi70")):
        for a in ADDR[svi]["ip"]:
            c.append(nsx(NS["DSW-1"], "ip", "addr", "add", a, "dev", dev))
    c.append(nsx(NS["DSW-1"], "sysctl", "-q", "-w", "net.ipv4.ip_forward=1"))
    return c


def cut_commands(available: bool) -> list[list[str]]:
    return [["ip", "link", "set", CUT, "up" if available else "down"]]


def down_commands() -> list[list[str]]:
    c = [["ovs-vsctl", "--timeout=10", *sum((["--", "--if-exists", "del-br", b] for b in BR.values()), [])]]
    c += [["ip", "netns", "delete", ns] for ns in NS.values()]
    for a, wa, b, wb, _ in VETH:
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


def preflight() -> dict:
    tools = {t: shutil.which(t) for t in ("ip", "ovs-vsctl", "tcpdump", "python3", "ss", "ping")}
    res = {"tools": tools, "euid": os.geteuid() if hasattr(os, "geteuid") else None}
    res["ovs"] = run(["ovs-vsctl", "--timeout=5", "show"], check=False).returncode == 0 if tools["ovs-vsctl"] else False
    res["ovs_pid"] = ovs_pid()
    res["kernel"] = os.uname().release if hasattr(os, "uname") else None
    res["missing"] = [t for t, p in tools.items() if not p]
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
                          if any(k in l for k in ("smp_parking_", "smc_camera_", "sme_payment_")) and "ps -eo" not in l]}


def is_clean(lo: dict) -> bool:
    return not any(lo.values())


def down(log: list | None = None) -> None:
    for pidf in Path("/run").glob("smp_parking_*.pid"):
        try:
            os.kill(int(pidf.read_text().strip()), signal.SIGTERM)
        except (ProcessLookupError, ValueError):
            pass
        pidf.unlink(missing_ok=True)
    for argv in down_commands():
        run(argv, log, check=False)
    shutil.rmtree(RUN, ignore_errors=True)


# --------------------------------------------------------------------------------------------- embedded programs
COMMON = r'''
import datetime, json, sys, time
iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat(timespec="milliseconds")
def logger(path):
    def log(**k):
        k = {"horodatage": iso(time.time()), **k}
        with open(path, "a", encoding="utf-8") as f: f.write(json.dumps(k, ensure_ascii=False) + "\n")
        return k
    return log
'''

# IOT-GW: the controller and its three local objects. Only the command server and the periodic report use the network.
CONTROLLER_CODE = COMMON + r'''
import os, socket, threading
LOG, READER, CONSOLE, CMD_PORT, PCSEC, POS_PORT, PERIOD, TRAVEL, HOLD, TIMEOUT, AUTH, ALLOWED = sys.argv[1:13]
CMD_PORT, POS_PORT, PERIOD, TRAVEL, HOLD, TIMEOUT = int(CMD_PORT), int(POS_PORT), float(PERIOD), float(TRAVEL), float(HOLD), float(TIMEOUT)
AUTH = set(AUTH.split(","))
log = logger(LOG)

class Barrier:                                   # DOOR-PARKING: a motor; it knows only its physical position
    def __init__(self):
        self.position, self.lock, self.closer = "fermée", threading.Lock(), None
    def order(self, action, origin, command=None):
        log(objet="DOOR-PARKING", canal="local", evenement="ordre_barriere", action=action, origine=origin, commande=command)
        threading.Thread(target=self._move, args=(action, origin), daemon=True).start()
    def _move(self, action, origin):
        target = "ouverte" if action == "ouvrir" else "fermée"
        with self.lock:
            if self.position == target: return
            self.position = "en mouvement"
            time.sleep(TRAVEL)
            self.position = target
        if target == "ouverte":                  # closes again by itself after HOLD seconds
            t = threading.Timer(HOLD, self.order, args=("fermer", "refermeture_automatique")); t.daemon = True; t.start()

class Sensor:                                    # CAPTEUR-PARKING: reads the barrier, reports changes to the controller
    def __init__(self, barrier):
        self.barrier, self.position, self.since, self.cond = barrier, barrier.position, time.time(), threading.Condition()
        log(objet="CAPTEUR-PARKING", canal="local", evenement="capteur", position=self.position, depuis=iso(self.since))
        threading.Thread(target=self._sample, daemon=True).start()
    def _sample(self):
        while True:
            p = self.barrier.position
            if p != self.position:
                with self.cond:
                    self.position, self.since = p, time.time()
                    log(objet="CAPTEUR-PARKING", canal="local", evenement="capteur", position=p, depuis=iso(self.since))
                    self.cond.notify_all()
            time.sleep(0.02)
    def read(self):
        with self.cond: return self.position, self.since, time.time()
    def wait_for(self, position, timeout):
        end = time.time() + timeout
        with self.cond:
            while self.position != position:
                left = end - time.time()
                if left <= 0: return None
                self.cond.wait(left)
            return self.since

barrier = Barrier(); sensor = Sensor(barrier)

def reader():                                    # BADGE-PARKING: a badge presented = one line in the local FIFO
    while True:
        with open(READER, encoding="utf-8") as f:
            for line in f:
                badge = line.strip()
                if not badge: continue
                log(objet="BADGE-PARKING", canal="local", evenement="badge_presente", badge=badge)
                if badge in AUTH:
                    log(objet="IOT-GW", canal="local", evenement="badge_accepte", badge=badge)
                    barrier.order("ouvrir", "badge")
                else:
                    log(objet="IOT-GW", canal="local", evenement="badge_refuse", badge=badge, ordre_barriere=False)

def console():                                   # local maintenance console: "lire" logs what the sensor reads now
    while True:
        with open(CONSOLE, encoding="utf-8") as f:
            for line in f:
                if line.strip() == "lire":
                    p, since, now = sensor.read()
                    log(objet="CAPTEUR-PARKING", canal="local", evenement="lecture_capteur", position=p, depuis=iso(since), lu_a=iso(now))

def periodic():                                  # position report to PC-SEC every PERIOD seconds (network)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); seq = 0
    while True:
        seq += 1
        p, since, now = sensor.read()
        msg = {"type": "position_periodique", "source": "CAPTEUR-PARKING", "seq": seq, "position": p, "depuis": iso(since), "mesure_a": iso(now)}
        try:
            s.sendto((json.dumps(msg, ensure_ascii=False) + "\n").encode(), (PCSEC, POS_PORT)); res = "envoyee"
        except OSError as e:
            res = "echec_envoi:" + e.strerror
        log(objet="IOT-GW", canal="reseau", evenement="position_periodique", seq=seq, position=p, mesure_a=iso(now), resultat=res)
        time.sleep(max(0.0, now + PERIOD - time.time()))

def serve(conn, addr):
    with conn:
        f = conn.makefile("r", encoding="utf-8")
        try:
            msg = json.loads(f.readline())
        except Exception as e:
            log(objet="IOT-GW", canal="reseau", evenement="commande_illisible", source=addr[0], erreur=repr(e)); return
        cid = msg.get("commande")
        log(objet="IOT-GW", canal="reseau", evenement="commande_recue", source=f"{addr[0]}:{addr[1]}", commande=cid, action=msg.get("action"))
        if addr[0] != ALLOWED or msg.get("action") != "ouvrir":
            conn.sendall((json.dumps({"type": "refus", "commande": cid}) + "\n").encode())
            log(objet="IOT-GW", canal="reseau", evenement="commande_refusee", commande=cid, source=addr[0]); return
        ack = {"type": "accuse", "commande": cid, "recu_a": iso(time.time())}
        conn.sendall((json.dumps(ack, ensure_ascii=False) + "\n").encode())
        log(objet="IOT-GW", canal="reseau", evenement="accuse_envoye", commande=cid)
        barrier.order("ouvrir", "commande_distante", cid)
        since = sensor.wait_for("ouverte", TIMEOUT)
        pos = {"type": "position", "commande": cid, "source": "CAPTEUR-PARKING",
               "position": "ouverte" if since else "non confirmée", "capteur_a": iso(since) if since else None, "envoye_a": iso(time.time())}
        conn.sendall((json.dumps(pos, ensure_ascii=False) + "\n").encode())
        log(objet="IOT-GW", canal="reseau", evenement="position_envoyee", commande=cid, position=pos["position"], capteur_a=pos["capteur_a"])

for target in (reader, console, periodic):
    threading.Thread(target=target, daemon=True).start()
srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); srv.bind(("0.0.0.0", CMD_PORT)); srv.listen(4)
log(objet="IOT-GW", canal="local", evenement="controleur_demarre", badges_autorises=sorted(AUTH), poste_autorise=ALLOWED, periode_s=PERIOD)
while True:
    c, a = srv.accept()
    threading.Thread(target=serve, args=(c, a), daemon=True).start()
'''

# PC-SEC: receives the periodic position and keeps the last known one (its age is computed from it).
LISTEN_CODE = COMMON + r'''
import os, socket
LOG, STATE, PORT = sys.argv[1], sys.argv[2], int(sys.argv[3])
log = logger(LOG)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("0.0.0.0", PORT))
while True:
    data, addr = s.recvfrom(2048)
    t = time.time()
    try: m = json.loads(data)
    except Exception: continue
    age = round(t - datetime.datetime.fromisoformat(m["mesure_a"]).timestamp(), 3)
    log(evenement="position_periodique_recue", source=addr[0], seq=m.get("seq"), position=m.get("position"), mesure_a=m.get("mesure_a"), age_s=age)
    tmp = STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump({"position": m.get("position"), "mesure_a": m.get("mesure_a"), "seq": m.get("seq"), "recu_a": iso(t)}, f)
    os.replace(tmp, STATE)
'''

# PC-SEC: the position it knows now, and how old it is.
KNOWN_CODE = COMMON + r'''
import os
LOG, STATE, LABEL, FRESH = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
log = logger(LOG)
t = time.time()
if not os.path.exists(STATE):
    log(evenement="position_connue", moment=LABEL, position=None, age_s=None, a_jour=False); sys.exit(0)
st = json.load(open(STATE, encoding="utf-8"))
age = round(t - datetime.datetime.fromisoformat(st["mesure_a"]).timestamp(), 3)
log(evenement="position_connue", moment=LABEL, position=st["position"], seq=st["seq"], mesure_a=st["mesure_a"], age_s=age, seuil_s=FRESH, a_jour=age <= FRESH)
'''

# PC-SEC: can it reach IOT-GW? (a TCP connection to the command port, and one ping)
PROBE_CODE = COMMON + r'''
import socket, subprocess
LOG, IP, PORT, LABEL = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
log = logger(LOG)
t0 = time.time()
try:
    s = socket.create_connection((IP, PORT), timeout=2.0); s.close(); tcp, err = True, None
except OSError as e:
    tcp, err = False, repr(e)
ping = subprocess.run(["ping", "-n", "-c", "1", "-W", "1", IP], capture_output=True, text=True).returncode == 0
log(evenement="test_joignabilite", moment=LABEL, cible=f"{IP}:{PORT}", tcp_etabli=tcp, erreur_tcp=err, ping_ok=ping,
    duree_s=round(time.time() - t0, 3), joignable=tcp or ping)
'''

# PC-SEC: the remote command, its acknowledgement and the sensor position, tied together by the command number.
COMMAND_CODE = COMMON + r'''
import socket
LOG, IP, PORT, TIMEOUT = sys.argv[1], sys.argv[2], int(sys.argv[3]), float(sys.argv[4])
log = logger(LOG)
cid = "CMD-PCSEC-" + datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%f")[:-3]
t0 = time.time()
log(evenement="commande_envoyee", commande=cid, action="ouvrir", cible=f"{IP}:{PORT}")
got = []
try:
    s = socket.create_connection((IP, PORT), timeout=3.0); s.settimeout(TIMEOUT)
    s.sendall((json.dumps({"type": "commande", "commande": cid, "action": "ouvrir", "poste": "PC-SEC"}) + "\n").encode())
    f = s.makefile("r", encoding="utf-8")
    while True:
        line = f.readline()
        if not line: break
        m = json.loads(line); t = time.time()
        ev = {"accuse": "accuse_recu", "position": "position_recue"}.get(m.get("type"), "message_recu")
        log(evenement=ev, commande=m.get("commande"), meme_commande=m.get("commande") == cid, position=m.get("position"),
            capteur_a=m.get("capteur_a"), delai_depuis_commande_s=round(t - t0, 3))
        got.append((m.get("type"), m.get("commande"), m.get("position"), t))
        if m.get("type") in ("position", "refus"): break
    s.close()
except OSError as e:
    log(evenement="echec", commande=cid, erreur=repr(e))
types = [g[0] for g in got]
checks = {"accuse_recu": "accuse" in types, "position_recue": "position" in types,
          "accuse_avant_position": types[:2] == ["accuse", "position"],
          "meme_commande": bool(got) and all(g[1] == cid for g in got),
          "position_ouverte": any(g[0] == "position" and g[2] == "ouverte" for g in got)}
log(evenement="verification", commande=cid, verification=checks,
    etat="Ouverture confirmée par le capteur" if all(checks.values()) else "Ouverture non confirmée")
sys.exit(0 if all(checks.values()) else 3)
'''


# --------------------------------------------------------------------------------------------- analysis (pure)
HEAD = re.compile(r"^(?P<ts>\d+\.\d+) (?P<smac>[0-9a-f:]{17}) > (?P<dmac>[0-9a-f:]{17}), (?P<rest>.*)$")
L4 = re.compile(r"(?P<src>\d+\.\d+\.\d+\.\d+)\.(?P<sport>\d+) > (?P<dst>\d+\.\d+\.\d+\.\d+)\.(?P<dport>\d+): (?P<what>.*)$")
ICMP = re.compile(r"(?P<src>\d+\.\d+\.\d+\.\d+) > (?P<dst>\d+\.\d+\.\d+\.\d+): ICMP (?P<what>.*)$")
MSG = re.compile(r'\{"type": "(?P<type>[a-z_]+)", "commande": "(?P<cid>[^"]*)"')


def packets(text: str) -> list[dict]:
    """Packets of a `tcpdump -nn -e -v -tt -A -r` dump: a link/IP header line (epoch time, MACs, VLAN, TTL),
    an indented line with addresses, then the payload in ASCII (searched for the trial's JSON messages)."""
    out, cur = [], None
    for line in text.splitlines():
        m = HEAD.match(line)
        if m:
            rest = m["rest"]
            v, t = re.search(r"vlan (\d+)", rest), re.search(r"ttl (\d+)", rest)
            cur = {"ts": float(m["ts"]), "smac": m["smac"], "dmac": m["dmac"], "vlan": int(v.group(1)) if v else None,
                   "ttl": int(t.group(1)) if t else None, "arp": "ARP" in rest, "proto": None, "src": None, "dst": None,
                   "sport": None, "dport": None, "flags": None, "seq": None, "msgs": [], "line": line.strip()}
            if "proto TCP" in rest: cur["proto"] = "tcp"
            elif "proto UDP" in rest: cur["proto"] = "udp"
            elif "proto ICMP" in rest: cur["proto"] = "icmp"
            out.append(cur)
            continue
        if cur is None:
            continue
        if cur["src"] is None and cur["proto"] in ("tcp", "udp"):
            a = L4.search(line)
            if a:
                cur.update(src=a["src"], dst=a["dst"], sport=int(a["sport"]), dport=int(a["dport"]))
                f = re.search(r"Flags \[([^\]]*)\]", a["what"]); s = re.search(r"seq (\d+)", a["what"])
                cur["flags"] = f.group(1) if f else None
                cur["seq"] = int(s.group(1)) if s and cur["flags"] == "S" else None
                continue
        if cur["src"] is None and cur["proto"] == "icmp":
            a = ICMP.search(line)
            if a:
                cur.update(src=a["src"], dst=a["dst"]); continue
        for mm in MSG.finditer(line):
            cur["msgs"].append((mm["type"], mm["cid"]))
        if '"type": "position_periodique"' in line:
            cur["msgs"].append(("position_periodique", None))
    return out


def window(pk: list[dict], t0: float, t1: float) -> list[dict]:
    return [p for p in pk if t0 <= p["ts"] <= t1]


def _ts(iso: str) -> float:
    return dt.datetime.fromisoformat(iso).timestamp()


def analyze(gw: list[dict], pcsec: list[dict], journal: list[dict], captures: dict[str, str], macs: dict,
            period: float = PERIOD_S, fresh: float = FRESH_S) -> dict:
    """Verdict of the three cases. gw: IOT-GW controller log; pcsec: PC-SEC log; journal: the trial driver's
    log (phases, cut, restore, badges presented); captures: point -> tcpdump text; macs: interface -> MAC."""
    sec_ip, gw_ip = ip_only(ADDR["PC-SEC"]["ip"]), ip_only(ADDR["IOT-GW"]["ip"])
    J = {(e["evenement"], e.get("cas")): _ts(e["horodatage"]) for e in journal}
    pk = {p: packets(captures.get(p, "")) for p, *_ in CAPTURES}
    t = lambda e: _ts(e["horodatage"])
    sensor = [e for e in gw if e.get("evenement") == "capteur"]

    def sensor_between(a, b):
        return [e for e in sensor if a <= t(e) <= b]

    # ---- case 1: authorised badge, network unavailable
    c1a, c1b = J.get(("phase_debut", 1)), J.get(("phase_fin", 1))
    cut, back = J.get(("reseau_coupe", 1)), J.get(("retablissement_demande", 1))   # window: cut confirmed .. restore asked
    b1 = [e for e in gw if c1a and c1a <= t(e) <= c1b]
    probes1 = [e for e in pcsec if e.get("evenement") == "test_joignabilite" and c1a and c1a <= t(e) <= c1b]
    acc = next((e for e in b1 if e["evenement"] == "badge_accepte" and e["badge"] == BADGE_OK), None)
    order1 = next((e for e in b1 if e["evenement"] == "ordre_barriere" and e["origine"] == "badge"), None)
    opened1 = next((e for e in b1 if e["evenement"] == "capteur" and e["position"] == "ouverte"), None)
    closed1 = next((e for e in b1 if e["evenement"] == "capteur" and e["position"] == "fermée" and opened1 and t(e) > t(opened1)), None)
    in_cut = lambda e: bool(cut and back and cut <= t(e) <= back)
    net1 = {p: window(pk[p], cut, back) if cut and back else [] for p in pk}
    to_gw_beyond = [p for p in net1["P3"] + net1["P4"] if p["src"] == sec_ip]
    from_gw_delivered = [p for p in net1["P1"] + net1["P2"] if p["src"] == gw_ip]
    cmd_traffic = [p for pp in net1.values() for p in pp if CMD_PORT in (p["sport"], p["dport"]) and p["src"] == gw_ip]
    known_end1 = next((e for e in pcsec if e.get("evenement") == "position_connue" and e.get("moment") == "fin_cas_1"), None)
    case1 = {
        "reseau_coupe_pendant_le_badge": bool(acc and in_cut(acc) and closed1 and in_cut(closed1)),
        "badge_accepte_localement": bool(acc and acc["canal"] == "local"),
        "ordre_local_d_ouverture": bool(order1 and acc and t(order1) >= t(acc) and order1["canal"] == "local"),
        "capteur_confirme_ouverte": bool(opened1 and order1 and t(opened1) > t(order1)),
        "barriere_refermee": bool(closed1),
        "pc_sec_ne_joint_pas_iot_gw": len(probes1) >= 2 and all(not e["joignable"] and in_cut(e) for e in probes1),
        "aucun_paquet_de_pc_sec_au_dela_de_dsw1": not to_gw_beyond,
        "aucun_paquet_d_iot_gw_vers_le_reseau_sec": not from_gw_delivered and not cmd_traffic,
        "uplink_sw_iot_muet_pendant_la_coupure": not net1["P3"],
        # From the badge to the barrier closed again, the controller's cable carries only its periodic reports:
        # nothing about the badge, the order or the sensor goes on the network.
        "aucun_echange_lie_au_badge": bool(acc and closed1) and all(
            x["proto"] == "udp" and x["dport"] == POS_PORT for x in window(pk["P4"], t(acc) - 0.05, t(closed1) + 0.05)),
    }
    # ---- case 2: refused badge, barrier closed
    c2a, c2b = J.get(("phase_debut", 2)), J.get(("phase_fin", 2))
    b2 = [e for e in gw if c2a and c2a <= t(e) <= c2b]
    reads2 = [e for e in b2 if e["evenement"] == "lecture_capteur"]
    refused = next((e for e in b2 if e["evenement"] == "badge_refuse" and e["badge"] == BADGE_KO), None)
    case2 = {
        "barriere_fermee_au_depart": bool(reads2 and refused and t(reads2[0]) < t(refused) and reads2[0]["position"] == "fermée"),
        "badge_refuse": bool(refused and refused["canal"] == "local"),
        "aucun_ordre_barriere": not any(e["evenement"] == "ordre_barriere" for e in b2),
        "capteur_reste_fermee": bool(refused and reads2 and t(reads2[-1]) > t(refused) and reads2[-1]["position"] == "fermée"
                                     and not sensor_between(c2a, c2b)),
    }
    # ---- case 3: remote command
    c3a, c3b = J.get(("phase_debut", 3)), J.get(("phase_fin", 3))
    sent = next((e for e in pcsec if e.get("evenement") == "commande_envoyee" and c3a and c3a <= t(e) <= c3b), None)
    cid = sent["commande"] if sent else None
    ack_rx = next((e for e in pcsec if e.get("evenement") == "accuse_recu" and e.get("commande") == cid), None)
    pos_rx = next((e for e in pcsec if e.get("evenement") == "position_recue" and e.get("commande") == cid), None)
    verif = next((e for e in pcsec if e.get("evenement") == "verification" and e.get("commande") == cid), None)
    g = {k: next((e for e in gw if e.get("evenement") == k and e.get("commande") == cid), None)
         for k in ("commande_recue", "accuse_envoye", "ordre_barriere", "position_envoyee")}
    opened3 = next((e for e in gw if e.get("evenement") == "capteur" and e["position"] == "ouverte" and g["ordre_barriere"]
                    and t(e) > t(g["ordre_barriere"])), None)
    seq_gw = [g["commande_recue"], g["accuse_envoye"], g["ordre_barriere"], opened3, g["position_envoyee"]]
    net3 = {p: window(pk[p], c3a, c3b) if c3a and c3b else [] for p in pk}
    cmdpk = {p: [x for x in net3[p] if CMD_PORT in (x["sport"] or 0, x["dport"] or 0)] for p in pk}
    first = lambda p, typ: next((x for x in cmdpk[p] if (typ, cid) in x["msgs"]), None)
    order_at = {p: (lambda a, b: bool(a and b and a["ts"] < b["ts"]))(first(p, "accuse"), first(p, "position")) for p in pk}
    syns = {p: sorted({x["seq"] for x in cmdpk[p] if x["seq"] is not None and x["src"] == sec_ip}) for p in pk}
    req = {p: next((x for x in cmdpk[p] if ("commande", cid) in x["msgs"]), None) for p in pk}
    pos3 = {p: first(p, "position") for p in pk}
    case3 = {
        "commande_recue_par_iot_gw": bool(g["commande_recue"] and g["commande_recue"]["source"].split(":")[0] == sec_ip),
        "accuse_puis_position_sur_pc_sec": bool(ack_rx and pos_rx and t(ack_rx) < t(pos_rx)),
        "meme_numero_de_commande": bool(cid and ack_rx and pos_rx and ack_rx["meme_commande"] and pos_rx["meme_commande"]),
        "position_issue_du_capteur": bool(pos_rx and pos_rx["position"] == "ouverte" and opened3 and pos_rx["capteur_a"] == opened3["depuis"]),
        "ordre_cote_iot_gw": all(seq_gw) and all(t(a) <= t(b) for a, b in zip(seq_gw, seq_gw[1:])),
        "verification_pc_sec": bool(verif and all(verif["verification"].values())),
        "accuse_avant_position_aux_4_points": all(order_at.values()),
        "meme_connexion_aux_4_points": bool(syns["P1"]) and all(syns[p] == syns["P1"] for p in syns),
        "commande_routee_81_vers_70": bool(req["P2"] and req["P2"]["vlan"] == VLAN_SEC and req["P2"]["ttl"] == 64
                                           and req["P3"] and req["P3"]["vlan"] == VLAN_IOT and req["P3"]["ttl"] == 63
                                           and req["P3"]["smac"] == macs.get("d1-svi70")),
        "position_routee_70_vers_81": bool(pos3["P3"] and pos3["P3"]["vlan"] == VLAN_IOT and pos3["P3"]["ttl"] == 64
                                           and pos3["P2"] and pos3["P2"]["vlan"] == VLAN_SEC and pos3["P2"]["ttl"] == 63
                                           and pos3["P2"]["smac"] == macs.get("d1-svi81")),
        "acces_non_etiquetes": bool(req["P1"] and req["P1"]["vlan"] is None and req["P4"] and req["P4"]["vlan"] is None),
    }
    # ---- periodic position: received by PC-SEC, age of the last known position
    rx = [e for e in pcsec if e.get("evenement") == "position_periodique_recue"]
    known = [e for e in pcsec if e.get("evenement") == "position_connue"]
    k = {e["moment"]: e for e in known}
    rx_cut = [e for e in rx if in_cut(e)]
    periodic = {
        "recue_hors_coupure": len(rx) >= 3 and all(e["age_s"] < 0.5 for e in rx),
        "aucune_reception_pendant_la_coupure": not rx_cut,
        "position_connue_a_jour_avant_la_commande": bool(k.get("avant_commande") and k["avant_commande"]["a_jour"]),
        "position_connue_perimee_en_fin_de_coupure": bool(known_end1 and not known_end1["a_jour"]),
        "position_connue_a_jour_en_fin_d_essai": bool(k.get("fin_essai") and k["fin_essai"]["a_jour"] and k["fin_essai"]["position"] == "fermée"),
        "transport_routee_70_vers_81": any(x["msgs"] and x["msgs"][0][0] == "position_periodique" and x["vlan"] == VLAN_SEC and x["ttl"] == 63
                                           for x in pk["P2"]),
    }
    cases = {"cas_1_badge_autorise_reseau_coupe": case1, "cas_2_badge_refuse": case2,
             "cas_3_commande_distante": case3, "retour_periodique": periodic}
    passages = []
    for a, b, p, vlan in PATH:
        r, q = req[p], pos3[p]
        passages.append({"passage": f"{a} → {b}", "point": p, "vlan_attendu": vlan,
                         "commande": bool(r) and r["vlan"] == vlan, "accuse_et_position": bool(q) and order_at[p],
                         "paquets": len(cmdpk[p])})
    timeline = {
        "cas_1": {"badge_accepte": acc and acc["horodatage"], "ordre": order1 and order1["horodatage"],
                  "capteur_ouverte": opened1 and opened1["horodatage"], "capteur_fermee": closed1 and closed1["horodatage"],
                  "ouverture_s": round(t(opened1) - t(order1), 3) if opened1 and order1 else None,
                  "tests_pc_sec": [{k2: e.get(k2) for k2 in ("moment", "tcp_etabli", "ping_ok", "erreur_tcp")} for e in probes1],
                  "paquets_pendant_la_coupure": {p: len(v) for p, v in net1.items()}},
        "cas_3": {"commande": cid, "accuse_s": ack_rx and ack_rx["delai_depuis_commande_s"],
                  "position_s": pos_rx and pos_rx["delai_depuis_commande_s"], "capteur_a": pos_rx and pos_rx["capteur_a"]},
        "positions_connues": {e["moment"]: {"position": e["position"], "age_s": e["age_s"], "a_jour": e["a_jour"]} for e in known},
        "ages_reception_periodique_s": [e["age_s"] for e in rx],
    }
    ok = all(all(c.values()) for c in cases.values()) and all(x["commande"] and x["accuse_et_position"] for x in passages)
    return {"ok": ok, "cases": cases, "passages": passages, "timeline": timeline}


# --------------------------------------------------------------------------------------------- trial
def trial(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    cmdlog: list = []
    meta = {"periode_s": PERIOD_S, "course_s": TRAVEL_S, "maintien_ouverte_s": HOLD_S, "seuil_position_a_jour_s": FRESH_S,
            "badges": {"autorise": BADGE_OK, "inconnu": BADGE_KO}, "coupure": f"{CUT} down (UP1-SW-IOT, côté DSW-1)",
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
    logs = {"gw": out / "iot-gw_controleur.jsonl", "pcsec": out / "poste_PC-SEC.jsonl", "journal": out / "deroulement.jsonl"}
    for f in logs.values():
        f.unlink(missing_ok=True)
    RUN.mkdir(parents=True, exist_ok=True)
    reader, console, state = RUN / "lecteur_badge", RUN / "console", RUN / "pcsec_position.json"
    for fifo in (reader, console):
        fifo.unlink(missing_ok=True); os.mkfifo(fifo)
    def journal_log(**k):
        with logs["journal"].open("a", encoding="utf-8") as f:
            f.write(json.dumps({"horodatage": dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds"), **k}, ensure_ascii=False) + "\n")
    procs, rc, macs = [], 1, {}
    gw_ip = ip_only(ADDR["IOT-GW"]["ip"])
    py = lambda host, name, *args, timeout=30: run(["ip", "netns", "exec", NS[host], sys.executable, "-B", str(RUN / name), *map(str, args)],
                                                    cmdlog, check=False, timeout=timeout)
    known = lambda label: py("PC-SEC", "smp_parking_known.py", logs["pcsec"], state, label, FRESH_S)
    probe = lambda label: py("PC-SEC", "smp_parking_probe.py", logs["pcsec"], gw_ip, CMD_PORT, label)
    def local(fifo, text):                                     # local to IOT-GW: the badge reader or the maintenance console
        with fifo.open("w", encoding="utf-8") as f:
            f.write(text + "\n")
    gwlog = lambda: [json.loads(l) for l in logs["gw"].read_text(encoding="utf-8").splitlines() if l.strip()] if logs["gw"].exists() else []

    def wait_sensor(position, after, timeout=10.0):
        end = time.time() + timeout
        while time.time() < end:
            if any(e["evenement"] == "capteur" and e["position"] == position and _ts(e["horodatage"]) > after for e in gwlog()):
                return True
            time.sleep(0.05)
        return False

    def link_state(name):
        j = json.loads(run(["ip", "-j", "link", "show", name], cmdlog).stdout)[0]
        return {"interface": name, "operstate": j.get("operstate"), "flags": j.get("flags")}

    try:
        for argv in up_commands():
            run(argv, cmdlog)
        meta["ovs_show"] = run(["ovs-vsctl", "show"], cmdlog).stdout
        for host, dev in (("PC-SEC", "pcsec-eth0"), ("IOT-GW", "iotgw-eth0"), ("DSW-1", "d1-svi81"), ("DSW-1", "d1-svi70")):
            macs[dev] = json.loads(run(["ip", "netns", "exec", NS[host], "ip", "-j", "link", "show", dev], cmdlog).stdout)[0]["address"]
        (out / "macs.json").write_text(json.dumps(macs, indent=2))
        for name, src in (("smp_parking_gw.py", CONTROLLER_CODE), ("smp_parking_listen.py", LISTEN_CODE), ("smp_parking_known.py", KNOWN_CODE),
                          ("smp_parking_probe.py", PROBE_CODE), ("smp_parking_cmd.py", COMMAND_CODE)):
            (RUN / name).write_text(src)
        for p, ifname, _ in CAPTURES:
            cp = subprocess.Popen(["tcpdump", "-i", ifname, "-nn", "-U", "-s", "512", "-w", str(out / f"{p}.pcap")], stderr=subprocess.DEVNULL)
            Path(f"/run/smp_parking_cap_{p}.pid").write_text(str(cp.pid)); procs.append(cp)
        time.sleep(1.0)
        lis = subprocess.Popen(["ip", "netns", "exec", NS["PC-SEC"], sys.executable, "-B", str(RUN / "smp_parking_listen.py"),
                                str(logs["pcsec"]), str(state), str(POS_PORT)])
        Path("/run/smp_parking_listen.pid").write_text(str(lis.pid)); procs.append(lis)
        gw = subprocess.Popen(["ip", "netns", "exec", NS["IOT-GW"], sys.executable, "-B", str(RUN / "smp_parking_gw.py"),
                               str(logs["gw"]), str(reader), str(console), str(CMD_PORT), ip_only(ADDR["PC-SEC"]["ip"]), str(POS_PORT),
                               str(PERIOD_S), str(TRAVEL_S), str(HOLD_S), str(CONFIRM_TIMEOUT_S), BADGE_OK, ip_only(ADDR["PC-SEC"]["ip"])])
        Path("/run/smp_parking_gw.pid").write_text(str(gw.pid)); procs.append(gw)
        for _ in range(50):
            if f":{CMD_PORT} " in run(["ip", "netns", "exec", NS["IOT-GW"], "ss", "-ltn"], check=False).stdout:
                break
            time.sleep(0.1)
        time.sleep(3 * PERIOD_S)                                   # a few periodic reports before the cases
        known("initial")

        # ---- case 1: authorised badge, network unavailable
        journal_log(evenement="phase_debut", cas=1, titre="Badge autorisé, réseau indisponible")
        for argv in cut_commands(False):
            run(argv, cmdlog)
        time.sleep(0.5)
        journal_log(evenement="reseau_coupe", cas=1, etats=[link_state(CUT), link_state("siot-up1")])
        probe("pendant_coupure_avant_badge")
        local(console, "lire"); time.sleep(0.2)
        t_badge = time.time()
        journal_log(evenement="badge_presente", cas=1, badge=BADGE_OK)
        local(reader, BADGE_OK)
        meta["cas1_ouverte"] = wait_sensor("ouverte", t_badge)
        meta["cas1_refermee"] = wait_sensor("fermée", t_badge + TRAVEL_S)
        probe("pendant_coupure_apres_badge")
        time.sleep(PERIOD_S)
        known("fin_cas_1")
        journal_log(evenement="retablissement_demande", cas=1)
        for argv in cut_commands(True):
            run(argv, cmdlog)
        journal_log(evenement="reseau_retabli", cas=1, etats=[link_state(CUT), link_state("siot-up1")])
        time.sleep(0.3)
        journal_log(evenement="phase_fin", cas=1)
        time.sleep(2 * PERIOD_S)                                   # periodic reports flow again

        # ---- case 2: refused badge, barrier closed
        journal_log(evenement="phase_debut", cas=2, titre="Badge refusé, barrière fermée")
        local(console, "lire"); time.sleep(0.3)
        journal_log(evenement="badge_presente", cas=2, badge=BADGE_KO)
        local(reader, BADGE_KO)
        time.sleep(TRAVEL_S + HOLD_S)                              # as long as an opening would take
        local(console, "lire"); time.sleep(0.3)
        journal_log(evenement="phase_fin", cas=2)

        # ---- case 3: remote command from PC-SEC
        time.sleep(0.5)
        journal_log(evenement="phase_debut", cas=3, titre="Commande distante, réseau disponible")
        known("avant_commande")
        t_cmd = time.time()
        meta["commande_exit"] = py("PC-SEC", "smp_parking_cmd.py", logs["pcsec"], gw_ip, CMD_PORT, CONFIRM_TIMEOUT_S + 2).returncode
        meta["cas3_refermee"] = wait_sensor("fermée", t_cmd + TRAVEL_S)
        time.sleep(PERIOD_S + 0.5)
        known("fin_essai")
        journal_log(evenement="phase_fin", cas=3)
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
        down(cmdlog)
        meta["clean_after"] = leftovers()
        meta["ovs_pid_after"] = ovs_pid()
        meta["finished_utc"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        (out / "commands.json").write_text(json.dumps(cmdlog, indent=1, ensure_ascii=False))
    caps = {}
    for p, ifname, _ in CAPTURES:
        pc = out / f"{p}.pcap"
        txt = run(["tcpdump", "-nn", "-e", "-v", "-tt", "-A", "-r", str(pc)], check=False).stdout if pc.exists() else ""
        (out / f"{p}_{ifname}.txt").write_text(txt)
        caps[p] = txt
    read = lambda f: [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()] if f.exists() else []
    res = analyze(read(logs["gw"]), read(logs["pcsec"]), read(logs["journal"]), caps, macs)
    res["clean_after"] = is_clean(meta["clean_after"])
    res["ovs_pid_unchanged"] = meta["preflight"]["ovs_pid"] == meta["ovs_pid_after"]
    res["ok"] = res["ok"] and rc == 0 and res["clean_after"] and res["ovs_pid_unchanged"]
    meta["result"] = res
    (out / "trial.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(json.dumps({"ok": res["ok"], "cases": res["cases"], "timeline": res["timeline"],
                      "clean_after": res["clean_after"], "ovs_pid_unchanged": res["ovs_pid_unchanged"]}, indent=1, ensure_ascii=False))
    return 0 if res["ok"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", choices=["plan", "preflight", "trial", "down", "check-clean"])
    ap.add_argument("--out", type=Path, default=Path("/tmp/smp_parking_trial"))
    a = ap.parse_args(argv)
    if a.action == "plan":
        for argv_ in up_commands():
            print(" ".join(argv_))
        print("# network unavailable / available again")
        for argv_ in cut_commands(False) + cut_commands(True):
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
