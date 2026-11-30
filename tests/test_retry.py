"""LARGE Phase 4C: targeted retries of rejected conditions (campaign runner) and the dataset
builder's one-accepted-attempt-per-(condition, repetition) selection. No Mininet, no runs."""
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from smartmall import topology as T  # noqa: E402


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CAMP = load_script("run_small_scenario_campaign")
BUILD = load_script("build_small_dataset")
DESIGN = ROOT / "configs" / "large_phase4_dataset.json"


def plan_tranche(k=1, n=5):
    config = json.loads(DESIGN.read_text(encoding="utf-8"))
    runs = CAMP.expand_plan(config, T.load_topology(ROOT / "topologies" / "large.json"))
    return runs, [r for r in runs if (r["repetition"] - 1) % n == k - 1]


def manifest(cid, runs, audits, started="2026-12-01T00:00:00", sha="S"):
    recs = []
    for i, (r, a) in enumerate(zip(runs, audits)):
        recs.append({"order": r["order"], "repetition": r["repetition"], "run_seed": r["run_seed"],
                     "condition": r["condition"], "audit": a, "experiment_id": f"{cid}_e{i}"})
    return {"campaign_id": cid, "config_sha256": sha, "started_at_utc": started, "runs": recs}


class PlanRetriesTests(unittest.TestCase):
    def setUp(self):
        self.all_runs, self.t1 = plan_tranche()
        self.audits = ["PASS"] * len(self.t1)
        self.audits[3] = "FAIL"
        self.audits[10] = "NOT_RUN"
        self.audits[20] = "AUDIT_ERROR"
        self.orig = manifest("orig", self.t1, self.audits)

    def test_selects_only_unpassed_keys_with_original_seed_and_repetition(self):
        sel, problems = CAMP.plan_retries(self.all_runs, [self.orig], config_sha="S")
        self.assertEqual(problems, [])
        self.assertEqual({CAMP.run_key(r) for r in sel},
                         {CAMP.run_key(self.t1[i]) for i in (3, 10, 20)})
        for r in sel:
            orig = next(x for x in self.t1 if CAMP.run_key(x) == CAMP.run_key(r))
            self.assertEqual((r["run_seed"], r["repetition"], r["order"]),
                             (orig["run_seed"], orig["repetition"], orig["order"]))
            self.assertEqual(r["attempt"], 2)
            self.assertEqual(len(r["prior_attempts"]), 1)

    def test_other_tranches_never_selected(self):
        sel, _ = CAMP.plan_retries(self.all_runs, [self.orig], config_sha="S")
        self.assertTrue(all(r["repetition"] == 1 for r in sel))

    def test_condition_filter(self):
        cid = self.t1[3]["condition"]["condition_id"]
        sel, problems = CAMP.plan_retries(self.all_runs, [self.orig], [cid], config_sha="S")
        self.assertEqual(problems, [])
        self.assertEqual([CAMP.run_key(r) for r in sel], [CAMP.run_key(self.t1[3])])

    def test_passed_condition_refused(self):
        cid = self.t1[0]["condition"]["condition_id"]
        sel, problems = CAMP.plan_retries(self.all_runs, [self.orig], [cid], config_sha="S")
        self.assertEqual(sel, [])
        self.assertTrue(any("already has a PASS" in p for p in problems))

    def test_unknown_condition_refused(self):
        _, problems = CAMP.plan_retries(self.all_runs, [self.orig], ["c_doesnotexist"], config_sha="S")
        self.assertTrue(any("not attempted" in p for p in problems))

    def test_attempt_limit(self):
        retry1 = manifest("retry1", [self.t1[3]], ["FAIL"], started="2026-12-01T01:00:00")
        sel, problems = CAMP.plan_retries(self.all_runs, [self.orig, retry1], config_sha="S")
        r3 = next(r for r in sel if CAMP.run_key(r) == CAMP.run_key(self.t1[3]))
        self.assertEqual(r3["attempt"], 3)
        retry2 = manifest("retry2", [self.t1[3]], ["FAIL"], started="2026-12-01T02:00:00")
        sel, problems = CAMP.plan_retries(self.all_runs, [self.orig, retry1, retry2], config_sha="S")
        self.assertNotIn(CAMP.run_key(self.t1[3]), {CAMP.run_key(r) for r in sel})
        self.assertTrue(any("limit 3 reached" in p for p in problems))
        _, problems = CAMP.plan_retries(self.all_runs, [self.orig], max_attempts=9)
        self.assertTrue(problems)

    def test_retry_after_pass_is_not_selected(self):
        retry1 = manifest("retry1", [self.t1[3]], ["PASS"], started="2026-12-01T01:00:00")
        sel, _ = CAMP.plan_retries(self.all_runs, [self.orig, retry1], config_sha="S")
        self.assertNotIn(CAMP.run_key(self.t1[3]), {CAMP.run_key(r) for r in sel})

    def test_config_mismatch_refused(self):
        sel, problems = CAMP.plan_retries(self.all_runs, [self.orig], config_sha="OTHER")
        self.assertEqual(sel, [])
        self.assertTrue(any("config differs" in p for p in problems))

    def test_seed_mismatch_refused(self):
        bad = json.loads(json.dumps(self.orig))
        bad["runs"][3]["run_seed"] += 1
        sel, problems = CAMP.plan_retries(self.all_runs, [bad], config_sha="S")
        self.assertTrue(any("seed differs" in p for p in problems))
        self.assertNotIn(CAMP.run_key(self.t1[3]), {CAMP.run_key(r) for r in sel})

    def test_legacy_manifest_without_conditions_refused(self):
        legacy = {"campaign_id": "small", "config_sha256": "S", "runs": [{"repetition": 1, "audit": "FAIL"}]}
        sel, problems = CAMP.plan_retries(self.all_runs, [legacy], config_sha="S")
        self.assertEqual(sel, [])
        self.assertTrue(any("condition_id" in p for p in problems))

    def test_runner_command_unchanged_by_retry_fields(self):
        cfg = json.loads(DESIGN.read_text(encoding="utf-8"))
        sel, _ = CAMP.plan_retries(self.all_runs, [self.orig], config_sha="S")
        orig = next(x for x in self.t1 if CAMP.run_key(x) == CAMP.run_key(sel[0]))
        self.assertEqual(CAMP.runner_cmd(sel[0], "X", cfg), CAMP.runner_cmd(orig, "X", cfg))


