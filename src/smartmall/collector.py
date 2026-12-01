"""Batched interface / tc telemetry collection (pure Python parts; LARGE Phase 2).

The legacy sampler (validated on SMALL) issues one Mininet ``node.cmd`` per namespace for
``ip -j -s link show`` and two per interface for tc (``tc -s qdisc show dev X`` and
``tc class show dev X``). On LARGE (86 interfaces, 25 namespaces) that is 197 round trips
through Mininet's per-node shells per sample, twice per window.

The batched sampler groups the same kernel queries by namespace. A bash process enters
the namespace and sends each qdisc and class query to one line-buffered tc process in
batch mode. Multiple namespaces run in parallel. Bash records $EPOCHREALTIME immediately
before submitting each query. JSON results map to the same fields as the legacy sampler.

Pure functions here: script construction and output parsing (unit-tested offline). The
Mininet side (process spawning) lives in the runner's Lab.
"""

from __future__ import annotations

import json
import shlex

from . import telemetry as T

MARK = "@@SMC"


def group_script(key, interfaces, with_tc=True, *, tc_batch=False):
    """Bash script for one namespace: link counters for all interfaces, then tc per interface."""
    lines = [f'echo "{MARK} G {key} $EPOCHREALTIME"',
             f'echo "{MARK} L {key} $EPOCHREALTIME"',
             "ip -j -s link show",
             f'echo "{MARK} LE {key} $EPOCHREALTIME"']
    if with_tc and tc_batch and interfaces:
        lines = ["set -e", *lines,
                 "coproc TC { exec stdbuf -oL tc -j -s -batch -; }",
                 'tc_read=${TC[0]} tc_write=${TC[1]} tc_pid=$TC_PID',
                 f"for dev in {shlex.join(interfaces)}; do",
                 '  for op in Q C; do',
                 f'    echo "{MARK} $op $dev $EPOCHREALTIME"',
                 '    if [[ $op == Q ]]; then kind=qdisc; else kind=class; fi',
                 '    printf "%s show dev %s\\n" "$kind" "$dev" >&"$tc_write"',
                 '    IFS= read -r reply <&"$tc_read"',
                 '    printf "%s\\n" "$reply"',
                 "  done",
                 "done",
                 "exec {tc_write}>&-",
                 'wait "$tc_pid"']
    elif with_tc:
        for dev in interfaces:
            lines += [f'echo "{MARK} Q {dev} $EPOCHREALTIME"', f"tc -s qdisc show dev {dev}",
                      f'echo "{MARK} C {dev} $EPOCHREALTIME"', f"tc class show dev {dev}"]
    lines.append(f'echo "{MARK} E {key} $EPOCHREALTIME"')
    return "\n".join(lines) + "\n"


def group_command(pid, script):
    """argv running ``script`` in the network namespace of ``pid`` (None = current namespace)."""
    base = ["bash", "-c", script]
    return base if pid is None else ["nsenter", "-t", str(int(pid)), "-n"] + base


def parse_group_output(text, interfaces, with_tc=True, *, tc_batch=False):
    """Parse one group's output into (port_rows, tc_rows, timing).

    port_rows/tc_rows have the same keys as the legacy Lab.read_ports / Lab.read_tc rows.
    Raises RuntimeError if a marker, interface or command output is missing (never guesses).
    """
    sections = []                 # (kind, name, time, [lines])
    for line in text.splitlines():
        if line.startswith(MARK + " "):
            parts = line.split()
            if len(parts) != 4:
                raise RuntimeError(f"malformed collector marker: {line!r}")
            sections.append((parts[1], parts[2], float(parts[3]), []))
        elif sections:
            sections[-1][3].append(line)
        elif line.strip():
            raise RuntimeError(f"collector output before first marker: {line[:80]!r}")
    kinds = [s[0] for s in sections]
    if not kinds or kinds[0] != "G" or kinds[-1] != "E" or "L" not in kinds or "LE" not in kinds:
        raise RuntimeError(f"incomplete collector output (markers {kinds[:6]}...)")
    by_kind = {}
    for s in sections:
        by_kind.setdefault(s[0], []).append(s)
    link_sec = by_kind["L"][0]
    t_link = link_sec[2]
    t_link_end = by_kind["LE"][0][2]
    try:
        data = {e["ifname"]: e for e in json.loads("\n".join(link_sec[3]))}
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"ip -j -s link output not JSON: {exc}") from exc
    ports = {}
    for name in interfaces:
        entry = data.get(name)
        if entry is None:
            raise RuntimeError(f"Interface {name} not found")
        ports[name] = port_row(entry, t_link)
    tcs = {}
    if with_tc:
        q = {s[1]: s for s in by_kind.get("Q", [])}
        c = {s[1]: s for s in by_kind.get("C", [])}
        for name in interfaces:
            if name not in q or name not in c:
                raise RuntimeError(f"tc output missing for {name}")
            parse_tc = _tc_batch_row if tc_batch else tc_row
            tcs[name] = parse_tc("\n".join(q[name][3]), "\n".join(c[name][3]), q[name][2])
    timing = {"group_start_unix": sections[0][2], "link_sample_unix": t_link,
              "link_sample_end_unix": t_link_end, "group_end_unix": sections[-1][2]}
    return ports, tcs, timing


