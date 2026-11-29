"""LARGE Phase 4A: RSTP tree prediction, probe observability/ambiguity analysis, multi-flow
campaign expansion with condition IDs and replicate tranches, and the dataset design config
(no Mininet, no root, no runs)."""
import importlib.util
import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from smartmall import campaign_design as CD  # noqa: E402
from smartmall import experiment as X  # noqa: E402
from smartmall import forwarding as F  # noqa: E402
from smartmall import l2safety as L2  # noqa: E402
from smartmall import probes as P  # noqa: E402
from smartmall import scenarios as S  # noqa: E402
from smartmall import topology as T  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
LARGE = T.load_topology(ROOT / "topologies" / "large.json")
SMALL = T.load_topology(ROOT / "topologies" / "small.json")
PRI = {"DSW-1": 4096, "DSW-2": 8192}
DESIGN = ROOT / "configs" / "large_phase4_dataset.json"


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def measured(fixture):
    return L2.observe_tree(LARGE, L2.parse_rstp_show((FIX / fixture).read_text(encoding="utf-8")))


class TreePredictionTests(unittest.TestCase):
    def test_matches_measured_trees(self):
        conv = measured("rstp_show_large_converged.txt")
        pred = L2.predict_tree(LARGE, PRI)
        self.assertEqual((pred["blocked_links"], pred["active_links"]), (conv["blocked_links"], conv["active_links"]))
        l9 = measured("rstp_show_large_L9_down.txt")
        pred = L2.predict_tree(LARGE, PRI, failed_links=["L9"])
        self.assertEqual((pred["blocked_links"], pred["down_links"]), (l9["blocked_links"], l9["down_links"]))

    def test_measured_phase2_and_3_failure_trees(self):
        # L1 down and DSW-2 down, as measured in Phase 2 (events) and Phase 3 (incidents)
        self.assertEqual(L2.predict_tree(LARGE, PRI, failed_links=["L1"])["blocked_links"],
                         ["L5", "L10", "L14", "L20", "L24", "L30", "L35", "L39"])
        self.assertEqual(L2.predict_tree(LARGE, PRI, failed_nodes=["DSW-2"])["blocked_links"], ["L10", "L30"])

    def test_root_failure_elects_next_priority(self):
        self.assertEqual(L2.predict_tree(LARGE, PRI, failed_nodes=["DSW-1"])["roots"], ["DSW-2"])
        # partition: SW-RETAIL-A cut off -> separate root
        roots = L2.predict_tree(LARGE, PRI, failed_links=["L9", "L10"])["roots"]
        self.assertEqual(sorted(roots), ["DSW-1", "SW-RETAIL-A"])

    def test_small_tree(self):
        pred = L2.predict_tree(SMALL)
        self.assertEqual(pred["blocked_links"], [])
        self.assertEqual(pred["active_links"], [l["id"] for l in SMALL["links"]])


class ObservabilityAnalysisTests(unittest.TestCase):
    fwd = F.normalize_forwarding(LARGE, {"mode": "rstp", "bridge_priorities": PRI,
                                          "blocked_links": L2.predict_tree(LARGE, PRI)["blocked_links"]})
    pairs = [tuple(p) for p in P.select_probe_pairs(LARGE, {"policy": "access_coverage"})[0]]

    def obs(self, ft, target=None, params=None, load=0, flow_path=None):
        sc = S.validate_scenario(LARGE, ft, target, params or {})
        return CD.observability(CD.probe_signature(LARGE, self.fwd, sc, self.pairs, load, flow_path))

    def test_phase3_measured_classes_are_predicted(self):
        self.assertEqual(self.obs("LINK_FAILURE", "L10"), "probe_invisible")        # measured interface_only
        self.assertEqual(self.obs("NODE_FAILURE", "DSW-2"), "probe_invisible")      # measured interface_only
        self.assertEqual(self.obs("LINK_FAILURE", "L9"), "probe_marginal")          # measured +2.1 ms
        self.assertEqual(self.obs("SWITCH_BLACKHOLE", "DSW-2"), "probe_disruption")
        self.assertEqual(self.obs("NODE_FAILURE", "SW-RETAIL-A"), "probe_disruption")
        self.assertEqual(self.obs("LINK_DELAY", "L39", {"added_delay_ms": 20}), "probe_visible")
        self.assertEqual(self.obs("NONE"), "probe_invisible")

    def test_capacity_only_visible_when_binding(self):
        path = ["L11", "L9", "L1", "L39", "L42"]
        params = {"bw_mbps": 10, "queue_pkts": 100}
        self.assertEqual(self.obs("LINK_BANDWIDTH", "L42", params, 40, path), "probe_visible")
        self.assertEqual(self.obs("LINK_BANDWIDTH", "L42", params, 5, path), "probe_invisible")
        self.assertEqual(self.obs("LINK_BANDWIDTH", "L42", params, 40, ["L26", "L28"]), "probe_invisible")

    def test_access_coverage_as_identifying_as_all_pairs(self):
        allp = [tuple(p) for p in P.select_probe_pairs(LARGE, {"policy": "all_pairs"})[0]]
        for fam in ("LINK_FAILURE", "NODE_FAILURE", "SWITCH_BLACKHOLE"):
            cands = CD.candidate_scenarios(LARGE, fam)
            a = CD.ambiguity_classes(LARGE, self.fwd, cands, self.pairs)
            b = CD.ambiguity_classes(LARGE, self.fwd, cands, allp)
            self.assertEqual(len(a), len(b), fam)

    def test_link_roles(self):
        roles = {l["id"]: CD.link_role(LARGE, self.fwd, l["id"]) for l in LARGE["links"]}
        self.assertEqual(Counter(roles.values()), Counter({"access": 24, "blocked": 9, "active_uplink": 8,
                                                           "distribution_active": 2}))


