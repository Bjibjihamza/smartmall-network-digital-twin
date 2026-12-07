"""Phase 6.2: topology of the new features of scripts/train_6_2.py, their scoring, and the committed results."""
import json
import unittest
from pathlib import Path
import importlib.util

import numpy as np

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("train_6_2", REPO / "scripts" / "train_6_2.py")
tr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tr)
RES = REPO / "data" / "results" / "enterprise_6_2" / "resultats.json"


class Topology(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = tr.T1.Data()
        cls.topo = tr.Topo(cls.data)

    def test_interfaces_switched_off_by_each_kind_of_cause(self):
        t = self.topo
        self.assertEqual(sorted(t.down["F-CUT-UP1-SW-SEC"]), ["d1-dsec", "ssec-up1"])
        self.assertEqual(t.down["F-OFF-POS-A"], t.down["F-CUT-ACC-POS-A"])          # one interface, same evidence
        self.assertEqual(sorted(t.down["F-SVI-DSW-1-SVI_80"]), ["d1-svi80", "d1-svi80b"])
        self.assertEqual(sorted(t.down["F-OFF-SW-SEC"]), ["d1-dsec", "ssec-p1", "ssec-p2", "ssec-up1"])
        for c in ("F-BH-SW-SEC", "F-VLAN-UP1-SW-SEC-VLAN_80", "F-SVC-NVR-service_d'enregistrement", "F-NAT-R-EDGE-NAT_VLAN_55"):
            self.assertEqual(t.down[c], [])
        self.assertEqual(t.svi["F-VLAN-UP1-SW-SEC-VLAN_80"], t.svi["F-SVI-DSW-1-SVI_80"])

    def test_indistinguishable_pairs_are_candidate_causes(self):
        for g in tr.INDISTINGUISHABLE:
            self.assertEqual(len(g), 2)
            self.assertTrue(g <= set(self.data.target))

    def test_liveness_contradicts_a_cut_when_a_packet_crosses_the_link(self):
        d, topo = self.data, self.topo
        ctx = tr.Context62(d, np.arange(len(d.T)))
        i = next(i for i, t in enumerate(d.T) if t["scenario"] == "F-BH-SW-SEC" and t["etiquette"] == "panne")
        o = tr.DI.observe(d.E[i], ctx.base, d.vm)
        cut = tr.extra_features(d, topo, d.E[i], o, "F-CUT-UP1-SW-SEC", ctx)
        bh = tr.extra_features(d, topo, d.E[i], o, "F-BH-SW-SEC", ctx)
        self.assertEqual(cut[0], 1.0)
        self.assertGreater(cut[2], 0.0)                 # share of switched-off interfaces that carry packets
        self.assertEqual(bh[0], 0.0)
        self.assertEqual(bh[7], 0.0)                    # the black-holed switch sends nothing


class Scoring(unittest.TestCase):
    def test_set_and_ranked_metrics(self):
        d = tr.T1.Data.__new__(tr.T1.Data)
        d.target = {"F-CUT-ACC-POS-A": "ACC-POS-A", "F-OFF-POS-A": "POS-A", "F-OFF-SW-SEC": "SW-SEC"}
        m = tr.set_metrics(d, "F-CUT-ACC-POS-A", ["F-CUT-ACC-POS-A", "F-OFF-POS-A"], [])
        self.assertEqual((m["top1"], m["top3"], m["groupe"], m["groupe_indiscernables"]), (0.5, 1.0, 1.0, 1.0))
        self.assertEqual(tr.set_metrics(d, "F-CUT-ACC-POS-A", [], [])["top3"], 0.0)
        r = tr.ranked_metrics(d, "F-CUT-ACC-POS-A", ["F-OFF-POS-A", "F-OFF-SW-SEC", "F-CUT-ACC-POS-A"], [])
        self.assertEqual((r["top1"], r["top3"], r["groupe_indiscernables"]), (0.0, 1.0, 1.0))


class Gnn(unittest.TestCase):
    def test_gradients_match_finite_differences(self):
        gspec = importlib.util.spec_from_file_location("gnn_6_2", REPO / "scripts" / "gnn_6_2.py")
        G = importlib.util.module_from_spec(gspec)
        gspec.loader.exec_module(G)
        r = np.random.RandomState(0)
        g = type("Graph", (), {})()
        A = np.triu((r.rand(5, 5) > 0.5).astype(float), 1)
        A = A + A.T
        g.A = A / np.maximum(A.sum(1, keepdims=True), 1)
        g.Pt = np.zeros((7, 5))
        for j in range(7):
            g.Pt[j, j % 5] = 1
        g.P = (g.Pt / g.Pt.sum(0, keepdims=True)).T
        G.HIDDEN = 6
        net = G.Net(4, g, True, 1e-3, 0)
        for k in net.p:
            net.p[k] = net.p[k] + 0.1 * r.randn(*net.p[k].shape)
        X, y = r.randn(3, 7, 4), np.array([0, 3, 6])
        _, grad = net.loss_grad(X, y)
        worst = 0.0
        for k, v in net.p.items():
            for idx in np.ndindex(v.shape):
                o = v[idx]
                v[idx] = o + 1e-6
                lp, _ = net.loss_grad(X, y)
                v[idx] = o - 1e-6
                lm, _ = net.loss_grad(X, y)
                v[idx] = o
                worst = max(worst, abs((lp - lm) / 2e-6 - grad[k][idx]))
        self.assertLess(worst, 1e-6)


@unittest.skipUnless(RES.exists(), "no results yet")
class Results(unittest.TestCase):
    def test_same_fault_windows_for_every_model(self):
        r = json.loads(RES.read_text(encoding="utf-8"))
        for kind in ("CV-E", "CV-C"):
            c = r["comparaison"][kind]
            self.assertEqual(c["toutes"]["n"], 276)
            self.assertEqual(c["DSW-1 et R-EDGE"]["n"] + c["autres cibles"]["n"], 276)
            for m in ("regles", "foret_6_1", "foret_6_2"):
                self.assertIn(m, c["toutes"])


if __name__ == "__main__":
    unittest.main()
