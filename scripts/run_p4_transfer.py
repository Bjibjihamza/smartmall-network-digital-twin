#!/usr/bin/env python3
"""SMALL -> LARGE transfer, contract p4-transfer-v5-small-to-large: GCN, local MLP, B3_GB (and K0_kind) on recorded G1+G2.

    python scripts/run_p4_transfer.py

Protocol: docs/graph_ai/P4_TRANSFER_PROTOCOL.md, configs/p4_transfer_small_large.json. Everything is fitted
and selected on SMALL. LARGE inputs are built from a label-free copy of the LARGE export; LARGE labels are
read only after every score exists. The frozen within-LARGE v4 results are read as a separate reference.

Output, deterministic, in data/results/p4_transfer_v5/small_dataset_v2__to__dataset-large-phase4c-final/:
    per_sample_scores.csv, window_metrics.csv, metrics.csv, paired.csv, per_target.csv,
    reference_within_large.csv, selection.csv, training.csv, RESULTS.md, run_manifest.json
"""
import copy
import csv
import hashlib
import importlib.util
import json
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
from smartmall import transfer as T  # noqa: E402

CONTRACT_PATH = ROOT / "configs" / "p4_transfer_small_large.json"
DOC_PATH = ROOT / "docs" / "graph_ai" / "P4_TRANSFER_PROTOCOL.md"
SRC, TGT = "small_dataset_v2", "dataset-large-phase4c-final"
OUT = ROOT / "data" / "results" / "p4_transfer_v5" / f"{SRC}__to__{TGT}"
SPLIT = "SMALL->LARGE"
LEARNED = ("GCN", "MLP_local")
METHODS = ("GCN", "MLP_local", "B3_GB", "K0_kind")
SEL_SPLIT = "S3_grouped_G1G2"
SEL_SEEDS = (0, 1, 2)
DSW3 = "DSW-3"
CODE = ("scripts/run_p4_transfer.py", "src/smartmall/transfer.py", "src/smartmall/gnn.py", "src/smartmall/benchmark.py",
        "scripts/run_p4_baselines.py", "scripts/run_p4_gnn.py", "scripts/run_p4_gnn_large.py")
V4_SPLITS = ("S1_repetition", "S3_location", "S3_grouped_G1G2")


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
    f = c["frozen_inputs"]
    pins = [(f["small_v3"]["config"], f["small_v3"]["config_sha256"]), (f["small_v3"]["models"], f["small_v3"]["models_sha256"]),
            (f["small_v3"]["run_manifest"], f["small_v3"]["run_manifest_sha256"]),
            (f["large_v4"]["config"], f["large_v4"]["config_sha256"]), ("docs/graph_ai/P4_GNN_LARGE_PROTOCOL.md", f["large_v4"]["document_sha256"]),
            (f["large_v4"]["runner"], f["large_v4"]["runner_sha256"]), (f["large_v4"]["run_manifest"], f["large_v4"]["run_manifest_sha256"]),
            *f["v1_code"].items()]
    for rel, h in pins:
        if sha256(ROOT / rel) != h:
            raise SystemExit(f"{rel} differs from the frozen file pinned in {CONTRACT_PATH.name}")
    for key in ("small_v3", "large_v4"):
        man = ROOT / f[key]["run_manifest"]
        for name, h in json.loads(man.read_text(encoding="utf-8"))["files"].items():
            if sha256(man.parent / name) != h:
                raise SystemExit(f"frozen {key} result {name} changed")


def load_data(c):
    v1 = json.loads((ROOT / "configs" / "p4_baselines_small_S1.json").read_text(encoding="utf-8"))
    out = {}
    for role, ds in (("source", SRC), ("target", TGT)):
        R = import_file(f"v1_{role}", "scripts/run_p4_baselines.py")
        R.DATASET = ROOT / "data" / "processed" / ds                    # module object only; the file is not edited
        R.EVAL = ROOT / "data" / "eval_meta" / ds
        cfg = copy.deepcopy(v1)
        cfg["profiles"]["G1+G2"]["export"] = c[role]["export"]
        out[role] = (R, R.Data("G1+G2", cfg))
    return out, v1


