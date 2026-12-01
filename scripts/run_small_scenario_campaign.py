#!/usr/bin/env python3
"""Config-driven scenario campaign (any supported topology; SMALL = small_scenario_v2).

    python3 scripts/run_small_scenario_campaign.py configs/small_stageB_pilot.json --dry-run
    sudo /usr/bin/python3 scripts/run_small_scenario_campaign.py configs/small_stageB_pilot.json
    python3 scripts/run_small_scenario_campaign.py configs/large_phase1_dryrun.json --dry-run

Optional campaign-level keys (all validated against the selected topology; absent keys keep
the validated SMALL behaviour): "topology" (JSON path, default topologies/small.json),
"traffic" {"flow_source", "flow_target"}, "probe" {"policy": all_pairs | explicit |
access_coverage, "pairs": [[a, b], ...]}, "forwarding" {"mode": tree | static_tree | stp |
rstp, "blocked_links": [...]}, and protocol "transient_grace_windows". A campaign whose
topology cannot be instantiated safely (Layer-2 cycles, Phase 1) runs as --dry-run only.

Each run is an independent Mininet instantiation executed as a separate
process (scripts/run_small_scenario.py). Run order is shuffled with the
documented campaign seed; every run gets its own derived seed. Raw folders are
never overwritten; failed runs stay listed in the manifest as evidence.
Every completed run is audited (src/smartmall/audit.py).

Targeted retries (LARGE Phase 4C): --retry-of CAMPAIGN [CAMPAIGN ...] re-runs, as a NEW linked
campaign, the (condition_id, repetition) keys of those campaigns that have no PASS attempt yet,
with the original seed and repetition (same config, checked by SHA-256). --conditions restricts
the selection; --max-attempts bounds the total attempts per key (default 3, at most 5). Earlier
attempts are never touched; the dataset builder accepts the first PASS attempt per key.

Interrupted campaigns (LARGE Phase 4 production): --resume-of CAMPAIGN [CAMPAIGN ...] runs, as a
NEW linked campaign ("_resume", manifest field "resume"), the planned keys of the same config and
--tranche that have NO manifest row in the given chain, with the plan's seeds, repetitions and
order. Keys with any row (PASS or not) are never resumed; non-PASS ones go to --retry-of. The
chain (interrupted campaign + all its retries/resumes) must be complete, must not contain an
excluded campaign, and no campaign may still be running. Raw folders of the interrupted campaign
without a manifest row are listed as evidence only. Resume first, then retry, never both at once;
interrupted manifests are never edited.
"""
import argparse
import csv
import hashlib
import json
import os
import random
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall import experiment as X  # noqa: E402
from smartmall import topology as topo  # noqa: E402
from smartmall.audit import audit_experiment  # noqa: E402

RUNNER = ROOT / "scripts" / "run_small_scenario.py"
CAMPAIGN_ROOT = ROOT / "data" / "campaigns"
AUDIT_ROOT = ROOT / "data" / "audits"
EST_SECONDS_BASE = 22.0          # Mininet start/stop, pingAll, recovery check, settles
EST_KB_IDLE, EST_KB_LOAD = 110, 230
# Uncalibrated scaling beyond SMALL (12 interfaces, 6 pairs): each extra interface costs ~4
# sampling commands per window (ip/tc before+after) at ~12 ms; zero for SMALL.
EST_S_PER_EXTRA_INTF_WINDOW = 4 * 0.012
CAMPAIGN_KEYS = {"campaign_name", "description", "seed", "repeats", "loads_mbps", "protocol",
                 "scenarios", "topology", "traffic", "probe", "forwarding", "flows", "design"}
