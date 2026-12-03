#!/usr/bin/env python3
"""Export training tensors for one dataset, profile and availability policy (P3 step 2). Needs numpy.

    python scripts/export_graph_tensors.py data/processed/small_dataset_v2 --profile G1+G2
    python scripts/export_graph_tensors.py data/processed/dataset-large-phase4c-final --profile G1+G2 \
        --availability zero_traffic_inband          # optional G2 sensitivity export

Default output: data/interim/graph_tensors/<dataset>/<profile>__<availability>/ (git-ignored,
regenerable). Contents, all deterministic (no timestamps; a repeated export is byte-identical):

    graph/      node_kind.npy [V], edge_index.npy [2, 2I], incidence.npy [I, 3] (device, link node, end)
    features/   X_*, M_* (value, availability mask), D_*, MD_* (delta to reference baseline, its mask)
                for * in dev [S, N_dev, F_dev], end [S, I, F_end], link [S, N_link, F_link]
    samples.csv sample metadata (identifiers and conditions; never model inputs, never labels)
    manifest.json   profile, availability and baseline policies, feature order and groups, graph order,
                    SHA-256 of inputs, code and every array. Label-free.
    labels/     y_*.npy and labels_manifest.json (written only if labels_window.csv exists)
    availability_report.json   masked readings by phase (uses labels; written only with labels)
"""
import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall import feature_profiles as FP  # noqa: E402
from smartmall import graph_export as GX  # noqa: E402

FEATURE_ARRAYS = {"dev": "dev", "end": "end", "link": "link"}
CODE = ("src/smartmall/feature_profiles.py", "src/smartmall/graph_export.py", "scripts/export_graph_tensors.py")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, array, registry, root):
    path.parent.mkdir(parents=True, exist_ok=True)
    np.save(path, array, allow_pickle=False)
    registry[path.relative_to(root).as_posix()] = {"shape": list(array.shape), "dtype": str(array.dtype),
                                                   "sha256": sha256(path)}


def grid(values, n_rows, n_cols, dtype):
    a = np.array(values, dtype=dtype)
    return a.reshape(len(values), n_rows, n_cols)