# ------------------------------------------------------------------------------------------ checks
def compatibility(S, L):
    """Cross-dataset checks of the model inputs; raises on any mismatch, returns the record."""
    ms, ml = S.manifest, L.manifest
    rec = {}
    for k in ("format", "profile", "profile_spec_version", "availability_policy", "baseline_policy", "features", "code"):
        rec[f"manifest_{k}_equal"] = ms[k] == ml[k]
    rec["node_kind_codes_equal"] = ms["graph"]["node_kind_codes"] == ml["graph"]["node_kind_codes"] == {"switch": 0, "host": 1, "link": 2}
    units = {}
    for ds in (SRC, TGT):
        fd = read_csv(ROOT / "data" / "processed" / ds / "feature_dictionary_v3.csv")
        units[ds] = {n: sorted({r["unit"] for r in fd if r["column"] == n}) for blk in S.names.values() for n in blk}
    rec["units"] = {n: units[SRC][n] for n in units[SRC]}
    rec["units_equal"] = units[SRC] == units[TGT]
    rec["link_feature_units"] = "min/max over the two ends of rx+tx pps (pkt/s) and Mbps (Mb/s); same exporter code"
    rec["mask_dtype_bool"] = all(                     # stored as uint8 0/1 in both exports, loaded as bool
        ms["files"][f"features/MD_{k}.npy"]["dtype"] == ml["files"][f"features/MD_{k}.npy"]["dtype"]
        and set(np.unique(np.load(Path(d.dir) / "features" / f"MD_{k}.npy")).tolist()) <= {0, 1}
        for k in ("dev", "end", "link") for d in (S, L))
    rec["candidates"] = {SRC: dict(Counter(G.KINDS[k] for k in S.node_kind)), TGT: dict(Counter(G.KINDS[k] for k in L.node_kind))}
    bad = [k for k, v in rec.items() if isinstance(v, bool) and not v]
    if bad:
        raise SystemExit(f"SMALL and LARGE exports are not compatible: {bad}")
    return rec


def permuted(d, perm):
    """The same export with candidates relabelled by ``perm`` (new j = old perm[j]); devices stay first."""
    nd = d.n_dev
    inv = np.empty_like(perm)
    inv[perm] = np.arange(len(perm))

    class P:
        pass

    p = P()
    p.S, p.n_dev, p.n_links = d.S, d.n_dev, d.n_links
    p.node_kind = d.node_kind[perm]
    p.iface_dev = [int(inv[x]) for x in d.iface_dev]
    p.iface_link = [int(inv[x]) for x in d.iface_link]
    p.D, p.MD, p.V = {}, {}, {}
    for k, blk in (("dev", perm[:nd]), ("link", perm[nd:] - nd)):
        p.D[k], p.MD[k], p.V[k] = d.D[k][:, blk], d.MD[k][:, blk], d.V[k][:, blk]
    for k in ("end",):
        p.D[k], p.MD[k], p.V[k] = d.D[k], d.MD[k], d.V[k]
    p.structure = lambda: type(d._d if isinstance(d, T.LabelFree) else d).structure(p)
    return p


# ------------------------------------------------------------------------------------------ fitting (SMALL only)
def select_learned(name, S, folds, P, budget, grid):
    rows, best = [], None
    for params in grid:
        vals = []
        for seed in SEL_SEEDS:
            ranks = []
            for fid, f in folds.items():
                tr, va = f["train"], f["test"]
                X = G.node_tensor(S.D, S.MD, S.node_kind, S.iface_dev, S.iface_link, tr)
                tr_a, va_a = tr[S.active[tr] == 1], va[S.active[va] == 1]
                s, _ = G.fit_predict(X[tr_a], S.target[tr_a], X[va_a], P, params, budget, seed)
                ranks += [BM.pessimistic_rank(r, t) for r, t in zip(s, S.target[va_a])]
            vals.append(BM.localization_summary(ranks)["mrr"])
        score = float(np.mean(vals))
        rows.append({"method": name, "layers": params["layers"], "weight_decay": params["weight_decay"],
                     "val_mrr_seed_mean": f"{score:.6f}", "val_mrr_per_seed": "|".join(f"{v:.6f}" for v in vals), "selected": 0})
        if best is None or score > best[0]:
            best = (score, params, len(rows) - 1)
    rows[best[2]]["selected"] = 1
    return best[1], rows


