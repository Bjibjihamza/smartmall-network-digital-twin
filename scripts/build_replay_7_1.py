#!/usr/bin/env python3
"""SmartMall Enterprise, phase 7.1: replay scenarios of the diagnostic in the viewer.

    python scripts/build_replay_7_1.py            # writes data/replay/enterprise_7_1/{rejeux,verite}.json
    python scripts/build_replay_7_1.py --check    # fails if the committed files differ from a fresh build

The windows are collector windows recorded in the 5.2 dataset (test A and test B, never the training part). Two files
are written, and they are kept apart on purpose:

  rejeux.json   what the viewer sends to the diagnostic: for each step, only the input of the model contract
                (fenetre, duree_s, disponible, mesures). No label, no scenario, no part, no plan name.
  verite.json   the ground truth of the same steps, shown in a separate box to explain the scenario. The replay
                server serves it on its own route; it never goes through Diagnostician.

One step is not a recorded window as it is: the "entrée insuffisante" scenario takes a recorded window and removes its
interface counters (CNT-IF declared unavailable), a case the model never saw. The transformation is written next to it.
"""
from __future__ import annotations

import argparse
import copy
import gzip
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DS = REPO / "data" / "datasets" / "enterprise_5_2"
OUT = REPO / "data" / "replay" / "enterprise_7_1"
INPUT_KEYS = ("fenetre", "duree_s", "disponible", "mesures")
TRUTH_KEYS = ("etiquette", "scenario", "partie", "essai_plan", "fenetre_du_pilote", "retablissement_effectif")

# (scenario id, title, what it shows, [(essai of the plan, window of the pilot), ...], transformation or None)
SCENARIOS = [
    ("parcours", "Parcours complet en trois fenêtres",
     "Trois fenêtres successives d'un même essai du test A : avant, pendant et après une panne.",
     [("F-OFF-SW-SEC#5", "w01"), ("F-OFF-SW-SEC#5", "w02"), ("F-OFF-SW-SEC#5", "w03")], None),
    ("paire", "Panne avec paire indiscernable",
     "Trois fenêtres d'un essai du test A dont la panne touche une paire de causes que les mesures ne séparent pas.",
     [("F-CUT-ACC-POS-A#5", "w01"), ("F-CUT-ACC-POS-A#5", "w02"), ("F-CUT-ACC-POS-A#5", "w03")], None),
    ("insuffisante", "Entrée insuffisante",
     "La fenêtre de panne du parcours complet, privée de ses compteurs d'interfaces : le modèle ne l'a jamais vue ainsi.",
     [("F-OFF-SW-SEC#5", "w02")], "sans_compteurs_interfaces"),
    ("cible_reservee", "Cible jamais vue à l'entraînement (test B)",
     "Une fenêtre de panne du test B, sur une cible réservée à ce test ; le classement du modèle peut se tromper.",
     [("F-SVC-SRV-APP-Web#2", "w02")], None),
]
TRANSFORMS = {
    "sans_compteurs_interfaces": "fenêtre enregistrée modifiée pour la démo : la source CNT-IF est déclarée indisponible "
                                 "et ses 42 compteurs d'interfaces sont remplacés par null (non mesurés)",
}


def gz_jsonl(p: Path) -> list:
    return [json.loads(l) for l in gzip.decompress(p.read_bytes()).decode("utf-8").splitlines() if l.strip()]


def transform(rec: dict, how: str) -> dict:
    rec = copy.deepcopy(rec)
    if how == "sans_compteurs_interfaces":
        rec["disponible"]["CNT-IF"] = False
        rec["mesures"]["CNT-IF"] = {i: None for i in rec["mesures"]["CNT-IF"]}
        rec["fenetre"] = rec["fenetre"] + "-sans-cnt-if"
        return rec
    raise ValueError(how)


def build() -> tuple[dict, dict]:
    E, T = gz_jsonl(DS / "entrees.jsonl.gz"), gz_jsonl(DS / "verite.jsonl.gz")
    idx = {(t["essai_plan"], t["fenetre_du_pilote"]): (e, t) for e, t in zip(E, T)}
    rejeux, verite = [], {}
    for sid, title, text, steps, how in SCENARIOS:
        out_steps = []
        for k, key in enumerate(steps, 1):
            e, t = idx[key]
            assert e["fenetre"] == t["fenetre"] and t["partie"] in ("test_A", "test_B"), key
            rec = {x: e[x] for x in INPUT_KEYS}
            if how:
                rec = transform(rec, how)
            step_id = f"f{k}"
            step = {"id": step_id, "titre": f"Fenêtre {k} / {len(steps)}", "entree": rec}
            if how:
                step["modification"] = TRANSFORMS[how]          # a property of the replayed input, not of the truth
            out_steps.append(step)
            truth = {x: t.get(x) for x in TRUTH_KEYS}
            truth["test"] = {"test_A": "A", "test_B": "B"}[t["partie"]]
            verite[f"{sid}/{step_id}"] = truth
        rejeux.append({"id": sid, "titre": title, "texte": text, "etapes": out_steps})
    head = {"contrat_entree": "smartmall-diagnostic/1",
            "origine": "fenêtres du collecteur enregistrées dans data/datasets/enterprise_5_2 (tests A et B)",
            "mode": "rejeu"}
    return ({**head, "scenarios": rejeux},
            {**head, "note": "vérité terrain, affichée à part pour expliquer le scénario ; jamais envoyée au diagnostic",
             "etapes": verite})


def dump(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=False) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    rejeux, verite = build()
    files = {OUT / "rejeux.json": dump(rejeux), OUT / "verite.json": dump(verite)}
    if a.check:
        bad = [p.name for p, s in files.items() if not p.exists() or p.read_text(encoding="utf-8") != s]
        print("à jour" if not bad else f"à régénérer : {bad}")
        return 1 if bad else 0
    OUT.mkdir(parents=True, exist_ok=True)
    for p, s in files.items():
        p.write_text(s, encoding="utf-8", newline="\n")
        print(p.relative_to(REPO).as_posix(), len(s.encode()), "octets")
    return 0


if __name__ == "__main__":
    sys.exit(main())
