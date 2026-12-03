"""P7 offline inference: recorded telemetry of one experiment -> G1+G2 features -> candidate scores.

Label-free by construction. The only files read from a raw experiment folder are RAW_INPUTS (ICMP probe
results and per-window port-counter deltas) plus the topology file. incident.json (scenario, phases,
injector evidence), tc_samples.csv (cfg_* columns are impairment configuration), audits, labels_window.csv
and every saved prediction are never opened here.

The raw rows are converted with the same arithmetic as ``dataset.convert_v2`` (only the columns the G1+G2
profile reads), staged as a one-experiment dataset folder, and turned into features by the existing
``graph_export.build_features`` (reference_prefix_mean baseline: the first R windows are the warm-up
reference, R fixed per protocol). Arrays are cast exactly as ``scripts/export_graph_tensors.py`` stores them
(float32 values, uint8 masks), so the features equal the recorded export bit for bit.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np

from . import dataset as DS
from . import graph_export as GX

RAW_INPUTS = ("icmp_probes.csv", "port_window_deltas.csv")
PROFILE, AVAILABILITY = "G1+G2", "recorded"
BLOCKS = ("dev", "end", "link")
# pair_window columns read by feature_profiles.normalize_probe (plus identifiers)
PAIR_COLUMNS = ["experiment_id", "window_id", "source_node_id", "target_node_id", "packets_sent", "packets_received",
                "loss_pct", "rtt_avg_ms", "rtt_mdev_ms", "reachable", "route_unreachable", "probe_status"]
# interface_window columns of the G2 counters (plus identifiers); port up/down state columns are never read
INTF_COLUMNS = ["experiment_id", "window_id", "link_id", "node_id", "peer_node_id", "duration_s", "rx_mbps", "tx_mbps",
                "rx_pps", "tx_pps", "rx_errors_delta", "tx_errors_delta"]


def _read(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def _write(path, fields, rows):
    with Path(path).open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=fields, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def pair_rows(raw_dir):
    """pair_window rows from icmp_probes.csv (as dataset.convert_v2)."""
    return [{k: r.get(k, "") for k in DS.PAIR_FIELDS if k in r} | {"route_unreachable": int(r["probe_status"] == "route_unreachable")}
            for r in _read(Path(raw_dir) / "icmp_probes.csv")]


def interface_rows(raw_dir):
    """interface_window rows (G2 counter columns only) from port_window_deltas.csv (as dataset.convert_v2)."""
    out = []
    for r in _read(Path(raw_dir) / "port_window_deltas.csv"):
        dur = DS._f(r["duration_s"]) or 0
        out.append({"experiment_id": r["experiment_id"], "window_id": r["window_id"], "link_id": r["link_id"],
                    "node_id": r["node_id"], "peer_node_id": r["peer_node_id"], "duration_s": r["duration_s"],
                    "rx_mbps": r["rx_mbps"], "tx_mbps": r["tx_mbps"],
                    "rx_pps": round(int(r["rx_packets_delta"]) / dur, 3) if r["rx_packets_delta"] != "" and dur else "",
                    "tx_pps": round(int(r["tx_packets_delta"]) / dur, 3) if r["tx_packets_delta"] != "" and dur else "",
                    "rx_errors_delta": r["rx_errors_delta"], "tx_errors_delta": r["tx_errors_delta"]})
    return out


def stage(raw_dir, topology_path, protocol, out_dir):
    """Write the one-experiment dataset folder that graph_export.build_features reads. Returns the experiment id."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    pairs, intf = pair_rows(raw_dir), interface_rows(raw_dir)
    exps = {r["experiment_id"] for r in pairs} | {r["experiment_id"] for r in intf}
    if len(exps) != 1:
        raise ValueError(f"expected one experiment in {raw_dir}, found {sorted(exps)}")
    exp = exps.pop()
    if protocol not in GX.REFERENCE_WINDOWS:
        raise ValueError(f"no reference-window count for protocol {protocol!r}")
    spec = json.loads(Path(topology_path).read_text(encoding="utf-8-sig"))
    (out / "graph_schema.json").write_text(json.dumps(DS.graph_schema(spec), indent=2) + "\n", encoding="utf-8", newline="\n")
    _write(out / "pair_window.csv", PAIR_COLUMNS, pairs)
    _write(out / "interface_window.csv", INTF_COLUMNS, intf)
    # experiments.csv: protocol only (it fixes the reference-window count); no scenario, fault or condition fields
    _write(out / "experiments.csv", ["experiment_id", "protocol_version", "repetition", "offered_mbps"],
           [{"experiment_id": exp, "protocol_version": protocol, "repetition": "", "offered_mbps": ""}])
    return exp


class Computed:
    """Features of one staged experiment, in the shape the P4 baseline code expects (labels absent)."""

    def __init__(self, stage_dir):
        res = GX.build_features(stage_dir, PROFILE, AVAILABILITY)
        g, a = res["graph"], res["arrays"]
        self.graph, self.samples, self.window_log = g, res["samples"], res["window_log"]
        self.S, self.n_dev, self.n_links = len(res["samples"]), g["n_devices"], g["n_links"]
        self.candidates = g["candidates"]
        self.names = {"dev": res["feature_names"]["device"], "end": res["feature_names"]["interface_end"],
                      "link": res["feature_names"]["link"]}
        cols = {k: len(self.names[k]) for k in BLOCKS}
        rows = {"dev": g["n_devices"], "end": len(g["interfaces"]), "link": g["n_links"]}

        def grid(values, k, dtype):                      # exactly as export_graph_tensors.grid
            return np.array(values, dtype=dtype).reshape(len(values), rows[k], cols[k])
        self.X = {k: grid(a[k], k, np.float32).astype(np.float64) for k in BLOCKS}
        self.M = {k: grid(a[k + "_mask"], k, np.uint8).astype(bool) for k in BLOCKS}
        self.D = {k: grid(a[k + "_delta"], k, np.float32).astype(np.float64) for k in BLOCKS}
        self.MD = {k: grid(a[k + "_delta_mask"], k, np.uint8).astype(bool) for k in BLOCKS}
        self.V = {k: np.where(self.MD[k], self.D[k], 0.0) for k in BLOCKS}
        self.node_kind = np.array(g["node_kind"], dtype=int)
        self.interfaces = [{"device": dev, "link_id": lk, "end": end} for _d, _e, end, lk, dev in g["interfaces"]]
        self.iface_dev = [self.candidates.index(i["device"]) for i in self.interfaces]
        self.iface_link = [self.candidates.index(i["link_id"]) for i in self.interfaces]

    def window(self, window_id):
        idx = [i for i, s in enumerate(self.samples) if s["window_id"] == window_id]
        if not idx:
            raise ValueError(f"{window_id} is not a scored window (reference windows are not samples)")
        return idx[0]
