"""Layer-2 loop protection for redundant topologies (pure Python, no Mininet import).

LARGE Phase 2. A topology with Layer-2 cycles is instantiated only with OVS RSTP
(IEEE 802.1w as implemented by Open vSwitch) on every bridge. This module holds the parts
that can be tested without Mininet:

  * the RSTP configuration applied to every bridge and port (deterministic: explicit bridge
    priorities and system IDs, path costs from the declared link bandwidth, admin-edge on
    host-facing ports only);
  * a parser for ``ovs-appctl rstp/show`` (the live state of ovs-vswitchd);
  * reconstruction of the OBSERVED forwarding tree from per-port roles and states
    (root bridge, forwarding / blocked / down links, components, stability);
  * the storm detector used by the bring-up watchdog (per-interface packet rate);
  * a path walker over the bridges' MAC learning tables (``ovs-appctl fdb/show``), which
    measures the actual host-to-host forwarding path.

Nothing here assumes which tree OVS will select. The tree is measured and then compared with
any declared expectation (see ``compare_trees``).
"""

from __future__ import annotations

import re

from . import topology as topo

DEFAULT_PRIORITY = 32768
PRIORITY_STEP = 4096                    # 802.1w: bridge priority in steps of 4096 (0..61440)
FORWARDING_ROLES = ("Root", "Designated")
BLOCKING_ROLES = ("Alternate", "Backup")
STABLE_STATES = ("Forwarding", "Discarding", "Disabled")

# Bring-up watchdog: a quiescent RSTP network carries ~0.5 BPDU/s per port plus a few
# IPv6/ARP frames. A Layer-2 loop multiplies frames at line rate (>10^5 pkt/s per veth).
# Generated traffic in this project is at most 80 Mb/s of 1200-byte datagrams (~8.3 kpkt/s).
DEFAULT_MAX_PPS = 30000.0


class L2SafetyError(RuntimeError):
    """Loop protection could not be established or verified; the network must be torn down."""


# --------------------------------------------------------------------------- configuration
def rstp_address(index):
    """Deterministic, locally administered RSTP system ID for the switch with 1-based index."""
    if not 1 <= index <= 0xFFFF:
        raise ValueError("switch index out of range")
    return "02:00:00:00:{:02x}:{:02x}".format(index >> 8, index & 0xFF)


def path_cost(bandwidth_mbps):
    """IEEE 802.1D-2004 recommended port path cost (20 Tb/s / link speed), from the DECLARED speed.

    veth interfaces report a fixed speed unrelated to the emulated link, so the cost is set
    explicitly from the topology instead of being derived by OVS from the driver.
    """
    bw = float(bandwidth_mbps)
    if bw <= 0:
        raise ValueError("bandwidth must be positive")
    return max(1, min(200000000, int(round(20000000.0 / bw))))


def validate_priorities(spec, priorities):
    """Return {switch_id: priority} for every switch (default 32768), validating overrides."""
    switches = topo.switches(spec)
    priorities = dict(priorities or {})
    bad = sorted(set(priorities) - set(switches))
    if bad:
        raise ValueError(f"bridge_priorities for unknown switches: {bad}")
    out = {}
    for sw in switches:
        value = priorities.get(sw, DEFAULT_PRIORITY)
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 61440 \
                or value % PRIORITY_STEP:
            raise ValueError(f"bridge priority for {sw} must be a multiple of {PRIORITY_STEP} "
                             f"in 0..61440 (got {value!r})")
        out[sw] = value
    return out


def bridge_config(spec, priorities=None):
    """Per-bridge RSTP settings keyed by component ID, plus the expected root by 802.1w rules.

    The root is the lowest (priority, system ID). With explicit system IDs this is decided by
    the configuration, but it is still verified against ovs-vswitchd after start-up.
    """
    names = topo.mininet_names(spec)
    prio = validate_priorities(spec, priorities)
    cfg = {}
    for sw in topo.switches(spec):
        index = int(names[sw][1:])
        cfg[sw] = {"mininet_name": names[sw], "priority": prio[sw], "address": rstp_address(index)}
    expected_root = min(cfg, key=lambda s: (cfg[s]["priority"], cfg[s]["address"]))
    return cfg, expected_root


