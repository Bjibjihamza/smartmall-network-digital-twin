#!/usr/bin/env python3
"""Verify that a Linux machine can host SmartMall experiments (distribution-neutral).

The accepted SMALL/LARGE evidence was produced with a REFERENCE toolchain (Ubuntu 22.04:
Python 3.10, Mininet 2.3.0, Open vSwitch 2.17, iperf3 3.9, iproute2 5.15, iputils 20211215).
Another distribution (e.g. Arch Linux) is NOT rejected for being different. Every tool
version is recorded and compared with the reference. A host that differs is marked
"equivalence validation required": the smoke test, canaries and 16-run precheck
(docs/LINUX_EXPERIMENT_ENVIRONMENT_MIGRATION.md, V4-V6) must then prove equivalent behaviour.
Blocking problems are only those that make experiments impossible or untrustworthy.

Default mode is READ-ONLY. --functional (root; nothing permanent) builds throwaway namespaces,
a veth pair, netem/htb qdiscs, an iperf3 flow with the runner's exact flags and a 2-port OVS
bridge with RSTP (no loop). It then runs THE PROJECT'S OWN PARSERS on the live outputs:
  parse_ping (incl. route_unreachable), parse_tc_qdisc, parse_tc_class_rate_mbps, the batched
  collector, the iperf3 receiver statistics/intervals and parse_rstp_show.
So an output-format change in a newer tool is caught before any experiment. Everything is
named smchk* and removed in a finally block. --print-only lists the actions.

--python PATH: the interpreter that will run the experiments (default: this one). Mininet must
import with it.

Exit 0 = ready (possibly "equivalence validation required"), 1 = blocking problem(s),
2 = cannot check.
    python3 scripts/check_environment.py [--python /opt/smartmall-py310/bin/python] [--out r.json]
    sudo /opt/smartmall-py310/bin/python scripts/check_environment.py --functional --out r.json
"""
import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

REFERENCE = {   # data/validation/large_phase4c/reference_toolchain_wsl2.txt
    "os": "Ubuntu 22.04", "python": "3.10", "mininet": "2.3.0", "openvswitch": "2.17", "iperf3": "3.9",
    "iproute2": "5.15", "iputils": "20211215", "bash": "5.1"}
# package names per package manager (dpkg / pacman)
PACKAGES = {"openvswitch": ("openvswitch-switch", "openvswitch"), "iperf3": ("iperf3", "iperf3"),
            "iproute2": ("iproute2", "iproute2"), "iputils": ("iputils-ping", "iputils"),
            "net-tools": ("net-tools", "net-tools"), "psmisc": ("psmisc", "psmisc")}
COMMANDS = ["mnexec", "ovs-vsctl", "ovs-appctl", "ovs-ofctl", "tc", "ip", "ping", "iperf3", "nsenter",
            "sha256sum", "bash", "ifconfig", "route", "killall", "pgrep", "modinfo"]
MODULES = ["openvswitch", "sch_netem", "sch_htb", "veth"]
TIME_DAEMONS = ["systemd-timesyncd", "chrony", "chronyd", "ntp", "ntpd", "ntpsec", "openntpd"]
GUEST_AGENT_TIMESYNC = ["vboxadd-service", "vboxservice", "vmtoolsd", "open-vm-tools", "qemu-guest-agent"]


def sh(cmd, timeout=20):
    try:
        p = subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, str(exc)


class Report:
    def __init__(self):
        self.items = []

    def add(self, name, ok, detail="", blocking=True):
        self.items.append({"check": name, "ok": bool(ok), "blocking": blocking, "detail": str(detail)[:500]})

    def blocking_failures(self):
        return [i for i in self.items if not i["ok"] and i["blocking"]]


def version_matches(found, wanted):
    """Same release line: '2.17.12-0ubuntu0.22.04.1' or '2.17.12-1' matches '2.17'."""
    if not found:
        return False
    core = found.split(":", 1)[-1]
    return core == wanted or any(core.startswith(wanted + c) for c in ".-+_")


def pkg_version(names):
    deb, arch = names
    if shutil.which("dpkg-query"):
        rc, v = sh(["dpkg-query", "-W", "-f=${Version}", deb])
        return v if rc == 0 and v else None
    if shutil.which("pacman"):
        rc, v = sh(["pacman", "-Q", arch])
        return v.split()[1] if rc == 0 and len(v.split()) == 2 else None
    return None


