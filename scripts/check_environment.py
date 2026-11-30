#!/usr/bin/env python3
"""Verify that a Linux machine can host SmartMall experiments (LINUX migration, 2026-11-30).

Default mode is READ-ONLY: it inspects the OS, toolchain versions, kernel features, privileges,
time discipline, CPU/memory/disk and steal time, and compares the toolchain with the reference
that produced the accepted evidence (Ubuntu 22.04: Mininet 2.3.0, Open vSwitch 2.17, iperf3 3.9,
iproute2 5.15, Python 3.10).

--functional (root; changes nothing permanent): creates two throwaway network namespaces, a veth
pair, netem and htb qdiscs, an iperf3 flow and a 2-port OVS bridge with RSTP enabled (no loop), measures them,
and ALWAYS removes everything (unique names "smchk*", cleanup in finally). Use --print-only to
list the commands without running them.

Exit 0 = ready, 1 = blocking problem(s), 2 = cannot check. Writes a JSON report with --out.
    python3 scripts/check_environment.py [--out env_report.json]
    sudo python3 scripts/check_environment.py --functional [--out env_report.json]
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
REFERENCE = {   # toolchain of the accepted SMALL/LARGE evidence (data/validation/large_phase4c/reference_toolchain_wsl2.txt)
    "os": "Ubuntu 22.04",
    "python": "3.10",
    "packages": {"mininet": "2.3.0", "openvswitch-switch": "2.17", "iperf3": "3.9", "iproute2": "5.15",
                 "iputils-ping": "20211215"},
}
COMMANDS = ["mn", "ovs-vsctl", "ovs-appctl", "ovs-ofctl", "tc", "ip", "ping", "iperf3", "nsenter", "sha256sum", "bash"]
MODULES = ["openvswitch", "sch_netem", "sch_htb", "veth"]
TIME_DAEMONS = ["systemd-timesyncd", "chrony", "chronyd", "ntp", "ntpd", "ntpsec", "openntpd"]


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
        self.items.append({"check": name, "ok": bool(ok), "blocking": blocking, "detail": str(detail)[:400]})

    def blocking_failures(self):
        return [i for i in self.items if not i["ok"] and i["blocking"]]


def version_matches(found, wanted):
    """Same release line: '2.17.12-0ubuntu0.22.04.1' matches '2.17'; '1:3.9-1' matches '3.9'."""
    if not found:
        return False
    core = found.split(":", 1)[-1]
    return core == wanted or core.startswith(wanted + ".") or core.startswith(wanted + "-") or core.startswith(wanted + "+")


def steal_fraction(seconds=5.0):
    def read():
        f = open("/proc/stat").readline().split()[1:]
        vals = list(map(int, f))
        return sum(vals), (vals[7] if len(vals) > 7 else 0)
    t0, s0 = read(); time.sleep(seconds); t1, s1 = read()
    return (s1 - s0) / max(1, (t1 - t0))


def read_only_checks(r):
    osr = {}
    if Path("/etc/os-release").is_file():
        for line in Path("/etc/os-release").read_text().splitlines():
            if "=" in line:
                k, v = line.split("=", 1); osr[k] = v.strip('"')
    pretty = osr.get("PRETTY_NAME", platform.platform())
    r.add("os_ubuntu_22.04", osr.get("ID") == "ubuntu" and osr.get("VERSION_ID") == "22.04", pretty)
    rel = platform.release()
    wsl = "microsoft" in rel.lower() or Path("/proc/sys/fs/binfmt_misc/WSLInterop").exists()
    r.add("not_wsl", not wsl, f"kernel {rel}" + (" (WSL: rejected for dataset generation)" if wsl else ""))
    _, virt = sh("systemd-detect-virt")
    r.add("virtualization_reported", True, virt or "unknown", blocking=False)
    r.add("python_3.10", sys.version_info[:2] == (3, 10), sys.version.split()[0])
    _, bv = sh(["bash", "-c", "echo $BASH_VERSION; echo $EPOCHREALTIME"])
    r.add("bash_epochrealtime", bool(re.search(r"\d+\.\d{6}", bv)), bv.replace("\n", " "))
    for c in COMMANDS:
        r.add(f"command:{c}", shutil.which(c) is not None, shutil.which(c) or "missing")
    for pkg, want in REFERENCE["packages"].items():
        rc, ver = sh(["dpkg-query", "-W", "-f=${Version}", pkg])
        r.add(f"package:{pkg}={want}*", rc == 0 and version_matches(ver, want), ver if rc == 0 else "not installed")
    rc, out = sh(["ip", "-j", "link", "show", "lo"])
    r.add("iproute2_json", rc == 0 and out.startswith("["), out[:80])
    for m in MODULES:
        rc, out = sh(["modinfo", "-n", m])
        builtin = Path(f"/sys/module/{m}").exists()
        r.add(f"kernel_module:{m}", rc == 0 or builtin, out if rc == 0 else ("built-in/loaded" if builtin else out))
    r.add("network_namespaces", Path("/proc/self/ns/net").exists(), "/proc/self/ns/net")
    rc, out = sh(["systemctl", "is-active", "openvswitch-switch"])
    r.add("ovs_service_active", out.strip() == "active", out)
    is_root = os.geteuid() == 0
    rc, _ = sh(["sudo", "-n", "true"])
    r.add("root_or_passwordless_sudo", is_root or rc == 0, "root" if is_root else ("sudo -n ok" if rc == 0 else "sudo needs a password"))
    # time discipline: at most one active synchroniser; WSL/Hyper-V implicit sync is a second one
    active = []
    for d in TIME_DAEMONS:
        rc, out = sh(["systemctl", "is-active", d])
        if out.strip() == "active":
            active.append(d)
    hv = Path("/sys/module/hv_utils/parameters/timesync_implicit")
    hv_sync = hv.exists() and hv.read_text().strip() in ("Y", "1")
    n_disc = len(active) + int(hv_sync)
    r.add("single_time_discipline", n_disc == 1,
          f"active={active} hyperv_implicit_sync={hv_sync} (exactly one wanted; 0 = unsynchronised)")
    try:
        cs = Path("/sys/devices/system/clocksource/clocksource0/current_clocksource").read_text().strip()
    except OSError:
        cs = "unknown"
    r.add("clocksource_reported", True, cs, blocking=False)
    r.add("cpus>=4", (os.cpu_count() or 0) >= 4, os.cpu_count())
    mem = {}
    for line in Path("/proc/meminfo").read_text().splitlines():
        k, v = line.split(":", 1); mem[k] = int(v.split()[0])
    r.add("memory>=4GB_available", mem.get("MemAvailable", 0) >= 4 * 1024 * 1024, f"{mem.get('MemAvailable', 0) // 1024} MB available")
    du = shutil.disk_usage(ROOT)
    r.add("disk>=10GB_free", du.free >= 10 * 2 ** 30, f"{du.free // 2 ** 30} GB free at {ROOT}")
    st = steal_fraction()
    r.add("cpu_steal<2%", st < 0.02, f"{100 * st:.2f} % steal over 5 s")
    load1 = os.getloadavg()[0]
    r.add("idle_before_campaign", load1 < 0.5 * (os.cpu_count() or 1), f"load1={load1:.2f}", blocking=False)
    rc, head = sh(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"])
    rc2, dirty = sh(["git", "-C", str(ROOT), "status", "--porcelain"])
    r.add("git_commit_recorded", rc == 0, head)
    r.add("git_worktree_clean", rc2 == 0 and not dirty.strip(), (dirty or "clean")[:200], blocking=False)


FUNCTIONAL = [   # (description, command); every resource is named smchk* and removed in cleanup
    ("create namespaces", "ip netns add smchkA && ip netns add smchkB"),
    ("veth pair", "ip link add smchk0 type veth peer name smchk1 && ip link set smchk0 netns smchkA && ip link set smchk1 netns smchkB"),
    ("addresses up", "ip -n smchkA addr add 10.254.0.1/30 dev smchk0 && ip -n smchkB addr add 10.254.0.2/30 dev smchk1 && "
                     "ip -n smchkA link set smchk0 up && ip -n smchkB link set smchk1 up && ip -n smchkA link set lo up && ip -n smchkB link set lo up"),
    ("baseline ping", "ip netns exec smchkA ping -n -c 5 -i 0.2 10.254.0.2"),
    ("netem 20 ms", "ip netns exec smchkA tc qdisc add dev smchk0 root handle 1: netem delay 20ms"),
    ("delayed ping", "ip netns exec smchkA ping -n -c 5 -i 0.2 10.254.0.2"),
    ("htb 10 Mb/s", "ip netns exec smchkA tc qdisc del dev smchk0 root && ip netns exec smchkA tc qdisc add dev smchk0 root handle 1: htb default 10 && "
                    "ip netns exec smchkA tc class add dev smchk0 parent 1: classid 1:10 htb rate 10mbit"),
    ("iperf3 under htb", "ip netns exec smchkB iperf3 -s -1 -D && sleep 0.5 && ip netns exec smchkA iperf3 -c 10.254.0.2 -u -b 20M -t 3 -J"),
    ("ovs bridge with rstp", "ovs-vsctl add-br smchkbr -- set bridge smchkbr rstp_enable=true && ip link add smchk2 type veth peer name smchk3 && "
                             "ovs-vsctl add-port smchkbr smchk2 && ip link set smchk2 up && sleep 1 && ovs-appctl rstp/show smchkbr"),
]
CLEANUP = ["ovs-vsctl --if-exists del-br smchkbr", "ip link del smchk2", "ip netns del smchkA", "ip netns del smchkB",
           "pkill -f 'iperf3 -s -1 -D'"]


def functional_checks(r, print_only=False):
    if print_only:
        for desc, cmd in FUNCTIONAL:
            print(f"[{desc}] {cmd}")
        print("[cleanup] " + " ; ".join(CLEANUP))
        return
    if os.geteuid() != 0:
        r.add("functional_requires_root", False, "run with sudo")
        return
    out = {}
    try:
        for desc, cmd in FUNCTIONAL:
            rc, o = sh(cmd, timeout=30)
            out[desc] = o
            r.add(f"functional:{desc}", rc == 0, o[-300:])
            if rc != 0:
                break
        rtt = lambda txt: float(re.search(r"= [\d.]+/([\d.]+)/", txt).group(1)) if txt and re.search(r"= [\d.]+/([\d.]+)/", txt) else None  # noqa: E731
        base, delayed = rtt(out.get("baseline ping")), rtt(out.get("delayed ping"))
        if base is not None and delayed is not None:
            r.add("functional:netem_adds_20ms", 18 <= delayed - base <= 23, f"{base} -> {delayed} ms")
        if out.get("iperf3 under htb"):
            try:
                end = json.loads(out["iperf3 under htb"][out["iperf3 under htb"].index("{"):])["end"]
                s = end.get("sum_received") or end["sum"]
                # UDP: end.sum.bits_per_second is the SENDER rate; the receiver rate is that minus
                # the receiver-reported loss (iperf3 3.9 has no sum_received for UDP)
                mbps = s["bits_per_second"] / 1e6 * (1 - (s.get("lost_percent") or 0) / 100)
                r.add("functional:htb_caps_rate", 8.5 <= mbps <= 10.5,
                      f"{mbps:.2f} Mb/s received at 20 Mb/s offered (cap 10; lost {s.get('lost_percent')} %)")
            except (ValueError, KeyError):
                r.add("functional:htb_caps_rate", False, "iperf3 JSON not parsed")
        if out.get("ovs bridge with rstp"):
            r.add("functional:ovs_rstp_show", "Root ID" in out["ovs bridge with rstp"] or "stp-" in out["ovs bridge with rstp"].lower()
                  or "Bridge ID" in out["ovs bridge with rstp"], out["ovs bridge with rstp"][:200])
    finally:
        for c in CLEANUP:
            sh(c)
        left = sh("ip netns list | grep -c smchk; ovs-vsctl list-br | grep -c smchk")[1].split()
        r.add("functional:cleanup_complete", all(x == "0" for x in left), f"leftovers={left}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--functional", action="store_true")
    ap.add_argument("--print-only", action="store_true")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    if platform.system() != "Linux":
        print("cannot check: not Linux", file=sys.stderr); sys.exit(2)
    r = Report()
    if args.print_only:
        functional_checks(r, print_only=True); return
    read_only_checks(r)
    if args.functional:
        functional_checks(r)
    bad = r.blocking_failures()
    rep = {"host": platform.node(), "checked_at_unix": time.time(), "reference": REFERENCE,
           "ready": not bad, "items": r.items}
    for i in r.items:
        print(f"{'OK  ' if i['ok'] else ('FAIL' if i['blocking'] else 'warn')} {i['check']:38s} {i['detail'][:110]}")
    print(f"\n{'READY' if not bad else 'NOT READY'}: {len(bad)} blocking problem(s)")
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8")
    sys.exit(0 if not bad else 1)


if __name__ == "__main__":
    main()
