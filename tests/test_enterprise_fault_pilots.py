"""Phase 4.3 fault pilots (scripts/enterprise_fault_pilots.py): plan, prediction, ground truth kept apart, analysis."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("fault_pilots", REPO / "scripts" / "enterprise_fault_pilots.py")
fp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fp)
EVIDENCE = REPO / "data" / "validation" / "enterprise_fault_pilots"


class Plan(unittest.TestCase):
    def setUp(self):
        self.cat = fp.catalog()
        self.by = {s["id"]: s for s in self.cat["scenarios"]}

    def test_the_eight_pilots_of_the_catalogue(self):
        self.assertEqual(sorted(fp.PILOTS), [f"P{i}" for i in range(1, 9)])
        cat_pilots = {p["id"]: p["scenarios"] for p in self.cat["pilotes"]}
        for pid, p in fp.PILOTS.items():
            self.assertEqual([f["scenario"] for f in p["faults"]], cat_pilots[pid])
            for f in p["faults"]:
                self.assertTrue(self.by[f["scenario"]]["testable_vm"])
                self.assertTrue(f["inject"] and f["restore"])

    def test_windows(self):
        self.assertEqual([w["label"] for w in fp.windows_of(fp.PILOTS["P1"])], ["sain", "panne", "retabli"])
        self.assertEqual(len(fp.windows_of(fp.PILOTS["P2"])), 5)
        self.assertEqual(len(fp.windows_of(fp.PILOTS["P7"])), 7)
        self.assertEqual([w["fenetre"] for w in fp.windows_of(fp.PILOTS["P3"])], ["w01", "w02", "w03", "w04", "w05"])

    def test_prediction_comes_from_the_catalogue(self):
        p = fp.prediction("P4", self.cat)["pannes"][0]
        self.assertEqual(p["flux_touches_prevus"], ["CONSULTATION:PC-SEC", "PARKING:PC-SEC"])
        self.assertIn("VIDEO:CAM-ENTREE", p["flux_preserves_prevus"])

    def test_injection_commands_target_the_built_interfaces(self):
        txt = json.dumps(fp.plan())
        for iface in ("d1-diot", "swn-p1", "posa-eth0", "ssec-up1", "d1-dsec", "d1-dsrv", "ssrv-up1"):
            self.assertIn(iface, txt)


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def iso(t):
    import datetime as dt
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).isoformat(timespec="milliseconds")


class Analysis(unittest.TestCase):
    """A synthetic P8 run: the remote command fails in the fault window only."""

    def build(self, d: Path, command_ok_in_fault: bool):
        M = d / "mesures"
        wins = [("w01", 100.0, "sain"), ("w02", 120.0, "panne"), ("w03", 140.0, "retabli")]
        write_jsonl(M / "fenetres.jsonl", [r for w, t, _ in wins for r in ({"fenetre": w, "evenement": "debut", "t": t, "horodatage": iso(t)},
                                                                       {"fenetre": w, "evenement": "fin", "t": t + 16, "horodatage": iso(t + 16)})])
        till, cam, nvr, pc, park, wifi = [], [], [], [], [], []
        for w, t, lab in wins:
            till += [{"horodatage": iso(t + 2), "evenement": "demande_envoyee"}, {"horodatage": iso(t + 2.1), "etat": "Paiement confirmé"}]
            for i in range(32):
                s = int(t * 10) + i
                cam += [{"horodatage": iso(t + i * 0.5), "evenement": "image_produite", "sequence": s},
                        {"horodatage": iso(t + i * 0.5 + 0.01), "evenement": "image_envoyee", "sequence": s, "accuse_conforme": True}]
                nvr.append({"horodatage": iso(t + i * 0.5 + 0.01), "evenement": "image_enregistree"})
            pc.append({"horodatage": iso(t + 1.2), "evenement": "image_consultee", "verification": {"x": True}, "age_s": 0.2})
            park += [{"horodatage": iso(t + k * 2), "evenement": "position_periodique_recue"} for k in range(8)]
            ok = lab != "panne" or command_ok_in_fault
            park.append({"horodatage": iso(t + 3), "evenement": "verification", "verification": {"accuse_recu": ok}})
            wifi.append({"fenetre": w, "horodatage": iso(t + 5), "visiteur": {"dhcp": {"bail": "10.20.50.120", "t_debut": 0, "t_fin": 1},
                         "dns_externe": {"reponses": ["203.0.113.10"]}, "http_externe": {"statut": 200, "marqueur": True},
                         "http_intranet": {"statut": None}},
                         "personnel": {"situation": "garde son bail", "adresse": ["10.20.55.19"], "dns_intranet": {"reponses": ["10.20.60.10"]},
                                       "dns_externe": {"reponses": ["203.0.113.10"]}, "http_intranet": {"statut": 200, "marqueur": True},
                                       "http_externe": {"statut": 200, "marqueur": True}}, "acl_avant": {}, "acl_apres": {}})
        write_jsonl(M / "paiement" / "caisse_POS-A.jsonl", till)
        write_jsonl(M / "camera" / "camera_CAM-ENTREE.jsonl", cam)
        write_jsonl(M / "camera" / "nvr_NVR.jsonl", nvr)
        write_jsonl(M / "camera" / "poste_PC-SEC.jsonl", pc)
        write_jsonl(M / "parking" / "poste_PC-SEC.jsonl", park)
        write_jsonl(M / "wifi" / "deroulement.jsonl", wifi)
        gt = {"pilote": "P8", "prediction": fp.prediction("P8"), "propre_apres": {"netns": []},
              "fenetres": [{"fenetre": w, "label": lab, "scenario": None if lab == "sain" else "F-ACL-DSW-1-ACL_81_vers_70",
                            "configuration_retablie": True if lab == "retabli" else None} for w, _, lab in wins]}
        (d / "verite_terrain.json").write_text(json.dumps(gt, ensure_ascii=False), encoding="utf-8")

    def test_fault_seen_only_in_its_window_and_matches_prediction(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            self.build(d, command_ok_in_fault=False)
            r = fp.analyze(d)
            s = r["synthese"]["F-ACL-DSW-1-ACL_81_vers_70"]
            self.assertEqual(s["observe"], ["PARKING:PC-SEC"])
            self.assertTrue(s["conforme"] and s["detectee"] and s["retour_normal"] and s["configuration_retablie"])
            self.assertIn("F-ACL-DSW-1-ACL_81_vers_70", r["pannes"][0]["causes_compatibles_par_les_usages"])

    def test_no_symptom_means_not_detected(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            self.build(d, command_ok_in_fault=True)
            s = fp.analyze(d)["synthese"]["F-ACL-DSW-1-ACL_81_vers_70"]
            self.assertFalse(s["detectee"])
            self.assertFalse(s["conforme"])

    def test_measures_never_read_the_ground_truth(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            self.build(d, command_ok_in_fault=False)
            (d / "verite_terrain.json").rename(d / "ailleurs.json")
            m = fp.load_measures(d)                      # works without the ground-truth file
            self.assertEqual(sorted(m["fenetres"]), ["w01", "w02", "w03"])
            self.assertNotIn("label", json.dumps(m["fenetres"]))


@unittest.skipUnless(EVIDENCE.exists(), "no recorded pilot evidence")
class RecordedEvidence(unittest.TestCase):
    def test_analysis_reproduces_the_committed_verdicts(self):
        runs = sorted(p for p in EVIDENCE.iterdir() if p.is_dir())
        self.assertTrue(runs)
        for pdir in sorted(runs[-1].glob("P*")):
            if not pdir.is_dir():
                continue
            committed = json.loads((pdir / "analyse.json").read_text(encoding="utf-8"))
            self.assertEqual(fp.analyze(pdir)["synthese"], committed["synthese"], pdir.name)

    def test_ground_truth_and_measures_are_separate_folders(self):
        run = sorted(p for p in EVIDENCE.iterdir() if p.is_dir())[-1]
        for pdir in sorted(run.glob("P*")):
            if pdir.is_dir():
                self.assertTrue((pdir / "verite_terrain.json").exists())
                for f in (pdir / "mesures").rglob("*"):
                    if f.is_file():
                        txt = f.read_text(encoding="utf-8", errors="replace")
                        self.assertNotIn('"scenario"', txt, f)
                        self.assertNotIn('"label"', txt, f)


if __name__ == "__main__":
    unittest.main()
