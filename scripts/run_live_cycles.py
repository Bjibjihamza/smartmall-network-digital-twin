#!/usr/bin/env python3
"""DT-06: scripted operator session on the live VM: observation, then N SW-SEC cycles, then suspend / resume.

    python scripts/run_live_cycles.py --vm USER@HOST [--cle KEY] --port 8767 --observer 2700 --cycles 3 --sortie FILE.jsonl

Operator commands go through the same path as the operator's terminal (live_server_7_2.command: one word written on
the VM, logged by the collector in its journal); the server reads them from that journal like control-room actions.
Nothing is decided from the diagnosis except *when to wait*: every wait has a fixed upper bound, so a wrong or late
localisation is kept as it is and the cycle goes on. The script records what it did and what the server said.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_server_7_2 as LS  # noqa: E402


def server(port):
    try:
        s = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/session", timeout=5).read())
        e = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/api/direct/etat", timeout=5).read())
        return s, e
    except Exception as ex:
        return {"erreur": repr(ex)}, {}


def last(e):
    w = e.get("derniere") or {}
    d = w.get("diagnostic") or {}
    c = d.get("causes") or []
    return {"n": w.get("n"), "type": w.get("type_diagnostic"), "cause": c[0]["cause"] if c else None}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--vm", required=True)
    ap.add_argument("--cle")
    ap.add_argument("--port", type=int, default=8767)
    ap.add_argument("--observer", type=float, default=2700.0, help="observation sans injection, secondes")
    ap.add_argument("--cycles", type=int, default=3)
    ap.add_argument("--sortie", required=True)
    a = ap.parse_args(argv)

    def log(**k):
        k["t_local"] = time.time()
        with open(a.sortie, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")
        print(time.strftime("%H:%M:%S"), json.dumps(k, ensure_ascii=False)[:200], flush=True)

    def wait(pred, limit, what):
        t0 = time.time()
        while time.time() - t0 < limit:
            s, e = server(a.port)
            if pred(s, e):
                log(etape="attente_ok", quoi=what, apres_s=round(time.time() - t0, 1), fenetre=last(e))
                return True
            time.sleep(2)
        s, e = server(a.port)
        log(etape="attente_depassee", quoi=what, limite_s=limit, fenetre=last(e))
        return False

    def cmd(word):
        rc = LS.command(a.vm, a.cle, word)
        log(etape="commande", mot=word, code=rc)

    n0 = last(server(a.port)[1]).get("n") or 0
    log(etape="observation", duree_s=a.observer, fenetre=n0)
    time.sleep(a.observer)
    for k in range(1, a.cycles + 1):
        log(etape="cycle", numero=k)
        wait(lambda s, e: last(e)["type"] == "sain", 240, "fenêtre sans alerte avant l'injection")
        cmd("panne")
        n_inj = last(server(a.port)[1]).get("n") or 0
        wait(lambda s, e: (last(e)["n"] or 0) > n_inj and last(e)["type"] == "alerte", 90, "première alerte")
        wait(lambda s, e: last(e)["cause"] == "F-OFF-SW-SEC", 120, "SW-SEC au rang 1")
        time.sleep(48)                                       # three more windows of evolution, whatever they say
        cmd("retablir")
        n_rest = last(server(a.port)[1]).get("n") or 0
        wait(lambda s, e: (last(e)["n"] or 0) > n_rest and last(e)["type"] == "sain", 240, "fenêtre sans alerte après le rétablissement")
        time.sleep(48)                                       # following windows
    log(etape="suspension")
    cmd("suspendre")
    wait(lambda s, e: s.get("phase") == "interrompu", 60, "flux interrompu vu par le serveur")
    time.sleep(30)
    cmd("reprendre")
    n_res = last(server(a.port)[1]).get("n") or 0
    wait(lambda s, e: s.get("phase") == "a_jour" and (last(e)["n"] or 0) > n_res, 90, "nouvelle fenêtre après la reprise")
    log(etape="fin")
    return 0


if __name__ == "__main__":
    sys.exit(main())
