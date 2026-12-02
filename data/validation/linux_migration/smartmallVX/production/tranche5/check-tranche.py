"""Tranche acceptance over a campaign chain (main + resumes + retries), read-only.

usage: check-tranche.py K/N OUT.json EVIDENCE_DIR [EVIDENCE_DIR ...] [--accepted-disagreement=EXPERIMENT_ID ...]
--accepted-disagreement records an operator decision that a valid (audit PASS) run whose measured
observability disagrees with the design prediction is accepted as is; agreement is then reported, not enforced,
for that run only. Every other run still requires agreement.
Each EVIDENCE_DIR is a run-step.sh output (campaign.txt, re-audit/, analysis.json).
Exit 0 only if every planned key of the tranche has exactly one accepted, fully valid attempt.
"""
import importlib.util
import json
import statistics as stat
import sys
from pathlib import Path

ROOT = Path.cwd()
spec = importlib.util.spec_from_file_location("camp", ROOT / "scripts/run_small_scenario_campaign.py")
CAMP = importlib.util.module_from_spec(spec)
spec.loader.exec_module(CAMP)
spec = importlib.util.spec_from_file_location("build", ROOT / "scripts/build_small_dataset.py")
BUILD = importlib.util.module_from_spec(spec)
spec.loader.exec_module(BUILD)
from smartmall import topology as T  # noqa: E402

k, n = (int(x) for x in sys.argv[1].split("/"))
accepted_dis = {a.split("=", 1)[1] for a in sys.argv[3:] if a.startswith("--accepted-disagreement=")}
evidence_dirs = [a for a in sys.argv[3:] if not a.startswith("--")]
out_path = Path(sys.argv[2])
config_path = ROOT / "configs/large_phase4_dataset.json"
config = json.loads(config_path.read_text())
plan = [r for r in CAMP.expand_plan(config, T.load_topology(ROOT / "topologies/large.json"))
        if (r["repetition"] - 1) % n == k - 1]
plan_by_key = {CAMP.run_key(r): r for r in plan}
results, fails = [], []


def require(ok, label):
    results.append(("PASS" if ok else "FAIL", label))
    if not ok:
        fails.append(label)


candidates, rows, chain, verdict_changes = [], {}, [], []
for ev in map(Path, evidence_dirs):
    cdir = Path((ev / "campaign.txt").read_text().strip())
    m = json.loads((cdir / "manifest.json").read_text())
    chain.append(m)
    reaudit_dir = ev / "re-audit-corrected" if (ev / "re-audit-corrected").is_dir() else ev / "re-audit"
    analysis_file = ev / "analysis-corrected.json" if (ev / "analysis-corrected.json").is_file() else ev / "analysis.json"
    analysis = json.loads(analysis_file.read_text())
    agree = {x["experiment_id"]: x["agrees"] for x in analysis["design_comparison"]}
    require(m["config_sha256"] == CAMP.sha256(config_path) and m["seed"] == config["seed"],
            f"{m['campaign_id']}: config and seed")
    for rec in m["runs"]:
        eid = rec.get("experiment_id")
        reaudit = reaudit_dir / f"{eid}.json"
        a = json.loads(reaudit.read_text()) if eid and reaudit.is_file() else None
        # acceptance follows the independent re-audit with the current auditor, like the builder
        passed = bool(a and a["passed"])
        if a and a["passed"] != (rec.get("audit") == "PASS"):
            verdict_changes.append({"experiment_id": eid, "key": CAMP.run_key(rec),
                                    "collection_audit": rec.get("audit"), "current_audit": "PASS" if a["passed"] else "FAIL",
                                    "collection_failed_checks": rec.get("failed_checks")})
        candidates.append({"campaign_id": m["campaign_id"], "started_at_utc": m["started_at_utc"],
                           "order": rec["order"], "experiment_id": eid, "key": CAMP.run_key(rec),
                           "passed": passed})
        rows[eid] = (m, rec, a, agree.get(eid))
require(CAMP.lineage_problems(chain) == [], "closed lineage")
decision = BUILD.select_attempts(candidates)
accepted = {e for e, why in decision.items() if why is None}
by_key = {}
for c in candidates:
    if c["experiment_id"] in accepted:
        by_key.setdefault(c["key"], []).append(c["experiment_id"])