def port_config(spec):
    """Per switch-interface RSTP port settings keyed by interface name.

    Host-facing ports are admin-edge (they never receive BPDUs; edge ports forward at once).
    Switch-to-switch ports are explicitly non-edge with auto-edge disabled, so a port facing
    another bridge can never be promoted to edge by a missed BPDU.
    """
    nodes = {n["id"]: n for n in spec["nodes"]}
    links = topo.links_by_id(spec)
    out = {}
    for port in topo.interface_inventory(spec):
        if nodes[port["node_id"]]["type"] != "switch":
            continue
        host_facing = nodes[port["peer_node_id"]]["type"] == "host"
        out[port["interface_name"]] = {
            "link_id": port["link_id"], "node_id": port["node_id"],
            "admin_edge": host_facing, "auto_edge": False,
            "path_cost": path_cost(links[port["link_id"]]["bandwidth_mbps"]),
        }
    return out


# --------------------------------------------------------------------------- rstp/show parser
_BRIDGE_HDR = re.compile(r"^---- (\S+) ----\s*$")
_KV = re.compile(r"^\s+(stp-priority|stp-system-id|stp-hello-time|stp-max-age|stp-fwd-delay)\s+(\S+)")
_PORT_ROW = re.compile(r"^\s+(\S+)\s+(Root|Designated|Alternate|Backup|Disabled)\s+"
                       r"(Discarding|Learning|Forwarding|Disabled)\s+(\d+)\s+(\d+)\.(\d+)\s*$")


def parse_rstp_show(text):
    """Parse ``ovs-appctl rstp/show`` (all bridges) into {bridge_name: {...}}.

    Each bridge: root {priority, system_id}, bridge {priority, system_id, hello/max-age/fwd-delay},
    is_root, ports {ifname: {role, state, cost, port_priority, port_number}}.
    Raises ValueError on a line it cannot interpret inside a port table (format drift).
    """
    bridges = {}
    cur = section = None
    in_table = False
    for raw in text.splitlines():
        line = raw.rstrip()
        m = _BRIDGE_HDR.match(line)
        if m:
            cur = {"root": {}, "bridge": {}, "is_root": False, "ports": {}}
            bridges[m.group(1)] = cur
            section, in_table = None, False
            continue
        if cur is None or not line.strip():
            continue
        s = line.strip()
        if s == "Root ID:":
            section, in_table = "root", False
        elif s == "Bridge ID:":
            section, in_table = "bridge", False
        elif s == "This bridge is the root":
            cur["is_root"] = True
        elif s.startswith("Interface") and "Role" in s:
            in_table = True
        elif s.startswith("----------"):
            continue
        elif in_table:
            pm = _PORT_ROW.match(line)
            if not pm:
                raise ValueError(f"unparsable rstp/show port row: {line!r}")
            cur["ports"][pm.group(1)] = {"role": pm.group(2), "state": pm.group(3),
                                          "cost": int(pm.group(4)),
                                          "port_priority": int(pm.group(5)),
                                          "port_number": int(pm.group(6))}
        else:
            km = _KV.match(line)
            if km and section:
                key, value = km.group(1), km.group(2)
                if key == "stp-priority":
                    cur[section]["priority"] = int(value)
                elif key == "stp-system-id":
                    cur[section]["system_id"] = value.lower()
                else:
                    cur[section][key.replace("stp-", "").replace("-", "_")] = value
    for name, b in bridges.items():
        if "priority" not in b["bridge"] or "system_id" not in b["bridge"]:
            raise ValueError(f"rstp/show for {name} lacks a Bridge ID")
    return bridges


# --------------------------------------------------------------------------- observed tree
def _port_forwarding(p):
    return p is not None and p["state"] == "Forwarding" and p["role"] in FORWARDING_ROLES


