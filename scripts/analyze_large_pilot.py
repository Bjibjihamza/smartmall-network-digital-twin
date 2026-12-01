#!/usr/bin/env python3
"""LARGE Phase 3: observability analysis of pilot experiments (offline, read-only on raw data).

    python scripts/analyze_large_pilot.py data/campaigns/<campaign_id> [more campaigns] \
        --out data/validation/large_phase3/pilot_analysis.json

For every experiment it re-audits the raw folder (current auditor) and summarises, per
observation channel, what the FAILED phase changed compared with the HEALTHY phase:

  injection     mechanism evidence after inject / after restore (from the injector)
  forwarding    measured RSTP tree after injection, timeline changes (relative to inject/restore)
  connectivity  unreachable probe pairs per phase (expected vs observed)
  rtt / loss    per-pair path delay (median of per-window min RTT) and ICMP loss
  flow          receiver-side goodput and loss per phase (iperf3 server)
  interfaces    admin/carrier changes and byte rates on the target's interfaces
  bpdu          RSTP BPDU counters on the target's switch ports (OVSDB rstp_statistics)
  timing        window durations, collection times, overruns

and classifies the experiment's observability:
  disruption            some selected probe pair lost connectivity in FAILED windows
  probe_degradation     probes show a path-delay shift >= 2 ms or ICMP loss on some pair
  flow_only             only the receiver-side flow shows the fault (goodput / loss)
  interface_only        only interface state or counters show the fault (no probe or flow effect)
  unobservable          nothing in the selected channels changed
A fault classified 'interface_only' or 'unobservable' is NOT a failed experiment if its injection
was verified: it is a measured observability property of that fault on that topology.
"""

import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from smartmall import l2safety as L2  # noqa: E402
from smartmall import topology as T  # noqa: E402
from smartmall.audit import audit_experiment, auditor_version  # noqa: E402
from smartmall.paths import resolve  # noqa: E402

RTT_SHIFT_MS = 2.0          # same threshold as the auditor's path-delay checks
# predicted probe observability (campaign_design) -> acceptable measured classes (this script)
DESIGN_TO_MEASURED = {
    "probe_disruption": {"disruption"},
    "probe_visible": {"probe_degradation", "disruption"},     # congestion can tail-drop all echoes
    "probe_marginal": {"probe_degradation", "interface_only", "flow_only"},
    "probe_invisible": {"interface_only", "flow_only", "unobservable"},
}
FLOW_TOL = 0.05             # receiver goodput change considered visible


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def mean(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.mean(xs), 3) if xs else None


