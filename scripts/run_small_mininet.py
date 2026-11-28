#!/usr/bin/env python3
"""Run a validated SmartMall topology JSON in Mininet (Ubuntu/WSL2); default SMALL.

Usage:
    sudo /usr/bin/python3 scripts/run_small_mininet.py
    sudo /usr/bin/python3 scripts/run_small_mininet.py --cli
    sudo /usr/bin/python3 scripts/run_small_mininet.py --topology topologies/large.json   # refused (Phase 1)

This is a connectivity proof, not a complete mall LAN configuration. Topologies with
Layer-2 cycles are refused before any namespace or bridge is created: plain MAC-learning
bridges would loop, and loop prevention is validated only in LARGE Phase 2.
"""

import argparse
import sys
from pathlib import Path

from mininet.cli import CLI
from mininet.log import setLogLevel

ROOT = Path(__file__).resolve().parents[1]
TOPOLOGY_FILE = ROOT / "topologies" / "small.json"
sys.path.insert(0, str(ROOT / "src"))

from smartmall import forwarding as F  # noqa: E402
from smartmall import topology as T  # noqa: E402
from smartmall.emulation import SmartMallSmall, build_network  # noqa: E402,F401  (SmartMallSmall re-exported)


def main():
    parser = argparse.ArgumentParser(description="Emulate a SmartMall topology with Mininet")
    parser.add_argument("--topology", type=Path, default=TOPOLOGY_FILE, help="Topology JSON (default SMALL)")
    parser.add_argument("--cli", action="store_true", help="Open interactive Mininet CLI after pingall")
    args = parser.parse_args()

    spec = T.load_topology(args.topology)
    try:
        fwd = F.normalize_forwarding(spec, None)
        F.assert_emulation_safe(spec, fwd)
    except (F.ForwardingError, F.LoopSafetyError) as exc:
        raise SystemExit(f"Refusing to instantiate {spec['topology_id']}: {exc}")

    # OVSBridge is in standalone mode; only loop-free topologies get this far.
    topo, net = build_network(spec, fwd)
    print(f"\nSmartMall topology: {spec['topology_id']}")
    print("\nMininet component mapping:")
    for original, mapped in topo.component_to_mininet.items():
        address = topo.host_addresses.get(original)
        suffix = f"  {address[1]}" if address else ""
        print(f"  {original:16s} -> {mapped}{suffix}")

    try:
        net.start()
        print("\n*** Testing host-to-host reachability")
        loss = net.pingAll()
        print(f"\n*** Ping loss: {loss:.1f}%")
        if args.cli:
            print("*** Interactive Mininet CLI (type 'exit' to stop)")
            CLI(net)
        elif loss != 0:
            raise SystemExit("Ping test failed: inspect the Mininet output above.")
    finally:
        net.stop()


if __name__ == "__main__":
    setLogLevel("info")
    main()