def observe_tree(spec, rstp, names=None):
    """Reconstruct the observed forwarding topology from parsed rstp/show output.

    Returns a dict with:
      bridges_reporting / bridges_missing: which Mininet bridges appear in the RSTP output;
      root_bridges: component IDs whose output says "This bridge is the root";
      root_ids_seen: distinct (priority, system_id) roots reported (1 when all agree);
      links: {link_id: {"status": forwarding|blocked|down|transitional, "ends": {...}}};
      active_links, blocked_links, down_links, transitional_links (sorted);
      components: connected components (node IDs) over FORWARDING links only;
      spanning_tree: active links form a spanning tree of all nodes;
      stable: no Learning/transitional port, exactly one agreed root, spanning tree.
    A link is 'blocked' when one end is Alternate/Backup+Discarding and the other end is
    Designated+Forwarding: a healthy redundant link held in standby, NOT a disconnection.
    """
    names = names or topo.mininet_names(spec)
    by_mn = {v: k for k, v in names.items()}
    switch_ids = topo.switches(spec)
    reporting = sorted(by_mn[b] for b in rstp if b in by_mn)
    missing = sorted(set(switch_ids) - set(reporting))
    port_state = {}
    for bname, b in rstp.items():
        for ifname, p in b["ports"].items():
            port_state[ifname] = p
    roots = sorted(by_mn[b] for b, v in rstp.items() if v["is_root"] and b in by_mn)
    root_ids = sorted({(v["root"].get("priority"), v["root"].get("system_id")) for v in rstp.values()},
                      key=str)
    nodes = {n["id"]: n for n in spec["nodes"]}
    links = {}
    inv = topo.interface_inventory(spec)
    ends_by_link = {}
    for port in inv:
        ends_by_link.setdefault(port["link_id"], []).append(port)
    for link in spec["links"]:
        ends = {}
        statuses = []
        for port in ends_by_link[link["id"]]:
            if nodes[port["node_id"]]["type"] != "switch":
                continue
            p = port_state.get(port["interface_name"])
            ends[port["node_id"]] = ({"interface": port["interface_name"], "role": p["role"],
                                      "state": p["state"]} if p else
                                     {"interface": port["interface_name"], "role": None, "state": None})
            statuses.append(p)
        if any(p is None for p in statuses):
            status = "transitional"           # bridge/port missing from RSTP output
        elif any(p["role"] == "Disabled" or p["state"] == "Disabled" for p in statuses):
            status = "down"
        elif all(_port_forwarding(p) for p in statuses):
            status = "forwarding"
        elif len(statuses) == 2 and sorted(
                ("fwd" if _port_forwarding(p) else
                 "blk" if p["role"] in BLOCKING_ROLES and p["state"] == "Discarding" else "x")
                for p in statuses) == ["blk", "fwd"]:
            status = "blocked"
        else:
            status = "transitional"
        links[link["id"]] = {"status": status, "ends": ends}
    by_status = {s: sorted((l for l, v in links.items() if v["status"] == s), key=topo._link_sort_key)
                 for s in ("forwarding", "blocked", "down", "transitional")}
    active = by_status["forwarding"]
    comps = _components(spec, active)
    spanning = topo.is_spanning_tree(spec, active)
    learning = sorted(i for i, p in port_state.items() if p["state"] == "Learning")
    stable = (not missing and not by_status["transitional"] and not learning
              and len(roots) == 1 and len(root_ids) == 1 and spanning)
    return {
        "bridges_reporting": reporting, "bridges_missing": missing,
        "root_bridges": roots,
        "root_ids_seen": [{"priority": p, "system_id": s} for p, s in root_ids],
        "links": links,
        "active_links": active, "blocked_links": by_status["blocked"],
        "down_links": by_status["down"], "transitional_links": by_status["transitional"],
        "learning_ports": learning,
        "components": comps, "spanning_tree": spanning, "stable": stable,
    }


def _components(spec, active_links):
    adj = {n["id"]: set() for n in spec["nodes"]}
    links = topo.links_by_id(spec)
    for lid in active_links:
        a, b = links[lid]["source"], links[lid]["target"]
        adj[a].add(b)
        adj[b].add(a)
    seen, comps = set(), []
    for n in (x["id"] for x in spec["nodes"]):
        if n in seen:
            continue
        stack, comp = [n], []
        seen.add(n)
        while stack:
            x = stack.pop()
            comp.append(x)
            for y in adj[x]:
                if y not in seen:
                    seen.add(y)
                    stack.append(y)
        comps.append(sorted(comp))
    return comps


def tree_signature(observed):
    """Hashable summary used to detect tree changes between polls."""
    return (tuple(observed["root_bridges"]), tuple(observed["active_links"]),
            tuple(observed["blocked_links"]), tuple(observed["down_links"]),
            tuple(observed["transitional_links"]))


