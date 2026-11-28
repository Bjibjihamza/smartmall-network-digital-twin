"""Scenario (fault / impairment) specifications — pure Python, topology-independent.

A scenario is ground truth. Nothing produced here may be written into
telemetry files; it belongs to incident.json only.

Targets are validated against the selected topology. Expectations depend on the
forwarding policy (smartmall.forwarding): in a loop-free topology the path between two
hosts is unique (SMALL); in a redundant topology a failed link does not necessarily
disconnect anything, and which pairs a degradation affects depends on the active tree.
"""

from __future__ import annotations

from . import forwarding as F
from . import topology as topo

PROTOCOL_VERSION = "small_scenario_v2"      # SMALL, all host pairs, loop-free (validated protocol)
GENERIC_PROTOCOL_VERSION = "scenario_v3"    # any other topology / probe policy / forwarding mode
DEGRADATIONS = ("LINK_DELAY", "LINK_LOSS", "LINK_BANDWIDTH")

FAULT_FAMILIES = {
    "NONE": {
        "category": "control",
        "target_kind": None,
        "mechanism": "no injection (healthy control experiment)",
    },
    "LINK_FAILURE": {
        "category": "failure",
        "target_kind": "link",
        "mechanism": "Mininet configLinkStatus(down): BOTH link endpoints administratively down",
    },
    "LINK_DELAY": {
        "category": "degradation",
        "target_kind": "link",
        "mechanism": "TCIntf.config on BOTH endpoints: netem delay = baseline + added_delay_ms (each direction)",
    },
    "LINK_LOSS": {
        "category": "degradation",
        "target_kind": "link",
        "mechanism": "TCIntf.config on BOTH endpoints: netem random loss loss_pct (each direction)",
    },
    "LINK_BANDWIDTH": {
        "category": "degradation",
        "target_kind": "link",
        "mechanism": "TCIntf.config on BOTH endpoints: HTB rate bw_mbps, netem limit queue_pkts",
    },
    "NODE_FAILURE": {
        "category": "failure",
        "target_kind": "node",
        "mechanism": ("power-off emulation: the node's OWN interfaces administratively down; "
                      "peers stay admin-up and observe carrier loss"),
    },
    "SWITCH_BLACKHOLE": {
        "category": "failure",
        "target_kind": "switch",
        "mechanism": ("silent data-plane failure: OVS fail-mode secure + all flows deleted; "
                      "interfaces remain UP with carrier"),
    },
}

DEFAULT_QUEUE_PKTS = 1000      # Mininet / netem default limit when max_queue_size is unset


def validate_scenario(spec, fault_type, target=None, params=None):
    """Validate and normalise a scenario. Returns a dict; raises ValueError."""
    params = dict(params or {})
    if fault_type not in FAULT_FAMILIES:
        raise ValueError(f"Unknown fault type {fault_type!r}")
    family = FAULT_FAMILIES[fault_type]
    kind = family["target_kind"]
    links = topo.links_by_id(spec)
    types = topo.node_types(spec)
    if kind is None:
        if target not in (None, "", "NONE"):
            raise ValueError("NONE scenarios take no target")
        target = None
    elif kind == "link":
        if target not in links:
            raise ValueError(f"{fault_type} needs a link target, got {target!r}")
    elif kind == "node":
        if target not in types:
            raise ValueError(f"{fault_type} needs a node target, got {target!r}")
    elif kind == "switch":
        if types.get(target) != "switch":
            raise ValueError(f"{fault_type} needs a switch target, got {target!r}")

    if fault_type == "LINK_DELAY":
        added = float(params.get("added_delay_ms", 0))
        if not 0 < added <= 500:
            raise ValueError("added_delay_ms must be in (0, 500]")
        params = {"added_delay_ms": added}
    elif fault_type == "LINK_LOSS":
        loss = float(params.get("loss_pct", 0))
        if not 0 < loss < 100:
            raise ValueError("loss_pct must be in (0, 100)")
        params = {"loss_pct": loss}
    elif fault_type == "LINK_BANDWIDTH":
        bw = float(params.get("bw_mbps", 0))
        base = float(links[target]["bandwidth_mbps"])
        if not 0 < bw < base:
            raise ValueError(f"bw_mbps must be in (0, {base:g}) for {target}")
        queue = int(params.get("queue_pkts", DEFAULT_QUEUE_PKTS))
        if not 10 <= queue <= 10000:
            raise ValueError("queue_pkts must be in [10, 10000]")
        params = {"bw_mbps": bw, "queue_pkts": queue}
    elif params:
        raise ValueError(f"{fault_type} takes no parameters")
    return {"fault_type": fault_type, "target": target, "params": params,
            "category": family["category"], "mechanism": family["mechanism"]}