# Keys of a scenario entry in a multi-flow ("flows") campaign (validated; legacy configs untouched)
ENTRY_KEYS = {"fault_type", "target", "params", "loads_mbps", "protocol", "flow", "condition"}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def expand_plan(config, spec):
    unknown = set(config) - CAMPAIGN_KEYS
    if unknown:
        raise X.ConfigError(f"unknown campaign keys {sorted(unknown)}")
    proto = config.get("protocol", {})
    traffic = config.get("traffic", {})
    flows = config.get("flows")
    if flows is not None and traffic:
        raise X.ConfigError("use either 'traffic' (one flow) or 'flows' (named flows), not both")
    runs = []
    seen_conditions = set()
    for entry in config["scenarios"]:
        loads = entry.get("loads_mbps", config.get("loads_mbps", [0]))
        params = entry.get("params", {})
        flow_id = None
        if flows is not None:
            bad = set(entry) - ENTRY_KEYS
            if bad:
                raise X.ConfigError(f"unknown scenario keys {sorted(bad)} in {entry}")
            flow_id = entry.get("flow")
            if flow_id is not None and flow_id not in flows:
                raise X.ConfigError(f"unknown flow {flow_id!r}; defined: {sorted(flows)}")
            src, dst = (flows[flow_id]["source"], flows[flow_id]["target"]) if flow_id else (None, None)
        else:
            src, dst = traffic.get("flow_source"), traffic.get("flow_target")
        for load in loads:
            run_proto = {**proto, **entry.get("protocol", {})}
            if flows is not None and int(load) > 0 and flow_id is None:
                raise X.ConfigError(f"load {load} needs a 'flow' in {entry}")
            plan = X.build_plan(spec, entry["fault_type"], entry.get("target"), params, int(load),
                                src if int(load) > 0 or flows is None else None,
                                dst if int(load) > 0 or flows is None else None,
                                config.get("probe"), config.get("forwarding"), run_proto)
            condition = None
            if flows is not None:
                key = json.dumps([plan["scenario"]["fault_type"], plan["scenario"]["target"],
                                  plan["scenario"]["params"], flow_id if int(load) > 0 else None, int(load)],
                                 sort_keys=True)
                cid = "c_" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:10]
                if cid in seen_conditions:
                    raise X.ConfigError(f"duplicate experimental condition {key}")
                seen_conditions.add(cid)
                condition = {"condition_id": cid, "flow_id": flow_id if int(load) > 0 else None,
                             **(entry.get("condition") or {})}
            for rep in range(1, config.get("repeats", 1) + 1):
                run = {"scenario": plan["scenario"], "load_mbps": int(load), "repetition": rep,
                       "protocol": run_proto, "plan": plan}
                if condition is not None:
                    run["condition"] = condition
                    run["flow"] = {"source": plan["flow_source"], "target": plan["flow_target"]}
                runs.append(run)
    rng = random.Random(config["seed"])
    rng.shuffle(runs)
    for index, run in enumerate(runs, 1):
        run["order"] = index
        run["run_seed"] = rng.randrange(1, 2 ** 31)
    return runs


def estimate(run):
    p = run["protocol"]
    rounds, window = p.get("rounds", 3), p.get("window_s", 4.0)
    secs = EST_SECONDS_BASE + 3 * rounds * (window + 0.1)
    extra_intf = max(0, run["plan"]["inventory"]["interfaces"] - 12)
    secs += 3 * rounds * extra_intf * EST_S_PER_EXTRA_INTF_WINDOW
    if run["load_mbps"] > 0:
        secs += 3 * p.get("warmup_s", 2.0) + 8
    kb = EST_KB_LOAD if run["load_mbps"] > 0 else EST_KB_IDLE
    if extra_intf and (run["plan"]["forwarding"] or {}).get("mode") == "rstp":
        # Calibrated on the 24 LARGE Phase 3 runs (rstp, 86 interfaces): about 780 KB per run
        # whatever the load; link/node failures add ~13 s of RSTP timer wait after restore.
        kb = 9.1 * run["plan"]["inventory"]["interfaces"]
        if run["scenario"]["fault_type"] in ("LINK_FAILURE", "NODE_FAILURE"):
            secs += 13.0
    return secs, kb


MAX_ATTEMPTS_DEFAULT, MAX_ATTEMPTS_CAP = 3, 5


def run_key(record):
    """(condition_id, repetition) of a plan entry or manifest run record; None without condition."""
    cid = (record.get("condition") or {}).get("condition_id")
    return (cid, int(record["repetition"])) if cid else None


