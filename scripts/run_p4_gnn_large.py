#!/usr/bin/env python3
"""LARGE within-topology benchmark, contract p4-gnn-v4-large: GCN vs local MLP vs B3_GB vs K0_kind on recorded G1+G2.

    python scripts/run_p4_gnn_large.py --workers 8        # the benchmark run (resumes from job checkpoints)
    python scripts/run_p4_gnn_large.py --from-checkpoints # rebuild outputs from finished jobs only

Protocol: docs/graph_ai/P4_GNN_LARGE_PROTOCOL.md, configs/p4_gnn_large.json. The GCN, local MLP, node
input and kind prior are src/smartmall/gnn.py as frozen by SMALL v3; B3_GB and the export loader are
the frozen v1 runner, imported with its data paths pointed at LARGE. SMALL results are never written.

Jobs (split, outer fold, method) run in worker processes; each finished job is checkpointed in
data/interim/p4_dev/gnn_v4_large/. Output, deterministic, in data/results/p4_gnn_v4_large/dataset-large-phase4c-final/:
    per_sample_scores.csv, window_metrics.csv, fold_metrics.csv, paired.csv, per_target.csv,
    ablation_pps.csv, selection.csv, training.csv, run_manifest.json, RESULTS.md
"""
import argparse
import copy
import csv
import hashlib
import importlib.util
import json
import multiprocessing as mp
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

CONTRACT_PATH = ROOT / "configs" / "p4_gnn_large.json"
DOC_PATH = ROOT / "docs" / "graph_ai" / "P4_GNN_LARGE_PROTOCOL.md"
DS = "dataset-large-phase4c-final"
OUT = ROOT / "data" / "results" / "p4_gnn_v4_large" / DS
CKPT = ROOT / "data" / "interim" / "p4_dev" / "gnn_v4_large"
SPLITS = ("S1_repetition", "S3_location", "S3_grouped_G1G2")
LEARNED = ("GCN", "MLP_local")
JOB_METHODS = ("GCN", "MLP_local", "B3_GB")
REF = "B2_tomography"
PPS = {"end": ("rx_pps", "tx_pps"), "link": ("end_pps_min", "end_pps_max")}
CHECK_TARGETS = {"L1_link_failure": ("LINK_FAILURE", "L1"), "L10_link_failure": ("LINK_FAILURE", "L10"),
                 "L40_link_failure": ("LINK_FAILURE", "L40")}
