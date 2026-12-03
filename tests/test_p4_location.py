"""P4 baselines v2 (location splits): pinned v1 contract, F0_freq, closed-set scorability, folds, outputs.

Runner tests need numpy, scikit-learn and the recorded exports (data/interim, git-ignored); output
tests need the generated results; each skips when its inputs are missing.
"""
import csv
import hashlib
import importlib.util
import json
import sys
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "configs" / "p4_baselines_small_location.json"
V1_OUT = ROOT / "data" / "results" / "p4_baselines" / "small_dataset_v2" / "S1_repetition"
V2_OUT = ROOT / "data" / "results" / "p4_baselines_v2" / "small_dataset_v2"
EXPORT = ROOT / "data" / "interim" / "graph_tensors" / "small_dataset_v2" / "G1_G2__recorded"
try:
    import numpy as np
    import sklearn  # noqa: F401
    HAVE_ML = True
except ImportError:
    HAVE_ML = False


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


class Contract(unittest.TestCase):
    def test_v1_contract_code_and_run_are_pinned_and_unchanged(self):
        c = json.loads(CONTRACT.read_text(encoding="utf-8"))
        self.assertEqual(c["contract"], "p4-baselines-v2")
        self.assertEqual(sha256(ROOT / c["extends"]["config"]), c["extends"]["config_sha256"])
        for rel, h in c["extends"]["frozen_code_sha256"].items():
            self.assertEqual(sha256(ROOT / rel), h, rel)
        m = V1_OUT / "run_manifest.json"
        if not m.is_file():
            self.skipTest("v1 run not present")
        self.assertEqual(sha256(m), c["completed_v1_run"]["run_manifest_sha256"])
        for name, h in json.loads(m.read_text(encoding="utf-8"))["files"].items():
            self.assertEqual(sha256(V1_OUT / name), h, name)

    def test_protocol_document_exists_and_names_the_splits(self):
        doc = (ROOT / "docs" / "graph_ai" / "P4_LOCATION_SPLITS_PROTOCOL.md").read_text(encoding="utf-8")
        for s in ("S1_repetition", "S3_location", "S3_grouped_G1G2", "F0_freq", "closed-set"):
            self.assertIn(s, doc)


@unittest.skipUnless(HAVE_ML and (EXPORT / "manifest.json").is_file(), "numpy/scikit-learn or exports missing")
class Runner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("run_p4_location", ROOT / "scripts" / "run_p4_location.py")
        cls.L = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.L)
        cls.v1, _ = cls.L.load_contracts()
        cls.data = cls.L.R.Data("G1+G2", cls.v1)
        cls.exps = {e["experiment_id"]: e for e in read(ROOT / "data/processed/small_dataset_v2/experiments.csv")}

    def test_freq_counts_only_training_active_samples(self):
        d = self.data
        fs = self.L.folds(d, "S1_repetition")
        tr = fs["1"]["train"]
        f = self.L.Freq(d)
        counts = f.counts(tr)
        act = tr[d.active[tr] == 1]
        self.assertEqual(counts.sum(), len(act))
        te = fs["1"]["test"]
        scores = f.loc(tr, te, {})
        self.assertEqual(scores.shape, (len(te), len(d.candidates)))
        self.assertTrue((scores == counts).all())
        self.assertIsNone(f.det(tr, te, {}))

    def test_location_folds_hold_targets_out_and_inner_folds_partition(self):
        for split in ("S3_location", "S3_grouped_G1G2"):
            fs = self.L.folds(self.data, split)
            self.assertEqual(len(fs), 3)
            for f in fs.values():
                tr_t = {self.exps[e]["fault_target"] for e in self.data.exp[f["train"]]} - {""}
                te_t = {self.exps[e]["fault_target"] for e in self.data.exp[f["test"]]} - {""}
                self.assertFalse(tr_t & te_t, split)
                val = np.concatenate([va for _k, _tr, va, _a, _b in f["inner"]])
                self.assertEqual(sorted(val.tolist()), sorted(f["train"].tolist()))

    def test_closed_set_methods_cannot_score_s3_test_targets(self):
        d = self.data
        for split in ("S3_location", "S3_grouped_G1G2"):
            for f in self.L.folds(d, split).values():
                te_act = f["test"][d.active[f["test"]] == 1]
                for name in ("B1_RF", "F0_freq"):
                    m = type("M", (), {"name": name})()
                    can = self.L.scorable(m, d, f["train"])
                    self.assertFalse(set(d.target[te_act].tolist()) & can, (split, name))
                m = type("M", (), {"name": "B3_GB"})()
                self.assertEqual(len(self.L.scorable(m, d, f["train"])), len(d.candidates))

    def test_freq_ranks_unseen_targets_last(self):
        d = self.data
        f = next(iter(self.L.folds(d, "S3_location").values()))
        te_act = f["test"][d.active[f["test"]] == 1]
        scores = self.L.Freq(d).loc(f["train"], te_act, {})
        ranks = self.L.R.ranks_of(scores, d.target[te_act])
        self.assertEqual(set(ranks), {len(d.candidates)})


