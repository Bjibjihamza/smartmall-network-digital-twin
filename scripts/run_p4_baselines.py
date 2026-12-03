#!/usr/bin/env python3
"""P4 baselines B0-B3 on SMALL under S1, contract configs/p4_baselines_small_S1.json. Needs numpy, scikit-learn.

    python scripts/run_p4_baselines.py --inner-only     # development: inner folds only, no outer test
    python scripts/run_p4_baselines.py                  # the benchmark run

Reads (never writes) the recorded G1 and G1+G2 exports (data/interim/graph_tensors/, run
scripts/export_graph_tensors.py first), the S1 manifest (data/splits/), the inner folds and
evaluation metadata (data/eval_meta/), and, for tomography only, pair_window.csv and
graph_schema.json. The contract (docs/graph_ai/P4_BASELINE_CONTRACT.md) defines every rule used here.

Benchmark output, deterministic (no timestamps), in data/results/p4_baselines/small_dataset_v2/S1_repetition/:
    per_sample_scores.csv   every test sample x method x profile: detection score, alarm, target rank,
                            top set, ambiguity hit, rule coverage, all 13 candidate scores
    fold_metrics.csv        every metric per outer fold, with counts
    selection.csv           selected configuration, inner score and threshold per method/profile/fold
    run_manifest.json       contract, input, code and library fingerprints; fold counts; leak checks
    RESULTS.md              the baseline tables (mean +- std over folds)
--inner-only writes inner_selection.csv to data/interim/p4_dev/ and nothing else.
"""
import argparse
import csv
import hashlib
import json
import platform
import sys
import warnings
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall import ambiguity as A  # noqa: E402
from smartmall import benchmark as BM  # noqa: E402
from smartmall import tomography as TOMO  # noqa: E402

CONTRACT_PATH = ROOT / "configs" / "p4_baselines_small_S1.json"
CODE = ("src/smartmall/benchmark.py", "src/smartmall/tomography.py", "src/smartmall/feature_profiles.py",
        "src/smartmall/graph_export.py", "scripts/run_p4_baselines.py")