EXTRA_BREAKOUTS = ("ping_missed_rate_flagged", "rules_missed_pps_silenced") + tuple(CHECK_TARGETS)
CODE = ("scripts/run_p4_gnn_large.py", "src/smartmall/gnn.py", "src/smartmall/benchmark.py", "src/smartmall/tomography.py",
        "scripts/run_p4_baselines.py", "scripts/run_p4_gnn.py")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_csv(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def import_file(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------------------------------ contract
def check_pins(c):
    s = c["frozen_small_v3"]
    for rel, h in ((s["config"], s["config_sha256"]), ("docs/graph_ai/P4_GNN_PROTOCOL.md", s["document_sha256"]),
                   (s["runner"], s["runner_sha256"]), (s["models"], s["models_sha256"]),
                   (s["run_manifest"], s["run_manifest_sha256"]), *[(k, v) for k, v in c["frozen_v1_code"].items() if k != "use"]):
        if sha256(ROOT / rel) != h:
            raise SystemExit(f"{rel} differs from the frozen file pinned in {CONTRACT_PATH.name}")
    v3_out = ROOT / s["run_manifest"]
    for name, h in json.loads(v3_out.read_text(encoding="utf-8"))["files"].items():
        if sha256(v3_out.parent / name) != h:
            raise SystemExit(f"frozen SMALL v3 result {name} changed")


def load_v1(c):
    R = import_file("run_p4_baselines", "scripts/run_p4_baselines.py")
    R.DATASET = ROOT / "data" / "processed" / DS                       # module object only; the file is not edited
    R.EVAL = ROOT / "data" / "eval_meta" / DS
    v1 = json.loads((ROOT / "configs" / "p4_baselines_small_S1.json").read_text(encoding="utf-8"))
    v1 = copy.deepcopy(v1)
    v1["profiles"]["G1+G2"]["export"] = c["profile"]["export"]
    return R, v1


def split_manifest(dataset, split):
    base = ROOT / "data" / "splits" / dataset
    return base / "S3_grouped_G1G2" / "splits.csv" if split == "S3_grouped_G1G2" else base / "splits.csv"


def folds(data, split, dataset):
    """v2 folds() with the dataset as a parameter (outer test folds, inner folds, partition checks)."""
    rows = [r for r in read_csv(split_manifest(dataset, split)) if r["split"] == split]
    test_fold = {r["experiment_id"]: r["fold"] for r in rows if r["role"] == "test"}
    if sorted(test_fold) != sorted(set(data.exp.tolist())):
        raise SystemExit(f"{split}: test folds do not cover every exported experiment once")
    inner = defaultdict(lambda: defaultdict(lambda: {"inner_train": set(), "inner_val": set()}))
    modes = defaultdict(Counter)
    for r in read_csv(ROOT / "data" / "eval_meta" / dataset / "inner_validation.csv"):
        if r["split"] == split:
            inner[r["outer_fold"]][r["inner_fold"]][r["role"]].add(r["experiment_id"])
            if r["role"] == "inner_val":
                modes[r["outer_fold"]][r["mode"]] += 1
    out = {}
    for f in sorted(set(test_fold.values()), key=lambda x: (len(x), x)):
        test_exps = {e for e, x in test_fold.items() if x == f}
        train_exps = set(test_fold) - test_exps
        inn, val_union = [], []
        for k in sorted(inner[f]):
            tr_e, va_e = inner[f][k]["inner_train"], inner[f][k]["inner_val"]
            if (tr_e | va_e) != train_exps or tr_e & va_e:
                raise SystemExit(f"{split} inner fold {f}/{k} is not a split of the outer-training experiments")
            val_union += sorted(va_e)
            inn.append((k, np.nonzero(np.isin(data.exp, sorted(tr_e)))[0],
                        np.nonzero(np.isin(data.exp, sorted(va_e)))[0], len(tr_e), len(va_e)))
        if sorted(val_union) != sorted(train_exps):
            raise SystemExit(f"{split}: inner validation of outer fold {f} does not cover the training experiments once")
        out[f] = {"train": np.nonzero(np.isin(data.exp, sorted(train_exps)))[0],
                  "test": np.nonzero(np.isin(data.exp, sorted(test_exps)))[0],
                  "inner": inn, "n_train_exps": len(train_exps), "n_test_exps": len(test_exps),
                  "inner_modes": dict(sorted(modes[f].items()))}
    return out


def ablate_pps(data):
    """Copy of the export with packet-rate inputs unobserved (value 0, mask 0) in every sample."""
    d = copy.copy(data)
    d.D, d.MD, d.V = dict(data.D), dict(data.MD), dict(data.V)
    for k, cols in PPS.items():
        idx = [data.names[k].index(n) for n in cols]
        d.D[k], d.MD[k] = data.D[k].copy(), data.MD[k].copy()
        d.D[k][..., idx] = 0.0
        d.MD[k][..., idx] = False
        d.V[k] = np.where(d.MD[k], d.D[k], 0.0)
    return d


# ------------------------------------------------------------------------------------------ workers
_S = {}


def _init():
    c = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    R, v1 = load_v1(c)
    data = R.Data("G1+G2", v1)
    _S.update(c=c, R=R, v1=v1, data=data, nopps=ablate_pps(data),
              A=G.incidence_adjacency(np.load(Path(data.dir) / "graph" / "edge_index.npy"), len(data.candidates)),
              folds={s: folds(data, s, DS) for s in SPLITS}, x={})


def _X(d, fit_idx, tag):
    key = (tag, hashlib.sha256(np.asarray(fit_idx).tobytes()).hexdigest())
    if key not in _S["x"]:
        _S["x"][key] = G.node_tensor(d.D, d.MD, d.node_kind, d.iface_dev, d.iface_link, fit_idx)
    return _S["x"][key]


def _fit(name, d, tag, tr, te, params, seed):
    P = _S["A"] if name == "GCN" else np.eye(len(d.candidates))
    X = _X(d, tr, tag)
    tr_a = tr[d.active[tr] == 1]
    return G.fit_predict(X[tr_a], d.target[tr_a], X[te], P, params, _S["c"]["_budget"], seed)


def job(spec):
    split, fold_id, name = spec
    path = CKPT / f"{split}__{fold_id}__{name}.pkl"
    key = sha256(CONTRACT_PATH)
    if path.is_file():
        res = pickle.loads(path.read_bytes())
        if res["contract_sha256"] == key:
            return res
    if not _S:
        _init_worker()
    c, R, data, nopps = _S["c"], _S["R"], _S["data"], _S["nopps"]
    fold = _S["folds"][split][fold_id]
    tr, te = fold["train"], fold["test"]
    te_a = te[data.active[te] == 1]
    t0 = time.time()
    res = {"contract_sha256": key, "split": split, "fold": fold_id, "method": name, "te_a": te_a,
           "scores": {}, "nopps": {}, "loss": {}, "sel": []}
    if name in LEARNED:
        best = None
        for params in [{"layers": a, "weight_decay": b} for a in c["_grid"]["layers"] for b in c["_grid"]["weight_decay"]]:
            vals = []
            for seed in c["_sel_seeds"]:
                ranks = []
                for _k, itr, iva, _a, _b in fold["inner"]:
                    va = iva[data.active[iva] == 1]
                    s, _l = _fit(name, data, "full", itr, va, params, seed)
                    ranks += [BM.pessimistic_rank(r, t) for r, t in zip(s, data.target[va])]
                vals.append(BM.localization_summary(ranks)["mrr"])
            score = float(np.mean(vals))
            res["sel"].append({"split": split, "method": name, "outer_fold": fold_id, "layers": params["layers"],
                               "weight_decay": params["weight_decay"], "inner_mrr_seed_mean": f"{score:.6f}", "selected": 0})
            if best is None or score > best[0]:
                best = (score, params, len(res["sel"]) - 1)
        res["sel"][best[2]]["selected"] = 1
        res["params"] = best[1]
        for seed in c["_outer_seeds"]:
            res["scores"][seed], res["loss"][seed] = _fit(name, data, "full", tr, te_a, best[1], seed)
            res["nopps"][seed], _l = _fit(name, nopps, "nopps", tr, te_a, best[1], seed)
    else:
        spec_gb = c["_b3_grid"]
        m = R.B3(data, "GB", spec_gb, c["_seed"])
        sel = R.select(m, data, fold)
        res["params"] = sel["loc"]["params"]
        res["sel"].append({"split": split, "method": name, "outer_fold": fold_id,
                           "params": json.dumps(sel["loc"]["params"], sort_keys=True),
                           "inner_mrr": f"{sel['loc']['inner_score']:.6f}", "configs": sel["loc"]["configs"]})
        res["scores"][""] = m.loc(tr, te_a, sel["loc"]["params"])
        res["nopps"][""] = R.B3(nopps, "GB", spec_gb, c["_seed"]).loc(tr, te_a, sel["loc"]["params"])
    res["seconds"] = round(time.time() - t0)
    CKPT.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pickle.dumps(res))
    return res


def prepare_contract():
    """Runtime settings derived from the v4 and v3 contracts (stored under _keys in worker state)."""
    c = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    v3 = json.loads((ROOT / c["frozen_small_v3"]["config"]).read_text(encoding="utf-8"))
    v1 = json.loads((ROOT / "configs" / "p4_baselines_small_S1.json").read_text(encoding="utf-8"))
    return {"_budget": v3["models"]["budget"], "_grid": v3["models"]["grid"], "_sel_seeds": [0],
            "_outer_seeds": v3["seeds"]["outer"], "_b3_grid": v1["methods"]["B3_local"]["models"]["GB"], "_seed": v1["seed"]}


def _init_worker():
    _init()
    _S["c"].update(prepare_contract())


# ------------------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--workers", type=int, default=max(1, mp.cpu_count() - 1))
    ap.add_argument("--from-checkpoints", action="store_true")
    args = ap.parse_args()
    raw = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    check_pins(raw)
    _init_worker()
    c, data = _S["c"], _S["data"]
    specs = [(s, f, m) for m in JOB_METHODS for s in SPLITS for f in _S["folds"][s]]
    t0 = time.time()
    results = []
    if args.from_checkpoints:
        results = [pickle.loads((CKPT / f"{s}__{f}__{m}.pkl").read_bytes()) for s, f, m in specs]
    else:
        with mp.Pool(args.workers, initializer=_init_worker) as pool:
            for r in pool.imap_unordered(job, specs):
                results.append(r)
                print(f"[{time.time() - t0:6.0f}s] {len(results):2}/{len(specs)} {r['split']:16} fold {r['fold']} "
                      f"{r['method']:9} {r['params']} ({r['seconds']}s)", flush=True)
    order = {s: k for k, s in enumerate(specs)}
    results.sort(key=lambda r: order[(r["split"], r["fold"], r["method"])])
    assemble(c, data, results, time.time() - t0)
    if json.loads(CONTRACT_PATH.read_text(encoding="utf-8")) != raw:
        raise SystemExit("contract changed during the run")
    check_pins(raw)


def assemble(c, data, results, seconds):
    G3 = import_file("run_p4_gnn", "scripts/run_p4_gnn.py")
    R = _S["R"]
    kinds = data.node_kind
    exps = {e["experiment_id"]: e for e in read_csv(R.DATASET / "experiments.csv")}
    family = {e: x["fault_family"] for e, x in exps.items()}
    amb = data.ambiguity_sets(c["profile"]["ambiguity_set"])
    se1 = read_csv(R.EVAL / "sample_eval_G1.csv")
    se12 = read_csv(R.EVAL / "sample_eval_G1G2.csv")
    if [(r["experiment_id"], r["window_id"]) for r in se1] != [(s["experiment_id"], s["window_id"]) for s in data.samples]:
        raise SystemExit("sample_eval_G1 rows do not align with the export samples")
    ping_missed_rate = np.array([int(a["observable_marginal"]) == 0 and int(b["g2_rate"]) == 1 for a, b in zip(se1, se12)])
    rules_missed_pps = np.array([int(b["observable_marginal"]) == 0 and int(b["pps_silenced_interfaces"]) > 0 for b in se12])
    res = {(r["split"], r["fold"], r["method"]): r for r in results}
    sel_rows = [x for r in results if r["method"] in LEARNED for x in r["sel"]]
    b3_sel = [x for r in results if r["method"] == "B3_GB" for x in r["sel"]]
    sample_rows, win_rows, abl_rows, train_rows, leak, counts = [], [], [], [], [], {}
    for split in SPLITS:
        for fold_id, fold in _S["folds"][split].items():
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
                                            "test_target_kinds": dict(Counter(G.KINDS[kinds[t]] for t in data.target[te_a])),
                                            "inner_val_modes": fold["inner_modes"]}
            per, per_abl = defaultdict(list), defaultdict(list)
            for name in JOB_METHODS:
                r = res[(split, fold_id, name)]
                if not np.array_equal(r["te_a"], te_a):
                    raise SystemExit(f"{split} fold {fold_id} {name}: test windows differ")
                for seed, s in r["scores"].items():
                    if name in LEARNED:
                        train_rows.append({"split": split, "method": name, "outer_fold": fold_id, "seed": seed,
                                           "layers": r["params"]["layers"], "weight_decay": r["params"]["weight_decay"],
                                           "n_parameters": G.n_parameters(39, c["_budget"]["hidden"], r["params"]["layers"]),
                                           "final_train_loss": f"{r['loss'][seed]:.6f}", "job_seconds": r["seconds"]})
                    for j, i in enumerate(te_a):
                        w = G3.window_row(s[j], data.target[i], amb[i], kinds)
                        per[(name, int(i))].append(w)
                        sample_rows.append(G3.sample_row(split, name, fold_id, seed, i, data, w, s[j]))
                    s2 = r["nopps"][seed]
                    for j, i in enumerate(te_a):
                        per_abl[(name, int(i))].append(G3.window_row(s2[j], data.target[i], amb[i], kinds))
            prior = G.kind_prior(kinds, data.target[tr[data.active[tr] == 1]])
            for i in te_a:
                w = G3.window_row(prior, data.target[i], amb[i], kinds)
                per[("K0_kind", int(i))].append(w)
                sample_rows.append(G3.sample_row(split, "K0_kind", fold_id, "", i, data, w, prior))
            for store, out, suffix in ((per, win_rows, ""), (per_abl, abl_rows, "_nopps")):
                for (name, i), ws in sorted(store.items(), key=lambda kv: kv[0]):
                    keys = breakout_keys(i, data, amb, kinds, family, fam_absent, ping_missed_rate, rules_missed_pps)
                    out.append({"split": split, "method": name + suffix, "outer_fold": fold_id, "sample_index": i,
                                "experiment_id": data.exp[i], "family": family[data.exp[i]],
                                "target": data.candidates[data.target[i]], "target_kind": G.KINDS[kinds[data.target[i]]],
                                "structural_set": "|".join(data.candidates[x] for x in sorted(amb[i])),
                                "breakouts": "|".join(keys), "seeds": len(ws),
                                **{k: float(np.mean([w[k] for w in ws])) for k in
                                   ("top1", "top3", "rr", "set_hit", "kind_hit", "top_is_link")},
                                "per_seed_rank": "|".join(str(w["rank"]) for w in ws)})
    write_outputs(c, G3, data, sel_rows, b3_sel, sample_rows, win_rows, abl_rows, train_rows, leak, counts, seconds)


