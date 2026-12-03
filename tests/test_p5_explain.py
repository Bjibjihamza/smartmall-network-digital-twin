"""P5 explainability cases (contract p5-explain-cases-v1).

Helper tests use a tiny synthetic export (numpy only); output tests need the generated results and skip without them.
"""
import csv
import hashlib
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
CONTRACT = ROOT / "configs" / "p5_explain_cases.json"
OUT = ROOT / "data" / "results" / "p5_explain_v1" / "small_dataset_v2__to__dataset-large-phase4c-final"
try:
    import numpy as np
    HAVE_NP = True
except ImportError:
    HAVE_NP = False


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


class Contract(unittest.TestCase):
    def test_frozen_transfer_inputs_are_unchanged(self):
        c = json.loads(CONTRACT.read_text(encoding="utf-8"))
        f = c["frozen_inputs"]
        for rel, h in [(f["transfer_contract"], f["transfer_contract_sha256"]),
                       ("docs/graph_ai/P4_TRANSFER_PROTOCOL.md", f["transfer_protocol_sha256"]),
                       (f["transfer_run_manifest"], f["transfer_run_manifest_sha256"]), *f["code"].items()]:
            self.assertEqual(sha256(ROOT / rel), h, rel)

    def test_case_set_covers_the_requested_cases(self):
        c = json.loads(CONTRACT.read_text(encoding="utf-8"))
        ids = [x["id"] for x in c["cases"]]
        self.assertEqual(ids, ["A_L1_vs_L39", "B_L10_packet_rate", "B_L40_packet_rate", "C_node_failure_SRV-MONITOR", "D_DSW-3_miss"])
        ops = set(c["evidence_operations"])
        for x in c["cases"]:
            self.assertTrue(x["perturbations"])
            for p in x["perturbations"]:
                self.assertIn(p["op"], ops)
                self.assertIn("physical_note", p)
        a = c["cases"][0]["perturbations"]
        self.assertEqual({p["id"] for p in a}, {"residual_to_zero", "swap_twins"})
        for x in c["cases"][1:3]:
            self.assertTrue(all(p["features"] == "pps_features" for p in x["perturbations"]))

    def test_doc_keeps_symptoms_behaviour_and_fault_apart(self):
        doc = (ROOT / "docs" / "graph_ai" / "P5_EXPLAIN_CASES.md").read_text(encoding="utf-8")
        for s in ("Measured", "Model behaviour", "Injected fault", "incident replay", "clear hit", "ambiguous", "miss",
                  "unrealistic", "GraphSAGE"):
            self.assertIn(s, doc)


@unittest.skipUnless(HAVE_NP, "numpy missing")
class Helpers(unittest.TestCase):
    """Two devices (0, 1) and two links (2, 3); each link has one interface end on each device."""

    def setUp(self):
        from smartmall import explain as E
        self.E = E

        class Data:
            pass

        d = Data()
        d.n_dev, d.n_links, d.S = 2, 2, 2
        d.candidates = ["A", "B", "L1", "L2"]
        d.node_kind = np.array([0, 0, 2, 2])
        d.iface_dev, d.iface_link = [0, 1, 0, 1], [2, 2, 3, 3]
        d.names = {"dev": ["probe"], "end": ["rx_pps", "rx_mbps"], "link": ["end_pps_min", "end_mbps_min"]}
        rng = np.random.default_rng(0)
        d.X = {"dev": rng.random((2, 2, 1)), "end": rng.random((2, 4, 2)) + 1, "link": rng.random((2, 2, 2)) + 1}
        d.D = {k: v - 0.5 for k, v in d.X.items()}
        d.MD = {k: np.ones(v.shape, bool) for k, v in d.X.items()}
        d.MD["dev"][:, 1] = False
        self.d = d
        self.order = [0, 1, 0, 1]
        self.w = E.Window(d, 1, lambda s: None)

    def test_window_is_one_sample_copy(self):
        self.assertEqual(self.w.S, 1)
        np.testing.assert_array_equal(self.w.D["end"][0], self.d.D["end"][1])
        self.w.D["end"][0, 0, 0] = 99
        self.assertNotEqual(self.d.D["end"][1, 0, 0], 99)

    def test_operations(self):
        E, w = self.E, self.w
        el = E.elements(w, {"links": ["L1"]}, {"end": ["rx_pps"], "link": ["end_pps_min"]}, self.order)
        self.assertEqual([(b, r) for b, r, _ in el], [("link", 0), ("end", 0), ("end", 1)])
        z = E.apply(w, "zero_value", el)
        self.assertEqual(z.X["end"][0, 0, 0], 0.0)
        self.assertAlmostEqual(z.D["end"][0, 0, 0], w.D["end"][0, 0, 0] - w.X["end"][0, 0, 0])
        self.assertEqual(z.D["end"][0, 0, 1], w.D["end"][0, 0, 1])          # rx_mbps untouched
        n = E.apply(w, "no_change", el)
        self.assertEqual(n.D["link"][0, 0, 0], 0.0)
        self.assertTrue(n.MD["link"][0, 0, 0])
        u = E.apply(w, "unobserved", el)
        self.assertFalse(u.MD["end"][0, 1, 0])
        self.assertEqual(u.V["end"][0, 1, 0], 0.0)
        s = E.apply(w, "swap_links", swap=["L1", "L2"], end_order=self.order)
        np.testing.assert_array_equal(s.D["link"][0, 0], w.D["link"][0, 1])
        np.testing.assert_array_equal(s.D["end"][0, 2], w.D["end"][0, 0])
        self.assertEqual(sorted(E.changed(w, s)), [("end", 0), ("end", 1), ("end", 2), ("end", 3), ("link", 0), ("link", 1)])
        self.assertEqual(E.changed(w, w.copy()), [])

    def test_support_flags_unseen_mask_patterns(self):
        E, w = self.E, self.w
        sup = E.Support([self.d])
        u = E.apply(w, "unobserved", E.elements(w, {"links": ["L1"]}, {"end": ["rx_pps"]}, self.order))
        self.assertEqual(sup.check(u, "end", 0), (False, True))
        self.assertEqual(sup.check(w, "end", 0), (True, True))
        big = w.copy()
        big.D["end"][0, 0, 1] = 1e6
        self.assertEqual(sup.check(big, "end", 0), (True, False))


