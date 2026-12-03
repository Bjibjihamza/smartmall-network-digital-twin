"""P4 GNN v4 (LARGE within topology) and the SMALL grouped-fold-1 audit.

Contract tests need nothing; runner tests need numpy, torch and the recorded exports; output tests
need the generated results. Each skips when its inputs are missing.
"""
import csv
import hashlib
import importlib.util
import json
import unittest
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs" / "p4_gnn_large.json"
OUT = ROOT / "data" / "results" / "p4_gnn_v4_large" / "dataset-large-phase4c-final"
AUDIT = ROOT / "data" / "results" / "p4_gnn_v3_audit" / "small_dataset_v2"
V3 = ROOT / "data" / "results" / "p4_gnn_v3" / "small_dataset_v2"
EXPORTS = [ROOT / "data" / "interim" / "graph_tensors" / d / "G1_G2__recorded" / "manifest.json"
           for d in ("small_dataset_v2", "dataset-large-phase4c-final")]
try:
    import numpy as np
    import torch  # noqa: F401
    import sklearn  # noqa: F401
    HAVE_ML = True
except ImportError:
    HAVE_ML = False


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Contract(unittest.TestCase):
    def test_small_v3_and_v1_code_are_pinned_and_unchanged(self):
        c = json.loads(CONTRACT.read_text(encoding="utf-8"))
        self.assertEqual(c["contract"], "p4-gnn-v4-large")
        s = c["frozen_small_v3"]
        for rel, h in ((s["config"], s["config_sha256"]), (s["runner"], s["runner_sha256"]), (s["models"], s["models_sha256"]),
                       ("docs/graph_ai/P4_GNN_PROTOCOL.md", s["document_sha256"])):
            self.assertEqual(sha256(ROOT / rel), h, rel)
        for rel, h in c["frozen_v1_code"].items():
            if rel != "use":
                self.assertEqual(sha256(ROOT / rel), h, rel)
        if (ROOT / s["run_manifest"]).is_file():
            self.assertEqual(sha256(ROOT / s["run_manifest"]), s["run_manifest_sha256"])
            for name, h in json.loads((ROOT / s["run_manifest"]).read_text(encoding="utf-8"))["files"].items():
                self.assertEqual(sha256(V3 / name), h, name)

    def test_protocol_documents_the_78_candidate_changes(self):
        doc = (ROOT / "docs" / "graph_ai" / "P4_GNN_LARGE_PROTOCOL.md").read_text(encoding="utf-8")
        for s in ("78", "switch 11, host 24, link 43", "selection seeds", "tree", "ping_missed_rate_flagged",
                  "rules_missed_pps_silenced", "L10", "L40", "rerout", "GraphSAGE"):
            self.assertIn(s, doc)


@unittest.skipUnless(HAVE_ML and all(p.is_file() for p in EXPORTS), "numpy/torch/scikit-learn or exports missing")
class Runner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g4 = load("run_p4_gnn_large", "scripts/run_p4_gnn_large.py")

    def test_generic_folds_reproduce_the_v2_small_folds(self):
        L = load("run_p4_location", "scripts/run_p4_location.py")
        v1, _ = L.load_contracts()
        d = L.R.Data("G1+G2", v1)
        for split in self.g4.SPLITS:
            a, b = L.folds(d, split), self.g4.folds(d, split, "small_dataset_v2")
            self.assertEqual(list(a), list(b))
            for f in a:
                for k in ("train", "test"):
                    np.testing.assert_array_equal(a[f][k], b[f][k])
                for x, y in zip(a[f]["inner"], b[f]["inner"]):
                    self.assertEqual(x[0], y[0])
                    np.testing.assert_array_equal(x[1], y[1])
                    np.testing.assert_array_equal(x[2], y[2])

    def test_large_folds_and_pps_ablation(self):
        c = json.loads(CONTRACT.read_text(encoding="utf-8"))
        R, v1 = self.g4.load_v1(c)
        d = R.Data("G1+G2", v1)
        self.assertEqual(len(d.candidates), 78)
        self.assertEqual(np.bincount(d.node_kind).tolist(), [11, 24, 43])
        for split in self.g4.SPLITS:
            fs = self.g4.folds(d, split, self.g4.DS)
            self.assertEqual(len(fs), 5)
            self.assertTrue(all(len(f["inner"]) == 4 for f in fs.values()))
        n = self.g4.ablate_pps(d)
        for k, cols in self.g4.PPS.items():
            idx = [d.names[k].index(x) for x in cols]
            keep = [i for i in range(len(d.names[k])) if i not in idx]
            self.assertFalse(n.MD[k][..., idx].any())
            self.assertTrue(d.MD[k][..., idx].any())                 # the original is untouched
            np.testing.assert_array_equal(n.MD[k][..., keep], d.MD[k][..., keep])
            np.testing.assert_array_equal(n.V[k][..., keep], d.V[k][..., keep])


