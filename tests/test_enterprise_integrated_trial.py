"""SmartMall Enterprise integrated trial (scripts/enterprise_integrated_trial.py): plan, divergences, evidence analysis.

No root and no network change: the shared topology is only generated, and the analysis (each usage by the analysis of
its validated trial or its adaptation, then simultaneity) is re-run on the committed evidence, then on altered copies.
"""
import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("smi_trial", ROOT / "scripts" / "enterprise_integrated_trial.py")
T = importlib.util.module_from_spec(spec)
sys.modules["smi_trial"] = T
spec.loader.exec_module(T)
RUN = ROOT / "data" / "validation" / "enterprise_integrated_trial" / "20261205T231517Z"


def flat(cmds):
    return [" ".join(c) for c in cmds]


def load(trial):
    out = RUN / trial
    caps_full, caps_pay, caps_cam = {}, {}, {}
    for cid, _, ifname, _ in T.CAPTURES:
        caps_full[cid] = (out / "captures" / f"{cid}_{ifname}.txt").read_text(encoding="utf-8")
        if cid in T.MAP["paiement"].values():
            caps_pay[cid] = (out / "paiement" / f"{cid}_{ifname}_port80.txt").read_text(encoding="utf-8")
        if cid in T.MAP["camera"].values():
            caps_cam[cid] = (out / "camera" / f"{cid}_{ifname}_port8080.txt").read_text(encoding="utf-8")
    stored = {int(k): v for k, v in json.loads((out / "camera" / "nvr_stockage_empreintes.json").read_text()).items()}
    nat = json.loads((out / "paiement" / "nat_R-EDGE.json").read_text(encoding="utf-8"))
    meta = json.loads((out / "trial.json").read_text(encoding="utf-8"))
    macs = json.loads((out / "macs.json").read_text())
    return T.load_logs(out), caps_full, caps_pay, caps_cam, stored, nat, meta["reference_paiement"], macs


def norm(x):
    return json.loads(json.dumps(x, default=list))


class PlanTest(unittest.TestCase):
    def test_one_instance_of_each_shared_element(self):
        up = flat(T.up_commands())
        self.assertEqual(len(T.NS), 13)
        self.assertEqual(sum(1 for c in up if c.startswith("ip netns add ")), 13)
        self.assertEqual(sum(1 for c in up if c.startswith("ovs-vsctl --timeout=10 add-br ")), 9)
        svis = sorted({c.split()[-1] for c in up if " smi-dsw1 ip addr add " in c and "d1-svi" in c})
        self.assertEqual(svis, [f"d1-svi{v}" for v in (31, 50, 55, 60, 70, 80, 81)])
        self.assertEqual(sum(1 for c in up if " smi-dsw1 ip route add default " in c), 1)
        names = [n for a, _, b, _, _ in T.VETH for n in (a, b)]
        self.assertEqual(len(names), len(set(names)))

    def test_only_the_trial_prefix_is_touched(self):
        for c in flat(T.up_commands()) + flat(T.down_commands()):
            for word in c.split():
                if word.startswith("sm") and "-" in word and not word.startswith("smi-"):
                    self.fail(c)

    def test_addresses_nat_and_filtering_come_from_the_validated_trials(self):
        self.assertEqual(T.ADDR["POS-A"], T.PAY.ADDR["POS-A"])
        self.assertEqual(T.ADDR["PC-SEC"], T.PARK.ADDR["PC-SEC"])
        self.assertEqual(T.NAT_SOURCES, ["10.20.31.0/28", "10.20.32.0/28", "10.20.50.0/24", "10.20.55.0/27"])
        self.assertEqual(T.NAT_EXTRA, ["10.20.60.11/32"])
        up = flat(T.up_commands())
        self.assertEqual(sum(1 for c in up if "-t nat -A POSTROUTING" in c), 5)
        self.assertIn("ip netns exec smi-dsw1 iptables -A FORWARD -i d1-svi50 -j ACL_GUEST_IN", up)
        self.assertFalse([c for c in up if "smi-guest1 ip addr add" in c or "smi-staff1 ip addr add" in c])
        self.assertTrue(any("set port ssrv-up1 vlan_mode=native-untagged tag=999 trunks=999,60,80" in c for c in up))

    def test_divergences_are_read_from_the_four_plans(self):
        rows = {(r["sujet"], r["objet"]): r for r in T.divergences()["releve"]}
        self.assertTrue(all(r["identique"] for (s, _), r in rows.items() if s == "adressage"))
        self.assertEqual(rows[("commutation", "même nom de port, raccordement différent")]["par_essai"],
                         {"ssrv-p1": {"camera": "SW-SRV → NVR", "wifi": "SW-SRV → SRV-INFRA"}})
        self.assertEqual(rows[("NAT", "R-EDGE : sources traduites")]["par_essai"]["wifi"][-1], "10.20.60.11/32")
        self.assertEqual(rows[("routage", "DSW-1 : route par défaut vers R-EDGE")]["par_essai"]["camera"], [])
        self.assertEqual(rows[("IPv6", "désactivé sur les interfaces de l'essai")]["par_essai"],
                         {"paiement": False, "camera": False, "parking": True, "wifi": True})

    def test_srv_external_serves_both_validated_handlers(self):
        code = T.external_http_code()
        compile(code, "ext_http", "exec")
        self.assertIn("def do_POST", code)
        self.assertIn("def do_GET", code)
        self.assertIn("class H(PayH, WebH)", code)


