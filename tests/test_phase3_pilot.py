"""LARGE Phase 3: continuous RSTP timeline, tree-stability and rerouted-flow audit checks,
pilot configurations and the observability analysis (no Mininet, no root)."""
import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from smartmall import experiment as X  # noqa: E402
from smartmall import l2safety as L2  # noqa: E402
from smartmall import topology as T  # noqa: E402
from smartmall.audit import audit_experiment  # noqa: E402

LARGE = T.load_topology(ROOT / "topologies" / "large.json")
SMOKE = ROOT / "data" / "validation" / "large_phase2_runner_smoke"
L9_RUN = SMOKE / "scn_20261128T202320Z_456cc5"      # LARGE RSTP, LINK_FAILURE L9 @ 5 Mb/s
NONE_RUN = SMOKE / "scn_20261128T202136Z_3570bf"    # LARGE RSTP, NONE @ 5 Mb/s
START = ["L1", "L3"]


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def change(t, active, down=(), blocked=(), transitional=(), root=("DSW-1",)):
    return {"t": t, "root": list(root), "active": list(active), "down": list(down),
            "blocked": list(blocked), "transitional": list(transitional), "stable": not transitional}


class TimelineTests(unittest.TestCase):
    windows = [{"window_id": "w01", "start_unix": 10.0, "end_unix": 14.0},
               {"window_id": "w02", "start_unix": 14.5, "end_unix": 18.5},
               {"window_id": "w03", "start_unix": 20.0, "end_unix": 24.0}]

    def test_signature_ignores_timer_and_blocked_state(self):
        a = change(0, START, blocked=["L2"])
        b = change(1, START, blocked=[], transitional=["L2"])
        self.assertEqual(L2.forwarding_signature(a), L2.forwarding_signature(b))
        self.assertNotEqual(L2.forwarding_signature(a), L2.forwarding_signature(change(2, ["L1"], down=["L3"])))
        obs = {"root_bridges": ["DSW-1"], "active_links": START, "down_links": []}
        self.assertEqual(L2.forwarding_signature(obs), L2.forwarding_signature(a))

    def test_tree_per_window(self):
        changes = [change(5.0, START), change(14.2, ["L1"], down=["L3"]),   # between w01 and w02
                   change(16.0, START), change(16.1, START, transitional=["L2"])]   # inside w02
        per = L2.tree_per_window(changes, self.windows)
        self.assertEqual(len(per["w01"]), 1)
        self.assertEqual(len(per["w02"]), 2)                  # change inside the window
        self.assertEqual(per["w03"], [L2.forwarding_signature(changes[0])])
        self.assertEqual(L2.tree_per_window([], self.windows)["w01"], [])   # no state known


@unittest.skipUnless(L9_RUN.is_dir() and NONE_RUN.is_dir(), "Phase 2 smoke runs not present")
class TimelineAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def copy(self, run):
        dst = self.tmp / run.name
        shutil.copytree(run, dst)
        return dst

    def edit(self, folder, mutate):
        p = folder / "incident.json"
        gt = json.loads(p.read_text(encoding="utf-8"))
        mutate(gt)
        p.write_text(json.dumps(gt), encoding="utf-8")

    def timeline(self, gt, extra=()):
        obs = gt["bringup"]["convergence"]["observed"]
        first = gt["windows"][0]["start_unix"] - 5
        ch = [change(first, obs["active_links"], blocked=obs["blocked_links"])] + list(extra)
        gt["rstp_timeline"] = {"period_s": 0.25, "polls": 100, "changes": ch}

    def test_rerouted_flow_check(self):
        res = audit_experiment(L9_RUN)
        c = {x["check"]: x for x in res["checks"]}
        self.assertTrue(c["traffic_failed_phase_explained"]["pass"])
        self.assertIn("rerouted", c["traffic_failed_phase_explained"]["detail"])

    def test_none_with_stable_timeline_passes(self):
        run = self.copy(NONE_RUN)
        self.edit(run, self.timeline)
        res = audit_experiment(run)
        self.assertTrue(res["passed"], res["failed_checks"])
        names = {x["check"] for x in res["checks"]}
        self.assertTrue({"rstp_forwarding_constant_within_windows", "rstp_tree_unchanged_by_fault",
                         "rstp_startup_tree_in_healthy_and_recovered_windows"} <= names)

    def test_tree_flap_in_failed_window_fails(self):
        run = self.copy(NONE_RUN)

        def flap(gt):
            w = gt["windows"][4]                         # a FAILED window
            obs = gt["bringup"]["convergence"]["observed"]
            moved = [l for l in obs["active_links"] if l != "L39"] + ["L40"]
            self.timeline(gt, [change(w["start_unix"] + 1.0, sorted(moved, key=T._link_sort_key)),
                               change(w["start_unix"] + 2.0, obs["active_links"])])
        self.edit(run, flap)
        res = audit_experiment(run)
        for name in ("rstp_forwarding_constant_within_windows", "rstp_tree_unchanged_by_fault"):
            self.assertIn(name, res["failed_checks"])

    def test_counter_interval_bound_follows_measured_collection(self):
        import csv
        run = self.copy(NONE_RUN)
        path = run / "port_window_deltas.csv"
        with path.open(newline="", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
            fields = list(rows[0])
        rows[0]["duration_s"] = "3.75"                    # sampled 0.25 s late in the 'before' batch
        with path.open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)
        wid = rows[0]["window_id"]

        def set_before(value):
            def mutate(gt):
                for w in gt["windows"]:
                    if w["window_id"] == wid:
                        w["timing"]["before_collect_s"] = value
            return mutate
        self.edit(run, set_before(0.45))                  # measured: explains the short interval
        self.assertNotIn("delta_durations", audit_experiment(run)["failed_checks"])
        self.edit(run, set_before(0.10))                  # measured: does not explain it
        self.assertIn("delta_durations", audit_experiment(run)["failed_checks"])

    def test_old_incidents_have_no_timeline_checks(self):
        names = {x["check"] for x in audit_experiment(NONE_RUN)["checks"]}
        self.assertNotIn("rstp_forwarding_constant_within_windows", names)