def breakout_keys(i, data, amb, kinds, family, fam_absent, ping_missed_rate, rules_missed_pps):
    ak = {kinds[x] for x in amb[i]}
    keys = ["all_active", f"kind_{G.KINDS[kinds[data.target[i]]]}", "ambiguous" if len(amb[i]) > 1 else "unambiguous"]
    if 1 in ak and 2 in ak:
        keys.append("mixed_host_link")
    if family[data.exp[i]] in fam_absent:
        keys.append("family_absent")
    if ping_missed_rate[i]:
        keys.append("ping_missed_rate_flagged")
    if rules_missed_pps[i]:
        keys.append("rules_missed_pps_silenced")
    for k, (fam, tgt) in CHECK_TARGETS.items():
        if family[data.exp[i]] == fam and data.candidates[data.target[i]] == tgt:
            keys.append(k)
    return keys


# ------------------------------------------------------------------------------------------ outputs
def per_target(win_rows):
    g = defaultdict(list)
    for w in win_rows:
        g[(w["split"], w["method"], w["family"], w["target"], w["target_kind"])].append(w)
    return [{"split": s, "method": m, "family": f, "target": t, "target_kind": k, "n": len(ws),
             **{x: float(np.mean([w[x] for w in ws])) for x in ("top1", "top3", "rr", "set_hit", "kind_hit")}}
            for (s, m, f, t, k), ws in sorted(g.items())]


