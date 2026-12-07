#!/usr/bin/env python3
"""SmartMall Enterprise, phase 6.1: first learned models on the training part of the 5.2 dataset.

    python scripts/train_6_1.py            # writes data/results/enterprise_6_1/

Only the training part (entrainement) of data/datasets/enterprise_5_2 is read; test A and test B stay untouched
until phase 6.3. Two validations, both nested (models, thresholds and hyperparameters are chosen in inner folds
of the outer training folds only):

  CV-E  essais split in 5 folds; the three windows of an essai always go together;
  CV-C  whole targets held out (5 folds of targets): no essai of a validation target is ever trained on,
        to simulate test B. Healthy essais are spread over the folds.

Models
  detection     logistic regression on the features of a window -> P(fault); threshold chosen in inner folds
                (highest recall with at most MAX_FA false alarms on healthy and restored windows)
  localisation  one Random Forest on (window, candidate cause) pairs. The features of a pair compare the
                observation with what the topology predicts for that cause (scripts/enterprise_diagnostic_inputs
                predict/consistent) and with the measures of the target's own interfaces; family and role are
                features, never the target's name, so a target never seen in fault still gets a score. The score of
                an equipment or a link is the best score of its causes.
  reference     the rule system of 4.4 (detect + localize) on the same folds, with the same healthy reference.

The six restored windows where the fault persists (retablissement_effectif false) are never used as healthy
examples nor counted as false alarms.
"""
from __future__ import annotations

import collections
import gzip
import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DS = REPO / "data" / "datasets" / "enterprise_5_2"
OUT = REPO / "data" / "results" / "enterprise_6_1"
PLAN = REPO / "docs" / "enterprise_study" / "phase5_plan" / "plan.json"

import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("inputs_for_6_1", HERE / "enterprise_diagnostic_inputs.py")
DI = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(DI)

SEED = 0
K_OUTER, K_INNER = 5, 3
MAX_FA = 0.01
C_GRID = [0.01, 0.1, 1.0, 10.0]
RF_GRID = [{"max_depth": None, "min_samples_leaf": 1}, {"max_depth": None, "min_samples_leaf": 3},
           {"max_depth": 12, "min_samples_leaf": 1}, {"max_depth": 12, "min_samples_leaf": 3}]
N_TREES = 200
FLOWS = ["PAIEMENT:POS-A", "VIDEO:CAM-ENTREE", "CONSULTATION:PC-SEC", "PARKING:commande", "PARKING:rapports",
         "WIFI_VISITEURS:AP-GUEST-A:dhcp", "WIFI_VISITEURS:AP-GUEST-A:web", "WIFI_PERSONNEL:dhcp-dns",
         "WIFI_PERSONNEL:intranet", "WIFI_PERSONNEL:web"]
REASONS = ["disponibilité", "équipements sans réponse", "lien qui devrait être muet", "lien muet inexpliqué",
           "lien muet en amont de la panne", "entrées sans sortie", "NAT", "le trafic arrive", "pas de refus immédiat",
           "refus immédiat inexpliqué", "DHCP", "relais", "délai médian"]


def gz_jsonl(p: Path) -> list:
    return [json.loads(l) for l in gzip.decompress(p.read_bytes()).decode("utf-8").splitlines() if l.strip()]