def analyse(folder):
    gt = json.loads((folder / "incident.json").read_text(encoding="utf-8"))
    spec = json.loads((folder / "topology.json").read_text(encoding="utf-8"))
    audit = audit_experiment(folder)
    sc = gt["scenario"]
    ft, target = sc["fault_type"], sc["target"]
    windows = gt["windows"]
    phase = {w["window_id"]: w["phase"] for w in windows}
    icmp = read_csv(folder / "icmp_probes.csv")
    deltas = read_csv(folder / "port_window_deltas.csv")
    pairs = [tuple(p) for p in gt["protocol"]["probe_pairs"]]
    impaired = {tuple(p) for p in gt["expected"].get("impaired_pairs") or []}
    exp_dis = {tuple(p) for p in gt["expected"].get("disrupted_pairs_failed_phase") or []}

    # ---- connectivity
    unreach = {}
    for r in icmp:
        if r["reachable"] == "0":
            unreach.setdefault(phase[r["window_id"]], set()).add((r["source_node_id"], r["target_node_id"]))
    obs_dis = unreach.get("failed", set())
    # ---- path delay and loss per pair
    def med_min(ph, pair):
        v = [_f(r["rtt_min_ms"]) for r in icmp if phase[r["window_id"]] == ph
             and (r["source_node_id"], r["target_node_id"]) == pair and r["rtt_min_ms"] != ""]
        return statistics.median(v) if v else None

    def loss(ph, pair):
        s = rc = 0
        for r in icmp:
            if phase[r["window_id"]] == ph and (r["source_node_id"], r["target_node_id"]) == pair \
                    and r["probe_status"] == "icmp_stats":
                s += int(r["packets_sent"])
                rc += int(r["packets_received"])
        return round(100 * (s - rc) / s, 2) if s else None

    shift = {}
    lossy = {}
    for p in pairs:
        a, b = med_min("healthy", p), med_min("failed", p)
        if a is not None and b is not None:
            shift[p] = round(b - a, 3)
        lf, lh = loss("failed", p), loss("healthy", p)
        if lf and lf > 0 and p not in obs_dis:
            lossy[p] = lf
    delay_visible = sorted("~".join(p) for p, v in shift.items() if abs(v) >= RTT_SHIFT_MS)
    loss_visible = sorted("~".join(p) for p in lossy)
    # ---- flow
    tw = audit.get("traffic_windows") or []
    rx = {ph: mean([t["receiver_mbps"] for t in tw if t["phase"] == ph]) for ph in ("healthy", "failed", "recovered")}
    rx_lost = {ph: sum((t["receiver_lost_packets"] or 0) for t in tw if t["phase"] == ph)
               for ph in ("healthy", "failed", "recovered")}
    offered = gt["traffic"]["offered_mbps"]
    flow_visible = bool(offered and rx["healthy"] and (
        rx["failed"] is None or abs(rx["failed"] - rx["healthy"]) / rx["healthy"] > FLOW_TOL
        or rx_lost["failed"] > rx_lost["healthy"] + 5))
    # ---- interfaces of the target
    if target in T.links_by_id(spec):
        tif = {r["interface_name"] for r in deltas if r["link_id"] == target}
    elif target:
        tif = {r["interface_name"] for r in deltas if target in (r["node_id"], r["peer_node_id"])}
    else:
        tif = set()
    def if_rates(ph):
        rows = [r for r in deltas if r["interface_name"] in tif and phase[r["window_id"]] == ph]
        return {"tx_mbps": mean([_f(r["tx_mbps"]) for r in rows]), "rx_mbps": mean([_f(r["rx_mbps"]) for r in rows]),
                "down_or_no_carrier": sum(1 for r in rows if r["admin_up_after"] != "1" or r["carrier_after"] != "1")}
    ifs = {ph: if_rates(ph) for ph in ("healthy", "failed", "recovered")}
    state_visible = ifs["failed"]["down_or_no_carrier"] > 0
    h, f = ifs["healthy"]["tx_mbps"], ifs["failed"]["tx_mbps"]
    counters_visible = bool(h is not None and f is not None and abs(f - h) > max(0.2, 0.2 * h))
    # ---- forwarding
    tl = gt.get("rstp_timeline") or {}
    t_inj, t_rst = gt.get("injected_at_unix"), gt.get("restored_at_unix")
    changes = [{"t_rel_inject_s": round(c["t"] - t_inj, 3) if t_inj else None,
                "t_rel_restore_s": round(c["t"] - t_rst, 3) if t_rst else None,
                "root": c["root"], "blocked": c["blocked"], "down": c["down"],
                "transitional": c["transitional"], "stable": c["stable"]} for c in tl.get("changes", [])]
    start_obs = (gt.get("bringup") or {}).get("convergence", {}).get("observed") or {}
    per_win = L2.tree_per_window(tl.get("changes") or [], windows) if tl else {}
    start_sig = L2.forwarding_signature(start_obs) if start_obs else None
    failed_trees = sorted({json.dumps(s) for w, sigs in per_win.items() if phase[w] == "failed" for s in sigs})
    tree_moved = any(json.loads(s) != list(map(list, start_sig)) for s in failed_trees) if start_sig else None
    failed_obs = gt.get("rstp_failed_phase") or {}
    # ---- BPDUs
    bp = gt.get("bpdu_stats") or {}
    bpdu = {}
    a, b = bp.get("at_start"), bp.get("end_of_failed_phase")
    if a and b:
        dt = b["time_unix"] - a["time_unix"]
        for port, s in b["ports"].items():
            s0 = a["ports"].get(port, {})
            bpdu[port] = {"rx_per_s": round((s.get("rx_count", 0) - s0.get("rx_count", 0)) / dt, 3) if dt else None,
                          "tx_per_s": round((s.get("tx_count", 0) - s0.get("tx_count", 0)) / dt, 3) if dt else None,
                          "errors": s.get("error_count", 0) - s0.get("error_count", 0), "interval_s": round(dt, 1)}
    # ---- timing
    tim = [w.get("timing") or {} for w in windows]
    timing = {"window_total_s": [min(t.get("total_s", 0) for t in tim), max(t.get("total_s", 0) for t in tim)],
              "collect_s": [min(min(t.get("before_collect_s", 9), t.get("after_collect_s", 9)) for t in tim),
                            max(max(t.get("before_collect_s", 0), t.get("after_collect_s", 0)) for t in tim)],
              "probes_s_max": max(t.get("probes_s", 0) for t in tim),
              "overruns": sum(1 for t in tim if t.get("overrun")),
              "rstp_poll_median_s": tl.get("poll_median_s"), "rstp_polls": tl.get("polls")}
    channels = feature_channels(folder, gt, deltas, phase, obs_dis, delay_visible, loss_visible, flow_visible, tif)
    # ---- classification
    injection_ok = "injector_effect_verified_and_reverted" not in audit["failed_checks"]
    if obs_dis:
        cls = "disruption"
    elif delay_visible or loss_visible:
        cls = "probe_degradation"
    elif flow_visible:
        cls = "flow_only"
    elif state_visible or counters_visible:
        cls = "interface_only"
    else:
        cls = "unobservable"
    return {
        "experiment_id": gt["experiment_id"], "fault_type": ft, "target": target, "params": sc["params"],
        "load_mbps": offered, "repetition": gt.get("repetition"), "seed": gt.get("seed"),
        "status": gt["status"], "audit_passed": audit["passed"], "audit_failed_checks": audit["failed_checks"],
        "audit_warnings": audit.get("warnings"), "n_checks": len(audit["checks"]),
        "injection_verified": injection_ok, "observability": cls,
        "expected": {"disrupted": len(exp_dis), "impaired": len(impaired),
                     "flow_relation": (gt["traffic"].get("flow_relation") or {}).get("relation")},
        "connectivity": {"unreachable_healthy": len(unreach.get("healthy", ())),
                         "unreachable_failed": len(obs_dis), "unreachable_recovered": len(unreach.get("recovered", ())),
                         "failed_matches_expected": obs_dis == exp_dis,
                         "unexpected": sorted("~".join(p) for p in obs_dis - exp_dis),
                         "missing": sorted("~".join(p) for p in exp_dis - obs_dis)},
        "probes": {"delay_shift_pairs": delay_visible, "loss_pairs": loss_visible,
                   "impaired_mean_shift_ms": mean([v for p, v in shift.items() if p in impaired]),
                   "other_max_abs_shift_ms": max((abs(v) for p, v in shift.items() if p not in impaired), default=None),
                   "impaired_failed_loss_pct": mean([loss("failed", p) for p in impaired]) if impaired else None},
        "flow": {"receiver_mbps": rx, "receiver_lost_packets": rx_lost, "visible": flow_visible},
        "interfaces": {"target_interfaces": sorted(tif), "per_phase": ifs,
                       "state_visible": state_visible, "counters_visible": counters_visible},
        "forwarding": {"tree_after_inject": {k: failed_obs.get(k) for k in ("t_rel_inject_s", "stable", "blocked_links", "down_links")},
                       "tree_moved_in_failed_windows": tree_moved, "distinct_failed_trees": len(failed_trees),
                       "timeline_changes": changes},
        "bpdu_failed_phase": bpdu,
        "observed_effects": {k: v for k, v in (audit.get("observed_effects") or {}).items()
                             if k in ("rtt_impaired_increase_ms", "rtt_expected_increase_ms", "receiver_failed_mean_mbps",
                                      "target_qdisc_drops_failed", "receiver_loss_failed_pct", "congestion_evidence",
                                      "icmp_impaired_failed", "icmp_other_failed")},
        "timing": timing,
        "channels": channels,
    }


