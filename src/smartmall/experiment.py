"""Experiment configuration (pure Python): one validated plan for any supported topology.

The runner (scripts/run_small_scenario.py), the campaign runner and the dry runs all go
through ``build_plan``, so topology, traffic endpoints, fault target, protocol timing, probe
policy and forwarding policy are validated in one place against the SELECTED topology.

Compatibility: the validated SMALL protocol (small_scenario_v2) is reproduced exactly when
the topology is small_v1, probing is all_pairs and forwarding is tree. The only
topology-specific values are the frozen defaults in ``TOPOLOGY_DEFAULTS``, which let the
existing SMALL configurations and commands run unchanged.
"""

from __future__ import annotations

from pathlib import Path

from . import forwarding as F
from . import probes as P
from . import scenarios as S
from . import topology as topo

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_TOPOLOGY = "topologies/small.json"

# Frozen defaults of validated configurations (data, not logic). SMALL campaigns B-D used
# the background flow PC-SHOP -> SRV-LOCAL without naming it in their configs.
TOPOLOGY_DEFAULTS = {
    "small_v1": {"flow_source": "PC-SHOP", "flow_target": "SRV-LOCAL"},
}

PROTOCOL_DEFAULTS = {"rounds": 3, "window_s": 4.0, "packets": 3, "ping_interval": 0.2,
                     "ping_wait": 2.0, "warmup_s": 2.0, "settle_s": 1.0,
                     "transient_grace_windows": 0}
MAX_LOAD_MBPS = 80


class ConfigError(ValueError):
    pass


def topology_path(path=None):
    p = Path(path or DEFAULT_TOPOLOGY)
    return p if p.is_absolute() else REPO_ROOT / p


def relative(path):
    try:
        return Path(path).resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return Path(path).as_posix()


def resolve_flow(spec, source=None, target=None, load_mbps=0):
    """Background-flow endpoints: explicit, else the frozen topology default, else none."""
    if source is None and target is None:
        default = TOPOLOGY_DEFAULTS.get(spec["topology_id"], {})
        source, target = default.get("flow_source"), default.get("flow_target")
    if source is None and target is None:
        if load_mbps > 0:
            raise ConfigError(f"{spec['topology_id']}: a background load needs flow_source and flow_target")
        return None, None
    if source is None or target is None:
        raise ConfigError("flow_source and flow_target must be given together")
    host_set = set(topo.hosts(spec))
    for h in (source, target):
        if h not in host_set:
            raise ConfigError(f"flow endpoint {h!r} is not a host of {spec['topology_id']}")
    if source == target:
        raise ConfigError("flow_source and flow_target must differ")
    return source, target


def validate_protocol(protocol):
    p = dict(PROTOCOL_DEFAULTS)
    unknown = set(protocol or {}) - set(PROTOCOL_DEFAULTS)
    if unknown:
        raise ConfigError(f"unknown protocol keys {sorted(unknown)}")
    p.update({k: v for k, v in (protocol or {}).items() if v is not None})
    if not 1 <= p["rounds"] <= 10 or not 2.5 <= p["window_s"] <= 30 or not 1 <= p["packets"] <= 20:
        raise ConfigError("rounds 1..10, window-s 2.5..30, packets 1..20")
    if p["packets"] * p["ping_interval"] + p["ping_wait"] + 0.5 > p["window_s"]:
        raise ConfigError("ICMP probe duration would exceed the window")
    if not 0 <= int(p["transient_grace_windows"]) < p["rounds"]:
        raise ConfigError("transient_grace_windows must be in [0, rounds)")
    return p


def protocol_version(spec, fwd, probe_desc):
    legacy = (spec["topology_id"] == "small_v1" and fwd["mode"] == "tree"
              and probe_desc["policy"] == "all_pairs")
    return S.PROTOCOL_VERSION if legacy else S.GENERIC_PROTOCOL_VERSION


def build_plan(spec, fault_type, target=None, params=None, load_mbps=0, flow_source=None,
               flow_target=None, probe_policy=None, forwarding=None, protocol=None):
    """Validate everything against ``spec``; raise ConfigError (or ValueError subclasses)."""
    topo.validate_spec(spec)
    if not 0 <= int(load_mbps) <= MAX_LOAD_MBPS:
        raise ConfigError(f"load_mbps must be in 0..{MAX_LOAD_MBPS}")
    proto = validate_protocol(protocol)
    try:
        scenario = S.validate_scenario(spec, fault_type, target, params)
        fwd = F.normalize_forwarding(spec, forwarding)
        pairs, probe_desc = P.select_probe_pairs(spec, probe_policy)
    except (F.ForwardingError, P.ProbeError, ValueError) as exc:
        raise ConfigError(str(exc)) from exc
    source, dest = resolve_flow(spec, flow_source, flow_target, load_mbps)
    expected = S.expected_effects(spec, scenario, fwd, pairs)
    relation = S.flow_affected(spec, scenario, source, dest, fwd) if source else None
    if scenario["fault_type"] in S.DEGRADATIONS and expected["impaired_pairs"] is None:
        undetermined = "impaired pairs (no active forwarding tree declared)"
    elif expected["disrupted_pairs_failed_phase"] is None:
        undetermined = "disrupted pairs (no active forwarding tree declared)"
    else:
        undetermined = None
    return {
        "topology_id": spec["topology_id"], "scenario": scenario, "load_mbps": int(load_mbps),
        "flow_source": source, "flow_target": dest, "flow_relation": relation,
        "probe_pairs": pairs, "probe_policy": probe_desc, "forwarding": fwd,
        "protocol": proto, "protocol_version": protocol_version(spec, fwd, probe_desc),
        "expected": expected, "expectation_undetermined": undetermined,
        "inventory": {"interfaces": 2 * len(spec["links"]), "probe_pairs": len(pairs),
                      "windows": 3 * proto["rounds"],
                      "icmp_rows": 3 * proto["rounds"] * len(pairs),
                      "port_sample_rows": 3 * proto["rounds"] * 2 * 2 * len(spec["links"]),
                      "port_delta_rows": 3 * proto["rounds"] * 2 * len(spec["links"])},
        "emulation_ready": _emulation_ready(spec, fwd, undetermined),
    }


def _emulation_ready(spec, fwd, undetermined):
    try:
        F.assert_emulation_safe(spec, fwd)
    except F.LoopSafetyError as exc:
        return {"ready": False, "reason": str(exc)}
    if undetermined:
        return {"ready": False, "reason": f"expectation undetermined: {undetermined}"}
    return {"ready": True, "reason": ""}


def parse_pairs(text):
    """'A~B,C~D' -> [['A','B'], ['C','D']] (node IDs may contain '-', so '~' separates)."""
    out = []
    for item in (text or "").split(","):
        item = item.strip()
        if not item:
            continue
        parts = item.split("~")
        if len(parts) != 2:
            raise ConfigError(f"probe pair {item!r} must be 'HOST_A~HOST_B'")
        out.append(parts)
    return out
