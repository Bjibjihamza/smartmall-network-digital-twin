#!/usr/bin/env python3
"""Campaign-level clock gate for WSL2 (LARGE Phase 4C). Read-only: changes no setting.

The per-window audit check (smartmall.clockcheck, `clock_integrity`) compares the guest's own
clocks with each other. It cannot see a guest whose WHOLE timebase runs at the wrong rate.
This gate compares the guest with an INDEPENDENT reference, the Windows host's
QueryPerformanceCounter (QPC, undisciplined), through a long-lived Windows helper process
(round trip ~1 ms instead of ~0.5 s for a PowerShell call).

Measured for DURATION seconds (load in the middle third: CPU burners + 40 Mb/s loopback UDP,
both in separate processes so they do not stall this sampler):
  * guest CLOCK_MONOTONIC_RAW, CLOCK_MONOTONIC and CLOCK_REALTIME rates vs host QPC;
  * realtime steps (realtime - monotonic jumps) larger than STEP_TOL_S;
  * consecutive 4-s windows: guest-monotonic duration vs host-QPC duration;
  * a 5 Mb/s loopback UDP flow paced by the guest clock, its byte rate measured over host-QPC
    intervals (a counter-derived rate against the independent reference);
  * kernel discipline (adjtimex tick / freq) every sample.

Exit 0 = PASS, 1 = FAIL, 2 = cannot measure. Usage (inside WSL, as the campaign user):
    python3 scripts/check_clock.py [--duration 120] [--out data/validation/.../clock_gate.json]
            [--windows-python /mnt/c/.../python.exe]   (or $SMARTMALL_WINDOWS_PYTHON)
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall import clockcheck as CK  # noqa: E402

HOST_RATE_TOL = 0.001     # 0.1 % : guest raw/monotonic vs host QPC over the whole check
WINDOW_TOL = 0.002        # 0.2 % : one 4-s window, guest monotonic vs host QPC (= CK.RATE_TOL)
FLOW_TOL = 0.005          # 0.5 % : loopback counter rate vs offered, over host-QPC intervals
HELPER = ("import sys,time\n"
          "for _ in sys.stdin:\n"
          "    print(repr(time.perf_counter()), repr(time.time()), flush=True)\n")


class HostClock:
    """Long-lived Windows Python: one stdin line -> 'qpc_seconds unix_seconds'."""

    def __init__(self, exe):
        self.p = subprocess.Popen([exe, "-u", "-c", HELPER], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, bufsize=1)
        for _ in range(5):            # warm up the interop pipe
            self.read()

    def read(self):
        a = time.clock_gettime(time.CLOCK_MONOTONIC_RAW)
        self.p.stdin.write("\n"); self.p.stdin.flush()
        qpc, unix = map(float, self.p.stdout.readline().split())
        b = time.clock_gettime(time.CLOCK_MONOTONIC_RAW)
        return {"qpc": qpc, "unix": unix, "raw_mid": (a + b) / 2, "rtt": b - a}

    def best(self, n=7):
        """Lowest-latency sample of n (latency bounds the error at rtt/2)."""
        s = min((self.read() for _ in range(n)), key=lambda x: x["rtt"])
        s.update(CK.triplet()); s["raw"] = s["raw_mid"]       # guest clocks at (about) the same instant
        return s

    def close(self):
        self.p.stdin.close(); self.p.wait(timeout=5)


def lo_bytes():
    for line in open("/proc/net/dev"):
        if line.strip().startswith("lo:"):
            return int(line.split(":")[1].split()[0])


SENDER = ("import socket,sys,time\n"
          "rate=float(sys.argv[1]);port=int(sys.argv[2]);s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)\n"
          "p=b'x'*1200;iv=1200*8/(rate*1e6);n=time.monotonic()\n"
          "while True:\n"
          "    s.sendto(p,('127.0.0.1',port));n+=iv;d=n-time.monotonic()\n"
          "    time.sleep(d) if d>0 else None\n")
SINK = ("import socket,sys\ns=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.bind(('127.0.0.1',int(sys.argv[1])))\n"
        "while True: s.recv(2048)\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--duration", type=float, default=120.0)
    ap.add_argument("--window-s", type=float, default=4.0)
    ap.add_argument("--windows-python", default=None)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    # A Windows python.exe (via WSL interop): --windows-python, $SMARTMALL_WINDOWS_PYTHON, or PATH
    exe = args.windows_python or os.environ.get("SMARTMALL_WINDOWS_PYTHON") or shutil.which("python.exe")
    if not exe:
        print("no Windows python for the host reference", file=sys.stderr)
        sys.exit(2)
    host = HostClock(exe)
    procs = [subprocess.Popen([sys.executable, "-c", SINK, str(port)]) for port in (50107, 50108)]
    procs.append(subprocess.Popen([sys.executable, "-c", SENDER, "5", "50107"]))    # 5 Mb/s flow
    load = []
    res = {"duration_s": args.duration, "environment": CK.environment(), "steps": [], "windows": [],
           "discipline": []}
    try:
        time.sleep(1.0)
        h0 = host.best()
        m_start = time.monotonic()
        t = CK.triplet()                       # bracketed read: pre-emption is not a step
        base = t["real"] - t["mono"]
        res["unbracketed_reads"] = 0
        w_start = (host.read(), time.monotonic(), lo_bytes())
        w_loaded = False          # was any load running at any time inside the current window
        last_disc = 0.0
        while (el := time.monotonic() - m_start) < args.duration:
            t = CK.triplet()
            if t["span"] > CK.READ_SPAN_MAX_S:      # still pre-empted after retries: unusable sample
                res["unbracketed_reads"] += 1
                time.sleep(0.05)
                continue
            off = t["real"] - t["mono"]
            if abs(off - base) > CK.STEP_TOL_S:
                res["steps"].append({"t_s": round(el, 2), "step_s": round(off - base, 4)})
            base = off
            third = args.duration / 3
            if not load and third <= el < 2 * third:
                load = [subprocess.Popen(["sha256sum", "/dev/zero"]) for _ in range(2)]
                load.append(subprocess.Popen([sys.executable, "-c", SENDER, "40", "50108"]))
            if load and el >= 2 * third:
                for p in load:
                    p.kill()
                load = []
            w_loaded = w_loaded or bool(load)
            if el - last_disc >= 2.0:
                d = CK.kernel_discipline() or {}
                res["discipline"].append({"t_s": round(el, 1), "tick": d.get("tick"), "freq_ppm": d.get("freq_ppm")})
                last_disc = el
            if time.monotonic() - w_start[1] >= args.window_s:
                hs, mono, b = host.read(), time.monotonic(), lo_bytes()
                d_host = hs["qpc"] - w_start[0]["qpc"]
                d_mono = mono - w_start[1]
                res["windows"].append({"t_s": round(w_start[1] - m_start, 2), "host_qpc_s": round(d_host, 5),
                                       "guest_mono_s": round(d_mono, 5),
                                       "mono_vs_host": round(d_mono / d_host - 1, 6),
                                       "lo_mbps_host": round((b - w_start[2]) * 8 / d_host / 1e6, 4),
                                       "ref_rtt_s": round(max(hs["rtt"], w_start[0]["rtt"]), 5),
                                       "loaded": w_loaded or bool(load)})
                w_start = (hs, mono, b)
                w_loaded = bool(load)
            time.sleep(0.05)
        h1 = host.best()
    finally:
        for p in load + procs:
            p.kill()
        host.close()
    d_qpc = h1["qpc"] - h0["qpc"]
    unl = [w for w in res["windows"] if not w["loaded"]]
    # /proc/net/dev counts IP + UDP headers on loopback (1228 B per 1200-B payload), no link header:
    # measured 5.12 Mb/s for 5 Mb/s offered (2026-11-30); 1242 B was a bug (constant -1.13 %)
    wire = (1200 + 28) / 1200
    flow = [w["lo_mbps_host"] / (5 * wire) - 1 for w in unl[1:]]
    ticks = [d["tick"] for d in res["discipline"] if d["tick"] is not None]
    summ = {
        "host_qpc_elapsed_s": round(d_qpc, 4),
        "raw_vs_host": round((h1["raw"] - h0["raw"]) / d_qpc - 1, 6),
        "mono_vs_host": round((h1["mono"] - h0["mono"]) / d_qpc - 1, 6),
        "real_vs_host": round((h1["real"] - h0["real"]) / d_qpc - 1, 6),
        "host_unix_vs_qpc": round((h1["unix"] - h0["unix"]) / d_qpc - 1, 6),
        "reference_uncertainty": round((h0["rtt"] + h1["rtt"]) / 2 / d_qpc, 7),
        "realtime_steps": len(res["steps"]),
        "max_abs_step_s": max((abs(s["step_s"]) for s in res["steps"]), default=0.0),
        "windows": len(res["windows"]),
        "max_abs_window_mono_vs_host": max(abs(w["mono_vs_host"]) for w in res["windows"]),
        "flow_rate_dev_unloaded": [round(min(flow), 5), round(max(flow), 5)] if flow else None,
        "tick_range": [min(ticks), max(ticks)] if ticks else None,
    }
    fails = []
    if abs(summ["raw_vs_host"]) > HOST_RATE_TOL:
        fails.append(f"raw clock rate {100 * summ['raw_vs_host']:+.3f}% vs host")
    if abs(summ["mono_vs_host"]) > HOST_RATE_TOL:
        fails.append(f"monotonic rate {100 * summ['mono_vs_host']:+.3f}% vs host")
    if summ["realtime_steps"]:
        fails.append(f"{summ['realtime_steps']} realtime step(s) > {CK.STEP_TOL_S}s (max {summ['max_abs_step_s']}s)")
    if summ["max_abs_window_mono_vs_host"] > WINDOW_TOL:
        fails.append(f"a {args.window_s}-s window off by {100 * summ['max_abs_window_mono_vs_host']:.3f}% vs host")
    if flow and max(abs(x) for x in flow) > FLOW_TOL:
        fails.append(f"loopback flow rate off by up to {100 * max(abs(x) for x in flow):.2f}% vs host time")
    summ["verdict"] = "PASS" if not fails else "FAIL"
    summ["failures"] = fails
    res["summary"] = summ
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summ, indent=1))
    sys.exit(0 if not fails else 1)


if __name__ == "__main__":
    main()