@unittest.skipUnless(all((V2_OUT / s / "run_manifest.json").is_file()
                         for s in ("S1_repetition", "S3_location", "S3_grouped_G1G2")), "v2 results not generated")
class Outputs(unittest.TestCase):
    def test_manifests_match_files_and_record_no_leak(self):
        for s in ("S1_repetition", "S3_location", "S3_grouped_G1G2"):
            m = json.loads((V2_OUT / s / "run_manifest.json").read_text(encoding="utf-8"))
            for name, h in m["files"].items():
                self.assertEqual(sha256(V2_OUT / s / name), h, (s, name))
            for lk in m["leak_checks"]:
                self.assertEqual((lk["train_test_overlap"], lk["inner_outside_outer_train"]), (0, 0))
                if s != "S1_repetition":
                    self.assertEqual(lk["test_targets_faulted_in_train"], 0)
            self.assertEqual(m["contract_sha256"], sha256(CONTRACT))

    def test_s1_rerun_reproduces_v1(self):
        m = json.loads((V2_OUT / "S1_repetition" / "run_manifest.json").read_text(encoding="utf-8"))
        self.assertTrue(m["v1_reproduction"]["identical"])
        ref = {(r["profile"], r["method"], r["outer_fold"], r["sample_index"]): r for r in read(V1_OUT / "per_sample_scores.csv")}
        got = read(V2_OUT / "S1_repetition" / "per_sample_scores.csv")
        n = 0
        for r in got:
            k = (r["profile"], r["method"], r["outer_fold"], r["sample_index"])
            if k in ref:
                n += 1
                self.assertEqual({c: r[c] for c in ref[k]}, ref[k])
        self.assertEqual(n, len(ref))

    def test_every_method_scores_every_candidate_and_closed_set_is_flagged(self):
        for s in ("S1_repetition", "S3_location", "S3_grouped_G1G2"):
            rows = read(V2_OUT / s / "fold_metrics.csv")
            for r in rows:
                if s != "S1_repetition" and r["closed_set"] == "1":
                    self.assertEqual(int(r["n_unscorable_target"]), int(r["n_active"]), (s, r["method"]))
                    self.assertEqual(float(r["top1"]), 0.0)
                    self.assertAlmostEqual(float(r["mrr"]), 1 / 13, places=5)
                if r["closed_set"] == "0":
                    self.assertEqual(r["n_unscorable_target"], "0", (s, r["method"]))
            text = (V2_OUT / s / "RESULTS.md").read_text(encoding="utf-8")
            self.assertEqual("Closed-set limitation" in text, s != "S1_repetition")

    def test_breakouts_partition_active_windows(self):
        for s in ("S1_repetition", "S3_location", "S3_grouped_G1G2"):
            by = defaultdict(dict)
            for r in read(V2_OUT / s / "breakouts.csv"):
                by[(r["profile"], r["method"], r["outer_fold"])][r["breakout"]] = int(r["n"])
            for k, b in by.items():
                self.assertEqual(b["ambiguous"] + b["unambiguous"], b["all_active"], (s, k))
