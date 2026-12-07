#!/usr/bin/env python3
"""SmartMall Enterprise, phase 6.2: improved localisation forest, compared with the rules and the 6.1 forest.

    python scripts/train_6_2.py             # writes data/results/enterprise_6_2/
    python scripts/train_6_2.py analyse     # recomputes the summary from the saved predictions

Same data, same folds and same nesting as phase 6.1 (scripts/train_6_1.py): training part of the 5.2 dataset only,
test A and test B untouched; CV-E (essais grouped) and CV-C (whole targets held out), 5 outer folds, 3 inner folds of
the same kind; the six restored windows where the fault persists stay out of the healthy examples. Detection is not
retrained: the 6.1 logistic regression is kept.

What changes is the description of a (window, candidate cause) pair. The 6.1 features are kept; added are signals
that the measures already contain and that the 6.1 confusions showed to be missing, all computed from the topology
and the target's own measures, never from the target's name, so a target never seen in fault still gets a score:

  vivacité        a cause that switches a component off (cut link, switched-off equipment or host, SVI down) predicts
                  that the interfaces of that component carry no packet at all; one packet in either direction on
                  any of them contradicts it (an uplink cut against a switch black hole, an SVI down against a VLAN
                  removed from the trunk, an equipment switched off against a VLAN or uplink fault);
  équipement      for a cause on a whole equipment (switched off, black hole): its packets received and sent, and
                  the share of its links that carry traffic (a black hole receives, sends nothing and keeps its links
                  alive); not for a cause on one part of it (an SVI, an ACL, a route, the relay, a NAT rule);
  SVI du VLAN     for a VLAN or SVI cause: the packets of the VLAN's gateway interface;
  service         for a service, or a host that runs one: its own activity counter against the healthy median
                  (requests received by the DHCP or DNS server, relayed DHCP requests, recorded images, commands
                  received by the IoT gateway and its local badge check, intranet requests, produced images): the
                  lowest and the highest ratio, since one live counter is enough to contradict a stopped service;
  accords         relay and DHCP server predicted silent against observed silent;
  mécanisme       one of four kinds shared across families (switches something off, filters or drops while links
                  stay up, stops a service, degrades), so that a family never seen in training is not a blank.

The family and role one-hot features of 6.1 can be dropped: whether they are kept is chosen in the inner folds,
together with the forest settings.
"""
from __future__ import annotations

import collections
import gzip
import importlib.util
import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
OUT = REPO / "data" / "results" / "enterprise_6_2"
OUT61 = REPO / "data" / "results" / "enterprise_6_1"

_spec = importlib.util.spec_from_file_location("train_6_1_for_6_2", HERE / "train_6_1.py")
T1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(T1)
DI = T1.DI

SEED = T1.SEED
K_OUTER, K_INNER = T1.K_OUTER, T1.K_INNER
N_TREES = T1.N_TREES
GRID = [dict(cfg, familles=fr) for fr in (True, False) for cfg in T1.RF_GRID]
MECHANISM = {"COUPURE": "arret", "EXTINCTION": "arret", "SVI": "arret", "TROU_NOIR": "filtre", "VLAN_TRUNK": "filtre",
             "ACL": "filtre", "ROUTE": "filtre", "NAT": "filtre", "SERVICE": "service", "PERTE": "degradation",
             "DELAI": "degradation", "DEBIT": "degradation"}
MECHANISMS = ["arret", "filtre", "service", "degradation"]
# the activity counter of each service in the inputs (inventory knowledge, like the topology)
SERVICE_MEASURES = {("CAM-ENTREE", "flux vidéo"): [("U-VID", "images_produites")],
                    ("DSW-1", "relais DHCP"): [("S-RELAIS", "relayees_vlan_50"), ("S-RELAIS", "relayees_vlan_55")],
                    ("IOT-GW", "application du contrôleur"): [("S-IOTGW", "commandes_recues"), ("S-IOTGW", "badge_local_accepte")],
                    ("NVR", "service d'enregistrement"): [("S-NVR", "images_enregistrees")],
                    ("SRV-APP", "Web"): [("S-INTRANET", "requetes")],
                    ("SRV-INFRA", "DHCP"): [("S-DHCP", "dhcp_requetes")],
                    ("SRV-INFRA", "DNS"): [("S-DHCP", "dns_requetes")]}