def main():
    t0 = time.time()
    raw = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    check_pins(raw)
    v3 = json.loads((ROOT / raw["frozen_inputs"]["small_v3"]["config"]).read_text(encoding="utf-8"))
    budget, outer_seeds = v3["models"]["budget"], v3["seeds"]["outer"]
    grid = [{"layers": a, "weight_decay": b} for a in v3["models"]["grid"]["layers"] for b in v3["models"]["grid"]["weight_decay"]]
    data, v1 = load_data(raw)
    (RS, S), (RL, Lfull) = data["source"], data["target"]
    L = T.LabelFree(Lfull)                                    # every LARGE feature builder sees this
    compat = compatibility(S, L)
    g4 = import_file("run_p4_gnn_large", "scripts/run_p4_gnn_large.py")
    folds = g4.folds(S, SEL_SPLIT, SRC)
    A_S = G.incidence_adjacency(np.load(Path(S.dir) / "graph" / "edge_index.npy"), len(S.candidates))
    A_L = G.incidence_adjacency(np.load(Path(L.dir) / "graph" / "edge_index.npy"), len(L.candidates))
    perm = T.permutation(L.n_dev, L.n_links, 0)
    Lp = permuted(L, perm)
    A_Lp = A_L[perm][:, perm]

    # ---- GCN / MLP_local: selection on SMALL grouped folds, final fit on all SMALL, scores on every LARGE window
    allS = np.arange(S.S)
    stats = T.fit_stats(S.D, S.MD, allS)
    XS = T.node_tensor_from_stats(S.D, S.MD, S.node_kind, S.iface_dev, S.iface_link, stats)
    if not np.array_equal(XS, G.node_tensor(S.D, S.MD, S.node_kind, S.iface_dev, S.iface_link, allS)):
        raise SystemExit("transfer node input does not reproduce gnn.node_tensor on SMALL")
    XL = T.node_tensor_from_stats(L.D, L.MD, L.node_kind, L.iface_dev, L.iface_link, stats)
    XLp = T.node_tensor_from_stats(Lp.D, Lp.MD, Lp.node_kind, Lp.iface_dev, Lp.iface_link, stats)
    equiv = {"input_GCN_MLP": float(np.abs(XLp - XL[:, perm]).max())}
    actS = allS[S.active == 1]
    scores, sel_rows, train_rows, params = {}, [], [], {}
    for name in LEARNED:
        P_S, P_L, P_Lp = (A_S, A_L, A_Lp) if name == "GCN" else (np.eye(len(S.candidates)), np.eye(len(L.candidates)), np.eye(len(L.candidates)))
        params[name], rows = select_learned(name, S, folds, P_S, budget, grid)
        sel_rows += rows
        scores[name] = {}
        for seed in outer_seeds:
            (sL, sLp), loss = T.fit_predict_transfer(XS[actS], S.target[actS], P_S, [(XL, P_L), (XLp, P_Lp)],
                                                     params[name], budget, seed)
            scores[name][seed] = sL
            equiv[f"{name}_seed{seed}"] = float(np.abs(sLp - sL[:, perm]).max())
            train_rows.append({"method": name, "seed": seed, "layers": params[name]["layers"],
                               "weight_decay": params[name]["weight_decay"],
                               "n_parameters": G.n_parameters(XS.shape[2], budget["hidden"], params[name]["layers"]),
                               "train_windows": len(actS), "final_train_loss": f"{loss:.6f}"})
        print(f"[{time.time() - t0:5.0f}s] {name} selected {params[name]}", flush=True)

    # ---- B3_GB: frozen v1 selection on the same SMALL folds, final fit on all SMALL
    b3_spec, seed_v1 = v1["methods"]["B3_local"]["models"]["GB"], v1["seed"]
    B3S = RS.B3(S, "GB", b3_spec, seed_v1)
    inner = [(fid, f["train"], f["test"], f["n_train_exps"], f["n_test_exps"]) for fid, f in folds.items()]
    sel = RS.select(B3S, S, {"inner": inner})
    params["B3_GB"] = sel["loc"]["params"]
    sel_rows.append({"method": "B3_GB", "params": json.dumps(sel["loc"]["params"], sort_keys=True),
                     "val_mrr_seed_mean": f"{sel['loc']['inner_score']:.6f}", "selected": 1,
                     "configs": sel["loc"]["configs"], "detection_threshold_recorded_unused": sel["threshold"]})
    F = B3S.F.shape[2]
    gb = RS.make_model("GB", params["B3_GB"], seed_v1).fit(B3S.F.reshape(-1, F), B3S.y.reshape(-1))
    FL = RL.b3_candidate(L)
    FLp = RL.b3_candidate(Lp)
    if FL.shape[2] != F:
        raise SystemExit("B3 row width differs between SMALL and LARGE")
    equiv["input_B3"] = float(np.abs(FLp - FL[:, perm]).max())
    sB3 = gb.predict_proba(FL.reshape(-1, F))[:, 1].reshape(L.S, len(L.candidates))
    sB3p = gb.predict_proba(FLp.reshape(-1, F))[:, 1].reshape(L.S, len(L.candidates))
    equiv["B3_GB"] = float(np.abs(sB3p - sB3[:, perm]).max())
    scores["B3_GB"] = {"": sB3}
    print(f"[{time.time() - t0:5.0f}s] B3_GB selected {params['B3_GB']}", flush=True)

    # ---- K0_kind floor: SMALL target-kind counts over LARGE kind sizes
    n = np.bincount(S.node_kind[S.target[actS]], minlength=3).astype(float)
    N = np.bincount(L.node_kind, minlength=3).astype(float)
    scores["K0_kind"] = {"": np.repeat((n[L.node_kind] / N[L.node_kind])[None], L.S, 0)}
    compat["permutation_equivariance_max_abs_diff"] = equiv
    if max(equiv.values()) > 1e-8:
        raise SystemExit(f"scores are not permutation-equivariant: {equiv}")
    compat["width"] = {"node_input": XS.shape[2], "B3_row": F}
    for name in ("GCN", "MLP_local", "B3_GB", "K0_kind"):
        for s in scores[name].values():
            if s.shape != (L.S, len(L.candidates)) or not np.isfinite(s).all():
                raise SystemExit(f"{name} does not score all {len(L.candidates)} LARGE candidates in every window")

    # ---- evaluation: LARGE labels are read from here on
    assemble(raw, S, Lfull, scores, params, sel_rows, train_rows, compat, folds, time.time() - t0)
    if json.loads(CONTRACT_PATH.read_text(encoding="utf-8")) != raw:
        raise SystemExit("contract changed during the run")
    check_pins(raw)