class PilotConfigTests(unittest.TestCase):
    campaign = load_script("run_small_scenario_campaign")

    def test_pilot_configs_plan_and_keep_phase2_forwarding(self):
        smoke = json.loads((ROOT / "configs" / "large_phase2_smoke.json").read_text(encoding="utf-8"))
        for name, n in (("large_phase3_applicability.json", 6), ("large_phase3_pilot.json", 18)):
            config = json.loads((ROOT / "configs" / name).read_text(encoding="utf-8"))
            self.assertEqual(config["forwarding"], smoke["forwarding"])          # validated RSTP block
            runs = self.campaign.expand_plan(config, LARGE)
            self.assertEqual(len(runs), n)
            for r in runs:
                self.assertTrue(r["plan"]["emulation_ready"]["ready"], r["scenario"])
                self.assertIsNone(r["plan"]["expectation_undetermined"])
            # deterministic order and seeds
            again = self.campaign.expand_plan(config, LARGE)
            self.assertEqual([(r["scenario"], r["run_seed"]) for r in runs],
                             [(r["scenario"], r["run_seed"]) for r in again])

    def test_expectations_of_representative_cases(self):
        fwd = json.loads((ROOT / "configs" / "large_phase2_smoke.json").read_text(encoding="utf-8"))["forwarding"]

        def plan(ft, target=None, params=None, load=5):
            return X.build_plan(LARGE, ft, target, params, load, "PC-SHOP-01", "SRV-WEB",
                                {"policy": "access_coverage"}, fwd)
        self.assertEqual(plan("NODE_FAILURE", "DSW-2")["expected"]["disrupted_pairs_failed_phase"], [])
        self.assertEqual(len(plan("NODE_FAILURE", "SW-RETAIL-A")["expected"]["disrupted_pairs_failed_phase"]), 8)
        self.assertEqual(len(plan("SWITCH_BLACKHOLE", "DSW-2")["expected"]["disrupted_pairs_failed_phase"]), 18)
        self.assertEqual(plan("LINK_FAILURE", "L10")["flow_relation"]["relation"], "flow_not_on_fault_path")
        self.assertEqual(len(plan("LINK_DELAY", "L39", {"added_delay_ms": 20})["expected"]["impaired_pairs"]), 7)


@unittest.skipUnless(NONE_RUN.is_dir(), "Phase 2 smoke runs not present")
class ObservabilityAnalysisTests(unittest.TestCase):
    analyzer = load_script("analyze_large_pilot")

    def test_classification_of_known_runs(self):
        none = self.analyzer.analyse(NONE_RUN)
        self.assertEqual(none["observability"], "unobservable")
        self.assertTrue(none["audit_passed"])
        l9 = self.analyzer.analyse(L9_RUN)
        self.assertEqual(l9["connectivity"]["unreachable_failed"], 0)
        self.assertTrue(l9["interfaces"]["state_visible"])            # L9 admin-down / no carrier
        self.assertIn(l9["observability"], ("interface_only", "flow_only", "probe_degradation"))
        self.assertTrue(l9["injection_verified"])


if __name__ == "__main__":
    unittest.main()
