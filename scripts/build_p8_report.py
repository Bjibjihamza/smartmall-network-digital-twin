#!/usr/bin/env python3
"""P8 final evaluation tables from the frozen P4-P7 results (contract p8-final-report-v1). Standard library only.

    python scripts/build_p8_report.py

Nothing is refitted or rescored. Every source file is checked against the SHA-256 its run manifest recorded.

Four evaluation regimes, kept apart:
    repetition        S1_repetition    test windows come from held-out repetitions of scenarios seen in training
    unseen target     S3_location      the test fault targets (physical devices/links) never appear in training
    grouped unseen    S3_grouped_G1G2  targets held out together with their whole G1+G2 structural set
    transfer          SMALL->LARGE     fitted on all of SMALL, tested on all of LARGE (another topology)

Two aggregates, always labelled:
    fold mean ± sd    mean over the outer folds of each fold's all-active metric (sample sd, ddof=1)
    pooled            mean over every active test window of every fold (each window once)
For the seeded models (GCN, MLP_local) the per-window value is already the mean over the 5 outer seeds.

Writes data/results/p8_report_v1/: main_table.csv, breakdown.csv, TABLES.md, headline.json (every figure the
report quotes, with its source file and selector), sources.json (SHA-256 of every input and output).
"""
import csv
import hashlib
import json
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "data" / "results"
OUT = RES / "p8_report_v1"
SOURCES = {
    "SMALL": RES / "p4_gnn_v3" / "small_dataset_v2",
    "LARGE": RES / "p4_gnn_v4_large" / "dataset-large-phase4c-final",
    "TRANSFER": RES / "p4_transfer_v5" / "small_dataset_v2__to__dataset-large-phase4c-final",
}
REGIMES = [("repetition", "S1_repetition"), ("unseen target", "S3_location"), ("grouped unseen target", "S3_grouped_G1G2")]
METHODS = ["GCN", "MLP_local", "B3_GB", "B2_tomography", "K0_kind"]
LEARNED = ["GCN", "MLP_local", "B3_GB"]


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_csv(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def checked(d, name, used):
    man = json.loads((d / "run_manifest.json").read_text(encoding="utf-8"))
    h = sha256(d / name)
    if man["files"][name] != h:
        raise SystemExit(f"{d / name} differs from its run manifest")
    used[(d / name).relative_to(ROOT).as_posix()] = h
    used[(d / "run_manifest.json").relative_to(ROOT).as_posix()] = sha256(d / "run_manifest.json")
    return read_csv(d / name)


def r3(x):
    return None if x is None else round(x, 3)


def pooled(rows):
    n = len(rows)
    return {"n_windows": n, "n_experiments": len({r["experiment_id"] for r in rows}),
            "top1": sum(float(r["top1"]) for r in rows) / n, "top3": sum(float(r["top3"]) for r in rows) / n,
            "mrr": sum(float(r["rr"]) for r in rows) / n}


def main():
    used = {}
    main_rows, breakdown = [], []
    for ds in ("SMALL", "LARGE"):
        fm = checked(SOURCES[ds], "fold_metrics.csv", used)
        wm = checked(SOURCES[ds], "window_metrics.csv", used)
        for regime, split in REGIMES:
            for m in METHODS:
                folds = [r for r in fm if r["split"] == split and r["method"] == m and r["breakout"] == "all_active"]
                wins = [r for r in wm if r["split"] == split and r["method"] == m]
                if not folds:
                    continue
                p = pooled(wins)
                fold_n = sorted(int(r["n"]) for r in folds)
                if sum(fold_n) != p["n_windows"]:
                    raise SystemExit(f"{ds} {split} {m}: fold sizes do not add up to the pooled windows")
                row = {"regime": regime, "split": split, "dataset": ds, "train": ds, "test": ds, "method": m,
                       "seeds": int(wins[0]["seeds"]), "folds": len(folds), "n_windows": p["n_windows"],
                       "n_experiments": p["n_experiments"], "fold_windows": "|".join(str(r["n"]) for r in folds)}
                for k in ("top1", "top3", "mrr"):
                    v = [float(r[k]) for r in folds]
                    row[f"{k}_fold_mean"] = r3(statistics.mean(v))
                    row[f"{k}_fold_sd"] = r3(statistics.stdev(v))
                    row[f"{k}_pooled"] = r3(p[k])
                main_rows.append(row)
                for col in ("family", "target_kind"):
                    groups = defaultdict(list)
                    for r in wins:
                        groups[r[col]].append(r)
                    for g, rr in sorted(groups.items()):
                        q = pooled(rr)
                        breakdown.append({"regime": regime, "dataset": ds, "by": col, "group": g, "method": m,
                                          "n_windows": q["n_windows"], "n_experiments": q["n_experiments"],
                                          "top1_pooled": r3(q["top1"]), "mrr_pooled": r3(q["mrr"])})
    # transfer: one fit, one test set -> pooled only
    tm = checked(SOURCES["TRANSFER"], "metrics.csv", used)
    tw = checked(SOURCES["TRANSFER"], "window_metrics.csv", used)
    for m in METHODS:
        wins = [r for r in tw if r["method"] == m]
        if not wins:
            continue
        p = pooled(wins)
        ref = next(r for r in tm if r["method"] == m and r["breakout"] == "all_active")
        if int(ref["n"]) != p["n_windows"] or abs(float(ref["top1"]) - p["top1"]) > 1e-6 or abs(float(ref["mrr"]) - p["mrr"]) > 1e-6:
            raise SystemExit(f"transfer {m}: pooled windows disagree with metrics.csv")
        row = {"regime": "SMALL -> LARGE transfer", "split": "SMALL->LARGE", "dataset": "SMALL -> LARGE", "train": "SMALL",
               "test": "LARGE", "method": m, "seeds": int(wins[0]["seeds"]), "folds": 1, "n_windows": p["n_windows"],
               "n_experiments": p["n_experiments"], "fold_windows": str(p["n_windows"])}
        for k in ("top1", "top3", "mrr"):
            row[f"{k}_fold_mean"], row[f"{k}_fold_sd"], row[f"{k}_pooled"] = None, None, r3(p[k])
        main_rows.append(row)
        for col in ("family", "target_kind"):
            groups = defaultdict(list)
            for r in wins:
                groups[r[col]].append(r)
            for g, rr in sorted(groups.items()):
                q = pooled(rr)
                breakdown.append({"regime": "SMALL -> LARGE transfer", "dataset": "SMALL -> LARGE", "by": col, "group": g,
                                  "method": m, "n_windows": q["n_windows"], "n_experiments": q["n_experiments"],
                                  "top1_pooled": r3(q["top1"]), "mrr_pooled": r3(q["mrr"])})
    # cross-check: pooled within-LARGE values equal the v5 reference_within_large.csv
    ref = checked(SOURCES["TRANSFER"], "reference_within_large.csv", used)
    for row in (r for r in main_rows if r["dataset"] == "LARGE" and r["method"] in ("GCN", "MLP_local", "B3_GB", "K0_kind")):
        x = next(r for r in ref if r["split"] == row["split"] and r["method"] == row["method"] and r["breakout"] == "all_active")
        if int(x["n"]) != row["n_windows"] or abs(float(x["top1"]) - row["top1_pooled"]) > 6e-4 or abs(float(x["mrr"]) - row["mrr_pooled"]) > 6e-4:
            raise SystemExit(f"pooled LARGE {row['split']} {row['method']} disagrees with reference_within_large.csv")

    # leaders: best learned method on pooled Top-1 overall, and per breakdown group
    leader = {}
    for row in main_rows:
        if row["method"] in LEARNED:
            k = (row["regime"], row["dataset"])
            if k not in leader or row["top1_pooled"] > leader[k][1]:
                leader[k] = (row["method"], row["top1_pooled"])
    groups = defaultdict(list)
    for b in breakdown:
        if b["method"] in LEARNED:
            groups[(b["regime"], b["dataset"], b["by"], b["group"])].append(b)
    for b in breakdown:
        g = groups.get((b["regime"], b["dataset"], b["by"], b["group"]))
        if not g:
            continue
        best = max(x["top1_pooled"] for x in g)
        b["group_leaders"] = "|".join(x["method"] for x in g if x["top1_pooled"] == best)
        b["overall_leader"] = leader[(b["regime"], b["dataset"])][0]
        b["leader_differs"] = int(b["overall_leader"] not in b["group_leaders"].split("|"))

    headline = headlines(main_rows, used)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "headline.json").write_text(json.dumps(headline, indent=2) + "\n", encoding="utf-8", newline="\n")
    write_csv(OUT / "main_table.csv", main_rows)
    write_csv(OUT / "breakdown.csv", breakdown)
    (OUT / "TABLES.md").write_text(tables_md(main_rows, breakdown, leader), encoding="utf-8", newline="\n")
    sources = {"contract": "p8-final-report-v1", "generator": "scripts/build_p8_report.py",
               "generator_sha256": sha256(ROOT / "scripts" / "build_p8_report.py"),
               "sources": dict(sorted(used.items())),
               "outputs": {n: sha256(OUT / n) for n in ("main_table.csv", "breakdown.csv", "TABLES.md", "headline.json")}}
    (OUT / "sources.json").write_text(json.dumps(sources, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"tables -> {OUT} ({len(main_rows)} main rows, {len(breakdown)} breakdown rows)")


P5 = RES / "p5_explain_v1" / "small_dataset_v2__to__dataset-large-phase4c-final"
P7 = RES / "p7_inference_v1"


def headlines(main_rows, used):
    """Figures quoted in docs/graph_ai/P8_FINAL_REPORT.md, each with the file and selector it comes from."""
    out = []

    def main(hid, regime, ds, m, col, label):
        r = next(x for x in main_rows if x["regime"] == regime and x["dataset"] == ds and x["method"] == m)
        out.append({"id": hid, "label": label, "value": f"{r[col]:.3f}",
                    "source": "data/results/p8_report_v1/main_table.csv",
                    "selector": f"regime={regime}, dataset={ds}, method={m}, column={col}",
                    "upstream": {"SMALL": "data/results/p4_gnn_v3/small_dataset_v2/window_metrics.csv",
                                 "LARGE": "data/results/p4_gnn_v4_large/dataset-large-phase4c-final/window_metrics.csv"}
                    .get(ds, "data/results/p4_transfer_v5/small_dataset_v2__to__dataset-large-phase4c-final/window_metrics.csv"),
                    "n_windows": r["n_windows"], "n_experiments": r["n_experiments"]})
    main("H1", "repetition", "LARGE", "GCN", "top1_pooled", "LARGE repetition, GCN Top-1 (pooled)")
    main("H2", "repetition", "LARGE", "B3_GB", "top1_pooled", "LARGE repetition, B3_GB Top-1 (pooled)")
    main("H3", "repetition", "SMALL", "B3_GB", "top1_pooled", "SMALL repetition, B3_GB Top-1 (pooled)")
    main("H4", "unseen target", "LARGE", "B3_GB", "top1_pooled", "LARGE unseen target, B3_GB Top-1 (pooled)")
    main("H5", "unseen target", "LARGE", "GCN", "top1_pooled", "LARGE unseen target, GCN Top-1 (pooled)")
    main("H6", "grouped unseen target", "LARGE", "GCN", "top1_pooled", "LARGE grouped unseen target, GCN Top-1 (pooled)")
    main("H7", "grouped unseen target", "SMALL", "B3_GB", "top1_pooled", "SMALL grouped unseen target, B3_GB Top-1 (pooled)")
    main("H8", "SMALL -> LARGE transfer", "SMALL -> LARGE", "B3_GB", "top1_pooled", "Transfer, B3_GB Top-1")
    main("H9", "SMALL -> LARGE transfer", "SMALL -> LARGE", "B3_GB", "mrr_pooled", "Transfer, B3_GB MRR")
    main("H10", "SMALL -> LARGE transfer", "SMALL -> LARGE", "MLP_local", "top3_pooled", "Transfer, MLP_local Top-3")
    main("H11", "SMALL -> LARGE transfer", "SMALL -> LARGE", "GCN", "top1_pooled", "Transfer, GCN Top-1")
    # DSW-3: a miss shared by the three transferred models
    tm = read_csv(RES / "p4_transfer_v5" / "small_dataset_v2__to__dataset-large-phase4c-final" / "metrics.csv")
    for k, m in enumerate(LEARNED):
        r = next(x for x in tm if x["method"] == m and x["breakout"] == "DSW-3")
        out.append({"id": f"H12{'abc'[k]}", "label": f"Transfer, DSW-3 windows, {m} Top-1", "value": f"{float(r['top1']):.3f}",
                    "source": "data/results/p4_transfer_v5/small_dataset_v2__to__dataset-large-phase4c-final/metrics.csv",
                    "selector": f"method={m}, breakout=DSW-3, column=top1", "n_windows": int(r["n"]), "n_experiments": int(r["experiments"])})
    # L1/L39 and DSW-3 windows of P5 (recorded input, no perturbation)
    sc = checked(P5, "scores.csv", used)

    def p5(hid, case, m, col, label):
        r = next(x for x in sc if x["case"] == case and x["perturbation"] == "none" and x["method"] == m)
        out.append({"id": hid, "label": label, "value": r[col],
                    "source": "data/results/p5_explain_v1/small_dataset_v2__to__dataset-large-phase4c-final/scores.csv",
                    "selector": f"case={case}, perturbation=none, method={m}, column={col}"})
    p5("H13", "A_L1_vs_L39", "GCN", "L39_rank_per_seed", "L1 window: GCN rank of L39 per seed")
    p5("H14", "A_L1_vs_L39", "MLP_local", "L1_rank_per_seed", "L1 window: MLP_local rank of L1 per seed")
    p5("H15", "A_L1_vs_L39", "B3_GB", "L1_rank_mean_prob", "L1 window: B3_GB rank of L1")
    p5("H16", "D_DSW-3_miss", "GCN", "DSW-3_rank_mean_prob", "DSW-3 window: GCN rank of DSW-3 (seed-mean score)")
    p5("H17", "D_DSW-3_miss", "MLP_local", "DSW-3_rank_mean_prob", "DSW-3 window: MLP_local rank of DSW-3 (seed-mean score)")
    p5("H18", "D_DSW-3_miss", "B3_GB", "DSW-3_rank_mean_prob", "DSW-3 window: B3_GB rank of DSW-3")
    # P7: L40 raw-to-viewer
    inf = json.loads((P7 / "inference.json").read_text(encoding="utf-8"))
    par = json.loads((P7 / "parity.json").read_text(encoding="utf-8"))
    for n in ("inference.json", "parity.json", "model_manifest.json"):
        used[(P7 / n).relative_to(ROOT).as_posix()] = sha256(P7 / n)
    t = inf["selected_top3"]["rows"]
    out.append({"id": "H19", "label": "P7 L40 window w05: computed B3_GB top candidate and score", "value": f"{t[0]['id']} {t[0]['score']:.6f}",
                "source": "data/results/p7_inference_v1/inference.json", "selector": "selected_top3.rows[0]"})
    out.append({"id": "H20", "label": "P7 L40: candidates tied at the place-3 score beyond the top 3",
                "value": str(inf["selected_top3"]["more_at_cutoff"]), "source": "data/results/p7_inference_v1/inference.json",
                "selector": "selected_top3.more_at_cutoff"})
    mx = max(w["max_abs_score_diff"] for w in par["scores_vs_v5"]["windows"] if w["v5_saved"])
    out.append({"id": "H21", "label": "P7 parity: max |computed - saved v5| over the saved windows", "value": f"{mx:.1e}",
                "source": "data/results/p7_inference_v1/parity.json", "selector": "max(scores_vs_v5.windows[].max_abs_score_diff)"})
    out.append({"id": "H22", "label": "P7 parity: features equal the recorded export (12 arrays)",
                "value": str(par["features_vs_recorded_export"]["all_equal"]).lower(), "source": "data/results/p7_inference_v1/parity.json",
                "selector": "features_vs_recorded_export.all_equal"})
    return out


def write_csv(path, rows):
    fields = []
    for r in rows:
        fields += [k for k in r if k not in fields]
    with path.open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows({k: ("" if v is None else v) for k, v in r.items()} for r in rows)


def f3(x):
    return "–" if x is None else f"{x:.3f}"


def tables_md(main_rows, breakdown, leader):
    L = ["# P8 tables (generated by `scripts/build_p8_report.py`; do not edit by hand)", "",
         "Exact Top-1 / Top-3 / MRR on active test windows, 78 LARGE or the SMALL candidate set, pessimistic ties. "
         "**Fold mean ± sd** = mean over outer folds (sample sd). **Pooled** = every active test window once. "
         "GCN and MLP_local: each window averaged over 5 outer seeds. `n win / n exp` = test windows / test experiments "
         "summed over folds (each experiment is tested once per split).", ""]
    for regime in ("repetition", "unseen target", "grouped unseen target", "SMALL -> LARGE transfer"):
        L += [f"## {regime}", "", "| dataset | method | folds | n win / n exp | Top-1 fold mean ± sd | MRR fold mean ± sd | "
              "Top-1 pooled | Top-3 pooled | MRR pooled |", "|---|---|---|---|---|---|---|---|---|"]
        for r in (x for x in main_rows if x["regime"] == regime):
            fm = "–" if r["top1_fold_mean"] is None else f"{r['top1_fold_mean']:.3f} ± {r['top1_fold_sd']:.3f}"
            fmm = "–" if r["mrr_fold_mean"] is None else f"{r['mrr_fold_mean']:.3f} ± {r['mrr_fold_sd']:.3f}"
            lead = " **(lead)**" if leader[(regime, r["dataset"])][0] == r["method"] else ""
            L.append(f"| {r['dataset']} | {r['method']}{lead} | {r['folds']} | {r['n_windows']} / {r['n_experiments']} | {fm} | {fmm} | "
                     f"{f3(r['top1_pooled'])} | {f3(r['top3_pooled'])} | {f3(r['mrr_pooled'])} |")
        L.append("")
    L += ["## Where the leader changes (pooled Top-1 of GCN / MLP_local / B3_GB, by fault family and target kind)", "",
          "Only groups whose best learned method differs from the overall leader of that regime and dataset. "
          "Small groups (n win < 30) are marked; treat them as indications.", "",
          "| regime | dataset | group | n win / n exp | GCN | MLP_local | B3_GB | group leader | overall leader |",
          "|---|---|---|---|---|---|---|---|---|"]
    idx = defaultdict(dict)
    for b in breakdown:
        idx[(b["regime"], b["dataset"], b["by"], b["group"])][b["method"]] = b
    for (regime, ds, by, g), ms in idx.items():
        b = ms.get("GCN") or next(iter(ms.values()))
        if not b.get("leader_differs"):
            continue
        small = " (small)" if b["n_windows"] < 30 else ""
        L.append(f"| {regime} | {ds} | {by.replace('target_kind', 'kind')}={g} | {b['n_windows']} / {b['n_experiments']}{small} | "
                 + " | ".join(f3(ms[m]["top1_pooled"]) if m in ms else "–" for m in LEARNED)
                 + f" | {b['group_leaders'].replace('|', ', ')} | {b['overall_leader']} |")
    L.append("")
    L += ["## All family and kind groups (pooled Top-1 / MRR)", "", "| regime | dataset | group | n win / n exp | GCN | MLP_local | B3_GB | K0_kind |",
          "|---|---|---|---|---|---|---|---|"]
    for (regime, ds, by, g), ms in idx.items():
        b = next(iter(ms.values()))
        L.append(f"| {regime} | {ds} | {by.replace('target_kind', 'kind')}={g} | {b['n_windows']} / {b['n_experiments']} | "
                 + " | ".join(f"{f3(ms[m]['top1_pooled'])} / {f3(ms[m]['mrr_pooled'])}" if m in ms else "–" for m in LEARNED + ["K0_kind"]) + " |")
    L.append("")
    return "\n".join(L)


if __name__ == "__main__":
    main()
