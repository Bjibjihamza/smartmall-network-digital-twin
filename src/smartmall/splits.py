"""Experiment-level split manifests for Graph AI evaluation (P3 step 2). Pure Python.

Every split assigns whole experiments, so all windows of an experiment stay on one side.

* S1 repetition  partition. SMALL: the dataset's existing split_fold (3 folds; the v1 campaigns'
                 repetitions are spread over them). LARGE: fold = repetition (5 folds of 45), as in
                 the Phase 4 design; the builder's split_fold column is not used for LARGE.
* S2 severity    one fold per held-out condition level (not a partition):
                 - for each degradation family with >= 2 parameter levels, each level;
                 - each offered load other than the most common one.
                 Test = experiments at that level; train = all others.
* S3 location    partition of fault targets into as many folds as S1. A target is held out under
                 every family (a link held out for LINK_LOSS is also held out for LINK_DELAY), so a
                 test target never appears as a fault target in training. NONE experiments follow
                 their S1 fold.

Rows: (split, fold, experiment_id, role) with role in {train, test}.
"""

from __future__ import annotations

import csv
from collections import Counter, defaultdict
from pathlib import Path

S1_SOURCE = {"small_dataset_v2": "split_fold", "dataset-large-phase4c-final": "repetition"}
DEGRADATIONS = ("LINK_DELAY", "LINK_LOSS", "LINK_BANDWIDTH")
PARAMS = ("param_added_delay_ms", "param_loss_pct", "param_bw_mbps", "param_queue_pkts")


def _rows(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def experiment_table(dataset_dir):
    """experiments.csv rows plus the fault parameter level (from the active label windows)."""
    d = Path(dataset_dir)
    level = {}
    for r in _rows(d / "labels_window.csv"):
        if r["fault_active"] == "1":
            level[r["experiment_id"]] = "/".join(f"{k[6:]}={r[k]}" for k in PARAMS if r[k] != "")
    exps = sorted(_rows(d / "experiments.csv"), key=lambda r: r["experiment_id"])
    for e in exps:
        e["level"] = level.get(e["experiment_id"], "")
    return exps


def _partition_rows(split, assignment):
    folds = sorted(set(assignment.values()), key=lambda f: (len(f), f))
    return [(split, f, exp, "test" if assignment[exp] == f else "train")
            for f in folds for exp in sorted(assignment)]


def s1(exps, source):
    if source not in ("split_fold", "repetition"):
        raise ValueError(source)
    return {e["experiment_id"]: e[source] for e in exps}


def s2_folds(exps):
    """{fold_id: set(test experiment ids)}."""
    folds = {}
    for fam in DEGRADATIONS:
        levels = sorted({e["level"] for e in exps if e["fault_family"] == fam})
        if len(levels) >= 2:
            for lv in levels:
                folds[f"{fam}:{lv}"] = {e["experiment_id"] for e in exps if e["fault_family"] == fam and e["level"] == lv}
    loads = Counter(e["offered_mbps"] for e in exps)
    if len(loads) >= 2:
        common = max(sorted(loads), key=lambda k: loads[k])
        for load in sorted(loads, key=float):
            if load != common:
                folds[f"load:{load}"] = {e["experiment_id"] for e in exps if e["offered_mbps"] == load}
    return folds


def s3(exps, s1_assignment):
    """Targets -> folds (greedy, balanced by experiment count, deterministic); NONE follows S1."""
    fold_ids = sorted(set(s1_assignment.values()), key=lambda f: (len(f), f))
    per_target = Counter(e["fault_target"] for e in exps if e["fault_target"])
    load = {f: 0 for f in fold_ids}
    target_fold = {}
    for t in sorted(per_target, key=lambda t: (-per_target[t], t)):
        f = min(fold_ids, key=lambda f: (load[f], fold_ids.index(f)))
        target_fold[t] = f
        load[f] += per_target[t]
    return {e["experiment_id"]: target_fold[e["fault_target"]] if e["fault_target"] else s1_assignment[e["experiment_id"]]
            for e in exps}, target_fold


def build_splits(dataset_dir, s1_source):
    exps = experiment_table(dataset_dir)
    a1 = s1(exps, s1_source)
    rows = _partition_rows("S1_repetition", a1)
    all_ids = sorted(a1)
    for fold, test in s2_folds(exps).items():
        rows += [("S2_severity", fold, exp, "test" if exp in test else "train") for exp in all_ids]
    a3, target_fold = s3(exps, a1)
    rows += _partition_rows("S3_location", a3)
    return exps, rows, target_fold


def coverage(exps, rows):
    """Per split and fold: test/train sizes, test families, targets, confounding with S3/S2."""
    by_id = {e["experiment_id"]: e for e in exps}
    out = defaultdict(dict)
    folds = defaultdict(lambda: {"test": [], "train": []})
    for split, fold, exp, role in rows:
        folds[(split, fold)][role].append(exp)
    for (split, fold), r in folds.items():
        test, train = [by_id[x] for x in r["test"]], [by_id[x] for x in r["train"]]
        train_targets = {e["fault_target"] for e in train if e["fault_target"]}
        train_family_targets = {(e["fault_family"], e["fault_target"]) for e in train}
        test_targets = sorted({e["fault_target"] for e in test if e["fault_target"]})
        out[split][fold] = {
            "test": len(test), "train": len(train),
            "test_families": dict(sorted(Counter(e["fault_family"] for e in test).items())),
            "test_targets": test_targets,
            "test_targets_unseen_in_train": sorted(t for t in test_targets if t not in train_targets),
            "test_family_targets_unseen_in_train": sorted(f"{e['fault_family']}:{e['fault_target']}" for e in test
                                                          if e["fault_target"] and
                                                          (e["fault_family"], e["fault_target"]) not in train_family_targets),
            "families_absent_from_train": sorted({e["fault_family"] for e in test}
                                                 - {e["fault_family"] for e in train}),
            "test_repetitions": dict(sorted(Counter(e["repetition"] for e in test).items())),
            "test_protocols": dict(sorted(Counter(e["protocol_version"] for e in test).items())),
        }
    return {s: dict(sorted(f.items())) for s, f in sorted(out.items())}
