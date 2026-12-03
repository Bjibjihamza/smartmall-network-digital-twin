"""P4 SMALL -> LARGE transfer (contract p4-transfer-v5-small-to-large), the frozen v4 note and the L1/L39 audit.

Contract tests need nothing; helper tests need numpy, torch and the recorded exports; output tests need the
generated results. Each skips when its inputs are missing.
"""
import csv
import hashlib
import json
import sys
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
CONTRACT = ROOT / "configs" / "p4_transfer_small_large.json"
OUT = ROOT / "data" / "results" / "p4_transfer_v5" / "small_dataset_v2__to__dataset-large-phase4c-final"
AUDIT = ROOT / "data" / "results" / "p4_gnn_v4_audit" / "dataset-large-phase4c-final"
V4 = ROOT / "data" / "results" / "p4_gnn_v4_large" / "dataset-large-phase4c-final"
EXPORTS = [ROOT / "data" / "interim" / "graph_tensors" / d / "G1_G2__recorded" / "manifest.json"
           for d in ("small_dataset_v2", "dataset-large-phase4c-final")]
try:
    import numpy as np
    import torch  # noqa: F401
    HAVE_ML = True
except ImportError:
    HAVE_ML = False


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


class Contract(unittest.TestCase):
    def test_frozen_inputs_are_pinned_and_unchanged(self):
        c = json.loads(CONTRACT.read_text(encoding="utf-8"))
        self.assertEqual(c["contract"], "p4-transfer-v5-small-to-large")
        f = c["frozen_inputs"]
        pins = [(f["small_v3"]["config"], f["small_v3"]["config_sha256"]), (f["small_v3"]["models"], f["small_v3"]["models_sha256"]),
                (f["small_v3"]["run_manifest"], f["small_v3"]["run_manifest_sha256"]),
                (f["large_v4"]["config"], f["large_v4"]["config_sha256"]),
                ("docs/graph_ai/P4_GNN_LARGE_PROTOCOL.md", f["large_v4"]["document_sha256"]),
                (f["large_v4"]["runner"], f["large_v4"]["runner_sha256"]), *f["v1_code"].items()]
        for rel, h in pins:
            self.assertEqual(sha256(ROOT / rel), h, rel)
        man = ROOT / f["large_v4"]["run_manifest"]
        if man.is_file():
            self.assertEqual(sha256(man), f["large_v4"]["run_manifest_sha256"])
            for name, h in json.loads(man.read_text(encoding="utf-8"))["files"].items():
                self.assertEqual(sha256(man.parent / name), h, name)

    def test_v4_note_pins_the_same_manifest_and_corrects_the_reading(self):
        c = json.loads(CONTRACT.read_text(encoding="utf-8"))
        note = (ROOT / "docs" / "graph_ai" / "P4_GNN_LARGE_RESULTS.md").read_text(encoding="utf-8")
        for key in ("config_sha256", "runner_sha256", "run_manifest_sha256", "document_sha256"):
            self.assertIn(c["frozen_inputs"]["large_v4"][key], note)
        for s in ("S3_grouped_G1G2", "all 5 folds", "twin", "L3", "L40"):
            self.assertIn(s, note)

    def test_protocol_states_the_isolation_rules(self):
        doc = (ROOT / "docs" / "graph_ai" / "P4_TRANSFER_PROTOCOL.md").read_text(encoding="utf-8")
        for s in ("only on SMALL", "label", "warm-up", "permutation", "78", "S3_grouped_G1G2", "DSW-3", "ping_missed_rate_flagged",
                  "within-LARGE", "GraphSAGE"):
            self.assertIn(s, doc)


@unittest.skipUnless(HAVE_ML and all(p.is_file() for p in EXPORTS), "numpy/torch or exports missing")
class Helpers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location("run_p4_transfer", ROOT / "scripts" / "run_p4_transfer.py")
        cls.tr = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.tr)
        cls.c = json.loads(CONTRACT.read_text(encoding="utf-8"))
        data, _ = cls.tr.load_data(cls.c)
        (cls.RS, cls.S), (cls.RL, cls.L) = data["source"], data["target"]

    def test_external_standardization_reproduces_gnn_node_tensor(self):
        from smartmall import gnn as G
        from smartmall import transfer as T
        S, idx = self.S, np.arange(0, self.S.S, 2)
        a = G.node_tensor(S.D, S.MD, S.node_kind, S.iface_dev, S.iface_link, idx)
        b = T.node_tensor_from_stats(S.D, S.MD, S.node_kind, S.iface_dev, S.iface_link, T.fit_stats(S.D, S.MD, idx))
        np.testing.assert_array_equal(a, b)

    def test_transfer_fit_reproduces_gnn_fit_predict_with_the_same_operator(self):
        from smartmall import gnn as G
        from smartmall import transfer as T
        S = self.S
        X = G.node_tensor(S.D, S.MD, S.node_kind, S.iface_dev, S.iface_link, np.arange(S.S))
        act = np.nonzero(S.active == 1)[0][:60]
        P = G.incidence_adjacency(np.load(Path(S.dir) / "graph" / "edge_index.npy"), len(S.candidates))
        budget = {"hidden": 8, "dropout": 0.1, "learning_rate": 0.01, "epochs": 5}
        params = {"layers": 2, "weight_decay": 1e-4}
        a, la = G.fit_predict(X[act], S.target[act], X[:20], P, params, budget, 3)
        (b,), lb = T.fit_predict_transfer(X[act], S.target[act], P, [(X[:20], P)], params, budget, 3)
        np.testing.assert_array_equal(a, b)
        self.assertEqual(la, lb)

    def test_large_feature_builders_cannot_read_labels(self):
        from smartmall import transfer as T
        L = T.LabelFree(self.L)
        for f in ("active", "target", "group", "ee"):
            with self.assertRaises(AttributeError):
                getattr(L, f)
        F = self.RL.b3_candidate(L)                     # the B3 builder runs without labels
        self.assertEqual(F.shape[:2], (self.L.S, 78))

    def test_exports_are_compatible_and_permutation_keeps_kinds(self):
        from smartmall import transfer as T
        rec = self.tr.compatibility(self.S, self.L)
        self.assertTrue(rec["units_equal"])
        p = T.permutation(self.L.n_dev, self.L.n_links, 0)
        np.testing.assert_array_equal(np.sort(p[:35]), np.arange(35))
        np.testing.assert_array_equal(np.sort(p[35:]), np.arange(35, 78))