# ------------------------------------------------------------------------------------------ evaluation
def breakout_keys(i, data, amb, family, ping_missed_rate):
    kinds = data.node_kind
    tgt = data.target[i]
    fam = family[data.exp[i]]
    ak = {kinds[x] for x in amb[i]}
    keys = ["all_active", f"family_{fam}", f"kind_{G.KINDS[kinds[tgt]]}", "ambiguous" if len(amb[i]) > 1 else "unambiguous"]
    if 1 in ak and 2 in ak:
        keys.append("mixed_host_link")
    if ping_missed_rate[i]:
        keys.append("ping_missed_rate_flagged")
    if data.candidates[tgt] == DSW3:
        keys += [DSW3, f"{DSW3}_{fam}"]
    return keys


BREAKOUT_ORDER = ["all_active", "family_LINK_BANDWIDTH", "family_LINK_DELAY", "family_LINK_FAILURE", "family_LINK_LOSS",
                  "family_NODE_FAILURE", "family_SWITCH_BLACKHOLE", "kind_switch", "kind_host", "kind_link", "mixed_host_link",
                  "ambiguous", "unambiguous", "ping_missed_rate_flagged", DSW3, f"{DSW3}_NODE_FAILURE", f"{DSW3}_SWITCH_BLACKHOLE"]


