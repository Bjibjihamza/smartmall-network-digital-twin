#!/usr/bin/env python3
"""LARGE Phase 4A: validate a dataset campaign design offline (no Mininet, no runs).

    python scripts/check_large_campaign_design.py configs/large_phase4_dataset.json \
        --out data/validation/large_phase4/design_check.json

Expands the campaign exactly as the campaign runner does (same seeds and order) and checks:
  * every run is emulation-ready with fully determined expectations;
  * every condition has >= the required repetitions; no duplicated condition;
  * exclusions: no inter-switch loss above the validated maximum, no inter-switch
    congestion, no fault on the RSTP root;
  * every degradation is exercised by its flow (flow path crosses the target) and every
    reroute experiment's flow is on the failed path or explicitly documented as not;
  * tranches are balanced by family;
and reports, per condition, the PREDICTED probe signature and observability (campaign_design,
using the validated RSTP tree predictor), the ambiguity classes between selected conditions,
and the expected runtime, disk use, windows and rows.
"""

import argparse
import importlib.util
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from smartmall import campaign_design as CD  # noqa: E402
from smartmall import experiment as X  # noqa: E402
from smartmall import l2safety as L2  # noqa: E402
from smartmall import topology as T  # noqa: E402

MAX_INTERSWITCH_LOSS_PCT = 5.0          # validated in Phase 3 (2 runs + 1 applicability run)
MIN_REPETITIONS = 5