class EvidenceTest(unittest.TestCase):
    def test_both_trials_pass_from_a_clean_state(self):
        empty = {"netns": [], "bridges": [], "links": [], "processes": [], "etc_netns": []}
        for name in ("clean_before_1", "clean_before_2", "clean_after"):
            self.assertEqual(json.loads((RUN / f"{name}.json").read_text()), empty)
        for trial in ("trial1", "trial2"):
            r = json.loads((RUN / trial / "trial.json").read_text(encoding="utf-8"))["result"]
            self.assertTrue(r["ok"] and r["clean_after"] and r["ovs_pid_unchanged"], trial)

    def test_analysis_reproduces_the_recorded_verdict(self):
        for trial in ("trial1", "trial2"):
            res = norm(T.analyze(*load(trial)))
            rec = json.loads((RUN / trial / "trial.json").read_text(encoding="utf-8"))["result"]
            self.assertTrue(res["ok"], trial)
            self.assertEqual(res["usages"], rec["usages"])
            self.assertEqual(res["simultaneite"], rec["simultaneite"])


class AnalysisNegativeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = load("trial1")

    def run_with(self, alter):
        args = copy.deepcopy(self.base)
        alter(args[0])
        res = T.analyze(*args)
        self.assertFalse(res["ok"])
        return res

    def test_payment_outside_the_window(self):
        def alter(logs):
            for e in logs["till"]:
                e["horodatage"] = e["horodatage"].replace("23:15:", "23:25:")
        res = self.run_with(alter)
        self.assertFalse(res["simultaneite"]["checks"]["instant_commun_aux_quatre_usages"])
        self.assertTrue(res["usages"]["paiement"]["ok"])

    def test_consultation_served_an_older_image(self):
        def alter(logs):
            served = next(e for e in logs["nvr"] if e["evenement"] == "consultation")
            viewed = next(e for e in logs["pcsec_camera"] if e["evenement"] == "image_consultee")
            served["sequence_servie"] -= 2
            viewed["sequence"] -= 2
        res = self.run_with(alter)
        self.assertFalse(res["usages"]["camera"]["checks"]["derniere_image_au_moment_de_la_demande"])

    def test_camera_stream_stopped_at_the_consultation(self):
        def alter(logs):
            t = next(T._ts(e["horodatage"]) for e in logs["nvr"] if e["evenement"] == "consultation")
            logs["nvr"] = [e for e in logs["nvr"] if not (e["evenement"] == "image_enregistree" and T._ts(e["horodatage"]) > t)]
        res = self.run_with(alter)
        self.assertFalse(res["usages"]["camera"]["checks"]["flux_continue_apres_la_consultation"])

    def test_periodic_report_lost(self):
        def alter(logs):
            rx = [e for e in logs["pcsec_parking"] if e["evenement"] == "position_periodique_recue"]
            logs["pcsec_parking"].remove(rx[len(rx) // 2])
        res = self.run_with(alter)
        self.assertFalse(res["usages"]["parking"]["cases"]["retour_periodique"]["aucun_rapport_perdu"])

    def test_guest_gets_the_intranet_page(self):
        def alter(logs):
            e = next(e for e in logs["wifi_journal"] if e["evenement"] == "http" and e["client"] == "GUEST-1" and e["cible"] == "intranet")
            e.update(statut=200, errno=None, marqueur=True)
        res = self.run_with(alter)
        self.assertFalse(res["usages"]["wifi"]["cases"]["intranet_refuse_GUEST-1"]["client_sans_page"])


if __name__ == "__main__":
    unittest.main()
