#!/usr/bin/env python3
"""SmartMall Enterprise, phase 7.3: the presentation demo, checked from a cold start.

    # terminal 1, the presentation command (cold: nothing runs on the VM, no server on the workstation)
    python scripts/live_server_7_2.py --vm USER@HOST --cle KEY --deployer --demarrer
    # browser on http://127.0.0.1:8767/#direct
    # terminal 2
    python scripts/check_7_3.py --vm USER@HOST --cle KEY

It plays the demo with the operator commands of the presentation and takes, in the 3D and the 2D view, the four
moments of the route: healthy, first alert, SW-SEC on top, back to normal. Then it suspends the stream (interrupted,
then stale once the heartbeats are back, up to date only with a new valid window). It writes
data/results/enterprise_7_3/demo.json with:

  * the cold start: set-up of the VM topology, first window closed, first window shown;
  * the alert delay (fault -> first alert shown, whatever cause is on top) and the localisation delay
    (fault -> "SW-SEC éteint" on top, shown), and the delay back to normal;
  * the delay from the close of a window to the browser update.

`--secours` checks the fallback instead: a server started with an unreachable VM still serves the replay, and
its live screen says the stream is interrupted.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "data" / "results" / "enterprise_7_3"

_spec = importlib.util.spec_from_file_location("check_7_2", HERE / "check_7_2.py")
C2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(C2)
LS = C2.LS
UNREACHABLE = "demo@192.0.2.1"            # TEST-NET-1 (RFC 5737): never answers


def stats(xs):
    t = sorted(xs)
    return {"n": len(t), "mediane_s": round(statistics.median(t), 2), "max_s": round(t[-1], 2), "min_s": round(t[0], 2)} if t else None


def demo(a) -> int:
    R = C2.Run(f"http://127.0.0.1:{a.port}", a.vm, a.cle)
    both = lambda name: (R.shot(f"{name}_3d", "3d"), R.shot(f"{name}_2d", "2d"))
    t0 = time.time()
    while True:                                   # the presentation command may still be starting
        try:
            R.get("/api/etat")
            break
        except OSError:
            if time.time() - t0 > 120:
                raise
            time.sleep(0.5)
    print("1. démarrage à froid : première fenêtre")
    R.wait(lambda s: s["derniere"] is not None, 120, "première fenêtre")
    t_first = time.time()
    R.windows(1, "une seconde fenêtre saine")
    both("41_demo_sain")
    print("2. arrêt de SW-SEC")
    if a.milieu:                                   # in the middle of a window, as when the presenter is not timing it
        n = R.state()["etat"]["derniere_fenetre"]
        s = R.wait(lambda s: s["etat"]["derniere_fenetre"] > n, 40, "fenêtre suivante")
        time.sleep(max(0.0, s["derniere"]["t_fin"] + a.milieu - time.time()))
    R.command("panne")
    R.wait(lambda s: s["derniere"]["type_diagnostic"] in ("alerte", "paire"), 60, "première alerte")
    both("42_demo_premiere_alerte")
    R.wait(lambda s: s["derniere"]["diagnostic"]["causes"] and s["derniere"]["diagnostic"]["causes"][0]["cause"] == "F-OFF-SW-SEC",
           60, "SW-SEC éteint en tête")
    both("43_demo_sw_sec_en_tete")
    print("3. rétablissement")
    R.command("retablir")
    t_cmd = R.marks[-1]["t_local_envoi"]
    R.wait(lambda s: s["derniere"]["type_diagnostic"] == "sain" and s["derniere"]["t_fin"] > t_cmd, 80, "retour à la normale")
    both("44_demo_retour_normal")
    print("4. interruption du flux")
    R.command("suspendre")
    R.wait(lambda s: s["etat"]["etat"] == "interrompu", 30, "flux interrompu")
    time.sleep(2)
    R.shot("45_demo_flux_interrompu", "duo")
    time.sleep(10)
    R.command("reprendre")
    R.wait(lambda s: s["etat"]["etat"] == "perime", 30, "battements revenus, données périmées")
    R.shot("46_demo_reprise_perime", "duo")
    R.wait(lambda s: s["etat"]["etat"] == "a_jour", 40, "nouvelle fenêtre valide")
    R.shot("47_demo_a_jour", "duo")
    time.sleep(1.5)

    rep = R.get("/api/direct/mesures")
    off = rep["horloge"]["decalage_vm_moins_local_s"]
    ssh = LS.ssh_base(a.vm, a.cle)
    j = subprocess.run(ssh + [f"cat {LS.REMOTE_DIR}/direct/journal.jsonl; echo ===; cat {LS.REMOTE_DIR}/verite_terrain.json"],
                       capture_output=True, text=True, timeout=30)
    jl, gt = j.stdout.split("===\n", 1)
    journal = [json.loads(l) for l in jl.splitlines() if l.strip()]
    setup = json.loads(gt)["chronometre"].get("mise_en_place_s")
    D = rep["delais"]
    loc = lambda t: t - off
    inj = next(x for x in journal if x.get("commande") == "panne" and x.get("appliquee"))
    res_ = next(x for x in journal if x.get("commande") == "retablir" and x.get("appliquee"))
    t_inj, t_res = loc(inj["t_fin"]), loc(res_["t_fin"])
    start = loc(next(x for x in journal if x.get("debut"))["t"])
    first = D[0]
    win_of_inj = next(d for d in D if d["n"] == inj["fenetre_en_cours"])
    alert = next(d for d in D if d["t_fin"] > t_inj and d["type"] in ("alerte", "paire"))
    top = next(d for d in D if d["t_fin"] > t_inj and d["cause"] == "F-OFF-SW-SEC")
    back = next(d for d in D if d["t_fin"] > t_res and d["type"] == "sain")
    shown = [d for d in D if d["t_affiche"]]
    out = {
        "phase": "7.3", "date": time.strftime("%Y-%m-%d"), "horloge": rep["horloge"],
        "demarrage_a_froid": {
            "mise_en_place_topologie_vm_s": setup,
            "premiere_fenetre": first["n"],
            "debut_fenetres_vers_premiere_fenetre_affichee_s": round(first["t_affiche"] - start, 2) if first["t_affiche"] else None,
            "verification_lancee_vers_premiere_fenetre_s": round(t_first - t0, 1)},
        "panne": {
            "scenario": "F-OFF-SW-SEC", "fenetre_en_cours": inj["fenetre_en_cours"],
            "injection_apres_ouverture_s": round(t_inj - (win_of_inj["t_fin"] - 16.0), 2),
            "delai_d_alerte": {"fenetre": alert["n"], "cause_en_tete": alert["cause"],
                               "panne_vers_alerte_affichee_s": round(alert["t_affiche"] - t_inj, 2)},
            "delai_de_localisation": {"fenetre": top["n"], "cause_en_tete": top["cause"],
                                      "panne_vers_sw_sec_en_tete_affiche_s": round(top["t_affiche"] - t_inj, 2)},
            "retour_a_la_normale": {"fenetre": back["n"], "retablissement_vers_affichage_sain_s": round(back["t_affiche"] - t_res, 2)}},
        "fermeture_vers_navigateur": stats([d["t_affiche"] - d["t_fin"] for d in shown]),
        "fenetres": [{"n": d["n"], "type": d["type"], "cause": d["cause"],
                      "fermeture_vers_affichage_s": round(d["t_affiche"] - d["t_fin"], 3) if d["t_affiche"] else None} for d in D],
        "manquantes": rep["manquantes"],
        "etats": [{**x, "t": round(x["t"] - t0, 2)} for x in R.timeline],
        "commandes": [{**x, "t_local_envoi": round(x["t_local_envoi"] - t0, 2)} for x in R.marks],
        "captures": R.shots, "duree_s": round(time.time() - t0, 1),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    out["panne_programmee_apres_ouverture_s"] = a.milieu or None
    (OUT / a.sortie).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("demarrage_a_froid", "panne", "fermeture_vers_navigateur")}, indent=1, ensure_ascii=False))
    return 0


def fallback(a) -> int:
    """The VM is unreachable: the presentation command still starts, the replay answers, the live screen is interrupted."""
    port = a.port + 1
    t0 = time.time()
    p = subprocess.Popen([sys.executable, "-u", "-X", "utf8", "-W", "ignore", str(HERE / "live_server_7_2.py"), "--vm", UNREACHABLE,
                          "--deployer", "--demarrer", "--port", str(port), "--quiet"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
    base = f"http://127.0.0.1:{port}"
    try:
        lines = []
        while True:
            l = p.stdout.readline()
            if not l:
                raise RuntimeError("le serveur s'est arrêté : " + "".join(lines))
            lines.append(l)
            if "Direct :" in l:
                break
        ready = time.time() - t0
        get = lambda r: json.loads(urllib.request.urlopen(base + r, timeout=10).read())
        replay = get("/api/rejeux")
        req = urllib.request.Request(base + "/api/diagnostic", data=json.dumps(replay["scenarios"][0]["etapes"][1]["entree"]).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        d = json.loads(urllib.request.urlopen(req, timeout=10).read())["diagnostic"]
        time.sleep(14)                 # ssh gives up after its 8 s connect timeout
        state = get("/api/direct/etat")["etat"]
        if not a.sans_captures:
            R = C2.Run(base, UNREACHABLE, None)
            R.shot("48_secours_vm_indisponible", "duo")
            subprocess.run([C2.EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                            f"--screenshot={C2.SCREENS / '49_secours_rejeu.png'}", "--window-size=1600,900",
                            "--force-device-scale-factor=1", "--virtual-time-budget=4000",
                            f"--user-data-dir={os.environ.get('TEMP', '.')}\\sm73-edge", f"{base}/#vue=duo&diag=parcours&fen=2"],
                           capture_output=True, timeout=60)
            print("  capture 49_secours_rejeu.png")
        res = {"vm": "injoignable (adresse de documentation, RFC 5737)", "serveur_pret_s": round(ready, 1),
               "messages": [l.strip() for l in lines if "VM" in l or "Direct" in l],
               "rejeu_fenetre_2_parcours": {"statut": d["statut"], "cause_en_tete": d["causes"][0]["cause"] if d["causes"] else None},
               "etat_direct": state["etat"]}
        ok = state["etat"] in ("interrompu", "attente") and res["rejeu_fenetre_2_parcours"]["cause_en_tete"] == "F-OFF-SW-SEC"
        res["conforme"] = ok
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "secours.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(res, indent=1, ensure_ascii=False))
        return 0 if ok else 1
    finally:
        p.terminate()
        p.wait(10)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--vm", default=os.environ.get("SMARTMALL_VM"))
    ap.add_argument("--cle", default=os.environ.get("SMARTMALL_VM_CLE"))
    ap.add_argument("--port", type=int, default=8767)
    ap.add_argument("--secours", action="store_true", help="vérifier le secours (VM injoignable) au lieu de la démo")
    ap.add_argument("--sans-captures", action="store_true")
    ap.add_argument("--milieu", type=float, default=0.0, help="injecter la panne N s après l'ouverture d'une fenêtre")
    ap.add_argument("--sortie", default="demo.json")
    a = ap.parse_args(argv)
    if a.secours:
        return fallback(a)
    if not a.vm:
        ap.error("--vm (ou SMARTMALL_VM) est requis")
    return demo(a)


if __name__ == "__main__":
    sys.exit(main())
