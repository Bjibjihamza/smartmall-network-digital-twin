#!/usr/bin/env python3
"""Recount the archived SMALL, MEDIUM and LARGE campaigns from the Git tag, without restoring them.

Every file is read with ``git show <tag>:<path>``; nothing of the archive is written back to ``main``.
The result is ``data/review/archived_campaigns/summary.json`` (figures) and ``sources.json`` (each source
file with its Git blob hash at the tag). ``docs/enterprise_study/PHASE4_CAMPAIGN_REVIEW.md`` cites them.

    python scripts/review_archived_campaigns.py            # recompute and write
    python scripts/review_archived_campaigns.py --check    # recompute and compare with the committed files
    python scripts/review_archived_campaigns.py --raw-dir data/raw/large_v1
        # optional, outside Git: adds the background flow of each LARGE run, read from its incident.json

Standard library only. The analysis functions are pure and are tested on small tables.
"""
from __future__ import annotations

import argparse
import collections
import csv
import io
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TAG = "archive/pre-enterprise-cleanup"
OUT = REPO / "data" / "review" / "archived_campaigns"

CAMPAIGNS = {
    "SMALL": {
        "dataset": "small_dataset_v2",
        "topology": "topologies/small.json",
        "configs": ["configs/small_stageB_full.json", "configs/small_stageC_full.json",
                    "configs/small_stageD_full.json"],
        "forwarding_config": None,
        "inventory": "data/catalog/small_v1_inventory.csv",
    },
    "MEDIUM": {"dataset": None, "topology": "topologies/medium.json", "configs": [],
               "forwarding_config": None, "inventory": None},
    "LARGE": {
        "dataset": "dataset-large-phase4c-final",
        "topology": "topologies/large.json",
        "configs": ["configs/large_phase4_dataset.json"],
        "forwarding_config": "configs/large_phase4_dataset.json",
        "inventory": None,
        "excluded_campaign_evidence": ["data/validation/large_phase4c/attempt1_evidence_sha256.json",
                                       "data/validation/large_phase4c/attempt2_evidence_sha256.json"],
    },
}
EXCLUDED_CAMPAIGNS = "configs/excluded_campaigns.json"

ROLE_LABELS = {
    "inter_distribution": "lien inter-distribution",
    "inter_distribution_blocked": "lien inter-distribution bloqué au démarrage",
    "uplink": "liaison montante (distribution vers accès)",
    "uplink_blocked": "liaison montante bloquée au démarrage (secours)",
    "access_link": "lien d'accès (commutateur vers hôte)",
    "distribution_switch_root": "commutateur de distribution racine",
    "distribution_switch": "commutateur de distribution",
    "access_switch": "commutateur d'accès",
    "host": "hôte",
}