def plan_retries(runs, chain, conditions=None, max_attempts=MAX_ATTEMPTS_DEFAULT, config_sha=None):
    """Select the runs to retry.

    runs: the full expanded plan of the SAME config. chain: manifests of the earlier campaigns
    (original + earlier retries). Returns (selected runs with "attempt" and "prior_attempts",
    problems). A key is eligible when it was attempted in the chain, has no PASS attempt, and has
    fewer than max_attempts attempts. Requested conditions that are not eligible are reported as
    problems (never silently retried or duplicated).
    """
    problems = []
    if not 1 <= int(max_attempts) <= MAX_ATTEMPTS_CAP:
        return [], [f"max_attempts must be 1..{MAX_ATTEMPTS_CAP}"]
    attempts, passed, seeds = {}, set(), {}
    for m in chain:
        if config_sha is not None and m.get("config_sha256") != config_sha:
            problems.append(f"{m.get('campaign_id')}: config differs from the retry config (SHA-256)")
        for rec in m.get("runs", []):
            key = run_key(rec)
            if key is None:
                problems.append(f"{m.get('campaign_id')}: run without condition_id (retry needs condition IDs)")
                continue
            attempts.setdefault(key, []).append(rec.get("experiment_id"))
            seeds.setdefault(key, rec.get("run_seed"))
            if rec.get("audit") == "PASS":
                passed.add(key)
    if problems:
        return [], sorted(set(problems))
    wanted = set(conditions or [])
    plan_keys = {run_key(r) for r in runs}
    for cid in sorted(wanted):
        if not any(k[0] == cid for k in attempts):
            problems.append(f"{cid}: not attempted in the given campaigns")
    selected = []
    for r in runs:
        key = run_key(r)
        if key not in attempts or (wanted and key[0] not in wanted):
            continue
        if key in passed:
            if wanted:
                problems.append(f"{key[0]} rep {key[1]}: already has a PASS attempt (no duplicate)")
            continue
        if len(attempts[key]) >= int(max_attempts):
            problems.append(f"{key[0]} rep {key[1]}: {len(attempts[key])} attempts, limit {max_attempts} reached")
            continue
        if seeds.get(key) is not None and seeds[key] != r["run_seed"]:
            problems.append(f"{key[0]} rep {key[1]}: seed differs from the original attempt")
            continue
        selected.append({**r, "attempt": len(attempts[key]) + 1, "prior_attempts": attempts[key]})
    missing = [k for k in attempts if k not in plan_keys]
    if missing:
        problems.append(f"{len(missing)} attempted keys are not in this config's plan")
    return selected, problems


def plan_resume(runs, chain, config_sha=None, seed=None, tranche=None):
    """Select the never-attempted runs of an interrupted campaign (LARGE Phase 4 production).

    runs: the plan of the SAME config and tranche scope (already filtered by --tranche).
    chain: manifests of the interrupted campaign and of every campaign derived from it (earlier
    resumes and retries). A key is selected only when NO manifest row in the chain carries it,
    whatever that row's audit result: attempted keys belong to --retry-of, so completed
    experiments are never repeated. Selected runs keep the plan's order, seed and repetition.
    Returns (selected runs, problems); any problem refuses the whole resume.
    """
    problems, attempted = [], {}
    plan = {run_key(r): r for r in runs}
    for m in chain:
        cid = m.get("campaign_id")
        if config_sha is not None and m.get("config_sha256") != config_sha:
            problems.append(f"{cid}: config differs from the resume config (SHA-256)")
        if seed is not None and m.get("seed") != seed:
            problems.append(f"{cid}: campaign seed {m.get('seed')} differs from the config seed {seed}")
        mt = m.get("tranche")
        if mt and (tranche is None or (mt["k"], mt["n"]) != (tranche["k"], tranche["n"])):
            problems.append(f"{cid}: tranche {mt['k']}/{mt['n']} differs from the resume scope "
                            f"{'%d/%d' % (tranche['k'], tranche['n']) if tranche else 'full plan'}")
        for rec in m.get("runs", []):
            key = run_key(rec)
            if key is None:
                problems.append(f"{cid}: run without condition_id (resume needs condition IDs)")
                continue
            if key not in plan:
                problems.append(f"{cid}: {key[0]} rep {key[1]} is not in this resume's plan scope")
                continue
            if rec.get("run_seed") is not None and rec["run_seed"] != plan[key]["run_seed"]:
                problems.append(f"{cid}: {key[0]} rep {key[1]} seed differs from the plan")
            attempted.setdefault(key, []).append(rec.get("experiment_id"))
    if problems:
        return [], sorted(set(problems))
    return [r for r in runs if run_key(r) not in attempted], []


