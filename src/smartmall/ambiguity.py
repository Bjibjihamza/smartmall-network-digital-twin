"""Structural candidate sets as seen by the scored model (P3 step 3). Pure Python, evaluation only.

Never used to build model inputs. For one recorded experiment (its topology, forwarding model, probe
pairs and background flow, read from its incident.json), every candidate target of the same fault
family is predicted, and the targets whose prediction equals the recorded target's form its set.

Predictions are projected onto what the exported tensors expose, not onto raw probe rows:

* pair_G1      per probe pair label (campaign_design.probe_signature). Reference only: the tensors
               do not contain per-pair rows.
* device_G1    per host device: reachable fraction, mean-RTT change and effective loss, computed from
               the pair labels exactly as feature_profiles aggregates them (route-unreachable = no reply).
* flow_G2      per link: predicted change of the background-flow rate (the only traffic above the G2
               tolerance; probes are < 0.01 Mb/s): rerouted, cut (lost from the cut point onward),
               or rate drop (loss / binding capacity cap) from the target onward.

Two resolutions:
* tolerance  (official) a component counts only if it passes the predeclared rule tolerance: RTT
             change >= RTT_MARGINAL_MS, flow-rate change >= G2_ABS_MBPS. Matches rule-based observability.
* perfect    upper bound: exact values, plus every dead link (its packet rate, e.g. RSTP BPDUs on a
             standby link, still drops in the G2 pps counters) and a black-hole marker.

Families compared together: LINK_FAILURE, NODE_FAILURE and SWITCH_BLACKHOLE share one candidate
space (a host failure and its access-link failure can look the same); each degradation family is
compared within itself at the recorded parameters.
"""

from __future__ import annotations

from . import campaign_design as CD
from . import forwarding as F
from . import l2safety as L2
from . import topology as topo

TOLERANCE_VERSION = "p3s3-v1"
RTT_MARGINAL_MS = CD.RTT_MARGINAL_MS          # 2.0: rule flag "marginal"
RTT_VISIBLE_MS = CD.RTT_VISIBLE_MS            # 4.0: rule flag "visible"
G2_ABS_MBPS = 0.5                             # analyze_large_pilot.G2_ABS_MBPS
G2_REL = 0.2                                  # analyze_large_pilot.G2_REL
FAILURES = ("LINK_FAILURE", "NODE_FAILURE", "SWITCH_BLACKHOLE")
ROUND = 6


def context(gt, spec):
    """Forwarding model, probe pairs and flow of one experiment's incident.json."""
    proto = gt.get("protocol", {})
    if "forwarding" in proto:
        pol = dict(proto["forwarding"])
        pol.pop("path_model", None)
        bring = (gt.get("bringup") or {}).get("config", {}).get("bridges", {})
        by_mn = {v: k for k, v in topo.mininet_names(spec).items()}
        prio = {by_mn[b]: int(v["rstp_priority"]) for b, v in bring.items()
                if v.get("rstp_priority") and int(v["rstp_priority"]) != 32768}
        if pol.get("mode") == "rstp" and prio:
            pol["bridge_priorities"] = prio
        fwd = F.normalize_forwarding(spec, pol)
    else:
        fwd = F.normalize_forwarding(spec, None)
    traffic = gt.get("traffic") or {}
    flow = None
    if traffic.get("flow_source") and float(traffic.get("offered_mbps") or 0) > 0:
        flow = (traffic["flow_source"], traffic["flow_target"], float(traffic["offered_mbps"]))
    return {"fwd": fwd, "pairs": [tuple(p) for p in proto["probe_pairs"]], "flow": flow}


def _tree(spec, fwd, failed_links=(), failed_nodes=()):
    """Active link set: all surviving links on a tree topology, else the predicted RSTP tree."""
    links = topo.links_by_id(spec)
    dead = set(failed_links) | {l for l, v in links.items() if {v["source"], v["target"]} & set(failed_nodes)}
    if fwd.get("mode") == "tree":
        return [l for l in links if l not in dead]
    sw_failed = [n for n in failed_nodes if n in topo.switches(spec)]
    return [l for l in L2.predict_tree(spec, fwd.get("bridge_priorities"), failed_links=list(dead),
                                       failed_nodes=sw_failed)["active_links"] if l not in dead]


def _rtt0(spec, active, a, b):
    path = topo.path_links(spec, a, b, active)
    return 2 * CD.path_delay(spec, path) if path is not None else None


