"""SmartMall Enterprise healthy-operation trial (scripts/enterprise_payment_trial.py): plan and evidence analysis.

No root and no network change: the build commands are only generated, and the analysis runs on
synthetic logs and tcpdump text in the format the trial writes.
"""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("sme_trial", ROOT / "scripts" / "enterprise_payment_trial.py")
T = importlib.util.module_from_spec(spec)
sys.modules["sme_trial"] = T
spec.loader.exec_module(T)

PROPOSAL = (ROOT / "docs" / "enterprise_study" / "TOPOLOGY_PROPOSAL.md").read_text(encoding="utf-8")


def flat(cmds):
    return [" ".join(c) for c in cmds]


class PlanTest(unittest.TestCase):
    def test_documented_addresses_are_used(self):
        for fact in ("10.255.0.0/30", "198.51.100.0/30", "203.0.113.0/24", "SRV-EXTERNAL 203.0.113.10"):
            self.assertIn(fact, PROPOSAL)
        self.assertEqual(T.ADDR["SRV-EXTERNAL"]["ip"], "203.0.113.10/24")
        self.assertEqual(T.ADDR["R-EDGE.gi01"]["ip"], "10.255.0.1/30")
        self.assertEqual(T.ADDR["POS-A"]["gw"], "10.20.31.1")
        self.assertIn("10.20.31.1/28", T.ADDR["DSW-1.svi31"]["ip"])       # virtual gateway on the active DSW-1
        self.assertIn("10.20.31.2/28", T.ADDR["DSW-1.svi31"]["ip"])
        for v in T.ADDR.values():
            self.assertRegex(v["src"], r"^[FDT] ")

    def test_path_follows_the_shared_inventory(self):
        inv = (ROOT / "viewer" / "enterprise" / "inventory.js").read_text(encoding="utf-8")
        self.assertIn('path: ["POS-A", "SW-COM-N", "DSW-1", "R-EDGE", "R-ISP", "SRV-EXTERNAL"]', inv)
        links = [l for *_, l in T.VETH if l]
        self.assertEqual(links, ["ACC-POS-A", "UP1-SW-COM-N", "EDGE-1", "WAN", "EXT"])
        for l in links:
            self.assertIn(f'"{l}"', inv)
        self.assertEqual([h[:2] for h in T.HOPS], [("POS-A", "SW-COM-N"), ("SW-COM-N", "DSW-1"), ("DSW-1", "R-EDGE"),
                                                   ("R-EDGE", "R-ISP"), ("R-ISP", "SRV-EXTERNAL")])

    def test_vlan_31_access_and_trunk(self):
        c = flat(T.up_commands("iptables"))
        swn = next(x for x in c if "add-br sme-swcomn" in x)
        self.assertIn("add-port sme-swcomn swn-p1 -- set port swn-p1 tag=31", swn)
        self.assertIn("vlan_mode=native-untagged tag=999 trunks=999,31", swn)
        dsw = next(x for x in c if "add-br sme-dsw1" in x)
        self.assertIn("set port d1-svi31b tag=31", dsw)
        self.assertIn("rstp_enable=false", dsw)
        for name in {n for a, _, b, _, _ in T.VETH for n in (a, b)}:
            self.assertLessEqual(len(name), 15, name)

    def test_routes_and_nat(self):
        c = flat(T.up_commands("iptables"))
        self.assertIn("ip netns exec sme-posa ip route add default via 10.20.31.1", c)
        self.assertIn("ip netns exec sme-dsw1 ip route add default via 10.255.0.1", c)
        self.assertIn("ip netns exec sme-redge ip route add 10.20.0.0/16 via 10.255.0.2", c)
        nat = [x for x in c if "SNAT" in x]
        self.assertEqual(len(nat), 4)
        self.assertTrue(all("-o re-wan" in x and "--to-source 198.51.100.2" in x for x in nat))
        self.assertTrue(any("-s 10.20.31.0/28" in x for x in nat))
        self.assertFalse(any("10.20.40" in x for x in nat), "VLAN 40 is not translated (ACL 10)")
        # The provider has no way back to the private addresses: the answer can only return through the NAT.
        self.assertFalse(any(x.startswith("ip netns exec sme-risp ip route add") for x in c))
        n = flat(T.up_commands("nft"))
        self.assertEqual(sum("snat to 198.51.100.2" in x for x in n), 4)

    def test_teardown_removes_everything_bridges_first(self):
        d = flat(T.down_commands())
        self.assertTrue(d[0].startswith("ovs-vsctl") and "del-br sme-swcomn" in d[0] and "del-br sme-dsw1" in d[0])
        for ns in T.NS.values():
            self.assertIn(f"ip netns delete {ns}", d)
        up = flat(T.up_commands())
        created = {x.split()[3] for x in up if x.startswith("ip netns add")}
        self.assertEqual(created, set(T.NS.values()))


