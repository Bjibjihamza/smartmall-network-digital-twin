#!/usr/bin/env python3
"""SMALL GNN benchmark, contract p4-gnn-v3: plain-PyTorch GCN vs matched local MLP vs B3_GB vs kind prior.

    python scripts/run_p4_gnn.py --inner-only             # selection on inner folds only, no outer test
    python scripts/run_p4_gnn.py                          # all three splits
    python scripts/run_p4_gnn.py --split S3_location      # development; the benchmark run uses all splits

Protocol: docs/graph_ai/P4_GNN_PROTOCOL.md, configs/p4_gnn_small.json. Folds come from the frozen v2
runner (scripts/run_p4_location.py, pinned); B3_GB and B2_tomography per-window scores are read from
the frozen v2 results after their manifests are checked. Nothing under data/results/p4_baselines* is written.

Output, deterministic, in data/results/p4_gnn_v3/small_dataset_v2/:
    per_sample_scores.csv  GCN / MLP_local per outer seed and K0_kind: rank, top set, 13 candidate scores
    window_metrics.csv     one row per method x active test window: Top-1 / Top-3 / RR (seed means), hits, breakouts
    fold_metrics.csv       per split x method x fold x breakout: n, Top-1, Top-3, MRR, set hit, kind hit, seed std
    paired.csv             per split x fold x breakout: GCN - other on the same windows
    selection.csv          inner MRR of every grid point (seed mean) and the selected one
    training.csv           final training loss per outer fit
    run_manifest.json, RESULTS.md
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import pickle
import platform
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall import benchmark as BM  # noqa: E402
from smartmall import gnn as G  # noqa: E402

CONTRACT_PATH = ROOT / "configs" / "p4_gnn_small.json"
DOC_PATH = ROOT / "docs" / "graph_ai" / "P4_GNN_PROTOCOL.md"
OUT = ROOT / "data" / "results" / "p4_gnn_v3" / "small_dataset_v2"
V2_OUT = ROOT / "data" / "results" / "p4_baselines_v2" / "small_dataset_v2"
SPLITS = ("S1_repetition", "S3_location", "S3_grouped_G1G2")
LEARNED = ("GCN", "MLP_local")
METHODS = ("GCN", "MLP_local", "B3_GB", "K0_kind")
REF = "B2_tomography"
BREAKOUTS = ("all_active", "kind_switch", "kind_host", "kind_link", "mixed_host_link", "ambiguous", "unambiguous",
             "family_absent")
RAW = ROOT / "data" / "interim" / "p4_dev" / "gnn_v3_raw.pkl"
CODE = ("scripts/run_p4_gnn.py", "src/smartmall/gnn.py", "src/smartmall/benchmark.py")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load():
    c = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    fb = c["frozen_baselines"]
    checks = [(fb["v1"]["config"], fb["v1"]["config_sha256"]), (fb["v1"]["run_manifest"], fb["v1"]["run_manifest_sha256"]),
              (fb["v2"]["config"], fb["v2"]["config_sha256"]), (fb["v2"]["runner"], fb["v2"]["runner_sha256"])]
    checks += [(f"data/results/p4_baselines_v2/small_dataset_v2/{s}/run_manifest.json", h)
               for s, h in fb["v2"]["run_manifest_sha256"].items()]
    for rel, h in checks:
        if sha256(ROOT / rel) != h:
            raise SystemExit(f"{rel} differs from the frozen baseline pinned in {CONTRACT_PATH.name}")
    for s in SPLITS:                                                     # v2 result files match their manifest
        m = json.loads((V2_OUT / s / "run_manifest.json").read_text(encoding="utf-8"))
        for name, h in m["files"].items():
            if sha256(V2_OUT / s / name) != h:
                raise SystemExit(f"frozen v2 result {s}/{name} changed")
    spec = importlib.util.spec_from_file_location("run_p4_location", ROOT / "scripts" / "run_p4_location.py")
    L = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(L)
    v1, _v2 = L.load_contracts()
    return c, L, v1


def grid(spec):
    return [{"layers": a, "weight_decay": b} for a in spec["layers"] for b in spec["weight_decay"]]


# ------------------------------------------------------------------------------------------ models
class Learned:
    def __init__(self, name, data, P, contract):
        self.name, self.data, self.P = name, data, P
        self.budget = contract["models"]["budget"]
        self._x = {}

    def X(self, fit_idx):
        key = hashlib.sha256(np.asarray(fit_idx).tobytes()).hexdigest()
        if key not in self._x:
            d = self.data
            self._x[key] = G.node_tensor(d.D, d.MD, d.node_kind, d.iface_dev, d.iface_link, fit_idx)
        return self._x[key]

    def scores(self, tr, te, params, seed):
        d = self.data
        X = self.X(tr)
        tr_a = tr[d.active[tr] == 1]
        return G.fit_predict(X[tr_a], d.target[tr_a], X[te], self.P, params, self.budget, seed)


def inner_mrr(method, data, fold, params, seeds):
    vals = []
    for seed in seeds:
        ranks = []
        for _k, itr, iva, _a, _b in fold["inner"]:
            va = iva[data.active[iva] == 1]
            s, _loss = method.scores(itr, va, params, seed)
            ranks += [BM.pessimistic_rank(r, t) for r, t in zip(s, data.target[va])]
        vals.append(BM.localization_summary(ranks)["mrr"])
    return float(np.mean(vals))


# ------------------------------------------------------------------------------------------ per-window
def window_row(scores, target, amb, kinds):
    rk = BM.pessimistic_rank(scores, target)
    top = BM.top_set(scores)
    return {"rank": rk, "top1": float(rk == 1), "top3": float(rk <= 3), "rr": 1.0 / rk,
            "set_hit": float(BM.ambiguity_hit(scores, amb)),
            "kind_hit": float(all(kinds[c] == kinds[target] for c in top)),
            "top_is_link": float(all(kinds[c] == 2 for c in top)), "top": top}


def v2_rows(split, method, profile):
    out = {}
    for r in csv.DictReader((V2_OUT / split / "per_sample_scores.csv").open(newline="", encoding="utf-8")):
        if r["method"] == method and r["profile"] == profile and r["target"]:
            out[(r["outer_fold"], int(r["sample_index"]))] = r
    return out


def run(args):
    c, L, v1 = load()
    data = L.R.Data("G1+G2", v1)
    if [c_ for c_ in data.candidates] != json.loads((Path(data.dir) / "manifest.json").read_text(encoding="utf-8"))["graph"]["candidates"]:
        raise SystemExit("candidate order")
    edge_index = np.load(Path(data.dir) / "graph" / "edge_index.npy")
    C = len(data.candidates)
    P = {"GCN": G.incidence_adjacency(edge_index, C), "MLP_local": np.eye(C)}
    models = {n: Learned(n, data, P[n], c) for n in LEARNED}
    configs = grid(c["models"]["grid"])
    sel_seeds, out_seeds = c["seeds"]["selection"], c["seeds"]["outer"]
    kinds = data.node_kind
    exps = {e["experiment_id"]: e for e in L.R.read_csv(L.DATASET / "experiments.csv")}
    family = {e: x["fault_family"] for e, x in exps.items()}
    amb = data.ambiguity_sets(c["profile"]["ambiguity_set"])
    sel_rows, sample_rows, win_rows, train_rows, leak, counts = [], [], [], [], [], {}
    t0 = time.time()
    for split in args.split or SPLITS:
        fs = L.folds(data, split)
        b3 = None if args.inner_only else v2_rows(split, "B3_GB", "G1+G2")
        tomo = None if args.inner_only else v2_rows(split, REF, "pair_G1")
        for fold_id, fold in fs.items():
            tr, te = fold["train"], fold["test"]
            train_e, test_e = set(data.exp[tr]), set(data.exp[te])
            train_t = {exps[e]["fault_target"] for e in train_e} - {""}
            test_t = {exps[e]["fault_target"] for e in test_e} - {""}
            inner_e = {e for _k, a, b, _x, _y in fold["inner"] for e in data.exp[np.concatenate([a, b])]}
            leak.append({"split": split, "outer_fold": fold_id, "train_test_overlap": len(train_e & test_e),
                         "inner_outside_outer_train": len(inner_e - train_e),
                         "test_targets_faulted_in_train": len(train_t & test_t)})
            if train_e & test_e or inner_e - train_e or (split != "S1_repetition" and train_t & test_t):
                raise SystemExit(f"{split} fold {fold_id}: leak")
            fam_absent = {family[e] for e in test_e} - {family[e] for e in train_e}
            te_a = te[data.active[te] == 1]
            counts[f"{split}/{fold_id}"] = {"train_experiments": fold["n_train_exps"], "test_experiments": fold["n_test_exps"],
                                            "train_active": int(data.active[tr].sum()), "test_active": len(te_a),
                                            "test_targets": sorted(test_t), "families_absent_from_train": sorted(fam_absent),
                                            "test_target_kinds": dict(Counter(G.KINDS[kinds[t]] for t in data.target[te_a]))}
            chosen = {}
            for name, m in models.items():
                best = None
                for params in configs:
                    score = inner_mrr(m, data, fold, params, sel_seeds)
                    sel_rows.append({"split": split, "method": name, "outer_fold": fold_id, "layers": params["layers"],
                                     "weight_decay": params["weight_decay"], "inner_mrr_seed_mean": f"{score:.6f}",
                                     "selected": 0})
                    if best is None or score > best[0]:
                        best = (score, params, len(sel_rows) - 1)
                sel_rows[best[2]]["selected"] = 1
                chosen[name] = best[1]
                print(f"[{time.time() - t0:6.0f}s] {split:16} fold {fold_id} {name:9} selected {best[1]} "
                      f"inner MRR {best[0]:.4f}", flush=True)
            if args.inner_only:
                continue
            per = defaultdict(list)                  # (method, sample) -> list of window_row (one per seed)
            for name, m in models.items():
                for seed in out_seeds:
                    s, loss = m.scores(tr, te_a, chosen[name], seed)
                    train_rows.append({"split": split, "method": name, "outer_fold": fold_id, "seed": seed,
                                       "layers": chosen[name]["layers"], "weight_decay": chosen[name]["weight_decay"],
                                       "n_parameters": G.n_parameters(m.X(tr).shape[2],c["models"]["budget"]["hidden"],
                                                                      chosen[name]["layers"]),
                                       "final_train_loss": f"{loss:.6f}"})
                    for j, i in enumerate(te_a):
                        w = window_row(s[j], data.target[i], amb[i], kinds)
                        per[(name, int(i))].append(w)
                        sample_rows.append(sample_row(split, name, fold_id, seed, i, data, w, s[j]))
            prior = G.kind_prior(kinds, data.target[tr[data.active[tr] == 1]])
            for i in te_a:
                w = window_row(prior, data.target[i], amb[i], kinds)
                per[("K0_kind", int(i))].append(w)
                sample_rows.append(sample_row(split, "K0_kind", fold_id, "", i, data, w, prior))
            for name, rows in (("B3_GB", b3), (REF, tomo)):
                got = {k[1] for k in rows if k[0] == fold_id}
                if got != {int(i) for i in te_a}:
                    raise SystemExit(f"{split} fold {fold_id}: v2 {name} windows differ from the test windows")
                for i in te_a:
                    r = rows[(fold_id, int(i))]
                    s = np.array([float(r[f"s_{n}"]) for n in data.candidates])
                    if int(r["rank"]) != BM.pessimistic_rank(s, data.target[i]):
                        raise SystemExit(f"{split}: v2 {name} rank does not recompute")
                    per[(name, int(i))].append(window_row(s, data.target[i], amb[i], kinds))
            for (name, i), ws in sorted(per.items(), key=lambda kv: (kv[0][0], kv[0][1])):
                ak = {kinds[x] for x in amb[i]}
                keys = ["all_active", f"kind_{G.KINDS[kinds[data.target[i]]]}",
                        "ambiguous" if len(amb[i]) > 1 else "unambiguous"]
                if 1 in ak and 2 in ak:
                    keys.append("mixed_host_link")
                if family[data.exp[i]] in fam_absent:
                    keys.append("family_absent")
                win_rows.append({"split": split, "method": name, "outer_fold": fold_id, "sample_index": i,
                                 "experiment_id": data.exp[i], "family": family[data.exp[i]],
                                 "target": data.candidates[data.target[i]], "target_kind": G.KINDS[kinds[data.target[i]]],
                                 "structural_set": "|".join(data.candidates[x] for x in sorted(amb[i])),
                                 "breakouts": "|".join(keys), "seeds": len(ws),
                                 **{k: float(np.mean([w[k] for w in ws])) for k in
                                    ("top1", "top3", "rr", "set_hit", "kind_hit", "top_is_link")},
                                 "per_seed_rank": "|".join(str(w["rank"]) for w in ws)})
    if args.inner_only:
        dev = ROOT / "data" / "interim" / "p4_dev"
        L.R.write_csv(dev / "inner_selection_gnn_v3.csv", list(sel_rows[0]), sel_rows)
        print(f"inner-only: no outer test window was scored -> {dev / 'inner_selection_gnn_v3.csv'}")
        return
    raw = (sel_rows, sample_rows, win_rows, train_rows, leak, counts, out_seeds, time.time() - t0)
    RAW.parent.mkdir(parents=True, exist_ok=True)
    RAW.write_bytes(pickle.dumps(raw))                  # checkpoint: --from-raw redoes only the aggregation
    write_outputs(c, L, data, args, *raw)


def sample_row(split, name, fold_id, seed, i, data, w, s):
    r = {"split": split, "method": name, "outer_fold": fold_id, "seed": seed, "sample_index": int(i),
         "experiment_id": data.exp[i], "window_id": data.samples[i]["window_id"],
         "target": data.candidates[data.target[i]], "rank": w["rank"],
         "top_set": "|".join(data.candidates[x] for x in w["top"])}
    for c_, n in enumerate(data.candidates):
        r[f"s_{n}"] = round(float(s[c_]), BM.ROUND)
    return r


# ------------------------------------------------------------------------------------------ aggregation
def fold_metrics(win_rows, sample_rows):
    seed_ranks = defaultdict(list)          # (split, method, fold, sample) -> per-seed (rank) via sample rows
    for r in sample_rows:
        if r["method"] in LEARNED:
            seed_ranks[(r["split"], r["method"], r["outer_fold"], r["seed"])].append((r["sample_index"], r["rank"]))
    groups = defaultdict(list)
    for w in win_rows:
        for b in w["breakouts"].split("|"):
            groups[(w["split"], w["method"], w["outer_fold"], b)].append(w)
    out = []
    for (split, method, fold, b), ws in sorted(groups.items()):
        row = {"split": split, "method": method, "outer_fold": fold, "breakout": b, "n": len(ws),
               **{k: float(np.mean([w[k] for w in ws])) for k in ("top1", "top3", "rr", "set_hit", "kind_hit", "top_is_link")}}
        row["mrr"] = row.pop("rr")
        if method in LEARNED:
            idx = {w["sample_index"] for w in ws}
            per_seed = []
            for (s2, m2, f2, seed), lst in seed_ranks.items():
                if (s2, m2, f2) == (split, method, fold):
                    rk = [rank for i, rank in lst if i in idx]
                    per_seed.append((np.mean([x == 1 for x in rk]), np.mean([1 / x for x in rk])))
            row["top1_seed_std"] = float(np.std([p[0] for p in per_seed]))
            row["mrr_seed_std"] = float(np.std([p[1] for p in per_seed]))
        else:
            row["top1_seed_std"] = row["mrr_seed_std"] = ""
        out.append(row)
    return out


def paired(win_rows):
    by = {(w["split"], w["method"], w["outer_fold"], w["sample_index"]): w for w in win_rows}
    groups = defaultdict(list)
    for w in win_rows:
        if w["method"] == "GCN":
            for b in w["breakouts"].split("|"):
                groups[(w["split"], w["outer_fold"], b)].append(w)
    out = []
    for (split, fold, b), ws in sorted(groups.items()):
        for other in ("MLP_local", "B3_GB", "K0_kind"):
            o = [by[(split, other, fold, w["sample_index"])] for w in ws]
            d1 = [a["top1"] - x["top1"] for a, x in zip(ws, o)]
            dr = [a["rr"] - x["rr"] for a, x in zip(ws, o)]
            out.append({"split": split, "outer_fold": fold, "breakout": b, "other": other, "n": len(ws),
                        "d_top1": float(np.mean(d1)), "d_mrr": float(np.mean(dr)),
                        "rr_better": sum(x > 1e-12 for x in dr), "rr_equal": sum(abs(x) <= 1e-12 for x in dr),
                        "rr_worse": sum(x < -1e-12 for x in dr)})
    return out


def write_outputs(c, L, data, args, sel_rows, sample_rows, win_rows, train_rows, leak, counts, out_seeds, seconds):
    fm = fold_metrics(win_rows, sample_rows)
    pr = paired(win_rows)
    OUT.mkdir(parents=True, exist_ok=True)
    fmt = lambda v: f"{v:.6f}" if isinstance(v, float) else v  # noqa: E731
    L.R.write_csv(OUT / "per_sample_scores.csv", list(sample_rows[0]), sample_rows)
    L.R.write_csv(OUT / "window_metrics.csv", list(win_rows[0]), [{k: fmt(v) for k, v in r.items()} for r in win_rows])
    L.R.write_csv(OUT / "fold_metrics.csv", list(fm[0]), [{k: fmt(v) for k, v in r.items()} for r in fm])
    L.R.write_csv(OUT / "paired.csv", list(pr[0]), [{k: fmt(v) for k, v in r.items()} for r in pr])
    L.R.write_csv(OUT / "selection.csv", list(sel_rows[0]), sel_rows)
    L.R.write_csv(OUT / "training.csv", list(train_rows[0]), train_rows)
    (OUT / "RESULTS.md").write_text(report(fm, pr, counts, sel_rows), encoding="utf-8", newline="\n")
    import torch
    import sklearn
    manifest = {
        "contract": c["contract"], "contract_sha256": sha256(CONTRACT_PATH), "contract_doc_sha256": sha256(DOC_PATH),
        "splits": list(args.split or SPLITS), "profile": c["profile"]["name"],
        "frozen_baselines": c["frozen_baselines"],
        "inputs": {"G1+G2 export manifest": sha256(Path(data.dir) / "manifest.json"),
                   "G1+G2 labels manifest": sha256(Path(data.dir) / "labels" / "labels_manifest.json"),
                   "splits.csv": sha256(ROOT / "data/splits/small_dataset_v2/splits.csv"),
                   "S3_grouped_G1G2 splits.csv": sha256(ROOT / "data/splits/small_dataset_v2/S3_grouped_G1G2/splits.csv"),
                   **{f: sha256(L.EVAL / f) for f in ("inner_validation.csv", "experiment_eval.csv", "eval_manifest.json")},
                   **{f"v2 {s} per_sample_scores.csv": sha256(V2_OUT / s / "per_sample_scores.csv") for s in SPLITS}},
        "code": {rel: sha256(ROOT / rel) for rel in CODE + ("scripts/run_p4_location.py", "scripts/run_p4_baselines.py")},
        "environment": {"python": platform.python_version(), "numpy": np.__version__, "torch": torch.__version__,
                        "scikit-learn": sklearn.__version__},
        "seeds": c["seeds"], "runtime_seconds": round(seconds),
        "fold_counts": counts, "leak_checks": leak,
        "files": {p.name: sha256(p) for p in sorted(OUT.iterdir()) if p.name != "run_manifest.json"},
    }
    (OUT / "run_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"results -> {OUT}")


# ------------------------------------------------------------------------------------------ report
def report(fm, pr, counts, sel_rows):
    idx = {(r["split"], r["method"], r["outer_fold"], r["breakout"]): r for r in fm}
    folds = sorted({r["outer_fold"] for r in fm})
    f3 = lambda x: f"{x:.3f}"  # noqa: E731

    def cell(r, extra=""):
        if r is None:
            return "-"
        s = f"{f3(r['top1'])} / {f3(r['top3'])} / {f3(r['mrr'])}"
        if r["method"] in LEARNED:
            s += f" (±{r['top1_seed_std']:.3f})"
        return s + extra

    L = ["# P4 GNN benchmark v3: SMALL, recorded G1+G2", "",
         "Contract `p4-gnn-v3` (`configs/p4_gnn_small.json`, `docs/graph_ai/P4_GNN_PROTOCOL.md`). Exact Top-1 / Top-3 / MRR "
         "on active test windows, pessimistic ties. GCN and MLP_local: mean over 5 outer seeds, (± seed std of Top-1). "
         "B3_GB and B2_tomography: frozen v2 rows. K0_kind: all candidates of one kind tie, so its exact Top-1 is 0 by "
         "construction. Generated by `scripts/run_p4_gnn.py`.", ""]
    for split in SPLITS:
        if not any(r["split"] == split for r in fm):
            continue
        L += [f"## `{split}`", "", "### All active windows, by fold", "",
              "| method | " + " | ".join(f"fold {f}" for f in folds) + " | mean ± std over folds (Top-1 / MRR) |",
              "|---|" + "---|" * (len(folds) + 1)]
        for m in METHODS:
            rs = [idx.get((split, m, f, "all_active")) for f in folds]
            t1 = BM.mean_std([r["top1"] for r in rs if r])
            mr = BM.mean_std([r["mrr"] for r in rs if r])
            L.append(f"| {m} | " + " | ".join(cell(r) for r in rs) + f" | {t1[0]:.3f} ± {t1[1]:.3f} / {mr[0]:.3f} ± {mr[1]:.3f} |")
        L += ["", "### Breakouts (Top-1 / Top-3 / MRR · kind hit · n)", "",
              "| breakout | method | " + " | ".join(f"fold {f}" for f in folds) + " |", "|---|---|" + "---|" * len(folds)]
        for b in BREAKOUTS[1:]:
            if not any(idx.get((split, "GCN", f, b)) for f in folds):
                continue
            for m in METHODS:
                cells = []
                for f in folds:
                    r = idx.get((split, m, f, b))
                    extra = "" if r is None else f" · {f3(r['kind_hit'])} · n {r['n']}"
                    if r is not None and b == "mixed_host_link":
                        extra += f" · link on top {f3(r['top_is_link'])}"
                    cells.append(cell(r, extra))
                L.append(f"| {b} | {m} | " + " | ".join(cells) + " |")
        L += ["", "### Paired differences on the same windows: GCN − other (ΔTop-1 / ΔMRR, windows RR better/equal/worse)", "",
              "| breakout | other | " + " | ".join(f"fold {f}" for f in folds) + " |", "|---|---|" + "---|" * len(folds)]
        pidx = {(r["split"], r["outer_fold"], r["breakout"], r["other"]): r for r in pr}
        for b in ("all_active", "mixed_host_link", "kind_host", "kind_link", "kind_switch", "family_absent"):
            for o in ("MLP_local", "B3_GB", "K0_kind"):
                rs = [pidx.get((split, f, b, o)) for f in folds]
                if not any(rs):
                    continue
                L.append(f"| {b} | {o} | " + " | ".join(
                    "-" if r is None else f"{r['d_top1']:+.3f} / {r['d_mrr']:+.3f} ({r['rr_better']}/{r['rr_equal']}/{r['rr_worse']})"
                    for r in rs) + " |")
        L += ["", f"### Pair-level reference (`pair_G1`, different input, never ranked): {REF}", "",
              "| " + " | ".join(f"fold {f}" for f in folds) + " |", "|" + "---|" * len(folds),
              "| " + " | ".join(cell(idx.get((split, REF, f, "all_active"))) for f in folds) + " |", ""]
        L += ["### Selected configurations (inner MRR, seed mean)", "", "| method | " + " | ".join(f"fold {f}" for f in folds) + " |",
              "|---|" + "---|" * len(folds)]
        for m in LEARNED:
            ss = {r["outer_fold"]: r for r in sel_rows if r["split"] == split and r["method"] == m and r["selected"] == 1}
            L.append(f"| {m} | " + " | ".join(f"L={ss[f]['layers']}, wd={ss[f]['weight_decay']} ({ss[f]['inner_mrr_seed_mean']})"
                                              for f in folds) + " |")
        L.append("")
    L += ["## Fold counts", "", "| split/fold | train / test exps | train / test active | test targets | test target kinds | families absent from train |",
          "|---|---|---|---|---|---|"]
    for k, v in counts.items():
        L.append(f"| {k} | {v['train_experiments']} / {v['test_experiments']} | {v['train_active']} / {v['test_active']} | "
                 f"{', '.join(v['test_targets'])} | {', '.join(f'{a} {b}' for a, b in sorted(v['test_target_kinds'].items()))} | "
                 f"{', '.join(v['families_absent_from_train']) or '-'} |")
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", choices=SPLITS, action="append")
    ap.add_argument("--inner-only", action="store_true", help="select on inner folds only; never touch outer test")
    ap.add_argument("--from-raw", action="store_true", help="rebuild the outputs from the last run's checkpoint")
    args = ap.parse_args()
    if args.from_raw:
        c, L, v1 = load()
        write_outputs(c, L, L.R.Data("G1+G2", v1), args, *pickle.loads(RAW.read_bytes()))
        return
    run(args)


if __name__ == "__main__":
    main()
