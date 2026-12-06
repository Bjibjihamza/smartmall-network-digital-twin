"""Phase 4.4: diagnostic inputs (scripts/enterprise_diagnostic_inputs.py) and the phase 5 plan (scripts/plan_phase5.py)."""
import collections
import importlib.util
import json
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


di = load("diag_inputs", "enterprise_diagnostic_inputs.py")
EVID = REPO / "data" / "validation" / "enterprise_fault_pilots" / "20261206T011527Z"
DERIVED = REPO / "data" / "validation" / "enterprise_diagnostic_inputs" / "20261206T011527Z"
SWEEP = REPO / "data" / "validation" / "enterprise_loss_sweep" / "20261206T015536Z"


class Spec(unittest.TestCase):
    def test_every_source_has_a_class_and_an_owner(self):
        for k, (cls, owner, what) in di.INPUT_SPEC.items():
            self.assertIn(cls, "ABC", k)
            self.assertTrue(owner and what)
        self.assertEqual(len(di.NAT_CLASSES), 5)
        self.assertEqual(len(di.ACL_RULES), 9)

    def test_availability_under_the_collection_model(self):
        vm = di.VM()
        off_sw = di.availability(vm, {"famille": "EXTINCTION", "cible": "SW-SEC", "objet": None})
        self.assertFalse(off_sw["U-VID"] or off_sw["U-CONS"])
        self.assertTrue(off_sw["CNT-IF"] and off_sw["U-PAY"])
        nat = di.availability(vm, {"famille": "NAT", "cible": "R-EDGE", "objet": "NAT VLAN 31"})
        self.assertTrue(all(nat.values()))
        dhcp = di.availability(vm, {"famille": "SERVICE", "cible": "SRV-INFRA", "objet": "DHCP"})
        self.assertEqual([k for k, v in dhcp.items() if not v], ["U-WIFI-V"])
        cut = di.availability(vm, {"famille": "COUPURE", "cible": "ACC-POS-A", "objet": None})
        off = di.availability(vm, {"famille": "EXTINCTION", "cible": "POS-A", "objet": None})
        self.assertEqual(cut, off)                       # P2: both causes look the same to the collector

    def test_forbidden_strings(self):
        self.assertTrue(di.sanitized({"x": "PILOTE-P8-refus"}))
        self.assertTrue(di.sanitized({"ref": "TX-POSA-P5w01"}))
        self.assertFalse(di.sanitized({"swn-p1": 3, "ssec-p2": 1}))