G2_ABS_MBPS = 0.5           # interface rate change considered a passive-counter signal ...
G2_REL = 0.2                # ... and at least 20 % of the healthy rate
G2_KERNEL_PKTS = 10         # kernel error/drop increase per window (mean over the phase)


def feature_channels(folder, gt, deltas, phase, obs_dis, delay_visible, loss_visible, flow_visible, target_ifs):
    """Which FEATURE GROUP shows the fault (FAILED vs HEALTHY phase), without target knowledge.

    G1 host probes: unreachable pairs, path-delay shift >= 2 ms, ICMP loss (pair_window).
    G2 passive counters: per-interface rx/tx Mb/s change >= max(0.5 Mb/s, 20 %), kernel
       error/drop increase, receiver-side flow goodput/loss change (interface_window, flow_window).
       Computed over ALL interfaces; whether the target's interfaces are among the changed ones is
       reported separately (a localisation hint, not used for the decision).
    G3 operational (excluded from primary inputs): admin/carrier/oper state changes, qdisc drops,
       route_unreachable probes. Reported for completeness only.
    """
    def mean(xs):
        xs = [x for x in xs if x is not None]
        return sum(xs) / len(xs) if xs else None
    per = {}
    for r in deltas:
        per.setdefault(r["interface_name"], {"healthy": [], "failed": []})
        ph = phase[r["window_id"]]
        if ph in ("healthy", "failed"):
            per[r["interface_name"]][ph].append(r)
    changed, kernel = [], []
    for name, d in per.items():
        for col in ("rx_mbps", "tx_mbps"):
            h = mean([_f(x[col]) for x in d["healthy"]])
            f = mean([_f(x[col]) for x in d["failed"]])
            if h is None or f is None:
                continue
            if abs(f - h) >= max(G2_ABS_MBPS, G2_REL * h):
                changed.append((name, col, round(h, 3), round(f, 3)))
        for col in ("rx_errors_delta", "tx_errors_delta", "rx_dropped_delta", "tx_dropped_delta"):
            h = mean([_f(x[col]) for x in d["healthy"]])
            f = mean([_f(x[col]) for x in d["failed"]])
            if h is not None and f is not None and f - h >= G2_KERNEL_PKTS:
                kernel.append((name, col, round(h, 1), round(f, 1)))
    ifs_changed = sorted({c[0] for c in changed})
    # G3
    state = sorted({r["interface_name"] for r in deltas if phase[r["window_id"]] == "failed"
                    and (r["admin_up_after"] != "1" or r["carrier_after"] != "1")})
    tc = read_csv(folder / "tc_samples.csv")
    before, qd = {}, {}
    for r in tc:
        if phase[r["window_id"]] != "failed":
            continue
        col = "netem_dropped" if r["netem_dropped"] != "" else "htb_dropped"
        if r[col] == "":
            continue
        key = (r["window_id"], r["interface_name"])
        if r["sample_position"] == "before":
            before[key] = int(r[col])
        elif key in before:
            qd[r["interface_name"]] = qd.get(r["interface_name"], 0) + int(r[col]) - before[key]
    qdisc = sorted(k for k, v in qd.items() if v > 0)
    icmp = read_csv(folder / "icmp_probes.csv")
    route_unreach = sum(1 for r in icmp if phase[r["window_id"]] == "failed" and r["probe_status"] == "route_unreachable")
    g1 = bool(obs_dis or delay_visible or loss_visible)
    g2 = bool(ifs_changed or kernel or flow_visible)
    g3 = bool(state or qdisc or route_unreach)
    return {"G1_probes": g1, "G2_passive": g2, "G3_operational": g3,
            "G2_interfaces_changed": len(ifs_changed), "G2_changes": changed[:12],
            "G2_kernel_changes": kernel[:8], "G2_flow_visible": flow_visible,
            "G2_target_interface_changed": bool(set(ifs_changed) & set(target_ifs)) if target_ifs else None,
            "G3_state_interfaces": state, "G3_qdisc_drop_interfaces": qdisc, "G3_route_unreachable_probes": route_unreach,
            "lowest_primary_channel": "G1" if g1 else "G2" if g2 else ("G3_only" if g3 else "none")}


