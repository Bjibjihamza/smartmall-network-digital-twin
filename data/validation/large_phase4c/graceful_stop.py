"""Stop a running campaign at an experiment boundary (LARGE Phase 4C, 2026-11-30). Run as root.

Waits until the manifest records one more completed run (that run is finished, audited and
logged), freezes the campaign process (SIGSTOP), and terminates it only if no new experiment
child has been started; otherwise it resumes the campaign and waits for the next boundary.
Never signals an experiment process, so Mininet always finishes and cleans up by itself.
"""
import glob
import json
import os
import signal
import sys
import time


def procs():
    out = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            cmd = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode()
            ppid = int(open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            continue
        out.append((int(pid), ppid, cmd))
    return out


def campaign_pid():
    c = [p for p, _, cmd in procs() if cmd.startswith("/usr/bin/python3 scripts/run_small_scenario_campaign.py")]
    return c[0] if c else None


def experiment_children(parent):
    return [p for p, pp, cmd in procs() if pp == parent and "run_small_scenario.py" in cmd]


manifest = sorted(glob.glob(sys.argv[1] + "/manifest.json"))[0]
n_runs = lambda: len(json.load(open(manifest))["runs"])  # noqa: E731
parent = campaign_pid()
if parent is None:
    print("no running campaign"); sys.exit(1)
n0 = n_runs()
print(f"{time.strftime('%H:%M:%S')} campaign pid {parent}, {n0} runs recorded; waiting for the next boundary", flush=True)
mtime = os.stat(manifest).st_mtime_ns
while True:
    time.sleep(0.002)
    m = os.stat(manifest).st_mtime_ns
    if m == mtime:
        continue
    mtime = m
    try:
        n = n_runs()
    except ValueError:
        continue                       # manifest being written
    if n <= n0:
        continue
    os.kill(parent, signal.SIGSTOP)
    time.sleep(0.05)
    kids = experiment_children(parent)
    if kids:
        print(f"{time.strftime('%H:%M:%S')} next experiment already started ({kids}); resuming, waiting for next boundary", flush=True)
        os.kill(parent, signal.SIGCONT)
        n0 = n
        continue
    os.kill(parent, signal.SIGTERM)
    os.kill(parent, signal.SIGCONT)
    print(f"{time.strftime('%H:%M:%S')} stopped at boundary after {n} recorded runs", flush=True)
    break
