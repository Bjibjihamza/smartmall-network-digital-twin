#!/usr/bin/env python3
"""Campaign-level clock gate (LARGE Phase 4C). Read-only: changes no setting.

The per-window audit check (smartmall.clockcheck, `clock_integrity`) compares the machine's own
clocks with each other. It cannot see a machine whose WHOLE timebase runs at the wrong rate, so
this gate compares it with an INDEPENDENT reference. Two references (same thresholds):

* ``windows-qpc`` (WSL2): the Windows host's QueryPerformanceCounter, read through a
  long-lived Windows helper process (~1 ms round trip). Precise enough for every 4-s window.
* ``ntp`` (native or remote Linux): an SNTP consensus of several public servers, timestamped on
  CLOCK_MONOTONIC_RAW. Its uncertainty (a few ms per sample, about 10-30 ppm over 300 s) is fine
  for the rate over the whole gate but too coarse for a 4-s window. So, in this mode, windows
  and the loopback flow are timed on CLOCK_MONOTONIC_RAW, and RAW itself must first pass the
  rate check against NTP. This is the same two-level logic as the per-run audit.

``auto`` picks windows-qpc when a Windows python.exe is reachable (WSL2), ntp otherwise.

Measured for DURATION seconds (load in the middle third: CPU burners + 40 Mb/s loopback UDP,
both in separate processes so they do not stall this sampler):
  * CLOCK_MONOTONIC_RAW, CLOCK_MONOTONIC and CLOCK_REALTIME rates vs the reference;
  * realtime steps larger than STEP_TOL_S (bracketed reads: a pre-emption is not a step);
  * consecutive 4-s windows: monotonic duration vs the window reference;
  * a 5 Mb/s loopback UDP flow paced by the machine's timers, its byte rate over window-reference
    intervals (a counter-derived rate);
  * kernel discipline (adjtimex tick / freq) every 2 s.

Exit 0 = PASS, 1 = FAIL, 2 = cannot measure. Usage (as the campaign user):
    python3 scripts/check_clock.py [--duration 300] [--reference auto|windows-qpc|ntp]
            [--ntp-servers time.google.com,time.cloudflare.com,pool.ntp.org]
            [--windows-python /mnt/c/.../python.exe]   (or $SMARTMALL_WINDOWS_PYTHON)
            [--out data/validation/.../clock_gate.json]
"""
import argparse
import json
import os
import shutil
import socket
import statistics
import struct
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall import clockcheck as CK  # noqa: E402

HOST_RATE_TOL = 0.001     # 0.1 % : raw/monotonic vs the reference over the whole check
WINDOW_TOL = 0.002        # 0.2 % : one 4-s window, monotonic vs the window reference (= CK.RATE_TOL)
FLOW_TOL = 0.005          # 0.5 % : loopback counter rate vs offered, over window-reference intervals
NTP_SERVERS = ("time.google.com", "time.cloudflare.com", "pool.ntp.org")
NTP_DELTA = 2208988800
RAW = getattr(time, "CLOCK_MONOTONIC_RAW", None)   # Linux only; the module stays importable for tests
HELPER = ("import sys,time\n"
          "for _ in sys.stdin:\n"
          "    print(repr(time.perf_counter()), repr(time.time()), flush=True)\n")


class QPCReference:
    """Windows host QPC through a long-lived Windows Python (WSL2 only)."""
    name, per_window = "windows-qpc", True

    def __init__(self, exe):
        self.p = subprocess.Popen([exe, "-u", "-c", HELPER], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, bufsize=1)
        for _ in range(5):            # warm up the interop pipe
            self.read()

    def read(self):
        a = time.clock_gettime(RAW)
        self.p.stdin.write("\n"); self.p.stdin.flush()
        qpc, unix = map(float, self.p.stdout.readline().split())
        b = time.clock_gettime(RAW)
        return {"t": qpc, "unix": unix, "raw_mid": (a + b) / 2, "rtt": b - a}

    def best(self, n=7):
        """Lowest-latency sample of n (latency bounds the error at rtt/2)."""
        s = min((self.read() for _ in range(n)), key=lambda x: x["rtt"])
        s.update(CK.triplet()); s["raw"] = s["raw_mid"]       # machine clocks at (about) the same instant
        return s

    @staticmethod
    def elapsed(h0, h1):
        return h1["t"] - h0["t"], (h0["rtt"] + h1["rtt"]) / 2

    def close(self):
        self.p.stdin.close(); self.p.wait(timeout=5)


def ntp_theta(t0, t1, t2, t3):
    """RFC 4330 clock offset (server - local) and round-trip delay; t0/t3 local, t1/t2 server."""
    return ((t1 - t0) + (t2 - t3)) / 2, (t3 - t0) - (t2 - t1)