def cap(lines):
    return "\n".join(lines)


POS, SRV, NAT = "10.20.31.10", "203.0.113.10", "198.51.100.2"


def good_captures():
    def pair(src, vlan=""):
        v = f"ethertype 802.1Q (0x8100), length 78: vlan {vlan}, p 0, " if vlan else "ethertype IPv4 (0x0800), length 74: "
        return [f"12:00:00.1 aa > bb, {v}{src}.40000 > {SRV}.80: Flags [S]",
                f"12:00:00.2 bb > aa, {v}{SRV}.80 > {src}.40000: Flags [S.]"]
    return {"P1": cap(pair(POS)), "P2": cap(pair(POS, "31")), "P3": cap(pair(POS)), "P4": cap(pair(NAT)), "P5": cap(pair(NAT))}


def logs(ref, svc_ref=None, src=NAT):
    till = [{"evenement": "demande_envoyee", "requete": {"caisse": "POS-A", "reference": ref}},
            {"evenement": "reponse_recue", "etat": "Paiement confirmé", "reponse": {"reference": ref, "resultat": "acceptée", "caisse": "POS-A"},
             "verification": {"resultat_accepte": True, "meme_reference": True, "meme_caisse": True}}]
    svc = [{"source": f"{src}:40000", "requete": {"caisse": "POS-A", "reference": svc_ref or ref},
            "reponse": {"reference": svc_ref or ref, "resultat": "acceptée"}}]
    return till, svc


class AnalysisTest(unittest.TestCase):
    def test_successful_trial(self):
        till, svc = logs("TX-1")
        r = T.analyze(till, svc, good_captures(), {"observed": True}, "TX-1")
        self.assertTrue(r["ok"], r["checks"])
        self.assertEqual(r["last_observed"], "POS-A (réponse vérifiée)")
        self.assertTrue(all(p["aller"] and p["retour"] for p in r["passages"]))
        self.assertEqual(r["captures"]["P2"]["vlans"], [31])

    def test_failure_reports_the_last_observed_point(self):
        caps = good_captures()
        caps["P5"] = ""                          # lost between R-EDGE and the service
        till = [{"evenement": "demande_envoyee", "requete": {"caisse": "POS-A", "reference": "TX-2"}},
                {"evenement": "echec", "etat": "Paiement non confirmé"}]
        r = T.analyze(till, [], caps, {"observed": True}, "TX-2")
        self.assertFalse(r["ok"])
        self.assertEqual(r["last_observed"], "R-EDGE → R-ISP")
        self.assertFalse(r["checks"]["till_confirmed_after_check"])

    def test_wrong_reference_or_missing_nat_is_rejected(self):
        till, svc = logs("TX-3", svc_ref="TX-OTHER")
        self.assertFalse(T.analyze(till, svc, good_captures(), {"observed": True}, "TX-3")["checks"]["service_logged_ref"])
        till, svc = logs("TX-4", src=POS)          # service saw the private address: no translation
        r = T.analyze(till, svc, good_captures(), {"observed": True}, "TX-4")
        self.assertFalse(r["checks"]["service_saw_nat_source"])
        self.assertFalse(r["ok"])

    def test_capture_parser(self):
        p = T.parse_capture(good_captures()["P2"])
        self.assertEqual(p["requests"], [(POS, SRV)])
        self.assertEqual(p["responses"], [(SRV, POS)])
        self.assertEqual(T.new_ref()[:8], "TX-POSA-")


if __name__ == "__main__":
    unittest.main()
