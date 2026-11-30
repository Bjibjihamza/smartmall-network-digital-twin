"""WSL clock validation (read-only; changes no setting).

1. Every 0.1 s for DURATION s: CLOCK_REALTIME - CLOCK_MONOTONIC; any jump > 20 ms is a step.
2. Host reference: Windows UTC via interop at the start, middle and end; guest elapsed
   (monotonic and realtime) vs host elapsed.
3. Representative load in the middle third: 2 CPU burners + UDP sender at 40 Mb/s on lo.
4. Repeated 4-s windows: realtime and monotonic elapsed per window, and the lo byte-counter
   rate of a 5 Mb/s UDP flow measured per window (counter rate vs offered).
"""
import json, os, socket, subprocess, sys, threading, time

DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 300
OUT = sys.argv[2] if len(sys.argv) > 2 else "/dev/stdout"
PS = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"


def host():
    a = time.monotonic(); r = time.time()
    out = subprocess.run([PS, "-NoProfile", "-c", "[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()"],
                         capture_output=True, text=True).stdout.strip()
    b = time.monotonic()
    return {"host": int(out) / 1000.0, "mono": (a + b) / 2, "real": r + (b - a) / 2, "latency": b - a}


stop = threading.Event()


def burner():
    x = 0
    while not stop.is_set():
        x += 1


def udp_sender(rate_mbps, port, ev):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    payload = b"x" * 1200
    interval = 1200 * 8 / (rate_mbps * 1e6)
    nxt = time.monotonic()
    while not ev.is_set():
        s.sendto(payload, ("127.0.0.1", port))
        nxt += interval
        d = nxt - time.monotonic()
        if d > 0:
            time.sleep(d)


def lo_bytes():
    for line in open("/proc/net/dev"):
        if line.strip().startswith("lo:"):
            return int(line.split(":")[1].split()[0])


res = {"duration_s": DURATION, "host_refs": [], "steps": [], "windows": []}
res["host_refs"].append(host())
r0, m0 = time.time(), time.monotonic()
base = r0 - m0
load_ev = threading.Event()
loaded = False
t_end = m0 + DURATION
win_start = None
flow_ev = threading.Event()
threading.Thread(target=udp_sender, args=(5, 50007, flow_ev), daemon=True).start()   # 5 Mb/s flow
rx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); rx.bind(("127.0.0.1", 50007)); rx.setblocking(False)
rx2 = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); rx2.bind(("127.0.0.1", 50008)); rx2.setblocking(False)
mid_done = False
while time.monotonic() < t_end:
    now_m = time.monotonic(); now_r = time.time()
    off = now_r - now_m
    if abs(off - base) > 0.02:
        res["steps"].append({"t_s": round(now_m - m0, 2), "step_s": round(off - base, 4), "loaded": loaded})
        base = off
    el = now_m - m0
    if not loaded and DURATION / 3 <= el < 2 * DURATION / 3:
        loaded = True
        for _ in range(2):
            threading.Thread(target=burner, daemon=True).start()
        threading.Thread(target=udp_sender, args=(40, 50008, load_ev), daemon=True).start()
    if loaded and el >= 2 * DURATION / 3:
        stop.set(); load_ev.set(); loaded = False
    if not mid_done and el >= DURATION / 2:
        mid_done = True
        res["host_refs"].append(host())
    # 4-s windows
    if win_start is None:
        win_start = (now_m, now_r, lo_bytes(), loaded)
    elif now_m - win_start[0] >= 4.0:
        b = lo_bytes()
        dm, dr = now_m - win_start[0], now_r - win_start[1]
        res["windows"].append({"t_s": round(win_start[0] - m0, 2), "mono_s": round(dm, 4), "real_s": round(dr, 4),
                               "lo_mbps_by_real": round((b - win_start[2]) * 8 / dr / 1e6, 3),
                               "loaded": win_start[3] or loaded})
        win_start = (now_m, now_r, b, loaded)
    for s_ in (rx, rx2):
        try:
            while True:
                s_.recv(2048)
        except BlockingIOError:
            pass
    time.sleep(0.1)
flow_ev.set(); stop.set(); load_ev.set()
res["host_refs"].append(host())
h = res["host_refs"]
res["summary"] = {
    "host_elapsed_s": round(h[-1]["host"] - h[0]["host"], 3),
    "guest_mono_elapsed_s": round(h[-1]["mono"] - h[0]["mono"], 3),
    "guest_real_elapsed_s": round(h[-1]["real"] - h[0]["real"], 3),
    "mono_rate_vs_host_pct": round(100 * ((h[-1]["mono"] - h[0]["mono"]) / (h[-1]["host"] - h[0]["host"]) - 1), 3),
    "real_minus_host_offset_s": [round(x["real"] - x["host"], 3) for x in h],
    "max_interop_latency_s": round(max(x["latency"] for x in h), 3),
    "n_steps": len(res["steps"]),
    "n_windows": len(res["windows"]),
    "window_real_s_min_max": [min(w["real_s"] for w in res["windows"]), max(w["real_s"] for w in res["windows"])],
    "window_real_minus_mono_max_abs_s": max(abs(w["real_s"] - w["mono_s"]) for w in res["windows"]),
}
json.dump(res, open(OUT, "w"), indent=1)
print(json.dumps(res["summary"], indent=1))