class MultiFlowCampaignTests(unittest.TestCase):
    campaign = load_script("run_small_scenario_campaign")

    def config(self, **over):
        cfg = json.loads(DESIGN.read_text(encoding="utf-8"))
        cfg.update(over)
        return cfg

    def test_design_expands_with_unique_conditions_and_replicate_tranches(self):
        runs = self.campaign.expand_plan(self.config(), LARGE)
        self.assertEqual(len(runs), 225)
        conds = Counter(r["condition"]["condition_id"] for r in runs)
        self.assertEqual(len(conds), 45)
        self.assertEqual(set(conds.values()), {5})
        self.assertTrue(all(r["plan"]["emulation_ready"]["ready"] for r in runs))
        # every flow run carries its endpoints; idle control has no flow
        for r in runs:
            if r["load_mbps"]:
                self.assertEqual((r["flow"]["source"], r["flow"]["target"]),
                                 (r["plan"]["flow_source"], r["plan"]["flow_target"]))
            else:
                self.assertIsNone(r["condition"]["flow_id"])
        # tranche k = repetition k (one complete replicate per tranche)
        for k in range(1, 6):
            sel = [r for r in runs if (r["repetition"] - 1) % 5 == k - 1]
            self.assertEqual(sorted(r["condition"]["condition_id"] for r in sel), sorted(conds))
        # deterministic
        again = self.campaign.expand_plan(self.config(), LARGE)
        self.assertEqual([(r["condition"]["condition_id"], r["run_seed"]) for r in runs],
                         [(r["condition"]["condition_id"], r["run_seed"]) for r in again])

    def test_runner_command_carries_flow_and_condition(self):
        runs = self.campaign.expand_plan(self.config(), LARGE)
        r = next(x for x in runs if x["condition"]["flow_id"] == "F2")
        cmd = self.campaign.runner_cmd(r, "CID", self.config())
        self.assertEqual(cmd[cmd.index("--flow-source") + 1], "CAMERA-01")
        self.assertEqual(cmd[cmd.index("--flow-id") + 1], "F2")
        self.assertEqual(cmd[cmd.index("--condition-id") + 1], r["condition"]["condition_id"])
        self.assertEqual(cmd.count("--flow-source"), 1)
        idle = next(x for x in runs if x["load_mbps"] == 0)
        self.assertNotIn("--flow-source", self.campaign.runner_cmd(idle, "CID", self.config()))

    def test_invalid_designs_rejected(self):
        base = self.config()
        bad_flow = dict(base, scenarios=[{"fault_type": "NONE", "loads_mbps": [5], "flow": "F9"}])
        no_flow = dict(base, scenarios=[{"fault_type": "NONE", "loads_mbps": [5]}])
        dup = dict(base, scenarios=[{"fault_type": "NONE", "loads_mbps": [5], "flow": "F1"}] * 2)
        typo = dict(base, scenarios=[{"fault_type": "NONE", "loads_mbps": [5], "flow": "F1", "flwo": 1}])
        both = dict(base, traffic={"flow_source": "PC-SHOP-01", "flow_target": "SRV-WEB"})
        for cfg in (bad_flow, no_flow, dup, typo, both):
            with self.assertRaises(X.ConfigError):
                self.campaign.expand_plan(cfg, LARGE)

    def test_small_configs_unaffected(self):
        config = json.loads((ROOT / "configs" / "small_stageB_full.json").read_text(encoding="utf-8"))
        for r in self.campaign.expand_plan(config, SMALL):
            self.assertNotIn("condition", r)
            cmd = self.campaign.runner_cmd(r, "CID", config)
            self.assertNotIn("--condition-id", cmd)


SMOKE = ROOT / "data" / "validation" / "large_phase2_runner_smoke"