HOST_SERVICES = collections.defaultdict(list)
for (_h, _o), _m in SERVICE_MEASURES.items():
    HOST_SERVICES[_h] += _m
# causes that the measures of this campaign cannot tell apart (established in the 6.2 report, section 3)
INDISTINGUISHABLE = [
    {"F-CUT-ACC-POS-A", "F-OFF-POS-A"}, {"F-CUT-ACC-PC-SEC", "F-OFF-PC-SEC"}, {"F-CUT-ACC-CAM-ENTREE", "F-OFF-CAM-ENTREE"},
    {"F-CUT-ACC-NVR", "F-OFF-NVR"}, {"F-CUT-ACC-SRV-INFRA", "F-OFF-SRV-INFRA"}, {"F-CUT-ACC-SRV-APP", "F-OFF-SRV-APP"},
    {"F-CUT-ACC-IOT-GW", "F-OFF-IOT-GW"},
    {"F-BH-SW-COM-N", "F-CUT-UP1-SW-COM-N"}, {"F-BH-SW-WIFI", "F-CUT-UP1-SW-WIFI"}, {"F-BH-SW-ADM", "F-CUT-UP1-SW-ADM"},
    {"F-VLAN-UP1-SW-COM-N-VLAN_31", "F-SVI-DSW-1-SVI_31"}, {"F-VLAN-UP1-SW-WIFI-VLAN_50", "F-SVI-DSW-1-SVI_50"},
    {"F-VLAN-UP1-SW-ADM-VLAN_55", "F-SVI-DSW-1-SVI_55"},
    {"F-RTE-DSW-1-route_par_défaut", "F-CUT-EDGE-1"}]


def gz_jsonl(p: Path) -> list:
    return [json.loads(l) for l in gzip.decompress(p.read_bytes()).decode("utf-8").splitlines() if l.strip()]


# ------------------------------------------------------------------------------------------------ topology helpers
class Topo:
    """Interfaces that each candidate cause switches off, links of each equipment, SVI of each VLAN."""

    def __init__(self, data):
        vm = data.vm
        self.measured = set(vm.measured)
        self.owned = {d: sorted(i for i in vm.measured if vm.owner.get(i) == d) for d in vm.network}
        self.cables_of = collections.defaultdict(list)          # equipment -> its cables (measured interfaces)
        for cab, ifs in vm.cable_if.items():
            if cab.startswith("SVI "):
                continue
            owners = {vm.owner.get(i) for i in ifs}
            m = [i for i in ifs if i in self.measured]
            for d in owners:
                if d in vm.network and m:
                    self.cables_of[d].append(m)
        self.down = {}
        self.svi = {}
        for c in data.causes:
            fam, t = data.family[c], data.target[c]
            obj = data.scen[c]["verite_terrain"]["objet"]
            if fam == "COUPURE":
                d = [i for i in vm.cable_if.get(t, []) if i in self.measured]
            elif fam == "SVI":
                d = [i for i in vm.cable_if.get(obj, []) if i in self.measured]
            elif fam == "EXTINCTION" and t in vm.network:
                d = list(self.owned[t]) + sorted({i for m in self.cables_of[t] for i in m} - set(self.owned[t]))
            elif fam == "EXTINCTION":
                d = [i for i in vm.cable_if.get(f"ACC-{t}", []) if i in self.measured]
            else:
                d = []
            self.down[c] = d
            if obj and (obj.startswith("VLAN ") or obj.startswith("SVI ")):
                self.svi[c] = [i for i in vm.cable_if.get("SVI " + obj.split()[1], []) if i in self.measured]