@unittest.skipUnless((AUDIT / "audit_manifest.json").is_file(), "L1/L39 audit not generated")
class L1L39Audit(unittest.TestCase):
    def test_files_match_and_v4_is_untouched(self):
        m = json.loads((AUDIT / "audit_manifest.json").read_text(encoding="utf-8"))
        for name, h in m["files"].items():
            self.assertEqual(sha256(AUDIT / name), h, name)
        self.assertEqual(m["inputs"]["v4 run_manifest.json"], sha256(V4 / "run_manifest.json"))

    def test_l1_and_l39_carry_the_flow_in_series(self):
        rows = {(r["family"], r["target"], r["phase"], r["link"], r["direction"]): float(r["d_tx_mbps_vs_warmup"])
                for r in read(AUDIT / "link_rates.csv")}
        for tgt in ("L1", "L39"):
            self.assertLess(rows[("LINK_FAILURE", tgt, "failed", "L1", "DSW-1->DSW-2")], -4)
            self.assertLess(rows[("LINK_FAILURE", tgt, "failed", "L39", "DSW-2->SW-SERVICES")], -4)
            self.assertGreater(rows[("LINK_FAILURE", tgt, "failed", "L3", "DSW-1->DSW-3")], 4)
            self.assertGreater(rows[("LINK_FAILURE", tgt, "failed", "L40", "DSW-3->SW-SERVICES")], 4)


@unittest.skipUnless((OUT / "run_manifest.json").is_file(), "transfer results not generated")
class Outputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = json.loads((OUT / "run_manifest.json").read_text(encoding="utf-8"))
        cls.win = read(OUT / "window_metrics.csv")

    def test_manifest_matches_files_and_records_isolation(self):
        self.assertEqual(self.m["contract_sha256"], sha256(CONTRACT))
        for name, h in self.m["files"].items():
            self.assertEqual(sha256(OUT / name), h, name)
        self.assertFalse(self.m["fitting_data"]["large_labels_used_in_fitting"])
        self.assertEqual(self.m["evaluation"], {"large_active_windows": 540, "large_experiments": 180})
        self.assertLess(max(self.m["compatibility"]["permutation_equivariance_max_abs_diff"].values()), 1e-8)

    def test_every_method_scores_the_same_windows_and_candidates(self):
        by = defaultdict(set)
        for r in self.win:
            by[r["method"]].add(r["sample_index"])
            self.assertEqual(r["seeds"], "5" if r["method"] in ("GCN", "MLP_local") else "1")
            if r["method"] == "K0_kind":
                self.assertEqual(float(r["top1"]), 0.0)
        self.assertEqual(set(by), {"GCN", "MLP_local", "B3_GB", "K0_kind"})
        self.assertTrue(all(v == by["GCN"] and len(v) == 540 for v in by.values()))
        with (OUT / "per_sample_scores.csv").open(newline="", encoding="utf-8") as h:
            head = next(csv.reader(h))
        self.assertEqual(sum(x.startswith("s_") for x in head), 78)

    def test_selection_and_reference(self):
        sel = read(OUT / "selection.csv")
        for m in ("GCN", "MLP_local"):
            rows = [r for r in sel if r["method"] == m]
            self.assertEqual(len(rows), 6)
            self.assertEqual(sum(r["selected"] == "1" for r in rows), 1)
        ref = [r for r in read(OUT / "reference_within_large.csv") if r["breakout"] == "all_active"]
        self.assertEqual({(r["split"], r["n"]) for r in ref if r["method"] == "GCN"},
                         {(s, "540") for s in ("S1_repetition", "S3_location", "S3_grouped_G1G2")})


if __name__ == "__main__":
    unittest.main()
