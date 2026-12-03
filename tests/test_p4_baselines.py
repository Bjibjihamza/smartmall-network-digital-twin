"""P4 baseline benchmark: scoring rules, tomography, and the runner's input/fold guarantees.

Scoring and tomography tests use the standard library only. Runner tests need numpy and
scikit-learn plus the recorded exports (data/interim, git-ignored); they skip when those are missing.
"""
import csv
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall import benchmark as BM  # noqa: E402
from smartmall import tomography as TOMO  # noqa: E402

SMALL = ROOT / "data" / "processed" / "small_dataset_v2"
CONTRACT = ROOT / "configs" / "p4_baselines_small_S1.json"
try:
    import numpy as np
    import sklearn  # noqa: F401
    HAVE_ML = True
except ImportError:
    HAVE_ML = False


class ScoringRules(unittest.TestCase):
    def test_pessimistic_rank_counts_ties_against_the_target(self):
        self.assertEqual(BM.pessimistic_rank([0.9, 0.1, 0.5], 0), 1)
        self.assertEqual(BM.pessimistic_rank([0.5, 0.5, 0.1], 0), 2)
        self.assertEqual(BM.pessimistic_rank([0.5, 0.5, 0.1], 1), 2)
        self.assertEqual(BM.pessimistic_rank([0.0] * 13, 4), 13)

    def test_rounding_merges_float_noise_into_a_tie(self):
        self.assertEqual(BM.pessimistic_rank([0.3, 0.1 + 0.2], 0), 2)

    def test_top_set_and_ambiguity_hit(self):
        self.assertEqual(BM.top_set([1, 3, 3, 0]), [1, 2])
        self.assertTrue(BM.ambiguity_hit([1, 3, 3, 0], {1, 2, 3}))
        self.assertFalse(BM.ambiguity_hit([1, 3, 3, 0], {1}))

    def test_localization_summary(self):
        s = BM.localization_summary([1, 2, 4, 1])
        self.assertEqual((s["n"], s["top1"], s["top3"]), (4, 0.5, 0.75))
        self.assertAlmostEqual(s["mrr"], (1 + 0.5 + 0.25 + 1) / 4)
        self.assertIsNone(BM.localization_summary([])["mrr"])

    def test_youden_prefers_the_highest_threshold_on_ties(self):
        t, j = BM.youden_threshold([0.9, 0.8, 0.6, 0.2], [1, 1, 0, 0])
        self.assertEqual((t, j), (0.8, 1.0))
        # J = 0.5 at both 0.9 and 0.3: the higher threshold wins
        t, j = BM.youden_threshold([0.9, 0.5, 0.3, 0.1], [1, 0, 1, 0])
        self.assertEqual((t, j), (0.9, 0.5))
        with self.assertRaises(ValueError):
            BM.youden_threshold([0.1], [1])

    def test_never_alarming_when_no_threshold_helps(self):
        t, j = BM.youden_threshold([0.1, 0.9], [1, 0])
        self.assertEqual((t, j), (float("inf"), 0.0))
        self.assertEqual(BM.alarms([0.1, 0.9], t), [0, 0])

    def test_detection_summary_separates_none_and_recovered(self):
        d = BM.detection_summary([1, 0, 1, 0, 1], [1, 1, 0, 0, 0], ["active", "active", "NONE", "NONE", "recovered"])
        self.assertEqual(d["recall_active"], 0.5)
        self.assertEqual(d["false_alert_rate_NONE"], 0.5)
        self.assertEqual(d["false_alert_rate_recovered"], 1.0)
        self.assertAlmostEqual(d["precision"], 1 / 3)
        with self.assertRaises(ValueError):
            BM.detection_summary([0], [0], ["active"])

    def test_mean_std_uses_sample_std(self):
        m, s = BM.mean_std([1.0, 3.0, None])
        self.assertEqual(m, 2.0)
        self.assertAlmostEqual(s, 2 ** 0.5)


def _schema():
    return json.loads((SMALL / "graph_schema.json").read_text(encoding="utf-8"))