def write_outputs(c, G3, data, sel_rows, b3_sel, sample_rows, win_rows, abl_rows, train_rows, leak, counts, seconds):
    fm = G3.fold_metrics(win_rows, sample_rows)
    pr = G3.paired(win_rows)
    abl = G3.fold_metrics(abl_rows, [])
    pt = per_target(win_rows)
    OUT.mkdir(parents=True, exist_ok=True)
    fmt = lambda v: f"{v:.6f}" if isinstance(v, float) else v  # noqa: E731
    for name, rows in (("per_sample_scores.csv", sample_rows), ("window_metrics.csv", win_rows), ("fold_metrics.csv", fm),
                       ("paired.csv", pr), ("per_target.csv", pt), ("ablation_pps.csv", abl), ("selection.csv", sel_rows),
                       ("selection_B3_GB.csv", b3_sel), ("training.csv", train_rows)):
        G3_write(OUT / name, rows, fmt)
    (OUT / "RESULTS.md").write_text(report(G3, fm, pr, abl, pt, sample_rows, counts, sel_rows, b3_sel, data),
                                    encoding="utf-8", newline="\n")
    import sklearn
    import torch
    manifest = {
        "contract": c["contract"], "contract_sha256": sha256(CONTRACT_PATH), "contract_doc_sha256": sha256(DOC_PATH),
        "dataset": DS, "splits": list(SPLITS), "profile": c["profile"]["name"], "frozen_small_v3": c["frozen_small_v3"],
        "selection_seeds": c["_sel_seeds"], "outer_seeds": c["_outer_seeds"],
        "inputs": {"G1+G2 export manifest": sha256(Path(data.dir) / "manifest.json"),
                   "G1+G2 labels manifest": sha256(Path(data.dir) / "labels" / "labels_manifest.json"),
                   **{f"{s} split manifest": sha256(split_manifest(DS, s)) for s in SPLITS},
                   **{f: sha256(ROOT / "data" / "eval_meta" / DS / f) for f in
                      ("inner_validation.csv", "experiment_eval.csv", "sample_eval_G1.csv", "sample_eval_G1G2.csv", "eval_manifest.json")},
                   **{f: sha256(ROOT / "data" / "processed" / DS / f) for f in ("experiments.csv", "pair_window.csv", "graph_schema.json")}},
        "code": {rel: sha256(ROOT / rel) for rel in CODE},
        "environment": {"python": platform.python_version(), "numpy": np.__version__, "torch": torch.__version__,
                        "scikit-learn": sklearn.__version__},
        "wall_seconds_this_invocation": round(seconds), "fold_counts": counts, "leak_checks": leak,
        "files": {p.name: sha256(p) for p in sorted(OUT.iterdir()) if p.name != "run_manifest.json"},
    }
    (OUT / "run_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"results -> {OUT}")


def G3_write(path, rows, fmt):
    fields = list(rows[0])
    for r in rows:
        fields += [k for k in r if k not in fields]
    with path.open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=fields, lineterminator="\n", restval="")
        w.writeheader()
        w.writerows({k: fmt(v) for k, v in r.items()} for r in rows)