@unittest.skipUnless((OUT / "run_manifest.json").is_file(), "v4 LARGE results not generated")
class Outputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = json.loads((OUT / "run_manifest.json").read_text(encoding="utf-8"))
        cls.win = read(OUT / "window_metrics.csv")

    def test_manifest_matches_files_and_records_no_leak(self):
        self.assertEqual(self.m["contract_sha256"], sha256(CONTRACT))
        for name, h in self.m["files"].items():
            self.assertEqual(sha256(OUT / name), h, name)
        self.assertEqual(len(self.m["leak_checks"]), 15)
        for lk in self.m["leak_checks"]:
            self.assertEqual((lk["train_test_overlap"], lk["inner_outside_outer_train"]), (0, 0))
            if lk["split"] != "S1_repetition":
                self.assertEqual(lk["test_targets_faulted_in_train"], 0)

    def test_every_method_scores_the_same_windows_with_all_seeds(self):
        by = defaultdict(set)
        for r in self.win:
            by[(r["split"], r["outer_fold"], r["method"])].add(r["sample_index"])
            if r["method"] in ("GCN", "MLP_local"):
                self.assertEqual(r["seeds"], "5")
            if r["method"] == "K0_kind":
                self.assertEqual(float(r["top1"]), 0.0)
        for s, f in {(s, f) for s, f, _m in by}:
            sets = [by[(s, f, m)] for m in ("GCN", "MLP_local", "B3_GB", "K0_kind")]
            self.assertTrue(all(x == sets[0] for x in sets), (s, f))
        sel = Counter((r["split"], r["method"], r["outer_fold"]) for r in read(OUT / "selection.csv") if r["selected"] == "1")
        self.assertEqual(len(sel), 3 * 5 * 2)
        self.assertEqual(set(sel.values()), {1})

    def test_ablation_covers_every_job_method(self):
        rows = read(OUT / "ablation_pps.csv")
        self.assertEqual({r["method"] for r in rows}, {"GCN_nopps", "MLP_local_nopps", "B3_GB_nopps"})
        full = {(r["split"], r["method"], r["outer_fold"], r["breakout"]): r["n"] for r in read(OUT / "fold_metrics.csv")}
        for r in rows:
            self.assertEqual(full[(r["split"], r["method"][:-6], r["outer_fold"], r["breakout"])], r["n"])


@unittest.skipUnless((AUDIT / "audit_manifest.json").is_file(), "SMALL grouped-fold-1 audit not generated")
class Audit(unittest.TestCase):
    def test_audit_files_match_and_v3_is_untouched(self):
        m = json.loads((AUDIT / "audit_manifest.json").read_text(encoding="utf-8"))
        for name, h in m["files"].items():
            self.assertEqual(sha256(AUDIT / name), h, name)
        self.assertEqual(m["inputs"]["v3 run_manifest.json"], sha256(V3 / "run_manifest.json"))

    def test_outer_test_roles_are_absent_from_inner_validation(self):
        rows = read(AUDIT / "inner_vs_outer.csv")
        test = {r["role"] for r in rows if r["set"] == "outer test" and r["target"] != "NONE"}
        val = {r["role"] for r in rows if r["set"].startswith("inner") and r["target"] != "NONE"}
        self.assertEqual(test, {"core switch", "uplink (switch-switch)"})
        self.assertFalse(test & val)
