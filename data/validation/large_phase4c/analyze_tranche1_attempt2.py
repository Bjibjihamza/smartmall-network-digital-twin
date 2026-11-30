"""Independent re-audit and failure classification of tranche-1 attempt 2 (read-only on raw data).

Usage: python data/validation/large_phase4c/analyze_tranche1_attempt2.py <campaign_dir> <out.json>
Compares timing with the Phase 4B precheck (same machine, accepted data).
"""
import glob
import json
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from smartmall import clockcheck as CK  # noqa: E402
from smartmall.audit import audit_experiment, auditor_version  # noqa: E402
from smartmall.paths import resolve  # noqa: E402

CLOCK = {"clock_integrity"}
TIMING = {"window_durations", "delta_durations", "no_sampling_overrun", "traffic_overlaps_windows"}


def timing_of(gt):
    ws = gt["windows"]
    t = [w["timing"] for w in ws]
    return {
        "window_total_s": [x["total_s"] for x in t],
        "before_collect_s": [x["before_collect_s"] for x in t],
        "after_collect_s": [x["after_collect_s"] for x in t],
        "probes_s": [x["probes_s"] for x in t],
        "lateness_s": [x["after_start_lateness_s"] for x in t],
        "overruns": sum(bool(x.get("overrun")) for x in t),
        "collect_duration_s": [x["collect_before"]["duration_s"] for x in t] + [x["collect_after"]["duration_s"] for x in t],
        "clock_steps_ms": [round(1000 * x["clock"]["step_s"], 2) for x in t if x.get("clock")],
        "clock_rate_dev_pct": [round(100 * x["clock"]["mono_rate_dev"], 4) for x in t if x.get("clock") and x["clock"].get("mono_rate_dev") is not None],
        "rstp_poll_median_s": (gt.get("rstp_timeline") or {}).get("poll_median_s"),
        "rstp_poll_max_s": (gt.get("rstp_timeline") or {}).get("poll_max_s"),
        "guard_peak_pps": ((gt.get("cleanup") or {}).get("storm_guard") or {}).get("peak_pps"),
        "bridges_after": (gt.get("cleanup") or {}).get("ovs_bridges_after_stop"),
    }


def classify(failed):
    f = set(failed)
    cats = []
    if f & CLOCK:
        cats.append("clock_integrity")
    if f & TIMING:
        cats.append("timing/overrun")
    other = f - CLOCK - TIMING
    if other:
        cats.append("network/other:" + ",".join(sorted(other)))
    return cats or ["none"]


def main():
    cdir, out = Path(sys.argv[1]), Path(sys.argv[2])
    m = json.loads((cdir / "manifest.json").read_text(encoding="utf-8"))
    rows = []
    for r in m["runs"]:
        raw = resolve(r["raw_relative_path"])
        gt = json.loads((raw / "incident.json").read_text(encoding="utf-8"))
        a = audit_experiment(raw)
        detail = {c["check"]: c["detail"] for c in a["checks"] if not c["pass"]}
        rows.append({"order": r["order"], "condition_id": r["condition"]["condition_id"],
                     "flow": r["condition"].get("flow_id"), "family": r["condition"].get("family"),
                     "fault": f"{r['fault_type']} {r['target'] or ''} {json.dumps(r['params']) if r['params'] else ''}".strip(),
                     "load": r["load_mbps"], "experiment_id": a["experiment_id"], "elapsed_s": r["elapsed_s"],
                     "audit_at_collection": r["audit"], "audit_now": "PASS" if a["passed"] else "FAIL",
                     "failed_checks": a["failed_checks"] if not a["passed"] else [],
                     "categories": classify(a["failed_checks"]) if not a["passed"] else [],
                     "failed_detail": detail, "timing": timing_of(gt),
                     "clock_env": gt.get("clock")})
    # precheck baseline (accepted data, same machine, 2026-11-29)
    pre = sorted(glob.glob(str(ROOT / "data/campaigns/campaign_LARGE_phase4_precheck_*")))[-1]
    pm = json.loads((Path(pre) / "manifest.json").read_text(encoding="utf-8"))
    base = {"window_total_s": [], "before_collect_s": [], "probes_s": [], "collect_duration_s": [], "elapsed_s": []}
    for r in pm["runs"]:
        gt = json.loads((resolve(r["raw_relative_path"]) / "incident.json").read_text(encoding="utf-8"))
        t = timing_of(gt)
        for k in ("window_total_s", "before_collect_s", "probes_s", "collect_duration_s"):
            base[k] += t[k]
        base["elapsed_s"].append(r["elapsed_s"])

    def stats(xs):
        xs = [x for x in xs if x is not None]
        return {"n": len(xs), "median": round(st.median(xs), 4), "p95": round(sorted(xs)[int(0.95 * (len(xs) - 1))], 4),
                "max": round(max(xs), 4)} if xs else None
    cur = {k: [] for k in base}
    for x in rows:
        for k in ("window_total_s", "before_collect_s", "probes_s", "collect_duration_s"):
            cur[k] += x["timing"][k]
        cur["elapsed_s"].append(x["elapsed_s"])
    res = {"auditor_sha256": auditor_version(), "campaign_id": m["campaign_id"], "runs": rows,
           "summary": {"runs": len(rows), "pass": sum(x["audit_now"] == "PASS" for x in rows),
                       "audit_consistent_with_collection": all(x["audit_now"] == x["audit_at_collection"] for x in rows),
                       "by_category": {c: sum(c in "|".join(x["categories"]) for x in rows)
                                       for c in ("clock_integrity", "timing/overrun", "network/other")},
                       "timing_attempt2": {k: stats(v) for k, v in cur.items()},
                       "timing_precheck": {k: stats(v) for k, v in base.items()}}}
    out.write_text(json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps(res["summary"], indent=1))
    for x in rows:
        print(f"#{x['order']:03d} {x['condition_id']} {x['fault'][:34]:34s} L{x['load']:>2} {x['audit_now']} {x['categories']} "
              f"win_max={max(x['timing']['window_total_s']):.2f} steps_ms={[s for s in x['timing']['clock_steps_ms'] if abs(s) > 1]} "
              f"elapsed={x['elapsed_s']}")


if __name__ == "__main__":
    main()
