"""P4 GNN v3: pinned baselines, shared node input, GCN vs local-MLP locality, kind prior, outputs.

Model tests need numpy and torch; runner tests need the recorded export (data/interim, git-ignored);
output tests need the generated results. Each skips when its inputs are missing.
"""
import csv
import hashlib
import json
import sys
import unittest
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
CONTRACT = ROOT / "configs" / "p4_gnn_small.json"
OUT = ROOT / "data" / "results" / "p4_gnn_v3" / "small_dataset_v2"
EXPORT = ROOT / "data" / "interim" / "graph_tensors" / "small_dataset_v2" / "G1_G2__recorded"
try:
    import numpy as np
    import torch  # noqa: F401
    HAVE_TORCH = True
except ImportError:
    HAVE_TORCH = False


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


class Contract(unittest.TestCase):
    def setUp(self):
        self.c = json.loads(CONTRACT.read_text(encoding="utf-8"))

    def test_frozen_baselines_are_pinned_and_unchanged(self):
        self.assertEqual(self.c["contract"], "p4-gnn-v3")
        fb = self.c["frozen_baselines"]
        self.assertEqual(sha256(ROOT / fb["v1"]["config"]), fb["v1"]["config_sha256"])
        self.assertEqual(sha256(ROOT / fb["v2"]["config"]), fb["v2"]["config_sha256"])
        self.assertEqual(sha256(ROOT / fb["v2"]["runner"]), fb["v2"]["runner_sha256"])
        if (ROOT / fb["v1"]["run_manifest"]).is_file():
            self.assertEqual(sha256(ROOT / fb["v1"]["run_manifest"]), fb["v1"]["run_manifest_sha256"])
        for s, h in fb["v2"]["run_manifest_sha256"].items():
            m = ROOT / "data/results/p4_baselines_v2/small_dataset_v2" / s / "run_manifest.json"
            if m.is_file():
                self.assertEqual(sha256(m), h, s)

    def test_models_share_budget_and_grid(self):
        m = self.c["models"]
        self.assertEqual(set(m["grid"]), {"layers", "weight_decay"})
        self.assertIn("P = A_hat", m["GCN"])
        self.assertIn("P = I", m["MLP_local"])
        self.assertFalse(set(self.c["seeds"]["selection"]) - set(self.c["seeds"]["outer"]))

    def test_protocol_document_names_every_part(self):
        doc = (ROOT / "docs" / "graph_ai" / "P4_GNN_PROTOCOL.md").read_text(encoding="utf-8")
        for s in ("p4-gnn-v3", "S3_grouped_G1G2", "K0_kind", "n_k / N_k", "MLP_local", "mixed_host_link",
                  "family_absent", "B2_tomography", "GraphSAGE"):
            self.assertIn(s, doc)


