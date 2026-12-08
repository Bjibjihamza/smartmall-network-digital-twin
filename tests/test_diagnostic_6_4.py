"""Phase 6.4: the diagnostic entry point (scripts/diagnostic_6_4.py), its input contract and its examples."""
import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path
import importlib.util

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("diagnostic_6_4", REPO / "scripts" / "diagnostic_6_4.py")
D = importlib.util.module_from_spec(spec)
spec.loader.exec_module(D)
EX = REPO / "data" / "examples" / "diagnostic_6_4"
DATASETS = str(REPO / "data" / "datasets")
OPENED = []
WATCH = [False]


def _hook(event, args):
    if WATCH[0] and event == "open" and args and isinstance(args[0], (str, bytes)):
        OPENED.append(str(args[0]))


sys.addaudithook(_hook)


def example(name):
    return json.loads((EX / f"{name}.entree.json").read_text(encoding="utf-8")), json.loads((EX / f"{name}.sortie.json").read_text(encoding="utf-8"))


class EntryPoint(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        OPENED.clear()
        WATCH[0] = True
        cls.d = D.Diagnostician()
        cls.outs = {n: cls.d.diagnose(example(n)[0]) for n in ("1_reseau_sain", "2_panne_cause_proposee", "3_panne_paire_ambigue")}
        WATCH[0] = False

    def test_inference_never_opens_the_dataset(self):
        self.assertTrue(OPENED)                                  # the hook did see the artefacts being read
        self.assertFalse([p for p in OPENED if p.startswith(DATASETS) or "enterprise_5_2" in p or "plan.json" in p])

    def test_examples_reproduce_their_saved_outputs(self):
        for n, out in self.outs.items():
            self.assertEqual(out, example(n)[1], n)

    def test_three_example_situations(self):
        sain, cause, paire = (self.outs[n] for n in ("1_reseau_sain", "2_panne_cause_proposee", "3_panne_paire_ambigue"))
        self.assertFalse(sain["detection"]["alerte"])
        self.assertEqual((sain["causes"], sain["groupe_accepte"]), ([], None))
        self.assertTrue(cause["detection"]["alerte"])
        self.assertEqual(len(cause["causes"]), 3)
        self.assertIsNone(cause["groupe_accepte"])
        self.assertEqual(set(paire["groupe_accepte"]["causes"]), {"F-OFF-POS-A", "F-CUT-ACC-POS-A"})
        self.assertEqual(paire["groupe_accepte"]["causes"], [c["cause"] for c in paire["causes"][:2]])

    def test_frozen_model_is_announced(self):
        m = self.outs["1_reseau_sain"]["modele"]
        man = json.loads((D.FROZEN / "manifeste.json").read_text(encoding="utf-8"))
        self.assertEqual((m["gel"], m["seuil_detection"], m["paires_indiscernables"]), ("8fa3958", man["detection"]["seuil"], 14))

    def test_unavailable_measures_are_listed(self):
        u = self.outs["2_panne_cause_proposee"]["mesures_indisponibles"]
        self.assertIn("SW-SEC", u["equipements"])
        self.assertIn("ssec-up1", u["interfaces"])
        self.assertIn("U-VID", u["sources"])

    def test_ground_truth_and_unknown_fields_are_refused(self):
        rec = example("1_reseau_sain")[0]
        for k in ("scenario", "etiquette", "partie", "autre_chose"):
            out = self.d.diagnose({**rec, k: "x"})
            self.assertEqual(out["statut"], "entree_invalide", k)
            self.assertIsNone(out["detection"])
            self.assertEqual(out["causes"], [])

    def test_invalid_inputs(self):
        rec = example("1_reseau_sain")[0]
        cases = []
        r = copy.deepcopy(rec); del r["mesures"]; cases.append(r)
        r = copy.deepcopy(rec); del r["mesures"]["CNT-IF"]["ssec-up1"]; cases.append(r)
        r = copy.deepcopy(rec); r["mesures"]["CNT-IF"]["ssec-up1"]["rx_packets"] = -1; cases.append(r)
        r = copy.deepcopy(rec); r["mesures"]["U-PAY"]["tentatives"] = "1"; cases.append(r)
        r = copy.deepcopy(rec); r["mesures"]["U-PAY"] = None; cases.append(r)          # declared available, no measure
        r = copy.deepcopy(rec); r["disponible"]["U-INCONNUE"] = True; cases.append(r)
        r = copy.deepcopy(rec); del r["mesures"]["CNT-ACL"]["STAFF-20-permit-intranet-srv-app"]; cases.append(r)
        cases += [[], "texte", None]
        for c in cases:
            out = self.d.diagnose(c)
            self.assertEqual(out["statut"], "entree_invalide")
            self.assertTrue(out["problemes"])

    def test_insufficient_inputs(self):
        rec = example("1_reseau_sain")[0]
        r = copy.deepcopy(rec); r["duree_s"] = 60.0
        self.assertEqual(self.d.diagnose(r)["statut"], "entree_insuffisante")
        r = copy.deepcopy(rec)
        for i in list(r["mesures"]["CNT-IF"])[:22]:
            r["mesures"]["CNT-IF"][i] = None
        self.assertEqual(self.d.diagnose(r)["statut"], "entree_insuffisante")
        r = copy.deepcopy(rec)
        for s in D.SOURCES[:12]:
            r["disponible"][s] = False
            if s in D.FIELDS:
                r["mesures"][s] = None
        self.assertEqual(self.d.diagnose(r)["statut"], "entree_insuffisante")

    def test_unavailable_source_is_accepted_when_its_measure_is_null(self):
        r = copy.deepcopy(example("1_reseau_sain")[0])
        r["disponible"]["U-PAY"], r["mesures"]["U-PAY"] = False, None
        out = self.d.diagnose(r)
        self.assertEqual(out["statut"], "diagnostic")
        self.assertEqual(out["mesures_indisponibles"]["sources"], ["U-PAY"])

    def test_committed_schema_is_the_generated_one(self):
        committed = json.loads((REPO / "docs" / "enterprise_study" / "diagnostic_6_4.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(committed, D.schema(self.d))
        req = committed["$defs"]["sortie"]["required"]
        for out in self.outs.values():
            self.assertTrue(set(req) <= set(out))

    def test_cli_returns_the_saved_output(self):
        cp = subprocess.run([sys.executable, str(REPO / "scripts" / "diagnostic_6_4.py"), "diagnose", str(EX / "2_panne_cause_proposee.entree.json")],
                            capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(cp.returncode, 0, cp.stderr)
        self.assertEqual(json.loads(cp.stdout), example("2_panne_cause_proposee")[1])

    def test_verification_against_6_3(self):
        v = json.loads((REPO / "data" / "results" / "enterprise_6_4" / "verification.json").read_text(encoding="utf-8"))
        self.assertTrue(v["reproduction_6_3"]["identique"])
        self.assertEqual(v["reproduction_6_3"]["fenetres"], 609)
        self.assertEqual({p: x["acceptees"] for p, x in v["contrat"].items()}, {"entrainement": 957, "test_A": 465, "test_B": 144})


if __name__ == "__main__":
    unittest.main()
