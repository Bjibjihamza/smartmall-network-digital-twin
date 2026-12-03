#!/usr/bin/env python3
"""P4 baselines on SMALL under S1, S3_location and S3_grouped_G1G2 (contract p4-baselines-v2).

    python scripts/run_p4_location.py                       # all three splits
    python scripts/run_p4_location.py --split S3_location   # one split
    python scripts/run_p4_location.py --inner-only          # selection on inner folds only

Protocol: docs/graph_ai/P4_LOCATION_SPLITS_PROTOCOL.md, configs/p4_baselines_small_location.json.
Every method B0-B3 is the frozen v1 implementation, imported from scripts/run_p4_baselines.py
(pinned by SHA-256); this script adds the F0_freq baseline, closed-set scorability checks and the
breakouts. It never writes the completed v1 run in data/results/p4_baselines/.

Output, deterministic, in data/results/p4_baselines_v2/small_dataset_v2/<split>/:
    per_sample_scores.csv, fold_metrics.csv, breakouts.csv, scorability.csv, selection.csv,
    run_manifest.json, RESULTS.md
and data/results/p4_baselines_v2/small_dataset_v2/COMPARISON.md once all three splits exist.
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import platform
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import sklearn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall import benchmark as BM  # noqa: E402

CONTRACT_PATH = ROOT / "configs" / "p4_baselines_small_location.json"
DOC_PATH = ROOT / "docs" / "graph_ai" / "P4_LOCATION_SPLITS_PROTOCOL.md"
DATASET = ROOT / "data" / "processed" / "small_dataset_v2"
EVAL = ROOT / "data" / "eval_meta" / "small_dataset_v2"
OUT_ROOT = ROOT / "data" / "results" / "p4_baselines_v2" / "small_dataset_v2"
V1_OUT = ROOT / "data" / "results" / "p4_baselines" / "small_dataset_v2" / "S1_repetition"
SPLITS = ("S1_repetition", "S3_location", "S3_grouped_G1G2")
CLOSED_SET = ("B1_LR", "B1_RF", "B1_GB", "F0_freq")
ORDER = ["B0_rules", "B1_LR", "B1_RF", "B1_GB", "B2_zscore", "B3_LR", "B3_GB", "F0_freq", "B2_tomography"]
FOCUS = ["F0_freq", "B1_RF", "B3_GB"]
CODE = ("scripts/run_p4_location.py",)


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_contracts():
    v2 = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    ext = v2["extends"]
    if sha256(ROOT / ext["config"]) != ext["config_sha256"]:
        raise SystemExit(f"{ext['config']} differs from the v1 contract pinned in {CONTRACT_PATH.name}")
    for rel, h in ext["frozen_code_sha256"].items():
        if sha256(ROOT / rel) != h:
            raise SystemExit(f"{rel} differs from the frozen v1 code pinned in {CONTRACT_PATH.name}")
    v1 = json.loads((ROOT / ext["config"]).read_text(encoding="utf-8"))
    return v1, v2


def import_v1():
    spec = importlib.util.spec_from_file_location("run_p4_baselines", ROOT / "scripts" / "run_p4_baselines.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


R = import_v1()


# ------------------------------------------------------------------------------------------ F0_freq
class Freq:
    """Training-fold target frequency: score[c] = active training samples whose target is c."""
    learned = True
    det_grid = loc_grid = [{}]
    name = "F0_freq"

    def __init__(self, data):
        self.data = data

    def counts(self, tr):
        d = self.data
        act = tr[d.active[tr] == 1]
        return np.bincount(d.target[act], minlength=len(d.candidates)).astype(float)

    def det(self, tr, va, params):
        return None

    def loc(self, tr, va, params):
        return np.tile(self.counts(tr), (len(va), 1))


def scorable(method, data, tr):
    """Candidates the method can score after fitting on ``tr`` (closed-set rule), as a set of indices."""
    C = len(data.candidates)
    if method.name in CLOSED_SET:
        act = tr[data.active[tr] == 1]
        return set(np.unique(data.target[act]).tolist())
    return set(range(C))


# ------------------------------------------------------------------------------------------ folds
def split_rows(split):
    path = ROOT / "data" / "splits" / "small_dataset_v2" / (
        "S3_grouped_G1G2/splits.csv" if split == "S3_grouped_G1G2" else "splits.csv")
    return path, [r for r in R.read_csv(path) if r["split"] == split]


def folds(data, split):
    _path, rows = split_rows(split)
    test_fold = {r["experiment_id"]: r["fold"] for r in rows if r["role"] == "test"}
    if sorted(test_fold) != sorted(set(data.exp.tolist())):
        raise SystemExit(f"{split}: test folds do not cover every exported experiment once")
    inner = defaultdict(lambda: defaultdict(lambda: {"inner_train": set(), "inner_val": set()}))
    modes = defaultdict(Counter)
    for r in R.read_csv(EVAL / "inner_validation.csv"):
        if r["split"] == split:
            inner[r["outer_fold"]][r["inner_fold"]][r["role"]].add(r["experiment_id"])
            if r["role"] == "inner_val":
                modes[r["outer_fold"]][r["mode"]] += 1
    out = {}
    for f in sorted(set(test_fold.values())):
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


# ------------------------------------------------------------------------------------------ selection
def select(method, data, fold):
    if method.name != "F0_freq":
        return R.select(method, data, fold)
    inner = fold["inner"]
    pooled_idx = np.concatenate([va for _k, _tr, va, _a, _b in inner])
    pooled = np.concatenate([method.loc(tr, va, {}) for _k, tr, va, _a, _b in inner])
    act = data.active[pooled_idx] == 1
    mrr = BM.localization_summary(R.ranks_of(pooled[act], data.target[pooled_idx][act]))["mrr"]
    return {"det": {"params": {}, "inner_score": None, "configs": 1},
            "loc": {"params": {}, "inner_score": mrr, "configs": 1},
            "threshold": None, "inner_youden_j": None}


# ------------------------------------------------------------------------------------------ evaluation
def summary(ranks, hits):
    s = BM.localization_summary(ranks)
    s["ambiguity_hit"] = sum(hits) / len(hits) if hits else None
    return s


def evaluate(method, data, profile, split, fold_id, fold, sel, amb, fam_absent, exp_family):
    tr, te = fold["train"], fold["test"]
    det = method.det(tr, te, sel["det"]["params"])
    cand = method.loc(tr, te, sel["loc"]["params"])
    alarm = BM.alarms(det, sel["threshold"]) if det is not None else None
    can = scorable(method, data, tr)
    constant = [c for c in range(cand.shape[1]) if np.unique(np.round(cand[:, c], BM.ROUND)).size == 1]
    rows, buckets = [], defaultdict(lambda: ([], []))
    for j, i in enumerate(te):
        r = {"profile": profile, "method": method.name, "outer_fold": fold_id, "sample_index": int(i),
             "experiment_id": data.samples[i]["experiment_id"], "window_id": data.samples[i]["window_id"],
             "group": data.group[i], "target": data.candidates[data.target[i]] if data.active[i] else "",
             "det_score": round(float(det[j]), BM.ROUND) if det is not None else "",
             "threshold": sel["threshold"] if det is not None else "", "alarm": alarm[j] if det is not None else "",
             "rank": "", "top_set": "", "ambiguity_hit": "", "rule_covered": int(data.rule_covered[i])}
        if data.active[i]:
            rk = BM.pessimistic_rank(cand[j], data.target[i])
            hit = BM.ambiguity_hit(cand[j], amb[i])
            r.update(rank=rk, top_set="|".join(data.candidates[c] for c in BM.top_set(cand[j])), ambiguity_hit=int(hit))
            keys = ["all_active", "ambiguous" if len(amb[i]) > 1 else "unambiguous"]
            if exp_family[data.exp[i]] in fam_absent:
                keys.append("family_absent")
            if data.target[i] not in can:
                keys.append("unscorable_target")
            for k in keys:
                buckets[k][0].append(rk)
                buckets[k][1].append(int(hit))
        for c, name in enumerate(data.candidates):
            r[f"s_{name}"] = round(float(cand[j][c]), BM.ROUND)
        r["target_scorable"] = int(data.target[i] in can) if data.active[i] else ""
        rows.append(r)
    head = summary(*buckets["all_active"])
    detm = (BM.detection_summary(alarm, data.active[te].tolist(), data.group[te].tolist()) if alarm is not None
            else {k: None for k in ("recall_active", "false_alert_rate_NONE", "false_alert_rate_recovered",
                                    "precision", "alarms")} | {"n_NONE": int((data.group[te] == "NONE").sum()),
                                                                "n_recovered": int((data.group[te] == "recovered").sum())})
    unscorable = sorted(set(range(len(data.candidates))) - can)
    metrics = {"split": split, "profile": profile, "method": method.name, "outer_fold": fold_id,
               "n_train_experiments": fold["n_train_exps"], "n_test_experiments": fold["n_test_exps"],
               "n_test_samples": len(te), "n_active": head["n"], "top1": head["top1"], "top3": head["top3"],
               "mrr": head["mrr"], "ambiguity_hit": head["ambiguity_hit"],
               **{k: detm[k] for k in ("recall_active", "false_alert_rate_NONE", "false_alert_rate_recovered",
                                       "precision", "n_NONE", "n_recovered", "alarms")},
               "closed_set": int(method.name in CLOSED_SET),
               "n_unscorable_target": len(buckets["unscorable_target"][0]),
               "families_absent_from_train": "|".join(sorted(fam_absent))}
    brk = []
    for k in ("all_active", "ambiguous", "unambiguous", "family_absent", "unscorable_target"):
        s = summary(*buckets[k])
        brk.append({"split": split, "profile": profile, "method": method.name, "outer_fold": fold_id, "breakout": k,
                    "n": s["n"], "top1": s["top1"], "top3": s["top3"], "mrr": s["mrr"],
                    "ambiguity_hit": s["ambiguity_hit"]})
    sc = {"split": split, "profile": profile, "method": method.name, "outer_fold": fold_id,
          "closed_set": int(method.name in CLOSED_SET),
          "unscorable_candidates": "|".join(data.candidates[c] for c in unscorable),
          "constant_score_candidates": "|".join(data.candidates[c] for c in constant),
          "test_targets": "|".join(sorted({data.candidates[data.target[i]] for i in te if data.active[i]})),
          "active_with_unscorable_target": len(buckets["unscorable_target"][0]),
          "n_active": head["n"]}
    return rows, metrics, brk, sc


# ------------------------------------------------------------------------------------------ run
def run_split(split, v1, v2, runs, args):
    out = OUT_ROOT / split
    exps = {e["experiment_id"]: e for e in R.read_csv(DATASET / "experiments.csv")}
    exp_family = {e: x["fault_family"] for e, x in exps.items()}
    sel_rows, all_rows, fold_rows, brk_rows, sc_rows, leak, counts = [], [], [], [], [], [], {}
    for profile, data, methods in runs:
        fs = folds(data, split)
        for fold_id, fold in fs.items():
            train_e, test_e = set(data.exp[fold["train"]]), set(data.exp[fold["test"]])
            inner_e = {e for _k, tr, va, _a, _b in fold["inner"] for e in data.exp[np.concatenate([tr, va])]}
            train_t = {exps[e]["fault_target"] for e in train_e} - {""}
            test_t = {exps[e]["fault_target"] for e in test_e} - {""}
            leak.append({"profile": profile, "outer_fold": fold_id, "train_test_overlap": len(train_e & test_e),
                         "inner_outside_outer_train": len(inner_e - train_e),
                         "test_targets_faulted_in_train": len(train_t & test_t)})
            if train_e & test_e or inner_e - train_e:
                raise SystemExit("leak: test experiments in training or selection")
            if split != "S1_repetition" and train_t & test_t:
                raise SystemExit(f"{split}: a test target is faulted in training")
            fam_absent = {exp_family[e] for e in test_e} - {exp_family[e] for e in train_e}
            counts[f"{profile}/{fold_id}"] = {
                "train_experiments": fold["n_train_exps"], "test_experiments": fold["n_test_exps"],
                "train_samples": len(fold["train"]), "test_samples": len(fold["test"]),
                "test_groups": dict(sorted(Counter(data.group[fold["test"]].tolist()).items())),
                "test_targets": sorted(test_t), "families_absent_from_train": sorted(fam_absent),
                "inner_folds": [{"inner_fold": k, "train_experiments": a, "val_experiments": b}
                                for k, _t, _v, a, b in fold["inner"]],
                "inner_val_modes": fold["inner_modes"]}
            for method in methods:
                prof = R.TOMO_PROFILE if method.name == "B2_tomography" else profile
                sel = select(method, data, fold)
                sel_rows.append({"split": split, "profile": prof, "method": method.name, "outer_fold": fold_id,
                                 "det_params": json.dumps(sel["det"]["params"], sort_keys=True),
                                 "det_inner_ap": R.fmt(sel["det"]["inner_score"]),
                                 "threshold": "" if sel["threshold"] is None else sel["threshold"],
                                 "inner_youden_j": R.fmt(sel["inner_youden_j"]),
                                 "loc_params": json.dumps(sel["loc"]["params"], sort_keys=True),
                                 "loc_inner_mrr": R.fmt(sel["loc"]["inner_score"]), "configs": sel["det"]["configs"]})
                print(f"{split:16} {prof:6} {method.name:14} fold {fold_id}: inner MRR "
                      f"{sel['loc']['inner_score']:.4f}", flush=True)
                if args.inner_only:
                    continue
                column = "set_pair_G1" if prof == R.TOMO_PROFILE else v1["profiles"][profile]["ambiguity_set"]
                rows, met, brk, sc = evaluate(method, data, prof, split, fold_id, fold, sel,
                                              data.ambiguity_sets(column), fam_absent, exp_family)
                all_rows += rows
                fold_rows.append(met)
                brk_rows += brk
                sc_rows.append(sc)
    if args.inner_only:
        R.write_csv(ROOT / "data" / "interim" / "p4_dev" / f"inner_selection_v2_{split}.csv", list(sel_rows[0]), sel_rows)
        return None
    v1_check = check_against_v1(all_rows) if split == "S1_repetition" else None
    out.mkdir(parents=True, exist_ok=True)
    R.write_csv(out / "per_sample_scores.csv", list(all_rows[0]), all_rows)
    R.write_csv(out / "fold_metrics.csv", list(fold_rows[0]), [{k: R.fmt(v, 6) for k, v in r.items()} for r in fold_rows])
    R.write_csv(out / "breakouts.csv", list(brk_rows[0]), [{k: R.fmt(v, 6) for k, v in r.items()} for r in brk_rows])
    R.write_csv(out / "scorability.csv", list(sc_rows[0]), sc_rows)
    R.write_csv(out / "selection.csv", list(sel_rows[0]), sel_rows)
    (out / "RESULTS.md").write_text(report(split, fold_rows, brk_rows, sc_rows, counts), encoding="utf-8", newline="\n")
    split_path, _ = split_rows(split)
    manifest = {
        "contract": v2["contract"], "contract_sha256": sha256(CONTRACT_PATH), "contract_doc_sha256": sha256(DOC_PATH),
        "extends": v2["extends"], "split": split, "profiles": ["G1+G2", "G1", R.TOMO_PROFILE],
        "inputs": {**{f"{p} export manifest": sha256(ROOT / v1["profiles"][p]["export"] / "manifest.json") for p in ("G1+G2", "G1")},
                   **{f"{p} labels manifest": sha256(ROOT / v1["profiles"][p]["export"] / "labels" / "labels_manifest.json")
                      for p in ("G1+G2", "G1")},
                   "split manifest": sha256(split_path),
                   **{f: sha256(EVAL / f) for f in ("inner_validation.csv", "experiment_eval.csv", "sample_eval_G1.csv",
                                                    "sample_eval_G1G2.csv", "eval_manifest.json")},
                   **{f: sha256(DATASET / f) for f in ("pair_window.csv", "graph_schema.json", "experiments.csv")}},
        "code": {rel: sha256(ROOT / rel) for rel in CODE + R.CODE},
        "environment": {"python": platform.python_version(), "numpy": np.__version__, "scikit-learn": sklearn.__version__},
        "fold_counts": counts, "leak_checks": leak, "v1_reproduction": v1_check,
        "files": {p.name: sha256(p) for p in sorted(out.iterdir()) if p.name != "run_manifest.json"},
    }
    (out / "run_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"{split}: results -> {out}")
    return fold_rows, brk_rows, sc_rows


def check_against_v1(rows):
    """The v2 S1 rerun must reproduce every v1 per-sample row (v1 columns, v1 methods) exactly."""
    ref = R.read_csv(V1_OUT / "per_sample_scores.csv")
    if not ref:
        raise SystemExit("completed v1 S1 run not found")
    cols = list(ref[0])
    v1_methods = {(r["profile"], r["method"]) for r in ref}
    got = [{c: str(r[c]) for c in cols} for r in rows if (r["profile"], r["method"]) in v1_methods]
    key = lambda r: (r["profile"], r["method"], r["outer_fold"], int(r["sample_index"]))  # noqa: E731
    got, ref = sorted(got, key=key), sorted(ref, key=key)
    if got != ref:
        bad = next(((a, b) for a, b in zip(got, ref) if a != b), None)
        raise SystemExit(f"v2 S1 rerun does not reproduce the v1 run (rows {len(got)} vs {len(ref)}): {bad}")
    return {"rows_compared": len(ref), "methods": len(v1_methods), "identical": True,
            "v1_run_manifest_sha256": sha256(V1_OUT / "run_manifest.json")}


# ------------------------------------------------------------------------------------------ report
def f3(x):
    return "-" if x is None or x == "" else f"{float(x):.3f}"


def ms(values):
    m, s = BM.mean_std([None if v in (None, "") else float(v) for v in values])
    return "-" if m is None else f"{m:.3f} ± {s:.3f}"


def report(split, fold_rows, brk_rows, sc_rows, counts):
    closed = split != "S1_repetition"
    L = [f"# P4 baselines v2: SMALL, `{split}`", "",
         "Contract `p4-baselines-v2` (`configs/p4_baselines_small_location.json`, "
         "`docs/graph_ai/P4_LOCATION_SPLITS_PROTOCOL.md`); methods B0-B3 are the frozen v1 implementations. "
         "Pessimistic ties. Generated by `scripts/run_p4_location.py`.", ""]
    if closed:
        L += ["**Closed-set limitation.** Every test target of this split is never faulted in training. B1 (13-way "
              "classifier) and F0_freq can only score training classes, so the true target always scores 0 and "
              "ranks 13 under the pessimistic tie policy: Top-1 = Top-3 = 0 and MRR = 1/13 = 0.077 by construction. "
              "Rows marked ✱ carry this limitation; they say nothing about the data.", ""]
    by = defaultdict(dict)
    for r in fold_rows:
        by[(r["profile"], r["method"])][r["outer_fold"]] = r
    fold_ids = sorted({r["outer_fold"] for r in fold_rows})
    for title, profiles in (("Same-input methods", ("G1+G2", "G1")), ("Pair-level reference (different input)", (R.TOMO_PROFILE,))):
        L += [f"## {title}", ""]
        for p in profiles:
            keys = [m for m in ORDER if (p, m) in by]
            star = lambda m: m + (" ✱" if closed and m in CLOSED_SET else "")  # noqa: E731
            L += [f"### `{p}`: localization on all active windows, Top-1 / Top-3 / MRR", "",
                  "| method | " + " | ".join(f"fold {f}" for f in fold_ids) + " | mean ± std MRR |",
                  "|---|" + "---|" * (len(fold_ids) + 1)]
            for m in keys:
                rs = by[(p, m)]
                L.append(f"| {star(m)} | " + " | ".join(f"{f3(rs[f]['top1'])} / {f3(rs[f]['top3'])} / {f3(rs[f]['mrr'])}"
                                                        for f in fold_ids) + f" | {ms([rs[f]['mrr'] for f in fold_ids])} |")
            L += ["", f"### `{p}`: ambiguity-set hit · detection recall · false alerts NONE · false alerts recovered", "",
                  "| method | " + " | ".join(f"fold {f}" for f in fold_ids) + " |", "|---|" + "---|" * len(fold_ids)]
            for m in keys:
                rs = by[(p, m)]
                cells = []
                for f in fold_ids:
                    r = rs[f]
                    fa_n = "-" if r["false_alert_rate_NONE"] is None else round(r["false_alert_rate_NONE"] * r["n_NONE"])
                    fa_r = "-" if r["false_alert_rate_recovered"] is None else round(r["false_alert_rate_recovered"] * r["n_recovered"])
                    cells.append(f"{f3(r['ambiguity_hit'])} · {f3(r['recall_active'])} · {fa_n}/{r['n_NONE']} · {fa_r}/{r['n_recovered']}")
                L.append(f"| {star(m)} | " + " | ".join(cells) + " |")
            L.append("")
    L += ["## Breakouts (Top-1 / Top-3 / MRR, n active windows)", ""]
    bb = defaultdict(dict)
    for r in brk_rows:
        bb[(r["profile"], r["method"], r["breakout"])][r["outer_fold"]] = r
    for p in ("G1+G2", "G1", R.TOMO_PROFILE):
        keys = [m for m in ORDER if (p, m, "all_active") in bb]
        if not keys:
            continue
        L += [f"### `{p}`", "", "| method | breakout | " + " | ".join(f"fold {f}" for f in fold_ids) + " |",
              "|---|---|" + "---|" * len(fold_ids)]
        for m in keys:
            for k in ("ambiguous", "unambiguous", "family_absent", "unscorable_target"):
                rs = bb[(p, m, k)]
                if all(rs[f]["n"] == 0 for f in fold_ids):
                    continue
                L.append(f"| {m} | {k} | " + " | ".join(
                    "-" if rs[f]["n"] == 0 else f"{f3(rs[f]['top1'])} / {f3(rs[f]['top3'])} / {f3(rs[f]['mrr'])} (n {rs[f]['n']}, set hit {f3(rs[f]['ambiguity_hit'])})"
                    for f in fold_ids) + " |")
        L.append("")
    L += ["## Scorability", "",
          "Unscorable = candidates a closed-set method cannot output after training on that fold. "
          "Constant = candidates whose score is identical over every test sample of the fold (empirical).", "",
          "| profile | method | fold | test targets | unscorable | active windows with unscorable target | constant score |",
          "|---|---|---|---|---|---|---|"]
    for r in sc_rows:
        if r["unscorable_candidates"] or r["constant_score_candidates"]:
            L.append(f"| {r['profile']} | {r['method']} | {r['outer_fold']} | {r['test_targets']} | "
                     f"{r['unscorable_candidates'] or '-'} | {r['active_with_unscorable_target']}/{r['n_active']} | "
                     f"{r['constant_score_candidates'] or '-'} |")
    L += ["", "Methods not listed score every candidate with a non-constant score in every fold.", "",
          "## Fold counts", "", "| profile/fold | train / test exps | test samples | test targets | families absent from train | inner folds (train/val exps) | inner-val modes |",
          "|---|---|---|---|---|---|---|"]
    for k, c in counts.items():
        groups = ", ".join(f"{g} {n}" for g, n in c["test_groups"].items())
        inner = "; ".join("{}: {}/{}".format(i["inner_fold"], i["train_experiments"], i["val_experiments"]) for i in c["inner_folds"])
        modes = ", ".join(f"{m} {n}" for m, n in c["inner_val_modes"].items())
        L.append(f"| {k} | {c['train_experiments']} / {c['test_experiments']} | {c['test_samples']} ({groups}) | "
                 f"{', '.join(c['test_targets'])} | {', '.join(c['families_absent_from_train']) or '-'} | {inner} | {modes} |")
    return "\n".join(L) + "\n"


def comparison():
    rows, brk = [], []
    for split in SPLITS:
        d = OUT_ROOT / split
        if not (d / "fold_metrics.csv").is_file():
            return
        rows += R.read_csv(d / "fold_metrics.csv")
        brk += R.read_csv(d / "breakouts.csv")
    L = ["# P4 baselines v2 (SMALL): frequency prior vs B1 RF vs B3 GB across splits", "",
         "Exact Top-1 / Top-3 / MRR, mean ± std over 3 outer folds, pessimistic ties. ✱ = closed-set method on a split "
         "whose test targets are never faulted in training (rank 13 by construction). Per-fold numbers: each split's "
         "RESULTS.md and fold_metrics.csv.", ""]
    for p in ("G1+G2", "G1"):
        L += [f"## `{p}`", "", "| split | breakout | " + " | ".join(FOCUS) + " |", "|---|---|" + "---|" * len(FOCUS)]
        for split in SPLITS:
            for k in ("all_active", "ambiguous", "unambiguous", "family_absent"):
                sel = [r for r in brk if r["split"] == split and r["profile"] == p and r["breakout"] == k]
                if not sel or all(int(r["n"]) == 0 for r in sel):
                    continue
                cells = []
                for m in FOCUS:
                    rs = [r for r in sel if r["method"] == m and int(r["n"]) > 0]
                    n = sum(int(r["n"]) for r in rs)
                    star = " ✱" if split != "S1_repetition" and m in CLOSED_SET else ""
                    cells.append(f"{ms([r['top1'] for r in rs])} / {ms([r['top3'] for r in rs])} / {ms([r['mrr'] for r in rs])} (n {n}){star}")
                L.append(f"| {split} | {k} | " + " | ".join(cells) + " |")
        L.append("")
    L += ["## Pair-level reference: B2_tomography (`pair_G1`, different input)", "", "| split | Top-1 | Top-3 | MRR | set hit |",
          "|---|---|---|---|---|"]
    for split in SPLITS:
        rs = [r for r in rows if r["split"] == split and r["method"] == "B2_tomography"]
        L.append(f"| {split} | {ms([r['top1'] for r in rs])} | {ms([r['top3'] for r in rs])} | {ms([r['mrr'] for r in rs])} | "
                 f"{ms([r['ambiguity_hit'] for r in rs])} |")
    (OUT_ROOT / "COMPARISON.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
    print(f"comparison -> {OUT_ROOT / 'COMPARISON.md'}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", choices=SPLITS, action="append")
    ap.add_argument("--inner-only", action="store_true", help="select on inner folds only; never touch outer test")
    args = ap.parse_args()
    v1, v2 = load_contracts()
    if v2["completed_v1_run"]["run_manifest_sha256"] != sha256(V1_OUT / "run_manifest.json"):
        raise SystemExit("the completed v1 S1 run changed on disk")
    runs = []
    for profile in ("G1+G2", "G1"):
        data = R.Data(profile, v1)
        methods = R.build_methods(data, v1) + [Freq(data)]
        if profile == "G1":
            methods.append(R.tomography_method(data))
        runs.append((profile, data, methods))
    for split in args.split or SPLITS:
        run_split(split, v1, v2, runs, args)
    if not args.inner_only:
        comparison()
    if v2["completed_v1_run"]["run_manifest_sha256"] != sha256(V1_OUT / "run_manifest.json"):
        raise SystemExit("the completed v1 S1 run changed during this run")


if __name__ == "__main__":
    main()
