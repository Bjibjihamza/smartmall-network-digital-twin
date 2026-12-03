#!/usr/bin/env python3
"""Build the P6 v1 incident-replay data bundle (contract p6-replay-v1). numpy only: no model runs here.

    python scripts/build_p6_replay_bundle.py

Inputs (all hash-checked):
- topologies/large.json: the physical network for the diagram;
- the P5 outputs (scores.csv, realism.csv, measured.csv, injected_fault.csv) and their run manifest, pinned in
  configs/p6_replay_v1.json, plus the P5 case contract;
- the frozen p4-transfer-v5 per_sample_scores.csv (listed in the transfer run manifest), for the full recorded
  ranking of every candidate; P5 saved only the top 3 and the watched candidates;
- the LARGE recorded export (inputs only, no labels), for the telemetry of every element of the five windows;
  the hypothetical inputs of each perturbation are rebuilt with the P5 operations (src/smartmall/explain.py).

Checks before writing: every candidate resolves to a topology node or link with the same endpoints; the recorded
top 3, ranks (pessimistic ties), per-seed ranks and scores match P5 and the v5 rank column; the measured values
match P5 measured.csv; each rebuilt perturbation changes as many elements as P5 recorded; neutral texts contain
no ground-truth words or target IDs.

Output in viewer/p6_replay/data/: bundle.json, bundle.js (same data for file:// use), bundle_manifest.json.
"""
import csv
import hashlib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall import benchmark as BM  # noqa: E402
from smartmall import explain as E  # noqa: E402

CONTRACT_PATH = ROOT / "configs" / "p6_replay_v1.json"
METHODS = ("GCN", "MLP_local", "B3_GB")
UNITS = {"probe_reachable_fraction": "fraction", "probe_effective_loss_pct": "%", "probe_mean_rtt_ms": "ms",
         "total_rx_mbps": "Mb/s", "total_tx_mbps": "Mb/s", "rx_mbps": "Mb/s", "tx_mbps": "Mb/s", "rx_pps": "pkt/s",
         "tx_pps": "pkt/s", "rx_errors_delta": "errors", "tx_errors_delta": "errors", "end_pps_min": "pkt/s",
         "end_pps_max": "pkt/s", "end_mbps_min": "Mb/s", "end_mbps_max": "Mb/s"}
