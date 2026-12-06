"""Enterprise fault catalogue (scripts/build_fault_catalog.py): scenarios, ground truth, coverage, VM scope."""
import importlib.util
import json
import shutil
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


fc = load("fault_catalog", "build_fault_catalog.py")


@unittest.skipUnless(shutil.which("node"), "Node.js is needed to read viewer/enterprise/inventory.js")
class Catalogue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inv = fc.read_inventory()
        cls.cat = fc.build(cls.inv)
        cls.by_id = {s["id"]: s for s in cls.cat["scenarios"]}
        cls.sum = cls.cat["summary"]

    def test_counts_follow_the_inventory(self):
        self.assertEqual(self.sum["elements_topologie"], 80)
        self.assertEqual(self.sum["cibles_inventoriees"], 77)
        self.assertEqual(self.sum["hors_candidats"], ["EXT", "R-ISP", "SRV-EXTERNAL"])
        self.assertLessEqual(self.sum["cibles_testables_vm"], self.sum["cibles_avec_scenario_retenu"])
        self.assertEqual(self.sum["cibles_testables_vm"], len(fc.VM_LINKS) + len(fc.VM_NODES))

    def test_every_scenario_names_one_candidate_and_unique_ids(self):
        cands = {c["id"] for c in fc.Topo(self.inv).candidates()}
        self.assertEqual(len(self.by_id), len(self.cat["scenarios"]))
        for s in self.cat["scenarios"]:
            self.assertIn(s["verite_terrain"]["cible"], cands)

    def test_ground_truth_is_kept_apart_from_diagnostic_measures(self):
        for s in self.cat["scenarios"]:
            self.assertEqual(set(s["diagnostic"]), {"mesures", "mesures_vm", "exclues"})
            self.assertTrue(set(s["diagnostic"]["mesures"]) <= set(fc.MEASURES))
            self.assertNotIn("G3", s["diagnostic"]["mesures"])
            self.assertTrue({"cible", "famille", "mode", "mecanisme_vm"} <= set(s["verite_terrain"]))

    def test_vm_testable_means_built_and_an_emulated_usage_moves(self):
        for s in self.cat["scenarios"]:
            if s["retenu"] and not s["prerequis"]:
                self.assertTrue(s["testable_vm"], s["id"])
            if s["testable_vm"]:
                t = s["verite_terrain"]["cible"]
                self.assertTrue(s["retenu"])
                self.assertEqual(s["prerequis"], [])
                self.assertIn(t, {**fc.VM_LINKS, **fc.VM_NODES})
                self.assertTrue(s["usages_touches"]["vm"])
                self.assertFalse(s["verite_terrain"]["mecanisme_vm"].startswith("à construire"))

    def test_vm_scope_matches_the_integrated_trial(self):
        it = load("smi_for_catalog", "enterprise_integrated_trial.py")
        cables = {v[4]: v for v in it.VETH if v[4] not in ("EXT", None)}   # None: client to AP, the radio
        self.assertEqual(set(cables), set(fc.VM_LINKS))
        for cable, (a, _, b, _, _) in cables.items():
            self.assertIn(fc.VM_LINKS[cable], (a, b))
        self.assertEqual({s for s in it.NS if s not in ("GUEST-1", "STAFF-1", "R-ISP", "SRV-EXTERNAL")},
                         {n for n, (ns, _) in fc.VM_NODES.items() if ns})
        self.assertEqual(set(it.BR), {n for n, (_, br) in fc.VM_NODES.items() if br})

    def test_backup_elements(self):
        up2 = [s for s in self.cat["scenarios"] if s["verite_terrain"]["cible"].startswith("UP2-") and s["retenu"]]
        self.assertEqual(len(up2), 8)
        for s in up2:
            self.assertEqual(s["verite_terrain"]["famille"], "COUPURE")
            self.assertTrue(s["invisible_par_conception"])
            self.assertEqual(s["prerequis"], ["X-REDOND"])
        cut = self.by_id["F-CUT-UP1-SW-COM-N"]["usages_touches"]["conception"]
        self.assertIn("reconvergence", cut["PAIEMENT#note"])
        self.assertNotIn("PAIEMENT#note", self.by_id["F-BH-DSW-1"]["usages_touches"]["conception"])

    def test_partial_and_service_faults_touch_only_their_usages(self):
        v81 = self.by_id["F-VLAN-UP1-SW-SEC-VLAN_81"]["usages_touches"]["vm"]
        self.assertEqual(set(v81), {"CONSULTATION", "PARKING"})
        self.assertEqual(set(self.by_id["F-NAT-R-EDGE-NAT_VLAN_31"]["usages_touches"]["vm"]), {"PAIEMENT"})
        self.assertEqual(set(self.by_id["F-SVC-SRV-INFRA-DHCP"]["usages_touches"]["vm"]), {"WIFI_VISITEURS", "WIFI_PERSONNEL"})
        self.assertEqual(set(self.by_id["F-ACL-DSW-1-ACL_81_vers_70"]["usages_touches"]["vm"]), {"PARKING"})

    def test_corrections_from_the_4_3_pilots(self):
        # P5: a visitor who arrives without an address loses its Web too
        dhcp = self.by_id["F-SVC-SRV-INFRA-DHCP"]["usages_touches"]["vm"]
        self.assertEqual(dhcp["WIFI_VISITEURS"], ["AP-GUEST-A:dhcp", "AP-GUEST-A:web"])
        # P7: at 3 % loss only the continuous video shows it in the VM; the design view keeps every flow
        loss = self.by_id["F-LOSS-UP1-SW-SRV"]["usages_touches"]
        self.assertEqual(loss["vm"], {"VIDEO": ["CAM-ENTREE"]})
        self.assertIn("CONSULTATION", loss["conception"])
        pos = self.by_id["F-LOSS-ACC-POS-A"]
        self.assertEqual(pos["prerequis"], ["X-CHARGE"])
        self.assertFalse(pos["testable_vm"])
        # P3: counters separate a black hole from a power-off
        self.assertIn("compteurs G2", self.by_id["F-BH-SW-SEC"]["confusions"][0])
        self.assertTrue(all(p["constat_4_3"] for p in self.cat["pilotes"]))

    def test_excluded_scenarios_have_a_reason(self):
        for s in self.cat["scenarios"]:
            self.assertEqual(s["retenu"], s["exclusion"] is None)

    def test_matrix_totals(self):
        m = self.sum["matrice"]
        self.assertEqual(sum(r["inventoriees"] for r in m), 77)
        self.assertEqual(sum(c["retenus"] for r in m for c in r["familles"].values()), self.sum["scenarios_retenus"])
        self.assertEqual(sum(c["testables_vm"] for r in m for c in r["familles"].values()), self.sum["scenarios_testables_vm"])

    def test_pilots_are_vm_testable(self):
        ids = [x for p in self.cat["pilotes"] for x in p["scenarios"]]
        self.assertTrue(all(self.by_id[x]["testable_vm"] for x in ids))

    def test_committed_files_are_up_to_date(self):
        self.assertEqual(fc.main(["--check"]), 0)


if __name__ == "__main__":
    unittest.main()
