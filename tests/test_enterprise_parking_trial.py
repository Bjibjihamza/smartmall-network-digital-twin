"""SmartMall Enterprise parking barrier trial (scripts/enterprise_parking_trial.py): plan and evidence analysis.

No root and no network change: the build commands are only generated, and the analysis is re-run on the
evidence of the validated run (data/validation/enterprise_parking_trial/...), then on altered copies of it,
each of which must make exactly the matching check fail.
"""
import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("smp_trial", ROOT / "scripts" / "enterprise_parking_trial.py")
T = importlib.util.module_from_spec(spec)
sys.modules["smp_trial"] = T
spec.loader.exec_module(T)
RUN = ROOT / "data" / "validation" / "enterprise_parking_trial" / "20261205T214142Z"
INV = (ROOT / "viewer" / "enterprise" / "inventory.js").read_text(encoding="utf-8")


def flat(cmds):
    return [" ".join(c) for c in cmds]


def load(trial):
    d = RUN / trial
    read = lambda f: [json.loads(l) for l in (d / f).read_text(encoding="utf-8").splitlines() if l.strip()]
    caps = {p: (d / f"{p}_{ifname}.txt").read_text(encoding="utf-8") for p, ifname, _ in T.CAPTURES}
    return read("iot-gw_controleur.jsonl"), read("poste_PC-SEC.jsonl"), read("deroulement.jsonl"), caps, \
        json.loads((d / "macs.json").read_text(encoding="utf-8"))


class PlanTest(unittest.TestCase):
    def test_only_the_trial_prefix_is_touched(self):
        for c in flat(T.up_commands()) + flat(T.down_commands()):
            for word in c.split():
                if word.startswith("sm") and "-" in word and not word.startswith("smp-"):
                    self.fail(c)
        self.assertEqual(sorted(T.NS.values()), ["smp-dsw1", "smp-iotgw", "smp-pcsec"])

    def test_local_objects_are_not_on_the_network(self):
        names = " ".join(flat(T.up_commands()))
        for obj in ("BADGE", "DOOR", "CAPTEUR"):
            self.assertNotIn(obj, names.upper())
        self.assertEqual([h for h in T.NS if h not in ("DSW-1",)], ["PC-SEC", "IOT-GW"])

    def test_path_is_the_planned_one_with_inventory_links(self):
        self.assertEqual([(a, b) for a, b, _, _ in T.PATH],
                         [("PC-SEC", "SW-SEC"), ("SW-SEC", "DSW-1"), ("DSW-1", "SW-IOT"), ("SW-IOT", "IOT-GW")])
        # Cables of the shared inventory (inventory.js builds ACC-<host> and UP1-<switch> for every access switch).
        self.assertEqual([v[4] for v in T.VETH if v[4]], ["ACC-PC-SEC", "UP1-SW-SEC", "UP1-SW-IOT", "ACC-IOT-GW"])
        self.assertIn('"SW-IOT": ["IOT-GW"]', INV)
        self.assertIn('"SW-SEC": ["PC-SEC"', INV)

    def test_addresses_and_vlans(self):
        self.assertEqual(T.ADDR["IOT-GW"]["ip"], "10.20.70.10/27")
        self.assertEqual(T.ADDR["PC-SEC"]["ip"], "10.20.81.10/27")
        up = flat(T.up_commands())
        self.assertIn("ovs-vsctl --timeout=10 add-br smp-swiot", " ".join(up))
        self.assertTrue(any("set port siot-p1 tag=70" in c for c in up))
        self.assertTrue(any("set port ssec-p2 tag=81" in c for c in up))
        self.assertTrue(any("trunks=999,70" in c for c in up))
        self.assertTrue(any("net.ipv4.ip_forward=1" in c for c in up))

    def test_network_cut_is_dsw1_end_of_the_sw_iot_uplink(self):
        self.assertEqual(flat(T.cut_commands(False)), ["ip link set d1-diot down"])
        self.assertEqual(flat(T.cut_commands(True)), ["ip link set d1-diot up"])
        self.assertEqual(next(v[4] for v in T.VETH if T.CUT in (v[0], v[2])), "UP1-SW-IOT")


