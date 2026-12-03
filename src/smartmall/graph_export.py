"""Training-graph export, P3 step 2 (pure Python; the numpy writer is scripts/export_graph_tensors.py).

Graph: an incidence graph. Every device (switch or host) and every link is a graph node; every
interface (one end of one link) is an incidence edge device <-> link. Devices and links are both
prediction candidates (graph-node index = candidate index):

    graph node i < N_dev        device i, in graph_schema.json node order
    graph node N_dev + e        link e, in graph_schema.json edge order
    interface 2e / 2e + 1       link e measured at its source / target device

Features (feature_profiles profiles G1 and G1+G2 only; G3 is never exported here):
    device     [S, N_dev, F_dev]  probe aggregates (G1) + interface totals (G2)
    interface  [S, I, F_end]      counters measured at that interface (G2), on the incidence edge
    link       [S, N_link, F_link] symmetric summary of the two ends (G2): min/max over ends
Every value has a mask (1 = available). Values with mask 0 are 0.0.

Availability policies:
    recorded             (primary) masks exactly as recorded: a reading is unavailable only when
                         its cell is empty in the dataset.
    zero_traffic_inband  (optional G2 sensitivity) a device whose every own interface shows 0 rx and
                         0 tx packets/s in the window is treated as unreachable by an in-band
                         collector: its own readings are masked and the probes it sourced are
                         missing. A function of that window's G2 values only; never of labels.

Baseline policy reference_prefix_mean: the first R windows of an experiment are its reference
history (R fixed per protocol, never read from labels). Only windows after them are samples. For
every sample and value, delta = value - mean(value over reference windows where it was available).
Samples therefore never depend on later windows, and every sample has the same reference length.

Labels are read by ``build_labels`` only, from labels_window.csv; ``build_features`` never opens it.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

from . import feature_profiles as FP

EXPORT_FORMAT = "smartmall-graph-tensors/1"
EXPORT_PROFILES = ("G1", "G1+G2")
AVAILABILITY_POLICIES = {
    "recorded": "Primary benchmark. Masks exactly as recorded (empty dataset cell = unavailable).",
    "zero_traffic_inband": "Optional G2 sensitivity export. A device with 0 rx and 0 tx packets/s on every "
                           "own interface in a window is unreachable for an in-band collector: its own "
                           "interface readings and totals are masked and the probes it sourced are missing.",
}
BASELINE_POLICY = "reference_prefix_mean"
REFERENCE_WINDOWS = {"small_scenario_v2": 3, "scenario_v3": 3, "small_link_v1": 2}
NODE_KIND = {"switch": 0, "host": 1, "link": 2}
LINK_SUMMARY = ["end_pps_min", "end_pps_max", "end_mbps_min", "end_mbps_max"]
FAMILIES = ["NONE", "LINK_FAILURE", "LINK_DELAY", "LINK_LOSS", "LINK_BANDWIDTH", "NODE_FAILURE",
            "SWITCH_BLACKHOLE"]
PHASES = ["healthy", "failed", "recovered"]
FEATURE_INPUTS = ("graph_schema.json", "interface_window.csv", "pair_window.csv", "experiments.csv")


def _rows(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def build_graph(schema):
    """Static incidence graph from graph_schema.json."""
    devices = [n["node_id"] for n in schema["nodes"]]
    links = [e["link_id"] for e in schema["edges"]]
    n_dev = len(devices)
    interfaces = []                     # (device index, link index, end 0/1, link_id, device_id)
    for e_idx, e in enumerate(schema["edges"]):
        for end, dev in ((0, e["source"]), (1, e["target"])):
            interfaces.append((devices.index(dev), e_idx, end, e["link_id"], dev))
    src = [i[0] for i in interfaces] + [n_dev + i[1] for i in interfaces]
    dst = [n_dev + i[1] for i in interfaces] + [i[0] for i in interfaces]
    return {"devices": devices, "links": links, "n_devices": n_dev, "n_links": len(links),
            "node_kind": [NODE_KIND[n["type"]] for n in schema["nodes"]] + [NODE_KIND["link"]] * len(links),
            "candidates": devices + links,
            "interfaces": interfaces, "edge_index": [src, dst]}


def _feature_spec(profile):
    if profile not in EXPORT_PROFILES:
        raise ValueError(f"export profile must be one of {EXPORT_PROFILES}, not {profile!r}")
    dev, end = FP.profile_features(profile)
    return dev, end, (LINK_SUMMARY if end else [])


def _window_features(graph, pairs, intf, dev_names, end_cols, link_names, availability):
    """Values and masks of one window: (dev, dev_mask, end, end_mask, link, link_mask, unreachable)."""
    devices = graph["devices"]
    own = defaultdict(list)
    for d_idx, _e, _end, link_id, dev in graph["interfaces"]:
        row = intf.get((link_id, dev))
        if row is not None:
            own[d_idx].append(row)
    unreachable = set()
    if availability == "zero_traffic_inband":
        for d_idx, rows in own.items():
            pps = [(FP._num(r.get("rx_pps")), FP._num(r.get("tx_pps"))) for r in rows]
            if pps and all(rx == 0.0 and tx == 0.0 for rx, tx in pps):   # None (missing) is not zero
                unreachable.add(d_idx)
    # interface ends
    end_v, end_m = [], []
    for d_idx, _e, _end, link_id, dev in graph["interfaces"]:
        row = {} if d_idx in unreachable else intf.get((link_id, dev), {})
        vals = [FP._num(row.get(c)) for c in end_cols]
        end_v.append([v if v is not None else 0.0 for v in vals])
        end_m.append([int(v is not None) for v in vals])
    # devices
    dev_v, dev_m = [], []
    unreachable_ids = {devices[i] for i in unreachable}
    for d_idx, dev in enumerate(devices):
        involved = [p for p in pairs if dev in (p["source_node_id"], p["target_node_id"])
                    and p["source_node_id"] not in unreachable_ids]
        observed = [o for o in map(FP.normalize_probe, involved) if o is not None]
        rtts = [o["rtt_ms"] for o in observed if o["rtt_ms"] is not None]
        rows = [] if d_idx in unreachable else own.get(d_idx, [])
        rx = [v for v in (FP._num(r.get("rx_mbps")) for r in rows) if v is not None]
        tx = [v for v in (FP._num(r.get("tx_mbps")) for r in rows) if v is not None]
        values = {
            "probe_reachable_fraction": (sum(o["reachable"] for o in observed) / len(observed), 1)
            if observed else (0.0, 0),
            "probe_effective_loss_pct": (sum(o["effective_loss_pct"] for o in observed) / len(observed), 1)
            if observed else (0.0, 0),
            "probe_mean_rtt_ms": (sum(rtts) / len(rtts), 1) if rtts else (0.0, 0),
            "total_rx_mbps": (sum(rx), 1) if rx else (0.0, 0),
            "total_tx_mbps": (sum(tx), 1) if tx else (0.0, 0),
        }
        dev_v.append([values[f][0] for f in dev_names])
        dev_m.append([values[f][1] for f in dev_names])
    # links: symmetric summary of the two ends
    link_v, link_m = [[] for _ in range(graph["n_links"])], [[] for _ in range(graph["n_links"])]
    if link_names:
        link_v, link_m = [], []
        idx = {c: i for i, c in enumerate(end_cols)}
        for e_idx in range(graph["n_links"]):
            pps, mbps = [], []
            for i in (2 * e_idx, 2 * e_idx + 1):
                v, m = end_v[i], end_m[i]
                if m[idx["rx_pps"]] and m[idx["tx_pps"]]:
                    pps.append(v[idx["rx_pps"]] + v[idx["tx_pps"]])
                if m[idx["rx_mbps"]] and m[idx["tx_mbps"]]:
                    mbps.append(v[idx["rx_mbps"]] + v[idx["tx_mbps"]])
            link_v.append([min(pps) if pps else 0.0, max(pps) if pps else 0.0,
                           min(mbps) if mbps else 0.0, max(mbps) if mbps else 0.0])
            link_m.append([int(bool(pps))] * 2 + [int(bool(mbps))] * 2)
    return dev_v, dev_m, end_v, end_m, link_v, link_m, sorted(unreachable)


def _baseline(ref_values, ref_masks, value, mask):
    """Delta and delta-mask of one value grid against its reference windows."""
    delta, dmask = [], []
    for r, row in enumerate(value):
        drow, mrow = [], []
        for c, v in enumerate(row):
            avail = [rv[r][c] for rv, rm in zip(ref_values, ref_masks) if rm[r][c]]
            ok = int(bool(mask[r][c]) and bool(avail))
            drow.append(v - sum(avail) / len(avail) if ok else 0.0)
            mrow.append(ok)
        delta.append(drow)
        dmask.append(mrow)
    return delta, dmask


def build_features(dataset_dir, profile, availability="recorded"):
    """All feature grids, sample metadata and label-free statistics. Never reads labels."""
    if availability not in AVAILABILITY_POLICIES:
        raise ValueError(f"availability must be one of {tuple(AVAILABILITY_POLICIES)}")
    dev_names, end_cols, link_names = _feature_spec(profile)
    if availability == "zero_traffic_inband" and not end_cols:
        raise ValueError("zero_traffic_inband needs G2 counters; use profile G1+G2")
    d = Path(dataset_dir)
    graph = build_graph(json.loads((d / "graph_schema.json").read_text(encoding="utf-8")))
    exps = {r["experiment_id"]: r for r in _rows(d / "experiments.csv")}
    intf = defaultdict(dict)
    for r in _rows(d / "interface_window.csv"):
        intf[(r["experiment_id"], r["window_id"])][(r["link_id"], r["node_id"])] = r
    pairs = defaultdict(list)
    for r in _rows(d / "pair_window.csv"):
        pairs[(r["experiment_id"], r["window_id"])].append(r)
    windows = defaultdict(list)
    for exp, win in intf:
        windows[exp].append(win)
    out = {k: [] for k in ("dev", "dev_mask", "dev_delta", "dev_delta_mask", "end", "end_mask", "end_delta",
                           "end_delta_mask", "link", "link_mask", "link_delta", "link_delta_mask")}
    samples = []
    window_log = []
    unreachable_by_position = defaultdict(int)
    windows_by_position = defaultdict(int)
    for exp in sorted(windows):
        if exp not in exps:
            raise ValueError(f"{exp} has telemetry but no experiments.csv row")
        protocol = exps[exp]["protocol_version"]
        if protocol not in REFERENCE_WINDOWS:
            raise ValueError(f"no reference-window count for protocol {protocol!r}")
        ref_n = REFERENCE_WINDOWS[protocol]
        wins = sorted(windows[exp])
        per_window = [_window_features(graph, pairs[(exp, w)], intf[(exp, w)], dev_names, end_cols, link_names,
                                       availability) for w in wins]
        for pos, (w, f) in enumerate(zip(wins, per_window), start=1):
            windows_by_position[pos] += 1
            unreachable_by_position[pos] += len(f[6])
            window_log.append({"experiment_id": exp, "window_id": w, "window_position": pos,
                               "reference": pos <= ref_n,
                               "unreachable_devices": [graph["devices"][i] for i in f[6]]})
        ref = per_window[:ref_n]
        for pos, (w, f) in enumerate(zip(wins, per_window), start=1):
            if pos <= ref_n:
                continue
            for name, i_val, i_mask in (("dev", 0, 1), ("end", 2, 3), ("link", 4, 5)):
                out[name].append(f[i_val])
                out[name + "_mask"].append(f[i_mask])
                delta, dmask = _baseline([r[i_val] for r in ref], [r[i_mask] for r in ref], f[i_val], f[i_mask])
                out[name + "_delta"].append(delta)
                out[name + "_delta_mask"].append(dmask)
            samples.append({"sample_index": len(samples), "experiment_id": exp, "window_id": w,
                            "window_position": pos, "reference_windows": ref_n, "protocol_version": protocol,
                            "repetition": exps[exp]["repetition"], "offered_mbps": exps[exp]["offered_mbps"],
                            "unreachable_devices": ";".join(graph["devices"][i] for i in f[6])})
    return {"graph": graph, "profile": profile, "availability": availability,
            "feature_names": {"device": dev_names, "interface_end": end_cols, "link": link_names},
            "feature_groups": {"device": [FP.NODE_FEATURE_GROUPS[n] for n in dev_names],
                               "interface_end": [FP.EDGE_FEATURE_GROUPS[c] for c in end_cols],
                               "link": ["G2"] * len(link_names)},
            "arrays": out, "samples": samples, "window_log": window_log,
            "stats": {"experiments": len(windows), "samples": len(samples),
                      "unreachable_device_windows_by_position": dict(sorted(unreachable_by_position.items())),
                      "windows_by_position": dict(sorted(windows_by_position.items()))}}


def build_labels(dataset_dir, samples, graph):
    """Per-sample labels, aligned with ``samples``; read from labels_window.csv only."""
    lab = {(r["experiment_id"], r["window_id"]): r for r in _rows(Path(dataset_dir) / "labels_window.csv")}
    index = {c: i for i, c in enumerate(graph["candidates"])}
    out = {"y_fault_active": [], "y_family": [], "y_phase": [], "y_target": [], "y_target_kind": []}
    for s in samples:
        r = lab[(s["experiment_id"], s["window_id"])]
        active = int(r["fault_active"])
        out["y_fault_active"].append(active)
        out["y_family"].append(FAMILIES.index(r["fault_family"]))
        out["y_phase"].append(PHASES.index(r["phase"]))
        target = index[r["fault_target"]] if active else -1
        out["y_target"].append(target)
        out["y_target_kind"].append(-1 if target < 0 else int(target >= graph["n_devices"]))
    return out