def unrecorded_experiments(campaign_ids, recorded=(), raw_root=None):
    """Raw folders written for these campaigns that have no manifest row (run in flight when the
    parent was interrupted). Evidence only: never an attempt, never a dataset input.
    Returns {(condition_id, repetition) | None: [relative raw path, ...]}."""
    raw_root = raw_root or ROOT / "data" / "raw"
    ids, found = set(campaign_ids), {}
    for incident in sorted(raw_root.glob("*/scn_*/incident.json")):
        if incident.parent.name in recorded:
            continue
        text = incident.read_text(encoding="utf-8", errors="replace")
        if not any(c in text for c in ids):
            continue
        try:
            inc = json.loads(text)
        except ValueError:
            continue
        if inc.get("campaign_id") in ids:
            key = run_key({"condition": inc.get("condition"), "repetition": inc.get("repetition", 0)})
            try:
                rel = incident.parent.relative_to(ROOT).as_posix()
            except ValueError:
                rel = incident.parent.as_posix()
            found.setdefault(key, []).append(rel)
    return found


def adopt_unrecorded(runs, unrecorded, chain_ids, audit=None):
    """Adopt completed experiments that an interrupted parent never recorded, instead of re-running them.

    runs: the resume selection. unrecorded: {key: [raw paths]} from unrecorded_experiments().
    An experiment is adopted only if its incident is "completed", belongs to the chain, matches the
    planned key and seed, and passes a fresh independent audit. Returns (runs still to execute,
    adopted manifest records, notes). Anything not adopted stays evidence only and its key is run.
    """
    audit = audit or audit_experiment
    remaining, adopted, notes = [], [], []
    for r in runs:
        record = None
        for rel in unrecorded.get(run_key(r), []):
            path = Path(rel) if Path(rel).is_absolute() else ROOT / rel
            inc = json.loads((path / "incident.json").read_text(encoding="utf-8"))
            why = ("incident not completed" if inc.get("status") != "completed"
                   else "campaign outside the chain" if inc.get("campaign_id") not in chain_ids
                   else "seed differs from the plan" if inc.get("seed") != r["run_seed"] else None)
            res = None
            if why is None:
                res = audit(path)
                why = None if res.get("passed") else f"independent audit FAIL {res.get('failed_checks')}"
            if why is not None or record is not None:
                notes.append(f"{rel}: evidence only ({why or 'another experiment already adopted'})")
                continue
            sc = r["scenario"]
            record = {"order": r["order"], "fault_type": sc["fault_type"], "target": sc["target"],
                      "params": sc["params"], "load_mbps": r["load_mbps"], "repetition": r["repetition"],
                      "run_seed": r["run_seed"], "returncode": None,
                      **({"condition": r["condition"]} if r.get("condition") else {}),
                      "elapsed_s": None, "experiment_id": path.name, "raw_relative_path": rel,
                      "audit": "PASS", "failed_checks": res.get("failed_checks", []),
                      "adopted": {"from_campaign": inc["campaign_id"],
                                  "reason": "completed experiment without a manifest row in its "
                                            "interrupted parent; independently re-audited, not re-run"},
                      "_audit_result": res}
            notes.append(f"{rel}: adopted for {run_key(r)[0]} rep {run_key(r)[1]} (not re-run)")
        if record is None:
            remaining.append(r)
        else:
            adopted.append(record)
    return remaining, adopted, notes


def runner_cmd(run, campaign_id, config=None):
    sc, p = run["scenario"], run["protocol"]
    config = config or {}
    cmd = [sys.executable, str(RUNNER), "--fault-type", sc["fault_type"],
           "--load-mbps", str(run["load_mbps"]), "--seed", str(run["run_seed"]),
           "--campaign-id", campaign_id, "--repetition", str(run["repetition"])]
    # Generalised options are passed only when the config sets them, so validated SMALL
    # campaigns produce exactly the same runner commands as before.
    if "topology" in config:
        cmd += ["--topology", config["topology"]]
    traffic = config.get("traffic") or {}
    if traffic:
        cmd += ["--flow-source", traffic["flow_source"], "--flow-target", traffic["flow_target"]]
    if run.get("flow") and run["flow"]["source"]:
        cmd += ["--flow-source", run["flow"]["source"], "--flow-target", run["flow"]["target"]]
    if run.get("condition"):
        cmd += ["--condition-id", run["condition"]["condition_id"]]
        if run["condition"].get("flow_id"):
            cmd += ["--flow-id", run["condition"]["flow_id"]]
    probe = config.get("probe") or {}
    if probe:
        cmd += ["--probe-policy", probe["policy"]]
        if probe.get("pairs"):
            cmd += ["--probe-pairs", ",".join("~".join(pair) for pair in probe["pairs"])]
    fwd = config.get("forwarding") or {}
    if fwd:
        cmd += ["--forwarding", fwd["mode"]]
        if fwd.get("blocked_links"):
            cmd += ["--blocked-links", ",".join(fwd["blocked_links"])]
        if fwd.get("bridge_priorities"):
            cmd += ["--bridge-priorities",
                    ",".join(f"{k}={v}" for k, v in sorted(fwd["bridge_priorities"].items()))]
    if sc["target"]:
        cmd += ["--target", sc["target"]]
    flag = {"added_delay_ms": "--added-delay-ms", "loss_pct": "--loss-pct",
            "bw_mbps": "--bw-mbps", "queue_pkts": "--queue-pkts"}
    for key, value in sc["params"].items():
        cmd += [flag[key], str(value)]
    opt = {"rounds": "--rounds", "window_s": "--window-s", "packets": "--packets",
           "ping_interval": "--ping-interval", "ping_wait": "--ping-wait",
           "warmup_s": "--warmup-s", "settle_s": "--settle-s",
           "transient_grace_windows": "--transient-grace-windows"}
    for key, value in p.items():
        cmd += [opt[key], str(value)]
    return cmd


