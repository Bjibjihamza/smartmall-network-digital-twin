"""Layer-2 forwarding policy (pure Python): loop safety and the path model used for expectations.

A redundant topology (Layer-2 cycles) must never be instantiated with plain MAC-learning
bridges: broadcast frames would loop and storm. The policy says how loops are broken and
therefore which links carry traffic, which in turn decides the ground-truth expectations.

Modes
  tree         Loop-free topology; OVSBridge standalone (MAC learning). Validated on SMALL.
               This is the ONLY mode the emulation may instantiate in Phase 1.
  static_tree  Redundant topology with an explicit set of blocked links (never forwarding).
               No reconvergence: a failure on the active tree is not repaired.
  stp, rstp    Redundant topology with OVS 802.1D STP / RSTP. ``blocked_links`` may declare
               the EXPECTED steady-state tree (a hypothesis until Phase 2 observes it).
               Failures that the control plane can see (admin down, carrier loss)
               are assumed to reconverge; a silent data-plane black hole is assumed NOT to.

Only ``tree`` is implemented in the emulation. The other modes exist so that configurations,
dry runs and offline expectations can be prepared; instantiating them is refused until their
behaviour (convergence, path selection, BPDU handling under faults) has been validated in
Phase 2.
"""

from __future__ import annotations

from . import topology as topo

MODES = ("tree", "static_tree", "stp", "rstp")
EMULATION_SUPPORTED_MODES = ("tree",)


class ForwardingError(ValueError):
    pass


class LoopSafetyError(RuntimeError):
    """Refusal to instantiate a topology whose Layer-2 loops are not safely handled."""


def normalize_forwarding(spec, policy=None):
    """Validate a forwarding policy against a topology; return a normalised descriptor.

    ``policy`` is None, a mode string, or a dict {"mode": ..., "blocked_links": [...]}.
    None means "tree", which is only valid for a loop-free topology.
    """
    if policy is None:
        policy = {"mode": "tree"}
    elif isinstance(policy, str):
        policy = {"mode": policy}
    mode = policy.get("mode")
    if mode not in MODES:
        raise ForwardingError(f"unknown forwarding mode {mode!r}; expected one of {MODES}")
    unknown = set(policy) - {"mode", "blocked_links", "description"}
    if unknown:
        raise ForwardingError(f"unknown forwarding keys {sorted(unknown)}")
    links = topo.links_by_id(spec)
    all_links = set(links)
    tree = topo.is_tree(spec)
    blocked = list(policy.get("blocked_links") or [])
    bad = [b for b in blocked if b not in links]
    if bad:
        raise ForwardingError(f"blocked_links not in topology: {bad}")
    if len(set(blocked)) != len(blocked):
        raise ForwardingError("blocked_links contains duplicates")

    if mode == "tree":
        if not tree:
            raise ForwardingError(
                f"{spec['topology_id']} has Layer-2 cycles; forwarding mode 'tree' (plain MAC-learning "
                "bridges) would create a broadcast storm. Declare static_tree, stp or rstp.")
        if blocked:
            raise ForwardingError("mode 'tree' takes no blocked_links")
    if mode == "static_tree" and not blocked:
        raise ForwardingError("mode 'static_tree' requires blocked_links")
    if blocked:
        active = all_links - set(blocked)
        if not topo.is_spanning_tree(spec, active):
            raise ForwardingError("topology links minus blocked_links must form a spanning tree "
                                  f"({len(active)} active links for {len(spec['nodes'])} nodes)")

    if mode == "tree":
        path_model = "unique_tree_path"
    elif mode == "static_tree":
        path_model = "static_forwarding_tree"
    elif blocked:
        path_model = "declared_spanning_tree_unverified"
    else:
        path_model = "undetermined"
    active_links = sorted(all_links - set(blocked), key=topo._link_sort_key) if path_model != "undetermined" else None
    return {
        "mode": mode,
        "blocked_links": sorted(blocked, key=topo._link_sort_key),
        "active_links": active_links,
        "path_model": path_model,
        "reconverges_on_detected_failure": mode in ("stp", "rstp"),
        "emulation_supported": mode in EMULATION_SUPPORTED_MODES,
        "switch_mode": {"tree": "OVSBridge standalone",
                        "static_tree": "OVSBridge standalone, blocked links held down (not implemented)",
                        "stp": "OVSBridge stp=True (not validated)",
                        "rstp": "OVS RSTP (not validated)"}[mode],
    }


def assert_emulation_safe(spec, fwd):
    """Raise LoopSafetyError unless the topology can be instantiated safely in Mininet now."""
    if fwd["mode"] not in EMULATION_SUPPORTED_MODES:
        raise LoopSafetyError(
            f"forwarding mode {fwd['mode']!r} is not validated for emulation; {spec['topology_id']} "
            "can be prepared offline (dry run) but not instantiated until Phase 2 validates loop "
            "prevention, convergence and path selection")
    if not topo.is_tree(spec):
        raise LoopSafetyError(f"{spec['topology_id']} has Layer-2 cycles; refusing to instantiate "
                              "with MAC-learning bridges")


def path_links_for(spec, fwd, source, target):
    """Pre-failure forwarding path, or None if the path model is undetermined."""
    if fwd["path_model"] == "undetermined":
        return None
    active = None if fwd["path_model"] == "unique_tree_path" else fwd["active_links"]
    return topo.path_links(spec, source, target, active)


def reachability_links(fwd, fault_type):
    """Links that may carry traffic DURING a fault (None = all surviving links).

    tree: the topology itself (all links). static_tree: the active tree only, no repair.
    stp/rstp: detected failures reconverge onto any surviving link; a silent black hole is
    not detected by the control plane, so forwarding stays on the pre-failure tree
    (hypothesis to verify in Phase 2; None/undetermined if no tree was declared).
    """
    if fwd["mode"] == "tree":
        return None
    if fwd["mode"] == "static_tree":
        return set(fwd["active_links"])
    if fault_type == "SWITCH_BLACKHOLE":
        return set(fwd["active_links"]) if fwd["active_links"] is not None else "undetermined"
    return None