# ------------------------------------------------------------------------------------------------ data
class Data:
    def __init__(self):
        E, T = gz_jsonl(DS / "entrees.jsonl.gz"), gz_jsonl(DS / "verite.jsonl.gz")
        keep = [i for i, t in enumerate(T) if t["partie"] == "entrainement"]
        self.E, self.T = [E[i] for i in keep], [T[i] for i in keep]
        self.cat = DI.FP.catalog()
        self.vm = DI.VM()
        self.F = DI.flows(self.vm, self.cat)
        plan = json.loads(PLAN.read_text(encoding="utf-8"))
        self.causes = sorted({e["scenario"] for e in plan["essais"] if e["scenario"]})
        self.groups_plan = plan["groupes_ambigus_attendus"]
        by = {s["id"]: s for s in self.cat["scenarios"]}
        self.scen = {c: by[c] for c in self.causes}
        self.target = {c: by[c]["verite_terrain"]["cible"] for c in self.causes}
        self.family = {c: by[c]["verite_terrain"]["famille"] for c in self.causes}
        self.role = {c: by[c]["role"] for c in self.causes}
        self.families = sorted(set(self.family.values()))
        self.roles = sorted(set(self.role.values()))
        self.essais = sorted({t["essai_plan"] for t in self.T})
        self.essai_scenario = {t["essai_plan"]: t["scenario_de_l_essai"] for t in self.T}
        # windows: label 1 = fault, 0 = healthy or restored; excluded = restored window where the fault persists
        self.y = np.array([1 if t["etiquette"] == "panne" else 0 for t in self.T])
        self.excluded = np.array([t.get("retablissement_effectif") is False for t in self.T])
        self.essai_of = np.array([t["essai_plan"] for t in self.T])
        self.level = np.array([t["profil"] for t in self.T])


def target_ifaces(vm, target: str, obj: str | None) -> list[str]:
    if obj and obj.startswith("SVI "):
        return [i for i in vm.cable_if.get(obj, []) if i in vm.measured]
    if target in vm.cable_if:
        return [i for i in vm.cable_if[target] if i in vm.measured]
    if target in vm.network:
        return sorted(i for i in vm.measured if vm.owner.get(i) == target)
    acc = f"ACC-{target}"
    return [i for i in vm.cable_if.get(acc, []) if i in vm.measured]


class Context:
    """Healthy reference of one training set: active cables, video median, interface medians."""

    def __init__(self, data: Data, train_windows: np.ndarray):
        healthy = [data.E[i] for i in train_windows if data.T[i]["etiquette"] == "sain"]
        self.base = DI.baseline(healthy)
        med = [r["mesures"]["U-VID"]["accuse_median_s"] for r in healthy if r["mesures"]["U-VID"]]
        self.hmed = statistics.median([x for x in med if x is not None]) if med else None
        acc = collections.defaultdict(list)
        tot = []
        for r in healthy:
            s = 0
            for i, x in r["mesures"]["CNT-IF"].items():
                if x is not None:
                    acc[i].append(x["rx_packets"] + x["tx_packets"])
                    s += x["rx_packets"] + x["tx_packets"]
            tot.append(s)
        self.if_med = {i: statistics.median(v) for i, v in acc.items()}
        self.tot_med = statistics.median(tot) if tot else 1.0
        self.pred = {c: DI.predict(data.scen[c], data.vm, data.F, self.base) for c in data.causes}