def compare_trees(spec, observed, declared_blocked=None, declared_root=None):
    """Compare the measured tree with a declared expectation (differences are findings, not errors)."""
    all_links = [l["id"] for l in spec["links"]]
    declared_blocked = sorted(declared_blocked or [], key=topo._link_sort_key)
    declared_active = sorted(set(all_links) - set(declared_blocked), key=topo._link_sort_key)
    obs_b = set(observed["blocked_links"])
    dec_b = set(declared_blocked)
    return {
        "declared_root": declared_root,
        "observed_root": observed["root_bridges"][0] if len(observed["root_bridges"]) == 1 else None,
        "root_matches": (declared_root is None or observed["root_bridges"] == [declared_root]),
        "declared_blocked_links": declared_blocked,
        "observed_blocked_links": observed["blocked_links"],
        "blocked_only_in_declared": sorted(dec_b - obs_b, key=topo._link_sort_key),
        "blocked_only_in_observed": sorted(obs_b - dec_b, key=topo._link_sort_key),
        "active_set_matches": observed["active_links"] == declared_active,
    }


def forwarding_signature(observed_or_change):
    """What decides where frames go: root, forwarding links, down links.

    Ports still waiting for the forward-delay timer (transitional links facing an Alternate
    port, which carry no traffic) and the blocked set are deliberately excluded, so a timer
    completing after a restore is not counted as a forwarding change.
    """
    o = observed_or_change
    root = o.get("root_bridges", o.get("root"))
    active = o.get("active_links", o.get("active"))
    down = o.get("down_links", o.get("down"))
    return (tuple(root or ()), tuple(active or ()), tuple(down or ()))


def tree_per_window(changes, windows):
    """Forwarding signatures in effect during each window, from a timeline of changes.

    changes: chronological [{"t": unix, "root", "active", "down", ...}] (first entry = state at
    the start of monitoring); windows: [{"window_id", "start_unix", "end_unix"}].
    Returns {window_id: [signature, ...]} (one entry = constant during the window).
    """
    out = {}
    for w in windows:
        before = [c for c in changes if c["t"] <= w["start_unix"]]
        inside = [c for c in changes if w["start_unix"] < c["t"] <= w["end_unix"]]
        sigs = []
        for c in (before[-1:] + inside):
            s = forwarding_signature(c)
            if not sigs or sigs[-1] != s:
                sigs.append(s)
        out[w["window_id"]] = sigs
    return out


def predict_tree(spec, priorities=None, failed_links=(), failed_nodes=()):
    """Offline prediction of the RSTP steady-state tree (802.1D-2004 priority vectors).

    Each connected group of surviving bridges elects the lowest bridge ID (priority, system
    ID from ``rstp_address``) as root. Every other bridge picks as root port the port with the
    lowest (root path cost, designated bridge ID, designated port ID); port IDs only matter
    for parallel links (absent in the project topologies; ties then fall to link order).
    Port costs come from the declared bandwidth (``path_cost``), as configured by RSTPBridge.

    A PREDICTION: it must be validated against measured trees (LARGE Phase 4A did so for
    every tree measured in Phases 2 and 3) before being used for expectations.
    Returns {"roots": [...], "active_links": [...], "blocked_links": [...], "down_links": [...]}.
    """
    cfg, _ = bridge_config(spec, priorities)
    bid = {s: (c["priority"], c["address"]) for s, c in cfg.items()}
    links = topo.links_by_id(spec)
    failed_links, failed_nodes = set(failed_links), set(failed_nodes)
    types = topo.node_types(spec)
    down = sorted((l for l, v in links.items() if l in failed_links
                   or v["source"] in failed_nodes or v["target"] in failed_nodes), key=topo._link_sort_key)
    alive = [s for s in bid if s not in failed_nodes]
    sw_links = [l for l, v in links.items() if l not in down
                and types[v["source"]] == "switch" and types[v["target"]] == "switch"]
    adj = {s: [] for s in alive}
    for l in sw_links:
        a, b = links[l]["source"], links[l]["target"]
        adj[a].append((b, l))
        adj[b].append((a, l))
    # components of surviving bridges
    comp_of, comps = {}, []
    for s in sorted(alive, key=lambda x: bid[x]):
        if s in comp_of:
            continue
        stack, comp = [s], []
        comp_of[s] = len(comps)
        while stack:
            x = stack.pop()
            comp.append(x)
            for y, _ in adj[x]:
                if y not in comp_of:
                    comp_of[y] = len(comps)
                    stack.append(y)
        comps.append(comp)
    roots = [min(c, key=lambda x: bid[x]) for c in comps]
    order = {l["id"]: i for i, l in enumerate(spec["links"])}
    best = {}                      # bridge -> (root path cost, designated bridge id, link order, via link)
    for r in roots:
        best[r] = (0, bid[r], -1, None)
    changed = True
    while changed:                 # Bellman-Ford on priority vectors (small graphs)
        changed = False
        for s in alive:
            if s in roots:
                continue
            cand = []
            for nb, l in adj[s]:
                if nb not in best:
                    continue
                cost = best[nb][0] + path_cost(links[l]["bandwidth_mbps"])
                cand.append((cost, bid[nb], order[l], l))
            if cand:
                c = min(cand)
                if best.get(s) != c:
                    best[s] = c
                    changed = True
    root_port_links = {v[3] for v in best.values() if v[3] is not None}
    host_links = [l for l, v in links.items() if l not in down
                  and (types[v["source"]] == "host" or types[v["target"]] == "host")]
    active = sorted(root_port_links | set(host_links), key=topo._link_sort_key)
    blocked = sorted(set(sw_links) - root_port_links, key=topo._link_sort_key)
    return {"roots": sorted(roots), "active_links": active, "blocked_links": blocked, "down_links": down}