def export(dataset_dir, out_dir, profile, availability):
    dataset_dir, out_dir = Path(dataset_dir), Path(out_dir)
    res = GX.build_features(dataset_dir, profile, availability)
    g = res["graph"]
    names = res["feature_names"]
    registry = {}
    save(out_dir / "graph" / "node_kind.npy", np.array(g["node_kind"], dtype=np.int8), registry, out_dir)
    save(out_dir / "graph" / "edge_index.npy", np.array(g["edge_index"], dtype=np.int32), registry, out_dir)
    save(out_dir / "graph" / "incidence.npy",
         np.array([[d, g["n_devices"] + e, end] for d, e, end, _l, _n in g["interfaces"]], dtype=np.int32).reshape(-1, 3),
         registry, out_dir)
    rows = {"dev": g["n_devices"], "end": len(g["interfaces"]), "link": g["n_links"]}
    cols = {"dev": len(names["device"]), "end": len(names["interface_end"]), "link": len(names["link"])}
    for key in ("dev", "end", "link"):
        a = res["arrays"]
        for prefix, src, dtype in (("X", key, np.float32), ("M", key + "_mask", np.uint8),
                                   ("D", key + "_delta", np.float32), ("MD", key + "_delta_mask", np.uint8)):
            save(out_dir / "features" / f"{prefix}_{key}.npy", grid(a[src], rows[key], cols[key], dtype),
                 registry, out_dir)
    sample_fields = list(res["samples"][0])
    with (out_dir / "samples.csv").open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=sample_fields, lineterminator="\n")
        w.writeheader()
        w.writerows(res["samples"])
    registry["samples.csv"] = {"rows": len(res["samples"]), "sha256": sha256(out_dir / "samples.csv")}
    manifest = {
        "format": GX.EXPORT_FORMAT,
        "dataset": dataset_dir.name,
        "profile": profile,
        "profile_spec_version": FP.PROFILE_SPEC_VERSION,
        "availability_policy": {"name": availability, "primary": availability == "recorded",
                                "description": GX.AVAILABILITY_POLICIES[availability]},
        "baseline_policy": {"name": GX.BASELINE_POLICY, "reference_windows_by_protocol": GX.REFERENCE_WINDOWS,
                            "statistic": "mean over reference windows where the value is available",
                            "samples": "windows after the reference windows only",
                            "delta": "value - baseline; delta mask = value mask AND at least one reference value"},
        "graph": {"n_devices": g["n_devices"], "n_links": g["n_links"], "n_nodes": len(g["node_kind"]),
                  "n_interfaces": len(g["interfaces"]), "node_kind_codes": GX.NODE_KIND,
                  "candidates": g["candidates"],
                  "interfaces": [{"interface": i, "link_id": l, "device": n, "end": end}
                                 for i, (_d, _e, end, l, n) in enumerate(g["interfaces"])]},
        "features": {"device": names["device"], "interface_end": names["interface_end"], "link": names["link"],
                     "groups": res["feature_groups"]},
        "counts": res["stats"],
        "inputs": {name: sha256(dataset_dir / name) for name in GX.FEATURE_INPUTS},
        "code": {rel: sha256(ROOT / rel) for rel in CODE},
        "files": registry,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    labels_path = dataset_dir / "labels_window.csv"
    if labels_path.is_file():
        write_labels(dataset_dir, out_dir, res)
    return out_dir


def write_labels(dataset_dir, out_dir, res):
    labels = GX.build_labels(dataset_dir, res["samples"], res["graph"])
    registry = {}
    dtypes = {"y_target": np.int16}
    for name, values in labels.items():
        save(out_dir / "labels" / f"{name}.npy", np.array(values, dtype=dtypes.get(name, np.int8)), registry, out_dir)
    (out_dir / "labels" / "labels_manifest.json").write_text(json.dumps({
        "families": GX.FAMILIES, "phases": GX.PHASES, "candidates": res["graph"]["candidates"],
        "target": "graph-node index of fault_target in active windows, else -1",
        "target_kind": "-1 none, 0 device, 1 link",
        "labels_window_sha256": sha256(dataset_dir / "labels_window.csv"), "files": registry,
    }, indent=2) + "\n", encoding="utf-8", newline="\n")
    # availability report: how the policy masks readings, by phase (an evaluation report, not a feature)
    phase = {(r["experiment_id"], r["window_id"]): r["phase"] for r in GX._rows(dataset_dir / "labels_window.csv")}
    windows, flagged, devices = Counter(), Counter(), Counter()
    for w in res["window_log"]:
        p = phase[(w["experiment_id"], w["window_id"])] + (" (reference)" if w["reference"] else "")
        windows[p] += 1
        flagged[p] += bool(w["unreachable_devices"])
        devices[p] += len(w["unreachable_devices"])
    # masked values per feature and phase; switches never have probe features (not applicable: see node_kind)
    masked = {}
    kinds = res["graph"]["node_kind"]
    for key, feats in (("dev", res["feature_names"]["device"]), ("end", res["feature_names"]["interface_end"]),
                       ("link", res["feature_names"]["link"])):
        m = res["arrays"][key + "_mask"]
        per = {f: Counter() for f in feats}
        tot = Counter()
        for s, grid_ in zip(res["samples"], m):
            p = phase[(s["experiment_id"], s["window_id"])]
            for r_idx, row in enumerate(grid_):
                if key == "dev" and kinds[r_idx] == GX.NODE_KIND["switch"]:
                    continue
                tot[p] += 1
                for f, v in zip(feats, row):
                    per[f][p] += (v == 0)
        masked[key] = {"rows_by_phase": dict(sorted(tot.items())),
                       "masked_by_feature": {f: dict(sorted(c.items())) for f, c in per.items()}}
        if key == "dev":
            masked[key]["note"] = "host devices only (switches have no probe features by construction)"
    (out_dir / "availability_report.json").write_text(json.dumps({
        "availability_policy": res["availability"],
        "windows_with_unreachable_device": {p: {"windows": windows[p], "flagged": flagged[p],
                                                "device_windows": devices[p]} for p in sorted(windows)},
        "masked_values_in_samples": masked,
    }, indent=2) + "\n", encoding="utf-8", newline="\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dataset", type=Path, help="dataset folder (data/processed/...)")
    ap.add_argument("--profile", required=True, choices=GX.EXPORT_PROFILES)
    ap.add_argument("--availability", default="recorded", choices=tuple(GX.AVAILABILITY_POLICIES))
    ap.add_argument("--out", type=Path, help="output folder (default under data/interim/graph_tensors/)")
    ap.add_argument("--overwrite", action="store_true", help="replace an existing export folder")
    args = ap.parse_args()
    out = args.out or (ROOT / "data" / "interim" / "graph_tensors" / args.dataset.name /
                       f"{args.profile.replace('+', '_')}__{args.availability}")
    if out.exists() and any(out.iterdir()):
        if not args.overwrite:
            sys.exit(f"{out} exists; pass --overwrite to replace it")
        for p in sorted(out.rglob("*"), reverse=True):
            p.unlink() if p.is_file() else p.rmdir()
    export(args.dataset, out, args.profile, args.availability)
    print(f"exported {args.dataset.name} {args.profile} {args.availability} -> {out}")


if __name__ == "__main__":
    main()
