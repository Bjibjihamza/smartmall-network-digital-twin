#!/usr/bin/env python3
"""SmartMall Enterprise, healthy-operation trial 2: CAM-ENTREE recorded by the NVR, latest image viewed from PC-SEC.

Builds only the planned main paths of topology v1 (docs/enterprise_study/TOPOLOGY_PROPOSAL.md §5.2):

    recording     CAM-ENTREE --(VLAN 80 access)-- SW-SEC ==(trunk)== DSW-1 ==(trunk)== SW-SRV --(VLAN 80)-- NVR
                  switched inside VLAN 80, no routing
    consultation  PC-SEC --(VLAN 81 access)-- SW-SEC ==(trunk)== DSW-1 (routes 81 -> 80) ==(trunk)== SW-SRV -- NVR

with Linux network namespaces, veth pairs and three Open vSwitch bridges, all named with the prefix "smc"
so nothing else on the machine is touched. The emulated camera produces a short series of test images
(PNG, each showing and carrying its camera identifier, its number and its production time) and sends
each one to the NVR, which records it on disk and logs it. PC-SEC then asks the NVR for the latest image
of CAM-ENTREE, checks that its content is the one the camera produced and the NVR recorded, and measures
its age (hosts share the VM clock). tcpdump captures at five points tell which passages were observed.

Usage (root, on the experiment VM; see docs/enterprise_study/HEALTHY_OPERATION_TRIAL_CAM_ENTREE.md):
    sudo python3 -B scripts/enterprise_camera_trial.py preflight
    sudo python3 -B scripts/enterprise_camera_trial.py trial --out <dir>
    sudo python3 -B scripts/enterprise_camera_trial.py down
    sudo python3 -B scripts/enterprise_camera_trial.py check-clean
    python3 scripts/enterprise_camera_trial.py plan             # print every command, no root, no change

`trial` = check-clean, up, captures, NVR, camera series, consultation, down, check-clean, analysis.
Simplification: test images travel as HTTP POST requests instead of an RTSP/RTP video stream; the
trial checks delivery, recording and viewing, not a codec or a bit rate (T-08 stays open).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

PREFIX = "smc"
OTHER_PREFIXES = ("sme",)          # the payment trial: must be absent too, for a clean VM
PORT = 8080
CAMERA = "CAM-ENTREE"
COUNT, INTERVAL_S = 8, 0.5          # T: a short series, one image every 0.5 s
CONSULT_DELAY_S = 1.0               # T: PC-SEC asks for the latest image 1 s after the last one was recorded
FRESHNESS_S = 5.0                   # T: threshold of this trial for a "recent" image at consultation (O-02 open)

# --------------------------------------------------------------------------------------------- plan
# Provenance: F = documented fact (CDC / .pkt via the study), D = deduced from the design,
# HC = design hypothesis of the v1 proposal, T = choice made for this trial (not documented).
ADDR = {
    "CAM-ENTREE":  {"ip": "10.20.80.10/27", "gw": "10.20.80.1", "src": "T (host address; VLAN 80 /27 and gateway .1: F; no IP for the camera in the .pkt)"},
    "NVR":         {"ip": "10.20.80.20/27", "gw": "10.20.80.1", "src": "T (host address; NVR in VLAN 80: HC-04)"},
    "PC-SEC":      {"ip": "10.20.81.10/27", "gw": "10.20.81.1", "src": "F (.pkt)"},
    "DSW-1.svi80": {"ip": ["10.20.80.2/27", "10.20.80.1/27"], "src": "F (SVI .2; .1 virtual gateway, DSW-1 HSRP active: D)"},
    "DSW-1.svi81": {"ip": ["10.20.81.2/27", "10.20.81.1/27"], "src": "F (SVI .2; .1 virtual gateway, DSW-1 HSRP active: D)"},
}
VLAN_CAM, VLAN_SEC, VLAN_NATIVE = 80, 81, 999

NS = {"CAM-ENTREE": f"{PREFIX}-cam", "PC-SEC": f"{PREFIX}-pcsec", "NVR": f"{PREFIX}-nvr", "DSW-1": f"{PREFIX}-dsw1"}
BR = {"SW-SEC": f"{PREFIX}-swsec", "DSW-1": f"{PREFIX}-dsw1", "SW-SRV": f"{PREFIX}-swsrv"}
TRUNK_SEC = ["vlan_mode=native-untagged", f"tag={VLAN_NATIVE}", f"trunks={VLAN_NATIVE},{VLAN_CAM},{VLAN_SEC}"]
TRUNK_SRV = ["vlan_mode=native-untagged", f"tag={VLAN_NATIVE}", f"trunks={VLAN_NATIVE},{VLAN_CAM}"]   # minimal list
# veth pairs: (name A, where A lives, name B, where B lives, link id of the shared inventory)
VETH = [
    ("cam-eth0", ("ns", NS["CAM-ENTREE"]), "ssec-p1", ("br", BR["SW-SEC"], [f"tag={VLAN_CAM}"]), "ACC-CAM-ENTREE"),
    ("pcsec-eth0", ("ns", NS["PC-SEC"]), "ssec-p2", ("br", BR["SW-SEC"], [f"tag={VLAN_SEC}"]), "ACC-PC-SEC"),
    ("ssec-up1", ("br", BR["SW-SEC"], TRUNK_SEC), "d1-dsec", ("br", BR["DSW-1"], TRUNK_SEC), "UP1-SW-SEC"),
    ("d1-dsrv", ("br", BR["DSW-1"], TRUNK_SRV), "ssrv-up1", ("br", BR["SW-SRV"], TRUNK_SRV), "UP1-SW-SRV"),
    ("nvr-eth0", ("ns", NS["NVR"]), "ssrv-p1", ("br", BR["SW-SRV"], [f"tag={VLAN_CAM}"]), "ACC-NVR"),
    ("d1-svi80", ("ns", NS["DSW-1"]), "d1-svi80b", ("br", BR["DSW-1"], [f"tag={VLAN_CAM}"]), None),   # SVI 80 inside DSW-1
    ("d1-svi81", ("ns", NS["DSW-1"]), "d1-svi81b", ("br", BR["DSW-1"], [f"tag={VLAN_SEC}"]), None),  # SVI 81 inside DSW-1
]
# Capture points (all on OVS ports, root namespace): (id, interface, what it shows)
CAPTURES = [
    ("P1", "ssec-p1", "accès CAM-ENTREE → SW-SEC (VLAN 80, non étiqueté)"),
    ("P2", "ssec-p2", "accès PC-SEC → SW-SEC (VLAN 81, non étiqueté)"),
    ("P3", "ssec-up1", "uplink SW-SEC → DSW-1 (trunk : VLAN 80 et 81)"),
    ("P4", "ssrv-up1", "uplink DSW-1 → SW-SRV (trunk : VLAN 80)"),
    ("P5", "ssrv-p1", "accès NVR (VLAN 80, non étiqueté)"),
]
# The two planned paths, hop by hop, with the capture point of each hop and the VLAN expected there
# (None = untagged access port).
PATHS = {
    "enregistrement": [("CAM-ENTREE", "SW-SEC", "P1", None), ("SW-SEC", "DSW-1", "P3", VLAN_CAM),
                       ("DSW-1", "SW-SRV", "P4", VLAN_CAM), ("SW-SRV", "NVR", "P5", None)],
    "consultation":   [("PC-SEC", "SW-SEC", "P2", None), ("SW-SEC", "DSW-1", "P3", VLAN_SEC),
                       ("DSW-1", "SW-SRV", "P4", VLAN_CAM), ("SW-SRV", "NVR", "P5", None)],
}


def ip_only(cidr: str) -> str:
    return cidr.split("/")[0]


def up_commands() -> list[list[str]]:
    """Ordered commands (argv lists) that build both paths. Pure: used by `plan`, `trial` and the tests."""
    c: list[list[str]] = []
    nsx = lambda ns, *a: ["ip", "netns", "exec", ns, *a]
    for ns in NS.values():
        c.append(["ip", "netns", "add", ns])
        c.append(nsx(ns, "ip", "link", "set", "lo", "up"))
    for a, wa, b, wb, _ in VETH:
        c.append(["ip", "link", "add", a, "type", "veth", "peer", "name", b])
    for br in BR.values():                    # one OVS transaction per bridge, with its ports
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
    for host, dev in (("CAM-ENTREE", "cam-eth0"), ("NVR", "nvr-eth0"), ("PC-SEC", "pcsec-eth0")):
        c.append(nsx(NS[host], "ip", "addr", "add", ADDR[host]["ip"], "dev", dev))
        c.append(nsx(NS[host], "ip", "route", "add", "default", "via", ADDR[host]["gw"]))
    for svi, dev in (("DSW-1.svi80", "d1-svi80"), ("DSW-1.svi81", "d1-svi81")):
        for a in ADDR[svi]["ip"]:
            c.append(nsx(NS["DSW-1"], "ip", "addr", "add", a, "dev", dev))
    c.append(nsx(NS["DSW-1"], "sysctl", "-q", "-w", "net.ipv4.ip_forward=1"))
    return c


def down_commands() -> list[list[str]]:
    """Bridges first in one checked transaction, then namespaces (their veth ends go with them)."""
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
    tools = {t: shutil.which(t) for t in ("ip", "ovs-vsctl", "tcpdump", "python3", "ss")}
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
                          if ("smc_camera_" in l or "sme_payment_" in l) and "ps -eo" not in l]}


def is_clean(lo: dict) -> bool:
    return not any(lo.values())


def down(log: list | None = None) -> None:
    for pidf in Path("/run").glob("smc_camera_*.pid"):
        try:
            os.kill(int(pidf.read_text().strip()), signal.SIGTERM)
        except (ProcessLookupError, ValueError):
            pass
        pidf.unlink(missing_ok=True)
    for argv in down_commands():
        run(argv, log, check=False)


# --------------------------------------------------------------------------------------------- embedded programs
# Shared by the camera (which draws and sends) and PC-SEC (which reads the embedded identity back).
PNG_CODE = r'''
import struct, zlib
FONT = {"0": "111101101101111", "1": "010110010010111", "2": "111001111100111", "3": "111001111001111",
        "4": "101101111001001", "5": "111100111001111", "6": "111100111101111", "7": "111001001001001",
        "8": "111101111101111", "9": "111101111001111", "A": "010101111101101", "C": "111100100100111",
        "E": "111100111100111", "G": "111100101101111", "I": "111010010010111", "M": "101111111101101",
        "N": "111101101101101", "R": "110101110101101", "T": "111010010010010", "-": "000000111000000",
        "#": "101111101111101", ":": "000010000010000", ".": "000000000000010", " ": "000000000000000"}
def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
def make_png(lines, text, progress, W=224, H=104, S=4):
    px = [[236] * W for _ in range(H)]
    for x in range(W):
        px[0][x] = px[H - 1][x] = 40
    for y in range(H):
        px[y][0] = px[y][W - 1] = 40
    for li, s in enumerate(lines):
        for ci, ch in enumerate(s):
            g = FONT.get(ch, FONT[" "])
            for r in range(5):
                for k in range(3):
                    if g[r * 3 + k] == "1":
                        for dy in range(S):
                            for dx in range(S):
                                y, x = 8 + li * 28 + r * S + dy, 8 + ci * (4 * S) + k * S + dx
                                if 0 <= y < H and 0 <= x < W:
                                    px[y][x] = 20
    for x in range(4, 4 + int((W - 8) * progress)):
        for y in range(H - 8, H - 4):
            px[y][x] = 90
    raw = b"".join(b"\x00" + bytes(row) for row in px)
    out = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 0, 0, 0, 0))
    for k, v in text.items():
        out += chunk(b"tEXt", k.encode("latin-1") + b"\x00" + str(v).encode("latin-1"))
    return out + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
def png_text(data):
    """Text chunks of a PNG (the identity the camera wrote into the image itself)."""
    out, i = {}, 8
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    while i + 8 <= len(data):
        n = struct.unpack(">I", data[i:i + 4])[0]; kind = data[i + 4:i + 8]; body = data[i + 8:i + 8 + n]
        if kind == b"tEXt" and b"\x00" in body:
            k, v = body.split(b"\x00", 1); out[k.decode("latin-1")] = v.decode("latin-1")
        i += 12 + n
    return out
'''

CAMERA_CODE = PNG_CODE + r'''
import datetime, hashlib, json, os, sys, time, urllib.request
LOG, URL, CAM, COUNT, INTERVAL, OUTDIR = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), float(sys.argv[5]), sys.argv[6]
os.makedirs(OUTDIR, exist_ok=True)
iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat(timespec="milliseconds")
def log(**k):
    with open(LOG, "a", encoding="utf-8") as f: f.write(json.dumps(k, ensure_ascii=False) + "\n")
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
errors = 0
for seq in range(1, COUNT + 1):
    t = time.time()
    clock = datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%H:%M:%S.%f")[:12]
    img = make_png([CAM, "IMAGE %03d" % seq, clock], {"camera": CAM, "sequence": seq, "produit_a": iso(t)}, seq / COUNT)
    sha = hashlib.sha256(img).hexdigest()
    open(os.path.join(OUTDIR, "%03d.png" % seq), "wb").write(img)
    log(horodatage=iso(time.time()), evenement="image_produite", camera=CAM, sequence=seq, produit_a=iso(t), sha256=sha, octets=len(img))
    try:
        r = opener.open(urllib.request.Request(URL, data=img, method="POST", headers={
            "Content-Type": "image/png", "X-Camera": CAM, "X-Sequence": str(seq), "X-Produit-A": iso(t)}), timeout=5)
        ack = json.loads(r.read())
        log(horodatage=iso(time.time()), evenement="image_envoyee", camera=CAM, sequence=seq, statut_http=r.status, accuse=ack,
            accuse_conforme=r.status == 201 and ack.get("sha256") == sha and ack.get("sequence") == seq)
    except Exception as e:
        errors += 1
        log(horodatage=iso(time.time()), evenement="echec_envoi", camera=CAM, sequence=seq, erreur=repr(e))
    if seq < COUNT:
        time.sleep(max(0.0, t + INTERVAL - time.time()))
sys.exit(1 if errors else 0)
'''

NVR_CODE = r'''
import datetime, hashlib, json, os, re, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
LOG, STORE, PORT = sys.argv[1], sys.argv[2], int(sys.argv[3])
iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat(timespec="milliseconds")
INDEX = {}                                       # camera -> {sequence: record}
def log(**k):
    with open(LOG, "a", encoding="utf-8") as f: f.write(json.dumps(k, ensure_ascii=False) + "\n")
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, code, body, ctype, headers=None):
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(body)
    def do_POST(self):                           # recording: one image from one camera
        m = re.fullmatch(r"/images/([A-Z0-9-]+)", self.path)
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        t = time.time()
        if not m or body[:8] != b"\x89PNG\r\n\x1a\n" or not self.headers.get("X-Sequence", "").isdigit():
            log(horodatage=iso(t), evenement="refus", chemin=self.path, source=self.client_address[0]); return self.reply(400, b"{}", "application/json")
        cam, seq, sha = m.group(1), int(self.headers["X-Sequence"]), hashlib.sha256(body).hexdigest()
        d = os.path.join(STORE, cam); os.makedirs(d, exist_ok=True)
        path = os.path.join(d, "%06d.png" % seq)
        with open(path, "wb") as f: f.write(body); f.flush(); os.fsync(f.fileno())
        rec = {"camera": cam, "sequence": seq, "sha256": sha, "octets": len(body), "produit_a": self.headers.get("X-Produit-A"),
               "enregistre_a": iso(t), "fichier": os.path.relpath(path, STORE)}
        INDEX.setdefault(cam, {})[seq] = rec
        log(horodatage=iso(t), evenement="image_enregistree", source=f"{self.client_address[0]}:{self.client_address[1]}", **rec)
        self.reply(201, json.dumps(rec, ensure_ascii=False).encode(), "application/json")
    def do_GET(self):                            # consultation: latest recorded image of one camera
        m = re.fullmatch(r"/cameras/([A-Z0-9-]+)/latest", self.path)
        t = time.time()
        if not m or not INDEX.get(m.group(1)):
            log(horodatage=iso(t), evenement="consultation_sans_image", chemin=self.path, source=self.client_address[0])
            return self.reply(404, b"{}", "application/json")
        rec = INDEX[m.group(1)][max(INDEX[m.group(1)])]
        body = open(os.path.join(STORE, rec["fichier"]), "rb").read()
        log(horodatage=iso(t), evenement="consultation", source=f"{self.client_address[0]}:{self.client_address[1]}",
            camera=rec["camera"], sequence_servie=rec["sequence"], sha256=hashlib.sha256(body).hexdigest(), octets=len(body))
        self.reply(200, body, "image/png", {"X-Camera": rec["camera"], "X-Sequence": str(rec["sequence"]), "X-Produit-A": rec["produit_a"],
                                            "X-Enregistre-A": rec["enregistre_a"], "X-SHA256": rec["sha256"]})
HTTPServer(("0.0.0.0", PORT), H).serve_forever()
'''

PCSEC_CODE = PNG_CODE + r'''
import datetime, hashlib, json, sys, time, urllib.request
LOG, URL, CAM, OUT, LIMIT = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5])
iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).isoformat(timespec="milliseconds")
def log(**k):
    with open(LOG, "a", encoding="utf-8") as f: f.write(json.dumps(k, ensure_ascii=False) + "\n")
t0 = time.time()
log(horodatage=iso(t0), evenement="demande_derniere_image", camera=CAM, url=URL)
try:
    r = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(URL, timeout=5)
    body, h, status = r.read(), r.headers, r.status
except Exception as e:
    log(horodatage=iso(time.time()), evenement="echec", camera=CAM, erreur=repr(e), etat="Aucune image affichée"); sys.exit(2)
t1 = time.time()
open(OUT, "wb").write(body)
sha, txt = hashlib.sha256(body).hexdigest(), png_text(body) or {}
produced = datetime.datetime.fromisoformat(h.get("X-Produit-A")).timestamp()
age = round(t1 - produced, 3)
checks = {"statut_200": status == 200, "bonne_camera": h.get("X-Camera") == CAM and txt.get("camera") == CAM,
          "contenu_intact": sha == h.get("X-SHA256"),
          "identite_dans_l_image": txt.get("camera") == CAM and txt.get("sequence") == h.get("X-Sequence") and txt.get("produit_a") == h.get("X-Produit-A"),
          "image_recente": age <= LIMIT}
log(horodatage=iso(t1), evenement="image_consultee", camera=CAM, sequence=int(h.get("X-Sequence")), sha256=sha, octets=len(body),
    produit_a=h.get("X-Produit-A"), enregistre_a=h.get("X-Enregistre-A"), consulte_a=iso(t1), age_s=age, seuil_s=LIMIT,
    identite_lue_dans_l_image=txt, verification=checks, etat="Image récente affichée" if all(checks.values()) else "Image non conforme")
sys.exit(0 if all(checks.values()) else 3)
'''


# --------------------------------------------------------------------------------------------- analysis (pure)
HEAD = re.compile(r"^(?P<ts>\d\d:\d\d:\d\d\.\d+) (?P<smac>[0-9a-f:]{17}) > (?P<dmac>[0-9a-f:]{17}), (?P<rest>.*)$")
ADDRS = re.compile(r"(?P<src>\d+\.\d+\.\d+\.\d+)\.(?P<sport>\d+) > (?P<dst>\d+\.\d+\.\d+\.\d+)\.(?P<dport>\d+): Flags \[(?P<flags>[^\]]*)\]")


def packets(text: str) -> list[dict]:
    """Packets of a `tcpdump -nn -e -v -r` dump. With -v each packet spans several lines: the link and IP
    header line, then an indented line with addresses and TCP flags (then HTTP lines, ignored)."""
    out, cur = [], None
    for line in text.splitlines():
        m = HEAD.match(line)
        if m:
            cur = {"ts": m["ts"], "smac": m["smac"], "dmac": m["dmac"], "vlan": None, "ttl": None, "line": line.strip()}
            v = re.search(r"vlan (\d+)", m["rest"]); t = re.search(r"ttl (\d+)", m["rest"])
            cur["vlan"] = int(v.group(1)) if v else None
            cur["ttl"] = int(t.group(1)) if t else None
            out.append(cur)
            a = ADDRS.search(line)                       # without -v everything is on one line
            if a:
                cur.update(_addr(a, line))
        elif cur is not None and "src" not in cur:
            a = ADDRS.search(line)
            if a:
                cur.update(_addr(a, line)); cur["line"] += " " + line.strip()
    return [p for p in out if "src" in p]


def _addr(a: re.Match, line: str) -> dict:
    s = re.search(r"seq (\d+)", line)
    return {"src": a["src"], "sport": int(a["sport"]), "dst": a["dst"], "dport": int(a["dport"]), "flags": a["flags"],
            "seq": int(s.group(1)) if s and a["flags"] == "S" else None}


def flow(pk: list[dict], client: str, server: str) -> dict:
    """Both directions of the client <-> server:PORT exchanges seen at one point."""
    req = [p for p in pk if p["src"] == client and p["dst"] == server and p["dport"] == PORT]
    rsp = [p for p in pk if p["src"] == server and p["dst"] == client and p["sport"] == PORT]
    syns = sorted(p["seq"] for p in req if p["seq"] is not None)
    return {"aller": len(req), "retour": len(rsp), "syn_seqs": syns,
            "vlans_aller": sorted({p["vlan"] for p in req}, key=lambda x: (x is None, x or 0)),
            "vlans_retour": sorted({p["vlan"] for p in rsp}, key=lambda x: (x is None, x or 0)),
            "smacs_aller": sorted({p["smac"] for p in req}), "ttls_aller": sorted({p["ttl"] for p in req if p["ttl"] is not None}),
            "smacs_retour": sorted({p["smac"] for p in rsp}), "ttls_retour": sorted({p["ttl"] for p in rsp if p["ttl"] is not None})}


def analyze(camera: list[dict], nvr: list[dict], pcsec: list[dict], stored: dict, captures: dict[str, str], macs: dict,
            count: int = COUNT, limit: float = FRESHNESS_S) -> dict:
    """Verdict and per-passage evidence.
    stored: sequence -> sha256 of the files found in the NVR storage after the trial.
    macs: interface -> MAC address (cam-eth0, pcsec-eth0, nvr-eth0, d1-svi80, d1-svi81)."""
    cam_ip, nvr_ip, sec_ip = (ip_only(ADDR[h]["ip"]) for h in ("CAM-ENTREE", "NVR", "PC-SEC"))
    produced = {e["sequence"]: e for e in camera if e.get("evenement") == "image_produite"}
    sent = {e["sequence"]: e for e in camera if e.get("evenement") == "image_envoyee"}
    recorded = {e["sequence"]: e for e in nvr if e.get("evenement") == "image_enregistree" and e.get("camera") == CAMERA}
    consult_nvr = [e for e in nvr if e.get("evenement") == "consultation"]
    viewed = next((e for e in pcsec if e.get("evenement") == "image_consultee"), None)
    seqs = list(range(1, count + 1))
    images = [{"sequence": s, "produite": s in produced, "accusee": bool(sent.get(s, {}).get("accuse_conforme")),
               "enregistree": s in recorded, "sur_disque": s in stored,
               "meme_contenu": bool(s in produced and s in recorded and s in stored and
                                    produced[s]["sha256"] == recorded[s]["sha256"] == stored[s])} for s in seqs]
    last = max(recorded) if recorded else None
    pk = {p: packets(captures.get(p, "")) for p, *_ in CAPTURES}
    rec = {p: flow(pk[p], cam_ip, nvr_ip) for p in pk}
    con = {p: flow(pk[p], sec_ip, nvr_ip) for p in pk}
    checks = {
        "production_complete": sorted(produced) == seqs,
        "envoi_accuse_par_le_nvr": all(i["accusee"] for i in images),
        "enregistrement_complet": sorted(recorded) == seqs and all(recorded[s]["source"].split(":")[0] == cam_ip for s in recorded),
        "contenu_identique_camera_nvr_disque": all(i["meme_contenu"] for i in images),
        "consultation_de_la_derniere_image": bool(viewed and viewed["camera"] == CAMERA and viewed["sequence"] == last == count),
        "contenu_consulte_identique": bool(viewed and last and viewed["sha256"] == produced[last]["sha256"] == recorded[last]["sha256"]),
        "identite_lue_dans_l_image": bool(viewed and viewed["verification"]["identite_dans_l_image"]),
        "image_recente": bool(viewed and viewed["age_s"] <= limit),
        "consultation_journalisee_par_le_nvr": any(e["source"].split(":")[0] == sec_ip and e["sequence_servie"] == last for e in consult_nvr),
        "acces_non_etiquetes": all(rec[p]["vlans_aller"] == [None] for p in ("P1", "P5")) and con["P2"]["vlans_aller"] == [None]
                               and con["P5"]["vlans_aller"] == [None],
        "vlan80_sur_les_deux_uplinks": rec["P3"]["vlans_aller"] == [VLAN_CAM] and rec["P4"]["vlans_aller"] == [VLAN_CAM],
        "enregistrement_commute_sans_routage": bool(rec["P4"]["smacs_aller"] == [macs.get("cam-eth0")] and rec["P5"]["ttls_aller"] == [64]),
        "consultation_routee_81_vers_80_par_dsw1": bool(con["P3"]["vlans_aller"] == [VLAN_SEC] and con["P4"]["vlans_aller"] == [VLAN_CAM]
                                                       and con["P4"]["smacs_aller"] == [macs.get("d1-svi80")] and con["P4"]["ttls_aller"] == [63]),
        "memes_connexions_aux_points": bool(rec["P1"]["syn_seqs"] and rec["P1"]["syn_seqs"] == rec["P3"]["syn_seqs"] == rec["P4"]["syn_seqs"] == rec["P5"]["syn_seqs"]
                                            and con["P2"]["syn_seqs"] and con["P2"]["syn_seqs"] == con["P3"]["syn_seqs"] == con["P4"]["syn_seqs"] == con["P5"]["syn_seqs"]),
    }
    passages = []
    for name, hops in PATHS.items():
        fl = rec if name == "enregistrement" else con
        for a, b, p, vlan in hops:
            f = fl[p]
            passages.append({"trajet": name, "passage": f"{a} → {b}", "point": p, "vlan": vlan,
                             "aller": f["aller"] > 0 and f["vlans_aller"] == [vlan], "retour": f["retour"] > 0,
                             "paquets_aller": f["aller"], "paquets_retour": f["retour"]})
    ok = all(checks.values()) and all(x["aller"] and x["retour"] for x in passages)
    return {"ok": ok, "checks": checks, "images": images, "derniere_sequence_enregistree": last,
            "consultation": {k: viewed.get(k) for k in ("sequence", "sha256", "produit_a", "enregistre_a", "consulte_a", "age_s", "seuil_s")} if viewed else None,
            "delais_enregistrement_s": {s: round(_ts(recorded[s]["enregistre_a"]) - _ts(produced[s]["produit_a"]), 3) for s in recorded if s in produced},
            "passages": passages, "flux": {"enregistrement": rec, "consultation": con}}


def _ts(iso: str) -> float:
    return dt.datetime.fromisoformat(iso).timestamp()


# --------------------------------------------------------------------------------------------- trial
def trial(out: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    cmdlog: list = []
    meta = {"camera": CAMERA, "images": COUNT, "intervalle_s": INTERVAL_S, "delai_consultation_s": CONSULT_DELAY_S,
            "seuil_fraicheur_s": FRESHNESS_S, "started_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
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
    logs = {"camera": out / "camera_CAM-ENTREE.jsonl", "nvr": out / "nvr_NVR.jsonl", "pcsec": out / "poste_PC-SEC.jsonl"}
    for f in logs.values():
        f.unlink(missing_ok=True)
    store, produced_dir, viewed_img = out / "nvr_stockage", out / "camera_images", out / "pc-sec_derniere_image.png"
    for d in (store, produced_dir):
        shutil.rmtree(d, ignore_errors=True)
    store.mkdir()
    procs, rc, macs = [], 1, {}
    try:
        for argv in up_commands():
            run(argv, cmdlog)
        meta["ovs_show"] = run(["ovs-vsctl", "show"], cmdlog).stdout
        for host, dev in (("CAM-ENTREE", "cam-eth0"), ("PC-SEC", "pcsec-eth0"), ("NVR", "nvr-eth0"), ("DSW-1", "d1-svi80"), ("DSW-1", "d1-svi81")):
            j = json.loads(run(["ip", "netns", "exec", NS[host], "ip", "-j", "link", "show", dev], cmdlog).stdout)
            macs[dev] = j[0]["address"]
        (out / "macs.json").write_text(json.dumps(macs, indent=2))
        code = Path("/run/smc_camera"); code.mkdir(exist_ok=True)
        for name, src in (("smc_camera_nvr.py", NVR_CODE), ("smc_camera_cam.py", CAMERA_CODE), ("smc_camera_pcsec.py", PCSEC_CODE)):
            (code / name).write_text(src)
        nvr = subprocess.Popen(["ip", "netns", "exec", NS["NVR"], sys.executable, "-B", str(code / "smc_camera_nvr.py"),
                                str(logs["nvr"]), str(store), str(PORT)])
        Path("/run/smc_camera_nvr.pid").write_text(str(nvr.pid)); procs.append(nvr)
        for p, ifname, _ in CAPTURES:
            cp = subprocess.Popen(["tcpdump", "-i", ifname, "-nn", "-U", "-s", "256", "-w", str(out / f"{p}.pcap"),
                                   "tcp", "port", str(PORT), "or", "(vlan and tcp port", str(PORT) + ")"], stderr=subprocess.DEVNULL)
            Path(f"/run/smc_camera_cap_{p}.pid").write_text(str(cp.pid)); procs.append(cp)
        for _ in range(50):
            if f":{PORT} " in run(["ip", "netns", "exec", NS["NVR"], "ss", "-ltn"], check=False).stdout:
                break
            time.sleep(0.1)
        time.sleep(1.0)                                        # captures armed
        nvr_ip = ip_only(ADDR["NVR"]["ip"])
        cam = run(["ip", "netns", "exec", NS["CAM-ENTREE"], sys.executable, "-B", str(code / "smc_camera_cam.py"), str(logs["camera"]),
                   f"http://{nvr_ip}:{PORT}/images/{CAMERA}", CAMERA, str(COUNT), str(INTERVAL_S), str(produced_dir)],
                  cmdlog, check=False, timeout=60)
        meta["camera_exit"] = cam.returncode
        time.sleep(CONSULT_DELAY_S)
        sec = run(["ip", "netns", "exec", NS["PC-SEC"], sys.executable, "-B", str(code / "smc_camera_pcsec.py"), str(logs["pcsec"]),
                   f"http://{nvr_ip}:{PORT}/cameras/{CAMERA}/latest", CAMERA, str(viewed_img), str(FRESHNESS_S)],
                  cmdlog, check=False, timeout=30)
        meta["pcsec_exit"] = sec.returncode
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
    caps = {}
    for p, ifname, _ in CAPTURES:
        pc = out / f"{p}.pcap"
        txt = run(["tcpdump", "-nn", "-e", "-v", "-r", str(pc)], check=False).stdout if pc.exists() else ""
        (out / f"{p}_{ifname}.txt").write_text(txt)
        caps[p] = txt
    stored = {}
    for f in sorted((store / CAMERA).glob("*.png")) if (store / CAMERA).exists() else []:
        stored[int(f.stem)] = hashlib.sha256(f.read_bytes()).hexdigest()
    (out / "nvr_stockage_empreintes.json").write_text(json.dumps({str(k): v for k, v in stored.items()}, indent=1))
    read = lambda f: [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()] if f.exists() else []
    res = analyze(read(logs["camera"]), read(logs["nvr"]), read(logs["pcsec"]), stored, caps, macs)
    res["clean_after"] = is_clean(meta["clean_after"])
    res["ovs_pid_unchanged"] = meta["preflight"]["ovs_pid"] == meta["ovs_pid_after"]
    res["ok"] = res["ok"] and rc == 0 and res["clean_after"] and res["ovs_pid_unchanged"]
    meta["result"] = res
    (out / "trial.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))
    print(json.dumps({"ok": res["ok"], "checks": res["checks"], "consultation": res["consultation"],
                      "passages": [(x["trajet"], x["passage"], x["point"], x["aller"], x["retour"]) for x in res["passages"]],
                      "clean_after": res["clean_after"], "ovs_pid_unchanged": res["ovs_pid_unchanged"]}, indent=1, ensure_ascii=False))
    return 0 if res["ok"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", choices=["plan", "preflight", "trial", "down", "check-clean"])
    ap.add_argument("--out", type=Path, default=Path("/tmp/smc_camera_trial"))
    a = ap.parse_args(argv)
    if a.action == "plan":
        for argv_ in up_commands():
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