def sntp_raw(server, timeout=2.0):
    """One SNTP exchange timestamped on CLOCK_MONOTONIC_RAW: (theta, delay, raw_mid, stratum).
    theta = server time - raw time (a large constant plus the RAW drift; only differences matter)."""
    pkt = bytearray(48); pkt[0] = 0x23                      # LI=0, VN=4, mode=3 (client)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(timeout)
        t0 = time.clock_gettime(RAW)
        s.sendto(pkt, (server, 123))
        data, _ = s.recvfrom(48)
        t3 = time.clock_gettime(RAW)
    stamp = lambda off: (lambda sec, frac: sec - NTP_DELTA + frac / 2 ** 32)(*struct.unpack("!II", data[off:off + 8]))  # noqa: E731
    theta, delay = ntp_theta(t0, stamp(32), stamp(40), t3)
    return theta, delay, (t0 + t3) / 2, data[1]


class NTPReference:
    """SNTP consensus of several servers (native or remote Linux). Rate over the whole gate only."""
    name, per_window = "ntp", False

    def __init__(self, servers):
        self.servers = list(servers)

    def best(self, n=6):
        per = {}
        for srv in self.servers:
            got = []
            for _ in range(n):
                try:
                    theta, delay, mid, stratum = sntp_raw(srv)
                    if 0 < stratum < 16:
                        got.append((delay, theta))
                except OSError:
                    pass
                time.sleep(0.2)
            if got:
                delay, theta = min(got)                     # lowest delay = least asymmetry error
                per[srv] = {"theta": theta, "delay": delay}
        if len(per) < 2:
            raise RuntimeError(f"fewer than 2 NTP servers answered: {sorted(per)}")
        s = CK.triplet()
        return {"per_server": per, "raw": s["raw"], "mono": s["mono"], "real": s["real"], "unix": s["real"],
                "rtt": max(v["delay"] for v in per.values())}

    @staticmethod
    def elapsed(h0, h1):
        """Reference elapsed = RAW elapsed + median change of (server - RAW) over common servers.
        Uncertainty bound: half the worst round trip at each end."""
        common = sorted(set(h0["per_server"]) & set(h1["per_server"]))
        if len(common) < 2:
            raise RuntimeError("fewer than 2 NTP servers answered at both ends")
        drift = statistics.median(h1["per_server"][s]["theta"] - h0["per_server"][s]["theta"] for s in common)
        return (h1["raw"] - h0["raw"]) + drift, (h0["rtt"] + h1["rtt"]) / 2

    def close(self):
        pass


def window_reference_reader(ref):
    """Callable -> {"t", "rtt"} used at 4-s window boundaries (QPC, or RAW in ntp mode)."""
    if ref.per_window:
        return ref.read
    return lambda: {"t": time.clock_gettime(RAW), "rtt": 0.0}


def evaluate(summ, window_s=4.0):
    """Gate verdict from a summary; thresholds are the module constants (never relaxed here)."""
    fails = []
    unc = summ["reference_uncertainty"]       # worst-case bound on the reference's rate error
    if unc > HOST_RATE_TOL / 2:
        fails.append(f"reference too uncertain ({1e6 * unc:.0f} ppm > {1e6 * HOST_RATE_TOL / 2:.0f}): "
                     f"lengthen --duration or use closer NTP servers")
    # conservative: a rate passes only if it is within tolerance even at the edge of the uncertainty
    if abs(summ["raw_vs_host"]) + unc > HOST_RATE_TOL:
        fails.append(f"raw clock rate {100 * summ['raw_vs_host']:+.3f}% (+/-{100 * unc:.3f}%) vs reference")
    if abs(summ["mono_vs_host"]) + unc > HOST_RATE_TOL:
        fails.append(f"monotonic rate {100 * summ['mono_vs_host']:+.3f}% (+/-{100 * unc:.3f}%) vs reference")
    if summ["realtime_steps"]:
        fails.append(f"{summ['realtime_steps']} realtime step(s) > {CK.STEP_TOL_S}s (max {summ['max_abs_step_s']}s)")
    if summ["max_abs_window_mono_vs_host"] > WINDOW_TOL:
        fails.append(f"a {window_s}-s window off by {100 * summ['max_abs_window_mono_vs_host']:.3f}% vs window reference")
    flow = summ.get("flow_rate_dev_unloaded")
    if flow and max(abs(x) for x in flow) > FLOW_TOL:
        fails.append(f"loopback flow rate off by up to {100 * max(abs(x) for x in flow):.2f}%")
    return fails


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