def assemble(c, S, L, scores, params, sel_rows, train_rows, compat, folds, seconds):
    G3 = import_file("run_p4_gnn", "scripts/run_p4_gnn.py")
    eval_dir = ROOT / "data" / "eval_meta" / TGT
    exps = {e["experiment_id"]: e for e in read_csv(ROOT / "data" / "processed" / TGT / "experiments.csv")}
    family = {e: x["fault_family"] for e, x in exps.items()}
    famS = {r["fault_family"] for r in read_csv(ROOT / "data" / "processed" / SRC / "experiments.csv")}
    act = np.nonzero(L.active == 1)[0]
    trained_fams = {f for f in famS if f != "NONE"}
    common = [i for i in act if family[L.exp[i]] in trained_fams]
    if len(common) != len(act) or sorted(trained_fams) != c["families"]["common"]:
        raise SystemExit("a LARGE active family is missing from SMALL training (protocol expects all six)")
    amb = L.ambiguity_sets(c["profile"]["ambiguity_set"])
    se1, se12 = read_csv(eval_dir / "sample_eval_G1.csv"), read_csv(eval_dir / "sample_eval_G1G2.csv")
    if [(r["experiment_id"], r["window_id"]) for r in se1] != [(s["experiment_id"], s["window_id"]) for s in L.samples]:
        raise SystemExit("sample_eval_G1 rows do not align with the LARGE export samples")
    ping = np.array([int(a["observable_marginal"]) == 0 and int(b["g2_rate"]) == 1 for a, b in zip(se1, se12)])
    kinds = L.node_kind
    sample_rows, win_rows = [], []
    for name in METHODS:
        per = defaultdict(list)
        for seed, s in scores[name].items():
            for i in common:
                w = G3.window_row(s[i], L.target[i], amb[i], kinds)
                per[int(i)].append(w)
                sample_rows.append(G3.sample_row(SPLIT, name, "all", seed, i, L, w, s[i]))
        for i, ws in sorted(per.items()):
            win_rows.append({"split": SPLIT, "method": name, "outer_fold": "all", "sample_index": i, "experiment_id": L.exp[i],
                             "family": family[L.exp[i]], "target": L.candidates[L.target[i]],
                             "target_kind": G.KINDS[kinds[L.target[i]]],
                             "structural_set": "|".join(L.candidates[x] for x in sorted(amb[i])),
                             "breakouts": "|".join(breakout_keys(i, L, amb, family, ping)), "seeds": len(ws),
                             **{k: float(np.mean([w[k] for w in ws])) for k in ("top1", "top3", "rr", "set_hit", "kind_hit", "top_is_link")},
                             "per_seed_rank": "|".join(str(w["rank"]) for w in ws)})
    metrics = G3.fold_metrics(win_rows, sample_rows)
    pr = G3.paired(win_rows)
    for r in metrics:
        r["experiments"] = len({w["experiment_id"] for w in win_rows if w["method"] == r["method"] and r["breakout"] in w["breakouts"].split("|")})
    ref = reference(L, amb, family, ping, {int(i) for i in common})
    pt = []
    g = defaultdict(list)
    for w in win_rows:
        g[(w["method"], w["family"], w["target"], w["target_kind"])].append(w)
    for (m, f, t, k), ws in sorted(g.items()):
        pt.append({"method": m, "family": f, "target": t, "target_kind": k, "n": len(ws),
                   **{x: float(np.mean([w[x] for w in ws])) for x in ("top1", "top3", "rr", "set_hit", "kind_hit")}})
    write_outputs(c, S, L, sample_rows, win_rows, metrics, pr, pt, ref, params, sel_rows, train_rows, compat, folds, seconds)


def reference(L, amb, family, ping, windows):
    """Frozen within-LARGE v4 results on the same windows: per split and method, pooled over outer folds."""
    v4 = ROOT / "data" / "results" / "p4_gnn_v4_large" / TGT / "window_metrics.csv"
    g = defaultdict(list)
    seen = defaultdict(set)
    for r in read_csv(v4):
        i = int(r["sample_index"])
        seen[(r["split"], r["method"])].add(i)
        for b in breakout_keys(i, L, amb, family, ping):
            g[(r["split"], r["method"], b)].append(r)
    for k, s in seen.items():
        if s != windows:
            raise SystemExit(f"v4 {k} does not cover the same LARGE active windows")
    return [{"split": s, "method": m, "breakout": b, "n": len(rs),
             **{k: float(np.mean([float(r[k]) for r in rs])) for k in ("top1", "top3")},
             "mrr": float(np.mean([float(r["rr"]) for r in rs]))}
            for (s, m, b), rs in sorted(g.items())]


def write_csv(path, rows):
    fields = list(rows[0])
    for r in rows:
        fields += [k for k in r if k not in fields]
    fmt = lambda v: f"{v:.6f}" if isinstance(v, float) else v  # noqa: E731
    with path.open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=fields, lineterminator="\n", restval="")
        w.writeheader()
        w.writerows({k: fmt(v) for k, v in r.items()} for r in rows)


