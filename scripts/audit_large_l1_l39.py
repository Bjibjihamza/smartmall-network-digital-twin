#!/usr/bin/env python3
"""Read-only audit: traffic direction on L1 and L39 in LARGE, from saved telemetry and saved v4 predictions.

    python scripts/audit_large_l1_l39.py

Question: after an L1 failure, does traffic move ONTO L39 (L39 gains rate) or OFF it (L39 loses rate),
and does that explain why models rank L39 above L1 on held-out L1 faults?

Reads only (hash-recorded): data/processed/dataset-large-phase4c-final/{interface_window,labels_window,
experiments,graph_schema}.csv|json, data/eval_meta/.../experiment_eval.csv, the recorded G1+G2 export
(D_end deltas the models see) and the frozen v4 results (checked against their run manifest). Nothing is
refitted and no v4 file is written. Output in data/results/p4_gnn_v4_audit/dataset-large-phase4c-final/:
    link_rates.csv        per (fault, phase, link, direction): mean tx Mbps and pps, and the change vs warm-up
    model_inputs.csv      per (fault, link end): mean D_end delta (Mbps, pps) over active windows (model input)
    l1_l39_ranks.csv      per (fault, split, method): rank of L1 and of L39 and how often each is on top
    L1_L39.md, audit_manifest.json
"""
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DS = "dataset-large-phase4c-final"
DATA = ROOT / "data" / "processed" / DS
EVAL = ROOT / "data" / "eval_meta" / DS
EXPORT = ROOT / "data" / "interim" / "graph_tensors" / DS / "G1_G2__recorded"
V4 = ROOT / "data" / "results" / "p4_gnn_v4_large" / DS
OUT = ROOT / "data" / "results" / "p4_gnn_v4_audit" / DS
LINKS = ("L1", "L2", "L3", "L39", "L40")
FAULTS = (("LINK_FAILURE", "L1"), ("LINK_FAILURE", "L39"), ("LINK_DELAY", "L1"), ("LINK_DELAY", "L39"), ("LINK_LOSS", "L39"))
WARMUP = 3                                      # reference windows of scenario_v3 (export baseline_policy)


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


