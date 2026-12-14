#!/usr/bin/env python3
"""SmartMall Enterprise, phase 7.2: end-to-end check of the live diagnostic, with the VM collector running.

    python scripts/live_server_7_2.py --vm USER@HOST --cle KEY --deployer --demarrer    # first, in its own terminal
    python scripts/check_7_2.py --vm USER@HOST --cle KEY                               # then this

Drives the operator commands on the VM and watches the live server (http://127.0.0.1:8767) as the browser does:

  1. two healthy windows;
  2. `panne` (F-OFF-SW-SEC), three windows; `retablir`, three windows;
  3. `perdre`: one window is not published; the screen must turn stale when it is overdue, and up to date again only
     with the next valid window, which reports the missing one;
  4. `suspendre`: the stream stops; the screen must say interrupted, then stale once the heartbeats are back
     (`reprendre`), and up to date only with the next valid window.

On the way it samples the freshness state every 0.25 s and takes screenshots of the viewer (headless Edge, 1600 x
900, `capture=1` so that the headless page never reports a display time). At the end it reads the delays the server
recorded (window close -> browser update, reported by the browser pane that has #direct open) and the operator
journal of the VM (time of the injection), and writes data/results/enterprise_7_2/mesures.json.
The journal is read by this check only, after the run: it never reaches the live server or the viewer.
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
OUT = REPO / "data" / "results" / "enterprise_7_2"
SCREENS = REPO / "data" / "interim" / "screens"  # local captures, git-ignored
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"

_spec = importlib.util.spec_from_file_location("live_server_7_2", HERE / "live_server_7_2.py")
LS = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(LS)


class Run:
    def __init__(self, base: str, vm: str, key: str | None):
        self.base, self.vm, self.key = base, vm, key
        self.timeline: list[dict] = []
        self.marks: list[dict] = []
        self.shots: list[str] = []

    def get(self, route: str) -> dict:
        with urllib.request.urlopen(self.base + route, timeout=10) as r:
            return json.loads(r.read())

    def state(self) -> dict:
        s = self.get("/api/direct/etat")
        e = s["etat"]
        d = s.get("derniere") or {}
        row = {"t": time.time(), "etat": e["etat"], "fenetre": e["derniere_fenetre"], "silence_s": e["silence_s"],
               "type": d.get("type_diagnostic"), "manquantes": e["manquantes"]}
        if not self.timeline or (self.timeline[-1]["etat"], self.timeline[-1]["fenetre"]) != (row["etat"], row["fenetre"]):
            self.timeline.append(row)
            print(f"  {time.strftime('%H:%M:%S')}  {row['etat']:<10} fenêtre {row['fenetre']}  {row['type']}  manquantes {row['manquantes']}")
        return s

    def wait(self, cond, timeout: float, what: str) -> dict:
        end = time.time() + timeout
        while time.time() < end:
            s = self.state()
            if cond(s):
                return s
            time.sleep(0.25)
        raise RuntimeError(f"délai dépassé : {what}")

    def windows(self, k: int, what: str) -> dict:
        n0 = self.state()["etat"]["derniere_fenetre"] or 0
        return self.wait(lambda s: (s["etat"]["derniere_fenetre"] or 0) >= n0 + k and s["etat"]["etat"] == "a_jour",
                         40 * k + 20, what)

    def command(self, word: str):
        t = time.time()
        rc = LS.command(self.vm, self.key, word)
        self.marks.append({"commande": word, "t_local_envoi": t, "rc": rc})
        print(f"  {time.strftime('%H:%M:%S')}  commande {word} (rc {rc})")
        if rc:
            raise RuntimeError(f"commande {word} refusée")

    def shot(self, name: str, view: str = "duo"):
        if not Path(EDGE).exists():
            return
        SCREENS.mkdir(parents=True, exist_ok=True)
        f = SCREENS / f"{name}.png"
        url = f"{self.base}/#vue={view}&direct=1&capture=1"
        subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--screenshot={f}",
                        "--window-size=1600,900", "--force-device-scale-factor=1", "--virtual-time-budget=2000",
                        f"--user-data-dir={os.environ.get('TEMP', '.')}\\sm72-edge", url],
                       capture_output=True, timeout=60)
        self.shots.append(f.name)
        print(f"  capture {f.name}")


def stats(xs: list[float]) -> dict | None:
    t = sorted(xs)
    if not t:
        return None
    return {"n": len(t), "mediane_s": round(statistics.median(t), 3), "p95_s": round(t[min(len(t) - 1, int(0.95 * len(t)))], 3),
            "min_s": round(t[0], 3), "max_s": round(t[-1], 3)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--vm", default=os.environ.get("SMARTMALL_VM"))
    ap.add_argument("--cle", default=os.environ.get("SMARTMALL_VM_CLE"))
    ap.add_argument("--port", type=int, default=8767)
    ap.add_argument("--sans-captures", action="store_true")
    a = ap.parse_args(argv)
    if not a.vm:
        ap.error("--vm (ou SMARTMALL_VM) est requis")
    R = Run(f"http://127.0.0.1:{a.port}", a.vm, a.cle)
    shot = (lambda *x, **k: None) if a.sans_captures else R.shot
    t_start = time.time()
    print("1. réseau sain")
    R.windows(2, "deux fenêtres saines")
    shot("31_direct_sain")
    print("2. arrêt de SW-SEC")
    R.command("panne")
    R.wait(lambda s: s["derniere"] and s["derniere"]["type_diagnostic"] in ("alerte", "paire"), 60, "première alerte")
    R.wait(lambda s: s["derniere"]["diagnostic"]["causes"] and s["derniere"]["diagnostic"]["causes"][0]["cause"] == "F-OFF-SW-SEC",
           60, "SW-SEC éteint en tête")
    shot("32_direct_panne_sw_sec")
    shot("33_direct_panne_sw_sec_2d", "2d")
    R.windows(1, "une fenêtre de plus en panne")
    print("3. rétablissement")
    R.command("retablir")
    R.wait(lambda s: s["derniere"]["type_diagnostic"] == "sain" and s["derniere"]["t_fin"] > R.marks[-1]["t_local_envoi"],
           80, "fenêtre saine après le rétablissement")
    shot("34_direct_retabli")
    R.windows(1, "une fenêtre saine de plus")
    print("4. une fenêtre perdue")
    R.command("perdre")
    R.wait(lambda s: s["etat"]["etat"] == "perime", 60, "écran périmé quand la fenêtre manque")
    shot("35_direct_fenetre_manquante")
    R.wait(lambda s: s["etat"]["etat"] == "a_jour" and s["etat"]["manquantes"], 40, "retour à jour avec la fenêtre suivante")
    shot("36_direct_apres_manquante")
    print("5. flux arrêté")
    R.command("suspendre")
    R.wait(lambda s: s["etat"]["etat"] == "interrompu", 30, "flux interrompu")
    time.sleep(3)
    shot("37_direct_flux_interrompu")
    time.sleep(15)
    R.command("reprendre")
    R.wait(lambda s: s["etat"]["etat"] == "perime", 30, "battements revenus, données encore périmées")
    s_back = R.wait(lambda s: s["etat"]["etat"] == "a_jour", 40, "retour à jour avec une nouvelle fenêtre")
    shot("38_direct_retour")
    R.windows(1, "une fenêtre de plus")
    time.sleep(1.5)

    rep = R.get("/api/direct/mesures")
    off = rep["horloge"]["decalage_vm_moins_local_s"]
    j = subprocess.run(LS.ssh_base(a.vm, a.cle) + [f"cat {LS.REMOTE_DIR}/direct/journal.jsonl"], capture_output=True, text=True, timeout=30)
    journal = [json.loads(l) for l in j.stdout.splitlines() if l.strip()]
    D = [d for d in rep["delais"] if d["t_fin"] >= t_start - 20]
    inj = next(x for x in reversed(journal) if x.get("commande") == "panne" and x.get("appliquee"))
    t_inj = inj["t_fin"] - off                                  # VM clock -> local clock
    restore = next(x for x in reversed(journal) if x.get("commande") == "retablir" and x.get("appliquee"))
    t_res = restore["t_fin"] - off
    after = [d for d in D if d["t_fin"] > t_inj]
    first_alert = next(d for d in after if d["type"] in ("alerte", "paire"))
    first_top = next(d for d in after if d["cause"] == "F-OFF-SW-SEC")
    first_ok = next(d for d in D if d["t_fin"] > t_res and d["type"] == "sain")
    shown = [d for d in D if d["t_affiche"]]
    res = {
        "phase": "7.2", "date": time.strftime("%Y-%m-%d"),
        "horloge": rep["horloge"],
        "panne": {"scenario": "F-OFF-SW-SEC", "injection_fenetre_en_cours": inj["fenetre_en_cours"],
                  "injection_dans_la_fenetre_s": round(t_inj - next(d for d in D if d["n"] == inj["fenetre_en_cours"])["t_fin"] + 16.0, 2)
                  if any(d["n"] == inj["fenetre_en_cours"] for d in D) else None,
                  "premiere_alerte": {"fenetre": first_alert["n"], "cause_en_tete": first_alert["cause"],
                                      "panne_vers_fermeture_s": round(first_alert["t_fin"] - t_inj, 2),
                                      "panne_vers_alerte_affichee_s": round(first_alert["t_affiche"] - t_inj, 2) if first_alert["t_affiche"] else None},
                  "sw_sec_en_tete": {"fenetre": first_top["n"],
                                     "panne_vers_affichage_s": round(first_top["t_affiche"] - t_inj, 2) if first_top["t_affiche"] else None},
                  "retablissement": {"fenetre_saine": first_ok["n"],
                                     "retablissement_vers_affichage_sain_s": round(first_ok["t_affiche"] - t_res, 2) if first_ok["t_affiche"] else None}},
        "fermeture_vers_navigateur": {
            "total": stats([d["t_affiche"] - d["t_fin"] for d in shown]),
            "fermeture_vers_publication_vm": stats([d["t_publie"] - d["t_fin"] for d in shown]),
            "publication_vers_reception_serveur": stats([d["t_recu"] - d["t_publie"] for d in shown]),
            "reception_vers_diagnostic": stats([d["t_diagnostic"] - d["t_recu"] for d in shown]),
            "diagnostic_vers_affichage": stats([d["t_affiche"] - d["t_diagnostic"] for d in shown]),
            "fenetres_sans_heure_d_affichage": [d["n"] for d in D if not d["t_affiche"]]},
        "fenetres": [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in d.items()} for d in D],
        "manquantes": rep["manquantes"],
        "etats": [{**x, "t": round(x["t"] - t_start, 2)} for x in R.timeline],
        "commandes": [{**x, "t_local_envoi": round(x["t_local_envoi"] - t_start, 2)} for x in R.marks],
        "journal_vm": [{**x, **{k: round(x[k] - off - t_start, 2) for k in ("t", "t_debut", "t_fin", "t_fin_fenetre") if k in x}}
                       for x in journal if x.get("t", 0) - off >= t_start - 20],
        "captures": R.shots, "duree_s": round(time.time() - t_start, 1),
        "notes": "temps relatifs au début de la vérification (horloge du poste) ; heures de la VM corrigées du décalage mesuré",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "mesures.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("panne", "fermeture_vers_navigateur")}, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
