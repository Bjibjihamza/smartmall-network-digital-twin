"""LARGE Phase 4 production: resume of interrupted campaigns (--resume-of) and its interaction with
targeted retries (--retry-of) and the dataset builder's attempt selection. No Mininet, no runs."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from test_retry import BUILD, CAMP, DESIGN, ROOT, manifest, plan_tranche

SHA = CAMP.sha256(DESIGN)
SEED = json.loads(DESIGN.read_text(encoding="utf-8"))["seed"]
T1 = {"k": 1, "n": 5}


def campaign(cid, runs, audits, started, parents=None, kind=None, tranche=T1):
    m = manifest(cid, runs, audits, started=started, sha=SHA)
    m.update({"seed": SEED, "tranche": tranche, "status": "running"})
    if kind == "retry":
        m["retry"] = {"retry_of": parents}
    elif kind == "resume":
        m["resume"] = {"resume_of": parents}
    return m


def keys(runs):
    return [CAMP.run_key(r) for r in runs]


class PlanResumeTests(unittest.TestCase):
    def setUp(self):
        self.all_runs, self.t1 = plan_tranche()
        # interrupted after 30 of 45 runs: rows 0-29, with one FAIL and one NOT_RUN among them
        audits = ["PASS"] * 30
        audits[5], audits[12] = "FAIL", "NOT_RUN"
        self.orig = campaign("orig", self.t1[:30], audits, "2026-12-02T00")

    def resume(self, chain, runs=None, **kw):
        kw.setdefault("tranche", T1)
        return CAMP.plan_resume(self.t1 if runs is None else runs, chain, SHA, SEED, **kw)

    def test_selects_exactly_the_never_attempted_keys_with_plan_seed_order_and_command(self):
        sel, problems = self.resume([self.orig])
        self.assertEqual(problems, [])
        self.assertEqual(keys(sel), keys(self.t1[30:]))
        cfg = json.loads(DESIGN.read_text(encoding="utf-8"))
        for r, planned in zip(sel, self.t1[30:]):
            self.assertEqual((r["order"], r["run_seed"], r["repetition"]),
                             (planned["order"], planned["run_seed"], planned["repetition"]))
            self.assertNotIn("attempt", r)
            self.assertEqual(CAMP.runner_cmd(r, "X", cfg), CAMP.runner_cmd(planned, "X", cfg))

    def test_attempted_keys_never_resumed_whatever_their_audit(self):
        sel, _ = self.resume([self.orig])
        self.assertFalse(set(keys(sel)) & set(keys(self.t1[:30])))   # PASS, FAIL and NOT_RUN alike

    def test_second_interruption_resumes_only_the_remainder(self):
        r1 = campaign("res1", self.t1[30:38], ["PASS"] * 8, "2026-12-02T02", ["orig"], "resume")
        sel, problems = self.resume([self.orig, r1])
        self.assertEqual(problems, [])
        self.assertEqual(keys(sel), keys(self.t1[38:]))

    def test_complete_chain_resumes_nothing(self):
        r1 = campaign("res1", self.t1[30:], ["PASS"] * 15, "2026-12-02T02", ["orig"], "resume")
        self.assertEqual(self.resume([self.orig, r1]), ([], []))

    def test_config_campaign_seed_and_row_seed_mismatches_refused(self):
        self.assertTrue(any("config differs" in p for p in
                            CAMP.plan_resume(self.t1, [self.orig], "OTHER", SEED, T1)[1]))
        self.assertTrue(any("campaign seed" in p for p in
                            CAMP.plan_resume(self.t1, [self.orig], SHA, SEED + 1, T1)[1]))
        bad = json.loads(json.dumps(self.orig))
        bad["runs"][7]["run_seed"] += 1
        sel, problems = self.resume([bad])
        self.assertEqual(sel, [])
        self.assertTrue(any("seed differs" in p for p in problems))

    def test_tranche_scope_mismatch_refused(self):
        _, t2 = plan_tranche(2)
        sel, problems = CAMP.plan_resume(t2, [self.orig], SHA, SEED, {"k": 2, "n": 5})
        self.assertEqual(sel, [])
        self.assertTrue(any("tranche 1/5 differs" in p for p in problems))
        sel, problems = CAMP.plan_resume(self.all_runs, [self.orig], SHA, SEED, None)
        self.assertTrue(any("full plan" in p for p in problems))

    def test_row_outside_the_plan_scope_refused(self):
        _, t2 = plan_tranche(2)
        mixed = json.loads(json.dumps(self.orig))
        mixed["runs"].append(manifest("x", t2[:1], ["PASS"], sha=SHA)["runs"][0])
        sel, problems = self.resume([mixed])
        self.assertEqual(sel, [])
        self.assertTrue(any("not in this resume's plan scope" in p for p in problems))

    def test_legacy_rows_without_condition_refused(self):
        legacy = {"campaign_id": "small", "config_sha256": SHA, "seed": SEED,
                  "runs": [{"repetition": 1, "audit": "PASS"}]}
        sel, problems = self.resume([legacy])
        self.assertEqual(sel, [])
        self.assertTrue(any("condition_id" in p for p in problems))


class ResumeRetryInteractionTests(unittest.TestCase):
    """Interrupted tranche -> resume (interrupted again) -> resume -> retries -> dataset selection."""

    def setUp(self):
        self.all_runs, self.t1 = plan_tranche()
        self.t1_runs = [r for r in self.all_runs if r["repetition"] == 1]
        a = ["PASS"] * 20
        a[3] = "FAIL"
        self.orig = campaign("orig", self.t1[:20], a, "2026-12-02T00")

    def test_full_lineage_reaches_one_pass_per_key_without_duplicates(self):
        chain = [self.orig]
        res1, _ = CAMP.plan_resume(self.t1, chain, SHA, SEED, T1)
        self.assertEqual(keys(res1), keys(self.t1[20:]))
        # resume 1 is interrupted too, after 10 runs, one of them failing
        r1a = ["PASS"] * 10
        r1a[2] = "FAIL"
        chain.append(campaign("res1", res1[:10], r1a, "2026-12-02T02", ["orig"], "resume"))
        # a retry now must not pick up never-attempted keys and must cover both failures
        retry_sel, problems = CAMP.plan_retries(self.t1, chain, config_sha=SHA)
        self.assertEqual(problems, [])
        self.assertEqual(set(keys(retry_sel)), {CAMP.run_key(self.t1[3]), CAMP.run_key(res1[2])})
        res2, _ = CAMP.plan_resume(self.t1, chain, SHA, SEED, T1)
        self.assertEqual(keys(res2), keys(res1[10:]))
        self.assertFalse(set(keys(res2)) & set(keys(retry_sel)))
        chain.append(campaign("res2", res2, ["PASS"] * len(res2), "2026-12-02T03", ["orig", "res1"], "resume"))
        retry_sel, _ = CAMP.plan_retries(self.t1, chain, config_sha=SHA)
        self.assertTrue(all(r["attempt"] == 2 for r in retry_sel))
        chain.append(campaign("retry1", retry_sel, ["PASS"] * len(retry_sel), "2026-12-02T04",
                              ["orig", "res1", "res2"], "retry"))
        # nothing left for either mode
        self.assertEqual(CAMP.plan_resume(self.t1, chain, SHA, SEED, T1), ([], []))
        self.assertEqual(CAMP.plan_retries(self.t1, chain, config_sha=SHA)[0], [])
        # every planned key has exactly one accepted experiment; failures stay excluded
        cands = [{"campaign_id": m["campaign_id"], "started_at_utc": m["started_at_utc"],
                  "order": rec["order"], "experiment_id": rec["experiment_id"],
                  "key": CAMP.run_key(rec), "passed": rec["audit"] == "PASS"}
                 for m in chain for rec in m["runs"]]
        accepted = [e for e, why in BUILD.select_attempts(cands).items() if why is None]
        by_key = {c["experiment_id"]: c["key"] for c in cands}
        self.assertEqual(sorted(by_key[e] for e in accepted), sorted(keys(self.t1)))
        # seeds of every attempt of a key are identical to the plan
        plan_seed = {CAMP.run_key(r): r["run_seed"] for r in self.t1}
        self.assertTrue(all(rec["run_seed"] == plan_seed[CAMP.run_key(rec)]
                            for m in chain for rec in m["runs"]))

    def test_retry_before_resume_counts_retried_keys_as_attempted(self):
        retry_sel, _ = CAMP.plan_retries(self.t1, [self.orig], config_sha=SHA)
        retry = campaign("retry1", retry_sel, ["PASS"], "2026-12-02T01", ["orig"], "retry")
        sel, problems = CAMP.plan_resume(self.t1, [self.orig, retry], SHA, SEED, T1)
        self.assertEqual(problems, [])
        self.assertEqual(keys(sel), keys(self.t1[20:]))


class LineageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        _, t1 = plan_tranche()
        self.orig = campaign("orig", t1[:20], ["PASS"] * 20, "2026-12-02T00")
        self.res1 = campaign("res1", t1[20:30], ["PASS"] * 10, "2026-12-02T01", ["orig"], "resume")
        self.retry = campaign("retry1", t1[:1], ["PASS"], "2026-12-02T02", ["orig", "res1"], "retry")
        for m in (self.orig, self.res1, self.retry):
            (self.root / m["campaign_id"]).mkdir()
            (self.root / m["campaign_id"] / "manifest.json").write_text(json.dumps(m))

    def tearDown(self):
        self.tmp.cleanup()

    def test_closed_chain_accepted(self):
        self.assertEqual(CAMP.lineage_problems([self.orig, self.res1, self.retry], self.root), [])

    def test_missing_ancestor_refused(self):
        problems = CAMP.lineage_problems([self.res1, self.retry], self.root)
        self.assertTrue(any("derived from orig, which is not given" in p for p in problems))

    def test_missing_descendant_refused(self):
        problems = CAMP.lineage_problems([self.orig, self.res1], self.root)
        self.assertTrue(any("retry1: derived from the given chain but not given" in p for p in problems))

    def test_excluded_campaigns_refused_as_ancestors(self):
        registry = json.loads((ROOT / "configs" / "excluded_campaigns.json").read_text(encoding="utf-8"))
        banned_id = sorted(registry["campaigns"])[0]
        hits = CAMP.excluded_in_chain([{"campaign_id": banned_id}, self.orig])
        self.assertEqual(len(hits), 1)
        self.assertTrue(hits[0].startswith(banned_id))


class UnrecordedAndLiveProcessTests(unittest.TestCase):
    def test_raw_folder_without_manifest_row_is_reported_not_counted(self):
        _, t1 = plan_tranche()
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp)
            for name, cid, r in (("scn_a", "orig", t1[0]), ("scn_b", "orig", t1[1]), ("scn_c", "other", t1[2])):
                (raw / "large_v1" / name).mkdir(parents=True)
                (raw / "large_v1" / name / "incident.json").write_text(json.dumps(
                    {"campaign_id": cid, "condition": r["condition"], "repetition": r["repetition"]}))
            found = CAMP.unrecorded_experiments(["orig"], recorded={"scn_a"}, raw_root=raw)
        self.assertEqual(list(found), [CAMP.run_key(t1[1])])
        self.assertTrue(found[CAMP.run_key(t1[1])][0].endswith("large_v1/scn_b"))

    @unittest.skipUnless(Path("/proc").is_dir(), "live-process detection reads Linux /proc")
    def test_live_runner_detected_and_own_ancestors_ignored(self):
        self.assertFalse(any(str(os.getpid()) + ":" in p for p in CAMP.live_campaign_processes()))
        proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)",
                                 "scripts/run_small_scenario.py"])
        try:
            time.sleep(0.2)
            self.assertTrue(any(p.startswith(f"{proc.pid}:") for p in CAMP.live_campaign_processes()))
        finally:
            proc.kill()
            proc.wait()


class ResumeCliTests(unittest.TestCase):
    """Dry-run CLI on a temporary interrupted campaign: nothing is executed or written."""

    def run_cli(self, *args):
        return subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / "run_small_scenario_campaign.py"),
                               str(DESIGN), "--dry-run", *args], cwd=ROOT, capture_output=True, text=True)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        _, t1 = plan_tranche()
        self.dir = Path(self.tmp.name) / "campaign_LARGE_phase4_dataset_test_interrupted"
        self.dir.mkdir()
        m = campaign(self.dir.name, t1[:30], ["PASS"] * 30, "2026-12-02T00")
        (self.dir / "manifest.json").write_text(json.dumps(m))
        self.before = (self.dir / "manifest.json").read_bytes()

    def tearDown(self):
        self.tmp.cleanup()

    def test_dry_run_lists_the_15_missing_runs_and_leaves_the_manifest_unchanged(self):
        out = self.run_cli("--tranche", "1/5", "--resume-of", str(self.dir))
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("15 never-attempted key(s), 0 adopted without re-running, 15 to run", out.stdout)
        self.assertIn("DRY RUN: nothing executed", out.stdout)
        self.assertEqual((self.dir / "manifest.json").read_bytes(), self.before)

    def test_without_matching_tranche_refused(self):
        out = self.run_cli("--resume-of", str(self.dir))
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("resume plan refused", out.stderr)

    def test_resume_and_retry_together_refused(self):
        out = self.run_cli("--tranche", "1/5", "--resume-of", str(self.dir), "--retry-of", str(self.dir))
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("separate steps", out.stderr)

    def test_retry_points_to_resume_for_never_attempted_keys(self):
        out = self.run_cli("--tranche", "1/5", "--retry-of", str(self.dir))
        self.assertIn("15 planned key(s) were never attempted; use --resume-of", out.stdout)
        self.assertIn("Nothing to retry", out.stdout)


class AdoptUnrecordedTests(unittest.TestCase):
    """A completed experiment whose parent died before writing its row is adopted, not re-run."""

    def setUp(self):
        _, self.t1 = plan_tranche()
        self.sel = self.t1[30:33]
        self.tmp = tempfile.TemporaryDirectory()
        self.raw = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def orphan(self, name, r, status="completed", campaign_id="orig", seed=None):
        d = self.raw / name
        d.mkdir()
        (d / "incident.json").write_text(json.dumps(
            {"campaign_id": campaign_id, "status": status, "seed": r["run_seed"] if seed is None else seed,
             "condition": r["condition"], "repetition": r["repetition"]}))
        return str(d)

    def adopt(self, unrecorded, passed=True):
        audit = lambda path: {"passed": passed and "bad" not in path.name,  # noqa: E731
                              "failed_checks": [] if passed else ["x"], "experiment_id": path.name}
        return CAMP.adopt_unrecorded(self.sel, unrecorded, {"orig"}, audit)

    def test_completed_passing_orphan_adopted_with_plan_identity(self):
        k = CAMP.run_key(self.sel[0])
        remaining, adopted, notes = self.adopt({k: [self.orphan("scn_ok", self.sel[0])]})
        self.assertEqual(keys(remaining), keys(self.sel[1:]))
        self.assertEqual(len(adopted), 1)
        a = adopted[0]
        self.assertEqual((CAMP.run_key(a), a["run_seed"], a["order"], a["audit"], a["experiment_id"]),
                         (k, self.sel[0]["run_seed"], self.sel[0]["order"], "PASS", "scn_ok"))
        self.assertEqual(a["adopted"]["from_campaign"], "orig")
        self.assertTrue(any("adopted" in n for n in notes))

    def test_unsafe_orphans_are_evidence_only_and_their_key_is_run(self):
        cases = {"incomplete": dict(status="aborted"), "foreign": dict(campaign_id="other"),
                 "reseeded": dict(seed=self.sel[0]["run_seed"] + 1)}
        for label, kw in cases.items():
            with self.subTest(label):
                path = self.orphan(f"scn_{label}", self.sel[0], **kw)
                remaining, adopted, notes = self.adopt({CAMP.run_key(self.sel[0]): [path]})
                self.assertEqual(adopted, [])
                self.assertEqual(keys(remaining), keys(self.sel))
                self.assertTrue(notes and "evidence only" in notes[0])

    def test_failed_audit_not_adopted(self):
        path = self.orphan("scn_bad", self.sel[0])
        remaining, adopted, notes = self.adopt({CAMP.run_key(self.sel[0]): [path]})
        self.assertEqual(adopted, [])
        self.assertIn("independent audit FAIL", notes[0])
        self.assertEqual(keys(remaining), keys(self.sel))

    def test_at_most_one_adoption_per_key(self):
        k = CAMP.run_key(self.sel[0])
        _, adopted, notes = self.adopt({k: [self.orphan("scn_a", self.sel[0]), self.orphan("scn_b", self.sel[0])]})
        self.assertEqual(len(adopted), 1)
        self.assertTrue(any("another experiment already adopted" in n for n in notes))

    def test_adopted_row_counts_as_attempted_pass_for_later_resume_and_retry(self):
        orig = campaign("orig", self.t1[:30], ["PASS"] * 30, "2026-12-02T00")
        _, adopted, _ = self.adopt({CAMP.run_key(self.sel[0]): [self.orphan("scn_ok", self.sel[0])]})
        res = campaign("res1", [], [], "2026-12-02T01", ["orig"], "resume")
        res["runs"] = [{k: v for k, v in a.items() if k != "_audit_result"} for a in adopted]
        sel, problems = CAMP.plan_resume(self.t1, [orig, res], SHA, SEED, T1)
        self.assertEqual(problems, [])
        self.assertNotIn(CAMP.run_key(self.sel[0]), keys(sel))
        self.assertEqual(len(sel), 14)
        self.assertEqual(CAMP.plan_retries(self.t1, [orig, res], config_sha=SHA)[0], [])


if __name__ == "__main__":
    unittest.main()