# ------------------------------------------------------------------------------------------------ features
def window_features(rec: dict, o: dict, ctx: Context) -> list[float]:
    M, A = rec["mesures"], rec["disponible"]
    f = [float(A[k]) for k in sorted(k for k in A if not k.startswith("EQ:"))]
    for fl in FLOWS:
        st = o["flux"].get(fl)
        f += [float(st == "ko"), float(st == "degrade"), float(st is None)]

    def num(src, key, default=0.0):
        x = M.get(src)
        v = None if x is None else x.get(key)
        return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else (float(v) if isinstance(v, bool) else default)
    for src, keys in (("U-PAY", ["tentatives", "reussies", "echec_delai_s"]), ("U-CONS", ["tentatives", "reussies", "echec_delai_s", "age_s"]),
                      ("U-PARK-CMD", ["tentatives", "reussies", "echec_delai_s"]), ("U-PARK-RAP", ["rapports_recus", "plus_long_silence_s"]),
                      ("U-VID", ["images_produites", "images_accusees", "echecs_envoi", "accuse_median_s", "accuse_max_s",
                                 "accuses_au_dela_0_15_s", "accuses_au_dela_0_5_s"]),
                      ("S-NVR", ["images_enregistrees"]), ("S-IOTGW", ["commandes_recues", "badge_local_accepte"]),
                      ("U-WIFI-V", ["bail", "bail_s", "dns", "web", "intranet_refuse"]),
                      ("U-WIFI-P", ["adresse", "renouvellement", "dns_interne", "dns_externe", "intranet", "web"]),
                      ("S-DHCP", ["dhcp_requetes", "dhcp_reponses", "dns_requetes", "dns_reponses"]),
                      ("S-RELAIS", ["relayees_vlan_50", "relayees_vlan_55"]), ("S-INTRANET", ["requetes"])):
        f += [num(src, k) for k in keys]
    for src in ("U-PAY", "U-CONS", "U-PARK-CMD"):
        x = M.get(src) or {}
        f += [float(x.get("echec_forme") == "refus_immediat"), float(x.get("echec_forme") not in (None, "refus_immediat"))]
    tot = sum(x["rx_packets"] + x["tx_packets"] for x in M["CNT-IF"].values() if x is not None)
    act = tot / max(ctx.tot_med, 1.0)
    f.append(act)
    for i in sorted(M["CNT-IF"]):
        x = M["CNT-IF"][i]
        if x is None:
            f += [0.0, 0.0, 0.0, 1.0]
        else:
            m = ctx.if_med.get(i, 0.0)
            f += [np.log1p(x["rx_packets"]), np.log1p(x["tx_packets"]), (x["rx_packets"] + x["tx_packets"]) / (m * act + 1.0), 0.0]
    for k in DI.NAT_CLASSES:
        x = M["CNT-NAT"][k]
        f += [np.log1p(x["paquets"]) if x["disponible"] else 0.0, float(not x["disponible"])]
    for k in DI.ACL_RULES:
        x = M["CNT-ACL"][k]
        f += [np.log1p(x["paquets"]) if x["disponible"] else 0.0, float(not x["disponible"])]
    f += [len(o["equipements_muets"]), len(o["liens_muets"]), len(o["entrees_sans_sortie"]), len(o["nat_nul"]),
          float(bool(o["dhcp_sans_reponse"])), float(o["relais_actif"] is False), len(o["indisponibles"])]
    return f


def cause_features(data: Data, rec: dict, o: dict, c: str, ctx: Context) -> list[float]:
    p = ctx.pred[c]
    fam = data.family[c]
    deg_fam = fam in ("DELAI", "PERTE", "DEBIT")
    f = []
    hk = hm = nk = hn = nn = 0
    for fl, st in o["flux"].items():
        if fl == "PARKING:PC-SEC":
            continue
        hit = fl in p["touches"]
        bad = st in ("ko", "degrade")
        hk += hit and bad
        hm += hit and st == "ok"
        nk += (not hit) and bad
        hn += hit and st is None
        nn += (not hit) and st is None
    f += [hk, hm, nk, hn, nn, hk / max(1, hk + hm), nk / max(1, nk + hk)]
    ou, pu = set(o["indisponibles"]), set(p["indisponibles"])
    f += [len(ou & pu), len(pu - ou), len(ou - pu), float(ou == pu)]
    t = data.target[c]
    em, pe = set(o["equipements_muets"]), set(p["equipements_muets"])
    f += [float(t in em), len(em - pe), len(pe - em)]
    m = set(o["liens_muets"])
    must, may, act = p["liens_doivent_etre_muets"], p["liens_peuvent_etre_muets"], p["liens_actifs"]
    f += [len(must & m), len(must - m), len(m - may), len(m & act), len(m)]
    bh = set(o["entrees_sans_sortie"])
    f += [float(t in bh), len(bh - set(p["entrees_sans_sortie"]) - p["entrees_sans_sortie_possibles"])]
    reasons = DI.consistent(o, p, ctx.hmed)
    f += [sum(r.startswith("flux") for r in reasons), len(reasons)]
    f += [float(any(r.startswith(k) for r in reasons)) for k in REASONS]
    deg_win = any(v == "degrade" for v in o["flux"].values()) and not any(v == "ko" for v in o["flux"].values())
    f += [float(deg_win), float(deg_win == deg_fam)]
    # the target's own interfaces against the healthy reference (scaled by the window's activity)
    tot = sum(x["rx_packets"] + x["tx_packets"] for x in rec["mesures"]["CNT-IF"].values() if x is not None)
    act = tot / max(ctx.tot_med, 1.0)
    obj = data.scen[c]["verite_terrain"]["objet"]
    ratios, silent = [], 0
    for i in target_ifaces(data.vm, t, obj):
        x = rec["mesures"]["CNT-IF"].get(i)
        if x is None:
            silent += 1
            continue
        ratios.append((x["rx_packets"] + x["tx_packets"]) / (ctx.if_med.get(i, 0.0) * act + 1.0))
        if x["rx_packets"] + x["tx_packets"] == 0:
            silent += 1
    f += [min(ratios) if ratios else -1.0, statistics.mean(ratios) if ratios else -1.0, silent, len(ratios)]
    nat = p["nat_nul_svi_active"]
    f += [float(bool(nat) and nat in o["nat_nul"]), float(p["refus_immediat"]),
          float("refus_immediat" in o["formes"].values()), float(p["dhcp_sans_reponse"]), float(p["relais_muet"])]
    f += [float(fam == x) for x in data.families] + [float(data.role[c] == x) for x in data.roles]
    return f