DATASET = ROOT / "data" / "processed" / "small_dataset_v2"
EVAL = ROOT / "data" / "eval_meta" / "small_dataset_v2"
SPLIT = "S1_repetition"
EVAL_KEY = {"G1+G2": "G1G2", "G1": "G1"}
TOMO_PROFILE = "pair_G1"


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_csv(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def fmt(x, nd=4):
    return "" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


# ------------------------------------------------------------------------------------------- data
class Data:
    """One recorded export (features), its labels, and the evaluation metadata of its samples."""

    def __init__(self, profile, contract):
        d = ROOT / contract["profiles"][profile]["export"]
        self.dir, self.profile = d, profile
        self.manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
        for rel, info in self.manifest["files"].items():        # export integrity
            if sha256(d / rel) != info["sha256"]:
                raise SystemExit(f"{d / rel} does not match its export manifest; re-export")
        for rel, h in self.manifest["code"].items():
            if sha256(ROOT / rel) != h:
                raise SystemExit(f"export {d.name} was made with another {rel}; re-export")
        for rel, h in self.manifest["inputs"].items():
            if sha256(DATASET / rel) != h:
                raise SystemExit(f"export {d.name} was made from another {rel}; re-export")
        f = {p.stem: np.load(p) for p in (d / "features").glob("*.npy")}
        self.X = {k: f[f"X_{k}"].astype(np.float64) for k in ("dev", "end", "link")}
        self.D = {k: f[f"D_{k}"].astype(np.float64) for k in ("dev", "end", "link")}
        self.MD = {k: f[f"MD_{k}"].astype(bool) for k in ("dev", "end", "link")}
        self.V = {k: np.where(self.MD[k], self.D[k], 0.0) for k in ("dev", "end", "link")}
        g = self.manifest["graph"]
        self.candidates = g["candidates"]
        self.n_dev, self.n_links = g["n_devices"], g["n_links"]
        self.node_kind = np.load(d / "graph" / "node_kind.npy").astype(int)
        self.iface_dev = [g["candidates"].index(i["device"]) for i in g["interfaces"]]
        self.iface_link = [self.n_dev + self.manifest["graph"]["candidates"][self.n_dev:].index(i["link_id"])
                           for i in g["interfaces"]]
        self.names = {"dev": self.manifest["features"]["device"], "end": self.manifest["features"]["interface_end"],
                      "link": self.manifest["features"]["link"]}
        self.samples = read_csv(d / "samples.csv")
        self.S = len(self.samples)
        self.exp = np.array([s["experiment_id"] for s in self.samples])
        # labels (evaluation only; no feature builder reads these)
        self.active = np.load(d / "labels" / "y_fault_active.npy").astype(int)
        self.target = np.load(d / "labels" / "y_target.npy").astype(int)
        phase = np.load(d / "labels" / "y_phase.npy").astype(int)
        lm = json.loads((d / "labels" / "labels_manifest.json").read_text(encoding="utf-8"))
        if lm["candidates"] != self.candidates:
            raise SystemExit("label candidates differ from the export graph")
        family = {r["experiment_id"]: r["fault_family"] for r in read_csv(DATASET / "experiments.csv")}
        self.group = []
        for s, a, p in zip(self.samples, self.active, phase):
            if family[s["experiment_id"]] == "NONE":
                if a:
                    raise SystemExit("active sample in a NONE experiment")
                self.group.append("NONE")
            elif a:
                self.group.append("active")
            elif lm["phases"][p] == "recovered":
                self.group.append("recovered")
            else:
                raise SystemExit(f"inactive {lm['phases'][p]} sample in a fault experiment")
        self.group = np.array(self.group)
        # evaluation metadata
        se = read_csv(EVAL / f"sample_eval_{EVAL_KEY[profile]}.csv")
        if [(r["experiment_id"], r["window_id"]) for r in se] != [(s["experiment_id"], s["window_id"]) for s in self.samples]:
            raise SystemExit("sample_eval rows do not align with the export samples")
        self.rule_covered = np.array([int(r["observable_marginal"]) for r in se])
        self.ee = {r["experiment_id"]: r for r in read_csv(EVAL / "experiment_eval.csv")}

    def ambiguity_sets(self, column):
        idx = {c: i for i, c in enumerate(self.candidates)}
        out = []
        for e, a in zip(self.exp, self.active):
            out.append({idx[t] for t in self.ee[e][column].split("|") if t} if a else set())
        return out

    # ------------------------------------------------------------------ incidence structure
    def structure(self):
        C = self.n_dev + self.n_links
        ends = [[] for _ in range(C)]
        dev_nbrs = [set() for _ in range(C)]
        link_nbrs = [set() for _ in range(C)]
        for i, (dv, lk) in enumerate(zip(self.iface_dev, self.iface_link)):
            ends[dv].append(i)
            ends[lk].append(i)
            dev_nbrs[lk].add(dv)
            link_nbrs[dv].add(lk - self.n_dev)
        for c in range(self.n_dev):                       # 2-hop same kind: adjacent devices
            for lk in link_nbrs[c]:
                dev_nbrs[c] |= dev_nbrs[self.n_dev + lk] - {c}
        for e in range(self.n_links):                     # 2-hop same kind: links sharing a device
            c = self.n_dev + e
            for dv in dev_nbrs[c]:
                link_nbrs[c] |= link_nbrs[dv] - {e}
        return ends, [sorted(x) for x in dev_nbrs], [sorted(x) for x in link_nbrs]


# --------------------------------------------------------------------------------- feature builders
def rule_hits(data):
    """G1 hits per device [S, N_dev] (hosts only) and G2 hits per interface end [S, I] (B0 rules)."""
    V, M, names = data.D["dev"], data.MD["dev"], data.names["dev"]
    hosts = data.node_kind[:data.n_dev] == 1
    g1 = np.zeros((data.S, data.n_dev))
    for feat, hit in (("probe_reachable_fraction", lambda d: d < 0), ("probe_effective_loss_pct", lambda d: d > 0),
                      ("probe_mean_rtt_ms", lambda d: d >= A.RTT_MARGINAL_MS)):
        i = names.index(feat)
        g1 += hit(V[:, :, i]) & M[:, :, i] & hosts[None, :]
    g2 = np.zeros((data.S, len(data.iface_dev)))
    for col in ("rx_mbps", "tx_mbps"):
        if col in data.names["end"]:
            i = data.names["end"].index(col)
            X, D, Md = data.X["end"][:, :, i], data.D["end"][:, :, i], data.MD["end"][:, :, i]
            g2 += (np.abs(D) >= np.maximum(A.G2_ABS_MBPS, A.G2_REL * np.abs(X - D))) & Md
    return g1, g2


def b0_scores(data):
    g1, g2 = rule_hits(data)
    C = data.n_dev + data.n_links
    cand = np.zeros((data.S, C))
    cand[:, :data.n_dev] = g1
    for i, (dv, lk) in enumerate(zip(data.iface_dev, data.iface_link)):
        cand[:, dv] += g2[:, i]
        cand[:, lk] += g2[:, i]
    det = ((g1.sum(1) + g2.sum(1)) > 0).astype(float)
    return det, cand


def _masked_stats(V, M):
    Vn = np.where(M, V, np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        stats = [np.nanmin(Vn, 1), np.nanmax(Vn, 1), np.nanmean(Vn, 1)]
    return [np.nan_to_num(s, nan=0.0) for s in stats] + [M.sum(1).astype(float)]


def b1_aggregate(data):
    """Permutation-invariant window aggregates [S, F] (B1 detection input)."""
    parts = []
    for k in ("dev", "end", "link"):
        if data.V[k].shape[2]:
            parts += _masked_stats(data.D[k], data.MD[k])
    g1, g2 = rule_hits(data)
    parts += [g1.sum(1, keepdims=True), g2.sum(1, keepdims=True)]
    return np.concatenate(parts, axis=1)


def b1_flat(data):
    """Every masked delta and its mask, in graph order [S, F] (B1 localization input)."""
    parts = []
    for k in ("dev", "end", "link"):
        if data.V[k].shape[2]:
            parts += [data.V[k].reshape(data.S, -1), data.MD[k].reshape(data.S, -1).astype(float)]
    return np.concatenate(parts, axis=1)


def _agg(V, groups, how):
    """Per candidate c, mean or max|.| of V[:, groups[c], :] -> [S, C, F] (0 for an empty group)."""
    S, _, F = V.shape
    out = np.zeros((S, len(groups), F))
    for c, g in enumerate(groups):
        if g:
            out[:, c] = V[:, g].mean(1) if how == "mean" else np.abs(V[:, g]).max(1)
    return out


def b3_candidate(data):
    """Per (sample, candidate) rows [S, C, F], no candidate identity (B3 input)."""
    S, nd, C = data.S, data.n_dev, data.n_dev + data.n_links
    ends, dev_nbrs, link_nbrs = data.structure()
    Vd, Md, Ve, Vl, Ml = data.V["dev"], data.MD["dev"], data.V["end"], data.V["link"], data.MD["link"]
    kind = np.zeros((S, C, 3))
    kind[:, np.arange(C), data.node_kind] = 1
    own_dev = np.zeros((S, C, 2 * Vd.shape[2]))
    own_dev[:, :nd] = np.concatenate([Vd, Md], 2)
    own_link = np.zeros((S, C, 2 * Vl.shape[2]))
    own_link[:, nd:] = np.concatenate([Vl, Ml], 2)
    hosts = data.node_kind[:nd] == 1
    Vh = np.where(Md[:, hosts], Vd[:, hosts], np.nan)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        glob = np.nan_to_num(np.concatenate([np.nanmax(Vh, 1), np.nanmin(Vh, 1)], 1), nan=0.0)
    parts = [kind, own_dev, own_link,
             _agg(Ve, ends, "max"), _agg(Ve, ends, "mean"),
             _agg(Vd, dev_nbrs, "mean"), _agg(Vd, dev_nbrs, "max"),
             _agg(Vl, link_nbrs, "mean"),
             _agg(Vl, link_nbrs, "max"),
             np.repeat(glob[:, None, :], C, axis=1)]
    return np.concatenate(parts, axis=2)


# ------------------------------------------------------------------------------------------ models
def make_model(kind, params, seed):
    if kind == "LR":
        return make_pipeline(StandardScaler(), LogisticRegression(C=params["C"], class_weight="balanced",
                                                                  max_iter=5000))
    if kind == "RF":
        return RandomForestClassifier(n_estimators=params["n_estimators"], max_depth=params["max_depth"],
                                      min_samples_leaf=params["min_samples_leaf"], class_weight="balanced",
                                      random_state=seed, n_jobs=-1)
    if kind == "GB":
        return HistGradientBoostingClassifier(learning_rate=params["learning_rate"], max_iter=params["max_iter"],
                                              max_depth=params["max_depth"], early_stopping=False,
                                              class_weight="balanced", random_state=seed)
    raise ValueError(kind)


def grid(spec):
    keys = sorted(spec)
    out = [{}]
    for k in keys:
        out = [dict(o, **{k: v}) for o in out for v in spec[k]]
    return out


class Fixed:
    """B0 rules and B2 tomography: no fitting, alarm = rule output (threshold 1)."""
    learned = False

    def __init__(self, name, det, cand):
        self.name, self._det, self._cand = name, det, cand

    def det(self, tr, va, params):
        return self._det[va]

    def loc(self, tr, va, params):
        return self._cand[va]


class B1:
    learned = True

    def __init__(self, data, kind, spec, seed):
        self.name, self.kind, self.seed = f"B1_{kind}", kind, seed
        self.det_grid = self.loc_grid = grid(spec)
        self.Xa, self.Xf, self.data = b1_aggregate(data), b1_flat(data), data

    def det(self, tr, va, params):
        m = make_model(self.kind, params, self.seed).fit(self.Xa[tr], self.data.active[tr])
        return m.predict_proba(self.Xa[va])[:, 1]

    def loc(self, tr, va, params):
        tr = tr[self.data.active[tr] == 1]
        m = make_model(self.kind, params, self.seed).fit(self.Xf[tr], self.data.target[tr])
        p = m.predict_proba(self.Xf[va])
        out = np.zeros((len(va), len(self.data.candidates)))
        out[:, m.classes_] = p
        return out


class B2Z:
    learned = True
    det_grid = loc_grid = [{}]

    def __init__(self, data, units):
        self.name, self.data = "B2_zscore", data
        self.units = {k: np.array([units[n] for n in data.names[k]]) for k in ("dev", "end", "link")}
        self.ends = data.structure()[0]

    def _scores(self, tr, va):
        d = self.data
        neg = tr[d.active[tr] == 0]
        z = {}
        for k in ("dev", "end", "link"):
            if not d.V[k].shape[2]:
                z[k] = np.zeros(d.V[k].shape[:2] + (0,))
                continue
            Vn = np.where(d.MD[k][neg], d.D[k][neg], np.nan)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                std = np.nan_to_num(np.nanstd(Vn, 0), nan=0.0)
            scale = np.sqrt(std ** 2 + self.units[k][None, :] ** 2)
            z[k] = np.abs(d.V[k][va]) / scale[None]
        C = d.n_dev + d.n_links
        cand = np.zeros((len(va), C))
        for c in range(C):
            own = z["dev"][:, c] if c < d.n_dev else z["link"][:, c - d.n_dev]
            parts = [own.reshape(len(va), -1), z["end"][:, self.ends[c]].reshape(len(va), -1)]
            allv = np.concatenate(parts, 1)
            cand[:, c] = allv.max(1) if allv.shape[1] else 0.0
        return cand

    def det(self, tr, va, params):
        return self._scores(tr, va).max(1)

    def loc(self, tr, va, params):
        return self._scores(tr, va)


class B3:
    learned = True

    def __init__(self, data, kind, spec, seed):
        self.name, self.kind, self.seed, self.data = f"B3_{kind}", kind, seed, data
        self.det_grid = self.loc_grid = grid(spec)
        self.F = b3_candidate(data)
        self.C = self.F.shape[1]
        y = np.zeros((data.S, self.C), dtype=int)
        act = np.nonzero(data.active)[0]
        y[act, data.target[act]] = 1
        self.y = y
        self._cache = {}

    def _probs(self, tr, va, params):
        key = (json.dumps(params, sort_keys=True), hashlib.sha256(np.asarray(tr).tobytes()).hexdigest(),
               hashlib.sha256(np.asarray(va).tobytes()).hexdigest())
        if key not in self._cache:
            m = make_model(self.kind, params, self.seed).fit(self.F[tr].reshape(-1, self.F.shape[2]),
                                                             self.y[tr].reshape(-1))
            self._cache[key] = m.predict_proba(self.F[va].reshape(-1, self.F.shape[2]))[:, 1].reshape(len(va), self.C)
        return self._cache[key]

    def det(self, tr, va, params):
        return self._probs(tr, va, params).max(1)

    def loc(self, tr, va, params):
        return self._probs(tr, va, params)


# ------------------------------------------------------------------------------------------ folds
def folds(data):
    rows = read_csv(ROOT / "data" / "splits" / "small_dataset_v2" / "splits.csv")
    test_fold = {r["experiment_id"]: r["fold"] for r in rows if r["split"] == SPLIT and r["role"] == "test"}
    inner = defaultdict(lambda: defaultdict(lambda: {"inner_train": set(), "inner_val": set()}))
    for r in read_csv(EVAL / "inner_validation.csv"):
        if r["split"] == SPLIT:
            inner[r["outer_fold"]][r["inner_fold"]][r["role"]].add(r["experiment_id"])
    out = {}
    for f in sorted(set(test_fold.values())):
        test_exps = {e for e, x in test_fold.items() if x == f}
        train_exps = set(test_fold) - test_exps
        inn = []
        val_union = []
        for k in sorted(inner[f]):
            tr_e, va_e = inner[f][k]["inner_train"], inner[f][k]["inner_val"]
            if (tr_e | va_e) != train_exps or tr_e & va_e:
                raise SystemExit(f"inner fold {f}/{k} is not a split of the outer-training experiments")
            val_union += sorted(va_e)
            inn.append((k, np.nonzero(np.isin(data.exp, sorted(tr_e)))[0], np.nonzero(np.isin(data.exp, sorted(va_e)))[0],
                        len(tr_e), len(va_e)))
        if sorted(val_union) != sorted(train_exps):
            raise SystemExit(f"inner validation folds of outer fold {f} do not cover the training experiments once")
        tr = np.nonzero(np.isin(data.exp, sorted(train_exps)))[0]
        te = np.nonzero(np.isin(data.exp, sorted(test_exps)))[0]
        out[f] = {"train": tr, "test": te, "inner": inn, "n_train_exps": len(train_exps), "n_test_exps": len(test_exps)}
    return out


# ------------------------------------------------------------------------------------------ selection
def ranks_of(cand, target):
    return [BM.pessimistic_rank(s, t) for s, t in zip(cand, target)]


def select(method, data, fold):
    """Inner-fold selection of the detection and localization configurations and the threshold."""
    rec = {}
    inner = fold["inner"]
    pooled_idx = np.concatenate([va for _k, _tr, va, _a, _b in inner])
    for task in ("det", "loc"):
        configs = getattr(method, f"{task}_grid", [{}])
        best = None
        for params in configs:
            pooled = np.concatenate([getattr(method, task)(tr, va, params) for _k, tr, va, _a, _b in inner])
            if task == "det":
                score = float(average_precision_score(data.active[pooled_idx], pooled))
            else:
                act = data.active[pooled_idx] == 1
                score = BM.localization_summary(ranks_of(pooled[act], data.target[pooled_idx][act]))["mrr"]
            if best is None or score > best[0]:
                best = (score, params, pooled)
        rec[task] = {"params": best[1], "inner_score": best[0], "configs": len(configs)}
        if task == "det":
            if method.learned:
                rec["threshold"], rec["inner_youden_j"] = BM.youden_threshold(best[2], data.active[pooled_idx])
            else:
                rec["threshold"], rec["inner_youden_j"] = 1.0, None
    return rec


# ------------------------------------------------------------------------------------------ main
def build_methods(data, contract):
    seed = contract["seed"]
    m = contract["methods"]
    det0, cand0 = b0_scores(data)
    if not np.array_equal(det0.astype(int), data.rule_covered):
        raise SystemExit("B0 rules disagree with observable_marginal in sample_eval: the rules drifted")
    methods = [Fixed("B0_rules", det0, cand0)]
    methods += [B1(data, k, m["B1_tabular"]["models"][k], seed) for k in ("LR", "RF", "GB")]
    methods.append(B2Z(data, m["B2_zscore"]["units"]))
    methods += [B3(data, k, m["B3_local"]["models"][k], seed) for k in ("LR", "GB")]
    return methods


def tomography_method(data):
    res, candidates = TOMO.run(DATASET)
    if candidates != data.candidates:
        raise SystemExit("tomography candidate order differs from the export")
    keys = [(s["experiment_id"], s["window_id"]) for s in data.samples]
    if set(res) != set(keys):
        raise SystemExit("tomography windows differ from the export samples")
    det = np.array([res[k][0] for k in keys], dtype=float)
    cand = np.array([res[k][1] for k in keys], dtype=float)
    return Fixed("B2_tomography", det, cand)


def evaluate(method, data, profile, fold_id, fold, sel, amb, covered):
    tr, te = fold["train"], fold["test"]
    det = method.det(tr, te, sel["det"]["params"])
    cand = method.loc(tr, te, sel["loc"]["params"])
    alarm = BM.alarms(det, sel["threshold"])
    rows = []
    ranks, ranks_cov, hits = [], [], []
    for j, i in enumerate(te):
        r = {"profile": profile, "method": method.name, "outer_fold": fold_id, "sample_index": int(i),
             "experiment_id": data.samples[i]["experiment_id"], "window_id": data.samples[i]["window_id"],
             "group": data.group[i], "target": data.candidates[data.target[i]] if data.active[i] else "",
             "det_score": round(float(det[j]), BM.ROUND), "threshold": sel["threshold"], "alarm": alarm[j],
             "rank": "", "top_set": "", "ambiguity_hit": "", "rule_covered": int(covered[i])}
        if data.active[i]:
            rk = BM.pessimistic_rank(cand[j], data.target[i])
            hit = BM.ambiguity_hit(cand[j], amb[i])
            ranks.append(rk)
            hits.append(hit)
            if covered[i]:
                ranks_cov.append(rk)
            r.update(rank=rk, top_set="|".join(data.candidates[c] for c in BM.top_set(cand[j])), ambiguity_hit=int(hit))
        for c, name in enumerate(data.candidates):
            r[f"s_{name}"] = round(float(cand[j][c]), BM.ROUND)
        rows.append(r)
    loc = BM.localization_summary(ranks)
    cov = BM.localization_summary(ranks_cov)
    detm = BM.detection_summary(alarm, data.active[te].tolist(), data.group[te].tolist())
    metrics = {"profile": profile, "method": method.name, "outer_fold": fold_id,
               "n_train_experiments": fold["n_train_exps"], "n_test_experiments": fold["n_test_exps"],
               "n_test_samples": len(te), "n_active": loc["n"], "top1": loc["top1"], "top3": loc["top3"], "mrr": loc["mrr"],
               "ambiguity_hit": sum(hits) / len(hits) if hits else None,
               "rule_covered": cov["n"], "rule_coverage": cov["n"] / loc["n"] if loc["n"] else None,
               "covered_top1": cov["top1"], "covered_top3": cov["top3"], "covered_mrr": cov["mrr"],
               **{k: detm[k] for k in ("recall_active", "false_alert_rate_NONE", "false_alert_rate_recovered",
                                       "precision", "n_NONE", "n_recovered", "alarms")}}
    return rows, metrics


METRICS = ["top1", "top3", "mrr", "ambiguity_hit", "rule_coverage", "covered_top1", "covered_mrr",
           "recall_active", "false_alert_rate_NONE", "false_alert_rate_recovered", "precision"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inner-only", action="store_true", help="select on inner folds only; never touch outer test")
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "results" / "p4_baselines" / "small_dataset_v2" / SPLIT)
    args = ap.parse_args()
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if contract["contract"] != BM.CONTRACT:
        raise SystemExit("contract version mismatch")
    sel_rows, all_rows, fold_rows, leak, counts = [], [], [], [], {}
    runs = []
    for profile in ("G1+G2", "G1"):
        data = Data(profile, contract)
        methods = build_methods(data, contract)
        if profile == "G1":
            methods.append(tomography_method(data))
        runs.append((profile, data, methods))
    for profile, data, methods in runs:
        fs = folds(data)
        for fold_id, fold in fs.items():
            train_e, test_e = set(data.exp[fold["train"]]), set(data.exp[fold["test"]])
            inner_e = {e for _k, tr, va, _a, _b in fold["inner"] for e in data.exp[np.concatenate([tr, va])]}
            leak.append({"profile": profile, "outer_fold": fold_id, "train_test_overlap": len(train_e & test_e),
                         "inner_outside_outer_train": len(inner_e - train_e)})
            if train_e & test_e or inner_e - train_e:
                raise SystemExit("leak: test experiments in training or selection")
            counts[f"{profile}/{fold_id}"] = {
                "train_experiments": fold["n_train_exps"], "test_experiments": fold["n_test_exps"],
                "train_samples": len(fold["train"]), "test_samples": len(fold["test"]),
                "test_groups": dict(sorted(Counter(data.group[fold["test"]].tolist()).items())),
                "inner_folds": [{"inner_fold": k, "train_experiments": a, "val_experiments": b} for k, _t, _v, a, b in fold["inner"]]}
            for method in methods:
                prof = TOMO_PROFILE if method.name == "B2_tomography" else profile
                sel = select(method, data, fold)
                sel_rows.append({"profile": prof, "method": method.name, "outer_fold": fold_id,
                                 "det_params": json.dumps(sel["det"]["params"], sort_keys=True),
                                 "det_inner_ap": fmt(sel["det"]["inner_score"]),
                                 "threshold": sel["threshold"], "inner_youden_j": fmt(sel["inner_youden_j"]),
                                 "loc_params": json.dumps(sel["loc"]["params"], sort_keys=True),
                                 "loc_inner_mrr": fmt(sel["loc"]["inner_score"]),
                                 "configs": sel["det"]["configs"]})
                print(f"{prof:6} {method.name:14} fold {fold_id}: inner AP {sel['det']['inner_score']:.4f} "
                      f"MRR {sel['loc']['inner_score']:.4f}", flush=True)
                if args.inner_only:
                    continue
                column = "set_pair_G1" if prof == TOMO_PROFILE else contract["profiles"][profile]["ambiguity_set"]
                rows, met = evaluate(method, data, prof, fold_id, fold, sel, data.ambiguity_sets(column), data.rule_covered)
                all_rows += rows
                fold_rows.append(met)
    if args.inner_only:
        write_csv(ROOT / "data" / "interim" / "p4_dev" / "inner_selection.csv", list(sel_rows[0]), sel_rows)
        print("inner-only: no outer test fold was scored")
        return
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "per_sample_scores.csv", list(all_rows[0]), all_rows)
    write_csv(out / "fold_metrics.csv", list(fold_rows[0]), [{k: fmt(v, 6) for k, v in r.items()} for r in fold_rows])
    write_csv(out / "selection.csv", list(sel_rows[0]), sel_rows)
    summary = summarize(fold_rows)
    (out / "RESULTS.md").write_text(report(summary, counts), encoding="utf-8", newline="\n")
    manifest = {
        "contract": contract["contract"], "contract_sha256": sha256(CONTRACT_PATH),
        "contract_doc_sha256": sha256(ROOT / "docs" / "graph_ai" / "P4_BASELINE_CONTRACT.md"),
        "split": SPLIT, "profiles": ["G1+G2", "G1", TOMO_PROFILE],
        "inputs": {**{f"{p} export manifest": sha256(ROOT / contract["profiles"][p]["export"] / "manifest.json") for p in ("G1+G2", "G1")},
                   **{f"{p} labels manifest": sha256(ROOT / contract["profiles"][p]["export"] / "labels" / "labels_manifest.json")
                      for p in ("G1+G2", "G1")},
                   "splits.csv": sha256(ROOT / "data" / "splits" / "small_dataset_v2" / "splits.csv"),
                   **{f: sha256(EVAL / f) for f in ("inner_validation.csv", "experiment_eval.csv", "sample_eval_G1.csv",
                                                    "sample_eval_G1G2.csv", "eval_manifest.json")},
                   **{f: sha256(DATASET / f) for f in ("pair_window.csv", "graph_schema.json", "experiments.csv")}},
        "code": {rel: sha256(ROOT / rel) for rel in CODE},
        "environment": {"python": platform.python_version(), "numpy": np.__version__, "scikit-learn": sklearn.__version__},
        "fold_counts": counts, "leak_checks": leak,
        "files": {p.name: sha256(p) for p in sorted(out.iterdir()) if p.name != "run_manifest.json"},
    }
    (out / "run_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"results -> {out}")


def summarize(fold_rows):
    by = defaultdict(list)
    for r in fold_rows:
        by[(r["profile"], r["method"])].append(r)
    out = {}
    for key, rs in by.items():
        out[key] = {m: BM.mean_std([r[m] for r in rs]) for m in METRICS}
        out[key]["folds"] = len(rs)
        out[key]["n_active"] = sum(r["n_active"] for r in rs)
    return out


def report(summary, counts):
    def ms(v):
        m, s = v
        return "-" if m is None else f"{m:.3f} ± {s:.3f}"
    L = ["# P4 baselines: SMALL, S1 repetition", "",
         "Contract `p4-baselines-v1` (`configs/p4_baselines_small_S1.json`, `docs/graph_ai/P4_BASELINE_CONTRACT.md`). "
         "Mean ± std over the 3 outer folds. Generated by `scripts/run_p4_baselines.py`.", ""]
    order = ["B0_rules", "B1_LR", "B1_RF", "B1_GB", "B2_zscore", "B3_LR", "B3_GB", "B2_tomography"]
    for title, profiles in (("Same-input comparison", ("G1+G2", "G1")), ("Pair-level reference (different input)", (TOMO_PROFILE,))):
        L += [f"## {title}", ""]
        for p in profiles:
            keys = [(p, m) for m in order if (p, m) in summary]
            L += [f"### Profile `{p}`", "", "**Localization** (all active samples, pessimistic ties)", "",
                  "| method | Top-1 | Top-3 | MRR |", "|---|---|---|---|"]
            L += [f"| {m} | {ms(summary[(p, m)]['top1'])} | {ms(summary[(p, m)]['top3'])} | {ms(summary[(p, m)]['mrr'])} |"
                  for _p, m in keys]
            L += ["", "**Detection**", "", "| method | recall (active) | false alerts NONE | false alerts recovered | precision |",
                  "|---|---|---|---|---|"]
            L += [f"| {m} | {ms(summary[(p, m)]['recall_active'])} | {ms(summary[(p, m)]['false_alert_rate_NONE'])} | "
                  f"{ms(summary[(p, m)]['false_alert_rate_recovered'])} | {ms(summary[(p, m)]['precision'])} |" for _p, m in keys]
            L += ["", "**Reported separately**", "", "| method | ambiguity-set hit | rule coverage | Top-1 on covered | MRR on covered |",
                  "|---|---|---|---|---|"]
            L += [f"| {m} | {ms(summary[(p, m)]['ambiguity_hit'])} | {ms(summary[(p, m)]['rule_coverage'])} | "
                  f"{ms(summary[(p, m)]['covered_top1'])} | {ms(summary[(p, m)]['covered_mrr'])} |" for _p, m in keys]
            L.append("")
    L += ["## Fold counts", "", "| profile/fold | train exps | test exps | test samples | test groups | inner folds (train/val exps) |",
          "|---|---|---|---|---|---|"]
    for k, c in counts.items():
        groups = ", ".join(f"{g} {n}" for g, n in c["test_groups"].items())
        inner = "; ".join("{}: {}/{}".format(i["inner_fold"], i["train_experiments"], i["val_experiments"])
                          for i in c["inner_folds"])
        L.append(f"| {k} | {c['train_experiments']} | {c['test_experiments']} | {c['test_samples']} | {groups} | {inner} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