def pk(x) -> int:
    return x["rx_packets"] + x["tx_packets"]


class Context62(T1.Context):
    """6.1 healthy reference plus the healthy medians of the service counters."""

    def __init__(self, data, train_windows):
        super().__init__(data, train_windows)
        healthy = [data.E[i] for i in train_windows if data.T[i]["etiquette"] == "sain"]
        self.svc_med = {}
        for ms in SERVICE_MEASURES.values():
            for src, key in ms:
                v = [float(r["mesures"][src][key]) for r in healthy if r["mesures"].get(src) and r["mesures"][src].get(key) is not None]
                self.svc_med[(src, key)] = statistics.median(v) if v else 0.0


def service_features(rec, ctx, measures) -> list[float]:
    if not measures:
        return [-1.0, -1.0, 0.0, 0.0, 0.0]
    ratios, zero, unav = [], 0, 0
    for src, key in measures:
        x = rec["mesures"].get(src)
        v = None if x is None else x.get(key)
        if v is None:
            unav += 1
            continue
        v = float(v)
        ratios.append(min(3.0, v / max(ctx.svc_med.get((src, key), 0.0), 1.0)))
        zero += v == 0
    return [min(ratios) if ratios else -1.0, max(ratios) if ratios else -1.0, zero / len(measures), unav / len(measures), 1.0]


def extra_features(data, topo: Topo, rec, o, c, ctx) -> list[float]:
    C = rec["mesures"]["CNT-IF"]
    fam, t = data.family[c], data.target[c]
    obj = data.scen[c]["verite_terrain"]["objet"]
    f = []
    # vivacité: the interfaces the cause switches off
    d = topo.down[c]
    if d:
        known = [C.get(i) for i in d if C.get(i) is not None]
        alive = sum(pk(x) > 0 for x in known)
        f += [1.0, np.log1p(sum(pk(x) for x in known)), alive / len(d), alive, (len(d) - len(known)) / len(d)]
    else:
        f += [0.0, -1.0, -1.0, -1.0, -1.0]
    # équipement: own counters and live links, for a cause that concerns the whole equipment (switched off, black hole)
    if t in topo.owned and obj is None:
        own = [C.get(i) for i in topo.owned[t]]
        kn = [x for x in own if x is not None]
        rx = sum(x["rx_packets"] for x in kn)
        tx = sum(x["tx_packets"] for x in kn)
        cabs = topo.cables_of[t]
        live = [any(C.get(i) is not None and pk(C[i]) > 0 for i in m) for m in cabs]
        f += [1.0, np.log1p(rx), np.log1p(tx), tx / (rx + tx + 1.0), float(not kn),
              sum(live) / len(live) if live else -1.0, float(all(live)) if live else -1.0]
    else:
        f += [0.0, -1.0, -1.0, -1.0, -1.0, -1.0, -1.0]
    # SVI of the VLAN
    s = topo.svi.get(c)
    if s:
        x = C.get(s[0])
        f += [1.0, np.log1p(x["rx_packets"]) if x else -1.0, np.log1p(x["tx_packets"]) if x else -1.0]
    else:
        f += [0.0, -1.0, -1.0]
    # service activity of the cause's service, or of the services of a host switched off or cut off
    if fam == "SERVICE":
        ms = SERVICE_MEASURES.get((t, obj), [])
    elif fam == "EXTINCTION":
        ms = HOST_SERVICES.get(t, [])
    elif fam == "COUPURE" and t.startswith("ACC-"):
        ms = HOST_SERVICES.get(t[4:], [])
    else:
        ms = []
    f += service_features(rec, ctx, ms)
    # agreement of the relay and DHCP predictions with the observation
    p = ctx.pred[c]
    f += [float(bool(p["relais_muet"]) == (o["relais_actif"] is False)), float(bool(p["dhcp_sans_reponse"]) == bool(o["dhcp_sans_reponse"]))]
    f += [float(MECHANISM.get(fam) == m) for m in MECHANISMS]
    f += [float(data.scen[c]["type"] == "lien"), float(t in topo.owned), float(obj is not None)]
    return f


