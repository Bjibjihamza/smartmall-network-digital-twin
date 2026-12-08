#!/usr/bin/env python3
"""SmartMall Enterprise, phase 7.1: times of the diagnostic replay, measured through the real launch command.

    python scripts/check_7_1.py            # writes data/results/enterprise_7_1/mesures.json

1. starts `python scripts/replay_server_7_1.py --port <free port> --quiet` as a separate process and times it until
   /api/etat answers (Python start-up, imports, Diagnostician() loaded once, socket open);
2. replays every step of the four scenarios PASSES times, as the viewer does (POST of the input only), and keeps the
   inference time measured in the server and the HTTP round trip seen by the client;
3. checks on the way that every answer is the same at every pass (same status, alert, causes, scores, group);
4. stops the server.
"""
from __future__ import annotations

import json
import socket
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "data" / "results" / "enterprise_7_1"
PASSES = 20


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def stats(xs: list[float]) -> dict:
    t = sorted(xs)
    return {"n": len(t), "mediane_ms": round(statistics.median(t), 1), "p95_ms": round(t[min(len(t) - 1, int(0.95 * len(t)))], 1),
            "max_ms": round(t[-1], 1), "moyenne_ms": round(statistics.fmean(t), 1)}


def main() -> int:
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    t0 = time.perf_counter()
    proc = subprocess.Popen([sys.executable, "-X", "utf8", "-W", "ignore", str(REPO / "scripts" / "replay_server_7_1.py"),
                             "--port", str(port), "--quiet"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    try:
        while True:
            try:
                with urllib.request.urlopen(base + "/api/etat", timeout=2) as r:
                    etat0 = json.loads(r.read())
                break
            except OSError:
                if proc.poll() is not None or time.perf_counter() - t0 > 120:
                    raise RuntimeError("le serveur de rejeu n'a pas démarré")
                time.sleep(0.05)
        ready_s = time.perf_counter() - t0
        with urllib.request.urlopen(base + "/api/rejeux", timeout=10) as r:
            R = json.loads(r.read())
        steps = [(f"{s['id']}/{st['id']}", st["entree"]) for s in R["scenarios"] for st in s["etapes"]]
        inf, rtt, per, first, stable = [], [], {}, {}, True
        for _ in range(PASSES):
            for key, window in steps:
                body = json.dumps(window).encode("utf-8")
                t1 = time.perf_counter()
                req = urllib.request.Request(base + "/api/diagnostic", data=body, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    ans = json.loads(r.read())
                ms = (time.perf_counter() - t1) * 1000
                d = ans["diagnostic"]
                sig = json.dumps([d["statut"], d["detection"], d["causes"], d["groupe_accepte"]], sort_keys=True)
                stable &= first.setdefault(key, sig) == sig
                inf.append(ans["inference_ms"]); rtt.append(ms)
                per.setdefault(key, {"statut": d["statut"], "alerte": (d["detection"] or {}).get("alerte"),
                                     "tete": d["causes"][0]["cause"] if d["causes"] else None,
                                     "groupe": d["groupe_accepte"]["causes"] if d["groupe_accepte"] else None,
                                     "inference_ms": [], "aller_retour_ms": []})
                per[key]["inference_ms"].append(ans["inference_ms"]); per[key]["aller_retour_ms"].append(ms)
        with urllib.request.urlopen(base + "/api/etat", timeout=10) as r:
            etat = json.loads(r.read())
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    for v in per.values():
        v["inference_ms"] = stats(v["inference_ms"])["mediane_ms"]
        v["aller_retour_ms"] = stats(v["aller_retour_ms"])["mediane_ms"]
    res = {"commande": "python scripts/replay_server_7_1.py --port <port libre> --quiet",
           "demarrage_serveur_s": round(ready_s, 2), "chargement_diagnostician_s": etat0["chargement_modele_s"],
           "modele": etat["modele"], "passes": PASSES, "fenetres": len(steps),
           "inference_dans_le_serveur": stats(inf), "aller_retour_http_client": stats(rtt),
           "reponses_identiques_a_chaque_passe": stable, "par_fenetre": per,
           "duree_totale_s": round(time.perf_counter() - t0, 1)}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "mesures.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: res[k] for k in ("demarrage_serveur_s", "chargement_diagnostician_s", "inference_dans_le_serveur",
                                          "aller_retour_http_client", "reponses_identiques_a_chaque_passe", "duree_totale_s")},
                     ensure_ascii=False, indent=1))
    return 0 if stable else 1


if __name__ == "__main__":
    sys.exit(main())