@unittest.skipUnless((SMALL / "graph_schema.json").is_file(), "SMALL dataset missing")
class Tomography(unittest.TestCase):
    def test_tree_paths_hold_hosts_switches_and_links(self):
        paths, cand = TOMO.tree_paths(_schema())
        got = {cand[i] for i in paths[("PC-ADM", "SRV-LOCAL")]}
        self.assertEqual(got, {"PC-ADM", "SW-ADM", "SRV-LOCAL", "L3", "L4"})
        got = {cand[i] for i in paths[("PC-ADM", "POS")]}
        self.assertEqual(got, {"PC-ADM", "SW-ADM", "DSW-1", "SW-COM", "POS", "L3", "L1", "L2", "L6"})
        self.assertEqual(paths[("PC-ADM", "POS")], paths[("POS", "PC-ADM")])

    def test_non_tree_is_refused(self):
        s = _schema()
        s["edges"].append(dict(s["edges"][0], link_id="LX"))
        with self.assertRaises(ValueError):
            TOMO.tree_paths(s)

    def test_host_failure_is_tied_with_its_access_link(self):
        paths, cand = TOMO.tree_paths(_schema())
        status = {p: ("bad" if "PC-ADM" in p else "good") for p in paths if p[0] < p[1]}
        det, s = TOMO.scores(status, paths, len(cand))
        self.assertEqual(det, 1)
        self.assertEqual({cand[i] for i in BM.top_set(s)}, {"PC-ADM", "L3"})

    def test_no_bad_pair_means_no_alarm(self):
        paths, cand = TOMO.tree_paths(_schema())
        det, _ = TOMO.scores({p: "good" for p in paths if p[0] < p[1]}, paths, len(cand))
        self.assertEqual(det, 0)

    def test_pair_status_normalizes_route_unreachable_and_uses_the_reference(self):
        fields = ["experiment_id", "window_id", "source_node_id", "target_node_id", "packets_sent", "packets_received",
                  "loss_pct", "rtt_avg_ms", "rtt_mdev_ms", "reachable", "route_unreachable", "probe_status"]

        def row(w, a, b, reach, rtt="1.0", loss="0", status="icmp_stats"):
            return {"experiment_id": "e1", "window_id": w, "source_node_id": a, "target_node_id": b,
                    "packets_sent": "3" if status == "icmp_stats" else "0", "packets_received": "3" if reach else "0",
                    "loss_pct": loss if status == "icmp_stats" else "", "rtt_avg_ms": rtt if reach else "",
                    "rtt_mdev_ms": "", "reachable": reach and "1" or "0",
                    "route_unreachable": "1" if status == "route_unreachable" else "0", "probe_status": status}
        rows = [row(w, "A", "B", 1) for w in ("w1", "w2", "w3")]                   # reference (3 windows)
        rows += [row("w4", "A", "B", 0, status="route_unreachable"),
                 row("w5", "A", "B", 1, rtt="3.5"),                              # +2.5 ms
                 row("w6", "A", "B", 1, rtt="2.5"),                              # +1.5 ms: good
                 row("w7", "A", "B", 1, loss="33.3")]
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            with (d / "pair_window.csv").open("w", newline="", encoding="utf-8") as h:
                w = csv.DictWriter(h, fieldnames=fields)
                w.writeheader()
                w.writerows(rows)
            with (d / "experiments.csv").open("w", newline="", encoding="utf-8") as h:
                h.write("experiment_id,protocol_version\ne1,small_scenario_v2\n")
            st = TOMO.pair_status(d)
        self.assertEqual(sorted(st), [("e1", w) for w in ("w4", "w5", "w6", "w7")])
        self.assertEqual([st[("e1", w)][("A", "B")] for w in ("w4", "w5", "w6", "w7")], ["bad", "bad", "good", "bad"])


