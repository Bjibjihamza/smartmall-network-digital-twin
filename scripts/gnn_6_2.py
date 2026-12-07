#!/usr/bin/env python3
"""SmartMall Enterprise, phase 6.2: a small graph neural network against the improved forest, same inputs, same folds.

    python scripts/gnn_6_2.py               # writes data/results/enterprise_6_2/gnn.json and gnn_predictions.jsonl.gz

Inputs: the (window, candidate cause) features of scripts/train_6_2.py, standardised on the training windows of the
fold. Graph: one node per possible target (equipment, host or link); a link is joined to the equipment or host at
each end, so information moves host - access link - switch - uplink - DSW-1 - edge link - R-EDGE.

Model (numpy, written out with its gradients so that no deep learning library is needed):

    H0 = mean of the feature rows of the causes of each node                       (nodes x F)
    H1 = relu(H0 Wa + Â H0 Wb + ba),  H2 = relu(H1 Wc + Â H1 Wd + bc)              (Â: mean over neighbours)
    z_c = relu(x_c U + H2[target(c)] V + bu),  s_c = z_c . w                         (one score per cause)
    loss = cross entropy of softmax(s) against the true cause, plus weight decay; Adam.

The same model with Â = 0 (no exchange between neighbours) is trained too: the gap between the two is what
propagation brings. Weight decay and whether the family/role one-hot features are given are chosen in the inner
folds (one seed there), like the forest settings; the final fit of a fold averages three seeds.
"""
from __future__ import annotations

import gzip
import importlib.util
import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("train_6_2_for_gnn", HERE / "train_6_2.py")
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)
T1 = M.T1

HIDDEN = 32
EPOCHS = 60
BATCH = 16
LR = 0.005
SEEDS = (0, 1, 2)
GRID = [{"decroissance": wd, "familles": fr} for fr in (False, True) for wd in (1e-4, 1e-2)]


def flat(a):
    return a.reshape(-1, a.shape[-1])


class Graph:
    def __init__(self, data):
        nodes = sorted(set(data.target.values()))
        self.idx = {n: k for k, n in enumerate(nodes)}
        self.nodes = nodes
        A = np.zeros((len(nodes), len(nodes)))
        for cab, ifs in data.vm.cable_if.items():
            if cab not in self.idx:
                continue
            for i in ifs:
                o = data.vm.owner.get(i)
                if o in self.idx and o != cab:
                    A[self.idx[cab], self.idx[o]] = A[self.idx[o], self.idx[cab]] = 1.0
        self.edges = int(A.sum() / 2)
        deg = A.sum(1, keepdims=True)
        self.A = A / np.maximum(deg, 1.0)                                  # mean over neighbours
        self.Pt = np.zeros((len(data.causes), len(nodes)))                # cause -> its target
        for j, c in enumerate(data.causes):
            self.Pt[j, self.idx[data.target[c]]] = 1.0
        self.P = (self.Pt / np.maximum(self.Pt.sum(0, keepdims=True), 1.0)).T   # node <- mean of its causes