class Features:
    """Window features and (window, cause) features for one healthy reference."""

    def __init__(self, data: Data, ctx: Context, windows: np.ndarray):
        self.obs = {i: DI.observe(data.E[i], ctx.base, data.vm) for i in windows}
        self.W = {i: window_features(data.E[i], self.obs[i], ctx) for i in windows}
        self.C = {}
        for i in windows:
            if data.y[i] == 1:
                self.C[i] = np.array([cause_features(data, data.E[i], self.obs[i], c, ctx) for c in data.causes])


# ------------------------------------------------------------------------------------------------ folds
def folds_by_essai(data: Data, essais: list[str], k: int, seed: int) -> list[list[str]]:
    rng = np.random.RandomState(seed)
    by_s = collections.defaultdict(list)
    for e in essais:
        by_s[data.essai_scenario[e] or "SAIN"].append(e)
    out = [[] for _ in range(k)]
    j = 0
    for s in sorted(by_s):                                  # spread the repetitions of a scenario over the folds
        es = list(by_s[s])
        rng.shuffle(es)
        for e in es:
            out[j % k].append(e)
            j += 1
    return out


def folds_by_target(data: Data, essais: list[str], k: int, seed: int) -> list[list[str]]:
    rng = np.random.RandomState(seed)
    tg = sorted({data.target[data.essai_scenario[e]] for e in essais if data.essai_scenario[e]})
    rng.shuffle(tg)
    tfold = {t: j % k for j, t in enumerate(tg)}
    out = [[] for _ in range(k)]
    healthy = [e for e in essais if not data.essai_scenario[e]]
    rng.shuffle(healthy)
    for j, e in enumerate(healthy):
        out[j % k].append(e)
    for e in essais:
        if data.essai_scenario[e]:
            out[tfold[data.target[data.essai_scenario[e]]]].append(e)
    return out


def windows_of(data: Data, essais) -> np.ndarray:
    s = set(essais)
    return np.array([i for i, e in enumerate(data.essai_of) if e in s])


# ------------------------------------------------------------------------------------------------ models
def fit_detector(data: Data, feats: Features, train_w: np.ndarray, C: float):
    w = [i for i in train_w if not data.excluded[i]]
    X = np.array([feats.W[i] for i in w])
    m = make_pipeline(StandardScaler(), LogisticRegression(C=C, class_weight="balanced", max_iter=5000))
    m.fit(X, data.y[w])
    return m


def detector_scores(m, feats: Features, wins: np.ndarray) -> np.ndarray:
    return m.predict_proba(np.array([feats.W[i] for i in wins]))[:, 1]


