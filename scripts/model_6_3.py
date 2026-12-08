#!/usr/bin/env python3
"""SmartMall Enterprise, phase 6.3: the frozen model, measured once on test A and test B.

    python scripts/model_6_3.py freeze      # training part only -> data/results/enterprise_6_3/fige/
    python scripts/model_6_3.py evaluate    # frozen artefacts on test A and test B -> data/results/enterprise_6_3/

`freeze` reads the training part (entrainement) of data/datasets/enterprise_5_2 and nothing else. It fixes, before
test A or test B is read:

  inputs          the window features of 6.1 (detection) and the (window, cause) features of 6.2 (localisation),
                  computed against one healthy reference: the healthy windows of the whole training part, saved
                  as data (active cables, video median, interface, total and service medians);
  detection       logistic regression of 6.1. C and the threshold are chosen on out-of-fold scores of the training
                  part, with both 6.1 splits (CV-E, essais grouped; CV-C, whole targets held out): the highest
                  lowest recall of the two, with at most MAX_FA false alarms in each; ties go to the highest threshold;
  localisation    the 6.2 forest with the settings proposed in MODELS_6_2.md section 7: 200 trees, depth 12, at
                  least 3 samples per leaf, no family or role one-hot; refitted once on all training fault windows;
  output          the ranking of the 77 candidate causes; when the first two causes form one of the 14 pairs the
                  measures cannot separate (train_6_2.INDISTINGUISHABLE), both are given together as a group.

The manifest records the SHA-256 of every artefact and of the code that computes the inputs. `evaluate` refuses to
run if any of them changed, then applies the frozen pipeline and the rule system of 4.4 to the same windows of test A
and test B, with no choice left to make. The restored windows where the fault persists (retablissement_effectif
false) are never counted as healthy examples.
"""
from __future__ import annotations

import collections
import gzip
import hashlib
import importlib.util
import json
import platform
import statistics
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import sklearn

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "data" / "results" / "enterprise_6_3"
FROZEN = OUT / "fige"

_spec = importlib.util.spec_from_file_location("train_6_2_for_6_3", HERE / "train_6_2.py")
T2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(T2)
T1, DI = T2.T1, T2.DI

SEED = T1.SEED
MAX_FA = T1.MAX_FA
C_GRID = T1.C_GRID
FOREST = {"max_depth": 12, "min_samples_leaf": 3, "familles": False}
GROUPS = [sorted(g) for g in T2.INDISTINGUISHABLE]
CODE = [HERE / "model_6_3.py", HERE / "train_6_2.py", HERE / "train_6_1.py", HERE / "enterprise_diagnostic_inputs.py",
        HERE / "enterprise_fault_pilots.py"]
PARTS = {"A": "test_A", "B": "test_B"}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rel(p: Path) -> str:
    return p.relative_to(REPO).as_posix()