def main():
    m4 = json.loads((V4 / "run_manifest.json").read_text(encoding="utf-8"))
    for name, h in m4["files"].items():
        if sha256(V4 / name) != h:
            raise SystemExit(f"v4 result {name} differs from its manifest")
    em = json.loads((EXPORT / "manifest.json").read_text(encoding="utf-8"))
    if em["baseline_policy"]["reference_windows_by_protocol"].get("scenario_v3") != WARMUP:
        raise SystemExit("unexpected warm-up length")
    exps = {e["experiment_id"]: e for e in read(DATA / "experiments.csv")}
    ee = {r["experiment_id"]: r for r in read(EVAL / "experiment_eval.csv")}
    edges = {e["link_id"]: (e["source"], e["target"]) for e in json.loads((DATA / "graph_schema.json").read_text(encoding="utf-8"))["edges"]}
    ids = {f: sorted(e for e, x in exps.items() if (x["fault_family"], x["fault_target"]) == f) for f in FAULTS}

    # ------------------------------------------------------------- telemetry: rate per link direction
    phase = {(r["experiment_id"], r["window_id"]): r["phase"] for r in read(DATA / "labels_window.csv")}
    want = {e for v in ids.values() for e in v}
    tel = defaultdict(dict)                      # (exp, window) -> {(link, src->dst): (tx_mbps, tx_pps)}
    for r in read(DATA / "interface_window.csv"):
        if r["experiment_id"] in want and r["link_id"] in LINKS:
            tel[(r["experiment_id"], r["window_id"])][(r["link_id"], f"{r['node_id']}->{r['peer_node_id']}")] = \
                (float(r["tx_mbps"] or "nan"), float(r["tx_pps"] or "nan"))
    rate_rows = []
    for f, es in ids.items():
        acc = defaultdict(list)
        for e in es:
            wins = sorted({w for (x, w) in tel if x == e})
            base = {}
            for key in {k for w in wins[:WARMUP] for k in tel[(e, w)]}:
                vals = np.array([tel[(e, w)][key] for w in wins[:WARMUP] if key in tel[(e, w)]])
                base[key] = np.nanmean(vals, 0)
            for w in wins[WARMUP:]:
                for key, v in tel[(e, w)].items():
                    acc[(phase[(e, w)], key)].append((v[0], v[1], v[0] - base[key][0], v[1] - base[key][1]))
            for w in wins[:WARMUP]:
                for key, v in tel[(e, w)].items():
                    acc[("warm-up", key)].append((v[0], v[1], 0.0, 0.0))
        for (ph, (link, d)), vs in sorted(acc.items(), key=lambda kv: (kv[0][1][0], kv[0][1][1], kv[0][0])):
            a = np.array(vs)
            rate_rows.append({"family": f[0], "target": f[1], "experiments": len(es), "phase": ph, "link": link,
                              "direction": d, "windows": len(vs), "tx_mbps": f"{np.nanmean(a[:, 0]):.3f}",
                              "tx_pps": f"{np.nanmean(a[:, 1]):.1f}", "d_tx_mbps_vs_warmup": f"{np.nanmean(a[:, 2]):+.3f}",
                              "d_tx_pps_vs_warmup": f"{np.nanmean(a[:, 3]):+.1f}"})

    # ------------------------------------------------------------- what the models see (export deltas)
    samples = read(EXPORT / "samples.csv")
    D = np.load(EXPORT / "features" / "D_end.npy").astype(float)
    MD = np.load(EXPORT / "features" / "MD_end.npy").astype(bool)
    active = np.load(EXPORT / "labels" / "y_fault_active.npy").astype(int)
    names = em["features"]["interface_end"]
    ifaces = em["graph"]["interfaces"]
    inp_rows = []
    for f, es in ids.items():
        rows = [i for i, s in enumerate(samples) if s["experiment_id"] in es and active[i]]
        for j, itf in enumerate(ifaces):
            if itf["link_id"] not in LINKS:
                continue
            rec = {"family": f[0], "target": f[1], "active_windows": len(rows), "link": itf["link_id"], "end_device": itf["device"]}
            for col in ("rx_mbps", "tx_mbps", "rx_pps", "tx_pps"):
                k = names.index(col)
                v = D[rows, j, k][MD[rows, j, k]]
                rec[f"d_{col}"] = f"{v.mean():+.3f}" if v.size else ""
            inp_rows.append(rec)

    # ------------------------------------------------------------- saved predictions: L1 vs L39
    rank_rows = []
    g = defaultdict(list)
    for r in read(V4 / "per_sample_scores.csv"):
        x = exps[r["experiment_id"]]
        f = (x["fault_family"], x["fault_target"])
        if f in ids:
            g[(f, r["split"], r["method"])].append(r)
    for (f, split, meth), rs in sorted(g.items()):
        def rank_of(r, c):
            s = float(r[f"s_{c}"])
            others = [float(v) for k, v in r.items() if k.startswith("s_")]
            return sum(o >= s for o in others)              # pessimistic rank
        r1 = [rank_of(r, "L1") for r in rs]
        r39 = [rank_of(r, "L39") for r in rs]
        tops = Counter(r["top_set"] for r in rs)
        rank_rows.append({"family": f[0], "target": f[1], "split": split, "method": meth, "rows": len(rs),
                          "mean_rank_L1": f"{np.mean(r1):.2f}", "mean_rank_L39": f"{np.mean(r39):.2f}",
                          "L1_above_L39": f"{np.mean([a < b for a, b in zip(r1, r39)]):.3f}",
                          "top_L1": f"{sum(v for k, v in tops.items() if 'L1' in k.split('|')) / len(rs):.3f}",
                          "top_L39": f"{sum(v for k, v in tops.items() if 'L39' in k.split('|')) / len(rs):.3f}",
                          "most_frequent_top": "; ".join(f"{k} x{v}" for k, v in tops.most_common(3))})

    OUT.mkdir(parents=True, exist_ok=True)
    write(OUT / "link_rates.csv", rate_rows)
    write(OUT / "model_inputs.csv", inp_rows)
    write(OUT / "l1_l39_ranks.csv", rank_rows)
    (OUT / "L1_L39.md").write_text(report(rate_rows, inp_rows, rank_rows, ids, ee, edges), encoding="utf-8", newline="\n")
    manifest = {"purpose": "read-only audit of L1/L39 traffic direction in LARGE; v4 results untouched, nothing refitted",
                "inputs": {"v4 run_manifest.json": sha256(V4 / "run_manifest.json"),
                           **{f: sha256(DATA / f) for f in ("interface_window.csv", "labels_window.csv", "experiments.csv", "graph_schema.json")},
                           "experiment_eval.csv": sha256(EVAL / "experiment_eval.csv"),
                           "G1+G2 export manifest": sha256(EXPORT / "manifest.json")},
                "code": {"scripts/audit_large_l1_l39.py": sha256(Path(__file__))},
                "files": {p.name: sha256(p) for p in sorted(OUT.iterdir()) if p.name != "audit_manifest.json"}}
    (OUT / "audit_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"audit -> {OUT}")


def report(rate_rows, inp_rows, rank_rows, ids, ee, edges):
    L = ["# Audit: L1 / L39 traffic direction in LARGE (read-only)", "",
         "Saved telemetry (`interface_window.csv`) and saved v4 predictions only; nothing refitted. "
         "Generated by `scripts/audit_large_l1_l39.py`.", "",
         "Links: " + ", ".join(f"{k} = {a}–{b}" for k, (a, b) in edges.items() if k in LINKS) + ".", "",
         "Rerouting metadata (experiment_eval, predicted / observed flow links) for LINK_FAILURE:L1: " +
         "; ".join(f"{ee[e]['predicted_flow_links'] or '-'} / {ee[e]['observed_flow_links'] or '-'}" for e in ids[("LINK_FAILURE", "L1")]) + ".", "",
         "## Rate per link direction: mean tx Mbps (change vs the experiment's own warm-up)", ""]
    for f in ids:
        rs = [r for r in rate_rows if (r["family"], r["target"]) == f]
        phases = [p for p in ("warm-up", "healthy", "failed", "recovered") if any(r["phase"] == p for r in rs)]
        L += [f"### {f[0]}:{f[1]} ({len(ids[f])} experiments)", "",
              "| link | direction | " + " | ".join(phases) + " |", "|---|---|" + "---|" * len(phases)]
        keys = sorted({(r["link"], r["direction"]) for r in rs}, key=lambda k: (LINKS.index(k[0]), k[1]))
        idx = {(r["phase"], r["link"], r["direction"]): r for r in rs}
        for k in keys:
            cells = []
            for p in phases:
                r = idx.get((p,) + k)
                cells.append("-" if r is None else (r["tx_mbps"] if p == "warm-up" else f"{r['tx_mbps']} ({r['d_tx_mbps_vs_warmup']})"))
            L.append(f"| {k[0]} | {k[1]} | " + " | ".join(cells) + " |")
        L.append("")
    L += ["## Model input: mean delta per link end over active windows (Mbps)", "",
          "| fault | link | end device | Δrx Mbps | Δtx Mbps | Δrx pps | Δtx pps |", "|---|---|---|---|---|---|---|"]
    for r in inp_rows:
        L.append(f"| {r['family']}:{r['target']} | {r['link']} | {r['end_device']} | {r['d_rx_mbps']} | {r['d_tx_mbps']} | "
                 f"{r['d_rx_pps']} | {r['d_tx_pps']} |")
    L += ["", "## Saved predictions: L1 vs L39 (pessimistic ranks, all windows and seeds)", "",
          "| fault | split | method | rows | mean rank L1 | mean rank L39 | L1 above L39 | L1 on top | L39 on top | most frequent top sets |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rank_rows:
        if r["method"] == "K0_kind":
            continue
        L.append(f"| {r['family']}:{r['target']} | {r['split']} | {r['method']} | {r['rows']} | {r['mean_rank_L1']} | "
                 f"{r['mean_rank_L39']} | {r['L1_above_L39']} | {r['top_L1']} | {r['top_L39']} | {r['most_frequent_top']} |")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