def pick_threshold(scores: np.ndarray, y: np.ndarray) -> float:
    """Highest recall with at most MAX_FA false alarms; among equal recalls, the highest threshold."""
    best = (-1.0, 0.0, 1.0)
    for th in sorted(set(np.round(scores, 6))) + [1.0 + 1e-9]:
        pred = scores >= th
        fa = pred[y == 0].mean() if (y == 0).any() else 0.0
        rec = pred[y == 1].mean() if (y == 1).any() else 0.0
        if fa <= MAX_FA and (rec, th) > (best[0], best[1]):
            best = (rec, th, fa)
    return best[1]


def fit_forest(data: Data, feats: Features, train_w: np.ndarray, cfg: dict) -> RandomForestClassifier:
    rows, lab = [], []
    for i in train_w:
        if data.y[i] != 1:
            continue
        truth = data.T[i]["scenario"]
        rows.append(feats.C[i])
        lab += [float(c == truth) for c in data.causes]
    m = RandomForestClassifier(n_estimators=N_TREES, class_weight="balanced_subsample", n_jobs=-1, random_state=SEED, **cfg)
    m.fit(np.vstack(rows), np.array(lab))
    return m


def rank_causes(data: Data, m, feats: Features, i: int) -> list[tuple[str, float]]:
    s = m.predict_proba(feats.C[i])[:, 1]
    return sorted(zip(data.causes, s), key=lambda x: (-x[1], x[0]))


def loc_metrics(data: Data, i: int, ranked: list[str]) -> dict:
    truth = data.T[i]["scenario"]
    grp = next((g for g in DI.ACCEPTED_GROUPS if truth in g), {truth})
    amb = set(data.groups_plan.get(truth, [truth])) | {truth}
    tt = data.target[truth]
    tr = []
    for c in ranked:
        if data.target[c] not in tr:
            tr.append(data.target[c])
    return {"top1": float(ranked[0] == truth), "top3": float(truth in ranked[:3]), "groupe": float(ranked[0] in grp),
            "groupe_plan": float(ranked[0] in amb), "cible_top1": float(tr[0] == tt), "cible_top3": float(tt in tr[:3])}


def rules_metrics(data: Data, i: int, causes: list[str]) -> dict:
    """Expected scores of an unordered set of causes, ties broken at random."""
    truth = data.T[i]["scenario"]
    C = set(causes)
    if truth not in C:
        return {"top1": 0.0, "top3": 0.0, "groupe": len(C & next((g for g in DI.ACCEPTED_GROUPS if truth in g), set())) / len(C) if C else 0.0,
                "groupe_plan": len(C & (set(data.groups_plan.get(truth, [])) | {truth})) / len(C) if C else 0.0,
                "cible_top1": 0.0 if not C else float(data.target[truth] in {data.target[c] for c in C}) / len({data.target[c] for c in C}),
                "cible_top3": 0.0 if not C else float(data.target[truth] in {data.target[c] for c in C}) * min(1.0, 3 / len({data.target[c] for c in C})),
                "vide": float(not C)}
    grp = next((g for g in DI.ACCEPTED_GROUPS if truth in g), {truth})
    amb = set(data.groups_plan.get(truth, [truth])) | {truth}
    tg = {data.target[c] for c in C}
    return {"top1": 1 / len(C), "top3": min(1.0, 3 / len(C)), "groupe": len(C & grp) / len(C), "groupe_plan": len(C & amb) / len(C),
            "cible_top1": 1 / len(tg), "cible_top3": min(1.0, 3 / len(tg)), "vide": 0.0}