# --------------------------------------------------------------------------- storm detection
def storm_check(prev, cur, dt, max_pps=DEFAULT_MAX_PPS):
    """Interfaces whose rx or tx packet rate exceeds ``max_pps`` between two counter samples.

    prev/cur: {ifname: (rx_packets, tx_packets)}. Interfaces missing from either sample are
    ignored (they are reported separately by the caller). Returns sorted
    [(ifname, rx_pps, tx_pps)] of violators.
    """
    if dt <= 0:
        return []
    bad = []
    for name, (rx1, tx1) in cur.items():
        if name not in prev:
            continue
        rx0, tx0 = prev[name]
        rx_pps = max(0, rx1 - rx0) / dt
        tx_pps = max(0, tx1 - tx0) / dt
        if rx_pps > max_pps or tx_pps > max_pps:
            bad.append((name, round(rx_pps, 1), round(tx_pps, 1)))
    return sorted(bad)


# --------------------------------------------------------------------------- fdb path walk
_FDB_ROW = re.compile(r"^\s*(\S+)\s+(\d+)\s+([0-9a-fA-F:]{17})\s+(\d+)\s*$")


def parse_fdb_show(text):
    """Parse ``ovs-appctl fdb/show BR`` into {mac: port_number_or_LOCAL}."""
    table = {}
    for line in text.splitlines():
        m = _FDB_ROW.match(line)
        if m:
            port = m.group(1)
            table[m.group(3).lower()] = int(port) if port.isdigit() else port
    return table


def fdb_path(spec, fdb, macs, source, target, ofport_names, names=None):
    """Walk the learned MAC tables from ``source``'s access switch towards ``target``.

    fdb: {bridge_mininet_name: {mac: ofport}}; macs: {host_id: mac};
    ofport_names: {bridge_mininet_name: {ofport: interface_name}} read from OVSDB (the
    OpenFlow port number is NOT assumed to equal the ethN index).
    Returns {"links": [...], "complete": bool, "reason": str|None}.
    """
    names = names or topo.mininet_names(spec)
    by_mn = {v: k for k, v in names.items()}
    inv = topo.interface_inventory(spec)
    by_if = {p["interface_name"]: p for p in inv}
    links = topo.links_by_id(spec)
    mac = macs[target].lower()
    src_access = topo.access_switch(spec, source)
    path = [next(lid for lid, l in links.items() if source in (l["source"], l["target"]))]
    node = src_access
    for _ in range(len(spec["nodes"])):
        br = names[node]
        port = fdb.get(br, {}).get(mac)
        if port is None:
            return {"links": path, "complete": False, "reason": f"{node}: no fdb entry for {target}"}
        ifname = ofport_names.get(br, {}).get(port)
        p = by_if.get(ifname) if ifname else None
        if p is None:
            return {"links": path, "complete": False, "reason": f"{node}: fdb port {port} not a topology interface"}
        path.append(p["link_id"])
        nxt = p["peer_node_id"]
        if nxt == target:
            return {"links": path, "complete": True, "reason": None}
        if by_mn.get(names[nxt]) is None or nxt not in topo.switches(spec):
            return {"links": path, "complete": False, "reason": f"reached host {nxt}, not {target}"}
        node = nxt
    return {"links": path, "complete": False, "reason": "loop in learned tables"}