require(set(by_key) == set(plan_by_key) and all(len(v) == 1 for v in by_key.values()),
        f"{len(by_key)}/{len(plan_by_key)} planned keys with exactly one accepted attempt")

windows, clocks, guards, polls, agreement = [], [], [], [], []
for key, (eid,) in sorted(by_key.items()):
    m, rec, a, agrees = rows[eid]
    inc = json.loads((ROOT / rec["raw_relative_path"] / "incident.json").read_text())
    checks = {c["check"]: c["pass"] for c in a["checks"]}
    res = inc["cleanup"].get("resources_after_stop", {})
    ok = (checks.get("clock_integrity") and checks.get("cleanup_resources_and_ovs_health")
          and (agrees is True or (eid in accepted_dis and agrees is False)) and rec["run_seed"] == plan_by_key[key]["run_seed"] == inc["seed"]
          and not rec.get("post_run_cleanup") and not inc["cleanup"]["storm_guard"]["tripped"]
          and res.get("clean") is True and res.get("ovs_daemon_unchanged") is True)
    require(bool(ok), f"{eid} {key[0]}: re-audit, clock, OVS/cleanup, prediction, seed")
    agreement.append((eid, key[0], agrees))
    windows += [w["timing"] for w in inc["windows"]]
    clocks += [w["timing"]["clock"] for w in inc["windows"]]
    guards.append(inc["cleanup"]["storm_guard"]["peak_pps"])


def stats(v):
    v = sorted(v)
    return {"n": len(v), "min": v[0], "median": stat.median(v), "p95": v[int(.95 * (len(v) - 1))], "max": v[-1]}


rejected = [{"experiment_id": c["experiment_id"], "key": c["key"],
             "failed_checks": (rows[c["experiment_id"]][2] or {}).get("failed_checks"),
             "audit_at_collection": rows[c["experiment_id"]][1].get("audit")}
            for c in candidates if not c["passed"]]
summary = {
    "tranche": f"{k}/{n}", "campaigns": [m["campaign_id"] for m in chain],
    "attempts": len(candidates), "accepted": len(accepted), "rejected_attempts": rejected,
    "collection_vs_current_audit_changes": verdict_changes,
    "prediction_agreement": f"{sum(1 for x in agreement if x[2] is True)}/{len(agreement)}",
    "accepted_disagreements": [{"experiment_id": e, "condition_id": c, "operator_accepted": e in accepted_dis}
                               for e, c, a in agreement if a is not True],
    "duplicates_excluded": [e for e, why in decision.items() if why],
    "collection_s": stats([w[x] for w in windows for x in ("before_collect_s", "after_collect_s")]) if windows else None,
    "window_s": stats([w["total_s"] for w in windows]) if windows else None,
    "overruns": sum(1 for w in windows if w["overrun"]),
    "max_step_ms": 1000 * max(abs(c["step_s"]) for c in clocks) if clocks else None,
    "max_rate_dev_pct": 100 * max(abs(c["mono_rate_dev"]) for c in clocks) if clocks else None,
    "guard_peak_pps": max(guards) if guards else None,
    "results": results, "passed": not fails}
require(set(accepted_dis) <= {e for e, c, a in agreement if a is False}, "operator-accepted disagreements are accepted runs that disagree")
require(summary["overruns"] == 0, f"zero overruns across {len(windows)} accepted windows")
summary["results"], summary["passed"] = results, not fails
out_path.write_text(json.dumps(summary, indent=1, default=str) + "\n")
for verdict, label in results:
    if verdict == "FAIL" or "planned keys" in label or "overruns" in label or "lineage" in label:
        print(verdict, label)
for v in verdict_changes:
    print("VERDICT CHANGE (collection -> current auditor):", v["experiment_id"], v["collection_audit"], "->", v["current_audit"])
print(json.dumps({x: summary[x] for x in ("attempts", "accepted", "prediction_agreement", "accepted_disagreements", "overruns", "collection_s", "window_s",
                                          "max_step_ms", "max_rate_dev_pct", "guard_peak_pps")}, default=str))
print("TRANCHE", "PASS" if not fails else f"FAIL ({len(fails)})")
sys.exit(0 if not fails else 1)
