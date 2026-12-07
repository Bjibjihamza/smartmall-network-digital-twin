"""Phase 6.1: validation splits and scoring of scripts/train_6_1.py, and the committed results."""
import json
import unittest
from pathlib import Path
import importlib.util

import numpy as np

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("train_6_1", REPO / "scripts" / "train_6_1.py")
tr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tr)
RES = REPO / "data" / "results" / "enterprise_6_1" / "resultats.json"


class Splits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = tr.Data()

    def test_training_part_only_and_flagged_windows(self):
        self.assertTrue(all(t["partie"] == "entrainement" for t in self.data.T))
        self.assertEqual(len(self.data.essais), 319)
        self.assertEqual(int(self.data.excluded.sum()), 4)
        for i in np.where(self.data.excluded)[0]:
            self.assertEqual(self.data.T[i]["etiquette"], "retabli")

    def test_folds_by_essai_keep_essais_whole_and_cover_everything(self):
        f = tr.folds_by_essai(self.data, self.data.essais, 5, 0)
        flat = [e for x in f for e in x]
        self.assertEqual(sorted(flat), self.data.essais)
        for k in range(5):
            w = tr.windows_of(self.data, f[k])
            self.assertEqual(len(w), 3 * len(f[k]))

    def test_folds_by_target_never_share_a_target(self):
        f = tr.folds_by_target(self.data, self.data.essais, 5, 0)
        self.assertEqual(sorted(e for x in f for e in x), self.data.essais)
        tg = [{self.data.target[self.data.essai_scenario[e]] for e in x if self.data.essai_scenario[e]} for x in f]
        for a in range(5):
            for b in range(a + 1, 5):
                self.assertFalse(tg[a] & tg[b])
        held = {"ACC-AP-GUEST-A", "AP-GUEST-A", "SRV-APP", "SW-SRV", "UP1-SW-ADM"}
        self.assertFalse(set().union(*tg) & held)


class Scoring(unittest.TestCase):
    def test_threshold_respects_the_false_alarm_budget(self):
        s = np.array([0.9, 0.8, 0.7, 0.6] + [0.1] * 200 + [0.75, 0.65])
        y = np.array([1, 1, 1, 1] + [0] * 200 + [0, 0])
        th = tr.pick_threshold(s, y)
        self.assertLessEqual((s[y == 0] >= th).mean(), tr.MAX_FA)
        self.assertEqual((s[y == 1] >= th).sum(), 4)

    def test_rules_expected_scores(self):
        d = tr.Data.__new__(tr.Data)
        d.T = [{"scenario": "F-CUT-ACC-POS-A"}]
        d.groups_plan = {}
        d.target = {"F-CUT-ACC-POS-A": "ACC-POS-A", "F-OFF-POS-A": "POS-A", "F-OFF-SW-SEC": "SW-SEC"}
        m = tr.rules_metrics(d, 0, ["F-CUT-ACC-POS-A", "F-OFF-POS-A"])
        self.assertEqual((m["top1"], m["top3"], m["groupe"]), (0.5, 1.0, 1.0))
        self.assertEqual(tr.rules_metrics(d, 0, [])["top1"], 0.0)
        self.assertEqual(tr.rules_metrics(d, 0, ["F-OFF-POS-A"])["groupe"], 1.0)


@unittest.skipUnless(RES.exists(), "no results yet")
class Results(unittest.TestCase):
    def test_same_windows_for_models_and_rules(self):
        r = json.loads(RES.read_text(encoding="utf-8"))
        for kind in ("CV-E", "CV-C"):
            e = r[kind]["synthese"]["effectifs"]
            self.assertEqual(e["essais"], 319)
            self.assertEqual(e["fenetres"], 957)
            self.assertEqual(e["fenetres_exclues"], 4)
            self.assertEqual(e["fenetres_en_panne"] + e["fenetres_saines_ou_retablies"] + e["fenetres_exclues"], 957)


if __name__ == "__main__":
    unittest.main()