def _runner():
    spec = importlib.util.spec_from_file_location("run_p4_baselines", ROOT / "scripts" / "run_p4_baselines.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Contract(unittest.TestCase):
    def test_contract_names_every_method_and_both_profiles(self):
        c = json.loads(CONTRACT.read_text(encoding="utf-8"))
        self.assertEqual(c["contract"], BM.CONTRACT)
        self.assertEqual(c["profiles"]["G1+G2"]["role"], "primary")
        self.assertEqual(set(c["methods"]), {"B0_rules", "B1_tabular", "B2_zscore", "B2_tomography", "B3_local"})
        self.assertEqual(c["outer_split"]["name"], "S1_repetition")


@unittest.skipUnless(HAVE_ML, "numpy / scikit-learn not installed")
class Runner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c = json.loads(CONTRACT.read_text(encoding="utf-8"))
        if not all((ROOT / c["profiles"][p]["export"] / "manifest.json").is_file() for p in c["profiles"]):
            raise unittest.SkipTest("recorded exports not generated")
        cls.R, cls.contract = _runner(), c
        cls.data = {p: cls.R.Data(p, c) for p in ("G1+G2", "G1")}

    def test_features_do_not_depend_on_labels(self):
        d = self.data["G1+G2"]
        before = [self.R.b1_aggregate(d), self.R.b1_flat(d), self.R.b3_candidate(d), self.R.b0_scores(d)[1]]
        saved = d.active.copy(), d.target.copy()
        try:
            d.active[:] = 1 - d.active
            d.target[:] = 0
            after = [self.R.b1_aggregate(d), self.R.b1_flat(d), self.R.b3_candidate(d), self.R.b0_scores(d)[1]]
        finally:
            d.active[:], d.target[:] = saved
        for a, b in zip(before, after):
            self.assertTrue(np.array_equal(a, b))

    def test_b0_reproduces_the_eval_meta_rules(self):
        for d in self.data.values():
            det, cand = self.R.b0_scores(d)
            self.assertTrue(np.array_equal(det.astype(int), d.rule_covered))
            self.assertEqual(cand.shape, (d.S, 13))

    def test_g1_profile_has_no_traffic_input(self):
        d = self.data["G1"]
        self.assertEqual(d.names["end"], [])
        self.assertEqual(d.names["link"], [])
        _g1, g2 = self.R.rule_hits(d)
        self.assertEqual(g2.sum(), 0)

    def test_folds_keep_test_experiments_out_of_fit_and_selection(self):
        d = self.data["G1+G2"]
        fs = self.R.folds(d)
        self.assertEqual(sorted(fs), ["1", "2", "3"])
        seen = []
        for f in fs.values():
            train, test = set(d.exp[f["train"]]), set(d.exp[f["test"]])
            self.assertFalse(train & test)
            seen += sorted(test)
            for _k, tr, va, _a, _b in f["inner"]:
                self.assertLessEqual(set(d.exp[tr]) | set(d.exp[va]), train)
                self.assertFalse(set(d.exp[tr]) & set(d.exp[va]))
        self.assertEqual(sorted(seen), sorted(set(d.exp)))

    def test_every_method_scores_the_same_13_candidates(self):
        d = self.data["G1"]
        f = self.R.folds(d)["1"]
        _k, tr, va, _a, _b = f["inner"][0]
        methods = self.R.build_methods(d, self.contract) + [self.R.tomography_method(d)]
        for m in methods:
            if m.name in ("B1_RF", "B1_GB", "B3_GB"):
                continue                                   # same interface; skipped for test speed
            cand = m.loc(tr, va, (getattr(m, "loc_grid", [{}]))[0])
            det = m.det(tr, va, (getattr(m, "det_grid", [{}]))[0])
            self.assertEqual(cand.shape, (len(va), 13), m.name)
            self.assertEqual(det.shape, (len(va),), m.name)

    def test_b3_rows_carry_no_candidate_identity(self):
        # with every value 0 and available, candidates of the same kind must get identical rows
        import copy
        d = copy.copy(self.data["G1+G2"])
        d.V = {k: np.zeros_like(v) for k, v in d.V.items()}
        d.MD = {k: np.ones_like(m) for k, m in d.MD.items()}
        F = self.R.b3_candidate(d)[0]
        for kind in (0, 1, 2):
            rows = F[d.node_kind == kind]
            self.assertTrue(all(np.array_equal(rows[0], r) for r in rows[1:]), kind)


if __name__ == "__main__":
    unittest.main()