def write_outputs(c, S, L, sample_rows, win_rows, metrics, pr, pt, ref, params, sel_rows, train_rows, compat, folds, seconds):
    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in (("per_sample_scores.csv", sample_rows), ("window_metrics.csv", win_rows), ("metrics.csv", metrics),
                       ("paired.csv", pr), ("per_target.csv", pt), ("reference_within_large.csv", ref),
                       ("selection.csv", sel_rows), ("training.csv", train_rows)):
        write_csv(OUT / name, rows)
    (OUT / "RESULTS.md").write_text(report(metrics, pr, pt, ref, params, sel_rows, compat, win_rows), encoding="utf-8", newline="\n")
    import sklearn
    import torch
    manifest = {
        "contract": c["contract"], "contract_sha256": sha256(CONTRACT_PATH), "contract_doc_sha256": sha256(DOC_PATH),
        "source": SRC, "target": TGT, "profile": c["profile"]["name"], "frozen_inputs": c["frozen_inputs"],
        "selection": {"split": SEL_SPLIT, "folds": {f: {"train_experiments": x["n_train_exps"], "val_experiments": x["n_test_exps"]}
                                                    for f, x in folds.items()},
                      "seeds": list(SEL_SEEDS), "selected": params},
        "fitting_data": {"small_windows": int(S.S), "small_active_windows": int(S.active.sum()), "large_labels_used_in_fitting": False},
        "evaluation": {"large_active_windows": len({w["sample_index"] for w in win_rows}),
                       "large_experiments": len({w["experiment_id"] for w in win_rows})},
        "compatibility": compat,
        "inputs": {**{f"{d} export manifest": sha256(ROOT / c[r]["export"] / "manifest.json") for r, d in (("source", SRC), ("target", TGT))},
                   **{f"{d} labels manifest": sha256(ROOT / c[r]["export"] / "labels" / "labels_manifest.json") for r, d in (("source", SRC), ("target", TGT))},
                   "SMALL S3_grouped_G1G2 split manifest": sha256(ROOT / "data" / "splits" / SRC / SEL_SPLIT / "splits.csv"),
                   **{f"{TGT} {f}": sha256(ROOT / "data" / "eval_meta" / TGT / f) for f in ("experiment_eval.csv", "sample_eval_G1.csv", "sample_eval_G1G2.csv")},
                   **{f"{d} {f}": sha256(ROOT / "data" / "processed" / d / f) for d in (SRC, TGT) for f in ("experiments.csv", "feature_dictionary_v3.csv")},
                   "v4 window_metrics.csv": sha256(ROOT / "data" / "results" / "p4_gnn_v4_large" / TGT / "window_metrics.csv")},
        "code": {rel: sha256(ROOT / rel) for rel in CODE},
        "environment": {"python": platform.python_version(), "numpy": np.__version__, "torch": torch.__version__,
                        "scikit-learn": sklearn.__version__},
        "wall_seconds": round(seconds),
        "files": {p.name: sha256(p) for p in sorted(OUT.iterdir()) if p.name != "run_manifest.json"},
    }
    (OUT / "run_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"results -> {OUT}")


def report(metrics, pr, pt, ref, params, sel_rows, compat, win_rows):
    mi = {(r["method"], r["breakout"]): r for r in metrics}
    pi = {(r["breakout"], r["other"]): r for r in pr}
    ri = {(r["split"], r["method"], r["breakout"]): r for r in ref}
    present = [b for b in BREAKOUT_ORDER if ("GCN", b) in mi]

    def cell(r, seed=False):
        s = f"{r['top1']:.3f} / {r['top3']:.3f} / {r['mrr']:.3f}"
        if seed and r.get("top1_seed_std", "") != "":
            s += f" (±{r['top1_seed_std']:.3f})"
        return s

    L = ["# P4 transfer SMALL → LARGE (recorded G1+G2)", "",
         "Contract `p4-transfer-v5-small-to-large` (`configs/p4_transfer_small_large.json`, `docs/graph_ai/P4_TRANSFER_PROTOCOL.md`). "
         "Every model is fitted, preprocessed and selected on SMALL only; LARGE inputs come from a label-free copy of the export "
         "(deltas against each experiment's own warm-up). Exact Top-1 / Top-3 / MRR on LARGE active windows, 78 candidates, "
         "pessimistic ties. GCN and MLP_local: mean over 5 seeds per window (± seed std of Top-1). K0_kind: kind floor, Top-1 = 0 by construction. "
         "Generated by `scripts/run_p4_transfer.py`.", "",
         "## Compatibility checks", "",
         f"- Export format, profile, availability and baseline policy, feature lists and exporter code identical: "
         f"{all(v for k, v in compat.items() if k.startswith('manifest_'))}.",
         f"- Units identical in both feature dictionaries: {compat['units_equal']}; masks boolean in both: {compat['mask_dtype_bool']}; "
         f"kind codes identical: {compat['node_kind_codes_equal']}.",
         f"- Input width: node input {compat['width']['node_input']}, B3 row {compat['width']['B3_row']} (same on both datasets; no candidate identity).",
         f"- Candidates: SMALL {compat['candidates'][SRC]}, LARGE {compat['candidates'][TGT]}.",
         "- Permutation equivariance on a random relabelling of the 78 LARGE candidates (max |Δ| between relabelled scores): " +
         ", ".join(f"{k} {v:.1e}" for k, v in compat["permutation_equivariance_max_abs_diff"].items()) + ".", "",
         "## Selection on SMALL (`S3_grouped_G1G2` folds as validation)", "",
         "| method | layers | weight decay | validation MRR (seed mean) | selected |", "|---|---|---|---|---|"]
    for r in sel_rows:
        if r["method"] in LEARNED:
            L.append(f"| {r['method']} | {r['layers']} | {r['weight_decay']} | {r['val_mrr_seed_mean']} | {'yes' if r['selected'] else ''} |")
    b3 = [r for r in sel_rows if r["method"] == "B3_GB"][0]
    L += ["", f"B3_GB: {b3['params']} (validation MRR {b3['val_mrr_seed_mean']}, {b3['configs']} configs).", "",
          "## Transfer results on LARGE (Top-1 / Top-3 / MRR)", "",
          "| breakout | n windows | experiments | " + " | ".join(METHODS) + " |", "|---|---|---|" + "---|" * len(METHODS)]
    for b in present:
        r0 = mi[("GCN", b)]
        L.append(f"| {b} | {r0['n']} | {r0['experiments']} | " + " | ".join(cell(mi[(m, b)], m in LEARNED) for m in METHODS) + " |")
    L += ["", "## Paired differences on the same windows: GCN − other (ΔTop-1 / ΔMRR, windows RR better/equal/worse)", "",
          "| breakout | n | GCN − MLP_local | GCN − B3_GB | GCN − K0_kind |", "|---|---|---|---|---|"]
    for b in present:
        cells = []
        for o in ("MLP_local", "B3_GB", "K0_kind"):
            r = pi[(b, o)]
            cells.append(f"{r['d_top1']:+.3f} / {r['d_mrr']:+.3f} ({r['rr_better']}/{r['rr_equal']}/{r['rr_worse']})")
        L.append(f"| {b} | {pi[(b, 'MLP_local')]['n']} | " + " | ".join(cells) + " |")
    L += ["", "## Reference only: within-LARGE v4 (trained on LARGE), same windows, pooled over outer folds (Top-1 / Top-3 / MRR)", "",
          "Not a transfer result. Each v4 split scores every LARGE active window once, in its own outer test fold.", "",
          "| breakout | split | GCN | MLP_local | B3_GB |", "|---|---|---|---|---|"]
    for b in present:
        for s in V4_SPLITS:
            if (s, "GCN", b) in ri:
                L.append(f"| {b} | {s} | " + " | ".join(cell(ri[(s, m, b)]) for m in ("GCN", "MLP_local", "B3_GB")) + " |")
    L += ["", "## DSW-3 cases and most frequent top candidates", "",
          "| family | method | n | Top-1 | Top-3 | MRR | most frequent top sets |", "|---|---|---|---|---|---|---|"]
    tops = defaultdict(Counter)
    samples = defaultdict(Counter)
    for r in csv.DictReader((OUT / "per_sample_scores.csv").open(newline="", encoding="utf-8")):
        if r["target"] == DSW3:
            samples[(r["experiment_id"], r["method"])][r["top_set"]] += 1
    fam_of = {w["experiment_id"]: w["family"] for w in win_rows}
    for (e, m), cnt in samples.items():
        tops[(fam_of[e], m)].update(cnt)
    for r in pt:
        if r["target"] == DSW3:
            top = ", ".join(f"{t if len(t) < 40 else t[:37] + '...'} ×{n}" for t, n in tops[(r["family"], r["method"])].most_common(3))
            L.append(f"| {r['family']} | {r['method']} | {r['n']} | {r['top1']:.3f} | {r['top3']:.3f} | {r['rr']:.3f} | {top} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