def load_campaign():
    spec = importlib.util.spec_from_file_location("campaign", ROOT / "scripts" / "run_small_scenario_campaign.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--tranches", type=int, default=None)
    ap.add_argument("--min-repetitions", type=int, default=MIN_REPETITIONS,
                    help="required repetitions per condition (1 for a pre-campaign check)")
    args = ap.parse_args()
    camp = load_campaign()
    config = json.loads(args.config.read_text(encoding="utf-8"))
    spec = T.load_topology(X.topology_path(config.get("topology")))
    runs = camp.expand_plan(config, spec)
    n_tr = args.tranches or (config.get("design") or {}).get("tranches") or 1
    pairs = [tuple(p) for p in runs[0]["plan"]["probe_pairs"]]
    fwd = runs[0]["plan"]["forwarding"]
    types = T.node_types(spec)
    links = T.links_by_id(spec)
    root = fwd.get("expected_root")
    base = L2.predict_tree(spec, fwd.get("bridge_priorities"))
    problems, notes = [], []

    by_cond = defaultdict(list)
    for r in runs:
        by_cond[r["condition"]["condition_id"]].append(r)
    conditions = []
    for cid, rs in by_cond.items():
        r = rs[0]
        sc, plan = r["scenario"], r["plan"]
        ft, tgt, prm = sc["fault_type"], sc["target"], sc["params"]
        fam = r["condition"].get("family")
        if not fam:
            problems.append(f"{cid}: no family label in the condition metadata")
        if len(rs) < args.min_repetitions:
            problems.append(f"{cid}: {len(rs)} repetitions < {args.min_repetitions}")
        if sorted(x["repetition"] for x in rs) != list(range(1, len(rs) + 1)):
            problems.append(f"{cid}: repetition numbering")
        if not plan["emulation_ready"]["ready"] or plan["expectation_undetermined"]:
            problems.append(f"{cid}: not ready ({plan['emulation_ready']['reason']} {plan['expectation_undetermined']})")
        role = CD.link_role(spec, fwd, tgt) if tgt in links else ("switch" if tgt and types[tgt] == "switch" else
                                                                     "host" if tgt else None)
        # exclusions
        if ft == "LINK_LOSS" and role != "access" and prm["loss_pct"] > MAX_INTERSWITCH_LOSS_PCT:
            problems.append(f"{cid}: inter-switch loss {prm['loss_pct']} % > validated {MAX_INTERSWITCH_LOSS_PCT} %")
        if ft == "LINK_BANDWIDTH" and role != "access" and r["load_mbps"] > prm["bw_mbps"]:
            problems.append(f"{cid}: congestion on inter-switch link {tgt} (BPDU tail drop)")
        if ft in ("NODE_FAILURE", "SWITCH_BLACKHOLE") and tgt == root:
            problems.append(f"{cid}: fault on the RSTP root {root} (not validated)")
        # flow exercise
        rel = (plan["flow_relation"] or {}).get("relation")
        fpath = (plan["flow_relation"] or {}).get("flow_path_links")
        if ft in ("LINK_DELAY", "LINK_LOSS", "LINK_BANDWIDTH") and rel != "flow_impaired":
            problems.append(f"{cid}: {ft} {tgt} not on its flow's path ({rel})")
        if fam == "link_failure_reroute" and rel != "flow_on_failed_path":
            notes.append(f"{cid}: reroute target {tgt} not on flow path ({rel})")
        sig = CD.probe_signature(spec, fwd, sc, pairs, r["load_mbps"], fpath)
        obs = CD.observability(sig)
        shifts = sorted({x.split(":")[1] for x in sig if x.startswith("rerouted")})
        failed_tree = None
        if ft == "LINK_FAILURE":
            failed_tree = L2.predict_tree(spec, fwd.get("bridge_priorities"), failed_links=[tgt])
        elif ft == "NODE_FAILURE" and role == "switch":
            failed_tree = L2.predict_tree(spec, fwd.get("bridge_priorities"), failed_nodes=[tgt])
        conditions.append({
            "condition_id": cid, "family": fam, "study": r["condition"].get("study"),
            "fault_type": ft, "target": tgt, "target_role": role, "params": prm,
            "flow_id": r["condition"].get("flow_id"), "load_mbps": r["load_mbps"], "repetitions": len(rs),
            "flow_relation": rel, "flow_path": fpath,
            "expected_disrupted_pairs": len(plan["expected"]["disrupted_pairs_failed_phase"] or []),
            "expected_impaired_pairs": len(plan["expected"].get("impaired_pairs") or []),
            "predicted_rerouted_pairs": sum(1 for x in sig if x.startswith("rerouted")),
            "predicted_rtt_shifts": shifts,
            "predicted_failed_tree_blocked": failed_tree["blocked_links"] if failed_tree else None,
            "predicted_probe_observability": obs, "signature": list(sig),
        })
    # ambiguity between selected FAULT conditions (identical probe signature, any family)
    groups = defaultdict(list)
    for c in conditions:
        if c["fault_type"] != "NONE":
            groups[tuple(c["signature"])].append(f"{c['fault_type']} {c['target']} {json.dumps(c['params']) if c['params'] else ''}".strip())
    empty = tuple([""] * len(pairs))
    ambiguous = [sorted(set(v)) for k, v in groups.items() if len(set(v)) > 1]
    invisible = sorted(set(groups.get(empty, [])))
    for c in conditions:
        c.pop("signature")
    # balance
    fam_runs = Counter(str(c["family"]) for c in conditions for _ in range(c["repetitions"]))
    fam_cond = Counter(str(c["family"]) for c in conditions)
    obs_runs = Counter(c["predicted_probe_observability"] for c in conditions for _ in range(c["repetitions"]))
    flow_runs = Counter(c["flow_id"] for c in conditions for _ in range(c["repetitions"]))
    tranche = {}
    for k in range(1, n_tr + 1):
        sel = [r for r in runs if (r["repetition"] - 1) % n_tr == k - 1]       # = campaign --tranche
        tranche[f"{k}/{n_tr}"] = dict(Counter(str(r["condition"].get("family")) for r in sel))
    secs = sum(camp.estimate(r)[0] for r in runs)
    kb = sum(camp.estimate(r)[1] for r in runs)
    windows = sum(3 * r["protocol"].get("rounds", 3) for r in runs)
    n_if = 2 * len(spec["links"])
    out = {
        "config": str(args.config).replace("\\", "/"), "seed": config["seed"],
        "runs": len(runs), "n_conditions": len(conditions),
        "validated_tree_predictor": "l2safety.predict_tree reproduced all 60 trees measured in LARGE Phases 2-3",
        "predicted_startup_blocked": base["blocked_links"],
        "problems": problems, "notes": notes,
        "families": {f: {"conditions": fam_cond[f], "runs": fam_runs[f]} for f in sorted(fam_cond)},
        "predicted_probe_observability_runs": dict(obs_runs),
        "flow_runs": {str(k): v for k, v in sorted(flow_runs.items(), key=lambda x: str(x[0]))},
        "probe_ambiguity_groups": ambiguous, "probe_invisible_faults": invisible,
        "tranches": tranche,
        "estimate": {"hours": round(secs / 3600, 2), "raw_mb": round(kb / 1024, 1), "windows": windows,
                     "icmp_rows": windows * len(pairs), "interface_window_rows": windows * n_if,
                     "port_sample_rows": windows * n_if * 2},
        "conditions": sorted(conditions, key=lambda c: (c["family"] or "", c["fault_type"], str(c["target"]))),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(f"{len(runs)} runs, {len(conditions)} conditions; problems: {len(problems)}; notes: {len(notes)}")
    for p in problems + notes:
        print("  -", p)
    print("families:", out["families"])
    print("predicted probe observability (runs):", out["predicted_probe_observability_runs"])
    print("flows (runs):", out["flow_runs"])
    print("probe-invisible faults:", invisible)
    print("ambiguity groups:", ambiguous)
    print("tranches:", tranche)
    print("estimate:", out["estimate"])
    print(f"-> {args.out}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