class Features62:
    """(window, cause) features: 6.1 features without the family/role one-hot, the 6.2 additions, the one-hot."""

    def __init__(self, data, topo, ctx, windows):
        n_fr = len(data.families) + len(data.roles)
        self.obs, self.C, self.C61 = {}, {}, {}
        for i in windows:
            if data.y[i] != 1:
                continue
            o = DI.observe(data.E[i], ctx.base, data.vm)
            self.obs[i] = o
            rows = []
            for c in data.causes:
                base = T1.cause_features(data, data.E[i], o, c, ctx)
                rows.append(base[:-n_fr] + extra_features(data, topo, data.E[i], o, c, ctx) + base[-n_fr:])
            self.C[i] = np.array(rows, dtype=float)
        self.n_fr = n_fr

    def X(self, i, families: bool):
        return self.C[i] if families else self.C[i][:, :-self.n_fr]


def fit_forest(data, feats, train_w, cfg):
    rows, lab = [], []
    for i in train_w:
        if data.y[i] != 1:
            continue
        rows.append(feats.X(i, cfg["familles"]))
        lab += [float(c == data.T[i]["scenario"]) for c in data.causes]
    m = RandomForestClassifier(n_estimators=N_TREES, class_weight="balanced_subsample", n_jobs=-1, random_state=SEED,
                               max_depth=cfg["max_depth"], min_samples_leaf=cfg["min_samples_leaf"])
    m.fit(np.vstack(rows), np.array(lab))
    return m


def rank(data, m, feats, i, cfg):
    s = m.predict_proba(feats.X(i, cfg["familles"]))[:, 1]
    return sorted(zip(data.causes, s), key=lambda x: (-x[1], x[0]))


def run_cv(data, topo, kind, log) -> dict:
    split = T1.folds_by_essai if kind == "CV-E" else T1.folds_by_target
    outer = split(data, data.essais, K_OUTER, SEED)
    res = {"plis": [], "fenetres": []}
    for k, val_essais in enumerate(outer):
        t0 = time.perf_counter()
        tr_essais = [e for j, f in enumerate(outer) if j != k for e in f]
        tr_w, va_w = T1.windows_of(data, tr_essais), T1.windows_of(data, val_essais)
        ctx = Context62(data, tr_w)
        feats = Features62(data, topo, ctx, np.concatenate([tr_w, va_w]))
        inner = split(data, tr_essais, K_INNER, SEED + 1 + k)
        score = {j: [] for j in range(len(GRID))}
        for q, iv in enumerate(inner):
            it = [e for j, f in enumerate(inner) if j != q for e in f]
            it_w, iv_w = T1.windows_of(data, it), T1.windows_of(data, iv)
            for j, cfg in enumerate(GRID):
                m = fit_forest(data, feats, it_w, cfg)
                for i in iv_w:
                    if data.y[i] == 1:
                        mt = T1.loc_metrics(data, i, [c for c, _ in rank(data, m, feats, i, cfg)])
                        score[j].append((mt["top1"], mt["top3"]))
        best = max(range(len(GRID)), key=lambda j: (statistics.mean(a for a, _ in score[j]), statistics.mean(b for _, b in score[j]), -j))
        cfg = GRID[best]
        rf = fit_forest(data, feats, tr_w, cfg)
        for i in va_w:
            if data.y[i] != 1:
                continue
            t = data.T[i]
            ranked = rank(data, rf, feats, i, cfg)
            res["fenetres"].append({"pli": k, "essai": t["essai_plan"], "fenetre": t["fenetre_du_pilote"], "profil": t["profil"],
                                    "scenario": t["scenario"], "classement": [[c, round(float(v), 4)] for c, v in ranked[:5]]})
        res["plis"].append({"pli": k, "foret": cfg, "top1_interne": round(statistics.mean(a for a, _ in score[best]), 4),
                            "interne_par_reglage": [round(statistics.mean(a for a, _ in score[j]), 4) for j in range(len(GRID))],
                            "duree_s": round(time.perf_counter() - t0, 1)})
        log(f"{kind} pli {k}: forêt={cfg} top1 interne={statistics.mean(a for a, _ in score[best]):.3f} {time.perf_counter() - t0:.0f} s")
    return res


