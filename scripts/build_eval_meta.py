#!/usr/bin/env python3
"""Build evaluation metadata for recorded G1 and G1+G2 exports (P3 step 3). Needs numpy.

    python scripts/build_eval_meta.py data/processed/small_dataset_v2 data/processed/dataset-large-phase4c-final

Reads the recorded exports in data/interim/graph_tensors/<dataset>/{G1,G1_G2}__recorded/ (run
scripts/export_graph_tensors.py first), the split manifests in data/splits/<dataset>/, and each
experiment's incident.json/topology.json (raw evidence, for the structural predictor).

Writes, deterministically (rerunning gives the same bytes):
  data/eval_meta/<dataset>/
    sample_eval_G1.csv, sample_eval_G1G2.csv   rule-based observability per exported sample
    experiment_eval.csv                        structural candidate sets per experiment
    empirical_similarity_G1.json, _G1G2.json   per outer S1 fold, from training experiments only
    inner_validation.csv                       inner-validation assignments for every outer fold
    eval_manifest.json                         rules, tolerances, coverage, input/code hashes
    EVAL_REPORT.md                             coverage tables
  data/splits/<dataset>/S3_grouped_G1G2/       a separate outer split (existing manifests untouched)
    splits.csv, splits_manifest.json, SPLITS_REPORT.md

Nothing here is a model input: the exporter never reads these files (tests enforce it).
"""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall import ambiguity as A  # noqa: E402
from smartmall import campaign_design as CD  # noqa: E402
from smartmall import splits as SP  # noqa: E402
from smartmall.paths import resolve  # noqa: E402