class EvidenceTest(unittest.TestCase):
    def test_both_trials_pass_from_a_clean_state(self):
        for name in ("clean_before_1", "clean_before_2", "clean_after"):
            self.assertEqual(json.loads((RUN / f"{name}.json").read_text()), {"netns": [], "bridges": [], "links": [], "processes": []})
        for trial in ("trial1", "trial2"):
            meta = json.loads((RUN / trial / "trial.json").read_text(encoding="utf-8"))
            self.assertTrue(meta["result"]["ok"], trial)
            self.assertTrue(meta["result"]["clean_after"] and meta["result"]["ovs_pid_unchanged"])

    def test_analysis_reproduces_the_recorded_verdict(self):
        for trial in ("trial1", "trial2"):
            res = T.analyze(*load(trial))
            self.assertTrue(res["ok"], trial)
            meta = json.loads((RUN / trial / "trial.json").read_text(encoding="utf-8"))
            self.assertEqual(res["cases"], meta["result"]["cases"])

    def test_packets_parse_vlan_ttl_and_messages(self):
        gw, pc, j, caps, macs = load("trial1")
        p3 = T.packets(caps["P3"])
        cmd = next(x for x in p3 if any(m[0] == "commande" for m in x["msgs"]))
        self.assertEqual((cmd["vlan"], cmd["ttl"], cmd["smac"], cmd["dport"]), (70, 63, macs["d1-svi70"], 7000))
        p2 = T.packets(caps["P2"])
        pos = next(x for x in p2 if any(m[0] == "position" for m in x["msgs"]))
        self.assertEqual((pos["vlan"], pos["ttl"], pos["smac"]), (81, 63, macs["d1-svi81"]))


class AnalysisNegativeTest(unittest.TestCase):
    """Each alteration of the good evidence breaks the check that should catch it, and only that case."""

    def setUp(self):
        self.base = load("trial1")

    def failing(self, gw=None, pc=None, j=None, caps=None):
        g, p, jj, c, m = copy.deepcopy(self.base)
        res = T.analyze(gw(g) if gw else g, pc(p) if pc else p, j(jj) if j else jj, caps(c) if caps else c, m)
        self.assertFalse(res["ok"])
        return {f"{case}.{k}" for case, v in res["cases"].items() for k, ok in v.items() if not ok}

    def test_reachable_iot_gw_during_the_cut(self):
        def pc(p):
            for e in p:
                if e["evenement"] == "test_joignabilite":
                    e["joignable"] = e["tcp_etabli"] = True
            return p
        self.assertEqual(self.failing(pc=pc), {"cas_1_badge_autorise_reseau_coupe.pc_sec_ne_joint_pas_iot_gw"})

    def test_barrier_that_never_opens(self):
        gw = lambda g: [e for e in g if not (e["evenement"] == "capteur" and e["position"] == "ouverte")]
        bad = self.failing(gw=gw)
        self.assertIn("cas_1_badge_autorise_reseau_coupe.capteur_confirme_ouverte", bad)
        self.assertIn("cas_3_commande_distante.position_issue_du_capteur", bad)

    def test_refused_badge_that_opens(self):
        def gw(g):
            i = next(k for k, e in enumerate(g) if e["evenement"] == "badge_refuse")
            g.insert(i + 1, dict(g[i], evenement="ordre_barriere", objet="DOOR-PARKING", action="ouvrir", origine="badge"))
            return g
        self.assertEqual(self.failing(gw=gw), {"cas_2_badge_refuse.aucun_ordre_barriere"})

    def test_acknowledgement_after_the_position(self):
        def pc(p):
            a = next(e for e in p if e["evenement"] == "accuse_recu")
            b = next(e for e in p if e["evenement"] == "position_recue")
            a["horodatage"], b["horodatage"] = b["horodatage"], a["horodatage"]
            return p
        self.assertIn("cas_3_commande_distante.accuse_puis_position_sur_pc_sec", self.failing(pc=pc))

    def test_position_for_another_command(self):
        def pc(p):
            e = next(e for e in p if e["evenement"] == "position_recue")
            e["commande"], e["meme_commande"] = "CMD-AUTRE", False
            return p
        bad = self.failing(pc=pc)
        self.assertIn("cas_3_commande_distante.meme_numero_de_commande", bad)

    def test_command_not_routed_by_dsw1(self):
        caps = lambda c: dict(c, P3="")
        bad = self.failing(caps=caps)
        self.assertIn("cas_3_commande_distante.commande_routee_81_vers_70", bad)
        self.assertIn("cas_3_commande_distante.accuse_avant_position_aux_4_points", bad)

    def test_stale_position_before_the_command(self):
        def pc(p):
            e = next(e for e in p if e["evenement"] == "position_connue" and e["moment"] == "avant_commande")
            e["a_jour"] = False
            return p
        self.assertEqual(self.failing(pc=pc), {"retour_periodique.position_connue_a_jour_avant_la_commande"})


if __name__ == "__main__":
    unittest.main()