def active_service_ids(names):
    """Identify active services by canonical systemd unit, including through aliases."""
    active = set()
    for name in names:
        _, state = sh(["systemctl", "is-active", name])
        if state != "active":
            continue
        rc, unit_id = sh(["systemctl", "show", "--property=Id", "--value", name])
        # Keep an active name as a separate candidate if its identity cannot be resolved.
        active.add(unit_id if rc == 0 and unit_id.endswith(".service") else f"{name}.service")
    return active


def cpu_sample(seconds=5.0):
    def read():
        vals = list(map(int, open("/proc/stat").readline().split()[1:]))
        return sum(vals), vals[3] + vals[4], (vals[7] if len(vals) > 7 else 0)
    t0, i0, s0 = read(); time.sleep(seconds); t1, i1, s1 = read()
    tot = max(1, t1 - t0)
    return {"steal": (s1 - s0) / tot, "busy": 1 - (i1 - i0) / tot}


def wakeup_jitter(n=2000, period=0.001):
    """Scheduling latency: overshoot of n short sleeps (ms). A loaded or overcommitted host shows
    long tails, which become sampling overruns and clock-read retries in experiments."""
    over = []
    for _ in range(n):
        t = time.monotonic(); time.sleep(period); over.append((time.monotonic() - t - period) * 1000)
    over.sort()
    return {"p50_ms": round(over[n // 2], 3), "p99_ms": round(over[int(0.99 * n)], 3), "max_ms": round(over[-1], 3)}


def read_only_checks(r, py):
    osr = {}
    if Path("/etc/os-release").is_file():
        for line in Path("/etc/os-release").read_text().splitlines():
            if "=" in line:
                k, v = line.split("=", 1); osr[k] = v.strip('"')
    pretty = osr.get("PRETTY_NAME", platform.platform())
    is_ref_os = osr.get("ID") == "ubuntu" and osr.get("VERSION_ID") == "22.04"
    r.add("os_reference_profile", is_ref_os, pretty + ("" if is_ref_os else " (not the reference OS: equivalence validation required)"),
          blocking=False)
    rel = platform.release()
    wsl = "microsoft" in rel.lower() or Path("/proc/sys/fs/binfmt_misc/WSLInterop").exists()
    r.add("not_wsl", not wsl, f"kernel {rel}" + (" (WSL: rejected for dataset generation)" if wsl else ""))
    _, virt = sh("systemd-detect-virt")
    r.add("virtualization_reported", True, virt or "unknown", blocking=False)
    # the interpreter that will run the experiments
    rc, pv = sh([py, "-c", "import sys;print('%d.%d.%d' % sys.version_info[:3])"])
    r.add("python>=3.10", rc == 0 and tuple(map(int, pv.split(".")[:2])) >= (3, 10), f"{py}: {pv}")
    r.add("python_reference_3.10", rc == 0 and pv.startswith("3.10."), pv, blocking=False)
    rc, mv = sh([py, "-W", "ignore", "-c", "import mininet.net, mininet.node, mininet.link; print(mininet.net.VERSION)"])
    r.add("mininet_imports_with_python", rc == 0, mv[-300:])
    r.add("mininet_reference_2.3.0", rc == 0 and mv.strip().startswith(REFERENCE["mininet"]), mv[-80:], blocking=False)
    _, bv = sh(["bash", "-c", "echo $BASH_VERSION; echo $EPOCHREALTIME"])
    r.add("bash>=5_epochrealtime", bool(re.search(r"^[5-9]\.", bv)) and bool(re.search(r"\d+\.\d{6}", bv)), bv.replace("\n", " "))
    for c in COMMANDS:
        r.add(f"command:{c}", shutil.which(c) is not None, shutil.which(c) or "missing")
    versions = {}
    for tool, names in PACKAGES.items():
        v = pkg_version(names)
        versions[tool] = v
        if tool in REFERENCE:
            r.add(f"reference_version:{tool}={REFERENCE[tool]}", version_matches(v, REFERENCE[tool]),
                  v or "not found by package manager", blocking=False)
    rc, ovsv = sh(["ovs-vsctl", "--version"])
    m = re.search(r"(\d+)\.(\d+)", ovsv or "")
    r.add("openvswitch>=2.17", bool(m) and (int(m.group(1)), int(m.group(2))) >= (2, 17), (ovsv or "").splitlines()[0] if ovsv else "missing")
    rc, out = sh(["ip", "-j", "link", "show", "lo"])
    r.add("iproute2_json", rc == 0 and out.startswith("["), out[:80])
    for mname in MODULES:
        rc, out = sh(["modinfo", "-n", mname])
        builtin = Path(f"/sys/module/{mname}").exists() or "builtin" in out
        r.add(f"kernel_module:{mname}", rc == 0 or builtin, out if rc == 0 else ("built-in/loaded" if builtin else out))
    r.add("network_namespaces", Path("/proc/self/ns/net").exists(), "/proc/self/ns/net")
    svc = {u: sh(["systemctl", "is-active", u])[1].strip() for u in ("openvswitch-switch", "ovs-vswitchd", "ovsdb-server")}
    ok = svc["openvswitch-switch"] == "active" or (svc["ovs-vswitchd"] == "active" and svc["ovsdb-server"] == "active")
    r.add("ovs_services_active", ok, svc)
    is_root = os.geteuid() == 0
    rc, _ = sh(["sudo", "-n", "true"])
    r.add("root_or_passwordless_sudo", is_root or rc == 0, "root" if is_root else ("sudo -n ok" if rc == 0 else "sudo needs a password"))
    # time discipline: exactly one synchroniser (NTP daemon, Hyper-V implicit sync, or a guest agent)
    active = active_service_ids(TIME_DAEMONS)
    agents = active_service_ids(GUEST_AGENT_TIMESYNC)
    hv = Path("/sys/module/hv_utils/parameters/timesync_implicit")
    hv_sync = hv.exists() and hv.read_text().strip() in ("Y", "1")
    n_disc = len(active | agents) + int(hv_sync)
    r.add("single_time_discipline", n_disc == 1,
          f"ntp_daemons={sorted(active)} hyperv_implicit_sync={hv_sync} guest_agents={sorted(agents)} (exactly one wanted; "
          f"a guest agent's time sync counts if enabled: disable it or the NTP daemon)")
    try:
        cs = Path("/sys/devices/system/clocksource/clocksource0/current_clocksource").read_text().strip()
    except OSError:
        cs = "unknown"
    r.add("clocksource_stable", cs in ("tsc", "kvm-clock", "hyperv_clocksource_tsc_page", "arch_sys_counter"), cs, blocking=False)
    r.add("cpus>=4", (os.cpu_count() or 0) >= 4, os.cpu_count())
    mem = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        k, v = line.split(":", 1); mem[k] = int(v.split()[0])
    r.add("memory>=4GB_available", mem.get("MemAvailable", 0) >= 4 * 1024 * 1024, f"{mem.get('MemAvailable', 0) // 1024} MB available")
    du = shutil.disk_usage(ROOT)
    r.add("disk>=10GB_free", du.free >= 10 * 2 ** 30, f"{du.free // 2 ** 30} GB free at {ROOT}")
    cpu = cpu_sample()
    r.add("cpu_steal<2%", cpu["steal"] < 0.02, f"{100 * cpu['steal']:.2f} % steal over 5 s")
    r.add("host_idle_busy<10%", cpu["busy"] < 0.10, f"{100 * cpu['busy']:.1f} % busy over 5 s", blocking=False)
    j = wakeup_jitter()
    r.add("scheduling_jitter_p99<1ms_max<5ms", j["p99_ms"] < 1.0 and j["max_ms"] < 5.0, j, blocking=False)
    rc, head = sh(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"])
    rc2, dirty = sh(["git", "-C", str(ROOT), "status", "--porcelain"])
    r.add("git_commit_recorded", rc == 0, head)
    r.add("git_worktree_clean", rc2 == 0 and not dirty.strip(), (dirty or "clean")[:200], blocking=False)
    return versions


NS = ("smchkA", "smchkB")


def functional_checks(r, print_only=False):
    steps = [
        "ip netns add smchkA; ip netns add smchkB; veth smchk0(A) <-> smchk1(B), 10.254.0.1/30 <-> .2/30, up",
        "ping x5 -> telemetry.parse_ping (icmp_stats, rtt fields)",
        "tc netem delay 20ms on smchk0 -> ping x5 (+18..23 ms) -> parse_tc_qdisc (netem, delay_ms=20)",
        "tc htb rate 10mbit -> parse_tc_class_rate_mbps (=10) + collector.group_script/parse_group_output in smchkA",
        "iperf3 with the runner's flags (server -s -1 -J -i 0.5; client -u -b 5M -l 1200 -t 4 -i 0.5 -J) -> "
        "iperf_receiver.receiver_udp_stats (verified, ~5 Mb/s) + receiver_interval_rows (~8 rows)",
        "link smchk0 down -> ping -> parse_ping == route_unreachable",
        "ovs-vsctl add-br smchkbr (rstp_enable=true) + 1 veth port -> ovs-appctl rstp/show -> l2safety.parse_rstp_show",
        "cleanup (always): del-br smchkbr, del veth, del netns, kill iperf3 smchk servers; verify no leftovers",
    ]
    if print_only:
        for s in steps:
            print(" -", s)
        return
    if os.geteuid() != 0:
        r.add("functional_requires_root", False, "run with sudo"); return
    from smartmall import collector as C
    from smartmall import iperf_receiver as IR
    from smartmall import l2safety as L2
    from smartmall import telemetry as T
    nsx = lambda ns, cmd: sh(f"ip netns exec {ns} {cmd}", timeout=30)  # noqa: E731
    sleeper = None
    try:
        for c in ("ip netns add smchkA", "ip netns add smchkB", "ip link add smchk0 type veth peer name smchk1",
                  "ip link set smchk0 netns smchkA", "ip link set smchk1 netns smchkB",
                  "ip -n smchkA addr add 10.254.0.1/30 dev smchk0", "ip -n smchkB addr add 10.254.0.2/30 dev smchk1",
                  "ip -n smchkA link set smchk0 up", "ip -n smchkB link set smchk1 up",
                  "ip -n smchkA link set lo up", "ip -n smchkB link set lo up"):
            rc, o = sh(c)
            if rc != 0:
                r.add("functional:setup", False, f"{c}: {o}"); return
        r.add("functional:setup", True, "2 netns + veth")
        _, base_out = nsx("smchkA", "ping -n -c 5 -i 0.2 10.254.0.2")
        base = T.parse_ping(base_out)
        r.add("parser:ping_icmp_stats", base["probe_status"] == "icmp_stats" and base["packets_received"] == 5
              and base["rtt_min_ms"] != "", {k: base[k] for k in ("probe_status", "packets_sent", "packets_received", "rtt_avg_ms")})
        sh("ip netns exec smchkA tc qdisc add dev smchk0 root handle 1: netem delay 20ms")
        _, dl_out = nsx("smchkA", "ping -n -c 5 -i 0.2 10.254.0.2")
        dl = T.parse_ping(dl_out)
        inc = (dl["rtt_avg_ms"] - base["rtt_avg_ms"]) if dl["rtt_avg_ms"] != "" and base["rtt_avg_ms"] != "" else None
        r.add("functional:netem_adds_20ms", inc is not None and 18 <= inc <= 23, f"+{inc} ms")
        _, q = nsx("smchkA", "tc -s qdisc show dev smchk0")
        qd = T.parse_tc_qdisc(q)
        net = next((x for x in qd if x["kind"] == "netem"), {})
        r.add("parser:tc_qdisc_netem", net.get("delay_ms") is not None and abs(net["delay_ms"] - 20) < 0.5, f"{qd} | raw: {q[:160]}")
        sh("ip netns exec smchkA tc qdisc del dev smchk0 root")
        for c in ("tc qdisc add dev smchk0 root handle 1: htb default 10",
                  "tc class add dev smchk0 parent 1: classid 1:10 htb rate 10mbit"):
            nsx("smchkA", c)
        _, cl = nsx("smchkA", "tc class show dev smchk0")
        rate = T.parse_tc_class_rate_mbps(cl)
        r.add("parser:tc_class_rate", rate is not None and abs(rate - 10) < 0.01, f"{rate} Mb/s | raw: {cl[:160]}")
        sleeper = subprocess.Popen(["ip", "netns", "exec", "smchkA", "sleep", "120"])
        time.sleep(0.3)
        pid = sh("ip netns pids smchkA")[1].split()[0]
        _, gout = sh(C.group_command(pid, C.group_script("smchkA", ["smchk0"], tc_batch=True)), timeout=30)
        try:
            ports, tcs, timing = C.parse_group_output(gout, ["smchk0"], tc_batch=True)
            ok = "smchk0" in ports and ports["smchk0"].get("tx_bytes") is not None and tcs.get("smchk0", {}).get("cfg_rate_mbps") == 10
            r.add("parser:batched_collector", ok, {"port": ports.get("smchk0"), "tc": tcs.get("smchk0")})
        except Exception as exc:              # format drift in ip -j / tc output
            r.add("parser:batched_collector", False, f"{type(exc).__name__}: {exc} | raw: {gout[:200]}")
        sh("ip netns exec smchkA tc qdisc del dev smchk0 root")
        srv = subprocess.Popen(["ip", "netns", "exec", "smchkB", "iperf3", "-s", "-1", "-J", "-i", "0.5", "-p", "5299"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        time.sleep(0.5)
        _, cout = nsx("smchkA", "iperf3 -c 10.254.0.2 -u -b 5M -l 1200 -t 4 -i 0.5 -p 5299 -J --connect-timeout 2000")
        sout, _ = srv.communicate(timeout=20)
        try:
            srep, crep = json.loads(sout), json.loads(cout)
            st = IR.receiver_udp_stats(srep, 1200)
            rows = IR.receiver_interval_rows(srep)
            snd = IR.sender_udp_stats(crep)
            r.add("parser:iperf3_receiver", st.get("status") == "verified" and 4.7 <= (st.get("receiver_mbps") or 0) <= 5.3,
                  {k: st.get(k) for k in ("status", "receiver_mbps", "lost_packets", "reason")})
            r.add("parser:iperf3_intervals", 6 <= len(rows) <= 10 and all(x.get("abs_start_unix") for x in rows), f"{len(rows)} rows")
            r.add("parser:iperf3_sender", isinstance(snd, dict) and bool(snd), str(snd)[:200])
        except Exception as exc:
            r.add("parser:iperf3_receiver", False, f"{type(exc).__name__}: {exc} | server: {sout[:200]}")
        sh("ip -n smchkA link set smchk0 down")
        _, ur = nsx("smchkA", "ping -n -c 1 -W 1 10.254.0.2")
        u = T.parse_ping(ur)
        r.add("parser:ping_route_unreachable", u["probe_status"] == "route_unreachable", f"{u['probe_status']} | raw: {ur[:160]}")
        for c in ("ovs-vsctl add-br smchkbr -- set bridge smchkbr rstp_enable=true",
                  "ip link add smchk2 type veth peer name smchk3", "ovs-vsctl add-port smchkbr smchk2",
                  "ip link set smchk2 up", "ip link set smchk3 up", "ip link set smchkbr up"):
            rc, o = sh(c)
            if rc != 0:
                r.add("functional:ovs_rstp_bridge", False, f"{c}: {o}"); break
        else:
            time.sleep(2)
            _, rs = sh("ovs-appctl rstp/show smchkbr")
            try:
                parsed = L2.parse_rstp_show(rs).get("smchkbr") or {}
                r.add("parser:rstp_show", bool(parsed.get("ports")) and "smchk2" in parsed["ports"],
                      {"is_root": parsed.get("is_root"), "ports": parsed.get("ports")})
            except Exception as exc:
                r.add("parser:rstp_show", False, f"{type(exc).__name__}: {exc} | raw: {rs[:300]}")
    finally:
        if sleeper:
            sleeper.kill()
        for c in ("ovs-vsctl --if-exists del-br smchkbr", "ip link del smchk2", "ip netns del smchkA",
                  "ip netns del smchkB", "pkill -f 'iperf3 -s -1 -J -i 0.5 -p 5299'"):
            sh(c)
        left = sh("ip netns list | grep -c smchk; ovs-vsctl list-br | grep -c smchk; ip -o link | grep -c smchk")[1].split()
        r.add("functional:cleanup_complete", all(x == "0" for x in left), f"leftovers={left}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--functional", action="store_true")
    ap.add_argument("--print-only", action="store_true")
    ap.add_argument("--python", default=sys.executable, help="interpreter that will run the experiments")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    if platform.system() != "Linux":
        print("cannot check: not Linux", file=sys.stderr); sys.exit(2)
    r = Report()
    if args.print_only:
        functional_checks(r, print_only=True); return
    versions = read_only_checks(r, args.python)
    if args.functional:
        functional_checks(r)
    bad = r.blocking_failures()
    ref_diff = [i["check"] for i in r.items if not i["ok"] and not i["blocking"] and
                (i["check"].startswith("reference_") or i["check"] in ("os_reference_profile", "python_reference_3.10",
                                                                        "mininet_reference_2.3.0"))]
    verdict = "NOT READY" if bad else ("READY (equivalence validation required: V4-V6 mandatory)" if ref_diff else "READY (reference toolchain)")
    rep = {"host": platform.node(), "checked_at_unix": time.time(), "python": args.python, "reference": REFERENCE,
           "versions": versions, "verdict": verdict, "differs_from_reference": ref_diff, "items": r.items}
    for i in r.items:
        print(f"{'OK  ' if i['ok'] else ('FAIL' if i['blocking'] else 'warn')} {i['check']:40s} {i['detail'][:110]}")
    print(f"\n{verdict}: {len(bad)} blocking problem(s); differs from reference: {ref_diff}")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(rep, indent=1, default=str) + "\n", encoding="utf-8")
    sys.exit(0 if not bad else 1)


if __name__ == "__main__":
    main()
