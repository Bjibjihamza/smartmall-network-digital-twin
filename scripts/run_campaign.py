#!/usr/bin/env python3
"""SmartMall Enterprise, phase 5.2: run the essais of the frozen plan, resumable, with a log of failures and reruns.

Runs inside the VM, as root, from a copy of the repository at the campaign commit:

    python3 scripts/run_campaign.py run   --out DIR --version COMMIT   # start or resume
    python3 scripts/run_campaign.py etat  --out DIR                    # progress

Every essai of docs/enterprise_study/phase5_plan/plan.json is run once with the activity level of the plan
(T1 -> --profil bas, T2 -> --profil haut), in plan order. An essai counts as done only once it is validated
(rc 0, VM clean after teardown, three 16 s windows, data from the collector, no usage error). A failed or
interrupted attempt is moved to DIR/echecs/ and the essai is run again, at most MAX_ATTEMPTS times. On restart,
validated essais are never run again. Everything is logged in DIR/etat.jsonl (one line per attempt).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
PLAN = REPO / "docs" / "enterprise_study" / "phase5_plan" / "plan.json"
LEVEL = {"T1": "bas", "T2": "haut"}
MAX_ATTEMPTS = 3
WINDOW_S, WINDOW_TOL_S = 16.0, 0.5
FROZEN = ["scripts/enterprise_campaign.py", "scripts/enterprise_diagnostic_inputs.py", "scripts/enterprise_fault_pilots.py",
          "scripts/enterprise_integrated_trial.py", "scripts/plan_phase5.py", "docs/enterprise_study/phase5_plan/plan.json"]


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def folder(rank: int, essai: str) -> str:
    slug = unicodedata.normalize("NFKD", essai).encode("ascii", "ignore").decode().replace("#", "_r")
    return f"{rank:03d}-{re.sub(r'[^A-Za-z0-9_-]', '', slug)}"


def jsonl(p: Path) -> list:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def check(d: Path) -> list[str]:
    """Reasons why an attempt is not valid (empty when it is)."""
    gt_f = d / "verite_terrain.json"
    if not gt_f.exists():
        return ["pas de vérité terrain"]
    gt = json.loads(gt_f.read_text(encoding="utf-8"))
    bad = []
    if gt.get("erreurs"):
        bad.append("erreurs d'usage : " + "; ".join(f"{e['usage']}: {e['erreur']}"[:120] for e in gt["erreurs"]))
    if any(v for v in (gt.get("propre_apres") or {"absent": True}).values()):
        bad.append("VM non propre après démontage")
    ev = {}
    for e in jsonl(d / "mesures" / "fenetres.jsonl"):
        ev.setdefault(e["fenetre"], {})[e["evenement"]] = e.get("t_mono")
    if len(ev) != 3 or any(set(v) != {"debut", "fin"} for v in ev.values()):
        bad.append(f"{len(ev)} fenêtres complètes au lieu de 3")
    else:
        for w, v in ev.items():
            if abs((v["fin"] - v["debut"]) - WINDOW_S) > WINDOW_TOL_S:
                bad.append(f"{w} dure {v['fin'] - v['debut']:.2f} s")
    for f in ("battements.jsonl", "sondages.jsonl", "flux.jsonl"):
        p = d / "collecte" / f
        if not p.exists() or p.stat().st_size == 0:
            bad.append(f"collecte/{f} vide")
    return bad


def state(out: Path) -> dict:
    rows = jsonl(out / "etat.jsonl")
    valid = {r["essai"]: r for r in rows if r["valide"]}
    attempts = {}
    for r in rows:
        attempts[r["essai"]] = max(attempts.get(r["essai"], 0), r["tentative"])
    return {"lignes": rows, "valides": valid, "tentatives": attempts}


def log(out: Path, rec: dict) -> None:
    with (out / "etat.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def run(out: Path, version: str, limit: int | None = None) -> int:
    out.mkdir(parents=True, exist_ok=True)
    (out / "echecs").mkdir(exist_ok=True)
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    essais = plan["essais"][:limit] if limit else plan["essais"]
    man_f = out / "manifeste.json"
    hashes = {f: sha(REPO / f) for f in FROZEN}
    if man_f.exists():
        man = json.loads(man_f.read_text(encoding="utf-8"))
        if man["empreintes"] != hashes:
            print("files differ from the campaign start: refusing to mix versions", file=sys.stderr)
            return 2
        man["reprises"].append(now())
    else:
        man = {"version": version, "plan": "docs/enterprise_study/phase5_plan/plan.json", "essais_prevus": len(essais),
               "empreintes": hashes, "debut_utc": now(), "reprises": []}
    man_f.write_text(json.dumps(man, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    st = state(out)
    for rank, e in enumerate(essais, 1):
        if e["essai"] in st["valides"]:
            continue
        name = folder(rank, e["essai"])
        d = out / name
        k = st["tentatives"].get(e["essai"], 0)
        if d.exists():                                   # attempt interrupted before it was logged
            k += 1
            dst = out / "echecs" / f"{name}-t{k}"
            shutil.move(str(d), str(dst))
            log(out, {"essai": e["essai"], "dossier": name, "tentative": k, "valide": False, "rc": None,
                      "raisons": ["interrompu (reprise de la campagne)"], "deplace_vers": f"echecs/{dst.name}", "fin_utc": now()})
        while k < MAX_ATTEMPTS:
            k += 1
            subprocess.run([sys.executable, str(HERE / "enterprise_campaign.py"), "down"], capture_output=True)
            t0, start = time.monotonic(), now()
            p = subprocess.run(["timeout", "600", sys.executable, str(HERE / "enterprise_campaign.py"), "essai",
                                e["scenario"] or "SAIN", "--profil", LEVEL[e["profil"]], "--out", str(d)],
                               capture_output=True, text=True)
            t1 = time.monotonic()
            dn = subprocess.run([sys.executable, str(HERE / "enterprise_campaign.py"), "down"], capture_output=True)
            reasons = ([] if p.returncode == 0 else [f"rc {p.returncode}"]) + ([] if dn.returncode == 0 else ["down en échec"])
            reasons += check(d)
            rec = {"essai": e["essai"], "dossier": name, "rang": rank, "scenario": e["scenario"], "partie": e["partie"],
                   "profil": e["profil"], "tentative": k, "valide": not reasons, "rc": p.returncode, "raisons": reasons,
                   "debut_utc": start, "fin_utc": now(), "duree_s": round(t1 - t0, 1),
                   "duree_avec_controle_s": round(time.monotonic() - t0, 1), "stderr": p.stderr[-600:]}
            if reasons:
                dst = out / "echecs" / f"{name}-t{k}"
                if d.exists():
                    shutil.move(str(d), str(dst))
                rec["deplace_vers"] = f"echecs/{dst.name}"
            log(out, rec)
            print(f"{rank:03d}/{len(essais)} {e['essai']} t{k} {'ok' if not reasons else 'ECHEC ' + reasons[0]} {rec['duree_s']} s",
                  flush=True)
            if not reasons:
                break
        else:
            log(out, {"essai": e["essai"], "dossier": name, "tentative": k, "valide": False, "rc": None,
                      "raisons": [f"abandonné après {MAX_ATTEMPTS} tentatives"], "abandon": True, "fin_utc": now()})
    st = state(out)
    fin = {"fin_utc": now(), "essais_prevus": len(essais), "essais_valides": len(st["valides"]),
           "tentatives": len([r for r in st["lignes"] if "tentative" in r and not r.get("abandon")]),
           "abandons": sorted({r["essai"] for r in st["lignes"] if r.get("abandon")} - set(st["valides"]))}
    (out / "fin.json").write_text(json.dumps(fin, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(fin, ensure_ascii=False))
    return 0 if fin["essais_valides"] == len(essais) else 1


def progress(out: Path) -> int:
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    st = state(out)
    done = st["valides"]
    fails = [r for r in st["lignes"] if not r["valide"]]
    durs = [r["duree_avec_controle_s"] for r in done.values() if r.get("duree_avec_controle_s")]
    mean = sum(durs) / len(durs) if durs else None
    left = len(plan["essais"]) - len(done)
    print(json.dumps({"valides": len(done), "prevus": len(plan["essais"]), "echecs_et_relances": len(fails),
                      "derniere": max((r["fin_utc"] for r in st["lignes"]), default=None),
                      "moyenne_s": round(mean, 1) if mean else None,
                      "reste_s": round(left * mean) if mean else None, "fini": (out / "fin.json").exists()},
                     ensure_ascii=False))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", choices=["run", "etat"])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--version", default="inconnue")
    ap.add_argument("--limite", type=int, help="only the first N essais of the plan (rehearsal in a scratch folder)")
    a = ap.parse_args(argv)
    return run(a.out, a.version, a.limite) if a.action == "run" else progress(a.out)


if __name__ == "__main__":
    sys.exit(main())