def port_row(entry, stamp):
    """One `ip -j -s link` entry -> legacy read_ports row (identical field derivation)."""
    stats = entry.get("stats64") or entry.get("stats")
    if not stats or "rx" not in stats or "tx" not in stats:
        raise RuntimeError(f"Missing interface counters for {entry.get('ifname')}")
    flags = entry.get("flags", [])
    return {
        "sample_unix": stamp,
        "admin_up": int("UP" in flags),
        "carrier": int("NO-CARRIER" not in flags and "UP" in flags),
        "operstate": entry.get("operstate", "UNKNOWN"),
        "rx_bytes": stats["rx"]["bytes"], "rx_packets": stats["rx"]["packets"],
        "rx_errors": stats["rx"]["errors"], "rx_dropped": stats["rx"]["dropped"],
        "tx_bytes": stats["tx"]["bytes"], "tx_packets": stats["tx"]["packets"],
        "tx_errors": stats["tx"]["errors"], "tx_dropped": stats["tx"]["dropped"],
    }


def tc_row(qdisc_text, class_text, stamp):
    """tc outputs for one interface -> legacy read_tc row (same parsers)."""
    q = T.parse_tc_qdisc(qdisc_text)
    rate = T.parse_tc_class_rate_mbps(class_text)
    htb = next((x for x in q if x["kind"] == "htb"), {})
    netem = next((x for x in q if x["kind"] == "netem"), {})
    return {
        "sample_unix": stamp, "cfg_rate_mbps": rate,
        "cfg_delay_ms": netem.get("delay_ms"), "cfg_loss_pct": netem.get("loss_pct"),
        "cfg_limit_pkts": netem.get("limit"),
        "htb_sent_pkts": htb.get("sent_pkts"), "htb_dropped": htb.get("dropped"),
        "htb_overlimits": htb.get("overlimits"),
        "netem_sent_pkts": netem.get("sent_pkts"), "netem_dropped": netem.get("dropped"),
        "netem_backlog_pkts": netem.get("backlog_pkts"),
    }


def _tc_batch_row(qdisc_json, class_json, stamp):
    """Translate iproute2 JSON units to the existing telemetry fields."""
    try:
        qdiscs = json.loads(qdisc_json)
        classes = json.loads(class_json)
        if not isinstance(qdiscs, list) or not isinstance(classes, list):
            raise ValueError("expected qdisc and class arrays")
        htb = next((q for q in qdiscs if q["kind"] == "htb"), {})
        netem = next((q for q in qdiscs if q["kind"] == "netem"), {})
        options = netem.get("options", {})
        delay_s = options.get("delay", {}).get("delay")
        loss_fraction = options.get("loss-random", {}).get("loss")
        rate_bytes_s = next((c["rate"] for c in classes if c["class"] == "htb"), None)
        return {
            "sample_unix": stamp,
            "cfg_rate_mbps": round(rate_bytes_s * 8e-6, 6) if rate_bytes_s is not None else None,
            "cfg_delay_ms": round(delay_s * 1000, 6) if delay_s is not None else None,
            "cfg_loss_pct": round(loss_fraction * 100, 6) if loss_fraction is not None else None,
            "cfg_limit_pkts": options.get("limit"),
            "htb_sent_pkts": htb.get("packets"),
            "htb_dropped": htb.get("drops"),
            "htb_overlimits": htb.get("overlimits"),
            "netem_sent_pkts": netem.get("packets"),
            "netem_dropped": netem.get("drops"),
            "netem_backlog_pkts": netem.get("qlen"),
        }
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise RuntimeError(f"invalid tc batch JSON: {exc}") from exc


def split_groups(groups, workers):
    """Deterministically distribute groups over ``workers`` chunks (round robin, order kept)."""
    workers = max(1, min(int(workers), len(groups) or 1))
    chunks = [[] for _ in range(workers)]
    for i, g in enumerate(groups):
        chunks[i % workers].append(g)
    return [c for c in chunks if c]


# --------------------------------------------------------------------------- window timing
def window_timing(t0, before_end, probes_end, after_start, t1, window_s, tolerance_s=None):
    """Measured timing of one window and overrun detection.

    Nominal schedule: the 'before' sample starts at t0, probes run, the 'after' sample starts
    at t0 + window_s. An OVERRUN is a window whose 'after' sample started later than
    t0 + window_s + tolerance because sampling and probes took longer than the window; it is
    flagged, never silently absorbed. Collection time is reported separately from the probe
    time so that measurement overhead is distinguishable from network effects.
    """
    tol = 0.05 * window_s if tolerance_s is None else tolerance_s
    lateness = after_start - (t0 + window_s)
    return {
        "nominal_window_s": window_s,
        "before_collect_s": round(before_end - t0, 4),
        "probes_s": round(probes_end - before_end, 4),
        "after_collect_s": round(t1 - after_start, 4),
        "counter_interval_s": round(after_start - t0, 4),
        "total_s": round(t1 - t0, 4),
        "after_start_lateness_s": round(lateness, 4),
        "overrun": lateness > tol,
        "overrun_tolerance_s": round(tol, 4),
    }