# ------------------------------------------------------------------------------------------------ comparison
def groups_of(truth, groups):
    return next((g for g in groups if truth in g), {truth})


def ranked_metrics(data, truth, ranked, pair_groups):
    return {"top1": float(ranked[0] == truth), "top3": float(truth in ranked[:3]),
            "groupe": float(ranked[0] in groups_of(truth, DI.ACCEPTED_GROUPS)),
            "groupe_indiscernables": float(ranked[0] in groups_of(truth, INDISTINGUISHABLE)),
            "groupe_paires_6_1": float(ranked[0] in groups_of(truth, pair_groups)),
            "cible_top1": float(data.target[ranked[0]] == data.target[truth])}


def set_metrics(data, truth, C, pair_groups):
    C = set(C)
    if not C:
        return {k: 0.0 for k in ("top1", "top3", "groupe", "groupe_indiscernables", "groupe_paires_6_1", "cible_top1")}
    tg = {data.target[c] for c in C}
    return {"top1": float(truth in C) / len(C), "top3": float(truth in C) * min(1.0, 3 / len(C)),
            "groupe": len(C & groups_of(truth, DI.ACCEPTED_GROUPS)) / len(C),
            "groupe_indiscernables": len(C & groups_of(truth, INDISTINGUISHABLE)) / len(C),
            "groupe_paires_6_1": len(C & groups_of(truth, pair_groups)) / len(C),
            "cible_top1": float(data.target[truth] in tg) / len(tg)}


SUBSETS = {"toutes": lambda t: True, "DSW-1 et R-EDGE": lambda t: t in ("DSW-1", "R-EDGE"),
           "autres cibles": lambda t: t not in ("DSW-1", "R-EDGE")}


def compare(data, preds62: dict, extra: dict | None = None) -> dict:
    """Rules and 6.1 forest from the saved 6.1 predictions (same folds, checked), 6.2 forest, optional others."""
    rows61 = gz_jsonl(OUT61 / "predictions.jsonl.gz")
    pg = T1.pair_groups(data)
    out = {}
    for kind, rows in preds62.items():
        by61 = {(r["essai"], r["fenetre"]): r for r in rows61 if r["validation"] == kind and r["etiquette"] == "panne"}
        assert len(by61) == len(rows), (kind, len(by61), len(rows))
        models = collections.defaultdict(list)
        for r in rows:
            o = by61[(r["essai"], r["fenetre"])]
            assert o["pli"] == r["pli"] and o["scenario"] == r["scenario"], "folds differ from 6.1"
            tr = r["scenario"]
            models["regles"].append((tr, set_metrics(data, tr, o["causes_regles"], pg)))
            models["foret_6_1"].append((tr, ranked_metrics(data, tr, [c for c, _ in o["classement_rf"]], pg)))
            models["foret_6_2"].append((tr, ranked_metrics(data, tr, [c for c, _ in r["classement"]], pg)))
            for name, ex in (extra or {}).items():
                e = ex[kind][(r["essai"], r["fenetre"])]
                models[name].append((tr, ranked_metrics(data, tr, [c for c, _ in e["classement"]], pg)))
        part = {}
        for sname, cond in SUBSETS.items():
            sub = {m: [x for tr, x in v if cond(data.target[tr])] for m, v in models.items()}
            part[sname] = {"n": len(sub["regles"]), **{m: {k: round(statistics.mean(x[k] for x in v), 4) for k in v[0]} for m, v in sub.items()}}
        out[kind] = part
    return out