# ------------------------------------------------------------------------------------------------ one validation
def run_cv(data: Data, kind: str, log) -> dict:
    split = folds_by_essai if kind == "CV-E" else folds_by_target
    outer = split(data, data.essais, K_OUTER, SEED)
    res = {"plis": [], "fenetres": []}
    for k, val_essais in enumerate(outer):
        t0 = time.perf_counter()
        tr_essais = [e for j, f in enumerate(outer) if j != k for e in f]
        tr_w, va_w = windows_of(data, tr_essais), windows_of(data, val_essais)
        ctx = Context(data, tr_w)
        feats = Features(data, ctx, np.concatenate([tr_w, va_w]))
        # ---- inner folds (same kind of split) for C, threshold and forest settings
        inner = split(data, tr_essais, K_INNER, SEED + 1 + k)
        det_oof = {C: ([], []) for C in C_GRID}
        rf_score = {j: [] for j in range(len(RF_GRID))}
        for q, iv in enumerate(inner):
            it = [e for j, f in enumerate(inner) if j != q for e in f]
            it_w, iv_w = windows_of(data, it), windows_of(data, iv)
            ivk = np.array([i for i in iv_w if not data.excluded[i]])
            for C in C_GRID:
                m = fit_detector(data, feats, it_w, C)
                det_oof[C][0].extend(detector_scores(m, feats, ivk))
                det_oof[C][1].extend(data.y[ivk])
            for j, cfg in enumerate(RF_GRID):
                f = fit_forest(data, feats, it_w, cfg)
                rf_score[j] += [loc_metrics(data, i, [c for c, _ in rank_causes(data, f, feats, i)])["top1"]
                                for i in iv_w if data.y[i] == 1]
        best_C, best_th, best_rec = None, None, -1.0
        for C, (s, y) in det_oof.items():
            s, y = np.array(s), np.array(y)
            th = pick_threshold(s, y)
            rec = (s[y == 1] >= th).mean()
            if rec > best_rec:
                best_C, best_th, best_rec = C, th, rec
        best_rf = max(range(len(RF_GRID)), key=lambda j: (statistics.mean(rf_score[j]), -j))
        # ---- refit on the whole outer training set, evaluate on the outer validation fold
        det = fit_detector(data, feats, tr_w, best_C)
        rf = fit_forest(data, feats, tr_w, RF_GRID[best_rf])
        sc = detector_scores(det, feats, va_w)
        for i, s in zip(va_w, sc):
            t = data.T[i]
            o = feats.obs[i]
            row = {"pli": k, "essai": t["essai_plan"], "fenetre": t["fenetre_du_pilote"], "etiquette": t["etiquette"],
                   "profil": t["profil"], "scenario": t["scenario"], "exclue": bool(data.excluded[i]),
                   "score_rl": round(float(s), 6), "detectee_rl": bool(s >= best_th),
                   "detectee_regles": DI.detect(o)["anormale"]}
            if data.y[i] == 1:
                ranked = rank_causes(data, rf, feats, i)
                rc = DI.localize(o, data.cat, data.vm, data.F, ctx.base, ctx.hmed)["causes"]
                rc = [c for c in rc if c in data.target]
                row.update(classement_rf=[[c, round(float(v), 4)] for c, v in ranked[:5]],
                           metriques_rf=loc_metrics(data, i, [c for c, _ in ranked]),
                           causes_regles=rc, metriques_regles=rules_metrics(data, i, rc))
            res["fenetres"].append(row)
        res["plis"].append({"pli": k, "essais_validation": len(val_essais), "C": best_C, "seuil": round(float(best_th), 6),
                            "rappel_interne": round(float(best_rec), 4), "foret": RF_GRID[best_rf],
                            "cibles_validation": sorted({data.target[data.essai_scenario[e]] for e in val_essais if data.essai_scenario[e]}),
                            "duree_s": round(time.perf_counter() - t0, 1)})
        log(f"{kind} pli {k}: C={best_C} seuil={best_th:.4f} forêt={RF_GRID[best_rf]} {time.perf_counter() - t0:.0f} s")
    return res