@unittest.skipUnless(HAVE_TORCH, "numpy/torch missing")
class Models(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from smartmall import gnn
        cls.G = gnn
        # toy incidence graph: devices 0 (switch), 1, 2 (hosts); links 3 (0-1), 4 (0-2)
        cls.kind = np.array([0, 1, 1, 2, 2])
        cls.iface_dev, cls.iface_link = [0, 1, 0, 2], [3, 3, 4, 4]
        cls.edge_index = np.array([[0, 1, 0, 2, 3, 3, 4, 4], [3, 3, 4, 4, 0, 1, 0, 2]])
        rng = np.random.default_rng(0)
        S = 40
        cls.D = {"dev": rng.normal(size=(S, 3, 5)), "end": rng.normal(size=(S, 4, 6)), "link": rng.normal(size=(S, 2, 4))}
        cls.MD = {k: rng.random(v.shape) > 0.2 for k, v in cls.D.items()}

    def tensor(self, D, fit):
        return self.G.node_tensor(D, self.MD, self.kind, self.iface_dev, self.iface_link, fit)

    def test_node_tensor_width_and_standardization_use_fit_samples_only(self):
        fit = np.arange(20)
        X = self.tensor(self.D, fit)
        self.assertEqual(X.shape, (40, 5, 39))
        D2 = {k: v.copy() for k, v in self.D.items()}
        for v in D2.values():
            v[20:] += 1000.0                         # change only non-fit samples
        X2 = self.tensor(D2, fit)
        np.testing.assert_array_equal(X[:20], X2[:20])
        self.assertTrue((X[:, :, :3].sum(2) == 1).all())

    def test_adjacency_is_the_normalized_incidence_graph(self):
        A = self.G.incidence_adjacency(self.edge_index, 5)
        np.testing.assert_allclose(A, A.T)
        nz = {(i, j) for i, j in zip(*np.nonzero(A)) if i != j}
        self.assertEqual(nz, {(0, 3), (3, 0), (1, 3), (3, 1), (0, 4), (4, 0), (2, 4), (4, 2)})
        self.assertTrue((np.diag(A) > 0).all())

    def test_local_mlp_scores_each_candidate_independently_gcn_does_not(self):
        import torch
        A = self.G.incidence_adjacency(self.edge_index, 5)
        x = torch.as_tensor(self.tensor(self.D, np.arange(40))[:4])
        x2 = x.clone()
        x2[:, 1] += 5.0                                  # perturb host 1 only
        for P, local in ((np.eye(5), True), (A, False)):
            torch.manual_seed(0)
            net = self.G.build(39, 8, 2, 0.0, P).eval()
            with torch.no_grad():
                a, b = net(x), net(x2)
            unchanged = torch.allclose(a[:, [0, 2, 3, 4]], b[:, [0, 2, 3, 4]])
            self.assertEqual(unchanged, local)
            self.assertFalse(torch.allclose(a[:, 1], b[:, 1]))
        n = [sum(p.numel() for p in self.G.build(39, 32, L, 0.1, P).parameters()) for P in (np.eye(5), A) for L in (2,)]
        self.assertEqual(n[0], n[1])
        self.assertEqual(n[0], self.G.n_parameters(39, 32, 2))

    def test_fit_is_deterministic_for_a_seed(self):
        X = self.tensor(self.D, np.arange(40))
        y = np.arange(40) % 5
        P = self.G.incidence_adjacency(self.edge_index, 5)
        budget = {"hidden": 8, "dropout": 0.1, "learning_rate": 0.01, "epochs": 20}
        a, _ = self.G.fit_predict(X[:30], y[:30], X[30:], P, {"layers": 2, "weight_decay": 1e-4}, budget, 3)
        b, _ = self.G.fit_predict(X[:30], y[:30], X[30:], P, {"layers": 2, "weight_decay": 1e-4}, budget, 3)
        np.testing.assert_array_equal(a, b)

    def test_kind_prior_divides_kind_counts_by_candidates_per_kind(self):
        kind = np.array([0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2])
        targets = [0] * 6 + [3] * 4 + [7] * 12            # 6 switch, 4 host, 12 link windows
        s = self.G.kind_prior(kind, targets)
        np.testing.assert_allclose(s, [2, 2, 2, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2])
        self.assertEqual(self.G.kind_prior(kind, [3])[0], 0.0)   # unseen kind scores 0


@unittest.skipUnless(HAVE_TORCH and (EXPORT / "manifest.json").is_file(), "torch or export missing")
class Runner(unittest.TestCase):
    def test_export_graph_matches_the_interface_list(self):
        m = json.loads((EXPORT / "manifest.json").read_text(encoding="utf-8"))
        ei = np.load(EXPORT / "graph" / "edge_index.npy")
        cand = m["graph"]["candidates"]
        want = {(cand.index(i["device"]), cand.index(i["link_id"])) for i in m["graph"]["interfaces"]}
        got = {(int(a), int(b)) for a, b in zip(*ei) if a < b}
        self.assertEqual(got, want)


@unittest.skipUnless((OUT / "run_manifest.json").is_file(), "v3 results not generated")
class Outputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = json.loads((OUT / "run_manifest.json").read_text(encoding="utf-8"))
        cls.win = read(OUT / "window_metrics.csv")
        cls.c = json.loads(CONTRACT.read_text(encoding="utf-8"))

    def test_manifest_matches_files_and_records_no_leak(self):
        self.assertEqual(self.m["contract_sha256"], sha256(CONTRACT))
        for name, h in self.m["files"].items():
            self.assertEqual(sha256(OUT / name), h, name)
        for lk in self.m["leak_checks"]:
            self.assertEqual((lk["train_test_overlap"], lk["inner_outside_outer_train"]), (0, 0))
            if lk["split"] != "S1_repetition":
                self.assertEqual(lk["test_targets_faulted_in_train"], 0)

    def test_every_method_scores_the_same_windows(self):
        by = defaultdict(set)
        for r in self.win:
            by[(r["split"], r["outer_fold"], r["method"])].add(r["sample_index"])
        keys = {(s, f) for s, f, _m in by}
        for s, f in keys:
            sets = [by[(s, f, m)] for m in ("GCN", "MLP_local", "B3_GB", "K0_kind", "B2_tomography")]
            self.assertTrue(all(x == sets[0] for x in sets), (s, f))
        self.assertEqual({s for s, _f in keys}, {"S1_repetition", "S3_location", "S3_grouped_G1G2"})

    def test_learned_methods_use_every_outer_seed_and_one_selection(self):
        n_seeds = len(self.c["seeds"]["outer"])
        for r in self.win:
            if r["method"] in ("GCN", "MLP_local"):
                self.assertEqual(int(r["seeds"]), n_seeds)
        sel = Counter((r["split"], r["method"], r["outer_fold"]) for r in read(OUT / "selection.csv") if r["selected"] == "1")
        self.assertEqual(set(sel.values()), {1})
        self.assertEqual(len(sel), 3 * 3 * 2)

    def test_kind_prior_exact_top1_is_zero_and_learned_scores_vary(self):
        for r in self.win:
            if r["method"] == "K0_kind":
                self.assertEqual(float(r["top1"]), 0.0)
        rows = read(OUT / "per_sample_scores.csv")
        cols = [k for k in rows[0] if k.startswith("s_")]
        groups = defaultdict(list)
        for r in rows:
            if r["method"] in ("GCN", "MLP_local"):
                groups[(r["split"], r["method"], r["outer_fold"], r["seed"])].append([float(r[c]) for c in cols])
        for k, v in groups.items():
            a = np.array(v)
            self.assertTrue(all(np.unique(a[:, j]).size > 1 for j in range(a.shape[1])), k)

    def test_breakout_counts_are_consistent(self):
        fm = read(OUT / "fold_metrics.csv")
        n = {(r["split"], r["method"], r["outer_fold"], r["breakout"]): int(r["n"]) for r in fm}
        for (s, m, f, b), v in n.items():
            if b == "all_active":
                self.assertEqual(n.get((s, m, f, "ambiguous"), 0) + n.get((s, m, f, "unambiguous"), 0), v)
                self.assertEqual(sum(n.get((s, m, f, f"kind_{k}"), 0) for k in ("switch", "host", "link")), v)
