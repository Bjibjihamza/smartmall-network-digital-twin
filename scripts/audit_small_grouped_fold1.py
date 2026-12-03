#!/usr/bin/env python3
"""Diagnostic audit of SMALL v3, S3_grouped_G1G2 outer fold 1, from saved predictions only (no refitting).

    python scripts/audit_small_grouped_fold1.py

Reads the frozen v3 results (data/results/p4_gnn_v3/small_dataset_v2/, checked against its run manifest),
the frozen v2 B3_GB rows, the split manifest, inner_validation.csv, experiments.csv and the SMALL
graph schema. Never writes the v3 or v2 results. Output in data/results/p4_gnn_v3_audit/small_dataset_v2/:
    by_target_seed.csv   method x seed x fault (family, target): n, Top-1, Top-3, MRR, most frequent top sets
    inner_vs_outer.csv   every inner fold of outer fold 1: held-out targets with kind, structural role and mode;
                         plus the outer training and outer test target groups
    selection_gap.csv    inner MRR of every grid point (seed mean) next to the outer MRR of the selected one
    AUDIT.md, audit_manifest.json
"""
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V3 = ROOT / "data" / "results" / "p4_gnn_v3" / "small_dataset_v2"
V2 = ROOT / "data" / "results" / "p4_baselines_v2" / "small_dataset_v2" / "S3_grouped_G1G2"
DATASET = ROOT / "data" / "processed" / "small_dataset_v2"
OUT = ROOT / "data" / "results" / "p4_gnn_v3_audit" / "small_dataset_v2"
SPLIT, FOLD = "S3_grouped_G1G2", "1"
METHODS = ("GCN", "MLP_local", "B3_GB", "K0_kind")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def write(path, rows):
    with path.open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def roles():
    """Structural role of every candidate from graph_schema.json: core/access switch, uplink/access link, host."""
    export = json.loads((ROOT / "data/interim/graph_tensors/small_dataset_v2/G1_G2__recorded/manifest.json").read_text(encoding="utf-8"))
    g = export["graph"]
    codes = {v: k for k, v in g["node_kind_codes"].items()}
    import numpy as np
    nk = np.load(ROOT / "data/interim/graph_tensors/small_dataset_v2/G1_G2__recorded/graph/node_kind.npy").tolist()
    kind = {c: codes[k] for c, k in zip(g["candidates"], nk)}
    ends = defaultdict(list)
    for i in g["interfaces"]:
        ends[i["link_id"]].append(i["device"])
    nbr = defaultdict(set)
    for link, devs in ends.items():
        for d in devs:
            nbr[d] |= set(devs) - {d}
    out = {}
    for c in g["candidates"]:
        if kind[c] == "host":
            out[c] = "host"
        elif kind[c] == "switch":
            out[c] = "core switch" if all(kind[n] == "switch" for n in nbr[c]) else "access switch"
        else:
            out[c] = "uplink (switch-switch)" if all(kind[d] == "switch" for d in ends[c]) else "access link (to host)"
    return kind, out


