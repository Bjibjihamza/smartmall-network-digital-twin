"""Phase 6.3: the frozen artefacts of scripts/model_6_3.py, their reuse on test A and test B, and the committed results."""
import gzip
import json
import unittest
from pathlib import Path
import importlib.util

import joblib
import numpy as np

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("model_6_3", REPO / "scripts" / "model_6_3.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
RES = REPO / "data" / "results" / "enterprise_6_3" / "resultats.json"


class Frozen(unittest.TestCase):
    def test_manifest_matches_artefacts_code_and_dataset(self):
        man = m.check_frozen()                                   # raises if anything changed after the freeze
        self.assertEqual(man["dataset"]["partie_lue"], "entrainement")
        self.assertEqual(man["dataset"]["fenetres"], 957)

    def test_frozen_settings_are_those_proposed_in_6_2(self):
        man = m.check_frozen()
        loc = man["localisation"]
        self.assertEqual((loc["arbres"], loc["profondeur_max"], loc["exemples_par_feuille_min"], loc["indicateurs_famille_role"]),
                         (200, 12, 3, False))
        self.assertEqual(len(man["sortie"]["paires_indiscernables"]), 14)
        self.assertIn(man["detection"]["C"], m.C_GRID)
        for row in man["detection"]["grille"]:
            self.assertLessEqual(max(row["fausses_alertes_CV-E"], row["fausses_alertes_CV-C"]), m.MAX_FA)
        rf = joblib.load(m.FROZEN / "localisation.joblib")
        self.assertEqual((rf.n_estimators, rf.max_depth, rf.min_samples_leaf), (200, 12, 3))

    def test_detection_json_reproduces_the_pipeline(self):
        det = joblib.load(m.FROZEN / "detection.joblib")
        js = json.loads((m.FROZEN / "detection.json").read_text(encoding="utf-8"))
        x = np.random.RandomState(0).normal(size=(5, len(js["coefficients"])))
        z = ((x - np.array(js["moyennes"])) / np.array(js["echelles"])) @ np.array(js["coefficients"]) + js["ordonnee"]
        np.testing.assert_allclose(1 / (1 + np.exp(-z)), det.predict_proba(x)[:, 1], rtol=1e-6)

    def test_output_group_only_for_an_indistinguishable_pair_at_the_top(self):
        self.assertEqual(m.output_group(["F-OFF-POS-A", "F-CUT-ACC-POS-A", "F-OFF-NVR"]), ["F-OFF-POS-A", "F-CUT-ACC-POS-A"])
        self.assertEqual(m.output_group(["F-OFF-POS-A", "F-OFF-NVR", "F-CUT-ACC-POS-A"]), ["F-OFF-POS-A"])


class Results(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = json.loads(RES.read_text(encoding="utf-8"))
        cls.rows = [json.loads(l) for l in gzip.decompress((RES.parent / "predictions.jsonl.gz").read_bytes()).decode("utf-8").splitlines()]

    def test_counts_and_excluded_windows(self):
        a, b = self.res["A"], self.res["B"]
        self.assertEqual((a["effectifs"]["fenetres"], a["effectifs"]["fenetres_en_panne"], a["effectifs"]["fenetres_saines_ou_retablies"]), (465, 138, 325))
        self.assertEqual((b["effectifs"]["fenetres"], b["effectifs"]["fenetres_en_panne"], b["effectifs"]["fenetres_saines_ou_retablies"]), (144, 48, 96))
        self.assertEqual(a["effectifs"]["fenetres_exclues"], 2)
        self.assertEqual(b["effectifs"]["essais_sains"], 0)
        self.assertIsNone(b["detection"]["regression_logistique"]["taux_fausses_alertes_essais_sains"])
        excl = [r for r in self.rows if r["exclue"]]
        self.assertTrue(all(r["etiquette"] == "retabli" for r in excl))

    def test_end_to_end_never_above_the_score_given_the_fault(self):
        for part in ("A", "B"):
            for model in ("pipeline", "regles"):
                L = self.res[part]["localisation"]["toutes"][model]
                for k, v in L["de_bout_en_bout"].items():
                    self.assertLessEqual(v, L["sachant_la_panne"][k])

    def test_saved_ranking_is_reproduced_from_the_frozen_artefacts(self):
        man = m.check_frozen()
        rf = joblib.load(m.FROZEN / "localisation.joblib")
        data = m.Part("test_B")
        ctx = m.reference_from_json(data, json.loads((m.FROZEN / "reference_saine.json").read_text(encoding="utf-8")))
        i = int(np.flatnonzero(data.y == 1)[0])
        feats = m.T2.Features62(data, m.T2.Topo(data), ctx, np.array([i]))
        s = rf.predict_proba(feats.X(i, man["localisation"]["indicateurs_famille_role"]))[:, 1]
        top = sorted(zip(data.causes, s), key=lambda x: (-x[1], x[0]))[0][0]
        saved = next(r for r in self.rows if r["test"] == "B" and r["essai"] == data.T[i]["essai_plan"] and r["etiquette"] == "panne")
        self.assertEqual(top, saved["classement"][0][0])


if __name__ == "__main__":
    unittest.main()