class SelectAttemptsTests(unittest.TestCase):
    def cand(self, eid, key, passed, started, order=1):
        return {"campaign_id": eid.split("_")[0], "started_at_utc": started, "order": order,
                "experiment_id": eid, "key": key, "passed": passed}

    def test_first_pass_accepted_failures_and_duplicates_excluded(self):
        k = ("c_x", 1)
        c = [self.cand("orig_a", k, False, "2026-12-01T00"),
             self.cand("retry1_a", k, True, "2026-12-01T01"),
             self.cand("retry2_a", k, True, "2026-12-01T02")]
        d = BUILD.select_attempts(c)
        self.assertNotIn("orig_a", d)                       # failures are excluded by the audit path
        self.assertIsNone(d["retry1_a"])
        self.assertIn("duplicate valid attempt", d["retry2_a"])

    def test_chronological_not_argument_order(self):
        k = ("c_y", 2)
        c = [self.cand("late_a", k, True, "2026-12-02"), self.cand("early_a", k, True, "2026-12-01")]
        d = BUILD.select_attempts(c)
        self.assertIsNone(d["early_a"])
        self.assertIsNotNone(d["late_a"])

    def test_runs_without_condition_never_deduplicated(self):
        c = [self.cand("s1", None, True, "2026-11-25"), self.cand("s2", None, True, "2026-11-25")]
        self.assertEqual(BUILD.select_attempts(c), {"s1": None, "s2": None})

    def test_distinct_repetitions_are_distinct_keys(self):
        c = [self.cand("a", ("c_z", 1), True, "t"), self.cand("b", ("c_z", 2), True, "t")]
        self.assertEqual(BUILD.select_attempts(c), {"a": None, "b": None})


if __name__ == "__main__":
    unittest.main()
