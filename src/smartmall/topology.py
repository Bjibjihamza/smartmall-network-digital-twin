"""Topology helpers (pure Python, no Mininet): validation, naming, inventory, reachability, paths.

Everything here is derived from the topology JSON alone, so it works for any supported
topology (SMALL, MEDIUM, LARGE, ...). Nothing in this module names a specific node or link.
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path

SUPPORTED_NODE_TYPES = ("switch", "host")
MAX_BANDWIDTH_MBPS = 1000.0     # Mininet TCIntf ignores (does not apply) rates above 1000 Mb/s
HOST_SUBNET = "10.42.0."        # host i (1-based, file order) gets HOST_SUBNET + (10 + i) /24
MAX_HOSTS = 244                 # 10.42.0.11 .. 10.42.0.254


class TopologyError(ValueError):
    """A topology JSON is malformed or uses a construct the emulation does not support."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


class PathUndetermined(ValueError):
    """The forwarding path between two nodes is not unique (redundant topology, no active tree)."""


def load_spec(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def load_topology(path):
    """Load and validate a topology JSON; raises TopologyError."""
    spec = load_spec(path)
    validate_spec(spec)
    return spec


def node_types(spec):
    return {n["id"]: n["type"] for n in spec["nodes"]}


def hosts(spec):
    return sorted(n["id"] for n in spec["nodes"] if n["type"] == "host")


def switches(spec):
    return sorted(n["id"] for n in spec["nodes"] if n["type"] == "switch")


def host_pairs(spec):
    """Canonical probe pairs: unordered, lexicographically sorted (source < target)."""
    return list(itertools.combinations(hosts(spec), 2))


def canonical_pair(a, b):
    return (a, b) if a < b else (b, a)


def links_by_id(spec):
    return {link["id"]: link for link in spec["links"]}


def incident_links(spec, node_id):
    return sorted(l["id"] for l in spec["links"] if node_id in (l["source"], l["target"]))


def access_switch(spec, host_id):
    """The switch a (single-homed) host is attached to."""
    for link in spec["links"]:
        if host_id in (link["source"], link["target"]):
            return link["target"] if link["source"] == host_id else link["source"]
    raise TopologyError([f"host {host_id} has no link"])


# ------------------------------------------------------------------ validation
def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def validate_spec(spec):
    """Check that a topology is well formed and supported; return a structural summary.

    Raises TopologyError listing every problem found. Supported topologies: switches and
    hosts only, unique IDs, no self-loops or parallel links, positive bandwidth <= 1000 Mb/s,
    non-negative delay, every host single-homed on a switch, connected graph.
    Cycles are allowed here (redundant topologies); whether they may be emulated is a
    forwarding-policy decision (see smartmall.forwarding).
    """
    problems = []
    if not isinstance(spec, dict):
        raise TopologyError(["topology must be a JSON object"])
    if not isinstance(spec.get("topology_id"), str) or not spec.get("topology_id"):
        problems.append("missing topology_id")
    nodes, links = spec.get("nodes"), spec.get("links")
    if not isinstance(nodes, list) or not nodes:
        problems.append("nodes must be a non-empty list")
        nodes = []
    if not isinstance(links, list):
        problems.append("links must be a list")
        links = []
    if problems:
        raise TopologyError(problems)

    types = {}
    for node in nodes:
        nid = node.get("id") if isinstance(node, dict) else None
        if not isinstance(nid, str) or not nid:
            problems.append(f"node without a valid id: {node!r}")
            continue
        if nid in types:
            problems.append(f"duplicate node id {nid}")
            continue
        if node.get("type") not in SUPPORTED_NODE_TYPES:
            problems.append(f"node {nid}: unsupported type {node.get('type')!r}")
        types[nid] = node.get("type")

    link_ids, pairs = set(), set()
    degree = {nid: 0 for nid in types}
    for link in links:
        lid = link.get("id") if isinstance(link, dict) else None
        if not isinstance(lid, str) or not lid:
            problems.append(f"link without a valid id: {link!r}")
            continue
        if lid in link_ids:
            problems.append(f"duplicate link id {lid}")
            continue
        link_ids.add(lid)
        a, b = link.get("source"), link.get("target")
        if a not in types or b not in types:
            problems.append(f"{lid}: unknown endpoint ({a!r}, {b!r})")
            continue
        if a == b:
            problems.append(f"{lid}: self-loop on {a}")
            continue
        pair = frozenset((a, b))
        if pair in pairs:
            problems.append(f"{lid}: parallel link between {a} and {b} (not supported)")
            continue
        pairs.add(pair)
        if types[a] == "host" and types[b] == "host":
            problems.append(f"{lid}: host-to-host link ({a}, {b}) not supported")
        bw, delay = link.get("bandwidth_mbps"), link.get("delay_ms")
        if not _number(bw) or not 0 < bw <= MAX_BANDWIDTH_MBPS:
            problems.append(f"{lid}: bandwidth_mbps must be a number in (0, {MAX_BANDWIDTH_MBPS:g}], got {bw!r}")
        if not _number(delay) or delay < 0:
            problems.append(f"{lid}: delay_ms must be a non-negative number, got {delay!r}")
        degree[a] += 1
        degree[b] += 1

    host_ids = [n for n, t in types.items() if t == "host"]
    for h in host_ids:
        if degree[h] != 1:
            problems.append(f"host {h} must have exactly one link (single-homed), has {degree[h]}")
    if len(host_ids) < 2:
        problems.append("at least two hosts are required")
    if len(host_ids) > MAX_HOSTS:
        problems.append(f"{len(host_ids)} hosts exceed the {MAX_HOSTS}-host address plan")
    if problems:
        raise TopologyError(problems)

    comp = _components(spec)
    if len(set(comp.values())) != 1:
        raise TopologyError(["topology graph is not connected"])
    return summary(spec)


def summary(spec):
    n_nodes, n_links = len(spec["nodes"]), len(spec["links"])
    bridge_set = bridges(spec)
    return {
        "topology_id": spec["topology_id"], "family": spec.get("family"),
        "nodes": n_nodes, "switches": len(switches(spec)), "hosts": len(hosts(spec)),
        "links": n_links, "interfaces": 2 * n_links, "host_pairs": len(host_pairs(spec)),
        "is_tree": is_tree(spec), "independent_cycles": n_links - n_nodes + 1,
        "bridge_links": sorted(bridge_set, key=_link_sort_key),
        "redundant_links": sorted((l["id"] for l in spec["links"] if l["id"] not in bridge_set),
                                  key=_link_sort_key),
    }


def _link_sort_key(link_id):
    digits = "".join(ch for ch in link_id if ch.isdigit())
    return (int(digits) if digits else 0, link_id)


# ------------------------------------------------------------------ Mininet naming / inventory
def mininet_names(spec):
    """Stable component -> Mininet name map: switches s1.., hosts h1.., in file order."""
    names, n_switch, n_host = {}, 0, 0
    for node in spec["nodes"]:
        if node["type"] == "switch":
            n_switch += 1
            names[node["id"]] = f"s{n_switch}"
        else:
            n_host += 1
            names[node["id"]] = f"h{n_host}"
    return names


def host_addresses(spec):
    """host_id -> (mininet_name, 'ip/24'), hosts numbered in file order."""
    names = mininet_names(spec)
    out, index = {}, 0
    for node in spec["nodes"]:
        if node["type"] == "host":
            index += 1
            out[node["id"]] = (names[node["id"]], f"{HOST_SUBNET}{10 + index}/24")
    return out


def interface_inventory(spec):
    """Predicted interface map, two rows per link (source end first), in link order.

    Mirrors Mininet's Topo.addPort numbering (switch ports start at 1, host ports at 0,
    incremented per node in link order), so names are '<mininet-name>-eth<port>'. The
    runner compares this prediction with the interfaces Mininet actually created.
    """
    names = mininet_names(spec)
    types = node_types(spec)
    used = {}
    rows = []
    for link in spec["links"]:
        for node_id, peer_id in ((link["source"], link["target"]), (link["target"], link["source"])):
            base = 1 if types[node_id] == "switch" else 0
            port = used.get(node_id, 0) + base
            used[node_id] = used.get(node_id, 0) + 1
            rows.append({"link_id": link["id"], "node_id": node_id, "peer_node_id": peer_id,
                         "node_name": names[node_id], "interface_name": f"{names[node_id]}-eth{port}"})
    return rows


# ------------------------------------------------------------------ reachability
def _components(spec, failed_links=(), failed_nodes=(), active_links=None):
    failed_links = set(failed_links)
    failed_nodes = set(failed_nodes)
    parent = {n["id"]: n["id"] for n in spec["nodes"] if n["id"] not in failed_nodes}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for link in spec["links"]:
        if link["id"] in failed_links:
            continue
        if active_links is not None and link["id"] not in active_links:
            continue
        a, b = link["source"], link["target"]
        if a in failed_nodes or b in failed_nodes:
            continue
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    return {node: find(node) for node in parent}


def reachable_pairs(spec, failed_links=(), failed_nodes=(), pairs=None, active_links=None):
    """Set of host pairs (sorted tuples) with a working path.

    ``pairs`` restricts the pair universe (default: all host pairs); ``active_links``
    restricts the links that may carry traffic (default: all links).
    """
    comp = _components(spec, failed_links, failed_nodes, active_links)
    out = set()
    for a, b in (host_pairs(spec) if pairs is None else pairs):
        if a in comp and b in comp and comp[a] == comp[b]:
            out.add((a, b))
    return out


def disrupted_pairs(spec, failed_links=(), failed_nodes=(), pairs=None, active_links=None):
    universe = set(host_pairs(spec) if pairs is None else pairs)
    return universe - reachable_pairs(spec, failed_links, failed_nodes, universe, active_links)


def bridges(spec):
    """Links whose removal disconnects the graph (critical links)."""
    base = len(set(_components(spec).values()))
    return {l["id"] for l in spec["links"]
            if len(set(_components(spec, failed_links=[l["id"]]).values())) > base}


def is_forest(spec, link_ids):
    """True if the given links contain no cycle."""
    link_ids = set(link_ids) & set(links_by_id(spec))
    comp = _components(spec, active_links=link_ids)
    return len(link_ids) == len(spec["nodes"]) - len(set(comp.values()))


def is_spanning_tree(spec, link_ids):
    link_ids = set(link_ids)
    comp = _components(spec, active_links=link_ids)
    return len(link_ids) == len(spec["nodes"]) - 1 and len(set(comp.values())) == 1


# ------------------------------------------------------------------ paths
def path_links(spec, source, target, active_links=None):
    """Link IDs on the unique path between two nodes, in order; None if no path.

    The path is unique only on a loop-free link set. Without ``active_links`` the whole
    topology must be a tree (SMALL); for a redundant topology pass the active forwarding
    tree (see smartmall.forwarding), otherwise PathUndetermined is raised.
    """
    if active_links is None:
        if not is_tree(spec):
            raise PathUndetermined("redundant topology: the forwarding path is not unique; "
                                   "an active forwarding tree is required")
        usable = spec["links"]
    else:
        active_links = set(active_links)
        if not is_forest(spec, active_links):
            raise PathUndetermined("active link set contains a cycle")
        usable = [l for l in spec["links"] if l["id"] in active_links]
    adjacency = {}
    for link in usable:
        adjacency.setdefault(link["source"], []).append((link["target"], link["id"]))
        adjacency.setdefault(link["target"], []).append((link["source"], link["id"]))
    stack = [(source, [])]
    seen = {source}
    while stack:
        node, path = stack.pop()
        if node == target:
            return path
        for neighbour, link_id in adjacency.get(node, []):
            if neighbour not in seen:
                seen.add(neighbour)
                stack.append((neighbour, path + [link_id]))
    return None


def path_nodes(spec, source, target, active_links=None):
    """Nodes on the path (endpoints included), in order; None if no path."""
    links = path_links(spec, source, target, active_links)
    if links is None:
        return None
    by_id = links_by_id(spec)
    nodes = [source]
    for lid in links:
        link = by_id[lid]
        nodes.append(link["target"] if link["source"] == nodes[-1] else link["source"])
    return nodes


def is_tree(spec):
    nodes = [n["id"] for n in spec["nodes"]]
    comp = _components(spec)
    return len(spec["links"]) == len(nodes) - 1 and len(set(comp.values())) == 1