# ------------------------------------------------------------------------------------------------ summary
def summarize(res: dict, data: Data) -> dict:
    rows = res["fenetres"]
    flt = [r for r in rows if r["etiquette"] == "panne"]
    neg = [r for r in rows if r["etiquette"] != "panne" and not r["exclue"]]

    def det(key, sub_f=flt, sub_n=neg):
        return {"rappel": round(sum(r[key] for r in sub_f) / len(sub_f), 4), "detectees": sum(r[key] for r in sub_f),
                "fenetres_en_panne": len(sub_f), "fausses_alertes": sum(r[key] for r in sub_n),
                "taux_fausses_alertes": round(sum(r[key] for r in sub_n) / len(sub_n), 4), "fenetres_saines_ou_retablies": len(sub_n)}

    def loc(key):
        out = {m: round(statistics.mean(r[key][m] for r in flt), 4) for m in ("top1", "top3", "groupe", "groupe_plan", "cible_top1", "cible_top3")}
        return out
    s = {"detection": {"regression_logistique": det("detectee_rl"), "regles": det("detectee_regles")},
         "detection_par_niveau": {lv: {"regression_logistique": det("detectee_rl", [r for r in flt if r["profil"] == lv], [r for r in neg if r["profil"] == lv]),
                                       "regles": det("detectee_regles", [r for r in flt if r["profil"] == lv], [r for r in neg if r["profil"] == lv])}
                                  for lv in ("T1", "T2")},
         "localisation": {"foret": loc("metriques_rf"), "regles": loc("metriques_regles")},
         "regles_sans_cause": sum(1 for r in flt if not r["causes_regles"]),
         "effectifs": {"essais": len({r["essai"] for r in rows}), "fenetres": len(rows), "fenetres_en_panne": len(flt),
                       "fenetres_saines_ou_retablies": len(neg), "fenetres_exclues": sum(r["exclue"] for r in rows)}}
    fam = collections.defaultdict(list)
    for r in flt:
        fam[data.family[r["scenario"]]].append(r)
    s["par_famille"] = {f: {"n": len(v), "top1_foret": round(statistics.mean(x["metriques_rf"]["top1"] for x in v), 3),
                            "top3_foret": round(statistics.mean(x["metriques_rf"]["top3"] for x in v), 3),
                            "top1_regles": round(statistics.mean(x["metriques_regles"]["top1"] for x in v), 3),
                            "rappel_rl": round(statistics.mean(x["detectee_rl"] for x in v), 3),
                            "rappel_regles": round(statistics.mean(x["detectee_regles"] for x in v), 3)} for f, v in sorted(fam.items())}
    conf = collections.Counter((r["scenario"], r["classement_rf"][0][0]) for r in flt if r["classement_rf"][0][0] != r["scenario"])
    s["confusions_foret"] = [{"vraie": a, "predite": b, "n": n} for (a, b), n in conf.most_common(15)]
    fconf = collections.Counter((data.family[r["scenario"]], data.family[r["classement_rf"][0][0]]) for r in flt
                                if r["classement_rf"][0][0] != r["scenario"])
    s["confusions_familles_foret"] = [{"vraie": a, "predite": b, "n": n} for (a, b), n in fconf.most_common(10)]
    tconf = collections.Counter((data.target[r["scenario"]], data.target[r["classement_rf"][0][0]]) for r in flt
                                if data.target[r["classement_rf"][0][0]] != data.target[r["scenario"]])
    s["confusions_cibles_foret"] = [{"vraie": a, "predite": b, "n": n} for (a, b), n in tconf.most_common(10)]
    s["manquees_rl"] = collections.Counter(r["scenario"] for r in flt if not r["detectee_rl"]).most_common(10)
    s["fausses_alertes_rl"] = [(r["essai"], r["fenetre"], r["etiquette"]) for r in neg if r["detectee_rl"]]
    s["fausses_alertes_regles"] = [(r["essai"], r["fenetre"], r["etiquette"]) for r in neg if r["detectee_regles"]]
    return s


def pair_groups(data: Data) -> list[set]:
    """Causes that look alike from the measures (proposal for 6.2, not the protocol of 4.4): an access link cut
    and its host switched off; a switch black hole and the cut of its uplink."""
    G = []
    for c in data.causes:
        if c.startswith("F-OFF-") and f"F-CUT-ACC-{c[6:]}" in data.target:
            G.append({c, f"F-CUT-ACC-{c[6:]}"})
        if c.startswith("F-BH-SW-") and f"F-CUT-UP1-{c[5:]}" in data.target:
            G.append({c, f"F-CUT-UP1-{c[5:]}"})
    return G