@unittest.skipUnless(SMOKE.is_dir(), "Phase 2 smoke runs not present")
class PredictionFromIncidentTests(unittest.TestCase):
    analyzer = load_script("analyze_large_pilot")

    def test_prediction_agrees_with_measurement(self):
        for run, expected in (("scn_20261128T202320Z_456cc5", "probe_marginal"),     # L9 failure
                              ("scn_20261128T202136Z_3570bf", "probe_invisible")):   # NONE
            folder = SMOKE / run
            pred = self.analyzer.predict_for(folder)
            self.assertEqual(pred, expected)
            measured = self.analyzer.analyse(folder)["observability"]
            self.assertIn(measured, self.analyzer.DESIGN_TO_MEASURED[pred])


@unittest.skipUnless(SMOKE.is_dir(), "Phase 2 smoke runs not present")
class FeatureChannelTests(unittest.TestCase):
    """G1 (probes) vs G2 (passive counters) vs G3 (operational), without target knowledge."""
    analyzer = load_script("analyze_large_pilot")

    def test_channels_of_known_runs(self):
        none = self.analyzer.analyse(SMOKE / "scn_20261128T202136Z_3570bf")["channels"]
        self.assertEqual((none["G1_probes"], none["G2_passive"], none["G3_operational"]), (False, False, False))
        self.assertEqual(none["lowest_primary_channel"], "none")
        l9 = self.analyzer.analyse(SMOKE / "scn_20261128T202320Z_456cc5")["channels"]
        self.assertTrue(l9["G2_passive"])                  # the flow moves off L9 onto L10/L3
        self.assertTrue(l9["G2_target_interface_changed"])
        self.assertTrue(l9["G3_operational"])              # L9 admin-down (excluded from primary inputs)
        self.assertEqual(len(l9["G3_state_interfaces"]), 2)


class DesignCheckTests(unittest.TestCase):
    checker = load_script("check_large_campaign_design")

    def test_design_passes_and_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "check.json"
            argv = sys.argv
            sys.argv = ["x", str(DESIGN), "--out", str(out)]
            try:
                rc = self.checker.main()
            finally:
                sys.argv = argv
            rep = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(rc, 0, rep["problems"])
        self.assertEqual((rep["runs"], rep["n_conditions"], len(rep["conditions"])), (225, 45, 45))
        self.assertIn("LINK_FAILURE L10", rep["probe_invisible_faults"])
        self.assertIn(["LINK_FAILURE L43", "NODE_FAILURE SRV-MONITOR"], rep["probe_ambiguity_groups"])
        self.assertEqual(len({json.dumps(v, sort_keys=True) for v in rep["tranches"].values()}), 1)

    def test_exclusions_detected(self):
        cfg = json.loads(DESIGN.read_text(encoding="utf-8"))
        cfg["scenarios"] = [
            {"fault_type": "LINK_LOSS", "target": "L39", "params": {"loss_pct": 20}, "loads_mbps": [5], "flow": "F1"},
            {"fault_type": "LINK_BANDWIDTH", "target": "L39", "params": {"bw_mbps": 10, "queue_pkts": 100},
             "loads_mbps": [40], "flow": "F1"},
            {"fault_type": "SWITCH_BLACKHOLE", "target": "DSW-1", "loads_mbps": [5], "flow": "F1"},
            {"fault_type": "LINK_DELAY", "target": "L28", "params": {"added_delay_ms": 20}, "loads_mbps": [5], "flow": "F1"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            c, out = Path(tmp) / "c.json", Path(tmp) / "o.json"
            c.write_text(json.dumps(cfg), encoding="utf-8")
            argv = sys.argv
            sys.argv = ["x", str(c), "--out", str(out)]
            try:
                rc = self.checker.main()
            finally:
                sys.argv = argv
            probs = json.loads(out.read_text(encoding="utf-8"))["problems"]
        self.assertEqual(rc, 1)
        joined = " ".join(probs)
        for needle in ("inter-switch loss 20", "congestion on inter-switch link L39", "RSTP root DSW-1",
                       "LINK_DELAY L28 not on its flow's path"):
            self.assertIn(needle, joined)


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(SMOKE.is_dir(), "Phase 2 smoke runs not present")
class NoFlowAuditTests(unittest.TestCase):
    """LARGE load-0 controls declare no background flow (flow_relation None); Phase 4C tranche 1
    aborted on this. The audit must run, and judge the experiment without a flow relation."""

    def test_audit_without_flow(self):
        import shutil
        from smartmall.audit import audit_experiment
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "scn_noflow"
            shutil.copytree(SMOKE / "scn_20261128T202136Z_3570bf", dst)
            gt = json.loads((dst / "incident.json").read_text(encoding="utf-8"))
            gt["traffic"].update({"offered_mbps": 0, "flow_relation": None,
                                  "flow_source": None, "flow_target": None})
            (dst / "incident.json").write_text(json.dumps(gt), encoding="utf-8")
            res = audit_experiment(dst)
            names = {c["check"] for c in res["checks"]}
            self.assertNotIn("traffic_healthy_recovered_rates", names)   # no flow -> no traffic checks
            self.assertIn("status_completed", names)
