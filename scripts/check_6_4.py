#!/usr/bin/env python3
"""SmartMall Enterprise, phase 6.4: checks of the diagnostic entry point (scripts/diagnostic_6_4.py).

    python scripts/check_6_4.py          # writes data/results/enterprise_6_4/verification.json and the examples

Unlike the entry point, this script reads the 5.2 dataset, but only to check it:

  reproduction  every window of test A and test B goes through Diagnostician.diagnose() with only its input record
                (duree_s, disponible, mesures, fenetre); the detector score, the decision, the ranking of the causes
                and their scores must equal the frozen predictions of phase 6.3 (data/results/enterprise_6_3/);
  contrat       every window of the three parts must be accepted by the input contract;
  latence       time of diagnose() per window, after the artefacts are loaded once, and of one CLI call;
  exemples      three windows of test A for the future interface: healthy network, fault with one proposed cause,
                fault with an indistinguishable pair; the input and the output are written side by side.
"""
from __future__ import annotations

import gzip
import importlib.util
import json
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DS = REPO / "data" / "datasets" / "enterprise_5_2"
OUT = REPO / "data" / "results" / "enterprise_6_4"
PRED63 = REPO / "data" / "results" / "enterprise_6_3" / "predictions.jsonl.gz"

_spec = importlib.util.spec_from_file_location("diagnostic_6_4", HERE / "diagnostic_6_4.py")
D = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(D)

INPUT_KEYS = ("fenetre", "duree_s", "disponible", "mesures")
# examples of test A: (file name, essai of the plan, window of the pilot, what it shows)
EXAMPLES = [("1_reseau_sain", "SAIN#1", "w02", "essai sain : aucune alerte attendue"),
            ("2_panne_cause_proposee", "F-OFF-SW-SEC#5", "w02", "extinction du switch de sécurité SW-SEC"),
            ("3_panne_paire_ambigue", "F-CUT-ACC-POS-A#5", "w02", "coupure du lien d'accès du terminal de paiement POS-A")]


def gz_jsonl(p: Path) -> list:
    return [json.loads(l) for l in gzip.decompress(p.read_bytes()).decode("utf-8").splitlines() if l.strip()]


def as_input(rec: dict) -> dict:
    return {k: rec[k] for k in INPUT_KEYS}


def main() -> int:
    t_start = time.perf_counter()
    E, T = gz_jsonl(DS / "entrees.jsonl.gz"), gz_jsonl(DS / "verite.jsonl.gz")
    p63 = {(r["essai"], r["fenetre"]): r for r in gz_jsonl(PRED63)}
    d = D.Diagnostician()
    res = {"chargement_s": round(d.load_s, 3)}
    # ---- contract: every window of the three parts is accepted
    status = {}
    for e, t in zip(E, T):
        b, s, _ = d.check(as_input(e))
        status.setdefault(t["partie"], {"acceptees": 0, "refusees": []})
        if b or s:
            status[t["partie"]]["refusees"].append([t["essai_plan"], t["fenetre_du_pilote"], b + s])
        else:
            status[t["partie"]]["acceptees"] += 1
    res["contrat"] = status
    # ---- reproduction of 6.3 on test A and test B, and latency of diagnose()
    lat, diffs, n = [], [], {"fenetres": 0, "en_panne": 0, "alertes": 0, "groupes": 0}
    for e, t in zip(E, T):
        if t["partie"] not in ("test_A", "test_B"):
            continue
        ref = p63[(t["essai_plan"], t["fenetre_du_pilote"])]
        t0 = time.perf_counter()
        out = d.diagnose(as_input(e))
        lat.append(time.perf_counter() - t0)
        n["fenetres"] += 1
        key = f"{t['essai_plan']} {t['fenetre_du_pilote']}"
        if out["statut"] != "diagnostic":
            diffs.append([key, "statut", out["statut"]])
            continue
        if out["detection"]["score"] != ref["score_rl"] or out["detection"]["alerte"] != ref["detectee_rl"]:
            diffs.append([key, "détection", out["detection"]["score"], ref["score_rl"]])
        n["alertes"] += out["detection"]["alerte"]
        if t["etiquette"] == "panne":
            n["en_panne"] += 1
            _, ranked = d.scores(as_input(e))
            mine = [[c, round(v, 4)] for c, v in ranked[:10]]
            if mine != ref["classement"]:
                diffs.append([key, "classement", mine[:3], ref["classement"][:3]])
            if [c["cause"] for c in out["causes"]] != [c for c, _ in ref["classement"][:3]]:
                diffs.append([key, "trois causes"])
            g = out["groupe_accepte"]["causes"] if out["groupe_accepte"] else ref["sortie"][:1]
            if g != ref["sortie"]:
                diffs.append([key, "groupe", g, ref["sortie"]])
            n["groupes"] += out["groupe_accepte"] is not None
    ms = sorted(x * 1000 for x in lat)
    res["reproduction_6_3"] = {**n, "ecarts": diffs, "identique": not diffs,
                               "compare": "score et décision du détecteur (6 décimales), 10 premières causes et leurs scores "
                                          "(4 décimales), 3 causes rendues, groupe accepté"}
    res["latence_ms_par_fenetre"] = {"fenetres": len(ms), "mediane": round(statistics.median(ms), 1),
                                     "p95": round(ms[int(0.95 * (len(ms) - 1))], 1), "max": round(ms[-1], 1),
                                     "moyenne": round(statistics.mean(ms), 1)}
    # ---- examples
    D.EXAMPLES.mkdir(parents=True, exist_ok=True)
    idx = {(t["essai_plan"], t["fenetre_du_pilote"]): i for i, t in enumerate(T) if t["partie"] == "test_A"}
    notes = []
    for name, essai, win, what in EXAMPLES:
        i = idx[(essai, win)]
        rec = as_input(E[i])
        out = d.diagnose(rec)
        for suffix, obj in ((".entree.json", rec), (".sortie.json", out)):
            (D.EXAMPLES / (name + suffix)).write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        notes.append({"exemple": name, "partie": "test_A", "verite_terrain": T[i]["scenario"] or "sain", "description": what,
                      "statut": out["statut"], "alerte": out["detection"]["alerte"],
                      "causes": [c["cause"] for c in out["causes"]],
                      "groupe_accepte": out["groupe_accepte"]["causes"] if out["groupe_accepte"] else None})
    res["exemples"] = notes
    # ---- one CLI call, cold (process start, imports, artefacts, one window)
    t0 = time.perf_counter()
    cp = subprocess.run([sys.executable, str(HERE / "diagnostic_6_4.py"), "diagnose", str(D.EXAMPLES / "3_panne_paire_ambigue.entree.json")],
                        capture_output=True, text=True, encoding="utf-8")
    res["commande_cli_s"] = round(time.perf_counter() - t0, 2)
    res["commande_cli_identique"] = cp.returncode == 0 and json.loads(cp.stdout) == json.loads(
        (D.EXAMPLES / "3_panne_paire_ambigue.sortie.json").read_text(encoding="utf-8"))
    res["duree_verification_s"] = round(time.perf_counter() - t_start, 1)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "verification.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    (D.EXAMPLES / "exemples.json").write_text(json.dumps(notes, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in res.items() if k != "contrat"}, indent=1, ensure_ascii=False))
    print({p: (v["acceptees"], len(v["refusees"])) for p, v in status.items()})
    return 0 if not diffs and res["commande_cli_identique"] else 1


if __name__ == "__main__":
    sys.exit(main())
