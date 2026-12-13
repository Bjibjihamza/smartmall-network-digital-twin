#!/usr/bin/env python3
"""DT-06: independent checks of a running live session, read only, at a fixed interval.

    python scripts/controle_session_dt06.py --vm USER@HOST [--cle KEY] --port 8767 --sortie FILE.jsonl --toutes 300 --duree 5700

Each check writes one JSON line with, side by side:
  * what the VM really runs (over SSH, read only): processes of the emulated services (camera, NVR, PC-SEC consultation,
    IoT controller, collector), the camera's last image from its own journal, the images stored by the NVR, load,
    memory, disk, number of processes and namespaces, size of the collector folder;
  * what the local server says (GET /api/session and /api/direct/etat): phase, last window, its type and first cause.
It sends no command to the collector and never touches the network it emulates.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.request

REMOTE = r"""
D=/tmp/sml_72
echo "T $(date +%s.%N)"
for p in cam_camera cam_nvr cam_pcsec park_gw live_vm_7_2; do echo "P $p $(pgrep -fc "[${p:0:1}]${p:1}")"; done
echo "CAM $(sudo -n tail -n 2 $D/mesures/camera/camera_CAM-ENTREE.jsonl 2>/dev/null | tr '\n' ' ')"
echo "NVR $(sudo -n find $D/mesures/camera/nvr_stockage -name '*.png' 2>/dev/null | wc -l)"
echo "LOAD $(cut -d' ' -f1-3 /proc/loadavg)"
echo "MEM $(free -m | awk '/Mem:/{print $2, $3, $7}')"
echo "DISK $(df -m /tmp | awk 'NR==2{print $2, $3, $4}')"
echo "DU $(sudo -n du -sm $D 2>/dev/null | cut -f1)"
echo "NPROC $(ps -e --no-headers | wc -l)"
echo "NETNS $(ip netns list | wc -l)"
"""


def vm_state(vm: str, key: str | None) -> dict:
    cmd = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6"] + (["-i", key] if key else []) + [vm, REMOTE]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        return {"erreur": repr(e)}
    out = {"processus": {}}
    for line in r.stdout.splitlines():
        k, _, v = line.partition(" ")
        if k == "T":
            out["t_vm"] = float(v)
        elif k == "P":
            name, n = v.split()
            out["processus"][name] = int(n)
        elif k == "CAM":
            last = [json.loads(x) for x in v.replace("} {", "}\n{").splitlines() if x.strip().startswith("{")]
            prod = [x for x in last if x.get("evenement") == "image_produite"]
            out["camera_derniere"] = (prod or last or [None])[-1]
        elif k in ("NVR", "DU", "NPROC", "NETNS"):
            out[k.lower()] = int(v) if v.strip().isdigit() else None
        elif k in ("LOAD", "MEM", "DISK"):
            out[k.lower()] = [float(x) for x in v.split()]
    if r.returncode:
        out["code_ssh"] = r.returncode
    return out


def server_state(port: int) -> dict:
    try:
        s = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/session", timeout=5).read())
        e = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/direct/etat", timeout=5).read())
    except Exception as ex:  # the server being down is itself an observation
        return {"erreur": repr(ex)}
    last = e.get("derniere") or {}
    d = last.get("diagnostic") or {}
    det = d.get("detection") or {}
    return {"phase": s.get("phase"), "injecte": s.get("injecte"), "n": last.get("n"), "type": last.get("type_diagnostic"),
            "score": det.get("score"), "cause": (d.get("causes") or [{}])[0].get("cause") if d.get("causes") else None,
            "indisponibles": d.get("mesures_indisponibles"), "etat_flux": (e.get("etat") or {}).get("etat")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--vm", required=True)
    ap.add_argument("--cle")
    ap.add_argument("--port", type=int, default=8767)
    ap.add_argument("--sortie", required=True)
    ap.add_argument("--toutes", type=float, default=300.0, help="secondes entre deux contrôles")
    ap.add_argument("--duree", type=float, default=5700.0, help="durée totale, secondes")
    a = ap.parse_args(argv)
    t_end = time.time() + a.duree
    while True:
        row = {"t_local": time.time(), "serveur": server_state(a.port), "vm": vm_state(a.vm, a.cle)}
        with open(a.sortie, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(time.strftime("%H:%M:%S"), json.dumps({"n": row["serveur"].get("n"), "type": row["serveur"].get("type"),
                                                     "cam": (row["vm"].get("camera_derniere") or {}).get("sequence"),
                                                     "proc": row["vm"].get("processus")}), flush=True)
        if time.time() + a.toutes > t_end:
            return 0
        time.sleep(a.toutes)


if __name__ == "__main__":
    sys.exit(main())
