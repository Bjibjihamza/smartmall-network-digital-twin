#!/usr/bin/env python3
"""Build viewer/enterprise/recorded_parking.js from the evidence of the first parking barrier trial.

The viewer replays that recorded trial offline (file://, VM switched off), from the barrier's card: an
authorised badge while the network is cut, a refused badge, then a remote command from PC-SEC. Everything
shown comes from data/validation/enterprise_parking_trial/<run>/trial1 (commit 12d4c53):
- the three logs (IOT-GW controller, PC-SEC, trial driver) are embedded as they are;
- the capture excerpts are single packets of `tcpdump -nn -e -v -tt -A`, one line each: UTC time, MACs,
  VLAN tag, TTL, addresses, TCP flags/seq/length (checksum, window and options dropped) and the JSON
  message the packet carries. For UDP 7001, tcpdump's decoding of the port as AFS "rx" is dropped and only
  "UDP" and the JSON are kept. Accented letters appear as ".." in tcpdump's ASCII output; they are left so.

    python scripts/build_recorded_parking.py            # rewrite the data file
    python scripts/build_recorded_parking.py --check    # exit 1 if the committed file is out of date
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUN = "20261205T214142Z"
TRIAL = "trial1"
COMMIT = "12d4c53"
SRC = ROOT / "data" / "validation" / "enterprise_parking_trial" / RUN / TRIAL
OUT = ROOT / "viewer" / "enterprise" / "recorded_parking.js"
REL = f"data/validation/enterprise_parking_trial/{RUN}/{TRIAL}"
CAPS = [("P1", "ssec-p2", "accès PC-SEC → SW-SEC"), ("P2", "ssec-up1", "uplink SW-SEC → DSW-1 (trunk)"),
        ("P3", "siot-up1", "uplink DSW-1 → SW-IOT (trunk)"), ("P4", "siot-p1", "accès IOT-GW")]
SEC, GW, SVI81 = "10.20.81.10", "10.20.70.10", "10.20.81.2"
CMD_PORT, POS_PORT = 7000, 7001
HEAD = re.compile(r"^(\d+\.\d+) ([0-9a-f:]{17}) > ([0-9a-f:]{17}), (.*)$")


def packets(text: str) -> list[dict]:
    out, cur = [], None
    for line in text.splitlines():
        m = HEAD.match(line)
        if m:
            rest = m[4]
            v, t = re.search(r"vlan (\d+)", rest), re.search(r"ttl (\d+)", rest)
            proto = "tcp" if "proto TCP" in rest else "udp" if "proto UDP" in rest else "icmp" if "proto ICMP" in rest else "arp" if "ARP" in rest else None
            cur = {"ts": float(m[1]), "smac": m[2], "dmac": m[3], "vlan": v.group(1) if v else None, "ttl": t.group(1) if t else None,
                   "proto": proto, "l4": "", "json": None}
            out.append(cur)
        elif cur is not None and not cur["l4"] and line.startswith("    "):
            cur["l4"] = line.strip()
        elif cur is not None and cur["json"] is None and '{"type"' in line:
            cur["json"] = line[line.index('{"type"'):].strip()
    return out


def compact(p: dict) -> str:
    l4 = p["l4"]
    if p["proto"] == "tcp":
        l4 = re.sub(r", cksum 0x[0-9a-f]+ \([^)]*\)", "", l4)
        l4 = re.sub(r", win \d+", "", l4)
        l4 = re.sub(r", options \[[^\]]*\]", "", l4)
    elif p["proto"] == "udp":
        l4 = l4.split(": ", 1)[0] + ": UDP"
    t = dt.datetime.fromtimestamp(p["ts"], dt.timezone.utc).strftime("%H:%M:%S.%f")
    parts = [t, f"{p['smac']} > {p['dmac']}", f"vlan {p['vlan']}" if p["vlan"] else "sans étiquette", f"ttl {p['ttl']}", l4]
    if p["json"]:
        parts.append(p["json"])
    return " · ".join(parts)


def iso(s: str) -> float:
    return dt.datetime.fromisoformat(s).timestamp()


def build() -> dict:
    jl = lambda f: [json.loads(l) for l in (SRC / f).read_text(encoding="utf-8").splitlines() if l.strip()]
    gw, pc, journal = jl("iot-gw_controleur.jsonl"), jl("poste_PC-SEC.jsonl"), jl("deroulement.jsonl")
    trial = json.loads((SRC / "trial.json").read_text(encoding="utf-8"))
    macs = json.loads((SRC / "macs.json").read_text(encoding="utf-8"))
    J = {(e["evenement"], e.get("cas")): iso(e["horodatage"]) for e in journal}
    cut, back = J[("reseau_coupe", 1)], J[("retablissement_demande", 1)]
    c3a, c3b = J[("phase_debut", 3)], J[("phase_fin", 3)]
    cid = next(e["commande"] for e in pc if e["evenement"] == "commande_envoyee")
    caps = {}
    for p, ifname, desc in CAPS:
        pk = packets((SRC / f"{p}_{ifname}.txt").read_text(encoding="utf-8"))
        w1 = [x for x in pk if cut <= x["ts"] <= back]
        w3 = [x for x in pk if c3a <= x["ts"] <= c3b]
        first = lambda xs, f: next((compact(x) for x in xs if f(x)), None)
        tcp3 = lambda x: x["proto"] == "tcp" and (f".{CMD_PORT} " in x["l4"] or f".{CMD_PORT}:" in x["l4"])
        caps[p] = {
            "interface": ifname, "where": desc, "file": f"{REL}/{p}_{ifname}.txt", "pcap": f"{REL}/{p}.pcap", "packets": len(pk),
            "coupure": {
                "count": len(w1),
                "syn": first(w1, lambda x: x["proto"] == "tcp" and "Flags [S]," in x["l4"] and x["l4"].startswith(SEC)),
                "ping": first(w1, lambda x: x["proto"] == "icmp" and "echo request" in x["l4"]),
                "injoignable": first(w1, lambda x: x["proto"] == "icmp" and "unreachable" in x["l4"] and x["l4"].startswith(SVI81)),
                "periodique": first(w1, lambda x: x["proto"] == "udp" and x["l4"].startswith(GW)),
                "periodiques": sum(1 for x in w1 if x["proto"] == "udp" and x["l4"].startswith(GW)),
            },
            "commande": {
                "syn": first(w3, lambda x: tcp3(x) and "Flags [S]," in x["l4"]),
                "commande": first(w3, lambda x: tcp3(x) and x["json"] and f'"commande": "{cid}"' in x["json"] and '"type": "commande"' in x["json"]),
                "accuse": first(w3, lambda x: tcp3(x) and x["json"] and '"type": "accuse"' in x["json"]),
                "position": first(w3, lambda x: tcp3(x) and x["json"] and '"type": "position"' in x["json"]),
            },
            "periodique": first([x for x in pk if x["ts"] < c3a], lambda x: x["proto"] == "udp" and x["l4"].startswith(GW) and x["ts"] > back),
        }
    return {
        "run": RUN, "trial": TRIAL, "commit": COMMIT, "date": "5 décembre 2026",
        "vm": "SmartMall-Enterprise (Ubuntu, Open vSwitch 3.7.1)",
        "report": "docs/enterprise_study/HEALTHY_OPERATION_TRIAL_PARKING.md",
        "settings": {k: trial[k] for k in ("periode_s", "course_s", "maintien_ouverte_s", "seuil_position_a_jour_s", "badges", "coupure")},
        "command": cid,
        "macs": macs,
        "logs": {"gw": {"file": f"{REL}/iot-gw_controleur.jsonl", "entries": gw},
                 "pcsec": {"file": f"{REL}/poste_PC-SEC.jsonl", "entries": pc},
                 "journal": {"file": f"{REL}/deroulement.jsonl", "entries": journal}},
        "captures": caps,
        "cases": trial["result"]["cases"],
    }


def render(data: dict) -> str:
    body = json.dumps(data, ensure_ascii=False, indent=1)
    return ("/* GENERATED by scripts/build_recorded_parking.py from the evidence of the first parking barrier trial\n"
            f" * ({REL}, commit {COMMIT}). Do not edit by hand. Embedded so the replay works offline. */\n"
            "(function (root, data) {\n"
            "  if (typeof module === \"object\" && module.exports) module.exports = data;\n"
            "  else root.SMRecordedParking = data;\n"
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