# ----------------------------------------------------------------------------------------- reading the tag
class TagReader:
    """Reads files of one Git tag; records every path read, with its blob hash, for sources.json."""

    def __init__(self, repo: Path = REPO, tag: str = TAG):
        self.repo, self.tag, self.read = repo, tag, {}

    def _git(self, *args: str) -> str:
        r = subprocess.run(["git", *args], cwd=self.repo, capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0:
            raise FileNotFoundError(f"git {' '.join(args)}: {r.stderr.strip()}")
        return r.stdout

    def commit(self) -> str:
        return self._git("rev-parse", f"{self.tag}^{{commit}}").strip()

    def text(self, path: str) -> str:
        if path not in self.read:
            self.read[path] = self._git("rev-parse", f"{self.tag}:{path}").strip()
        return self._git("show", f"{self.tag}:{path}")

    def json(self, path: str):
        return json.loads(self.text(path))

    def csv(self, path: str) -> list[dict]:
        return list(csv.DictReader(io.StringIO(self.text(path))))


# ------------------------------------------------------------------------------------------ pure analysis
def candidates(topology: dict, blocked: tuple = (), root: str | None = None) -> list[dict]:
    """Every node and link of a topology as a candidate fault target, with its kind, role and zone."""
    nodes = {n["id"]: n for n in topology["nodes"]}
    host_zones = collections.defaultdict(set)
    for link in topology["links"]:
        a, b = nodes[link["source"]], nodes[link["target"]]
        for sw, h in ((a, b), (b, a)):
            if sw["type"] == "switch" and h["type"] == "host":
                host_zones[sw["id"]].add(h.get("zone", "?"))

    def zone_of(n: dict) -> str:
        if n["type"] == "host":
            return n.get("zone", "?")
        if n.get("layer") == "distribution":
            return "distribution"
        return n.get("zone") or "+".join(sorted(host_zones[n["id"]])) or "?"

    out = []
    for n in topology["nodes"]:
        if n["type"] == "host":
            role = "host"
        elif n.get("layer") == "distribution":
            role = "distribution_switch_root" if n["id"] == root else "distribution_switch"
        else:
            role = "access_switch"
        out.append({"id": n["id"], "kind": "host" if n["type"] == "host" else "switch", "role": role,
                    "zone": zone_of(n)})
    for link in topology["links"]:
        a, b = nodes[link["source"]], nodes[link["target"]]
        dist = [x.get("layer") == "distribution" for x in (a, b)]
        if a["type"] == "host" or b["type"] == "host":
            role, zone = "access_link", zone_of(a if a["type"] == "host" else b)
        elif all(dist):
            role, zone = "inter_distribution", "distribution"
        else:
            role, zone = "uplink", zone_of(b if dist[0] else a)
        if link["id"] in blocked and role != "access_link":
            role += "_blocked"
        out.append({"id": link["id"], "kind": "link", "role": role, "zone": zone})
    return out


def _count(values) -> dict:
    return dict(sorted(collections.Counter(values).items()))


def _condition(row: dict) -> str:
    """Condition key: protocol plus scenario key (the v1 and v2 SMALL protocols share scenario keys)."""
    return f"{row['protocol_version']}::{row['scenario_key']}"


def recount(experiments: list[dict], labels: list[dict], cands: list[dict],
            exp_eval: list[dict] | None = None, sample_eval: list[dict] | None = None,
            study_family: dict | None = None) -> dict:
    """Figures of one group of accepted runs (one campaign, or the whole dataset)."""
    by_id = {c["id"]: c for c in cands}
    ids = {e["experiment_id"] for e in experiments}
    labels = [w for w in labels if w["experiment_id"] in ids]
    exp_eval = {r["experiment_id"]: r for r in (exp_eval or []) if r["experiment_id"] in ids}
    active = [w for w in labels if w["fault_active"] == "1"]
    fault_runs = [e for e in experiments if e["fault_family"] != "NONE"]
    runs_per_condition = collections.Counter(_condition(e) for e in experiments)
    fault_conditions = {_condition(e) for e in fault_runs}
    targets = sorted({e["fault_target"] for e in fault_runs})
    unknown = sorted(t for t in targets if t not in by_id)
    act_by_exp = collections.Counter(w["experiment_id"] for w in active)

    def breakdown(key) -> dict:
        rows = collections.defaultdict(lambda: {"candidates": 0, "faulted": 0, "fault_runs": 0,
                                                "active_windows": 0, "targets": set()})
        for c in cands:
            rows[key(c)]["candidates"] += 1
        for e in fault_runs:
            c = by_id.get(e["fault_target"])
            if c is None:
                continue
            r = rows[key(c)]
            r["fault_runs"] += 1
            r["active_windows"] += act_by_exp[e["experiment_id"]]
            r["targets"].add(c["id"])
        return {k: {**{x: v for x, v in r.items() if x != "targets"}, "faulted": len(r["targets"]),
                    "targets": sorted(r["targets"], key=_natural)} for k, r in sorted(rows.items())}

    fam = collections.defaultdict(lambda: {"fault_runs": 0, "conditions": set(), "targets": set(),
                                           "active_windows": 0})
    for e in fault_runs:
        f = fam[e["fault_family"]]
        f["fault_runs"] += 1
        f["conditions"].add(_condition(e))
        f["targets"].add(e["fault_target"])
        f["active_windows"] += act_by_exp[e["experiment_id"]]
    by_family = {k: {"fault_runs": v["fault_runs"], "conditions": len(v["conditions"]),
                     "targets": sorted(v["targets"], key=_natural), "active_windows": v["active_windows"]}
                 for k, v in sorted(fam.items())}

    out = {
        "accepted_runs": len(experiments),
        "fault_runs": len(fault_runs),
        "control_runs": len(experiments) - len(fault_runs),
        "conditions": len(runs_per_condition),
        "fault_conditions": len(fault_conditions),
        "control_conditions": len(runs_per_condition) - len(fault_conditions),
        "runs_per_condition": _count(runs_per_condition.values()),
        "repetition_values": _count(e["repetition"] for e in experiments),
        "protocols": _count(e["protocol_version"] for e in experiments),
        "probe_modes": _count(e["probe_mode"] for e in experiments),
        "loads_mbps": _count(e["offered_mbps"] for e in experiments),
        "windows": len(labels),
        "windows_by_phase": _count(w["phase"] for w in labels),
        "active_windows": len(active),
        "candidate_targets": len(cands),
        "faulted_targets": len(targets),
        "faulted_target_ids": sorted(targets, key=_natural),
        "never_faulted": sorted((c["id"] for c in cands if c["id"] not in targets), key=_natural),
        "unknown_targets": unknown,
        "by_kind": breakdown(lambda c: c["kind"]),
        "by_role": breakdown(lambda c: c["role"]),
        "by_zone": breakdown(lambda c: c["zone"]),
        "by_fault_family": by_family,
        "fault_category_windows": _count(w["fault_category"] for w in active),
    }
    if study_family is not None:
        sf = collections.defaultdict(lambda: {"fault_runs": 0, "conditions": set(), "targets": set()})
        for e in fault_runs:
            s = sf[study_family.get(e["scenario_key"], "?")]
            s["fault_runs"] += 1
            s["conditions"].add(_condition(e))
            s["targets"].add(e["fault_target"])
        out["by_study_family"] = {k: {"fault_runs": v["fault_runs"], "conditions": len(v["conditions"]),
                                      "targets": sorted(v["targets"], key=_natural)}
                                  for k, v in sorted(sf.items())}
    if exp_eval:
        active_keys = {(w["experiment_id"], w["window_id"]) for w in active}
        out["observability"] = observability(fault_runs, exp_eval, act_by_exp, sample_eval, active_keys)
    return out


def observability(fault_runs: list[dict], exp_eval: dict, act_by_exp: collections.Counter,
                  sample_eval: list[dict] | None, active_keys: set) -> dict:
    """Predicted and measured visibility, and structural ambiguity, from the evaluation metadata."""
    missing = sorted(e["experiment_id"] for e in fault_runs if e["experiment_id"] not in exp_eval)
    runs = [(e, exp_eval[e["experiment_id"]]) for e in fault_runs if e["experiment_id"] in exp_eval]
    invisible = collections.defaultdict(int)
    for e, r in runs:
        if r["undetectable_G1G2"] == "1":
            invisible[e["scenario_key"]] += 1
    amb = {k: sum(act_by_exp[e["experiment_id"]] for e, r in runs if r[k] and int(r[k]) > 1)
           for k in ("n_pair_G1", "n_device_G1", "n_device_G1G2", "n_perfect_G1G2")}
    amb_conditions = sorted({e["scenario_key"] for e, r in runs if r["n_device_G1G2"] and int(r["n_device_G1G2"]) > 1})
    out = {
        "fault_runs_with_eval": len(runs),
        "fault_runs_without_eval": missing,
        "predicted_class_G1_runs": _count(r["pred_obs_G1"] for _, r in runs),
        "predicted_undetectable_G1_runs": sum(r["undetectable_G1"] == "1" for _, r in runs),
        "predicted_undetectable_G1G2_runs": sum(r["undetectable_G1G2"] == "1" for _, r in runs),
        "predicted_undetectable_G1G2_conditions": dict(sorted(invisible.items())),
        "ambiguous_active_windows": amb,
        "ambiguous_conditions_device_G1G2": amb_conditions,
        "structural_set_size_device_G1G2_runs": _count(int(r["n_device_G1G2"]) for _, r in runs if r["n_device_G1G2"]),
    }
    if sample_eval is not None:
        # sample_eval also holds the no-fault windows; keep the active windows of this group only
        samples = [s for s in sample_eval if (s["experiment_id"], s["window_id"]) in active_keys]
        undetected = [s for s in samples if s["observable_marginal"] == "0"]
        out["measured_active_windows"] = len(samples)
        out["measured_undetected_windows_G1G2"] = len(undetected)
        out["measured_undetected_with_silenced_interface"] = sum(
            int(s["pps_silenced_interfaces"] or 0) > 0 for s in undetected)
        fault_of = {e["experiment_id"]: f"{e['fault_family']}:{e['fault_target']}" for e in fault_runs}
        out["measured_undetected_windows_by_target"] = _count(fault_of.get(s["experiment_id"], "?") for s in undetected)
    return out


def measures(dictionary: list[dict]) -> dict:
    """Columns available per table and feature group, and how they were allowed as model inputs."""
    out = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in dictionary:
        if r["table"] == "labels_window":
            continue
        out[r["table"]][f"{r['feature_group']}|{r['leakage_class']}|{r['model_input']}"].append(r["column"])
    return {t: dict(sorted(g.items())) for t, g in sorted(out.items())}


def observation_points(pairs: list[dict], cands: list[dict], quality: dict) -> dict:
    """Where the campaign could look: probe endpoints and pairs, and interface rows per window."""
    kinds = {c["id"]: c["kind"] for c in cands}
    pair_set = {tuple(sorted((r["source_node_id"], r["target_node_id"]))) for r in pairs}
    ends = {n for p in pair_set for n in p}
    rows = {c["check"]: c["pass"] for c in quality.get("checks", []) if "rows_per_window" in c["check"]}
    return {"probe_pairs": len(pair_set), "probe_endpoints": sorted(ends, key=_natural),
            "probe_endpoints_by_kind": _count(kinds.get(n, "?") for n in ends),
            "hosts_never_probed": sorted((c["id"] for c in cands if c["kind"] == "host" and c["id"] not in ends),
                                         key=_natural),
            "rows_per_window_checks": rows}


def study_families(config: dict) -> dict:
    """LARGE design: scenario key -> study family (link_failure_reroute, silent_switch, ...)."""
    out = {}
    for s in config["scenarios"]:
        if s["fault_type"] == "NONE":
            continue
        params = ",".join(f"{k}={v}" for k, v in sorted((s.get("params") or {}).items()))
        for load in s.get("loads_mbps", [0]):
            out[f"{s['fault_type']}|{s['target']}|{params}|load={load}"] = s["condition"]["family"]
    return out


def designed_conditions(config: dict) -> dict:
    """Conditions as designed in a campaign config: (fault type, target, params, load, flow)."""
    rows = []
    for s in config["scenarios"]:
        params = ",".join(f"{k}={v}" for k, v in sorted((s.get("params") or {}).items()))
        for load in s.get("loads_mbps", config.get("loads_mbps", [0])):
            rows.append({"fault_type": s["fault_type"], "target": s.get("target", "-"), "params": params,
                         "load": load, "flow": s.get("flow"),
                         "family": (s.get("condition") or {}).get("family")})
    return {"conditions": len(rows), "fault_conditions": sum(r["fault_type"] != "NONE" for r in rows),
            "repeats": config.get("repeats"), "rows": rows}


def _natural(s: str):
    import re
    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", s)]


# --------------------------------------------------------------------------------------------- assembly
def build(reader: TagReader, raw_dir: Path | None = None) -> dict:
    summary = {"tag": TAG, "tag_commit": reader.commit(), "campaigns": {}}
    for name, spec in CAMPAIGNS.items():
        topo = reader.json(spec["topology"])
        blocked, root = (), None
        if spec["forwarding_config"]:
            fwd = reader.json(spec["forwarding_config"]).get("forwarding", {})
            blocked = tuple(fwd.get("blocked_links", []))
            prio = fwd.get("bridge_priorities", {})
            root = min(prio, key=prio.get) if prio else None
        cands = candidates(topo, blocked, root)
        entry = {"topology": topo["topology_id"], "candidate_targets": len(cands),
                 "candidates_by_kind": _count(c["kind"] for c in cands),
                 "candidates_by_role": _count(c["role"] for c in cands),
                 "blocked_links_at_start": list(blocked), "spanning_tree_root": root}
        if spec["dataset"] is None:
            entry["emulated"] = False
            summary["campaigns"][name] = entry
            continue
        d = spec["dataset"]
        ex = reader.csv(f"data/processed/{d}/experiments.csv")
        lab = reader.csv(f"data/processed/{d}/labels_window.csv")
        ev = reader.csv(f"data/eval_meta/{d}/experiment_eval.csv")
        se = reader.csv(f"data/eval_meta/{d}/sample_eval_G1G2.csv")
        manifest = reader.json(f"data/processed/{d}/build_manifest.json")
        configs = {p: reader.json(p) for p in spec["configs"]}
        sf = study_families(configs[spec["forwarding_config"]]) if spec["forwarding_config"] else None
        entry["emulated"] = True
        entry["designed"] = {p: {k: v for k, v in designed_conditions(c).items() if k != "rows"}
                             for p, c in configs.items()}
        entry["dataset"] = recount(ex, lab, cands, ev, se, sf)
        entry["per_campaign"] = {}
        for cid in sorted({e["campaign_id"] for e in ex}):
            sub = [e for e in ex if e["campaign_id"] == cid]
            r = recount(sub, lab, cands, ev, se, sf)
            entry["per_campaign"][cid] = {k: r[k] for k in (
                "accepted_runs", "fault_runs", "control_runs", "conditions", "fault_conditions",
                "runs_per_condition", "protocols", "windows", "active_windows", "faulted_targets",
                "faulted_target_ids")}
            entry["per_campaign"][cid]["fault_families"] = _count(e["fault_family"] for e in sub)
        entry["excluded_runs"] = {"count": len(manifest.get("excluded", [])),
                                  "by_reason": _count(x["reason"] for x in manifest.get("excluded", [])),
                                  "by_campaign": _count(x["campaign_id"] for x in manifest.get("excluded", []))}
        entry["build_manifest_campaigns"] = manifest.get("v2_campaigns", []) + manifest.get("v1_campaigns", [])
        entry["measures"] = measures(reader.csv(f"data/processed/{d}/feature_dictionary_v3.csv"))
        entry["observation_points"] = observation_points(
            reader.csv(f"data/processed/{d}/pair_window.csv"), cands,
            reader.json(f"data/processed/{d}/quality_report.json"))
        if spec["inventory"]:
            inv = reader.csv(spec["inventory"])
            entry["inventory"] = {
                "folders": len(inv),
                "by_role": _count(f"{r['kind']}|{r['protocol']}|{r['role']}|{r['status']}|in_dataset={r['in_dataset']}"
                                  for r in inv)}
        if spec.get("excluded_campaign_evidence"):
            excl = reader.json(EXCLUDED_CAMPAIGNS)["campaigns"]
            entry["excluded_campaigns"] = {}
            for p in spec["excluded_campaign_evidence"]:
                e = reader.json(p)
                scn = {part.removesuffix(".json") for k in e["sha256"] for part in k.split("/") if part.startswith("scn_")}
                entry["excluded_campaigns"][e["campaign"]] = {
                    "status": e["status"], "recorded_runs": e.get("runs"),
                    "run_folders_hashed": len(scn), "reason": excl.get(e["campaign"], "")}
        if name == "LARGE" and raw_dir is not None:
            entry["flows_from_raw"] = flows_from_raw(ex, raw_dir, configs[spec["forwarding_config"]])
        summary["campaigns"][name] = entry
    return summary


def flows_from_raw(experiments: list[dict], raw_dir: Path, config: dict) -> dict:
    """Optional, outside Git: background flow of each accepted LARGE run, from data/raw/large_v1/*/incident.json."""
    names = {(f["source"], f["target"]): n for n, f in config["flows"].items()}
    per_run, missing = {}, []
    for e in experiments:
        p = raw_dir / e["experiment_id"] / "incident.json"
        if not p.exists():
            missing.append(e["experiment_id"])
            continue
        t = json.loads(p.read_text(encoding="utf-8")).get("traffic") or {}
        per_run[e["experiment_id"]] = names.get((t.get("flow_source"), t.get("flow_target")),
                                                "none" if not t.get("flow_source") else "?")
    by_cond = collections.defaultdict(collections.Counter)
    for e in experiments:
        if e["experiment_id"] in per_run:
            by_cond[e["scenario_key"]][per_run[e["experiment_id"]]] += 1
    controls = {k: dict(v) for k, v in sorted(by_cond.items()) if k.startswith("NONE")}
    return {"runs_read": len(per_run), "runs_missing": len(missing),
            "runs_by_flow": _count(per_run.values()), "control_keys_by_flow": controls,
            "note": "read from local raw data outside Git; not reproducible from the tag alone"}


def sources(reader: TagReader) -> dict:
    return {"tag": TAG, "tag_commit": reader.commit(),
            "files": {p: {"git_blob": h, "permalink": f"https://github.com/Bjibjihamza/smartmall-network-digital-twin/blob/{TAG}/{p}"}
                      for p, h in sorted(reader.read.items())}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="compare with the committed summary instead of writing")
    ap.add_argument("--raw-dir", type=Path, help="optional local raw LARGE folder (outside Git) for the flows")
    a = ap.parse_args(argv)
    reader = TagReader()
    summary = build(reader, a.raw_dir)
    files = {"summary.json": summary, "sources.json": sources(reader)}
    if a.raw_dir is not None:
        files = {"flows_from_raw.json": summary["campaigns"]["LARGE"].pop("flows_from_raw")}
    text = {k: json.dumps(v, indent=1, ensure_ascii=False, sort_keys=False) + "\n" for k, v in files.items()}
    if a.check:
        stale = [k for k, t in text.items() if not (OUT / k).exists() or (OUT / k).read_text(encoding="utf-8") != t]
        print("stale: " + ", ".join(stale) if stale else "up to date")
        return 1 if stale else 0
    OUT.mkdir(parents=True, exist_ok=True)
    for k, t in text.items():
        (OUT / k).write_text(t, encoding="utf-8", newline="\n")
        print(f"wrote {(OUT / k).relative_to(REPO).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