def analyse(data: Data, preds: dict) -> dict:
    """Complementary reading of the out-of-fold predictions: targets that hold whole families (DSW-1, R-EDGE)
    apart, and the score with the pairs of pair_groups() accepted."""
    G = pair_groups(data)

    def grp(truth):
        return next((g for g in G if truth in g), {truth})
    out = {"groupes_par_paires": sorted(sorted(g) for g in G)}
    for kind, rows in preds.items():
        F = [r for r in rows if r["etiquette"] == "panne"]
        part = {}
        for name, sub in (("toutes", F), ("hors DSW-1 et R-EDGE", [r for r in F if data.target[r["scenario"]] not in ("DSW-1", "R-EDGE")]),
                          ("DSW-1 et R-EDGE", [r for r in F if data.target[r["scenario"]] in ("DSW-1", "R-EDGE")])):
            C = lambda r: set(r["causes_regles"])
            part[name] = {"n": len(sub),
                          "foret": {"top1": round(statistics.mean(r["metriques_rf"]["top1"] for r in sub), 4),
                                    "top3": round(statistics.mean(r["metriques_rf"]["top3"] for r in sub), 4),
                                    "groupe_par_paires": round(statistics.mean(float(r["classement_rf"][0][0] in grp(r["scenario"])) for r in sub), 4)},
                          "regles": {"top1": round(statistics.mean(r["metriques_regles"]["top1"] for r in sub), 4),
                                     "top3": round(statistics.mean(r["metriques_regles"]["top3"] for r in sub), 4),
                                     "groupe_par_paires": round(statistics.mean(len(C(r) & grp(r["scenario"])) / len(C(r)) if C(r) else 0.0
                                                                                for r in sub), 4)}}
        out[kind] = part
    return out


def main(argv=None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if argv[:1] == ["analyse"]:                       # recompute the analysis from the saved predictions only
        data = Data()
        rows = [json.loads(l) for l in gzip.decompress((OUT / "predictions.jsonl.gz").read_bytes()).decode("utf-8").splitlines()]
        preds = {k: [r for r in rows if r["validation"] == k] for k in ("CV-E", "CV-C")}
        res = json.loads((OUT / "resultats.json").read_text(encoding="utf-8"))
        res["analyse"] = analyse(data, preds)
        (OUT / "resultats.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(json.dumps(res["analyse"], indent=1, ensure_ascii=False))
        return 0
    t0 = time.perf_counter()
    lines = []

    def log(m):
        print(m, flush=True)
        lines.append(m)
    data = Data()
    log(f"entraînement : {len(data.essais)} essais, {len(data.T)} fenêtres, {int(data.excluded.sum())} exclues, "
        f"{len(data.causes)} causes candidates")
    out = {"parametres": {"graine": SEED, "plis_externes": K_OUTER, "plis_internes": K_INNER, "fausses_alertes_max": MAX_FA,
                          "grille_C": C_GRID, "grille_foret": RF_GRID, "arbres": N_TREES},
           "dataset": "data/datasets/enterprise_5_2 (b561122), partie entrainement seulement"}
    preds = {}
    for kind in ("CV-E", "CV-C"):
        t1 = time.perf_counter()
        res = run_cv(data, kind, log)
        out[kind] = {"synthese": summarize(res, data), "plis": res["plis"], "duree_s": round(time.perf_counter() - t1, 1)}
        preds[kind] = res["fenetres"]
    out["analyse"] = analyse(data, preds)
    out["duree_totale_s"] = round(time.perf_counter() - t0, 1)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "resultats.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    (OUT / "predictions.jsonl.gz").write_bytes(gzip.compress("".join(
        json.dumps({"validation": k, **r}, ensure_ascii=False) + "\n" for k, v in preds.items() for r in v).encode("utf-8"), mtime=0))
    log(f"durée totale {out['duree_totale_s']} s")
    for kind in ("CV-E", "CV-C"):
        s = out[kind]["synthese"]
        log(json.dumps({kind: {"detection": s["detection"], "localisation": s["localisation"]}}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