def expected_effects(spec, scenario, forwarding=None, pairs=None):
    """Ground-truth expectations used ONLY by audits (never as features).

    ``forwarding``: normalised policy (default: loop-free 'tree'). ``pairs``: the probed
    pair universe (default: all host pairs). For SMALL (tree, all pairs) the three legacy
    keys are identical to protocol small_scenario_v2. A value of None means the expectation
    cannot be derived offline (path model undetermined) and must not be audited as known.
    """
    fwd = forwarding or F.normalize_forwarding(spec, None)
    universe = topo.host_pairs(spec) if pairs is None else [tuple(p) for p in pairs]
    ft, target = scenario["fault_type"], scenario["target"]
    failed_links, failed_nodes = [], []
    if ft == "LINK_FAILURE":
        failed_links = [target]
    elif ft in ("NODE_FAILURE", "SWITCH_BLACKHOLE"):
        failed_nodes = [target]
    reach = F.reachability_links(fwd, ft)
    if reach == "undetermined":
        disrupted = None
    else:
        disrupted = sorted(topo.disrupted_pairs(spec, failed_links, failed_nodes, universe, reach))
    if ft in DEGRADATIONS or ft == "LINK_FAILURE":
        affected_links = [target]
    elif ft in ("NODE_FAILURE", "SWITCH_BLACKHOLE"):
        affected_links = topo.incident_links(spec, target)
    else:
        affected_links = []
    if ft not in DEGRADATIONS:
        impaired = []
    elif fwd["path_model"] == "undetermined":
        impaired = None
    else:
        impaired = sorted((a, b) for a, b in universe
                          if set(F.path_links_for(spec, fwd, a, b) or []) & set(affected_links))
    return {
        "disrupted_pairs_failed_phase": None if disrupted is None else [list(p) for p in disrupted],
        "affected_links": affected_links,
        "impaired_pairs": None if impaired is None else [list(p) for p in impaired],
        "path_model": fwd["path_model"],
    }


def flow_affected(spec, scenario, flow_source, flow_target, forwarding=None):
    """How the injected scenario relates to the background flow path (ground truth)."""
    fwd = forwarding or F.normalize_forwarding(spec, None)
    determined = fwd["path_model"] != "undetermined"
    path = F.path_links_for(spec, fwd, flow_source, flow_target)
    path = (path or []) if determined else None
    ft = scenario["fault_type"]
    if ft == "NONE":
        return {"flow_path_links": path, "relation": "no_fault"}
    effects = expected_effects(spec, scenario, fwd, [topo.canonical_pair(flow_source, flow_target)])
    if effects["disrupted_pairs_failed_phase"] is None:
        relation = "flow_path_undetermined"
    elif effects["disrupted_pairs_failed_phase"]:
        relation = "flow_disconnected"
    elif path is None:
        relation = "flow_path_undetermined"
    elif set(path) & set(effects["affected_links"]):
        relation = "flow_impaired" if scenario["category"] == "degradation" else "flow_on_failed_path"
    else:
        relation = "flow_not_on_fault_path"
    endpoint_isolated = None
    if relation == "flow_disconnected":
        # Which endpoint loses its own attachment? Determines iperf3 client behaviour.
        # Hosts are single-homed, so a host's attachment is its only incident link.
        if ft == "LINK_FAILURE":
            endpoint_isolated = ("source" if scenario["target"] in topo.incident_links(spec, flow_source) else
                                 "destination" if scenario["target"] in topo.incident_links(spec, flow_target)
                                 else "none")
        elif ft in ("NODE_FAILURE",):
            endpoint_isolated = ("source" if scenario["target"] == flow_source else
                                 "destination" if scenario["target"] == flow_target else "none")
        else:
            endpoint_isolated = "none"
    return {"flow_path_links": path, "relation": relation, "endpoint_isolated": endpoint_isolated}