def device_projection(spec, ctx, pair_labels, tolerance=True):
    """Per host device with any change: (device, reach_fraction_change, mean_rtt_change_ms,
    effective_loss_pct, fraction of its pairs congested/impaired). Unchanged devices are omitted."""
    active = _tree(spec, ctx["fwd"])
    out = []
    for d in sorted(topo.hosts(spec)):
        inv = [(p, lab) for p, lab in zip(ctx["pairs"], pair_labels) if d in p]
        if not inv:
            continue
        rtt_before, rtt_after, loss, reach, congested = [], [], [], 0, 0
        for (a, b), lab in inv:
            base = _rtt0(spec, active, a, b) or 0.0
            rtt_before.append(base)
            kind, _, val = lab.partition(":")
            if kind == "disrupted":
                loss.append(100.0)
                continue
            reach += 1
            if kind in ("congestion", "impaired"):     # effect of unpredicted size on RTT/loss
                congested += 1
            shift = float(val[1:-2]) if kind == "delay" else float(val[:-2]) if kind == "rerouted" else 0.0
            rtt_after.append(base + shift)
            p = float(val[:-1]) / 100 if kind == "loss" else 0.0
            loss.append(100 * (1 - (1 - p) ** 2))
        d_reach = reach / len(inv) - 1.0
        d_rtt = (sum(rtt_after) / len(rtt_after) - sum(rtt_before) / len(rtt_before)) if rtt_after else 0.0
        eff = sum(loss) / len(loss)
        if tolerance and abs(d_rtt) < RTT_MARGINAL_MS:
            d_rtt = 0.0
        out.append((d, round(d_reach, ROUND), round(d_rtt, ROUND), round(eff, ROUND),
                    round(congested / len(inv), ROUND)))
    return tuple(x for x in out if x[1:] != (0.0, 0.0, 0.0, 0.0))


def flow_projection(spec, ctx, scenario, tolerance=True):
    """Predicted per-link background-flow change; with tolerance=False also dead links (pps signal)."""
    ft, t, prm = scenario["fault_type"], scenario["target"], scenario.get("params") or {}
    links = topo.links_by_id(spec)
    dead_links, dead_nodes, extra = set(), set(), ()
    if ft == "LINK_FAILURE":
        dead_links = {t}
    elif ft == "NODE_FAILURE":
        dead_nodes = {t}
        dead_links = {l for l, v in links.items() if t in (v["source"], v["target"])}
    elif ft == "SWITCH_BLACKHOLE":
        extra = (("blackhole", t),)
    comp = ()
    if ctx["flow"]:
        src, dst, load = ctx["flow"]
        base = _tree(spec, ctx["fwd"])
        p0 = topo.path_links(spec, src, dst, base) or []
        if ft in FAILURES:
            after = _tree(spec, ctx["fwd"], dead_links, dead_nodes)
            p1 = None if (src in dead_nodes or dst in dead_nodes) else topo.path_links(spec, src, dst, after)
            if p1 is not None and ft == "SWITCH_BLACKHOLE" and t in _path_nodes(spec, src, p1):
                p1 = None
            if p1 is not None:
                if p1 != p0 and load >= G2_ABS_MBPS:
                    comp = (("reroute", tuple(sorted(set(p0) - set(p1))), tuple(sorted(set(p1) - set(p0)))),)
            elif load >= G2_ABS_MBPS:
                # Disconnected flow: the iperf3 client loses its control connection and stops, so the
                # whole original path loses the flow (checked against the recorded G2 changes).
                comp = (("cut", tuple(sorted(p0))),)
        elif t in p0 and ft in ("LINK_LOSS", "LINK_BANDWIDTH"):
            drop = load * prm["loss_pct"] / 100 if ft == "LINK_LOSS" else max(0.0, load - prm["bw_mbps"])
            if drop >= G2_ABS_MBPS or (not tolerance and drop > 0):
                comp = (("drop", tuple(sorted(p0[p0.index(t):])), round(drop, ROUND)),)
    if tolerance:
        return comp
    return comp + (("dead", tuple(sorted(dead_links))),) + extra if dead_links or extra else comp


def _path_nodes(spec, src, path):
    links = topo.links_by_id(spec)
    nodes = [src]
    for l in path:
        v = links[l]
        nodes.append(v["target"] if v["source"] == nodes[-1] else v["source"])
    return nodes[1:-1]


def signatures(spec, ctx, scenario, load):
    pair = CD.probe_signature(spec, ctx["fwd"], scenario, ctx["pairs"], load,
                              _flow_path(spec, ctx) if ctx["flow"] else None)
    return {
        "pair_G1": pair,
        "device_G1": device_projection(spec, ctx, pair, tolerance=True),
        "device_G1G2": (device_projection(spec, ctx, pair, tolerance=True),
                        flow_projection(spec, ctx, scenario, tolerance=True)),
        "perfect_G1": device_projection(spec, ctx, pair, tolerance=False),
        "perfect_G1G2": (device_projection(spec, ctx, pair, tolerance=False),
                         flow_projection(spec, ctx, scenario, tolerance=False)),
    }


def _flow_path(spec, ctx):
    src, dst, _ = ctx["flow"]
    return topo.path_links(spec, src, dst, _tree(spec, ctx["fwd"]))


def candidate_sets(spec, ctx, family, target, params, load):
    """{signature kind: sorted candidate targets with the recorded target's signature}."""
    fams = FAILURES if family in FAILURES else (family,)
    sigs = {}
    for fam in fams:
        for sc in CD.candidate_scenarios(spec, fam, params if fam == family else {}):
            sigs[(fam, sc["target"])] = signatures(spec, ctx, sc, load)
    own = sigs[(family, target)]
    return {kind: sorted({t for (_f, t), s in sigs.items() if s[kind] == own[kind]}) for kind in own}, own