def write_json(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


# ------------------------------------------------------------------------------------------------ data of one part
class Part(T1.Data):
    """Same object as train_6_1.Data (catalogue, VM, causes), restricted to the windows of one part."""

    def __init__(self, partie: str):
        super().__init__()
        if partie == "entrainement":
            return
        E, T = T1.gz_jsonl(T1.DS / "entrees.jsonl.gz"), T1.gz_jsonl(T1.DS / "verite.jsonl.gz")
        keep = [i for i, t in enumerate(T) if t["partie"] == partie]
        self.E, self.T = [E[i] for i in keep], [T[i] for i in keep]
        self.essais = sorted({t["essai_plan"] for t in self.T})
        self.essai_scenario = {t["essai_plan"]: t["scenario_de_l_essai"] for t in self.T}
        self.y = np.array([1 if t["etiquette"] == "panne" else 0 for t in self.T])
        self.excluded = np.array([t.get("retablissement_effectif") is False for t in self.T])
        self.essai_of = np.array([t["essai_plan"] for t in self.T])
        self.level = np.array([t["profil"] for t in self.T])


# ------------------------------------------------------------------------------------------------ healthy reference
def reference_to_json(ctx) -> dict:
    return {"cables_actifs": sorted(ctx.base), "video_mediane_s": ctx.hmed, "total_median": ctx.tot_med,
            "interfaces_medianes": dict(sorted(ctx.if_med.items())),
            "services_medians": {f"{s}|{k}": v for (s, k), v in sorted(ctx.svc_med.items())}}


def reference_from_json(data, ref: dict):
    """A Context62 rebuilt from the frozen reference only (the cause predictions follow from the topology)."""
    ctx = object.__new__(T2.Context62)
    ctx.base = set(ref["cables_actifs"])
    ctx.hmed = ref["video_mediane_s"]
    ctx.tot_med = ref["total_median"]
    ctx.if_med = dict(ref["interfaces_medianes"])
    ctx.svc_med = {tuple(k.split("|", 1)): v for k, v in ref["services_medians"].items()}
    ctx.pred = {c: DI.predict(data.scen[c], data.vm, data.F, ctx.base) for c in data.causes}
    return ctx


def window_X(data, ctx, wins) -> tuple[np.ndarray, dict]:
    obs = {i: DI.observe(data.E[i], ctx.base, data.vm) for i in wins}
    return np.array([T1.window_features(data.E[i], obs[i], ctx) for i in wins]), obs


# ------------------------------------------------------------------------------------------------ freeze
def detection_choice(data, log) -> dict:
    """Out-of-fold detector scores on the training part for each C, with the two 6.1 splits."""
    oof = {}
    for kind, split in (("CV-E", T1.folds_by_essai), ("CV-C", T1.folds_by_target)):
        folds = split(data, data.essais, T1.K_OUTER, SEED)
        s = {C: np.zeros(len(data.T)) for C in C_GRID}
        for k, va in enumerate(folds):
            tr = [e for j, f in enumerate(folds) if j != k for e in f]
            tr_w, va_w = T1.windows_of(data, tr), T1.windows_of(data, va)
            ctx = T1.Context(data, tr_w)
            Xtr, _ = window_X(data, ctx, tr_w)
            Xva, _ = window_X(data, ctx, va_w)
            keep = ~data.excluded[tr_w]
            for C in C_GRID:
                m = T1.make_pipeline(T1.StandardScaler(), T1.LogisticRegression(C=C, class_weight="balanced", max_iter=5000))
                m.fit(Xtr[keep], data.y[tr_w][keep])
                s[C][va_w] = m.predict_proba(Xva)[:, 1]
        oof[kind] = s
        log(f"détection, scores hors pli {kind} : faits")
    ok = ~data.excluded
    y = data.y[ok]
    best, table = None, []
    for C in C_GRID:
        cands = sorted(set(np.round(np.concatenate([oof[k][C][ok] for k in oof]), 6))) + [1.0 + 1e-9]
        bc = None
        for th in cands:
            r = {}
            for kind in oof:
                p = oof[kind][C][ok] >= th
                r[kind] = (float(p[y == 1].mean()), float(p[y == 0].mean()))
            if all(fa <= MAX_FA for _, fa in r.values()):
                key = (min(rc for rc, _ in r.values()), statistics.mean(rc for rc, _ in r.values()), th)
                if bc is None or key > bc[0]:
                    bc = (key, th, r)
        table.append({"C": C, "seuil": round(float(bc[1]), 6),
                      **{f"rappel_{k}": round(v[0], 4) for k, v in bc[2].items()},
                      **{f"fausses_alertes_{k}": round(v[1], 4) for k, v in bc[2].items()}})
        if best is None or (bc[0], -C) > (best[0], -best[3]):
            best = (bc[0], bc[1], bc[2], C)
    return {"C": best[3], "seuil": round(float(best[1]), 6), "grille": table,
            "negatifs_hors_pli": int((y == 0).sum()), "pannes_hors_pli": int((y == 1).sum())}


def freeze(log) -> dict:
    t0 = time.perf_counter()
    data = Part("entrainement")
    assert {t["partie"] for t in data.T} == {"entrainement"}
    topo = T2.Topo(data)
    log(f"entraînement : {len(data.essais)} essais, {len(data.T)} fenêtres, {int(data.excluded.sum())} exclues")
    choice = detection_choice(data, log)
    log(f"détection : C={choice['C']} seuil={choice['seuil']}")
    allw = np.arange(len(data.T))
    ctx = T2.Context62(data, allw)
    X, _ = window_X(data, ctx, allw)
    keep = ~data.excluded
    det = T1.make_pipeline(T1.StandardScaler(), T1.LogisticRegression(C=choice["C"], class_weight="balanced", max_iter=5000))
    det.fit(X[keep], data.y[keep])
    feats = T2.Features62(data, topo, ctx, allw)
    rf = T2.fit_forest(data, feats, allw, FOREST)
    n_feat = feats.X(int(np.flatnonzero(data.y == 1)[0]), False).shape[1]
    FROZEN.mkdir(parents=True, exist_ok=True)
    write_json(FROZEN / "reference_saine.json", reference_to_json(ctx))
    joblib.dump(det, FROZEN / "detection.joblib", compress=3)
    joblib.dump(rf, FROZEN / "localisation.joblib", compress=3)
    sc, lr = det.named_steps["standardscaler"], det.named_steps["logisticregression"]
    write_json(FROZEN / "detection.json", {"C": choice["C"], "seuil": choice["seuil"], "moyennes": sc.mean_.round(10).tolist(),
                                           "echelles": sc.scale_.round(10).tolist(), "coefficients": lr.coef_[0].round(10).tolist(),
                                           "ordonnee": round(float(lr.intercept_[0]), 10)})
    files = ["reference_saine.json", "detection.joblib", "detection.json", "localisation.joblib"]
    manifest = {
        "phase": "6.3", "base": "cb2bd08",
        "dataset": {"dossier": rel(T1.DS), "partie_lue": "entrainement",
                    "entrees_sha256": sha(T1.DS / "entrees.jsonl.gz"), "verite_sha256": sha(T1.DS / "verite.jsonl.gz"),
                    "essais": len(data.essais), "fenetres": len(data.T), "fenetres_en_panne": int(data.y.sum()),
                    "fenetres_exclues": int(data.excluded.sum())},
        "entrees": {"detection": f"train_6_1.window_features, {X.shape[1]} valeurs par fenêtre",
                    "localisation": f"train_6_2.Features62 sans indicateurs de famille ni de rôle, {n_feat} valeurs par (fenêtre, cause)",
                    "reference_saine": "fenêtres saines de toute la partition d'entraînement (reference_saine.json)",
                    "causes_candidates": data.causes},
        "detection": {"modele": "StandardScaler puis LogisticRegression(class_weight=balanced)", **choice,
                      "regle": f"plus grand rappel minimal entre CV-E et CV-C, au plus {MAX_FA:.0%} de fausses alertes dans chacune"},
        "localisation": {"modele": "RandomForestClassifier(class_weight=balanced_subsample)", "arbres": T1.N_TREES,
                         "profondeur_max": FOREST["max_depth"], "exemples_par_feuille_min": FOREST["min_samples_leaf"],
                         "indicateurs_famille_role": FOREST["familles"], "graine": SEED,
                         "lignes_d_entrainement": int(data.y.sum()) * len(data.causes)},
        "sortie": {"regle": "classement des causes ; si les deux premières forment une paire indiscernable, elles sont rendues ensemble",
                   "paires_indiscernables": GROUPS},
        "artefacts": {f: sha(FROZEN / f) for f in files},
        "code": {rel(p): sha(p) for p in CODE},
        "versions": {"python": platform.python_version(), "numpy": np.__version__, "scikit-learn": sklearn.__version__,
                     "joblib": joblib.__version__},
        "duree_s": round(time.perf_counter() - t0, 1),
    }
    write_json(FROZEN / "manifeste.json", manifest)
    log(f"figé en {manifest['duree_s']} s")
    return manifest


# ------------------------------------------------------------------------------------------------ evaluate
def check_frozen() -> dict:
    man = json.loads((FROZEN / "manifeste.json").read_text(encoding="utf-8"))
    bad = [f for f, h in man["artefacts"].items() if sha(FROZEN / f) != h]
    bad += [p for p, h in man["code"].items() if sha(REPO / p) != h]
    if sha(T1.DS / "entrees.jsonl.gz") != man["dataset"]["entrees_sha256"] or sha(T1.DS / "verite.jsonl.gz") != man["dataset"]["verite_sha256"]:
        bad.append("dataset")
    if bad:
        raise SystemExit(f"artefacts ou code modifiés depuis le gel : {bad}")
    return man


def output_group(ranked: list[str]) -> list[str]:
    if len(ranked) > 1 and any({ranked[0], ranked[1]} == set(g) for g in GROUPS):
        return ranked[:2]
    return ranked[:1]


def loc_ranked(data, truth, ranked) -> dict:
    out = output_group(ranked)
    return {"top1": float(ranked[0] == truth), "top3": float(truth in ranked[:3]),
            "groupe_accepte": float(ranked[0] in T2.groups_of(truth, DI.ACCEPTED_GROUPS)),
            "groupe_indiscernable": float(ranked[0] in T2.groups_of(truth, T2.INDISTINGUISHABLE)),
            "sortie_contient_vraie": float(truth in out), "sortie_taille": float(len(out)),
            "cible_top1": float(data.target[ranked[0]] == data.target[truth])}


def loc_rules(data, truth, C) -> dict:
    """Expected scores of the unordered set of the rules (ties broken at random), as in 6.1 and 6.2."""
    C = set(C)
    if not C:
        return {"top1": 0.0, "top3": 0.0, "groupe_accepte": 0.0, "groupe_indiscernable": 0.0, "sortie_contient_vraie": 0.0,
                "sortie_taille": 0.0, "cible_top1": 0.0}
    tg = {data.target[c] for c in C}
    return {"top1": float(truth in C) / len(C), "top3": float(truth in C) * min(1.0, 3 / len(C)),
            "groupe_accepte": len(C & T2.groups_of(truth, DI.ACCEPTED_GROUPS)) / len(C),
            "groupe_indiscernable": len(C & T2.groups_of(truth, T2.INDISTINGUISHABLE)) / len(C),
            "sortie_contient_vraie": float(truth in C), "sortie_taille": float(len(C)),
            "cible_top1": float(data.target[truth] in tg) / len(tg)}


def predict_part(data, man, det, rf, ctx, topo) -> list[dict]:
    th = man["detection"]["seuil"]
    allw = np.arange(len(data.T))
    X, obs = window_X(data, ctx, allw)
    score = det.predict_proba(X)[:, 1]
    feats = T2.Features62(data, topo, ctx, allw)
    rows = []
    for i in allw:
        t, o = data.T[i], obs[i]
        r = {"essai": t["essai_plan"], "fenetre": t["fenetre_du_pilote"], "etiquette": t["etiquette"], "profil": t["profil"],
             "scenario": t["scenario"], "exclue": bool(data.excluded[i]), "essai_sain": not t["scenario_de_l_essai"],
             "score_rl": round(float(score[i]), 6), "detectee_rl": bool(score[i] >= th), "detectee_regles": DI.detect(o)["anormale"]}
        if data.y[i] == 1:
            s = rf.predict_proba(feats.X(i, FOREST["familles"]))[:, 1]
            ranked = sorted(zip(data.causes, s), key=lambda x: (-x[1], x[0]))
            rc = [c for c in DI.localize(o, data.cat, data.vm, data.F, ctx.base, ctx.hmed)["causes"] if c in data.target]
            r.update(cible=data.target[t["scenario"]], classement=[[c, round(float(v), 4)] for c, v in ranked[:10]],
                     sortie=output_group([c for c, _ in ranked]), causes_regles=rc)
        rows.append(r)
    return rows


def mean(v):
    return round(statistics.mean(v), 4) if v else None


def det_summary(flt, neg, key) -> dict:
    hs = [r for r in neg if r["essai_sain"]]
    fe = [r for r in neg if not r["essai_sain"]]
    return {"rappel": mean([float(r[key]) for r in flt]), "detectees": sum(r[key] for r in flt), "fenetres_en_panne": len(flt),
            "fausses_alertes": sum(r[key] for r in neg), "fenetres_saines_ou_retablies": len(neg),
            "taux_fausses_alertes": mean([float(r[key]) for r in neg]),
            "fausses_alertes_essais_sains": sum(r[key] for r in hs), "fenetres_des_essais_sains": len(hs),
            "taux_fausses_alertes_essais_sains": mean([float(r[key]) for r in hs]),
            "fausses_alertes_avant_ou_apres_panne": sum(r[key] for r in fe), "fenetres_avant_ou_apres_panne": len(fe)}


METRICS = ["top1", "top3", "groupe_accepte", "groupe_indiscernable", "sortie_contient_vraie", "cible_top1"]


def loc_summary(data, flt) -> dict:
    out = {}
    for name, det_key, f in (("pipeline", "detectee_rl", lambda r: loc_ranked(data, r["scenario"], [c for c, _ in r["classement"]])),
                             ("regles", "detectee_regles", lambda r: loc_rules(data, r["scenario"], r["causes_regles"]))):
        m = [(r, f(r)) for r in flt]
        out[name] = {"sachant_la_panne": {k: mean([x[k] for _, x in m]) for k in METRICS},
                     "de_bout_en_bout": {k: mean([x[k] if r[det_key] else 0.0 for r, x in m]) for k in METRICS},
                     "taille_moyenne_de_sortie": mean([x["sortie_taille"] for _, x in m])}
    out["regles"]["sans_cause"] = sum(1 for r in flt if not r["causes_regles"])
    out["pipeline"]["sorties_groupees"] = sum(1 for r in flt if len(r["sortie"]) == 2)
    return out


SUBSETS = {"toutes": lambda t: True, "DSW-1 et R-EDGE": lambda t: t in ("DSW-1", "R-EDGE"),
           "autres cibles": lambda t: t not in ("DSW-1", "R-EDGE")}


def part_summary(data, rows) -> dict:
    flt = [r for r in rows if r["etiquette"] == "panne"]
    neg = [r for r in rows if r["etiquette"] != "panne" and not r["exclue"]]
    s = {"effectifs": {"essais": len({r["essai"] for r in rows}), "essais_sains": len({r["essai"] for r in rows if r["essai_sain"]}),
                       "fenetres": len(rows), "fenetres_en_panne": len(flt), "fenetres_saines_ou_retablies": len(neg),
                       "fenetres_exclues": sum(r["exclue"] for r in rows), "scenarios": len({r["scenario"] for r in flt}),
                       "cibles": sorted({r["cible"] for r in flt})},
         "detection": {"regression_logistique": det_summary(flt, neg, "detectee_rl"), "regles": det_summary(flt, neg, "detectee_regles")},
         "detection_par_niveau": {lv: {"regression_logistique": det_summary([r for r in flt if r["profil"] == lv], [r for r in neg if r["profil"] == lv], "detectee_rl"),
                                       "regles": det_summary([r for r in flt if r["profil"] == lv], [r for r in neg if r["profil"] == lv], "detectee_regles")}
                                  for lv in ("T1", "T2")},
         "localisation": {}}
    for name, cond in SUBSETS.items():
        sub = [r for r in flt if cond(r["cible"])]
        s["localisation"][name] = {"n": len(sub), **(loc_summary(data, sub) if sub else {})}
    s["localisation_par_cible"] = {t: {"n": len(v), **loc_summary(data, v)} for t, v in
                                   sorted(collections.defaultdict(list, {t: [r for r in flt if r["cible"] == t] for t in {r["cible"] for r in flt}}).items())}
    fam = collections.defaultdict(list)
    for r in flt:
        fam[data.family[r["scenario"]]].append(r)
    s["par_famille"] = {f: {"n": len(v), "top1": mean([float(r["classement"][0][0] == r["scenario"]) for r in v]),
                            "top3": mean([float(r["scenario"] in [c for c, _ in r["classement"][:3]]) for r in v]),
                            "top1_regles": mean([loc_rules(data, r["scenario"], r["causes_regles"])["top1"] for r in v]),
                            "rappel_rl": mean([float(r["detectee_rl"]) for r in v]),
                            "rappel_regles": mean([float(r["detectee_regles"]) for r in v])} for f, v in sorted(fam.items())}
    conf = collections.Counter((r["scenario"], r["classement"][0][0]) for r in flt if r["classement"][0][0] != r["scenario"])
    s["erreurs_top1"] = {"n": sum(conf.values()),
                         "dont_paires_indiscernables": sum(n for (a, b), n in conf.items() if b in T2.groups_of(a, T2.INDISTINGUISHABLE)),
                         "dont_meme_cible": sum(n for (a, b), n in conf.items() if data.target[a] == data.target[b]),
                         "principales": [{"vraie": a, "predite": b, "n": n, "indiscernables": b in T2.groups_of(a, T2.INDISTINGUISHABLE),
                                          "meme_cible": data.target[a] == data.target[b]} for (a, b), n in conf.most_common(20)]}
    s["hors_top3"] = collections.Counter(r["scenario"] for r in flt if r["scenario"] not in [c for c, _ in r["classement"][:3]]).most_common()
    s["manquees_rl"] = [(r["essai"], r["profil"], r["scenario"]) for r in flt if not r["detectee_rl"]]
    s["manquees_regles"] = [(r["essai"], r["profil"], r["scenario"]) for r in flt if not r["detectee_regles"]]
    s["fausses_alertes_rl"] = [(r["essai"], r["fenetre"], r["etiquette"]) for r in neg if r["detectee_rl"]]
    s["fausses_alertes_regles"] = [(r["essai"], r["fenetre"], r["etiquette"]) for r in neg if r["detectee_regles"]]
    s["fenetres_exclues"] = [(r["essai"], r["fenetre"]) for r in rows if r["exclue"]]
    return s


def evaluate(log) -> dict:
    t0 = time.perf_counter()
    man = check_frozen()
    det = joblib.load(FROZEN / "detection.joblib")
    rf = joblib.load(FROZEN / "localisation.joblib")
    out = {"modele_fige": "data/results/enterprise_6_3/fige/manifeste.json", "seuil": man["detection"]["seuil"], "C": man["detection"]["C"]}
    preds = []
    for name, partie in PARTS.items():
        t1 = time.perf_counter()
        data = Part(partie)
        ref = json.loads((FROZEN / "reference_saine.json").read_text(encoding="utf-8"))
        ctx = reference_from_json(data, ref)
        topo = T2.Topo(data)
        rows = predict_part(data, man, det, rf, ctx, topo)
        out[name] = part_summary(data, rows)
        out[name]["duree_s"] = round(time.perf_counter() - t1, 1)
        preds += [{"test": name, **r} for r in rows]
        log(f"test {name} : {len(rows)} fenêtres en {out[name]['duree_s']} s")
    out["duree_evaluation_s"] = round(time.perf_counter() - t0, 1)
    out["duree_gel_s"] = man["duree_s"]
    write_json(OUT / "resultats.json", out)
    (OUT / "predictions.jsonl.gz").write_bytes(gzip.compress("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in preds).encode("utf-8"), mtime=0))
    return out


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv

    def log(m):
        print(m, flush=True)
    if argv[:1] == ["freeze"]:
        freeze(log)
    elif argv[:1] == ["evaluate"]:
        out = evaluate(log)
        for name in PARTS:
            log(json.dumps({name: {"detection": out[name]["detection"], "localisation": out[name]["localisation"]["toutes"]}}, ensure_ascii=False))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
