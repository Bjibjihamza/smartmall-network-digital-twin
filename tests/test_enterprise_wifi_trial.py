"""SmartMall Enterprise visitor / staff Wi-Fi trial (scripts/enterprise_wifi_trial.py): plan and evidence analysis.

No root and no network change: the build commands are only generated, and the analysis is re-run on the
evidence of the validated run (data/validation/enterprise_wifi_trial/...), then on altered copies of it,
each of which must make the matching check fail.
"""
import copy
import importlib.util
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("smw_trial", ROOT / "scripts" / "enterprise_wifi_trial.py")
T = importlib.util.module_from_spec(spec)
sys.modules["smw_trial"] = T
spec.loader.exec_module(T)
RUN = ROOT / "data" / "validation" / "enterprise_wifi_trial" / "20261205T225952Z"
INV = (ROOT / "viewer" / "enterprise" / "inventory.js").read_text(encoding="utf-8")
LOGS = {"infra": "srv-infra_dnsmasq.log", "relay": "dsw1_relais_dhcp.log", "ext_dns": "srv-external_dns.log",
        "app_http": "srv-app_http.jsonl", "ext_http": "srv-external_http.jsonl", "leases": "srv-infra_baux.leases"}


def flat(cmds):
    return [" ".join(c) for c in cmds]