@unittest.skipUnless(EVID.exists(), "no 4.3 evidence")
class RecordedPilots(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = di.FP.catalog()
        cls.ins, cls.truth = [], []
        vm = di.VM()
        for r in sorted(p for p in EVID.iterdir() if p.is_dir()):
            i, t = di.build(r, cls.cat, vm)
            cls.ins += i
            cls.truth += t

    def test_same_format_in_healthy_and_fault_windows(self):
        keys = {json.dumps(sorted(r["mesures"])) for r in self.ins}
        self.assertEqual(len(keys), 1)
        for r in self.ins:
            self.assertEqual(list(r["mesures"]["CNT-NAT"]), di.NAT_CLASSES)
            self.assertEqual(list(r["mesures"]["CNT-ACL"]), di.ACL_RULES)
            for x in list(r["mesures"]["CNT-NAT"].values()) + list(r["mesures"]["CNT-ACL"].values()):
                self.assertEqual(set(x), {"paquets", "disponible"})
                self.assertEqual(x["paquets"] is None, not x["disponible"])

    def test_no_label_or_launcher_marker_in_the_inputs(self):
        for r in self.ins:
            self.assertEqual(di.sanitized(r), [], r["fenetre"])
        for t in self.truth:
            self.assertNotIn("mesures", t)

    def test_removed_rule_reads_zero_and_added_rule_is_not_an_input(self):
        by = {(t["pilote"], t["fenetre_du_pilote"]): r for r, t in zip(self.ins, self.truth)}
        nat31 = by[("P6", "w02")]["mesures"]["CNT-NAT"]["10.20.31.0/28"]
        self.assertEqual(nat31, {"paquets": 0, "disponible": True})
        self.assertNotIn("PILOTE-P8-refus-81-vers-70", json.dumps(by[("P8", "w02")]))

    def test_p2_causes_share_their_inputs_availability(self):
        by = {(t["pilote"], t["fenetre_du_pilote"]): r for r, t in zip(self.ins, self.truth)}
        self.assertEqual(by[("P2", "w02")]["disponible"], by[("P2", "w04")]["disponible"])
        self.assertIsNone(by[("P2", "w02")]["mesures"]["U-PAY"])

    def test_verdicts_match_the_committed_evaluation(self):
        ev = di.evaluate(sorted(p for p in EVID.iterdir() if p.is_dir()), self.cat)
        committed = json.loads((DERIVED / "evaluation.json").read_text(encoding="utf-8"))
        self.assertEqual(di.summary(ev), committed["synthese"])
        s = committed["synthese"]
        self.assertEqual((s["detectees"], s["fenetres_en_panne"], s["fausses_alertes"]), (12, 12, 0))
        verdict = {k.split(" (")[0]: v["verdict"] for k, v in s["localisation"].items()}
        for k in ("P3 F-OFF-SW-SEC", "P3 F-BH-SW-SEC", "P5 F-SVC-SRV-INFRA-DHCP", "P6 F-NAT-R-EDGE-NAT_VLAN_31",
                  "P8 F-ACL-DSW-1-ACL_81_vers_70"):
            self.assertEqual(verdict[k], "exacte", k)
        self.assertEqual(verdict["P2 F-CUT-ACC-POS-A"], "groupe accepté")
        self.assertEqual(verdict["P2 F-OFF-POS-A"], "groupe accepté")

    def test_committed_inputs_are_the_export(self):
        lines = (DERIVED / "entrees.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertEqual([json.loads(x) for x in lines], self.ins)


@unittest.skipUnless(SWEEP.exists(), "no sweep evidence")
class LossSweep(unittest.TestCase):
    def test_committed_sweep_statistics(self):
        runs = sorted(p for p in SWEEP.iterdir() if p.is_dir())
        res = di.sweep(runs, di.FP.catalog())
        committed = json.loads((SWEEP.parent / "sweep_20261206T015536Z.json").read_text(encoding="utf-8"))
        self.assertEqual(res["series"], committed["series"])


class Plan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pl = load("plan5", "plan_phase5.py")
        cls.plan = json.loads(cls.pl.OUT.read_text(encoding="utf-8"))

    def test_plan_is_up_to_date(self):
        self.assertEqual(self.pl.main(["--check"]), 0)

    def test_an_essai_and_its_windows_stay_in_one_part(self):
        parts = collections.defaultdict(set)
        for e in self.plan["essais"]:
            parts[e["essai"]].add(e["partie"])
        self.assertTrue(all(len(v) == 1 for v in parts.values()))

    def test_held_out_targets_and_test_repetitions(self):
        cat = di.FP.catalog()
        target = {s["id"]: s["verite_terrain"]["cible"] for s in cat["scenarios"]}
        held = set(self.plan["premiere_campagne"]["cibles_reservees_au_test"])
        per = collections.defaultdict(collections.Counter)
        for e in self.plan["essais"]:
            if e["scenario"]:
                per[e["scenario"]][e["partie"]] += 1
                if target[e["scenario"]] in held:
                    self.assertEqual(e["partie"], "test_B")
        for sid, c in per.items():
            if target[sid] not in held:
                self.assertEqual(c["test_A"], self.pl.TEST_REPS, sid)
                self.assertEqual(c["entrainement"], self.pl.REPS_PER_SCENARIO - self.pl.TEST_REPS, sid)

    def test_counts(self):
        c = self.plan["premiere_campagne"]
        self.assertEqual(c["essais"], c["essais_en_panne"] + c["essais_sains"])
        self.assertEqual(c["essais_en_panne"], c["scenarios"] * self.pl.REPS_PER_SCENARIO)
        self.assertEqual(c["localisation_attendue"]["exacte"] + c["localisation_attendue"]["groupes"], c["scenarios"])
        self.assertEqual(c["scenarios"] + sum(x["scenarios"] for x in c["reportes"].values()),
                         self.plan["vm_actuelle"]["scenarios_testables"])


if __name__ == "__main__":
    unittest.main()