@unittest.skipUnless((OUT / "run_manifest.json").is_file(), "P5 results not generated")
class Outputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = json.loads((OUT / "run_manifest.json").read_text(encoding="utf-8"))
        cls.c = json.loads(CONTRACT.read_text(encoding="utf-8"))

    def test_manifest_matches_files(self):
        self.assertEqual(self.m["contract_sha256"], sha256(CONTRACT))
        for name, h in self.m["files"].items():
            self.assertEqual(sha256(OUT / name), h, name)
        self.assertTrue(self.m["labels_read_after_scoring"])

    def test_recreated_models_reproduce_the_saved_scores(self):
        ver = read(OUT / "verification.csv")
        self.assertEqual(len(ver), 11)
        for r in ver:
            self.assertEqual(r["windows"], "540")
            self.assertEqual(r["rank_mismatches"], "0")
            self.assertLessEqual(float(r["max_abs_score_diff"]), self.c["models"]["verification"]["max_abs_score_diff"])

    def test_every_case_has_baseline_and_perturbations_for_each_method(self):
        rows = read(OUT / "scores.csv")
        for case in self.c["cases"]:
            for m in ("GCN", "MLP_local", "B3_GB"):
                got = {r["perturbation"] for r in rows if r["case"] == case["id"] and r["method"] == m}
                self.assertEqual(got, {"none"} | {p["id"] for p in case["perturbations"]})
        fault = {r["case"]: r["fault_target"] for r in read(OUT / "injected_fault.csv")}
        self.assertEqual(fault, {"A_L1_vs_L39": "L1", "B_L10_packet_rate": "L10", "B_L40_packet_rate": "L40",
                                 "C_node_failure_SRV-MONITOR": "SRV-MONITOR", "D_DSW-3_miss": "DSW-3"})

    def test_key_findings(self):
        r = {(x["case"], x["perturbation"], x["method"]): x for x in read(OUT / "scores.csv")}
        a = "A_L1_vs_L39"
        self.assertEqual(r[(a, "none", "B3_GB")]["L1_rank_mean_prob"], "1")
        self.assertEqual(r[(a, "swap_twins", "B3_GB")]["L39_rank_mean_prob"], "1")     # B3 follows the residual
        self.assertEqual(r[(a, "swap_twins", "MLP_local")]["L39_rank_mean_prob"], "1")
        for p in ("none", "residual_to_zero", "swap_twins"):                            # GCN does not
            self.assertEqual(r[(a, p, "GCN")]["L39_rank_per_seed"], "1|1|1|1|1")
        d = "D_DSW-3_miss"
        for m in ("GCN", "MLP_local", "B3_GB"):
            for p in ("none", "incident_links_no_change", "keep_L3_only"):
                self.assertGreater(int(r[(d, p, m)]["DSW-3_rank_mean_prob"]), 3)
        flags = {(x["case"], x["perturbation"]): x["flagged_unrealistic"] for x in read(OUT / "realism.csv")}
        self.assertEqual(flags[("B_L10_packet_rate", "all_pps_unobserved")], "1")
        self.assertEqual(flags[("A_L1_vs_L39", "swap_twins")], "0")


if __name__ == "__main__":
    unittest.main()