ZONE_ORDER = ("administration", "retail", "payment", "security", "iot", "wifi", "services")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_csv(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def r9(x):
    return None if x is None else round(float(x), 9)


class Export:
    """The recorded LARGE export: inputs only (labels are never loaded)."""

    def __init__(self, d):
        self.dir = d
        self.manifest = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
        for rel, info in self.manifest["files"].items():
            if rel.startswith("labels/"):
                continue
            if sha256(d / rel) != info["sha256"]:
                raise SystemExit(f"{d / rel} does not match its export manifest")
        g = self.manifest["graph"]
        self.candidates, self.n_dev, self.n_links = g["candidates"], g["n_devices"], g["n_links"]
        self.interfaces = g["interfaces"]
        self.iface_dev = [self.candidates.index(i["device"]) for i in self.interfaces]
        self.iface_link = [self.candidates.index(i["link_id"]) for i in self.interfaces]
        self.node_kind = np.load(d / "graph" / "node_kind.npy").astype(int)
        f = {p.stem: np.load(p) for p in (d / "features").glob("*.npy")}
        self.X = {k: f[f"X_{k}"].astype(np.float64) for k in E.BLOCKS}
        self.D = {k: f[f"D_{k}"].astype(np.float64) for k in E.BLOCKS}
        self.MD = {k: f[f"MD_{k}"].astype(bool) for k in E.BLOCKS}
        self.names = {"dev": self.manifest["features"]["device"], "end": self.manifest["features"]["interface_end"],
                      "link": self.manifest["features"]["link"]}
        self.samples = read_csv(d / "samples.csv")


# ------------------------------------------------------------------------------------------ topology
def topology(topo, ex):
    nodes = {n["id"]: n for n in topo["nodes"]}
    links = {l["id"]: l for l in topo["links"]}
    if set(ex.candidates[:ex.n_dev]) != set(nodes) or set(ex.candidates[ex.n_dev:]) != set(links):
        raise SystemExit("export candidates do not resolve to the topology nodes and links")
    for lk, l in links.items():
        ends = {i["device"] for i in ex.interfaces if i["link_id"] == lk}
        if ends != {l["source"], l["target"]}:
            raise SystemExit(f"{lk}: export interface ends {ends} differ from the topology endpoints")
    # deterministic layered layout: core triangle (DSW-2 at the apex), access switches grouped by the two core
    # switches they connect to (DSW-1+2 left, DSW-1+3 middle, DSW-2+3 right), hosts under their switch
    pos = {"DSW-1": (420, 140), "DSW-2": (900, 50), "DSW-3": (1380, 140)}
    core = ("DSW-1", "DSW-2", "DSW-3")
    def homing(n):
        up = sorted(l["source"] if l["target"] == n["id"] else l["target"] for l in topo["links"]
                    if n["id"] in (l["source"], l["target"]) and ({l["source"], l["target"]} - {n["id"]}) <= set(core))
        return ({("DSW-1", "DSW-2"): 0, ("DSW-1", "DSW-3"): 1, ("DSW-2", "DSW-3"): 2}[tuple(up)], ZONE_ORDER.index(n["zone"]))
    access = sorted([n for n in topo["nodes"] if n.get("layer") == "access"], key=homing)
    xs = np.linspace(150, 1650, len(access))
    for x, n in zip(xs, access):
        pos[n["id"]] = (float(x), 410.0)
        hosts = [l["target"] if l["source"] == n["id"] else l["source"] for l in topo["links"]
                 if n["id"] in (l["source"], l["target"]) and nodes[l["target"] if l["source"] == n["id"] else l["source"]]["type"] == "host"]
        for k, h in enumerate(hosts):
            pos[h] = (float(x + (k - (len(hosts) - 1) / 2) * 64), 570.0 + k * 42)
    if set(pos) != set(nodes):
        raise SystemExit("layout does not place every node")
    return {"width": 1800, "height": 700,
            "nodes": [{"id": n["id"], "type": n["type"], "layer": n.get("layer", "host"), "zone": n.get("zone", "core"),
                       "x": round(pos[n["id"]][0], 1), "y": round(pos[n["id"]][1], 1)} for n in topo["nodes"]],
            "links": [{"id": l["id"], "source": l["source"], "target": l["target"], "bandwidth_mbps": l["bandwidth_mbps"]}
                      for l in topo["links"]]}


# ------------------------------------------------------------------------------------------ telemetry
def element_telemetry(w, ex, c):
    """{candidate: {"parts": [{part, end_device, features: [{feature, unit, observed, value, delta}]}]}} for one window."""
    out = {}
    for j, cid in enumerate(ex.candidates):
        parts = []
        if j < ex.n_dev:
            parts.append(("device", "", "dev", j))
        else:
            parts.append(("link", "", "link", j - ex.n_dev))
            parts += [("interface_end", ex.interfaces[e]["device"], "end", e) for e in E.link_ends(ex, cid, [i["end"] for i in ex.interfaces])]
        out[cid] = [{"part": p, "end_device": dv, "features": [
            {"feature": f, "unit": UNITS[f], "observed": bool(w.MD[blk][0, row, k]),
             "value": r9(w.X[blk][0, row, k]) if w.MD[blk][0, row, k] else None,
             "delta": r9(w.D[blk][0, row, k]) if w.MD[blk][0, row, k] else None}
            for k, f in enumerate(ex.names[blk])]} for p, dv, blk, row in parts]
    return out


def states(parts, th):
    """Measured change states of one element (config change_states); empty when nothing notable was measured."""
    f = {x["feature"]: x for x in parts[0]["features"]}
    out = []
    if parts[0]["part"] == "link":
        rates = [f[k] for k in ("end_pps_min", "end_pps_max", "end_mbps_min", "end_mbps_max")]
        if all(x["observed"] and x["value"] == 0 for x in rates) and any(x["delta"] < 0 for x in rates):
            out.append("silent_link")
        mb = [f[k]["delta"] for k in ("end_mbps_min", "end_mbps_max") if f[k]["observed"]]
        if mb and min(mb) <= -th["link_mbps"]:
            out.append("link_mbps_drop")
        if mb and max(mb) >= th["link_mbps"]:
            out.append("link_mbps_rise")
    else:
        r = f["probe_reachable_fraction"]
        if r["observed"] and r["delta"] < 0:
            out.append("probe_loss")
        if any(f[k]["observed"] and abs(f[k]["delta"]) >= th["device_mbps"] for k in ("total_rx_mbps", "total_tx_mbps")):
            out.append("device_mbps_change")
    return out


def diff_parts(rec, hyp):
    """Feature cells whose observed flag, value or delta differ (recorded vs hypothetical)."""
    out = []
    for pr, ph in zip(rec, hyp):
        for a, b in zip(pr["features"], ph["features"]):
            if (a["observed"], a["value"], a["delta"]) != (b["observed"], b["value"], b["delta"]):
                out.append({"part": pr["part"], "end_device": pr["end_device"], "feature": a["feature"]})
    return out


# ------------------------------------------------------------------------------------------ rankings
def recorded_rankings(saved, i, cand):
    """Full recorded ranking per method from the v5 saved scores of sample i (seed-mean score, pessimistic ties)."""
    out = {}
    for m in METHODS:
        rows = sorted([r for r in saved[i] if r["method"] == m], key=lambda r: r["seed"])
        S = np.array([[float(r[f"s_{c}"]) for c in cand] for r in rows])
        score = S if m == "B3_GB" else E.softmax(S)
        mean = score.mean(0)
        rank = [BM.pessimistic_rank(mean, j) for j in range(len(cand))]
        rounded = [BM._r(v) for v in mean]
        tie = [sum(1 for v in rounded if v == rounded[j]) for j in range(len(cand))]
        order = [int(j) for j in np.argsort(-mean, kind="stable")]
        per_seed = None
        if m != "B3_GB":
            per_seed = [[BM.pessimistic_rank(s, j) for j in range(len(cand))] for s in S]
            for r, s in zip(rows, S):                                   # v5 rank column of the labelled target
                t = cand.index(r["target"])
                if BM.pessimistic_rank(s, t) != int(r["rank"]):
                    raise SystemExit(f"sample {i} {m} seed {r['seed']}: rank differs from the saved v5 rank")
        else:
            t = cand.index(rows[0]["target"])
            if BM.pessimistic_rank(S[0], t) != int(rows[0]["rank"]):
                raise SystemExit(f"sample {i} B3_GB: rank differs from the saved v5 rank")
        out[m] = {"seeds": len(rows), "score_kind": "seed-mean softmax over 78 candidates" if m != "B3_GB"
                  else "per-candidate GB probability (single fit; scores do not sum to 1)",
                  "order": [cand[j] for j in order], "score": {c: r9(mean[j]) for j, c in enumerate(cand)},
                  "rank": {c: rank[j] for j, c in enumerate(cand)}, "tie_size": {c: tie[j] for j, c in enumerate(cand)},
                  "per_seed_rank": None if per_seed is None else {c: [p[j] for p in per_seed] for j, c in enumerate(cand)}}
    return out


def parse_top3(s):
    return [{"id": x.rsplit(":", 1)[0], "score_3dp": float(x.rsplit(":", 1)[1])} for x in s.split("|")]


def check_recorded_against_p5(rec, p5row, watch, cid):
    m = p5row["method"]
    r = rec[m]
    if [x["id"] for x in parse_top3(p5row["top3"])] != r["order"][:3]:
        raise SystemExit(f"{cid} {m}: recorded top 3 differs from P5")
    for w in watch:
        if r["rank"][w] != int(p5row[f"{w}_rank_mean_prob"]):
            raise SystemExit(f"{cid} {m} {w}: recorded rank {r['rank'][w]} differs from P5 {p5row[f'{w}_rank_mean_prob']}")
        if abs(r["score"][w] - float(p5row[f"{w}_prob"])) > 1e-5 + 1e-5 * abs(float(p5row[f"{w}_prob"])):
            raise SystemExit(f"{cid} {m} {w}: recorded score differs from P5")
        if m != "B3_GB" and "|".join(map(str, r["per_seed_rank"][w])) != p5row[f"{w}_rank_per_seed"]:
            raise SystemExit(f"{cid} {m} {w}: per-seed ranks differ from P5")


def perturbed_ranking(p5row, watch, rec):
    """What P5 saved for a perturbed run: top 3 (3 decimals) and the watched candidates. Nothing else is invented."""
    m = p5row["method"]
    top3 = parse_top3(p5row["top3"])
    watched = {}
    for w in watch:
        watched[w] = {"rank": int(p5row[f"{w}_rank_mean_prob"]), "score": r9(float(p5row[f"{w}_prob"])),
                      "per_seed_rank": None if m == "B3_GB" else [int(x) for x in p5row[f"{w}_rank_per_seed"].split("|")],
                      "recorded_rank": rec[m]["rank"][w], "recorded_score": rec[m]["score"][w]}
    for t in top3:                                                  # watched entries carry the exact score
        if t["id"] in watched:
            t["score"] = watched[t["id"]]["score"]
            t["rank"] = watched[t["id"]]["rank"]
        else:
            t["score"] = None
            t["rank"] = None
    third = top3[2]["score_3dp"]
    possible_tie = top3[1]["score_3dp"] == third or any(
        round(v["score"], 3) == third and w not in [t["id"] for t in top3] for w, v in watched.items())
    return {"seeds": int(p5row["seeds"]), "top3": top3, "watched": watched,
            "cutoff_tie": "possible (extent not saved)" if possible_tie else "not detected among saved values",
            "saved_scope": "top 3 (scores to 3 decimals) and the watched candidates only"}


# ------------------------------------------------------------------------------------------ main
def main():
    c = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    src = c["sources"]
    p5_man_path = ROOT / src["p5_run_manifest"]
    if sha256(p5_man_path) != src["p5_run_manifest_sha256"]:
        raise SystemExit("P5 run manifest differs from the pinned one")
    p5_man = json.loads(p5_man_path.read_text(encoding="utf-8"))
    p5_dir = p5_man_path.parent
    for name, h in p5_man["files"].items():
        if sha256(p5_dir / name) != h:
            raise SystemExit(f"P5 output {name} changed")
    p5c_path = ROOT / src["p5_contract"]
    if sha256(p5c_path) != p5_man["contract_sha256"]:
        raise SystemExit("P5 contract differs from the one its run used")
    p5c = json.loads(p5c_path.read_text(encoding="utf-8"))
    tr_man_path = ROOT / src["transfer_run_manifest"]
    if sha256(tr_man_path) != p5c["frozen_inputs"]["transfer_run_manifest_sha256"]:
        raise SystemExit("transfer run manifest differs from the one P5 pinned")
    tr_man = json.loads(tr_man_path.read_text(encoding="utf-8"))
    saved_path = tr_man_path.parent / "per_sample_scores.csv"
    if sha256(saved_path) != tr_man["files"]["per_sample_scores.csv"]:
        raise SystemExit("v5 per_sample_scores.csv changed")
    ex_dir = ROOT / src["export"]
    if sha256(ex_dir / "manifest.json") != tr_man["inputs"]["dataset-large-phase4c-final export manifest"]:
        raise SystemExit("LARGE export differs from the one the transfer run used; re-export")
    ex = Export(ex_dir)
    topo_path = ROOT / src["topology"]
    topo = topology(json.loads(topo_path.read_text(encoding="utf-8")), ex)
    cand = ex.candidates

    p5cases = {x["id"]: x for x in p5c["cases"]}
    scores = defaultdict(dict)
    for r in read_csv(p5_dir / "scores.csv"):
        scores[(r["case"], r["perturbation"])][r["method"]] = r
    realism = {(r["case"], r["perturbation"]): r for r in read_csv(p5_dir / "realism.csv")}
    measured = defaultdict(list)
    for r in read_csv(p5_dir / "measured.csv"):
        measured[r["case"]].append(r)
    truth_rows = {r["case"]: r for r in read_csv(p5_dir / "injected_fault.csv")}
    want = {p5cases[x["p5_case"]]["sample_index"] for x in c["cases"]}
    saved = defaultdict(list)
    for r in read_csv(saved_path):
        if int(r["sample_index"]) in want and r["method"] in METHODS:
            saved[int(r["sample_index"])].append(r)

    forbidden = re.compile(c["neutral_forbidden_regex"], re.I)
    end_order = [i["end"] for i in ex.interfaces]
    ops = p5c["evidence_operations"]
    cases, truth = [], {}
    if [x["p5_case"] for x in c["cases"]][0] != c["default_case"] or len(c["cases"]) != len(p5c["cases"]):
        raise SystemExit("case list must start with the default case and cover every P5 case")
    for k, x in enumerate(c["cases"], 1):
        pc = p5cases[x["p5_case"]]
        cid, i, key = pc["id"], pc["sample_index"], f"case-{k}"
        tgt = truth_rows[cid]["fault_target"]
        neutral = f"{x['title']} {x['description']}"
        if forbidden.search(neutral) or re.search(rf"\b{re.escape(tgt)}\b", neutral):
            raise SystemExit(f"{cid}: neutral title/description reveals the ground truth")
        smp = ex.samples[i]
        w = E.Window(ex, i, lambda s: None)
        tel = element_telemetry(w, ex, c)
        for m in measured[cid]:                                    # P5 measured.csv agrees with the export
            parts = tel[m["element"]]
            part = next(p for p in parts if p["part"] == m["part"] and p["end_device"] == m["end_device"])
            f = next(f for f in part["features"] if f["feature"] == m["feature"])
            if int(m["observed"]) != f["observed"] or (f["observed"] and (abs(float(m["value"]) - f["value"]) > 1e-3 * max(1, abs(f["value"]))
                                                                          or abs(float(m["delta_vs_warmup"]) - f["delta"]) > 1e-3 * max(1, abs(f["delta"])))):
                raise SystemExit(f"{cid}: measured {m['element']} {m['feature']} differs from the export")
        st = {e: states(parts, c["change_thresholds"]) for e, parts in tel.items()}
        st = {e: v for e, v in st.items() if v}
        rec = recorded_rankings(saved, i, cand)
        for m in METHODS:
            check_recorded_against_p5(rec, scores[(cid, "none")][m], pc["watch"], cid)
        perts = []
        for n, p in enumerate(pc["perturbations"], 1):
            txt = c["perturbations"][f"{cid}/{p['id']}"]
            if forbidden.search(txt["label"] + " " + txt["explanation"]):
                raise SystemExit(f"{cid}/{p['id']}: neutral perturbation text reveals the ground truth")
            if p["op"] == "swap_links":
                pw = E.apply(w, "swap_links", swap=p["links"], end_order=end_order)
            else:
                pw = E.apply(w, p["op"], E.elements(w, p, ops[p["features"]], end_order))
            rz = realism[(cid, p["id"])]
            if len(E.changed(w, pw)) != int(rz["elements_changed"]):
                raise SystemExit(f"{cid}/{p['id']}: rebuilt perturbation differs from P5")
            hyp_full = element_telemetry(pw, ex, c)
            hyp = {e: hyp_full[e] for e in cand if diff_parts(tel[e], hyp_full[e])}
            perts.append({"key": f"{key}-p{n}", "label": txt["label"], "op": p["op"], "op_text": ops[p["op"]],
                          "hypothetical_telemetry": hyp,
                          "hypothetical_states": {e: states(hyp[e], c["change_thresholds"]) for e in hyp},
                          "changed_cells": {e: diff_parts(tel[e], hyp[e]) for e in hyp},
                          "realism": {"flagged_unrealistic": rz["flagged_unrealistic"] == "1",
                                      "mask_patterns_seen": rz["mask_patterns_seen"] == "1",
                                      "values_inside_observed_range": rz["values_inside_observed_range"] == "1",
                                      "explanation": txt["explanation"]},
                          "rankings": {m: perturbed_ranking(scores[(cid, p["id"])][m], pc["watch"], rec) for m in METHODS}})
        cases.append({"key": key, "title": x["title"], "description": x["description"],
                      "experiment_id": smp["experiment_id"], "window_id": smp["window_id"],
                      "watched": sorted(pc["watch"], key=cand.index),
                      "telemetry": tel, "states": st,
                      "rankings": rec, "perturbations": perts})
        tr = truth_rows[cid]
        truth[key] = {"fault_family": tr["fault_family"], "fault_target": tgt, "target_kind": tr["target_kind"],
                      "phase": tr["phase"], "structural_set_G1G2": tr["structural_set_G1G2"].split("|"),
                      "p5_case_id": cid, "why_selected": pc["why"],
                      "perturbation_notes": {f"{key}-p{n}": {"p5_id": p["id"], "tests": p["tests"], "physical_note": p["physical_note"]}
                                             for n, p in enumerate(pc["perturbations"], 1)}}
        for t in [tgt] + truth[key]["structural_set_G1G2"]:
            if t not in cand:
                raise SystemExit(f"{cid}: ground-truth candidate {t} is not in the topology")

    # default method: the leader of the frozen SMALL -> LARGE benchmark on Top-1 and MRR (all active windows)
    metrics_path = tr_man_path.parent / "metrics.csv"
    overall = {r["method"]: r for r in read_csv(metrics_path)
               if r["method"] in METHODS and r["outer_fold"] == "all" and r["breakout"] == "all_active"}
    dm = c["default_method"]
    for k in ("top1", "mrr"):
        if max(overall, key=lambda m: float(overall[m][k])) != dm:
            raise SystemExit(f"default method {dm} does not lead the v5 benchmark on {k}")
    default_method = {"method": dm, "summary": {m: {k: round(float(overall[m][k]), 3) for k in ("top1", "top3", "mrr")}
                                                for m in METHODS}, "n_windows": int(overall[dm]["n"])}

    bundle = {"contract": c["contract"],
              "notice": "Incident replay of recorded LARGE windows in which a fault is known to be active. Rankings are "
                        "saved model scores (SMALL -> LARGE transfer models); nothing is recomputed in the viewer.",
              "methods": list(METHODS), "candidates": cand, "n_devices": ex.n_dev, "change_states": c["change_states"],
              "topology": topo, "default_case": "case-1",
              "default_method": default_method, "cases": cases,
              "ground_truth": truth}
    out = ROOT / c["output"]
    out.mkdir(parents=True, exist_ok=True)
    text = json.dumps(bundle, ensure_ascii=False, separators=(",", ":"))
    (out / "bundle.json").write_text(text + "\n", encoding="utf-8", newline="\n")
    (out / "bundle.js").write_text("window.P6_BUNDLE = " + text + ";\n", encoding="utf-8", newline="\n")
    manifest = {"contract": c["contract"], "contract_sha256": sha256(CONTRACT_PATH),
                "inputs": {"topology": sha256(topo_path), "p5_contract": sha256(p5c_path), "p5_run_manifest": sha256(p5_man_path),
                           "transfer_run_manifest": sha256(tr_man_path), "v5 per_sample_scores.csv": sha256(saved_path),
                           "v5 metrics.csv": sha256(metrics_path),
                           "LARGE export manifest": sha256(ex_dir / "manifest.json")},
                "code": {rel: sha256(ROOT / rel) for rel in ("scripts/build_p6_replay_bundle.py", "src/smartmall/explain.py",
                                                             "src/smartmall/benchmark.py")},
                "files": {n: sha256(out / n) for n in ("bundle.json", "bundle.js")}}
    (out / "bundle_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"bundle -> {out} ({len(text) // 1024} KiB, {len(cases)} cases)")


if __name__ == "__main__":
    main()
