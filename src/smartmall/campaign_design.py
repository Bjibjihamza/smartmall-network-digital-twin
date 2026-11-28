"""Offline campaign design analysis (pure Python; LARGE Phase 4A).

For a candidate fault and a probe pair set it predicts what the probes can see, using the
declared forwarding model and the validated RSTP tree predictor (l2safety.predict_tree, which
reproduces every tree measured in LARGE Phases 2-3):

  per probe pair:  "disrupted"           no surviving forwarding path (expected_effects)
                   "rerouted:+X.Xms"     path changes with a delay change X = 2 x (new - old path
                                         delay); an equal-length reroute (X = 0) is "" (invisible)
                   "delay:+Xms"          added delay on the pair's path (round trip)
                   "loss:X%"             random loss on the pair's path (per direction)
                   "congestion"          capacity cap on the pair's path BELOW the flow's offered
                                         load on that link (probes alone never congest a link)
                   ""                    unaffected
  signature:       the tuple of per-pair labels (what a perfect probe-only observer sees)
  observability:   probe_disruption | probe_visible | probe_marginal | probe_invisible

Targets of the same family/intensity whose signatures are identical cannot be told apart by
those probes ("ambiguity classes"). Nothing here proves that a model will separate the
distinguishable ones; it bounds what is identifiable from the probe channel at all.
"""

from __future__ import annotations

from . import l2safety as L2
from . import scenarios as S
from . import topology as topo

RTT_VISIBLE_MS = 4.0       # clearly above per-window RTT jitter of concurrent probing (Phase 2/3)
RTT_MARGINAL_MS = 2.0      # one extra 1 ms link: at the auditor's 2 ms threshold (Phase 3: +2.1 ms)


def path_delay(spec, path):
    links = topo.links_by_id(spec)
    return sum(float(links[l]["delay_ms"]) for l in path)


def probe_signature(spec, fwd, scenario, pairs, load_mbps=0, flow_path=None):
    """Per-pair predicted labels for one validated scenario (see module docstring).

    flow_path: links of the background flow (needed to decide whether a capacity cap binds).
    """
    ft, target = scenario["fault_type"], scenario["target"]
    pr = (fwd or {}).get("bridge_priorities")
    base = L2.predict_tree(spec, pr)
    exp = S.expected_effects(spec, scenario, fwd, [list(p) for p in pairs])
    disrupted = {tuple(p) for p in exp["disrupted_pairs_failed_phase"] or []}
    impaired = {tuple(p) for p in exp.get("impaired_pairs") or []}
    failed_tree = None
    if ft == "LINK_FAILURE":
        failed_tree = L2.predict_tree(spec, pr, failed_links=[target])
    elif ft == "NODE_FAILURE" and target in topo.switches(spec):
        failed_tree = L2.predict_tree(spec, pr, failed_nodes=[target])
    labels = []
    for a, b in pairs:
        p = (a, b)
        if p in disrupted:
            labels.append("disrupted")
            continue
        if p in impaired:
            prm = scenario["params"]
            if ft == "LINK_DELAY":
                labels.append(f"delay:+{2 * prm['added_delay_ms']:g}ms")
            elif ft == "LINK_LOSS":
                labels.append(f"loss:{prm['loss_pct']:g}%")
            elif ft == "LINK_BANDWIDTH":
                binds = bool(flow_path) and target in flow_path and load_mbps > prm["bw_mbps"]
                labels.append("congestion" if binds else "")
            else:
                labels.append("impaired")
            continue
        if failed_tree is not None:
            old = topo.path_links(spec, a, b, base["active_links"])
            try:
                new = topo.path_links(spec, a, b, failed_tree["active_links"])
            except Exception:              # no path in the predicted tree
                labels.append("disrupted")
                continue
            if new != old:
                d = 2 * (path_delay(spec, new) - path_delay(spec, old))
                labels.append(f"rerouted:{d:+.1f}ms" if abs(d) > 1e-9 else "")
                continue
        labels.append("")
    return tuple(labels)


def observability(signature):
    if "disrupted" in signature:
        return "probe_disruption"
    if any(x.split(":")[0] in ("impaired", "delay", "loss", "congestion") for x in signature if x):
        return "probe_visible"
    shifts = [abs(float(x.split(":")[1][:-2])) for x in signature if x.startswith("rerouted")]
    if shifts and max(shifts) >= RTT_VISIBLE_MS:
        return "probe_visible"
    if shifts and max(shifts) >= RTT_MARGINAL_MS:
        return "probe_marginal"
    return "probe_invisible"


def ambiguity_classes(spec, fwd, scenarios, pairs):
    """Group scenarios (same family/params, different targets) by identical probe signature."""
    groups = {}
    for sc in scenarios:
        groups.setdefault(probe_signature(spec, fwd, sc, pairs), []).append(sc["target"])
    return sorted((sorted(v, key=str) for v in groups.values()), key=lambda g: (-len(g), str(g)))


def candidate_scenarios(spec, family, params=None):
    """All valid single targets of one family (links or nodes of the topology)."""
    params = params or {}
    out = []
    if family in ("LINK_FAILURE", "LINK_DELAY", "LINK_LOSS", "LINK_BANDWIDTH"):
        targets = [l["id"] for l in spec["links"]]
    elif family == "SWITCH_BLACKHOLE":
        targets = topo.switches(spec)
    elif family == "NODE_FAILURE":
        targets = [n["id"] for n in spec["nodes"]]
    else:
        targets = [None]
    for t in targets:
        try:
            out.append(S.validate_scenario(spec, family, t, params))
        except ValueError:
            continue
    return out


def link_role(spec, fwd, link_id):
    """access (host link) | active_uplink | distribution_active | blocked | unused_active."""
    links = topo.links_by_id(spec)
    types = topo.node_types(spec)
    l = links[link_id]
    if "host" in (types[l["source"]], types[l["target"]]):
        return "access"
    base = L2.predict_tree(spec, (fwd or {}).get("bridge_priorities"))
    if link_id in base["blocked_links"]:
        return "blocked"
    ends = {l["source"], l["target"]}
    dist = {n["id"] for n in spec["nodes"] if n.get("layer") == "distribution"}
    if ends <= dist:
        return "distribution_active"
    return "active_uplink"