def report(G3, fm, pr, abl, pt, sample_rows, counts, sel_rows, b3_sel, data):
    G3.BREAKOUTS = G3.BREAKOUTS + EXTRA_BREAKOUTS
    base = G3.report(fm, pr, counts, sel_rows).split("\n")
    head = ["# P4 GNN benchmark v4: LARGE within-topology, recorded G1+G2", "",
            "Contract `p4-gnn-v4-large` (`configs/p4_gnn_large.json`, `docs/graph_ai/P4_GNN_LARGE_PROTOCOL.md`). Exact Top-1 / "
            "Top-3 / MRR on active test windows, 78 candidates, pessimistic ties. No pair-level reference: the frozen tomography code needs a tree topology and LARGE has cycles. GCN and MLP_local: mean over 5 outer seeds "
            "(± seed std of Top-1), selected on inner folds with seed 0. B3_GB: frozen v1 implementation run on LARGE. K0_kind: "
            "every candidate of a kind ties, exact Top-1 = 0 by construction. Generated by `scripts/run_p4_gnn_large.py`.", ""]
    body, skip = [], False
    for x in base[3:]:                                   # drop v3's pair-level reference block (no LARGE tomography)
        if x.startswith("### "):
            skip = x.startswith("### Pair-level reference")
        if not skip:
            body.append(x)
    L = head + body
    pidx = {(r["split"], r["outer_fold"], r["breakout"], r["other"]): r for r in pr}
    folds = sorted({r["outer_fold"] for r in fm}, key=lambda x: (len(x), x))
    L += ["## Paired differences on the extra breakouts: GCN − other (ΔTop-1 / ΔMRR, windows RR better/equal/worse)", ""]
    for split in SPLITS:
        L += [f"### `{split}`", "", "| breakout | other | " + " | ".join(f"fold {f}" for f in folds) + " |",
              "|---|---|" + "---|" * len(folds)]
        for b in EXTRA_BREAKOUTS:
            for o in ("MLP_local", "B3_GB"):
                rs = [pidx.get((split, f, b, o)) for f in folds]
                if any(rs):
                    L.append(f"| {b} | {o} | " + " | ".join(
                        "-" if r is None else f"{r['d_top1']:+.3f} / {r['d_mrr']:+.3f} ({r['rr_better']}/{r['rr_equal']}/{r['rr_worse']})"
                        for r in rs) + " |")
        L.append("")
    aidx = {(r["split"], r["method"], r["outer_fold"], r["breakout"]): r for r in abl}
    fidx = {(r["split"], r["method"], r["outer_fold"], r["breakout"]): r for r in fm}
    L += ["## Packet-rate ablation (diagnostic): full inputs → pps inputs removed, Top-1 / MRR pooled over folds", "",
          "Same selected configuration and seeds, refitted without rx_pps, tx_pps, end_pps_min, end_pps_max. Never a headline number.", "",
          "| split | breakout | " + " | ".join(f"{m} full → no pps" for m in JOB_METHODS) + " |", "|---|---|" + "---|" * len(JOB_METHODS)]
    for split in SPLITS:
        for b in ("all_active", "L10_link_failure", "L40_link_failure", "rules_missed_pps_silenced", "ping_missed_rate_flagged"):
            cells = []
            for m in JOB_METHODS:
                full = [fidx[(split, m, f, b)] for f in folds if (split, m, f, b) in fidx]
                no = [aidx[(split, m + "_nopps", f, b)] for f in folds if (split, m + "_nopps", f, b) in aidx]
                if not full:
                    cells.append("-")
                    continue
                n = sum(r["n"] for r in full)
                pool = lambda rs, k: sum(r[k] * r["n"] for r in rs) / n  # noqa: E731
                cells.append(f"{pool(full, 'top1'):.3f} / {pool(full, 'mrr'):.3f} → {pool(no, 'top1'):.3f} / {pool(no, 'mrr'):.3f} (n {n})")
            if any(x != "-" for x in cells):
                L.append(f"| {split} | {b} | " + " | ".join(cells) + " |")
    L += ["", "## Target checks: L1 (rerouting), L10 and L40 (packet-rate evidence)", "",
          "Per split, pooled over folds. Top candidates: the most frequent top sets over windows (and seeds).", ""]
    ee = {r["experiment_id"]: r for r in read_csv(ROOT / "data" / "eval_meta" / DS / "experiment_eval.csv")}
    exps = {e["experiment_id"]: e for e in read_csv(ROOT / "data" / "processed" / DS / "experiments.csv")}
    for key, (fam, tgt) in CHECK_TARGETS.items():
        ids = [e for e, x in exps.items() if x["fault_family"] == fam and x["fault_target"] == tgt]
        reroute = Counter((ee[e]["predicted_flow_links"], ee[e]["observed_flow_links"]) for e in ids)
        sets = Counter(ee[e]["set_device_G1G2"] for e in ids)
        L += [f"### {fam}:{tgt} ({len(ids)} experiments)", "",
              f"Structural set G1+G2: {'; '.join(f'{s} ×{n}' for s, n in sets.items())}.",
              "Predicted / observed rerouted-flow links: " + "; ".join(f"{p or '-'} / {o or '-'} ×{n}" for (p, o), n in reroute.items()) + ".", "",
              "| split | method | n | Top-1 | Top-3 | MRR | most frequent top sets |", "|---|---|---|---|---|---|---|"]
        tops = defaultdict(Counter)
        for r in sample_rows:
            if r["target"] == tgt and exps[r["experiment_id"]]["fault_family"] == fam:
                tops[(r["split"], r["method"])][r["top_set"]] += 1
        for split in SPLITS:
            for m in ("GCN", "MLP_local", "B3_GB", "K0_kind"):
                rs = [fidx[(split, m, f, key)] for f in folds if (split, m, f, key) in fidx]
                if not rs:
                    continue
                n = sum(r["n"] for r in rs)
                pool = lambda k: sum(r[k] * r["n"] for r in rs) / n  # noqa: E731
                top = ", ".join(f"{t if len(t) < 40 else t[:37] + '...'} ×{c}" for t, c in tops[(split, m)].most_common(3))
                L.append(f"| {split} | {m} | {n} | {pool('top1'):.3f} | {pool('top3'):.3f} | {pool('mrr'):.3f} | {top} |")
        L.append("")
    L += ["## B3_GB selected configurations (inner MRR)", "", "| split | fold | params | inner MRR |", "|---|---|---|---|"]
    for r in sorted(b3_sel, key=lambda r: (r["split"], len(r["outer_fold"]), r["outer_fold"])):
        L.append(f"| {r['split']} | {r['outer_fold']} | {r['params']} | {r['inner_mrr']} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