def make_reference(args):
    exe = args.windows_python or os.environ.get("SMARTMALL_WINDOWS_PYTHON") or shutil.which("python.exe")
    kind = args.reference
    if kind == "auto":
        kind = "windows-qpc" if exe else "ntp"
    if kind == "windows-qpc":
        if not exe:
            raise RuntimeError("no Windows python.exe for the windows-qpc reference")
        return QPCReference(exe)
    return NTPReference([s.strip() for s in args.ntp_servers.split(",") if s.strip()])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--duration", type=float, default=120.0)
    ap.add_argument("--window-s", type=float, default=4.0)
    ap.add_argument("--reference", choices=("auto", "windows-qpc", "ntp"), default="auto")
    ap.add_argument("--ntp-servers", default=",".join(NTP_SERVERS))
    ap.add_argument("--windows-python", default=None)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    if RAW is None:
        print("cannot measure: CLOCK_MONOTONIC_RAW unavailable (run on Linux)", file=sys.stderr)
        sys.exit(2)
    try:
        ref = make_reference(args)
        h0 = ref.best()
    except (RuntimeError, OSError) as exc:
        print(f"cannot measure: {exc}", file=sys.stderr)
        sys.exit(2)
    win_ref = window_reference_reader(ref)
    procs = [subprocess.Popen([sys.executable, "-c", SINK, str(port)]) for port in (50107, 50108)]
    procs.append(subprocess.Popen([sys.executable, "-c", SENDER, "5", "50107"]))    # 5 Mb/s flow
    load = []
    res = {"duration_s": args.duration, "reference": ref.name, "environment": CK.environment(),
           "steps": [], "windows": [], "discipline": [], "unbracketed_reads": 0}
    try:
        time.sleep(1.0)
        m_start = time.monotonic()
        t = CK.triplet()                       # bracketed read: pre-emption is not a step
        base = t["real"] - t["mono"]
        w_start = (win_ref(), time.monotonic(), lo_bytes())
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
                hs, mono, b = win_ref(), time.monotonic(), lo_bytes()
                d_ref = hs["t"] - w_start[0]["t"]
                d_mono = mono - w_start[1]
                res["windows"].append({"t_s": round(w_start[1] - m_start, 2), "ref_s": round(d_ref, 5),
                                       "mono_s": round(d_mono, 5),
                                       "mono_vs_host": round(d_mono / d_ref - 1, 6),
                                       "lo_mbps_host": round((b - w_start[2]) * 8 / d_ref / 1e6, 4),
                                       "ref_rtt_s": round(max(hs["rtt"], w_start[0]["rtt"]), 5),
                                       "loaded": w_loaded or bool(load)})
                w_start = (hs, mono, b)
                w_loaded = bool(load)
            time.sleep(0.05)
        h1 = ref.best()
    except (RuntimeError, OSError) as exc:
        print(f"cannot measure: {exc}", file=sys.stderr)
        sys.exit(2)
    finally:
        for p in load + procs:
            p.kill()
        ref.close()
    d_ref, rtt = ref.elapsed(h0, h1)
    unl = [w for w in res["windows"] if not w["loaded"]]
    # /proc/net/dev counts IP + UDP headers on loopback (1228 B per 1200-B payload), no link header:
    # measured 5.12 Mb/s for 5 Mb/s offered (2026-11-30); 1242 B was a bug (constant -1.13 %)
    wire = (1200 + 28) / 1200
    flow = [w["lo_mbps_host"] / (5 * wire) - 1 for w in unl[1:]]
    ticks = [d["tick"] for d in res["discipline"] if d["tick"] is not None]
    summ = {
        "reference": ref.name,
        "window_reference": "windows-qpc" if ref.per_window else "monotonic_raw (validated against ntp)",
        "reference_elapsed_s": round(d_ref, 4),
        "raw_vs_host": round((h1["raw"] - h0["raw"]) / d_ref - 1, 6),
        "mono_vs_host": round((h1["mono"] - h0["mono"]) / d_ref - 1, 6),
        "real_vs_host": round((h1["real"] - h0["real"]) / d_ref - 1, 6),
        "reference_uncertainty": round(rtt / d_ref, 7),
        "realtime_steps": len(res["steps"]),
        "max_abs_step_s": max((abs(s["step_s"]) for s in res["steps"]), default=0.0),
        "windows": len(res["windows"]),
        "max_abs_window_mono_vs_host": max(abs(w["mono_vs_host"]) for w in res["windows"]),
        "flow_rate_dev_unloaded": [round(min(flow), 5), round(max(flow), 5)] if flow else None,
        "tick_range": [min(ticks), max(ticks)] if ticks else None,
        "unbracketed_reads": res["unbracketed_reads"],
    }
    fails = evaluate(summ, args.window_s)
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