EXCLUDED_REGISTRY = ROOT / "configs" / "excluded_campaigns.json"


def load_chain(campaigns):
    """Manifests of the given campaign folders or IDs; None for a missing manifest."""
    chain = []
    for c in campaigns:
        cdir = c if (c / "manifest.json").is_file() else CAMPAIGN_ROOT / c
        if not (cdir / "manifest.json").is_file():
            return None, c
        chain.append(json.loads((cdir / "manifest.json").read_text(encoding="utf-8")))
    return chain, None


def excluded_in_chain(chain, registry=EXCLUDED_REGISTRY):
    """Chain campaigns listed in configs/excluded_campaigns.json (never a retry/resume ancestor)."""
    banned = json.loads(registry.read_text(encoding="utf-8"))["campaigns"] if registry.is_file() else {}
    return [f"{m['campaign_id']}: {banned[m['campaign_id']]}" for m in chain if m.get("campaign_id") in banned]


def parents_of(manifest):
    """Campaign IDs a retry or resume campaign was derived from."""
    return set((manifest.get("retry") or {}).get("retry_of", [])) | set(
        (manifest.get("resume") or {}).get("resume_of", []))


def lineage_problems(chain, campaign_root=None):
    """The chain must be closed: every ancestor of a chain campaign and every existing campaign
    derived from one must be given too. Otherwise attempts would be missed and completed keys
    could be run again."""
    campaign_root = campaign_root or CAMPAIGN_ROOT
    ids = {m["campaign_id"] for m in chain}
    problems = [f"{m['campaign_id']}: derived from {p}, which is not given"
                for m in chain for p in sorted(parents_of(m) - ids)]
    for path in sorted(campaign_root.glob("*/manifest.json")):
        try:
            other = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if other.get("campaign_id") not in ids and parents_of(other) & ids:
            problems.append(f"{other.get('campaign_id')}: derived from the given chain but not given")
    return problems


