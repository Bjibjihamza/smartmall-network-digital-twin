"""Mininet-specific emulation helpers (imported ONLY on Ubuntu/WSL2 with Mininet).

SmartMallTopo builds any validated topology JSON (smartmall.topology.validate_spec) with
the stable naming of smartmall.topology.mininet_names (switches s1.., hosts h1.., file
order) and per-link TCLink bandwidth/delay. It was generalised from the SMALL-only
SmartMallSmall (moved from scripts/run_small_mininet.py); for SMALL it adds the same nodes
and links in the same order, so names, addresses and interface numbering are unchanged.
SmartMallSmall remains as an alias.

Building the Topo object is harmless (pure description). Creating the Mininet network is
not: build_network() first checks the forwarding policy (smartmall.forwarding) and refuses
topologies with Layer-2 cycles until loop prevention has been validated (Phase 2).
Never import this module from offline tools or unit tests that must run without Mininet.
"""

import json

from mininet.topo import Topo

from . import forwarding as F
from . import topology as T


class SmartMallTopo(Topo):
    """Translate component IDs to Mininet-safe switch and host names."""

    def build(self, spec):
        T.validate_spec(spec)
        self.component_to_mininet = T.mininet_names(spec)
        self.host_addresses = T.host_addresses(spec)
        for component in spec["nodes"]:
            node_name = self.component_to_mininet[component["id"]]
            if component["type"] == "switch":
                self.addSwitch(node_name)
            else:
                self.addHost(node_name, ip=self.host_addresses[component["id"]][1])
        for link in spec["links"]:
            self.addLink(
                self.component_to_mininet[link["source"]],
                self.component_to_mininet[link["target"]],
                bw=float(link["bandwidth_mbps"]),
                delay=f"{float(link['delay_ms']):g}ms",
            )


SmartMallSmall = SmartMallTopo      # backward-compatible name (SMALL scripts)


def build_network(spec, forwarding=None):
    """Return (topo, net) for a topology, after the loop-safety check. net is not started."""
    from mininet.link import TCLink
    from mininet.net import Mininet
    from mininet.node import OVSBridge
    fwd = forwarding if isinstance(forwarding, dict) and "path_model" in forwarding         else F.normalize_forwarding(spec, forwarding)
    F.assert_emulation_safe(spec, fwd)          # raises BEFORE any namespace or bridge exists
    topo = SmartMallTopo(spec=spec)
    net = Mininet(topo=topo, controller=None, switch=OVSBridge, link=TCLink)
    return topo, net


def read_interface(net, node_name, interface_name):
    """Read Linux kernel interface flags and counters in the proper namespace."""
    node = net.get(node_name)
    output = node.cmd(f"ip -j -s link show dev {interface_name}")
    try:
        rows = json.loads(output)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            f"Could not read interface {node_name}/{interface_name} with iproute2: "
            f"{output.strip()}"
        ) from exc
    if len(rows) != 1:
        raise RuntimeError(f"Unexpected interface data for {node_name}/{interface_name}: {output}")

    entry = rows[0]
    statistics = entry.get("stats64") or entry.get("stats")
    if not statistics or "rx" not in statistics or "tx" not in statistics:
        raise RuntimeError(f"Missing interface counters for {node_name}/{interface_name}")

    flags = entry.get("flags", [])
    rx = statistics["rx"]
    tx = statistics["tx"]
    return {
        "admin_up": int("UP" in flags),
        "operstate": entry.get("operstate", "UNKNOWN"),
        "rx_bytes": rx.get("bytes", ""),
        "rx_packets": rx.get("packets", ""),
        "rx_errors": rx.get("errors", ""),
        "rx_dropped": rx.get("dropped", ""),
        "tx_bytes": tx.get("bytes", ""),
        "tx_packets": tx.get("packets", ""),
        "tx_errors": tx.get("errors", ""),
        "tx_dropped": tx.get("dropped", ""),
    }


def map_interfaces(net, spec, names):
    """Find each JSON link's TWO actual Mininet interfaces by endpoints."""
    mapping = []
    for link_spec in spec["links"]:
        source_id = link_spec["source"]
        target_id = link_spec["target"]
        source_mn = names[source_id]
        target_mn = names[target_id]
        matching = [
            link for link in net.links
            if {link.intf1.node.name, link.intf2.node.name} == {source_mn, target_mn}
        ]
        if len(matching) != 1:
            raise RuntimeError(
                f"Expected one Mininet link for {link_spec['id']} "
                f"({source_mn}-{target_mn}), found {len(matching)}"
            )
        link = matching[0]
        for interface in (link.intf1, link.intf2):
            node_name = interface.node.name
            if node_name == source_mn:
                node_id, peer_id = source_id, target_id
            else:
                node_id, peer_id = target_id, source_id
            mapping.append({
                "link_id": link_spec["id"],
                "node_id": node_id,
                "peer_node_id": peer_id,
                "node_name": node_name,
                "interface_name": interface.name,
            })
    return mapping
