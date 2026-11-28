"""Probe-pair selection (pure Python, deterministic, documented).

Every window probes a set of host pairs with concurrent ICMP. SMALL probes all host pairs
(6). All pairs grows quadratically (LARGE: 24 hosts -> 276 concurrent pings per window), so
larger topologies may select pairs with a reproducible policy. Pairs are always canonical
(source < target, lexicographic) and returned sorted, so the same policy on the same
topology always yields the same list. No randomness is involved.

Policies
  all_pairs        every unordered host pair (default; SMALL).
  explicit         a validated list of pairs given in the configuration.
  access_coverage  topology-aware: group hosts by access switch; one probe for every pair
                   of access switches (inter-switch coverage) plus one probe inside every
                   access switch with >= 2 hosts (local coverage). Hosts inside a group are
                   used in rotation, so every host is probed. Independent of the forwarding
                   path, so it does not depend on a spanning tree that is not validated yet.
"""

from __future__ import annotations

import itertools

from . import topology as topo

POLICIES = ("all_pairs", "explicit", "access_coverage")


class ProbeError(ValueError):
    pass


def normalize_policy(policy=None):
    if policy is None:
        return {"policy": "all_pairs"}
    if isinstance(policy, str):
        policy = {"policy": policy}
    if policy.get("policy") not in POLICIES:
        raise ProbeError(f"unknown probe policy {policy.get('policy')!r}; expected one of {POLICIES}")
    unknown = set(policy) - {"policy", "pairs", "description"}
    if unknown:
        raise ProbeError(f"unknown probe-policy keys {sorted(unknown)}")
    if policy["policy"] != "explicit" and "pairs" in policy:
        raise ProbeError("'pairs' is only valid with policy 'explicit'")
    return dict(policy)


def select_probe_pairs(spec, policy=None):
    """Return (pairs, descriptor). ``pairs`` is a sorted list of canonical (a, b) tuples."""
    policy = normalize_policy(policy)
    name = policy["policy"]
    if name == "all_pairs":
        pairs = topo.host_pairs(spec)
    elif name == "explicit":
        pairs = _explicit(spec, policy.get("pairs"))
    else:
        pairs = _access_coverage(spec)
    descriptor = {"policy": name, "n_pairs": len(pairs), "n_all_host_pairs": len(topo.host_pairs(spec)),
                  "deterministic": True}
    if policy.get("description"):
        descriptor["description"] = policy["description"]
    return pairs, descriptor


def _explicit(spec, raw):
    if not raw:
        raise ProbeError("policy 'explicit' requires a non-empty 'pairs' list")
    host_set = set(topo.hosts(spec))
    out = set()
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise ProbeError(f"probe pair must have two host IDs, got {item!r}")
        a, b = item
        for h in (a, b):
            if h not in host_set:
                raise ProbeError(f"probe endpoint {h!r} is not a host of {spec['topology_id']}")
        if a == b:
            raise ProbeError(f"probe pair with identical endpoints: {a}")
        pair = topo.canonical_pair(a, b)
        if pair in out:
            raise ProbeError(f"duplicate probe pair {pair}")
        out.add(pair)
    return sorted(out)


def _access_coverage(spec):
    groups = {}
    for h in topo.hosts(spec):
        groups.setdefault(topo.access_switch(spec, h), []).append(h)
    order = sorted(groups)
    cursor = dict.fromkeys(order, 0)

    def take(group):
        members = groups[group]
        host = members[cursor[group] % len(members)]
        cursor[group] += 1
        return host

    pairs = set()
    for g1, g2 in itertools.combinations(order, 2):
        pairs.add(topo.canonical_pair(take(g1), take(g2)))
    for g in order:
        members = groups[g]
        if len(members) >= 2:
            a = take(g)
            b = take(g)
            if a == b:                       # wrapped onto the same host
                b = take(g)
            pairs.add(topo.canonical_pair(a, b))
    return sorted(pairs)


def coverage(spec, pairs, active_links=None):
    """How many probe paths traverse each link, on a loop-free link set.

    ``active_links`` is the forwarding tree for a redundant topology (None for a tree
    topology). Returns {"per_link": {link: n}, "uncovered_links": [...], "hosts_probed": n,
    "hosts_unprobed": [...]}.
    """
    per_link = {l["id"]: 0 for l in spec["links"]}
    for a, b in pairs:
        for lid in topo.path_links(spec, a, b, active_links) or []:
            per_link[lid] += 1
    probed = {h for p in pairs for h in p}
    considered = set(per_link) if active_links is None else set(active_links)
    return {"per_link": per_link,
            "uncovered_links": sorted((l for l, n in per_link.items() if n == 0 and l in considered),
                                      key=topo._link_sort_key),
            "hosts_probed": len(probed),
            "hosts_unprobed": sorted(set(topo.hosts(spec)) - probed)}
