"""LARGE dataset review (contract large-dataset-review-v1): recompute, from frozen files only, every figure quoted
in docs/large/LARGE_DATASET_REVIEW.md. Standard library only; output is byte-stable.

Writes data/results/large_dataset_review_v1/{summary.json, sources.json}.
"""
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "results" / "large_dataset_review_v1"
SRC = {
    "topology": "topologies/large.json",
    "experiments": "data/processed/dataset-large-phase4c-final/experiments.csv",
    "design_check": "data/validation/large_phase4/design_check.json",
    "window_metrics": "data/results/p4_gnn_v4_large/dataset-large-phase4c-final/window_metrics.csv",
}
METHODS = ("GCN", "MLP_local", "B3_GB")
SPLITS = ("S1_repetition", "S3_location", "S3_grouped_G1G2")
BREAKOUTS = ("all_active", "unambiguous", "ambiguous", "kind_link", "kind_switch", "kind_host")


def rows(rel):
    with (ROOT / rel).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def r3(x):
    return round(x, 3)


def main():
    topo = json.loads((ROOT / SRC["topology"]).read_text(encoding="utf-8"))
    kind = {n["id"]: n["type"] for n in topo["nodes"]}
    kind.update({l["id"]: "link" for l in topo["links"]})
    candidates = Counter(kind.values())

    exps = rows(SRC["experiments"])
    faulted = [e for e in exps if e["fault_family"] != "NONE"]
    targets = sorted({e["fault_target"] for e in faulted})
    by_kind = defaultdict(list)
    for t in targets:
        by_kind[kind[t]].append(t)
    runs_per_target = Counter(e["fault_target"] for e in faulted)

    dc = json.loads((ROOT / SRC["design_check"]).read_text(encoding="utf-8"))
    invisible = dc["probe_invisible_faults"]
    fault_conditions = [c for c in dc["conditions"] if c["fault_type"] != "NONE"]
    invisible_runs = sum(c["repetitions"] for c in fault_conditions
                         if c["predicted_probe_observability"] == "probe_invisible")
    family_runs = {f: v["runs"] for f, v in sorted(dc["families"].items()) if f != "healthy"}

    wm = rows(SRC["window_metrics"])
    acc = defaultdict(lambda: [0, 0.0, 0.0, 0.0])
    for r in wm:
        if r["method"] not in METHODS or r["split"] not in SPLITS:
            continue
        for b in r["breakouts"].split("|"):
            if b in BREAKOUTS:
                a = acc[(r["split"], r["method"], b)]
                a[0] += 1; a[1] += float(r["top1"]); a[2] += float(r["top3"]); a[3] += float(r["set_hit"])
    scores = {s: {m: {b: {"n_windows": acc[(s, m, b)][0],
                          "top1": r3(acc[(s, m, b)][1] / acc[(s, m, b)][0]),
                          "top3": r3(acc[(s, m, b)][2] / acc[(s, m, b)][0]),
                          "set_hit": r3(acc[(s, m, b)][3] / acc[(s, m, b)][0])}
                      for b in BREAKOUTS} for m in METHODS} for s in SPLITS}
    active = scores["S1_repetition"]["GCN"]["all_active"]["n_windows"]

    summary = {
        "contract": "large-dataset-review-v1",
        "coverage": {
            "candidates": sum(candidates.values()),
            "candidates_by_kind": dict(sorted(candidates.items())),
            "faulted_targets": len(targets),
            "faulted_targets_by_kind": {k: len(v) for k, v in sorted(by_kind.items())},
            "faulted_target_ids": {k: v for k, v in sorted(by_kind.items())},
            "never_faulted": sum(candidates.values()) - len(targets),
            "fault_runs": len(faulted),
            "fault_runs_per_target_min_max": [min(runs_per_target.values()), max(runs_per_target.values())],
            "conditions": dc["n_conditions"],
            "fault_conditions": len(fault_conditions),
            "repetitions_per_condition": sorted({c["repetitions"] for c in dc["conditions"]}),
        },
        "observability": {
            "probe_invisible_conditions": len(invisible),
            "probe_invisible_condition_ids": invisible,
            "probe_invisible_fault_runs": invisible_runs,
            "probe_ambiguity_groups": dc["probe_ambiguity_groups"],
            "startup_blocked_links": dc["predicted_startup_blocked"],
            "active_windows": active,
            "ambiguous_windows": scores["S1_repetition"]["GCN"]["ambiguous"]["n_windows"],
        },
        "traffic": {"flow_runs": dict(sorted(dc["flow_runs"].items())),
                    "flow_share_max": r3(max(dc["flow_runs"].values()) / dc["runs"])},
        "balance": {"fault_family_runs": family_runs,
                    "min_max": [min(family_runs.values()), max(family_runs.values())]},
        "scores_pooled": scores,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    dump = lambda o: json.dumps(o, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    (OUT / "summary.json").write_text(dump(summary), encoding="utf-8", newline="\n")
    sources = {rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() for rel in sorted(SRC.values())}
    (OUT / "sources.json").write_text(dump({"contract": "large-dataset-review-v1", "sources": sources}),
                                      encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(ROOT).as_posix()}/summary.json and sources.json")


if __name__ == "__main__":
    main()