CODE = ("src/smartmall/ambiguity.py", "src/smartmall/splits.py", "scripts/build_eval_meta.py")
PROFILES = {"G1": "G1__recorded", "G1G2": "G1_G2__recorded"}
SET_KINDS = ("pair_G1", "device_G1", "device_G1G2", "perfect_G1", "perfect_G1G2")
OFFICIAL = {"G1": "device_G1", "G1G2": "device_G1G2"}
FAMILIES = ["LINK_FAILURE", "LINK_DELAY", "LINK_LOSS", "LINK_BANDWIDTH", "NODE_FAILURE", "SWITCH_BLACKHOLE"]
THIN_INNER_VAL = 5          # inner validation folds with fewer experiments are flagged "thin"


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def write_csv(path, fields, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8", newline="\n")


def load_export(d):
    a = {p.stem: np.load(p) for p in (d / "features").glob("*.npy")}
    a.update({p.stem: np.load(p) for p in (d / "labels").glob("*.npy")})
    a["node_kind"] = np.load(d / "graph" / "node_kind.npy")
    a["samples"] = read(d / "samples.csv")
    a["manifest"] = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    return a


# ------------------------------------------------------------------ rule-based observability
def rule_flags(a, with_g2):
    n_dev = a["X_dev"].shape[1]
    hosts = a["node_kind"][:n_dev] == 1
    D, M = a["D_dev"][:, hosts, :].astype(np.float64), a["MD_dev"][:, hosts, :].astype(bool)
    f = {"g1_reach": ((D[:, :, 0] < 0) & M[:, :, 0]).any(1),
         "g1_loss": ((D[:, :, 1] > 0) & M[:, :, 1]).any(1),
         "g1_rtt_marginal": ((D[:, :, 2] >= A.RTT_MARGINAL_MS) & M[:, :, 2]).any(1),
         "g1_rtt_visible": ((D[:, :, 2] >= A.RTT_VISIBLE_MS) & M[:, :, 2]).any(1)}
    f["observable_marginal"] = f["g1_reach"] | f["g1_loss"] | f["g1_rtt_marginal"]
    f["observable_visible"] = f["g1_reach"] | f["g1_loss"] | f["g1_rtt_visible"]
    if with_g2:
        names = a["manifest"]["features"]["interface_end"]
        g2 = np.zeros(len(a["samples"]), bool)
        changed = np.zeros(a["X_end"].shape[:2], bool)
        for c in ("rx_mbps", "tx_mbps"):
            i = names.index(c)
            X, Dl, Ml = (a["X_end"][:, :, i].astype(np.float64), a["D_end"][:, :, i].astype(np.float64),
                         a["MD_end"][:, :, i].astype(bool))
            hit = (np.abs(Dl) >= np.maximum(A.G2_ABS_MBPS, A.G2_REL * np.abs(X - Dl))) & Ml
            changed |= hit
            g2 |= hit.any(1)
        f["g2_rate"] = g2
        # documented signal, not a rule: interfaces whose packet rate fell from >0 to exactly 0
        pps = [names.index("rx_pps"), names.index("tx_pps")]
        Xp, Dp, Mp = a["X_end"][:, :, pps].astype(np.float64), a["D_end"][:, :, pps].astype(np.float64), \
            a["MD_end"][:, :, pps].astype(bool)
        silenced = ((Xp == 0) & (Xp - Dp > 0) & Mp).any(2)
        f["pps_silenced_interfaces"] = silenced.sum(1)
        f["observable_marginal"] = f["observable_marginal"] | g2
        f["observable_visible"] = f["observable_visible"] | g2
        f["_changed"] = changed
    return f


# ------------------------------------------------------------------ structural sets
def structural(dataset_dir, exps):
    cache, out = {}, {}
    v2 = next(e for e in exps if e["protocol_version"] != "small_link_v1")
    for e in exps:
        if e["fault_family"] == "NONE":
            continue
        folder = resolve(e["raw_relative_path"])
        gt = json.loads((folder / "incident.json").read_text(encoding="utf-8"))
        spec_folder = folder if (folder / "topology.json").is_file() else resolve(v2["raw_relative_path"])
        spec = json.loads((spec_folder / "topology.json").read_text(encoding="utf-8-sig"))
        ctx = A.context(gt, spec)
        params = (gt.get("scenario") or {}).get("params") or {}
        load = float(e["offered_mbps"])
        key = (e["fault_family"], e["fault_target"], json.dumps(params, sort_keys=True), load,
               json.dumps(ctx["flow"]), json.dumps(ctx["pairs"]), json.dumps(ctx["fwd"], sort_keys=True, default=str))
        if key not in cache:
            sets, own = A.candidate_sets(spec, ctx, e["fault_family"], e["fault_target"], params, load)
            flow = own["device_G1G2"][1]
            predicted_links = sorted({l for comp in flow for part in comp[1:] if isinstance(part, tuple) for l in part})
            cache[key] = {"sets": sets, "pred_obs_G1": CD.observability(own["pair_G1"]),
                          "predicted_flow_links": predicted_links,
                          "undetectable_G1": not own["device_G1"],
                          "undetectable_G1G2": not own["device_G1G2"][0] and not own["device_G1G2"][1]}
        out[e["experiment_id"]] = dict(cache[key])
    return out


# ------------------------------------------------------------------ S3 grouped
def target_groups(exps, struct, kind, detectable_only=True):
    """Union-find of recorded targets over structural sets.

    detectable_only: skip the sets of experiments whose own prediction is empty under this kind
    (undetectable faults "match" every other undetectable candidate, i.e. they look like no fault;
    they carry no location information to leak, and joining through them merges unrelated targets).
    """
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    recorded = {e["fault_target"] for e in exps if e["fault_target"]}
    for t in sorted(recorded):
        find(t)
    undetectable = "undetectable_G1G2" if kind.endswith("G1G2") else "undetectable_G1"
    for e in exps:
        if e["experiment_id"] in struct:
            if detectable_only and struct[e["experiment_id"]][undetectable]:
                continue
            for t in struct[e["experiment_id"]]["sets"][kind]:
                if t in recorded:
                    parent[find(t)] = find(e["fault_target"])
    groups = defaultdict(list)
    for t in sorted(recorded):
        groups[find(t)].append(t)
    return {min(v): sorted(v) for v in groups.values()}


def s3_grouped(exps, s1, groups):
    fold_ids = sorted(set(s1.values()), key=lambda f: (len(f), f))
    member = {t: g for g, ts in groups.items() for t in ts}
    count = Counter(member[e["fault_target"]] for e in exps if e["fault_target"])
    load = {f: 0 for f in fold_ids}
    gfold = {}
    for g in sorted(count, key=lambda g: (-count[g], g)):
        f = min(fold_ids, key=lambda f: (load[f], fold_ids.index(f)))
        gfold[g] = f
        load[f] += count[g]
    return {e["experiment_id"]: gfold[member[e["fault_target"]]] if e["fault_target"] else s1[e["experiment_id"]]
            for e in exps}, gfold


# ------------------------------------------------------------------ inner validation
def inner_assignments(exps, rows, s1, groups):
    by_id = {e["experiment_id"]: e for e in exps}
    member = {t: g for g, ts in groups.items() for t in ts}
    folds = defaultdict(lambda: {"test": set(), "train": set()})
    for split, fold, exp, role in rows:
        folds[(split, fold)][role].add(exp)
    out, flags = [], []
    for (split, fold), r in sorted(folds.items()):
        train = sorted(r["train"])
        rep_groups = sorted({s1[x] for x in train}, key=lambda f: (len(f), f))
        assign, mode = {}, {}
        if split == "S1_repetition":
            for x in train:
                assign[x], mode[x] = s1[x], "holdout_repetition"
        elif split == "S2_severity":
            fam, _, level = fold.partition(":")
            if fam == "load":
                loads = Counter(by_id[x]["offered_mbps"] for x in train)
                common = max(sorted(loads), key=lambda k: loads[k])
                others = sorted((l for l in loads if l != common), key=float)
                for x in train:
                    ld = by_id[x]["offered_mbps"]
                    if others:
                        assign[x], mode[x] = (f"load:{ld}" if ld in others else "train_only"), "holdout_load"
                    else:
                        assign[x], mode[x] = s1[x], "fallback_repetition"
                if not others:
                    flags.append((split, fold, "load", "fallback_repetition", "no other non-majority load in train"))
            else:
                levels = sorted({by_id[x]["level"] for x in train if by_id[x]["fault_family"] == fam})
                ok = len(levels) >= 2
                for x in train:
                    if by_id[x]["fault_family"] == fam and ok:
                        assign[x], mode[x] = f"{fam}:{by_id[x]['level']}", "holdout_level"
                    elif ok:
                        assign[x], mode[x] = "train_only", "holdout_level"
                    else:
                        assign[x], mode[x] = s1[x], "fallback_repetition"
                if not ok:
                    flags.append((split, fold, fam, "fallback_repetition",
                                  f"{len(levels)} other {fam} level(s) in train: holding it out removes the family"))
        else:                              # S3 target-level or grouped: hold out structural groups
            k = max(2, len(rep_groups) - 1)
            fam_groups = defaultdict(set)
            for x in train:
                if by_id[x]["fault_target"]:
                    fam_groups[by_id[x]["fault_family"]].add(member[by_id[x]["fault_target"]])
            train_groups = Counter(member[by_id[x]["fault_target"]] for x in train if by_id[x]["fault_target"])
            gload = [0] * k
            gin = {}
            for g in sorted(train_groups, key=lambda g: (-train_groups[g], g)):
                i = min(range(k), key=lambda i: (gload[i], i))
                gin[g] = str(i + 1)
                gload[i] += train_groups[g]
            bad = {f for f, gs in fam_groups.items() if len(gs) < 2}
            for f in sorted(bad):
                flags.append((split, fold, f, "fallback_repetition",
                              f"{len(fam_groups[f])} structural group(s) of {f} in train"))
            rep_inner = {g: str(i % k + 1) for i, g in enumerate(rep_groups)}   # same inner fold ids
            for x in train:
                e = by_id[x]
                if not e["fault_target"]:
                    assign[x], mode[x] = rep_inner[s1[x]], "repetition_for_none"
                elif e["fault_family"] in bad:
                    assign[x], mode[x] = rep_inner[s1[x]], "fallback_repetition"
                else:
                    assign[x], mode[x] = gin[member[e["fault_target"]]], "holdout_group"
        inner_folds = sorted({v for v in assign.values() if v != "train_only"})
        for inf in inner_folds:
            val = [x for x in train if assign[x] == inf]
            if len(val) < THIN_INNER_VAL:
                flags.append((split, fold, inf, "thin", f"{len(val)} validation experiments"))
            for x in train:
                out.append({"split": split, "outer_fold": fold, "inner_fold": inf, "experiment_id": x,
                            "role": "inner_val" if assign[x] == inf else "inner_train", "mode": mode[x]})
        if not inner_folds:
            flags.append((split, fold, "-", "unsupported", "no inner validation fold"))
    return out, flags


# ------------------------------------------------------------------ empirical similarity
def similarity(a, prof, exps, s1, struct):
    by_id = {e["experiment_id"]: e for e in exps}
    n_dev = a["X_dev"].shape[1]
    hosts = a["node_kind"][:n_dev] == 1
    # tolerance units: reach 1/3 (one probe of three), loss one packet of three, RTT 2 ms, rate 0.5 Mb/s
    units = np.array([1 / 3, 100 / 3, A.RTT_MARGINAL_MS])
    parts = [(np.where(a["MD_dev"][:, hosts, :3] == 1, a["D_dev"][:, hosts, :3], 0) / units).reshape(len(a["samples"]), -1)]
    if prof == "G1G2":
        names = a["manifest"]["features"]["interface_end"]
        idx = [names.index("rx_mbps"), names.index("tx_mbps")]
        parts.append((np.where(a["MD_end"][:, :, idx] == 1, a["D_end"][:, :, idx], 0) / A.G2_ABS_MBPS)
                     .reshape(len(a["samples"]), -1))
    Z = np.concatenate(parts, axis=1).astype(np.float64)
    sig = defaultdict(list)
    for s, z, act in zip(a["samples"], Z, a["y_fault_active"]):
        if act == 1:
            sig[s["experiment_id"]].append(z)
    sig = {e: np.mean(v, axis=0) for e, v in sig.items()}
    out = {}
    for fold in sorted(set(s1.values()), key=lambda f: (len(f), f)):
        train = sorted(e for e in sig if s1[e] != fold)
        cond = defaultdict(list)
        for e in train:
            cond[by_id[e]["scenario_key"]].append(e)
        intra = [float(np.linalg.norm(sig[x] - sig[y])) for es in cond.values()
                 for i, x in enumerate(es) for y in es[i + 1:]]
        thr = float(np.percentile(intra, 95)) if intra else None
        keys = sorted(cond)
        pairs = []
        for i, k1 in enumerate(keys):
            for k2 in keys[i + 1:]:
                e1, e2 = cond[k1][0], cond[k2][0]
                f1, f2 = by_id[e1]["fault_family"], by_id[e2]["fault_family"]
                t1, t2 = by_id[e1]["fault_target"], by_id[e2]["fault_target"]
                same_space = (f1 in A.FAILURES and f2 in A.FAILURES) or f1 == f2
                if t1 == t2 or not same_space:
                    continue
                d = float(np.median([np.linalg.norm(sig[x] - sig[y]) for x in cond[k1] for y in cond[k2]]))
                if thr is not None and d <= thr:
                    rel = "structurally_equivalent" if t2 in struct[e1]["sets"][OFFICIAL[prof]] else "structurally_distinct"
                    pairs.append({"a": k1, "b": k2, "median_distance": round(d, 4), "relation": rel})
        out[fold] = {"train_experiments": len(train), "replicate_p95_distance": None if thr is None else round(thr, 4),
                     "similar_condition_pairs": pairs,
                     "counts": dict(sorted(Counter(p["relation"] for p in pairs).items()))}
    return {"profile": prof, "unit": "tolerance units: reach 1/3, loss 33.3 %, RTT 2 ms, rate 0.5 Mb/s",
            "signature": "mean over the experiment's active samples of the delta, masked values 0",
            "threshold": "95th percentile of distances between experiments of the same scenario_key, training experiments only",
            "outer_split": "S1_repetition", "folds": out}


# ------------------------------------------------------------------ main
def crossings(exps, rows_split, struct, kind, split_name):
    """Test experiments whose official set holds another target faulted in that fold's training."""
    by_id = {e["experiment_id"]: e for e in exps}
    folds = defaultdict(lambda: {"test": set(), "train": set()})
    for split, fold, exp, role in rows_split:
        if split == split_name:
            folds[fold][role].add(exp)
    undetectable = "undetectable_G1G2" if kind.endswith("G1G2") else "undetectable_G1"
    res = defaultdict(lambda: [0, 0, 0])
    flagged = set()
    for fold, r in folds.items():
        train_t = {by_id[x]["fault_target"] for x in r["train"]} - {""}
        for x in r["test"]:
            if x not in struct:
                continue
            fam = by_id[x]["fault_family"]
            res[fam][1] += 1
            if (set(struct[x]["sets"][kind]) - {by_id[x]["fault_target"]}) & train_t:
                res[fam][0] += 1
                res[fam][2] += int(struct[x][undetectable])
                flagged.add(x)
    return {f: {"crossing": v[0], "of": v[1], "crossing_undetectable": v[2]} for f, v in sorted(res.items())}, flagged


def build(dataset_dir, out_root, splits_root, export_root):
    name = dataset_dir.name
    exps = SP.experiment_table(dataset_dir)
    by_id = {e["experiment_id"]: e for e in exps}
    rows = read(splits_root / name / "splits.csv")
    rows_t = [(r["split"], r["fold"], r["experiment_id"], r["role"]) for r in rows]
    s1 = {x: f for s, f, x, role in rows_t if s == "S1_repetition" and role == "test"}
    struct = structural(dataset_dir, exps)
    out = out_root / name
    exports = {p: load_export(export_root / name / d) for p, d in PROFILES.items()}
    # ---- sample-level rule flags
    coverage = {}
    for prof, a in exports.items():
        f = rule_flags(a, prof == "G1G2")
        cols = [k for k in f if not k.startswith("_")]
        rows_out = []
        for i, s in enumerate(a["samples"]):
            row = {"sample_index": s["sample_index"], "experiment_id": s["experiment_id"], "window_id": s["window_id"]}
            row.update({k: int(f[k][i]) for k in cols})
            rows_out.append(row)
        write_csv(out / f"sample_eval_{prof}.csv", list(rows_out[0]), rows_out)
        fam_names = json.loads((export_root / name / PROFILES[prof] / "labels" / "labels_manifest.json")
                               .read_text(encoding="utf-8"))["families"]
        fam = [fam_names[i] for i in a["y_family"]]
        act = a["y_fault_active"] == 1
        cov = {}
        for fm in FAMILIES:
            m = act & np.array([x == fm for x in fam])
            cov[fm] = {"active_samples": int(m.sum()), "observable_marginal": int(f["observable_marginal"][m].sum()),
                       "observable_visible": int(f["observable_visible"][m].sum())}
        cov["no_fault_false_alarms"] = {"samples": int((~act).sum()),
                                        "marginal": int(f["observable_marginal"][~act].sum()),
                                        "visible": int(f["observable_visible"][~act].sum())}
        by_fold = {}
        for split in ("S1_repetition", "S3_location"):
            tf = {x: fd for s, fd, x, role in rows_t if s == split and role == "test"}
            c = defaultdict(lambda: [0, 0, 0])
            for s, a_, om, ov in zip(a["samples"], act, f["observable_marginal"], f["observable_visible"]):
                if a_:
                    k = tf[s["experiment_id"]]
                    c[k][0] += 1
                    c[k][1] += int(om)
                    c[k][2] += int(ov)
            by_fold[split] = {k: {"active": v[0], "observable_marginal": v[1], "observable_visible": v[2]}
                              for k, v in sorted(c.items())}
        cov["test_folds"] = by_fold
        undetected = Counter()
        for s, a_, om, fm in zip(a["samples"], act, f["observable_marginal"], fam):
            if a_ and not om:
                undetected[f"{fm}:{by_id[s['experiment_id']]['fault_target']}"] += 1
        cov["undetected_active_samples_by_target"] = dict(sorted(undetected.items()))
        if prof == "G1G2":
            silenced = Counter()
            for s, a_, om, n in zip(a["samples"], act, f["observable_marginal"], f["pps_silenced_interfaces"]):
                if a_ and not om:
                    silenced[f"{fam[int(s['sample_index'])]}:{by_id[s['experiment_id']]['fault_target']}"] += int(n > 0)
            cov["undetected_but_pps_silenced"] = dict(sorted(silenced.items()))
            # flow-model check: predicted vs observed changed links (majority of active windows)
            changed = f["_changed"]
            ifs = a["manifest"]["graph"]["interfaces"]
            obs = defaultdict(Counter)
            nwin = Counter()
            for i, s in enumerate(a["samples"]):
                if act[i]:
                    nwin[s["experiment_id"]] += 1
                    for j in np.nonzero(changed[i])[0]:
                        obs[s["experiment_id"]][ifs[j]["link_id"]] += 1
            agree = defaultdict(lambda: [0, 0, 0])
            for x, st in struct.items():
                links = sorted({l for l, n in obs[x].items() if 2 * n > nwin[x]})
                st["observed_flow_links"] = links
                fam_x = by_id[x]["fault_family"]
                agree[fam_x][2] += 1
                agree[fam_x][0] += int(links == st["predicted_flow_links"])
                agree[fam_x][1] += int(set(st["predicted_flow_links"]) <= set(links)
                                       and bool(links) == bool(st["predicted_flow_links"]))
            cov["flow_model_agreement"] = {
                k: {"exact": v[0], "predicted_subset_of_observed": v[1], "of": v[2]} for k, v in sorted(agree.items())}
        coverage[prof] = cov
    # ---- experiment-level structural sets
    erows = []
    for e in exps:
        x = e["experiment_id"]
        if x not in struct:
            continue
        st = struct[x]
        row = {"experiment_id": x, "pred_obs_G1": st["pred_obs_G1"],
               "undetectable_G1": int(st["undetectable_G1"]), "undetectable_G1G2": int(st["undetectable_G1G2"])}
        for k in SET_KINDS:
            row[f"set_{k}"] = "|".join(st["sets"][k])
            row[f"n_{k}"] = len(st["sets"][k])
        row["predicted_flow_links"] = "|".join(st["predicted_flow_links"])
        row["observed_flow_links"] = "|".join(st.get("observed_flow_links", []))
        erows.append(row)
    # ---- crossings on the existing target-level S3
    cross = {}
    for prof, kind in (("pair_G1", "pair_G1"), ("G1", "device_G1"), ("G1G2", "device_G1G2"),
                       ("perfect_G1G2", "perfect_G1G2")):
        cross[prof], flagged = crossings(exps, rows_t, struct, kind, "S3_location")
        if prof in ("G1", "G1G2"):
            for r in erows:
                r[f"crosses_S3_{prof}"] = int(r["experiment_id"] in flagged)
    write_csv(out / "experiment_eval.csv", list(erows[0]), erows)
    # ---- S3 grouped (G1+G2 official sets)
    groups = target_groups(exps, struct, "device_G1G2")
    closure = target_groups(exps, struct, "device_G1G2", detectable_only=False)
    closure_effect = {"largest_group": max(closure.values(), key=len),
                      "experiments_in_largest_group": sum(1 for e in exps if e["fault_target"] in max(closure.values(), key=len)),
                      "experiments_with_target": sum(1 for e in exps if e["fault_target"])}
    a3, gfold = s3_grouped(exps, s1, groups)
    g_rows = SP._partition_rows("S3_grouped_G1G2", a3)
    gdir = splits_root / name / "S3_grouped_G1G2"
    gdir.mkdir(parents=True, exist_ok=True)
    with (gdir / "splits.csv").open("w", newline="", encoding="utf-8") as h:
        w = csv.writer(h, lineterminator="\n")
        w.writerow(["split", "fold", "experiment_id", "role"])
        w.writerows(g_rows)
    g_cov = SP.coverage(exps, g_rows)["S3_grouped_G1G2"]
    g_cross, g_flagged = crossings(exps, g_rows, struct, "device_G1G2", "S3_grouped_G1G2")
    g_undet = Counter(f"{by_id[x]['fault_family']}:{by_id[x]['fault_target']}" for x in g_flagged
                      if struct[x]["undetectable_G1G2"])
    g_det = sorted(x for x in g_flagged if not struct[x]["undetectable_G1G2"])
    multi = {g: ts for g, ts in groups.items() if len(ts) > 1}
    write_json(gdir / "splits_manifest.json", {
        "dataset": name, "split": "S3_grouped_G1G2",
        "rule": "recorded fault targets joined (union-find) whenever one appears in another's official G1+G2 "
                "structural set (ambiguity.device_G1G2, tolerance resolution), using the sets of structurally "
                "detectable experiments only; groups assigned to folds by experiment count; NONE experiments follow S1",
        "groups_with_several_targets": multi, "group_fold": dict(sorted(gfold.items())),
        "not_used_full_closure": {"note": "joining through undetectable experiments too (their set is every "
                                          "candidate that also shows nothing) merges unrelated targets",
                                  **closure_effect},
        "crossings_after_grouping": g_cross,
        "crossings_after_grouping_note": "a crossing = a test experiment whose device_G1G2 set holds another target "
                                         "faulted in that fold's training; undetectable experiments (empty prediction) "
                                         "match every other undetectable candidate and are excluded from grouping",
        "crossings_detectable": g_det, "crossings_undetectable_by_target": dict(sorted(g_undet.items())),
        "coverage": g_cov,
        "inputs": {"experiment_eval.csv": sha256(out / "experiment_eval.csv"),
                   "S1 splits.csv": sha256(splits_root / name / "splits.csv")},
        "code": {rel: sha256(ROOT / rel) for rel in CODE}, "splits_csv_sha256": sha256(gdir / "splits.csv")})
    lines = [f"# S3_grouped_G1G2: `{name}`", "",
             "Separate outer split; the S1/S2/S3 manifests in the parent folder are unchanged.", "",
             "Rule: targets that appear in each other's official G1+G2 structural sets are held out together "
             "(transitively). Pairwise ambiguity sets for scoring stay in `data/eval_meta/` and are not these groups.", "",
             "## Groups with several targets", ""]
    lines += [f"- {', '.join(ts)}" for ts in multi.values()] or ["- none"]
    lines += ["", "Not used: also joining through structurally undetectable experiments (whose set is every candidate "
              f"that likewise shows nothing) would merge {len(closure_effect['largest_group'])} targets into one group "
              f"holding {closure_effect['experiments_in_largest_group']} of {closure_effect['experiments_with_target']} "
              "fault experiments, leaving the link families absent from that fold's training."]
    lines += ["", "## Coverage", "", "| fold | test | train | test targets | families absent from train |", "|---|---|---|---|---|"]
    for fold, c in g_cov.items():
        lines.append(f"| {fold} | {c['test']} | {c['train']} | {', '.join(c['test_targets'])} | "
                     f"{', '.join(c['families_absent_from_train']) or '-'} |")
    lines += ["", "## Crossings after grouping", "",
              "A crossing is a test experiment whose official G1+G2 set holds another target faulted in that fold's "
              "training.", "",
              f"- structurally detectable test experiments crossing: {len(g_det)}",
              f"- structurally undetectable test experiments crossing: {sum(g_undet.values())}"
              + (" (" + ", ".join(f"{k} x{v}" for k, v in sorted(g_undet.items())) + ")" if g_undet else ""), "",
              "Undetectable experiments predict no change, so their set is every candidate that also predicts none. "
              "They carry no location signal to leak and are scored as undetectable, not by set membership.", ""]
    (gdir / "SPLITS_REPORT.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    # ---- inner validation
    all_rows = rows_t + g_rows
    inner, flags = inner_assignments(exps, all_rows, s1, groups)
    write_csv(out / "inner_validation.csv", ["split", "outer_fold", "inner_fold", "experiment_id", "role", "mode"], inner)
    # ---- empirical similarity
    for prof, a in exports.items():
        write_json(out / f"empirical_similarity_{prof}.json", similarity(a, prof, exps, s1, struct))
    # ---- manifest and report
    set_sizes = {k: {} for k in SET_KINDS}
    for k in SET_KINDS:
        c = defaultdict(Counter)
        for r in erows:
            c[by_id[r["experiment_id"]]["fault_family"]][r[f"n_{k}"]] += 1
        set_sizes[k] = {f: dict(sorted(v.items())) for f, v in sorted(c.items())}
    agg_merges = sum(1 for r in erows if r["n_perfect_G1"] > r["n_pair_G1"])
    tol_merges = sum(1 for r in erows if r["n_device_G1"] > r["n_perfect_G1"])
    manifest = {
        "dataset": name, "tolerance_version": A.TOLERANCE_VERSION,
        "rules": {"g1_reach": "any host reachable-fraction decrease", "g1_loss": "any host effective-loss increase",
                  "g1_rtt_marginal": f"host mean-RTT increase >= {A.RTT_MARGINAL_MS} ms",
                  "g1_rtt_visible": f"host mean-RTT increase >= {A.RTT_VISIBLE_MS} ms",
                  "g2_rate": f"|delta rx or tx Mb/s| >= max({A.G2_ABS_MBPS}, {A.G2_REL} x baseline)",
                  "pps_silenced_interfaces": "documented signal, not a rule: interfaces whose packet rate fell from >0 to 0"},
        "structural_sets": {"pair_G1": "per-pair probe signature (reference; not what the model sees)",
                            "device_G1": "OFFICIAL G1: per-device aggregates, tolerance resolution",
                            "device_G1G2": "OFFICIAL G1+G2: device aggregates + predicted flow-rate changes, tolerance",
                            "perfect_G1": "per-device exact values (upper bound)",
                            "perfect_G1G2": "exact values + dead links (pps) + black-hole marker (upper bound)",
                            "candidate_space": "LINK_FAILURE, NODE_FAILURE, SWITCH_BLACKHOLE share targets; "
                                               "each degradation family within itself at the recorded parameters"},
        "set_sizes_by_family": set_sizes,
        "aggregation_vs_pair": {"experiments_where_device_exact_set_larger_than_pair_set": agg_merges,
                                "experiments_where_tolerance_set_larger_than_exact_set": tol_merges},
        "coverage": coverage,
        "s3_crossings_target_level": {
            "unit": "experiment (each experiment is in exactly one S3 test fold)",
            "rule": "test experiment whose structural set contains another target faulted (any family) in that fold's training",
            "by_set_kind": cross},
        "s3_grouped": {"groups_with_several_targets": multi, "crossings_after_grouping": g_cross,
                       "crossings_detectable": len(g_det), "crossings_undetectable_by_target": dict(sorted(g_undet.items()))},
        "inner_validation_flags": [dict(zip(("split", "outer_fold", "scope", "flag", "detail"), f)) for f in flags],
        "inputs": {**{f"{p} export manifest": sha256(export_root / name / d / "manifest.json") for p, d in PROFILES.items()},
                   **{f"{p} labels manifest": sha256(export_root / name / d / "labels" / "labels_manifest.json")
                      for p, d in PROFILES.items()},
                   "splits.csv": sha256(splits_root / name / "splits.csv"),
                   "experiments.csv": sha256(dataset_dir / "experiments.csv"),
                   "labels_window.csv": sha256(dataset_dir / "labels_window.csv")},
        "code": {rel: sha256(ROOT / rel) for rel in CODE},
        "files": {}}
    for p in sorted(out.iterdir()):
        if p.name not in ("eval_manifest.json", "EVAL_REPORT.md"):
            manifest["files"][p.name] = sha256(p)
    write_json(out / "eval_manifest.json", manifest)
    (out / "EVAL_REPORT.md").write_text(report(name, manifest), encoding="utf-8", newline="\n")
    return manifest


def report(name, m):
    L = [f"# Evaluation metadata: `{name}`", "", f"Tolerance version `{m['tolerance_version']}`. "
         "Generated by `scripts/build_eval_meta.py`; never a model input.", "",
         "## Rule-based observability (active samples)", "",
         "| family | active | G1 marginal (2 ms) | G1 visible (4 ms) | G1+G2 marginal | G1+G2 visible |", "|---|---|---|---|---|---|"]
    g1, g12 = m["coverage"]["G1"], m["coverage"]["G1G2"]
    for f in FAMILIES:
        L.append(f"| {f} | {g1[f]['active_samples']} | {g1[f]['observable_marginal']} | {g1[f]['observable_visible']} | "
                 f"{g12[f]['observable_marginal']} | {g12[f]['observable_visible']} |")
    for p, c in (("G1", g1), ("G1+G2", g12)):
        fa = c["no_fault_false_alarms"]
        L.append(f"\n{p} false alarms on {fa['samples']} no-fault samples: marginal {fa['marginal']}, visible {fa['visible']}.")
    L += ["", "Undetected active samples by target (G1+G2, marginal rules), and how many still show an interface "
          "whose packet rate fell to 0:", ""]
    for k, v in g12["undetected_active_samples_by_target"].items():
        L.append(f"- {k}: {v} undetected, {g12['undetected_but_pps_silenced'].get(k, 0)} with a silenced interface")
    L += ["", "## Structural set sizes (experiments by set size)", ""]
    for k, v in m["set_sizes_by_family"].items():
        L.append(f"- `{k}`: " + "; ".join(f"{f} {d}" for f, d in v.items()))
    a = m["aggregation_vs_pair"]
    L += ["", f"Device aggregation alone enlarged the set in {a['experiments_where_device_exact_set_larger_than_pair_set']} "
          f"experiments; the tolerance did in {a['experiments_where_tolerance_set_larger_than_exact_set']}.", "",
          "## Flow model check (predicted vs observed G2-changed links)", ""]
    L.append("Observed = links with a G2 rule change in most active windows of the experiment. Extra observed "
             "links come from flooding after RSTP changes or towards an unreachable destination (not predicted).")
    L.append("")
    for f, v in g12["flow_model_agreement"].items():
        L.append(f"- {f}: exact {v['exact']}/{v['of']}, predicted links all observed (and none when none predicted) "
                 f"{v['predicted_subset_of_observed']}/{v['of']}")
    c = m["s3_crossings_target_level"]
    L += ["", "## S3 crossings (existing target-level S3)", "", f"Unit: {c['unit']}. Rule: {c['rule']}.", "",
          "| family | " + " | ".join(c["by_set_kind"]) + " |", "|---|" + "---|" * len(c["by_set_kind"])]
    fams = sorted({f for v in c["by_set_kind"].values() for f in v})
    for f in fams:
        L.append(f"| {f} | " + " | ".join(f"{v[f]['crossing']}/{v[f]['of']} ({v[f]['crossing_undetectable']} undet.)"
                                          for v in c["by_set_kind"].values()) + " |")
    L += ["", "Cell: crossing test experiments / all test experiments of the family (each experiment is tested once), "
          "with the number of crossing experiments that are structurally undetectable under that kind. "
          "Denominator: every experiment of the family, NONE excluded.", ""]
    g = m["s3_grouped"]
    L += ["## S3_grouped_G1G2 (separate manifest in data/splits/)", "",
          "Groups with several targets: " + ("; ".join("{" + ", ".join(ts) + "}" for ts in g["groups_with_several_targets"].values())
                                             or "none") + ".", "",
          f"Crossings after grouping: {g['crossings_detectable']} structurally detectable; undetectable "
          + (", ".join(f"{k} x{v}" for k, v in g["crossings_undetectable_by_target"].items()) or "none") + "."]
    L += ["", "## Inner-validation flags", ""]
    L += [f"- {x['split']} {x['outer_fold']} [{x['scope']}]: {x['flag']} ({x['detail']})" for x in m["inner_validation_flags"]] \
        or ["- none"]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("datasets", nargs="+", type=Path)
    ap.add_argument("--out-root", type=Path, default=ROOT / "data" / "eval_meta")
    ap.add_argument("--splits-root", type=Path, default=ROOT / "data" / "splits")
    ap.add_argument("--export-root", type=Path, default=ROOT / "data" / "interim" / "graph_tensors")
    args = ap.parse_args()
    for d in args.datasets:
        build(d, args.out_root, args.splits_root, args.export_root)
        print(f"{d.name}: eval metadata -> {args.out_root / d.name}")


if __name__ == "__main__":
    main()