def live_campaign_processes():
    """Other campaign parents or scenario runners still alive (excluding this process's ancestors,
    e.g. its own sudo wrapper). A resume or retry must never overlap a running campaign."""
    ancestors, pid = set(), os.getpid()
    while pid > 1:
        ancestors.add(pid)
        try:
            pid = int(Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
        except (OSError, IndexError, ValueError):
            break
    live = []
    for proc in Path("/proc").glob("[0-9]*"):
        if int(proc.name) in ancestors:
            continue
        try:
            argv = (proc / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if any(a.endswith((b"run_small_scenario_campaign.py", b"run_small_scenario.py")) for a in argv):
            live.append(f"{proc.name}: {b' '.join(argv).decode(errors='replace').strip()}")
    return live


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--stop-on-fail", action="store_true")
    ap.add_argument("--tranche", default=None,
                    help="K/N: run only the repetitions r with (r-1) %% N == K-1 (with N = repeats, "
                         "tranche K is one complete replicate of the design). Seeds and order numbers "
                         "are those of the full plan, so tranches compose exactly")
    ap.add_argument("--retry-of", nargs="+", type=Path, default=None, metavar="CAMPAIGN",
                    help="re-run, as a new linked campaign, the keys of these campaigns (same config) "
                         "that have no PASS attempt yet (see module doc)")
    ap.add_argument("--conditions", default=None,
                    help="with --retry-of: comma-separated condition IDs to retry (default: all eligible)")
    ap.add_argument("--max-attempts", type=int, default=MAX_ATTEMPTS_DEFAULT,
                    help=f"with --retry-of: total attempts allowed per key (default {MAX_ATTEMPTS_DEFAULT}, "
                         f"max {MAX_ATTEMPTS_CAP})")
    ap.add_argument("--resume-of", nargs="+", type=Path, default=None, metavar="CAMPAIGN",
                    help="run, as a NEW linked campaign, the planned keys (same config and --tranche) that "
                         "have no manifest row in the interrupted campaign or any campaign derived from it "
                         "(see module doc); attempted keys are left to --retry-of")
    args = ap.parse_args()
    if args.resume_of and args.retry_of:
        ap.error("--resume-of and --retry-of are separate steps: resume first, then retry")
    if (args.conditions or args.max_attempts != MAX_ATTEMPTS_DEFAULT) and not args.retry_of:
        ap.error("--conditions/--max-attempts require --retry-of")
    config = json.loads(args.config.read_text(encoding="utf-8"))
    spec_path = X.topology_path(config.get("topology"))
    try:
        spec = topo.load_topology(spec_path)
        runs = expand_plan(config, spec)
    except (OSError, topo.TopologyError, X.ConfigError) as exc:
        ap.error(str(exc))
    planned_total = len(runs)
    tranche = None
    if args.tranche:
        try:
            k, n = (int(x) for x in args.tranche.split("/"))
            assert 1 <= k <= n
        except (ValueError, AssertionError):
            ap.error("--tranche must be K/N with 1 <= K <= N")
        runs = [r for r in runs if (r["repetition"] - 1) % n == k - 1]
        tranche = {"k": k, "n": n, "runs": len(runs), "of_planned": planned_total}
        print(f"Tranche {k}/{n}: {len(runs)} of {planned_total} planned runs")
    retry = resume = None
    adopted = []
    if args.retry_of or args.resume_of:
        chain, missing = load_chain(args.retry_of or args.resume_of)
        if chain is None:
            ap.error(f"no manifest for campaign {missing}")
        for msg in lineage_problems(chain):
            print(f"LINEAGE PROBLEM: {msg}")
        if lineage_problems(chain):
            ap.error("incomplete campaign chain: give the interrupted campaign and all its retries/resumes")
        banned = excluded_in_chain(chain)
        if banned:
            ap.error("excluded campaign(s) cannot be retried or resumed: " + "; ".join(banned))
        live = [] if args.dry_run else live_campaign_processes()
        if live:
            ap.error("a campaign or scenario runner is still running; wait for it to exit:\n  " + "\n  ".join(live))
    if args.resume_of:
        recorded = {rec.get("experiment_id") for m in chain for rec in m.get("runs", [])}
        runs, problems = plan_resume(runs, chain, sha256(args.config), config["seed"], tranche)
        for msg in problems:
            print(f"RESUME PROBLEM: {msg}")
        if problems:
            ap.error(f"resume plan refused ({len(problems)} problem(s))")
        chain_ids = [m["campaign_id"] for m in chain]
        unrecorded = unrecorded_experiments(chain_ids, recorded)
        selected = len(runs)
        runs, adopted, notes = adopt_unrecorded(runs, unrecorded, set(chain_ids))
        resume = {"resume_of": chain_ids, "never_attempted": selected, "runs": len(runs),
                  "adopted": [a["experiment_id"] for a in adopted], "unrecorded_notes": notes}
        print(f"Resume of {', '.join(chain_ids)}: {selected} never-attempted key(s), "
              f"{len(adopted)} adopted without re-running, {len(runs)} to run")
        for note in notes:
            print(f"  unrecorded experiment {note}")
        if not runs and not adopted:
            print("Nothing to resume")
            return
    if args.retry_of:
        conds = [x.strip() for x in args.conditions.split(",") if x.strip()] if args.conditions else None
        full_scope = runs
        runs, problems = plan_retries(runs, chain, conds, args.max_attempts, sha256(args.config))
        for msg in problems:
            print(f"RETRY PROBLEM: {msg}")
        if problems:
            ap.error(f"retry plan refused ({len(problems)} problem(s))")
        retry = {"retry_of": [m["campaign_id"] for m in chain], "conditions": conds,
                 "max_attempts": args.max_attempts, "runs": len(runs)}
        print(f"Retry of {', '.join(retry['retry_of'])}: {len(runs)} run(s) "
              f"(max {args.max_attempts} attempts per condition/repetition)")
        never, _ = plan_resume(full_scope, chain, tranche=tranche)
        if never:
            print(f"Note: {len(never)} planned key(s) were never attempted; use --resume-of for them")
        if not runs:
            print("Nothing to retry")
            return
    total_s = sum(estimate(r)[0] for r in runs)
    total_kb = sum(estimate(r)[1] for r in runs)
    print(f"Campaign '{config['campaign_name']}': {len(runs)} runs, seed={config['seed']}")
    print(f"Estimated duration ~{total_s / 60:.1f} min, raw disk ~{total_kb / 1024:.1f} MB")
    first = runs[0]["plan"] if runs else None
    if first is not None and (first["protocol_version"] != "small_scenario_v2" or "topology" in config):
        summ = topo.summary(spec)
        print(f"Topology {X.relative(spec_path)} ({spec['topology_id']}): {summ['nodes']} nodes, "
              f"{summ['links']} links, {summ['interfaces']} interfaces, tree={summ['is_tree']}, "
              f"independent cycles={summ['independent_cycles']}")
        print(f"Protocol {first['protocol_version']}; probes: {first['probe_policy']['policy']} "
              f"({first['probe_policy']['n_pairs']}/{first['probe_policy']['n_all_host_pairs']} pairs); "
              f"forwarding: {first['forwarding']['mode']} (path model {first['forwarding']['path_model']}); "
              + (f"flows: {len(config['flows'])} named ({', '.join(sorted(config['flows']))})" if config.get("flows")
                 else f"flow: {first['flow_source']} -> {first['flow_target']}"))
    blocked = [r for r in runs if not r["plan"]["emulation_ready"]["ready"]]
    if blocked:
        print(f"Emulation NOT ready for {len(blocked)}/{len(runs)} runs: "
              f"{blocked[0]['plan']['emulation_ready']['reason']}")
    for r in runs:
        sc = r["scenario"]
        extra = (f" flow={r['condition']['flow_id'] or '-'} {r['condition']['condition_id']}"
                 if r.get("condition") else "")
        print(f"  #{r['order']:03d} {sc['fault_type']:16s} {sc['target'] or '-':9s} "
              f"{json.dumps(sc['params']) if sc['params'] else '':40s} load={r['load_mbps']:>2} "
              f"rep={r['repetition']}{extra}"
              + (f" attempt={r['attempt']} after {r['prior_attempts']}" if r.get("attempt") else ""))
    if args.dry_run:
        print("DRY RUN: nothing executed")
        return
    if blocked:
        ap.error("refusing to start: campaign contains runs that cannot be instantiated safely")

    campaign_id = (f"campaign_{config['campaign_name']}{'_retry' if retry else ''}{'_resume' if resume else ''}_"
                   + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid.uuid4().hex[:6])
    folder = CAMPAIGN_ROOT / campaign_id
    folder.mkdir(parents=True, exist_ok=False)
    (folder / "config.json").write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    manifest = {"campaign_id": campaign_id, "protocol_version": runs[0]["plan"]["protocol_version"],
                "config_file": str(args.config).replace("\\", "/"), "config_sha256": sha256(args.config),
                "seed": config["seed"], "started_at_utc": now(), "status": "running",
                "planned_runs": len(runs) + len(adopted), "tranche": tranche, **({"retry": retry} if retry else {}),
                **({"resume": resume} if resume else {}),
                "estimate": {"minutes": round(total_s / 60, 1), "raw_mb": round(total_kb / 1024, 1)},
                "topology_file": X.relative(spec_path),
                "source_sha256": {p: sha256(ROOT / p) for p in (
                    "scripts/run_small_scenario.py", "scripts/run_small_scenario_campaign.py",
                    "src/smartmall/audit.py", "src/smartmall/scenarios.py",
                    "src/smartmall/telemetry.py", "src/smartmall/topology.py",
                    "src/smartmall/iperf_receiver.py", "src/smartmall/experiment.py",
                    "src/smartmall/forwarding.py", "src/smartmall/probes.py",
                    "src/smartmall/emulation.py", "src/smartmall/l2safety.py",
                    "src/smartmall/collector.py", "src/smartmall/campaign_design.py",
                    "src/smartmall/clockcheck.py",
                    X.relative(spec_path))},
                "runs": []}
    write = lambda: (folder / "manifest.json").write_text(  # noqa: E731
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    write()
    AUDIT_ROOT.mkdir(parents=True, exist_ok=True)
    for record in adopted:
        res = record.pop("_audit_result")
        target = folder / "audits_at_collection" / f"{record['experiment_id']}.json"
        target.parent.mkdir(exist_ok=True)
        target.write_text(json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8")
        manifest["runs"].append(record)
    if adopted:
        write()
    t_start = time.time()
    for r in runs:
        sc = r["scenario"]
        cmd = runner_cmd(r, campaign_id, config)
        print(f"\n[{r['order']}/{len(runs)}] {sc['fault_type']} {sc['target'] or ''} "
              f"{sc['params'] or ''} load={r['load_mbps']} rep={r['repetition']}", flush=True)
        t0 = time.time()
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        log = proc.stdout + proc.stderr
        saved = [l for l in log.splitlines() if l.startswith("Saved: ")]
        raw = Path(saved[-1].split("Saved: ", 1)[1].split(" [")[0]) if saved else None
        record = {"order": r["order"], "fault_type": sc["fault_type"], "target": sc["target"],
                  "params": sc["params"], "load_mbps": r["load_mbps"], "repetition": r["repetition"],
                  "run_seed": r["run_seed"], "returncode": proc.returncode,
                  **({"condition": r["condition"]} if r.get("condition") else {}),
                  **({"attempt": r["attempt"], "prior_attempts": r["prior_attempts"]} if r.get("attempt") else {}),
                  "elapsed_s": round(time.time() - t0, 1),
                  "experiment_id": raw.name if raw else None,
                  "raw_relative_path": str(raw.relative_to(ROOT)).replace("\\", "/") if raw else None}
        if raw is not None:
            (raw / "runner_log.txt").write_text(log, encoding="utf-8")
        res = None
        if proc.returncode == 0 and raw is not None:
            try:
                res = audit_experiment(raw)
            except Exception as exc:          # an auditor defect must not abort the campaign
                record["audit"] = "AUDIT_ERROR"
                record["error_tail"] = f"{type(exc).__name__}: {exc}"
        if res is not None:
            for target in (AUDIT_ROOT / f"{res['experiment_id']}.json",
                           folder / "audits_at_collection" / f"{res['experiment_id']}.json"):
                target.parent.mkdir(exist_ok=True)
                target.write_text(json.dumps(res, indent=1, default=str) + "\n", encoding="utf-8")
            record["audit"] = "PASS" if res["passed"] else "FAIL"
            record["failed_checks"] = res.get("failed_checks", [])
        elif "audit" not in record:
            record["audit"] = "NOT_RUN"
            record["error_tail"] = log[-800:]
        manifest["runs"].append(record)
        write()
        print(f"  -> rc={proc.returncode} audit={record['audit']} {record.get('failed_checks') or ''} "
              f"({record['elapsed_s']} s) {record['experiment_id']}", flush=True)
        leftover = subprocess.run(["ovs-vsctl", "list-br"], capture_output=True, text=True).stdout.split()
        if leftover:
            subprocess.run(["mn", "-c"], capture_output=True)
            record["post_run_cleanup"] = f"mn -c removed {leftover}"
            write()
        if args.stop_on_fail and record["audit"] != "PASS":
            print("Stopping on failure", flush=True)
            break
    passed = sum(1 for x in manifest["runs"] if x["audit"] == "PASS")
    manifest["finished_at_utc"] = now()
    manifest["elapsed_min"] = round((time.time() - t_start) / 60, 1)
    manifest["passed_runs"] = passed
    manifest["status"] = "completed" if passed == manifest["planned_runs"] == len(manifest["runs"]) else "completed_with_failures"
    write()
    with (folder / "summary.csv").open("w", newline="", encoding="utf-8") as handle:
        fields = ["order", "experiment_id", "fault_type", "target", "params", "load_mbps",
                  "repetition", "run_seed", "returncode", "audit", "failed_checks", "elapsed_s",
                  "raw_relative_path"]
        w = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for x in manifest["runs"]:
            w.writerow({**x, "params": json.dumps(x["params"]), "failed_checks": ";".join(x.get("failed_checks", []))})
    print(f"\nCampaign {campaign_id}: {passed}/{manifest['planned_runs']} PASS in {manifest['elapsed_min']} min")
    print(f"Manifest: {folder / 'manifest.json'}")
    sys.exit(0 if manifest["status"] == "completed" else 1)


if __name__ == "__main__":
    main()
