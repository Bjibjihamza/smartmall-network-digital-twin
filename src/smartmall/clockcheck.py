"""Clock integrity of a measurement window (LARGE Phase 4C).

Three clocks, three roles:

* CLOCK_REALTIME (``time.time``, bash ``$EPOCHREALTIME``): absolute timestamps for traceability
  and cross-process alignment (collector samples, ping, iperf3 intervals, RSTP timeline). It
  can be STEPPED by time synchronisation.
* CLOCK_MONOTONIC (``time.monotonic``): elapsed time and scheduling (how long to sleep until the
  end of a window). Never stepped, but its RATE is disciplined by the kernel (adjtimex tick and
  frequency): NTP-style slewing legitimately changes it by up to 500 ppm.
* CLOCK_MONOTONIC_RAW: the undisciplined hardware timebase; the reference used here to detect a
  disciplined rate that is far outside normal slewing.

A window is clock-consistent when, between its start and end:
  - REALTIME advanced like MONOTONIC (no step):     |d_real - d_mono| <= STEP_TOL_S
  - MONOTONIC ran at the RAW rate (no large slew):  |d_mono / d_raw - 1| <= RATE_TOL

What this does NOT do: it cannot make a mis-rated kernel clock accurate. Kernel timers (sleep,
netem delay, tbf/htb rate, iperf3 pacing) all run on the disciplined kernel clock; when its rate
is wrong, the emulation itself runs at the wrong rate and no user-space timestamp can correct
that. Such windows are detected and the experiment is rejected. The RAW clock is in turn only
trusted after the campaign-level check against an independent reference (scripts/check_clock.py).
"""
import time
from pathlib import Path

STEP_TOL_S = 0.005     # a realtime step larger than this inside a window invalidates it
RATE_TOL = 0.002       # 0.2 % = 2000 ppm, 4x the 500 ppm maximum of normal NTP slewing

_RAW = getattr(time, "CLOCK_MONOTONIC_RAW", None)


READ_SPAN_MAX_S = 0.0005   # a triplet whose reads took longer was pre-empted: read again


def triplet(max_tries=5):
    """(realtime, monotonic, monotonic_raw) at (about) one instant; raw is None where unsupported.

    The realtime and raw reads are bracketed by two monotonic reads, and the monotonic value is
    their midpoint. If the process was pre-empted inside the bracket (span > READ_SPAN_MAX_S),
    the triplet is read again: otherwise a pre-emption of a few ms would look like a realtime
    "step" of that size (observed 2026-11-30: -5.1 ms then +5.1 ms 50 ms later, net zero).
    "span" is the bracket of the returned read.
    """
    for _ in range(max_tries):
        m1 = time.monotonic()
        real = time.time()
        raw = time.clock_gettime(_RAW) if _RAW is not None else None
        m2 = time.monotonic()
        if m2 - m1 <= READ_SPAN_MAX_S:
            break
    return {"real": round(real, 6), "mono": round((m1 + m2) / 2, 6),
            "raw": round(raw, 6) if raw is not None else None, "span": round(m2 - m1, 7)}


def interval(start, end):
    """Elapsed time on each clock between two triplets, the realtime step and the rate deviation."""
    d_real = end["real"] - start["real"]
    d_mono = end["mono"] - start["mono"]
    out = {"real_s": round(d_real, 6), "mono_s": round(d_mono, 6),
           "step_s": round(d_real - d_mono, 6)}
    if start.get("raw") is not None and end.get("raw") is not None and end["raw"] > start["raw"]:
        d_raw = end["raw"] - start["raw"]
        out["raw_s"] = round(d_raw, 6)
        out["mono_rate_dev"] = round(d_mono / d_raw - 1, 6)
    else:
        out["raw_s"] = None
        out["mono_rate_dev"] = None
    return out


def assess_windows(windows, step_tol_s=STEP_TOL_S, rate_tol=RATE_TOL):
    """windows: [{"window_id", "timing": {"clock": {"start": triplet, "end": triplet}}}].

    Returns (ok, detail) where detail lists the offending windows. Windows without a clock record
    make the whole assessment not applicable (returns (None, ...)): older incidents are not
    re-judged on data they never recorded.
    """
    bad = []
    worst_step = worst_rate = 0.0
    for w in windows:
        clk = (w.get("timing") or {}).get("clock")
        if not clk:
            return None, "no clock record"
        iv = interval(clk["start"], clk["end"])
        worst_step = max(worst_step, abs(iv["step_s"]))
        reasons = []
        if abs(iv["step_s"]) > step_tol_s:
            reasons.append(f"realtime step {iv['step_s']:+.4f}s")
        if iv["mono_rate_dev"] is None:
            reasons.append("no raw clock")
        else:
            worst_rate = max(worst_rate, abs(iv["mono_rate_dev"]))
            if abs(iv["mono_rate_dev"]) > rate_tol:
                reasons.append(f"monotonic rate {100 * iv['mono_rate_dev']:+.3f}% vs raw")
        if reasons:
            bad.append(f"{w['window_id']}: {', '.join(reasons)}")
    detail = (f"max |step|={worst_step:.4f}s (tol {step_tol_s}), max |rate dev|={100 * worst_rate:.3f}% "
              f"(tol {100 * rate_tol:.1f}%)" + (f"; {'; '.join(bad)}" if bad else ""))
    return not bad, detail


def kernel_discipline():
    """Read-only adjtimex(2) snapshot: tick (us per jiffy, nominal 10000 at HZ=100 -> rate
    = tick/10000) and frequency offset (ppm). None where unavailable (non-Linux)."""
    try:
        import ctypes

        class _Timex(ctypes.Structure):
            _fields_ = [("modes", ctypes.c_uint), ("offset", ctypes.c_long), ("freq", ctypes.c_long),
                        ("maxerror", ctypes.c_long), ("esterror", ctypes.c_long), ("status", ctypes.c_int),
                        ("constant", ctypes.c_long), ("precision", ctypes.c_long),
                        ("tolerance", ctypes.c_long), ("time_sec", ctypes.c_long),
                        ("time_usec", ctypes.c_long), ("tick", ctypes.c_long), ("ppsfreq", ctypes.c_long),
                        ("jitter", ctypes.c_long), ("shift", ctypes.c_int), ("stabil", ctypes.c_long),
                        ("jitcnt", ctypes.c_long), ("calcnt", ctypes.c_long), ("errcnt", ctypes.c_long),
                        ("stbcnt", ctypes.c_long), ("tai", ctypes.c_int), ("_pad", ctypes.c_int * 11)]
        tx = _Timex()                                   # modes = 0: read only
        state = ctypes.CDLL("libc.so.6", use_errno=True).adjtimex(ctypes.byref(tx))
        return {"state": state, "tick": tx.tick, "freq_ppm": round(tx.freq / 65536, 3), "status": tx.status}
    except (OSError, AttributeError):
        return None


def environment():
    """Clock environment of a run (traceability only; never used to correct measurements)."""
    try:
        src = Path("/sys/devices/system/clocksource/clocksource0/current_clocksource").read_text().strip()
    except OSError:
        src = None
    return {"clocksource": src, "kernel_discipline": kernel_discipline(), "triplet": triplet()}
