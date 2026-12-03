"""Explicit feature profiles for per-window graph snapshots (Graph AI plan, P3 step 1).

Entry point: ``load_profile_snapshots(dataset_dir, profile, ...)``. The profile is mandatory and
is recorded in every snapshot under ``snap["meta"]``.

Profiles (groups defined in LARGE_PHASE4_DATASET_DESIGN.md §7, corrected by P3 step 1):

* ``G1``        probe observations only, mechanism-neutral.
* ``G1+G2``     G1 plus passive interface traffic counters. The primary profile.
* ``G1+G2+G3``  plus mechanism-revealing operational telemetry. Upper bound / leakage
                reference only, never a headline result.
* ``legacy_v2`` exactly ``graph_loader.load_snapshots()`` with its defaults (delegated, unchanged).

Probe normalisation (G1, G1+G2): a probe whose sender refused to transmit
(``route_unreachable``) and a probe that was sent but got no reply are the same *observed*
outcome for a monitor: no reply, 100 % effective loss, no RTT. Both are mapped to that outcome
before aggregation, so the failure mechanism cannot be read back from values or masks.
A probe that is missing or unparseable (``parse_error``, empty or inconsistent fields) is not an
observed failure: it is left out of every aggregate and only affects the masks.

Excluded from every new profile in this step: ``rx_dropped_delta`` (steady background drops,
not fault-related on LARGE) and all ``flow_window`` features (deferred).
``graph_loader.py`` is deliberately not modified: the dataset builder records its SHA-256.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

from . import graph_loader

PROFILE_SPEC_VERSION = "p3-step1"
PROFILES = ("G1", "G1+G2", "G1+G2+G3", "legacy_v2")
_GROUPS = {"G1": ("G1",), "G1+G2": ("G1", "G2"), "G1+G2+G3": ("G1", "G2", "G3")}

# Node features: name -> group. Order is the output order within a profile.
NODE_FEATURE_GROUPS = {
    "probe_reachable_fraction": "G1",
    "probe_effective_loss_pct": "G1",
    "probe_mean_rtt_ms": "G1",
    "total_rx_mbps": "G2",
    "total_tx_mbps": "G2",
    "probe_route_unreachable_fraction": "G3",
}
# Per-interface-end edge features (interface_window columns): column -> group.
EDGE_FEATURE_GROUPS = {
    "rx_mbps": "G2", "tx_mbps": "G2", "rx_pps": "G2", "tx_pps": "G2",
    "rx_errors_delta": "G2", "tx_errors_delta": "G2",
    "tx_dropped_delta": "G3",
    "qdisc_drops_delta": "G3", "qdisc_backlog_pkts": "G3", "qdisc_overlimits_delta": "G3",
    "admin_up": "G3", "carrier": "G3", "oper_up": "G3",
}

NO_REPLY_LOSS_PCT = 100.0


def profile_features(profile):
    """(node feature names, edge column names) of a non-legacy profile, in output order."""
    if profile not in _GROUPS:
        raise ValueError(f"unknown feature profile {profile!r}; choose one of {PROFILES}")
    groups = _GROUPS[profile]
    return ([n for n, g in NODE_FEATURE_GROUPS.items() if g in groups],
            [c for c, g in EDGE_FEATURE_GROUPS.items() if g in groups])


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def normalize_probe(row):
    """Observed outcome of one pair_window row, independent of the failure mechanism.

    Returns ``None`` when the probe is missing or unparseable, else a dict with
    ``reachable`` (0/1), ``effective_loss_pct`` (float) and ``rtt_ms`` (float or None).
    """
    status = row.get("probe_status", "")
    if status == "route_unreachable":
        return {"reachable": 0, "effective_loss_pct": NO_REPLY_LOSS_PCT, "rtt_ms": None}
    if status != "icmp_stats":
        return None
    sent, loss = _num(row.get("packets_sent")), _num(row.get("loss_pct"))
    if not sent or loss is None or row.get("reachable") not in ("0", "1"):
        return None
    reachable = int(row["reachable"])
    rtt = _num(row.get("rtt_avg_ms")) if reachable else None
    return {"reachable": reachable, "effective_loss_pct": loss, "rtt_ms": rtt}


def _rows(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def _meta(profile, node_names, edge_cols):
    return {"feature_profile": profile, "profile_spec_version": PROFILE_SPEC_VERSION,
            "node_feature_groups": [NODE_FEATURE_GROUPS[n] for n in node_names],
            "edge_feature_groups": [EDGE_FEATURE_GROUPS[c] for _ in ("src_end", "dst_end") for c in edge_cols]}


def load_profile_snapshots(dataset_dir, profile, *, with_labels=False, experiments=None):
    """Yield one snapshot per (experiment_id, window_id) under an explicit feature profile.

    Same layout as ``graph_loader.load_snapshots()`` (``x_node``/``node_mask``,
    ``x_edge``/``edge_mask``, feature-name lists, ``edge_index``, ``link_ids``, optional ``label``)
    plus ``meta`` recording the profile. Labels are read only when ``with_labels`` is true.
    An unknown profile raises ``ValueError`` immediately (before any file is read).
    """
    if profile == "legacy_v2":
        return _legacy(dataset_dir, with_labels, experiments)
    node_names, edge_cols = profile_features(profile)   # raises on an unknown profile
    return _profile(dataset_dir, profile, node_names, edge_cols, with_labels, experiments)


def _legacy(dataset_dir, with_labels, experiments):
    for snap in graph_loader.load_snapshots(dataset_dir, with_labels=with_labels, experiments=experiments):
        snap["meta"] = {"feature_profile": "legacy_v2", "profile_spec_version": PROFILE_SPEC_VERSION,
                        "node_feature_groups": None, "edge_feature_groups": None}
        yield snap


def _profile(dataset_dir, profile, node_names, edge_cols, with_labels, experiments):
    d = Path(dataset_dir)
    schema = json.loads((d / "graph_schema.json").read_text(encoding="utf-8"))
    node_ids = [n["node_id"] for n in schema["nodes"]]
    edges = schema["edges"]
    intf = defaultdict(dict)
    for r in _rows(d / "interface_window.csv"):
        if experiments and r["experiment_id"] not in experiments:
            continue
        intf[(r["experiment_id"], r["window_id"])][(r["link_id"], r["node_id"])] = r
    pairs = defaultdict(list)
    for r in _rows(d / "pair_window.csv"):
        if experiments and r["experiment_id"] not in experiments:
            continue
        pairs[(r["experiment_id"], r["window_id"])].append(r)
    labels = {}
    if with_labels:
        labels = {(r["experiment_id"], r["window_id"]): r for r in _rows(d / "labels_window.csv")}
    edge_names = [f"{end}.{c}" for end in ("src_end", "dst_end") for c in edge_cols]
    for key in sorted(intf):        # same window set as the legacy loader
        x_edge, m_edge = [], []
        for e in edges:
            vec, mask = [], []
            for end in (e["source"], e["target"]):
                row = intf[key].get((e["link_id"], end), {})
                for c in edge_cols:
                    v = _num(row.get(c))
                    vec.append(v if v is not None else 0.0)
                    mask.append(int(v is not None))
            x_edge.append(vec)
            m_edge.append(mask)
        x_node, m_node = [], []
        for n in node_ids:
            involved = [p for p in pairs[key] if n in (p["source_node_id"], p["target_node_id"])]
            observed = [o for o in map(normalize_probe, involved) if o is not None]
            rtts = [o["rtt_ms"] for o in observed if o["rtt_ms"] is not None]
            own = [r for (_link, node), r in intf[key].items() if node == n]
            rx = [v for v in (_num(r.get("rx_mbps")) for r in own) if v is not None]
            tx = [v for v in (_num(r.get("tx_mbps")) for r in own) if v is not None]
            values = {
                "probe_reachable_fraction": (sum(o["reachable"] for o in observed) / len(observed), bool(observed))
                if observed else (0.0, False),
                "probe_effective_loss_pct": (sum(o["effective_loss_pct"] for o in observed) / len(observed), True)
                if observed else (0.0, False),
                "probe_mean_rtt_ms": (sum(rtts) / len(rtts), True) if rtts else (0.0, False),
                "total_rx_mbps": (sum(rx), True) if rx else (0.0, False),
                "total_tx_mbps": (sum(tx), True) if tx else (0.0, False),
                # G3: the mechanism itself, over every involved probe row (raw, not normalised)
                "probe_route_unreachable_fraction":
                    (sum(p.get("route_unreachable") == "1" for p in involved) / len(involved), True)
                    if involved else (0.0, False),
            }
            x_node.append([values[f][0] for f in node_names])
            m_node.append([int(values[f][1]) for f in node_names])
        snap = {"experiment_id": key[0], "window_id": key[1], "node_ids": node_ids,
                "edge_index": [[e["source_index"] for e in edges], [e["target_index"] for e in edges]],
                "link_ids": [e["link_id"] for e in edges],
                "x_node": x_node, "node_mask": m_node, "node_feature_names": node_names,
                "x_edge": x_edge, "edge_mask": m_edge, "edge_feature_names": edge_names,
                "meta": _meta(profile, node_names, edge_cols)}
        if with_labels:
            snap["label"] = labels.get(key)
        yield snap


# ---------------------------------------------------------------------------------------------
# v3 feature dictionary: the v2 rows plus an explicit feature_group column and the corrections
# of P3 step 1. Written beside each v2 dictionary by scripts/build_feature_dictionary_v3.py.

V3_FIELDS = ["table", "column", "unit", "leakage_class", "model_input", "feature_group", "description"]

# (table, column) -> (leakage_class, model_input, feature_group, description) overrides.
_V3_OVERRIDES = {
    ("pair_window", "packets_sent"): (
        "mechanism_revealing", "restricted", "G3",
        "ICMP echo requests transmitted. 0 exactly when route_unreachable, so it reveals the "
        "failure mechanism (v3: was observation/yes in v2)"),
    ("pair_window", "packets_received"): (
        "observation", "derived", "G1", "ICMP echo replies received; used only through reachable"),
    ("pair_window", "loss_pct"): (
        "observation", "derived", "G1",
        "Raw ICMP loss; EMPTY when no packet was sent. Not a direct model input: it feeds the derived "
        "probe_effective_loss_pct, where a route_unreachable probe counts as 100 % (observed no reply)"),
    ("pair_window", "rtt_avg_ms"): (
        "observation", "derived", "G1", "Mean RTT of received replies; empty if none. Feeds probe_mean_rtt_ms"),
    ("pair_window", "rtt_mdev_ms"): (
        "observation", "no", "G1", "RTT mean deviation (v2 only); not used by the P3 step 1 profiles"),
    ("pair_window", "reachable"): (
        "observation", "derived", "G1", "At least one reply received. Feeds probe_reachable_fraction"),
    ("pair_window", "route_unreachable"): (
        "mechanism_revealing", "restricted", "G3",
        "Source kernel refused to send (local route/interface down): exposes the injected interface "
        "state (v3: was observation/yes in v2)"),
    ("pair_window", "probe_status"): (
        "mechanism_revealing", "restricted", "G3",
        "icmp_stats | route_unreachable | parse_error; same signal as route_unreachable (v3: was observation/yes)"),
    ("interface_window", "duration_s"): (
        "timing_artefact", "no", "none", "Counter-delta interval for this interface; a timing artefact, not a feature"),
    ("interface_window", "rx_dropped_delta"): (
        "observation", "no", "excluded",
        "Kernel rx drop counter delta. Excluded from the P3 step 1 profiles: steady background drops on "
        "LARGE host interfaces, the same in healthy and failed windows"),
    ("interface_window", "tx_dropped_delta"): (
        "mechanism_revealing", "restricted", "G3",
        "Kernel tx drop counter delta. Non-zero on LARGE only in failed windows on interfaces whose link "
        "is down (NODE_FAILURE/LINK_FAILURE targets): reveals the fault location (v3: was observation/yes)"),
    ("interface_window", "qdisc_drops_delta"): (
        "mechanism_revealing", "restricted", "G3",
        "Queue (netem leaf) drops in window; includes netem's injected loss for LINK_LOSS (v3: was observation/yes)"),
    ("interface_window", "qdisc_backlog_pkts"): (
        "mechanism_revealing", "restricted", "G3",
        "Queue backlog at window end on the shaped interface (v3: was observation/yes)"),
    ("interface_window", "qdisc_overlimits_delta"): (
        "mechanism_revealing", "restricted", "G3",
        "HTB overlimit events on the shaped interface (v3: was observation/yes)"),
}
_V3_TABLE_DEFAULT_GROUP = {"flow_window": "excluded"}

DERIVED_NODE_ROWS = [
    ("probe_reachable_fraction", "0..1", "observation", "yes",
     "Share of the node's observed probes (as source or target) with a reply; route_unreachable counts "
     "as no reply; missing/unparseable probes are left out"),
    ("probe_effective_loss_pct", "%", "observation", "yes",
     "Mean effective loss over the node's observed probes: loss_pct, or 100 % for route_unreachable"),
    ("probe_mean_rtt_ms", "ms", "observation", "yes", "Mean rtt_avg_ms over the node's probes with a reply"),
    ("total_rx_mbps", "Mb/s", "observation", "yes", "Sum of rx_mbps over the node's interfaces"),
    ("total_tx_mbps", "Mb/s", "observation", "yes", "Sum of tx_mbps over the node's interfaces"),
    ("probe_route_unreachable_fraction", "0..1", "mechanism_revealing", "restricted",
     "Share of the node's probe rows with route_unreachable = 1 (legacy_v2 node feature)"),
]


def v3_dictionary_rows(v2_rows):
    """v3 dictionary rows from the v2 dictionary rows (pure function, deterministic)."""
    out = []
    for r in v2_rows:
        key = (r["table"], r["column"])
        if key in _V3_OVERRIDES:
            leak, use, group, desc = _V3_OVERRIDES[key]
        else:
            leak, use, desc = r["leakage_class"], r["model_input"], r["description"]
            if r["table"] in _V3_TABLE_DEFAULT_GROUP and use in ("yes", "caution"):
                group = _V3_TABLE_DEFAULT_GROUP[r["table"]]
                use = "no"
                desc = f"{desc}. Excluded from the P3 step 1 profiles (flow features deferred)"
            elif r["table"] == "interface_window" and r["column"] in EDGE_FEATURE_GROUPS:
                group = EDGE_FEATURE_GROUPS[r["column"]]
            else:
                group = "none"
        out.append({"table": r["table"], "column": r["column"], "unit": r["unit"], "leakage_class": leak,
                    "model_input": use, "feature_group": group, "description": desc})
    for name, unit, leak, use, desc in DERIVED_NODE_ROWS:
        out.append({"table": "derived_node", "column": name, "unit": unit, "leakage_class": leak,
                    "model_input": use, "feature_group": NODE_FEATURE_GROUPS[name], "description": desc})
    return out


def write_v3_dictionary(dataset_dir):
    """Write feature_dictionary_v3.csv beside feature_dictionary.csv (v2 is only read)."""
    d = Path(dataset_dir)
    rows = v3_dictionary_rows(_rows(d / "feature_dictionary.csv"))
    out = d / "feature_dictionary_v3.csv"
    with out.open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=V3_FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    return out