class Net:
    def __init__(self, F, graph: Graph, propagate: bool, wd: float, seed: int):
        r = np.random.RandomState(seed)
        g = lambda a, b: r.normal(0, np.sqrt(2.0 / a), (a, b))
        H = HIDDEN
        self.p = {"Wa": g(F, H), "Wb": g(F, H), "ba": np.zeros(H), "Wc": g(H, H), "Wd": g(H, H), "bc": np.zeros(H),
                  "U": g(F, H), "V": g(H, H), "bu": np.zeros(H), "w": g(H, 1)[:, 0]}
        self.A = graph.A if propagate else np.zeros_like(graph.A)
        self.P, self.Pt, self.wd = graph.P, graph.Pt, wd
        self.m = {k: np.zeros_like(v) for k, v in self.p.items()}
        self.v = {k: np.zeros_like(v) for k, v in self.p.items()}
        self.t = 0

    def forward(self, X):
        """X: (B, causes, F) -> scores (B, causes) and the cache for backward."""
        p, A = self.p, self.A
        H0 = self.P @ X
        AH0 = A @ H0
        H1p = H0 @ p["Wa"] + AH0 @ p["Wb"] + p["ba"]
        H1 = np.maximum(H1p, 0)
        AH1 = A @ H1
        H2p = H1 @ p["Wc"] + AH1 @ p["Wd"] + p["bc"]
        H2 = np.maximum(H2p, 0)
        G = self.Pt @ H2
        Zp = X @ p["U"] + G @ p["V"] + p["bu"]
        Z = np.maximum(Zp, 0)
        s = Z @ p["w"]
        return s, (X, H0, AH0, H1p, H1, AH1, H2p, H2, G, Zp, Z)

    def loss_grad(self, X, y):
        s, (X, H0, AH0, H1p, H1, AH1, H2p, H2, G, Zp, Z) = self.forward(X)
        p, A = self.p, self.A
        B = len(y)
        s = s - s.max(1, keepdims=True)
        e = np.exp(s)
        prob = e / e.sum(1, keepdims=True)
        loss = -np.log(prob[np.arange(B), y] + 1e-12).mean()
        ds = prob.copy()
        ds[np.arange(B), y] -= 1.0
        ds /= B
        g = {}
        g["w"] = flat(Z).T @ ds.reshape(-1)
        dZp = ds[:, :, None] * p["w"][None, None, :] * (Zp > 0)
        g["U"] = flat(X).T @ flat(dZp)
        g["V"] = flat(G).T @ flat(dZp)
        g["bu"] = dZp.sum((0, 1))
        dH2 = self.Pt.T @ (dZp @ p["V"].T)
        dH2p = dH2 * (H2p > 0)
        g["Wc"] = flat(H1).T @ flat(dH2p)
        g["Wd"] = flat(AH1).T @ flat(dH2p)
        g["bc"] = dH2p.sum((0, 1))
        dH1 = dH2p @ p["Wc"].T + A.T @ (dH2p @ p["Wd"].T)
        dH1p = dH1 * (H1p > 0)
        g["Wa"] = flat(H0).T @ flat(dH1p)
        g["Wb"] = flat(AH0).T @ flat(dH1p)
        g["ba"] = dH1p.sum((0, 1))
        for k in ("Wa", "Wb", "Wc", "Wd", "U", "V", "w"):
            loss += 0.5 * self.wd * float((p[k] ** 2).sum())
            g[k] = g[k] + self.wd * p[k]
        return loss, g

    def step(self, g):
        self.t += 1
        for k in self.p:
            self.m[k] = 0.9 * self.m[k] + 0.1 * g[k]
            self.v[k] = 0.999 * self.v[k] + 0.001 * g[k] ** 2
            mh = self.m[k] / (1 - 0.9 ** self.t)
            vh = self.v[k] / (1 - 0.999 ** self.t)
            self.p[k] -= LR * mh / (np.sqrt(vh) + 1e-8)


def fit(Xtr, ytr, graph, propagate, wd, seeds=SEEDS):
    nets = []
    for sd in seeds:
        net = Net(Xtr.shape[2], graph, propagate, wd, sd)
        r = np.random.RandomState(100 + sd)
        for _ in range(EPOCHS):
            order = r.permutation(len(ytr))
            for b in range(0, len(order), BATCH):
                j = order[b:b + BATCH]
                _, g = net.loss_grad(Xtr[j], ytr[j])
                net.step(g)
        nets.append(net)
    return nets


def scores(nets, X):
    out = 0
    for n in nets:
        s, _ = n.forward(X)
        s = s - s.max(1, keepdims=True)
        out = out + np.exp(s) / np.exp(s).sum(1, keepdims=True)
    return out / len(nets)


def stack(data, feats, wins, fam, mu=None, sd=None):
    X = np.stack([feats.X(i, fam) for i in wins])
    if mu is None:
        flat = X.reshape(-1, X.shape[2])
        mu, sd = flat.mean(0), flat.std(0) + 1e-6
    y = np.array([data.causes.index(data.T[i]["scenario"]) for i in wins])
    return (X - mu) / sd, y, mu, sd