def load(trial):
    d = RUN / trial
    journal = [json.loads(l) for l in (d / "deroulement.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    logs = {k: (d / f).read_text(encoding="utf-8") for k, f in LOGS.items()}
    caps = {p: (d / f"{p}_{ifname}.txt").read_text(encoding="utf-8") for p, _, ifname, _ in T.CAPTURES}
    return journal, logs, caps, json.loads((d / "macs.json").read_text(encoding="utf-8"))


class PlanTest(unittest.TestCase):
    def test_only_the_trial_prefix_is_touched(self):
        for c in flat(T.up_commands()) + flat(T.down_commands()):
            for word in c.split():
                if word.startswith("sm") and "-" in word and not word.startswith("smw-"):
                    self.fail(c)
        self.assertTrue(all(ns.startswith("smw-") for ns in T.NS.values()))

    def test_clients_get_no_static_address(self):
        up = flat(T.up_commands())
        for k in T.CLIENTS.values():
            self.assertFalse([c for c in up if k["ns"] in c and (" addr add " in c or " route add " in c)])

    def test_path_uses_inventory_links(self):
        self.assertEqual([v[4] for v in T.VETH if v[4]],
                         ["ACC-AP-GUEST-A", "UP1-SW-WIFI", "ACC-AP-STAFF", "UP1-SW-ADM", "ACC-SRV-INFRA", "ACC-SRV-APP",
                          "UP1-SW-SRV", "EDGE-1", "WAN", "EXT"])
        self.assertIn('"SW-WIFI": ["AP-GUEST-A", "AP-GUEST-B"]', INV)
        self.assertIn('"SW-ADM": ["PC-ADM1", "PC-ADM2", "AP-STAFF"]', INV)
        self.assertIn('"SW-SRV": ["SRV-APP", "SRV-INFRA", "NVR"]', INV)

    def test_vlans_relay_and_nat(self):
        up = flat(T.up_commands())
        self.assertTrue(any("set port swwf-p1 tag=50" in c for c in up))
        self.assertTrue(any("set port sadm-p1 tag=55" in c for c in up))
        self.assertTrue(any("trunks=999,60" in c for c in up))
        relay = " ".join(T.relay_command(Path("x")))
        self.assertIn("--dhcp-relay=10.20.50.2,10.20.60.11", relay)
        self.assertIn("--dhcp-relay=10.20.55.2,10.20.60.11", relay)
        self.assertEqual(T.NAT_SOURCES, ["10.20.31.0/28", "10.20.32.0/28", "10.20.50.0/24", "10.20.55.0/27"])   # ACL 10 [F]
        self.assertEqual(T.NAT_EXTRA, ["10.20.60.11/32"])

    def test_access_rules_are_inbound_on_the_wifi_svis(self):
        acl = flat(T.acl_commands())
        self.assertIn("ip netns exec smw-dsw1 iptables -A FORWARD -i d1-svi50 -j ACL_GUEST_IN", acl)
        self.assertIn("ip netns exec smw-dsw1 iptables -A FORWARD -i d1-svi55 -j ACL_STAFF_IN", acl)
        guest = [r[0] for r in T.ACL["ACL_GUEST_IN"]["rules"]]
        self.assertLess(guest.index(T.GUEST_DENY), guest.index("GUEST-20-permit-exterieur"))
        staff = [r[0] for r in T.ACL["ACL_STAFF_IN"]["rules"]]
        self.assertLess(staff.index(T.STAFF_INTRANET), staff.index("STAFF-30-deny-autres-internes"))


class EvidenceTest(unittest.TestCase):
    def test_both_trials_pass_from_a_clean_state(self):
        empty = {"netns": [], "bridges": [], "links": [], "processes": [], "etc_netns": []}
        for name in ("clean_before_1", "clean_before_2", "clean_after"):
            self.assertEqual(json.loads((RUN / f"{name}.json").read_text()), empty)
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

    def test_relayed_request_carries_the_vlan_gateway(self):
        journal, logs, caps, macs = load("trial1")
        p5 = T.packets(caps["P5"])
        relayed = [p for p in p5 if p["dport"] == 67 and p["src"] in ("10.20.50.2", "10.20.55.2")]
        self.assertEqual({p["src"] for p in relayed}, {"10.20.50.2", "10.20.55.2"})
        for p in relayed:
            self.assertIn(f"Gateway-IP {p['src']}", p["body"])
        p2 = T.packets(caps["P2"])
        icmp = next(p for p in p2 if p["proto"] == "icmp" and "admin prohibited" in p["l4"])
        self.assertEqual((icmp["vlan"], icmp["src"], icmp["smac"]), (50, "10.20.50.2", macs["d1-svi50"]))


class AnalysisNegativeTest(unittest.TestCase):
    """Each alteration of the good evidence breaks the check that should catch it."""

    def setUp(self):
        self.base = load("trial1")

    def failing(self, journal=None, logs=None, caps=None):
        j, l, c, m = copy.deepcopy(self.base)
        res = T.analyze(journal(j) if journal else j, logs(l) if logs else l, caps(c) if caps else c, m)
        self.assertFalse(res["ok"])
        return {f"{case}.{k}" for case, v in res["cases"].items() for k, ok in v.items() if not ok}

    @staticmethod
    def event(j, kind, **k):
        return next(e for e in j if e["evenement"] == kind and all(e.get(a) == b for a, b in k.items()))

    def test_client_with_a_static_address(self):
        def journal(j):
            self.event(j, "adresse_avant", client="STAFF-1")["ipv4"] = [{"local": "10.20.55.5", "prefixlen": 27}]
            return j
        self.assertEqual(self.failing(journal=journal), {"bail_STAFF-1.demarre_sans_adresse_ipv4"})

    def test_lease_from_the_wrong_subnet(self):
        def journal(j):
            b = next(e for e in self.event(j, "dhcp", client="GUEST-1")["evenements_udhcpc"] if e["event"] == "bound")
            b["ip"] = "10.20.55.20"
            return j
        self.assertIn("bail_GUEST-1.adresse_du_bon_sous_reseau", self.failing(journal=journal))

    def test_guest_received_the_internal_dns(self):
        def journal(j):
            b = next(e for e in self.event(j, "dhcp", client="GUEST-1")["evenements_udhcpc"] if e["event"] == "bound")
            b["dns"] = "10.20.60.11"
            return j
        self.assertEqual(self.failing(journal=journal), {"bail_GUEST-1.dns_recu"})

    def test_no_relay_seen_at_srv_infra(self):
        bad = self.failing(caps=lambda c: dict(c, P5=""))
        self.assertIn("bail_GUEST-1.relais_dsw1_vlan_observe", bad)
        self.assertIn("bail_STAFF-1.relais_dsw1_vlan_observe", bad)

    def test_name_answered_by_another_server(self):
        def journal(j):
            e = self.event(j, "dns", client="GUEST-1", nom=T.EXTERNAL["name"])
            e["sortie"] = e["sortie"].replace("SERVER: 203.0.113.10#53", "SERVER: 10.20.60.11#53")
            return j
        self.assertEqual(self.failing(journal=journal), {"dns_GUEST-1.par_le_dns_du_bail"})

    def test_guest_gets_the_intranet_page(self):
        def journal(j):
            e = self.event(j, "http", client="GUEST-1", cible="intranet")
            e.update(statut=200, errno=None, marqueur=True)
            return j
        self.assertEqual(self.failing(journal=journal), {"intranet_refuse_GUEST-1.client_sans_page"})

    def test_guest_tried_another_service(self):
        def journal(j):
            self.event(j, "http", client="GUEST-1", cible="intranet")["chemin"] = "/autre/"
            return j
        self.assertEqual(self.failing(journal=journal), {"intranet_refuse_GUEST-1.meme_service_que_le_personnel"})

    def test_refusal_not_counted_by_the_deny_rule(self):
        def journal(j):
            e = self.event(j, "compteurs", moment="apres_intranet_visiteur")
            e["regles"][T.GUEST_DENY] -= 1
            e["regles"]["GUEST-20-permit-exterieur"] += 1
            return j
        bad = self.failing(journal=journal)
        self.assertEqual(bad, {"intranet_refuse_GUEST-1.compteur_regle_de_refus", "intranet_refuse_GUEST-1.aucune_autre_regle_touchee"})

    def test_guest_request_reached_srv_app(self):
        gip = load("trial1")[0]
        gip = next(e for e in next(e for e in gip if e["evenement"] == "dhcp" and e["client"] == "GUEST-1")["evenements_udhcpc"]
                   if e["event"] == "bound")["ip"]
        def logs(l):
            l["app_http"] += json.dumps({"horodatage": "2026-12-05T23:00:05.000+00:00", "evenement": "requete_http", "source": gip,
                                         "port_source": 40000, "hote": "intranet.smartmall.lan", "chemin": "/intranet/",
                                         "statut": 200, "octets": 124}) + "\n"
            return l
        self.assertEqual(self.failing(logs=logs), {"intranet_refuse_GUEST-1.aucune_trace_sur_srv_app"})


if __name__ == "__main__":
    unittest.main()
