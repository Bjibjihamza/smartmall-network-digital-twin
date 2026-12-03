"""Boolean network tomography baseline (B2 tomography, contract p4-baselines-v1). Pure Python.

Inputs (and only these):
* ``pair_window.csv``: per-pair probe rows, normalized by ``feature_profiles.normalize_probe``, so a
  route-unreachable probe is the same observed outcome as a probe without reply. Missing or
  unparseable probes are left out.
* ``graph_schema.json``: the SMALL topology. It must be a tree; every link forwards, and each
  host pair has one path. The path of a pair holds both end hosts, every switch and every link on it.
* ``experiments.csv``: only ``protocol_version``, for the reference-window count of
  ``graph_export.REFERENCE_WINDOWS`` (the same reference prefix as the tensor exports).

Pair status in a sample window, against the mean of the same pair over the experiment's
reference windows:
    bad   reply lost (reachable 0 while the reference mean is > 0), effective loss above the
          reference mean, or RTT at least ``RTT_SHIFT_MS`` above the reference mean RTT
    good  observed and not bad
A pair with no observation in the window or in the reference is unknown and ignored.

Candidate score = (bad pairs whose path holds the candidate) - (good pairs whose path holds it).
A candidate on every bad path and on no good path gets the maximum; candidates with the same path
pattern tie, which is the structural ambiguity of tomography. Detection = any bad pair.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict, deque
from pathlib import Path

from . import feature_profiles as FP
from . import graph_export as GX

RTT_SHIFT_MS = 2.0


def _rows(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def tree_paths(schema):
    """{(host a, host b): set of candidate indices on the unique path}; candidates = devices then links."""
    devices = [n["node_id"] for n in schema["nodes"]]
    links = [e["link_id"] for e in schema["edges"]]
    if len(links) != len(devices) - 1:
        raise ValueError("tomography baseline needs a tree topology")
    adj = defaultdict(list)
    for e_idx, e in enumerate(schema["edges"]):
        adj[e["source"]].append((e["target"], e_idx))
        adj[e["target"]].append((e["source"], e_idx))
    hosts = [n["node_id"] for n in schema["nodes"] if n["type"] == "host"]
    paths = {}
    for a in hosts:
        prev = {a: None}
        q = deque([a])
        while q:
            u = q.popleft()
            for v, e_idx in adj[u]:
                if v not in prev:
                    prev[v] = (u, e_idx)
                    q.append(v)
        if len(prev) != len(devices):
            raise ValueError("topology is not connected")
        for b in hosts:
            if b == a:
                continue
            nodes, edges, x = {b}, set(), b
            while prev[x] is not None:
                x, e_idx = prev[x]
                nodes.add(x)
                edges.add(e_idx)
            paths[(a, b)] = {devices.index(n) for n in nodes} | {len(devices) + e for e in edges}
    return paths, devices + links


def _mean(v):
    return sum(v) / len(v) if v else None


def pair_status(dataset_dir):
    """{(experiment_id, window_id): {(src, dst): "bad" | "good"}} for every window after the reference."""
    d = Path(dataset_dir)
    protocol = {r["experiment_id"]: r["protocol_version"] for r in _rows(d / "experiments.csv")}
    obs = defaultdict(lambda: defaultdict(dict))         # exp -> window -> pair -> outcome or None
    for r in _rows(d / "pair_window.csv"):
        obs[r["experiment_id"]][r["window_id"]][(r["source_node_id"], r["target_node_id"])] = FP.normalize_probe(r)
    out = {}
    for exp in sorted(obs):
        ref_n = GX.REFERENCE_WINDOWS[protocol[exp]]
        wins = sorted(obs[exp])
        ref = [obs[exp][w] for w in wins[:ref_n]]
        for w in wins[ref_n:]:
            status = {}
            for pair, o in sorted(obs[exp][w].items()):
                ref_o = [r[pair] for r in ref if r.get(pair) is not None]
                if o is None or not ref_o:
                    continue
                ref_reach = _mean([x["reachable"] for x in ref_o])
                ref_loss = _mean([x["effective_loss_pct"] for x in ref_o])
                ref_rtt = _mean([x["rtt_ms"] for x in ref_o if x["rtt_ms"] is not None])
                bad = (o["reachable"] == 0 and ref_reach > 0) or o["effective_loss_pct"] > ref_loss or \
                    (o["rtt_ms"] is not None and ref_rtt is not None and o["rtt_ms"] - ref_rtt >= RTT_SHIFT_MS)
                status[pair] = "bad" if bad else "good"
            out[(exp, w)] = status
    return out


def scores(status, paths, n_candidates):
    """(detection score 0/1, per-candidate scores) of one window's pair statuses."""
    s = [0] * n_candidates
    for pair, st in status.items():
        for c in paths[pair]:
            s[c] += 1 if st == "bad" else -1
    return int(any(st == "bad" for st in status.values())), s


def run(dataset_dir):
    """{(experiment_id, window_id): (detection, candidate scores)} and the candidate order."""
    d = Path(dataset_dir)
    paths, candidates = tree_paths(json.loads((d / "graph_schema.json").read_text(encoding="utf-8")))
    return {k: scores(st, paths, len(candidates)) for k, st in pair_status(d).items()}, candidates
