#!/usr/bin/env python3
"""SmartMall Enterprise, phase 5.2: build the dataset of the campaign and its quality report.

Reads the campaign folder written by scripts/run_campaign.py (one sub-folder per validated essai, etat.jsonl,
manifeste.json, fin.json). The folder must be named `campagne`: window ids are hashed from `campagne/<essai>`.

    python scripts/dataset_5_2.py build   CAMPAGNE --out data/datasets/enterprise_5_2
    python scripts/dataset_5_2.py archive CAMPAGNE --out data/datasets/enterprise_5_2   # raw essais, one .tar.xz each
    python scripts/dataset_5_2.py restore CAMPAGNE --out data/datasets/enterprise_5_2   # raw essais back from the archives

Outputs (in --out):
    entrees.jsonl.gz     one input record per window (measures and availability mask only, see FAULT_PROTOCOL_4_4)
    verite.jsonl.gz      ground truth of the same windows, same order (essai of the plan, part, level, label, scenario)
    essais.jsonl         one line per essai of the plan: folder, part, level, attempts, durations
    evaluation.json.gz   detection and localisation by the a priori model of 4.4 (kept as is, wrong or not)
    qualite.json         the quality report (windows, time attribution, missing data, markers, partitions, reruns)
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import gzip
import hashlib
import io
import json
import statistics
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
PLAN = REPO / "docs" / "enterprise_study" / "phase5_plan" / "plan.json"

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("inputs_for_dataset", HERE / "enterprise_diagnostic_inputs.py")
DI = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(DI)
WINDOW_S = 16.0
# class counted by the NAT counters for each NAT scenario object (see enterprise_campaign.NAT_SRC)
NAT_CLASS = {"NAT VLAN 31": "10.20.31.0/28", "NAT VLAN 50": "10.20.50.0/24", "NAT VLAN 55": "10.20.55.0/27",
             "NAT SRV-INFRA": "10.20.60.11"}


def restoration_checks(E: list, T: list, cat: dict) -> list:
    """Restored windows where the fault visibly persists. Measured rule (5.2): after a NAT rule is put back, the
    counter of its class must count again; the emulated router keeps the untranslated connection entries of the
    fault, so a source that reuses its ports (dnsmasq towards the external DNS) stays untranslated. Sets
    retablissement_effectif on every restored window of the ground truth and returns the windows where it fails."""
    obj = {s["id"]: s["verite_terrain"]["objet"] for s in cat["scenarios"]}
    win = {(t["essai_plan"], t["fenetre_du_pilote"]): e for e, t in zip(E, T)}
    bad = []
    for e, t in zip(E, T):
        if t["etiquette"] != "retabli":
            continue
        t["retablissement_effectif"] = True
        o = obj.get(t["scenario_de_l_essai"])
        if o in NAT_CLASS:
            c = NAT_CLASS[o]
            before = win[(t["essai_plan"], "w01")]["mesures"]["CNT-NAT"][c]["paquets"]
            now_ = e["mesures"]["CNT-NAT"][c]["paquets"]
            if before and now_ == 0:
                t["retablissement_effectif"] = False
                t["retablissement_raison"] = f"compteur NAT de {c} à 0 après rétablissement ({before} dans la fenêtre saine)"
                bad.append({"essai": t["essai_plan"], "fenetre": t["fenetre_du_pilote"], "partie": t["partie"],
                            "raison": t["retablissement_raison"]})
    return bad


def jsonl(p: Path) -> list:
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


def gz_lines(rows: list) -> bytes:
    return gzip.compress("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode("utf-8"), mtime=0)


def load_campaign(root: Path) -> dict:
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    etat = jsonl(root / "etat.jsonl")
    valid = {r["essai"]: r for r in etat if r.get("valide")}
    return {"plan": plan, "etat": etat, "valides": valid,
            "manifeste": json.loads((root / "manifeste.json").read_text(encoding="utf-8")),
            "fin": json.loads((root / "fin.json").read_text(encoding="utf-8")) if (root / "fin.json").exists() else None}


def evaluate(runs: list[Path], data: dict, train: set, cat: dict) -> list:
    """The a priori localiser of 4.4 on every window. The healthy reference is taken from the healthy windows of
    the training part only (no test window is ever used as a reference)."""
    vm = DI.VM()
    F = DI.flows(vm, cat)
    ref = [i for r in runs if r.name in train for i, t in zip(*data[r]) if t["etiquette"] == "sain"]
    base = DI.baseline(ref)
    med = [i["mesures"]["U-VID"]["accuse_median_s"] for i in ref if i["mesures"]["U-VID"]]
    hmed = statistics.median([x for x in med if x is not None]) if med else None
    out = []
    for r in runs:
        for rec, t in zip(*data[r]):
            o = DI.observe(rec, base, vm)
            d = DI.detect(o)
            row = {"essai": t["essai_plan"], "fenetre": t["fenetre_du_pilote"], "etiquette": t["etiquette"],
                   "scenario": t["scenario"], "partie": t["partie"], "profil": t["profil"],
                   "detectee": d["anormale"], "raisons": d["raisons"]}
            if t["etiquette"] == "panne":
                loc = DI.localize(o, cat, vm, F, base, hmed)
                c = set(loc["causes"])
                row["causes"] = loc["causes"]
                row["localisation"] = ("exacte" if c == {t["scenario"]} else
                                       "groupe accepté" if t["scenario"] in c and any(c <= g for g in DI.ACCEPTED_GROUPS) else
                                       "plusieurs causes, dont la vraie" if t["scenario"] in c else "vraie cause écartée")
                if t["scenario"] not in c:
                    row["rejet_de_la_vraie_cause"] = loc["rejets"].get(t["scenario"])
            out.append(row)
    return out


def build(root: Path, out: Path) -> int:
    C = load_campaign(root)
    plan, valid = C["plan"], C["valides"]
    cat = DI.FP.catalog()
    vm = DI.VM()
    by_essai = {e["essai"]: e for e in C["plan"]["essais"]}
    runs, data, E, T, Q = [], {}, [], [], collections.defaultdict(list)
    for rank, e in enumerate(plan["essais"], 1):
        v = valid.get(e["essai"])
        if not v:
            Q["essais_manquants"].append(e["essai"])
            continue
        r = root / v["dossier"]
        runs.append(r)
        ins, truth = DI.build_collected(r, cat, vm)
        for t in truth:
            t.update(essai_plan=e["essai"], partie=e["partie"], profil=e["profil"], dossier=v["dossier"],
                     scenario_de_l_essai=e["scenario"])
            t.pop("pilote", None)
            t.pop("cle", None)
            t.pop("parametre", None)
        data[r] = (ins, truth)
        E += ins
        T += truth
    restored_bad = restoration_checks(E, T, cat)
    train = {valid[e]["dossier"] for e in valid if by_essai[e]["partie"] == "entrainement"}
    ev = evaluate(runs, data, train, cat)
    # ---- quality
    q = {}
    exp = len(plan["essais"]) * 3
    labels = collections.Counter(t["etiquette"] for t in T)
    per = collections.Counter(t["essai_plan"] for t in T)
    q["fenetres"] = {"attendues": exp, "trouvees": len(E), "par_etiquette": dict(sorted(labels.items())),
                     "essais_sans_trois_fenetres": sorted(k for k, n in per.items() if n != 3),
                     "essais_manquants": Q["essais_manquants"]}
    att = collections.Counter()
    order_bad, drift, lengths = {}, [], []
    for r in runs:
        a = DI.attribution(r)
        att.update({k: x for k, x in a.items() if isinstance(x, int)})
        o = DI.ordre(r)
        if not o.get("verifiable") or o["ecarts"]:
            order_bad[r.name] = o.get("ecarts", ["non vérifiable"])
        drift += [abs(x) for x in o.get("derive_horloge_s", {}).values()]
        ev_w = {}
        for x in jsonl(r / "mesures" / "fenetres.jsonl"):
            ev_w.setdefault(x["fenetre"], {})[x["evenement"]] = x["t_mono"]
        lengths += [v["fin"] - v["debut"] for v in ev_w.values()]
    q["rattachement_temporel"] = {**dict(sorted(att.items())), "ordre_ecarts": order_bad,
                                  "derive_horloge_max_s": round(max(drift), 4) if drift else None,
                                  "duree_fenetre_s": {"min": round(min(lengths), 2), "max": round(max(lengths), 2)},
                                  "fenetres_hors_16_s_plus_ou_moins_0_5": sum(abs(x - WINDOW_S) > 0.5 for x in lengths)}
    # missing data: what the model expects to be there and is not, by label and source
    miss = collections.defaultdict(collections.Counter)
    gaps = collections.Counter()
    for rec, t in zip(E, T):
        for k, ok in rec["disponible"].items():
            if k.startswith("EQ:"):
                continue
            if not ok:
                miss[t["etiquette"]][k] += 1
        for k in t["ecarts_disponibilite"]:
            gaps[k] += 1
    nulls = collections.Counter()
    for rec in E:
        for k, x in rec["mesures"].items():
            if x is None and rec["disponible"].get(k, True):
                nulls[k] += 1                          # a source said available whose measure is missing
    q["donnees_manquantes"] = {"sources_indisponibles_par_etiquette": {k: dict(sorted(v.items())) for k, v in sorted(miss.items())},
                               "ecarts_reel_modele": dict(sorted(gaps.items())),
                               "mesure_absente_alors_que_disponible": dict(sorted(nulls.items())),
                               "fenetres_saines_avec_source_indisponible": sum(1 for rec, t in zip(E, T) if t["etiquette"] == "sain" and
                                                                                any(not ok for k, ok in rec["disponible"].items() if not k.startswith("EQ:")))}
    q["marqueurs"] = {"entrees_avec_chaine_interdite": sum(bool(DI.sanitized(x)) for x in E),
                      "essais_avec_marqueur_dans_le_flux_brut": sorted(r.name for r in runs if DI.raw_markers(r))}
    # partitions
    parts = collections.defaultdict(set)
    for t in T:
        parts[t["essai_plan"]].add(t["partie"])
    held = set(plan["premiere_campagne"]["cibles_reservees_au_test"])
    target = {s["id"]: s["verite_terrain"]["cible"] for s in cat["scenarios"]}
    grid = collections.defaultdict(collections.Counter)
    for e in plan["essais"]:
        if e["essai"] in valid:
            grid[e["profil"]][e["partie"] + ("_sains" if e["scenario"] is None else "_pannes")] += 1
    ids_e = [x["essai"] for x in E]
    q["partitions"] = {
        "essais_dans_plusieurs_parties": sorted(k for k, v in parts.items() if len(v) > 1),
        "partie_differente_du_plan": sorted(t["essai_plan"] for t in T if t["partie"] != by_essai[t["essai_plan"]]["partie"]),
        "profil_different_du_plan": sorted({t["essai_plan"] for t in T if t["profil"] != by_essai[t["essai_plan"]]["profil"]}),
        "cible_reservee_hors_test_B": sorted({t["essai_plan"] for t in T if t["scenario"] and target[t["scenario"]] in held
                                             and t["partie"] != "test_B"}),
        "identifiants_de_fenetre_dupliques": len(ids_e) - len({x["fenetre"] for x in E}),
        "par_profil_et_partie": {p: dict(sorted(c.items())) for p, c in sorted(grid.items())},
        "conforme_au_plan": {p: dict(sorted(c.items())) for p, c in sorted(grid.items())} ==
                            plan["premiere_campagne"]["par_profil_et_partie"]}
    # reruns and failures
    et = C["etat"]
    q["echecs_et_relances"] = {
        "tentatives": sum(1 for r in et if "tentative" in r and not r.get("abandon")),
        "echecs": [{"essai": r["essai"], "tentative": r["tentative"], "raisons": r["raisons"], "deplace_vers": r.get("deplace_vers")}
                   for r in et if not r.get("valide")],
        "essais_relances_puis_valides": sorted({r["essai"] for r in et if not r.get("valide")} & set(valid)),
        "abandons": sorted({r["essai"] for r in et if r.get("abandon")} - set(valid))}
    durs = [v["duree_avec_controle_s"] for v in valid.values()]
    t0 = dt.datetime.fromisoformat(C["manifeste"]["debut_utc"])
    t1 = dt.datetime.fromisoformat(C["fin"]["fin_utc"]) if C["fin"] else None
    q["duree"] = {"debut_utc": C["manifeste"]["debut_utc"], "fin_utc": C["fin"]["fin_utc"] if C["fin"] else None,
                  "reprises_utc": C["manifeste"]["reprises"],
                  "duree_reelle_s": round((t1 - t0).total_seconds()) if t1 else None,
                  "somme_des_tentatives_s": round(sum(r.get("duree_avec_controle_s", 0) for r in et), 1),
                  "par_essai_valide_s": {"moyenne": round(statistics.mean(durs), 1), "min": min(durs), "max": max(durs)}}
    faults = [x for x in ev if x["etiquette"] == "panne"]
    healthy = [x for x in ev if x["etiquette"] != "panne"]
    q["localiseur_a_priori"] = {
        "detectees": sum(x["detectee"] for x in faults), "fenetres_en_panne": len(faults),
        "fausses_alertes": sum(x["detectee"] for x in healthy), "fenetres_saines_ou_retablies": len(healthy),
        "localisation": dict(sorted(collections.Counter(x["localisation"] for x in faults).items())),
        "par_partie": {p: dict(sorted(collections.Counter(x["localisation"] for x in faults if x["partie"] == p).items()))
                       for p in ("entrainement", "test_A", "test_B")},
        "note": "essais conservés même quand le localiseur se trompe ; référence saine prise dans l'entraînement seulement"}
    q["retablissements"] = {"fenetres_retablies": labels["retabli"], "non_effectifs": restored_bad,
                            "note": "fenêtres conservées et signalées dans verite.jsonl (retablissement_effectif) ; "
                                    "à ne pas prendre comme fenêtres saines"}
    q["versions"] = {"campagne": C["manifeste"]["version"], "empreintes_sha256": C["manifeste"]["empreintes"],
                     "plan_sha256": hashlib.sha256(PLAN.read_bytes()).hexdigest()}
    q["verdict"] = {
        "fenetres_completes": len(E) == exp and not q["fenetres"]["essais_sans_trois_fenetres"],
        "rattachement": att["mal_classes"] == 0 and att["en_retard_et_reclasses"] == 0 and not order_bad and
                        q["rattachement_temporel"]["fenetres_hors_16_s_plus_ou_moins_0_5"] == 0,
        "sans_ecart_de_disponibilite": not gaps and not nulls and q["donnees_manquantes"]["fenetres_saines_avec_source_indisponible"] == 0,
        "sans_marqueur": q["marqueurs"]["entrees_avec_chaine_interdite"] == 0 and not q["marqueurs"]["essais_avec_marqueur_dans_le_flux_brut"],
        "partitions_intactes": not any(q["partitions"][k] for k in ("essais_dans_plusieurs_parties", "partie_differente_du_plan",
                                                                    "profil_different_du_plan", "cible_reservee_hors_test_B",
                                                                    "identifiants_de_fenetre_dupliques")) and q["partitions"]["conforme_au_plan"],
        "retablissements_effectifs": not restored_bad}
    out.mkdir(parents=True, exist_ok=True)
    (out / "entrees.jsonl.gz").write_bytes(gz_lines(E))
    (out / "verite.jsonl.gz").write_bytes(gz_lines(T))
    (out / "evaluation.json.gz").write_bytes(gz_lines(ev))
    rows = []
    for rank, e in enumerate(plan["essais"], 1):
        v = valid.get(e["essai"], {})
        rows.append({"rang": rank, "essai": e["essai"], "scenario": e["scenario"], "partie": e["partie"], "profil": e["profil"],
                     "dossier": v.get("dossier"), "valide": bool(v), "tentatives": sum(1 for r in C["etat"] if r["essai"] == e["essai"]
                                                                                          and "tentative" in r and not r.get("abandon")),
                     "debut_utc": v.get("debut_utc"), "duree_s": v.get("duree_s"), "duree_avec_controle_s": v.get("duree_avec_controle_s")})
    (out / "essais.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8", newline="\n")
    (out / "qualite.json").write_text(json.dumps(q, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: q[k] for k in ("verdict", "fenetres", "duree")}, indent=1, ensure_ascii=False))
    return 0 if all(q["verdict"].values()) else 1


def archive(root: Path, out: Path) -> int:
    """One deterministic .tar.xz per validated essai, plus the campaign logs, in out/brut/."""
    C = load_campaign(root)
    B = out / "brut"
    B.mkdir(parents=True, exist_ok=True)

    def add(tf, path: Path, arc: str):
        data = path.read_bytes()
        ti = tarfile.TarInfo(arc)
        ti.size, ti.mtime, ti.mode, ti.uid, ti.gid, ti.uname, ti.gname = len(data), 0, 0o644, 0, 0, "", ""
        tf.addfile(ti, io.BytesIO(data))

    for v in sorted(C["valides"].values(), key=lambda x: x["dossier"]):
        d = root / v["dossier"]
        with tarfile.open(B / f"{v['dossier']}.tar.xz", "w:xz") as tf:
            for p in sorted(x for x in d.rglob("*") if x.is_file()):
                add(tf, p, f"campagne/{v['dossier']}/{p.relative_to(d).as_posix()}")
    for d in sorted(p for p in (root / "echecs").glob("*") if p.is_dir()):     # failed attempts, kept as a trace
        (B / "echecs").mkdir(exist_ok=True)
        with tarfile.open(B / "echecs" / f"{d.name}.tar.xz", "w:xz") as tf:
            for p in sorted(x for x in d.rglob("*") if x.is_file()):
                add(tf, p, f"echecs/{d.name}/{p.relative_to(d).as_posix()}")
    for f in ("etat.jsonl", "manifeste.json", "fin.json"):
        if (root / f).exists():
            (out / "campagne").mkdir(exist_ok=True)
            (out / "campagne" / f).write_bytes((root / f).read_bytes())
    print(f"{len(C['valides'])} essais archived in {B}")
    return 0


def restore(root: Path, out: Path) -> int:
    """Unpack the raw archives of out/brut/ into root (named campagne), with the campaign logs."""
    root.mkdir(parents=True, exist_ok=True)
    n = 0
    for f in sorted((out / "brut").glob("*.tar.xz")):
        with tarfile.open(f, "r:xz") as tf:
            for m in tf.getmembers():
                if not m.isfile() or not m.name.startswith("campagne/") or ".." in Path(m.name).parts:
                    raise ValueError(f"unexpected member {m.name} in {f.name}")
                dst = root / Path(m.name).relative_to("campagne")
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(tf.extractfile(m).read())
        n += 1
    for f in (out / "campagne").glob("*"):
        (root / f.name).write_bytes(f.read_bytes())
    print(f"{n} essais restored in {root}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("action", choices=["build", "archive", "restore"])
    ap.add_argument("campagne", type=Path)
    ap.add_argument("--out", type=Path, default=REPO / "data" / "datasets" / "enterprise_5_2")
    a = ap.parse_args(argv)
    if a.campagne.name != "campagne":
        print("the campaign folder must be named 'campagne' (window ids are hashed from it)", file=sys.stderr)
        return 2
    return {"build": build, "archive": archive, "restore": restore}[a.action](a.campagne, a.out)


if __name__ == "__main__":
    sys.exit(main())
