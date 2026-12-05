#!/usr/bin/env python3
"""Build viewer/enterprise/recorded_camera.js from the evidence of the first camera healthy-operation trial.

The viewer replays that recorded trial offline (file://, VM switched off): CAM-ENTREE sends image 008 to the
NVR on VLAN 80, then PC-SEC asks for the latest image through DSW-1 (VLAN 81 to VLAN 80) and checks it.
Everything shown comes from data/validation/enterprise_camera_trial/<run>/trial1 (commit 67fe39d):
the journal entries are copied as they are, the three copies of image 008 (camera, NVR, PC-SEC) are embedded
byte for byte (base64) so the viewer can recompute their SHA-256, and the capture excerpts are the packets
of the two connections (image 008 and the consultation), with the two lines of `tcpdump -v` joined and the
checksum, window and TCP options dropped.

    python scripts/build_recorded_camera.py            # rewrite the data file
    python scripts/build_recorded_camera.py --check    # exit 1 if the committed file is out of date
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261205T181326Z"
TRIAL = "trial1"
COMMIT = "67fe39d"
SEQUENCE = 8
SRC = ROOT / "data" / "validation" / "enterprise_camera_trial" / RUN / TRIAL
OUT = ROOT / "viewer" / "enterprise" / "recorded_camera.js"
REL = f"data/validation/enterprise_camera_trial/{RUN}/{TRIAL}"
CAPS = [("P1", "ssec-p1", "accès CAM-ENTREE → SW-SEC"), ("P2", "ssec-p2", "accès PC-SEC → SW-SEC"),
        ("P3", "ssec-up1", "uplink SW-SEC → DSW-1 (trunk)"), ("P4", "ssrv-up1", "uplink DSW-1 → SW-SRV (trunk)"),
        ("P5", "ssrv-p1", "accès NVR")]
# Which point sees which connection (enterprise_camera_trial.PATHS): P2 is PC-SEC's cable only, P1 the camera's.
POINTS = {"enregistrement": ["P1", "P3", "P4", "P5"], "consultation": ["P2", "P3", "P4", "P5"]}
MAC_ROLE = {"cam-eth0": "CAM-ENTREE", "pcsec-eth0": "PC-SEC", "nvr-eth0": "NVR",
            "d1-svi80": "DSW-1 · interface VLAN 80", "d1-svi81": "DSW-1 · interface VLAN 81"}
HEAD = re.compile(r"^(\d\d:\d\d:\d\d\.\d+) ([0-9a-f:]{17}) > ([0-9a-f:]{17}), ethertype (?:802\.1Q \(0x8100\), length \d+: (vlan \d+), p \d+, ethertype )?IPv4.*?ttl (\d+)")


def packets(text: str) -> list[dict]:
    """tcpdump -nn -e -v: a header line (time, MACs, VLAN, TTL), the TCP line, then HTTP lines (tab-indented)."""
    out, cur = [], None
    for line in text.splitlines():
        m = HEAD.match(line)
        if m:
            cur = {"time": m[1], "src": m[2], "dst": m[3], "vlan": m[4], "ttl": int(m[5]), "tcp": "", "http": ""}
            out.append(cur)
        elif cur is not None and line.startswith("    ") and not cur["tcp"]:
            cur["tcp"] = line.strip()
        elif cur is not None and line.startswith("\t") and not cur["http"] and line.strip():
            cur["http"] = line.strip()
    return out


def compact(p: dict) -> str:
    tcp = re.sub(r", cksum 0x[0-9a-f]+ \([^)]*\)", "", p["tcp"])
    tcp = re.sub(r", win \d+", "", tcp)
    tcp = re.sub(r", options \[[^\]]*\]", "", tcp)
    tcp = re.sub(r"(length \d+): HTTP, length: \d+", r"\1: HTTP", tcp)
    parts = [p["time"], f"{p['src']} > {p['dst']}", p["vlan"] or "sans étiquette", f"ttl {p['ttl']}", tcp]
    if p["http"]:
        parts.append(p["http"])
    return " · ".join(parts)


def pick(pkts: list[dict], port: int) -> dict[str, dict]:
    """The packets that tell the story of one connection, identified by its client port."""
    conn = [p for p in pkts if re.search(rf"\.{port} >|\.{port}:", p["tcp"])]
    first = lambda f: next(p for p in conn if f(p))
    return {
        "syn": first(lambda p: "Flags [S]," in p["tcp"]),
        "requete": first(lambda p: p["http"].startswith(("POST ", "GET "))),
        "image": first(lambda p: re.search(r"length 471: HTTP$", p["tcp"]) is not None),
        "reponse": first(lambda p: p["http"].startswith("HTTP/")),
    }


def png_info(data: bytes) -> dict:
    w, h = struct.unpack(">II", data[16:24])
    text, i = {}, 8
    while i < len(data):
        n, t = struct.unpack(">I4s", data[i:i + 8])
        if t == b"tEXt":
            k, v = data[i + 8:i + 8 + n].split(b"\0", 1)
            text[k.decode()] = v.decode()
        i += 12 + n
    return {"width": w, "height": h, "text": text}


def build() -> dict:
    jl = lambda f: [json.loads(l) for l in (SRC / f).read_text(encoding="utf-8").splitlines() if l.strip()]
    of = lambda rows, ev: next(r for r in rows if r["evenement"] == ev and r.get("sequence", r.get("sequence_servie")) == SEQUENCE)
    cam, nvr, pcsec = jl("camera_CAM-ENTREE.jsonl"), jl("nvr_NVR.jsonl"), jl("poste_PC-SEC.jsonl")
    trial = json.loads((SRC / "trial.json").read_text(encoding="utf-8"))
    macs = json.loads((SRC / "macs.json").read_text(encoding="utf-8"))
    index = json.loads((SRC / "nvr_stockage_empreintes.json").read_text(encoding="utf-8"))
    recorded = of(nvr, "image_enregistree")
    consulted = next(r for r in pcsec if r["evenement"] == "image_consultee")
    ports = {"enregistrement": int(recorded["source"].rsplit(":", 1)[1]),
             "consultation": int(of(nvr, "consultation")["source"].rsplit(":", 1)[1])}
    caps = {}
    for p, ifname, desc in CAPS:
        pk = packets((SRC / f"{p}_{ifname}.txt").read_text(encoding="utf-8"))
        caps[p] = {"interface": ifname, "where": desc, "file": f"{REL}/{p}_{ifname}.txt", "pcap": f"{REL}/{p}.pcap",
                   "packets": len(pk),
                   **{path: {k: compact(v) for k, v in pick(pk, ports[path]).items()}
                      for path, pts in POINTS.items() if p in pts}}
    copies = []
    for who, f in [("CAM-ENTREE", f"camera_images/{SEQUENCE:03d}.png"), ("NVR", f"nvr_stockage/CAM-ENTREE/{SEQUENCE:06d}.png"),
                   ("PC-SEC", "pc-sec_derniere_image.png")]:
        b = (SRC / f).read_bytes()
        copies.append({"who": who, "file": f"{REL}/{f}", "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest(),
                       "base64": base64.b64encode(b).decode()})
    return {
        "run": RUN, "trial": TRIAL, "commit": COMMIT, "date": "5 décembre 2026",
        "vm": "SmartMall-Enterprise (Ubuntu, Open vSwitch 3.7.1)",
        "report": "docs/enterprise_study/HEALTHY_OPERATION_TRIAL_CAM_ENTREE.md",
        "camera": trial["camera"], "sequence": SEQUENCE, "images": trial["images"],
        "threshold_s": trial["seuil_fraicheur_s"], "consultation": trial["result"]["consultation"],
        "recording_delay_s": trial["result"]["delais_enregistrement_s"][str(SEQUENCE)],
        "ports": ports,
        "macs": {MAC_ROLE[k]: v for k, v in macs.items()},
        "camera_log": {"file": f"{REL}/camera_CAM-ENTREE.jsonl", "produced": of(cam, "image_produite"), "sent": of(cam, "image_envoyee")},
        "nvr_log": {"file": f"{REL}/nvr_NVR.jsonl", "recorded": recorded, "served": of(nvr, "consultation")},
        "pcsec_log": {"file": f"{REL}/poste_PC-SEC.jsonl", "request": next(r for r in pcsec if r["evenement"] == "demande_derniere_image"),
                      "consulted": consulted},
        "nvr_index": {"file": f"{REL}/nvr_stockage_empreintes.json", "sha256": index[str(SEQUENCE)]},
        "copies": copies,
        "png": png_info((SRC / "pc-sec_derniere_image.png").read_bytes()),
        "captures": caps,
        "checks": trial["result"]["checks"],
    }


def render(data: dict) -> str:
    body = json.dumps(data, ensure_ascii=False, indent=1)
    return ("/* GENERATED by scripts/build_recorded_camera.py from the evidence of the first camera healthy-operation trial\n"
            f" * ({REL}, commit {COMMIT}). Do not edit by hand. Embedded so the replay works offline. */\n"
            "(function (root, data) {\n"
            "  if (typeof module === \"object\" && module.exports) module.exports = data;\n"
            "  else root.SMRecordedCamera = data;\n"
            "})(typeof self !== \"undefined\" ? self : this, " + body + ");\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    text = render(build())
    if a.check:
        ok = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("up to date" if ok else f"{OUT} is out of date")
        return 0 if ok else 1
    OUT.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