def confusions(data, rows, key="classement") -> dict:
    flt = [r for r in rows]
    conf = collections.Counter((r["scenario"], r[key][0][0]) for r in flt if r[key][0][0] != r["scenario"])
    inside = sum(n for (a, b), n in conf.items() if b in groups_of(a, INDISTINGUISHABLE))
    return {"erreurs_top1": sum(conf.values()), "dont_paires_indiscernables": inside,
            "principales": [{"vraie": a, "predite": b, "n": n, "indiscernables": b in groups_of(a, INDISTINGUISHABLE)}
                            for (a, b), n in conf.most_common(25)]}


def pair_table(data, preds62) -> list:
    """For each pair confused by the 6.1 forest in CV-C: errors inside the pair before and after."""
    rows61 = [r for r in gz_jsonl(OUT61 / "predictions.jsonl.gz") if r["etiquette"] == "panne"]
    out = []
    for kind in ("CV-E", "CV-C"):
        r61 = [r for r in rows61 if r["validation"] == kind]
        c61 = collections.Counter((r["scenario"], r["classement_rf"][0][0]) for r in r61 if r["classement_rf"][0][0] != r["scenario"])
        c62 = collections.Counter((r["scenario"], r["classement"][0][0]) for r in preds62[kind] if r["classement"][0][0] != r["scenario"])
        for (a, b), n in sorted(c61.items(), key=lambda x: (-x[1], x[0])):
            out.append({"validation": kind, "vraie": a, "predite_6_1": b, "n_6_1": n, "n_6_2": c62.get((a, b), 0),
                        "indiscernables": b in groups_of(a, INDISTINGUISHABLE)})
    return out


def summary(data, preds62, extra=None) -> dict:
    return {"comparaison": compare(data, preds62, extra),
            "confusions_foret_6_2": {k: confusions(data, v) for k, v in preds62.items()},
            "paires_6_1": pair_table(data, preds62),
            "paires_indiscernables": sorted(sorted(g) for g in INDISTINGUISHABLE)}


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    data = T1.Data()
    topo = Topo(data)
    if argv[:1] == ["analyse"]:
        rows = gz_jsonl(OUT / "predictions.jsonl.gz")
        preds = {k: [r for r in rows if r["validation"] == k] for k in ("CV-E", "CV-C")}
        res = json.loads((OUT / "resultats.json").read_text(encoding="utf-8"))
        res.update(summary(data, preds))
        (OUT / "resultats.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        print(json.dumps(res["comparaison"], indent=1, ensure_ascii=False))
        return 0
    t0 = time.perf_counter()

    def log(m):
        print(m, flush=True)
    log(f"entraînement : {len(data.essais)} essais, {len(data.T)} fenêtres, {len(data.causes)} causes candidates")
    out = {"parametres": {"graine": SEED, "plis_externes": K_OUTER, "plis_internes": K_INNER, "grille": GRID, "arbres": N_TREES},
           "dataset": "data/datasets/enterprise_5_2 (b561122), partie entrainement seulement"}
    preds = {}
    for kind in ("CV-C", "CV-E"):
        t1 = time.perf_counter()
        res = run_cv(data, topo, kind, log)
        out[kind] = {"plis": res["plis"], "duree_s": round(time.perf_counter() - t1, 1)}
        preds[kind] = [{"validation": kind, **r} for r in res["fenetres"]]
    out.update(summary(data, preds))
    out["duree_totale_s"] = round(time.perf_counter() - t0, 1)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "resultats.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    (OUT / "predictions.jsonl.gz").write_bytes(gzip.compress("".join(
        json.dumps(r, ensure_ascii=False) + "\n" for k in ("CV-E", "CV-C") for r in preds[k]).encode("utf-8"), mtime=0))
    log(f"durée totale {out['duree_totale_s']} s")
    log(json.dumps(out["comparaison"], indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