def predict_for(folder):
    """Predicted probe observability for one experiment, from its incident and topology."""
    from smartmall import campaign_design as CD
    from smartmall import forwarding as F
    gt = json.loads((folder / "incident.json").read_text(encoding="utf-8"))
    spec = json.loads((folder / "topology.json").read_text(encoding="utf-8"))
    pol = dict(gt["protocol"]["forwarding"])
    pol.pop("path_model", None)
    bring = (gt.get("bringup") or {}).get("config", {}).get("bridges", {})
    names = T.mininet_names(spec)
    by_mn = {v: k for k, v in names.items()}
    prio = {by_mn[b]: int(v["rstp_priority"]) for b, v in bring.items()
            if v.get("rstp_priority") and int(v["rstp_priority"]) != 32768}
    if pol.get("mode") == "rstp" and prio:
        pol["bridge_priorities"] = prio
    fwd = F.normalize_forwarding(spec, pol)
    pairs = [tuple(p) for p in gt["protocol"]["probe_pairs"]]
    fpath = (gt["traffic"].get("flow_relation") or {}).get("flow_path_links")
    sig = CD.probe_signature(spec, fwd, gt["scenario"], pairs, gt["traffic"]["offered_mbps"], fpath)
    return CD.observability(sig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("campaigns", nargs="+")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--compare-design", type=Path, default=None,
                    help="design_check.json (check_large_campaign_design.py): compare measured with "
                         "PREDICTED probe observability per condition")
    ap.add_argument("--compare-prediction", action="store_true",
                    help="predict each experiment's probe observability from its own incident "
                         "(campaign_design + validated RSTP tree predictor) and compare")
    args = ap.parse_args()
    rows = []
    for c in args.campaigns:
        cdir = resolve(c)
        manifest = json.loads((cdir / "manifest.json").read_text(encoding="utf-8"))
        for run in manifest["runs"]:
            if not run.get("raw_relative_path"):
                rows.append({"campaign": cdir.name, "run": run.get("index"), "status": "no_raw_folder",
                             "error": run.get("error")})
                continue
            r = analyse(resolve(run["raw_relative_path"]))
            r["campaign"] = cdir.name
            r["condition"] = run.get("condition") or {}
            r["raw_relative_path"] = run["raw_relative_path"]
            rows.append(r)
            print(f"{r['experiment_id']} {r['fault_type']:16s} {str(r['target']):12s} {json.dumps(r['params']):34s} "
                  f"load={r['load_mbps']:>2} audit={'PASS' if r['audit_passed'] else 'FAIL ' + ','.join(r['audit_failed_checks'])} "
                  f"obs={r['observability']} unreach={r['connectivity']['unreachable_failed']}/{r['expected']['disrupted']} "
                  f"tree_moved={r['forwarding']['tree_moved_in_failed_windows']}")
    comparison = None
    if args.compare_design or args.compare_prediction:
        pred = {}
        if args.compare_design:
            design = json.loads(args.compare_design.read_text(encoding="utf-8"))
            pred = {c["condition_id"]: c["predicted_probe_observability"] for c in design["conditions"]}
        comparison = []
        for r in rows:
            if "experiment_id" not in r:
                continue
            cid = (r.get("condition") or {}).get("condition_id")
            if cid in pred:
                p_ = pred[cid]
            elif args.compare_prediction:
                p_ = predict_for(resolve(r["raw_relative_path"]))     # from the incident itself
            else:
                continue
            m = r.get("observability")
            comparison.append({"experiment_id": r["experiment_id"], "condition_id": cid,
                               "fault": f"{r['fault_type']} {r['target']} {json.dumps(r['params'])}",
                               "predicted": p_, "measured": m, "agrees": m in DESIGN_TO_MEASURED[p_]})
        agree = sum(c["agrees"] for c in comparison)
        print(f"design comparison: {agree}/{len(comparison)} experiments agree with the predicted class")
        for c in comparison:
            if not c["agrees"]:
                print(f"  DISAGREE {c['experiment_id']} {c['condition_id']}: predicted {c['predicted']}, "
                      f"measured {c['measured']}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"auditor_sha256": auditor_version(), "campaigns": args.campaigns,
                                    "experiments": rows, "design_comparison": comparison},
                                   indent=1, default=str) + "\n", encoding="utf-8")
    print(f"-> {args.out}")


if __name__ == "__main__":
    main()