def main():
    m = json.loads((V3 / "run_manifest.json").read_text(encoding="utf-8"))
    for name, h in m["files"].items():
        if sha256(V3 / name) != h:
            raise SystemExit(f"v3 result {name} differs from its manifest")
    v2m = json.loads((V2 / "run_manifest.json").read_text(encoding="utf-8"))
    if sha256(V2 / "per_sample_scores.csv") != v2m["files"]["per_sample_scores.csv"]:
        raise SystemExit("v2 per_sample_scores.csv differs from its manifest")
    exps = {e["experiment_id"]: e for e in read(DATASET / "experiments.csv")}
    kind, role = roles()

    # ---------------------------------------------------------------- predictions by target and seed
    rows = [r for r in read(V3 / "per_sample_scores.csv") if r["split"] == SPLIT and r["outer_fold"] == FOLD]
    rows += [dict(r, seed="", split=SPLIT) for r in read(V2 / "per_sample_scores.csv")
             if r["method"] == "B3_GB" and r["profile"] == "G1+G2" and r["outer_fold"] == FOLD and r["target"]]
    g = defaultdict(list)
    for r in rows:
        fam = exps[r["experiment_id"]]["fault_family"]
        g[(r["method"], r["seed"], fam, r["target"])].append(r)
        g[(r["method"], r["seed"], "ALL", "ALL")].append(r)
    by = []
    for (meth, seed, fam, tgt), rs in sorted(g.items(), key=lambda kv: (METHODS.index(kv[0][0]), str(kv[0][1]), kv[0][2], kv[0][3])):
        ranks = [int(r["rank"]) for r in rs]
        tops = Counter(r["top_set"] for r in rs).most_common(3)
        by.append({"method": meth, "seed": seed, "family": fam, "target": tgt,
                   "target_role": role.get(tgt, ""), "n": len(rs),
                   "top1": f"{sum(x == 1 for x in ranks) / len(ranks):.3f}", "top3": f"{sum(x <= 3 for x in ranks) / len(ranks):.3f}",
                   "mrr": f"{sum(1 / x for x in ranks) / len(ranks):.3f}", "median_rank": sorted(ranks)[len(ranks) // 2],
                   "top_sets": "; ".join(f"{t} x{c}" for t, c in tops)})

    # ---------------------------------------------------------------- inner validation vs outer test
    split_rows = [r for r in read(ROOT / "data/splits/small_dataset_v2/S3_grouped_G1G2/splits.csv") if r["split"] == SPLIT]
    test_e = {r["experiment_id"] for r in split_rows if r["fold"] == FOLD and r["role"] == "test"}
    train_e = {r["experiment_id"] for r in split_rows if r["role"] == "test"} - test_e
    iv = [r for r in read(ROOT / "data/eval_meta/small_dataset_v2/inner_validation.csv") if r["split"] == SPLIT and r["outer_fold"] == FOLD]
    cover = []

    def summarize(label, exp_ids, mode=""):
        t = Counter(exps[e]["fault_target"] or "NONE" for e in exp_ids)
        for tgt, n in sorted(t.items()):
            cover.append({"set": label, "target": tgt, "kind": kind.get(tgt, "none"), "role": role.get(tgt, "none"),
                          "experiments": n, "families": "|".join(sorted({exps[e]["fault_family"] for e in exp_ids
                                                                         if (exps[e]["fault_target"] or "NONE") == tgt})),
                          "modes": mode if isinstance(mode, str) else "|".join(sorted(mode.get(tgt, set())))})

    if train_e & test_e:
        raise SystemExit("outer train and test overlap")
    summarize("outer test", test_e)
    summarize("outer train", train_e)
    for k in sorted({r["inner_fold"] for r in iv}):
        va = [r for r in iv if r["inner_fold"] == k and r["role"] == "inner_val"]
        modes = defaultdict(set)
        for r in va:
            modes[exps[r["experiment_id"]]["fault_target"] or "NONE"].add(r["mode"])
        summarize(f"inner {k} val", {r["experiment_id"] for r in va}, modes)

    # ---------------------------------------------------------------- selection gap
    fm = {(r["method"], r["outer_fold"]): r for r in read(V3 / "fold_metrics.csv")
          if r["split"] == SPLIT and r["breakout"] == "all_active"}
    gap = []
    for r in read(V3 / "selection.csv"):
        if r["split"] == SPLIT:
            gap.append({"method": r["method"], "outer_fold": r["outer_fold"], "layers": r["layers"], "weight_decay": r["weight_decay"],
                        "inner_mrr_seed_mean": r["inner_mrr_seed_mean"], "selected": r["selected"],
                        "outer_mrr_selected": fm[(r["method"], r["outer_fold"])]["mrr"] if r["selected"] == "1" else ""})

    OUT.mkdir(parents=True, exist_ok=True)
    write(OUT / "by_target_seed.csv", by)
    write(OUT / "inner_vs_outer.csv", cover)
    write(OUT / "selection_gap.csv", gap)
    (OUT / "AUDIT.md").write_text(report(by, cover, gap), encoding="utf-8", newline="\n")
    manifest = {"purpose": "diagnostic audit of SMALL v3 S3_grouped_G1G2 outer fold 1; no refit, v3 results untouched",
                "inputs": {"v3 run_manifest.json": sha256(V3 / "run_manifest.json"),
                           "v2 S3_grouped_G1G2 run_manifest.json": sha256(V2 / "run_manifest.json"),
                           "S3_grouped_G1G2 splits.csv": sha256(ROOT / "data/splits/small_dataset_v2/S3_grouped_G1G2/splits.csv"),
                           "inner_validation.csv": sha256(ROOT / "data/eval_meta/small_dataset_v2/inner_validation.csv"),
                           "experiments.csv": sha256(DATASET / "experiments.csv")},
                "code": {"scripts/audit_small_grouped_fold1.py": sha256(Path(__file__))},
                "files": {p.name: sha256(p) for p in sorted(OUT.iterdir()) if p.name != "audit_manifest.json"}}
    (OUT / "audit_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"audit -> {OUT}")


def report(by, cover, gap):
    L = ["# Audit: SMALL v3, `S3_grouped_G1G2` outer fold 1 (diagnostic)", "",
         "Saved predictions only; nothing refitted; v3 results untouched. Generated by `scripts/audit_small_grouped_fold1.py`.", "",
         "## Results by target and seed (Top-1 / Top-3 / MRR, n windows; most frequent top sets)", "",
         "| method | seed | family | target | role | n | Top-1 | Top-3 | MRR | top sets |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in by:
        L.append(f"| {r['method']} | {r['seed'] if r['seed'] != '' else '-'} | {r['family']} | {r['target']} | {r['target_role'] or '-'} | "
                 f"{r['n']} | {r['top1']} | {r['top3']} | {r['mrr']} | {r['top_sets']} |")
    L += ["", "## Target groups: inner validation vs outer test", "",
          "| set | target | kind | role | experiments | families | inner-val mode |", "|---|---|---|---|---|---|---|"]
    for r in cover:
        L.append(f"| {r['set']} | {r['target']} | {r['kind']} | {r['role']} | {r['experiments']} | {r['families']} | {r['modes'] or '-'} |")
    roles_test = {r["role"] for r in cover if r["set"] == "outer test" and r["target"] != "NONE"}
    roles_val = {r["role"] for r in cover if r["set"].startswith("inner") and r["target"] != "NONE"}
    roles_train = {r["role"] for r in cover if r["set"] == "outer train" and r["target"] != "NONE"}
    L += ["", f"Roles in the outer test group: {', '.join(sorted(roles_test))}. Roles held out by any inner validation fold: "
              f"{', '.join(sorted(roles_val))}. Roles faulted in outer training: {', '.join(sorted(roles_train))}. "
              f"Outer-test roles never held out in inner validation: {', '.join(sorted(roles_test - roles_val)) or 'none'}; "
              f"never faulted in outer training: {', '.join(sorted(roles_test - roles_train)) or 'none'}.", "",
          "## Inner MRR of every grid point vs outer MRR of the selected one", "",
          "| method | fold | layers | weight decay | inner MRR | selected | outer MRR |", "|---|---|---|---|---|---|---|"]
    for r in gap:
        L.append(f"| {r['method']} | {r['outer_fold']} | {r['layers']} | {r['weight_decay']} | {r['inner_mrr_seed_mean']} | "
                 f"{'yes' if r['selected'] == '1' else ''} | {r['outer_mrr_selected']} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