def run_cv(data, topo, graph, kind, log):
    split = T1.folds_by_essai if kind == "CV-E" else T1.folds_by_target
    outer = split(data, data.essais, M.K_OUTER, M.SEED)
    out = {"gnn": {}, "sans_propagation": {}}
    plis = []
    for k, val_essais in enumerate(outer):
        t0 = time.perf_counter()
        tr_essais = [e for j, f in enumerate(outer) if j != k for e in f]
        tr_w, va_w = T1.windows_of(data, tr_essais), T1.windows_of(data, val_essais)
        ctx = M.Context62(data, tr_w)
        feats = M.Features62(data, topo, ctx, np.concatenate([tr_w, va_w]))
        flt = lambda w: [i for i in w if data.y[i] == 1]
        inner = split(data, tr_essais, M.K_INNER, M.SEED + 1 + k)
        rec = {}
        for name, prop in (("gnn", True), ("sans_propagation", False)):
            sc = {j: [] for j in range(len(GRID))}
            for q, iv in enumerate(inner):
                it = [e for j, f in enumerate(inner) if j != q for e in f]
                it_w, iv_w = flt(T1.windows_of(data, it)), flt(T1.windows_of(data, iv))
                for j, cfg in enumerate(GRID):
                    Xa, ya, mu, sd = stack(data, feats, it_w, cfg["familles"])
                    Xb, yb, _, _ = stack(data, feats, iv_w, cfg["familles"], mu, sd)
                    P = scores(fit(Xa, ya, graph, prop, cfg["decroissance"], SEEDS[:1]), Xb)
                    sc[j] += list((P.argmax(1) == yb).astype(float))
            best = max(range(len(GRID)), key=lambda j: (statistics.mean(sc[j]), -j))
            cfg = GRID[best]
            Xa, ya, mu, sd = stack(data, feats, flt(tr_w), cfg["familles"])
            vw = flt(va_w)
            Xb, _, _, _ = stack(data, feats, vw, cfg["familles"], mu, sd)
            P = scores(fit(Xa, ya, graph, prop, cfg["decroissance"]), Xb)
            for i, pr in zip(vw, P):
                t = data.T[i]
                order = np.argsort(-pr, kind="stable")[:5]
                out[name][(t["essai_plan"], t["fenetre_du_pilote"])] = {
                    "pli": k, "essai": t["essai_plan"], "fenetre": t["fenetre_du_pilote"], "scenario": t["scenario"],
                    "classement": [[data.causes[j], round(float(pr[j]), 4)] for j in order]}
            rec[name] = {"reglage": cfg, "top1_interne": round(statistics.mean(sc[best]), 4)}
        plis.append({"pli": k, **rec, "duree_s": round(time.perf_counter() - t0, 1)})
        log(f"{kind} pli {k}: {rec} {time.perf_counter() - t0:.0f} s")
    return out, plis


def main(argv=None) -> int:
    t0 = time.perf_counter()
    data = T1.Data()
    topo = M.Topo(data)
    graph = Graph(data)
    log = lambda m: print(m, flush=True)
    log(f"graphe : {len(graph.nodes)} nœuds, {graph.edges} arêtes")
    preds, res = {"gnn": {}, "sans_propagation": {}}, {"parametres": {"cache": HIDDEN, "epoques": EPOCHS, "lot": BATCH, "pas": LR,
                                                                      "graines": list(SEEDS), "grille": GRID},
                                                       "graphe": {"noeuds": len(graph.nodes), "aretes": graph.edges}}
    for kind in ("CV-C", "CV-E"):
        t1 = time.perf_counter()
        out, plis = run_cv(data, topo, graph, kind, log)
        for name in out:
            preds[name][kind] = out[name]
        res[kind] = {"plis": plis, "duree_s": round(time.perf_counter() - t1, 1)}
    rows = M.gz_jsonl(M.OUT / "predictions.jsonl.gz")
    p62 = {k: [r for r in rows if r["validation"] == k] for k in ("CV-E", "CV-C")}
    res["comparaison"] = M.compare(data, p62, extra=preds)
    res["confusions_gnn"] = {k: M.confusions(data, list(preds["gnn"][k].values())) for k in ("CV-E", "CV-C")}
    res["duree_totale_s"] = round(time.perf_counter() - t0, 1)
    M.OUT.mkdir(parents=True, exist_ok=True)
    (M.OUT / "gnn.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    (M.OUT / "gnn_predictions.jsonl.gz").write_bytes(gzip.compress("".join(
        json.dumps({"modele": name, "validation": k, **r}, ensure_ascii=False) + "\n"
        for name in preds for k in ("CV-E", "CV-C") for r in preds[name][k].values()).encode("utf-8"), mtime=0))
    log(f"durée totale {res['duree_totale_s']} s")
    log(json.dumps(res["comparaison"], indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
