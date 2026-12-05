"""SmartMall Enterprise camera trial (scripts/enterprise_camera_trial.py): plan, test image and evidence analysis.

No root and no network change: the build commands are only generated, and the analysis runs on
synthetic logs and `tcpdump -nn -e -v` text in the format the trial writes.
"""
import hashlib
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("smc_trial", ROOT / "scripts" / "enterprise_camera_trial.py")
T = importlib.util.module_from_spec(spec)
sys.modules["smc_trial"] = T
spec.loader.exec_module(T)
PNG = {}
exec(T.PNG_CODE, PNG)
INV = (ROOT / "viewer" / "enterprise" / "inventory.js").read_text(encoding="utf-8")

MAC = {"cam-eth0": "02:00:00:00:80:0a", "pcsec-eth0": "02:00:00:00:81:0a", "nvr-eth0": "02:00:00:00:80:14",
       "d1-svi80": "02:00:00:00:80:02", "d1-svi81": "02:00:00:00:81:02"}
CAM, SEC, NVR = "10.20.80.10", "10.20.81.10", "10.20.80.20"


def flat(cmds):
    return [" ".join(c) for c in cmds]


def pkt(ts, smac, dmac, vlan, ttl, src, sport, dst, dport, flags, seq=None):
    """Two lines, as `tcpdump -nn -e -v` prints a TCP packet (with a VLAN tag on trunks)."""
    tag = f"ethertype 802.1Q (0x8100), length 78: vlan {vlan}, p 0, ethertype IPv4 (0x0800), " if vlan else "ethertype IPv4 (0x0800), length 74: "
    s = f", seq {seq}" if seq is not None else ", ack 1"
    return (f"{ts} {smac} > {dmac}, {tag}(tos 0x0, ttl {ttl}, id 1, offset 0, flags [DF], proto TCP (6), length 60)\n"
            f"    {src}.{sport} > {dst}.{dport}: Flags [{flags}], cksum 0x1 (incorrect -> 0x2){s}, win 64240, length 0\n")


def captures(count=3, routed=True, drop_p4=False):
    """Synthetic captures of a good trial: `count` camera connections, then one consultation."""
    nvr_mac, gw80, gw81 = MAC["nvr-eth0"], MAC["d1-svi80"], MAC["d1-svi81"]
    vl = {"P1": None, "P2": None, "P3": "trunk", "P4": "trunk", "P5": None}
    out = {p: "" for p in vl}
    for i in range(count):
        sp, seq = 40000 + i, 1000 + i
        for p in ("P1", "P3", "P4", "P5"):
            v = 80 if vl[p] else None
            out[p] += pkt("10:00:0%d.000001" % i, MAC["cam-eth0"], nvr_mac, v, 64, CAM, sp, NVR, 8080, "S", seq)
            out[p] += pkt("10:00:0%d.000200" % i, nvr_mac, MAC["cam-eth0"], v, 64, NVR, 8080, CAM, sp, "S.", 5)
    sp, seq = 45000, 777
    for p, v, smac, ttl in (("P2", None, MAC["pcsec-eth0"], 64), ("P3", 81, MAC["pcsec-eth0"], 64),
                            ("P4", 80, gw80 if routed else MAC["pcsec-eth0"], 63 if routed else 64),
                            ("P5", None, gw80 if routed else MAC["pcsec-eth0"], 63 if routed else 64)):
        out[p] += pkt("10:00:09.000001", smac, nvr_mac, v, ttl, SEC, sp, NVR, 8080, "S", seq)
        back_v = 81 if p == "P3" else v
        out[p] += pkt("10:00:09.000300", nvr_mac if p in ("P4", "P5") else gw81, MAC["pcsec-eth0"], back_v, 64, NVR, 8080, SEC, sp, "S.", 9)
    if drop_p4:
        out["P4"] = ""
    return out


def logs(count=3, age=1.2, bad_disk=False, consulted=None):
    shas = {s: hashlib.sha256(b"img%d" % s).hexdigest() for s in range(1, count + 1)}
    t = lambda s: "2026-12-05T10:00:0%d.000+00:00" % s
    cam = []
    for s in shas:
        cam.append({"evenement": "image_produite", "camera": "CAM-ENTREE", "sequence": s, "produit_a": t(s), "sha256": shas[s]})
        cam.append({"evenement": "image_envoyee", "camera": "CAM-ENTREE", "sequence": s, "statut_http": 201, "accuse_conforme": True})
    nvr = [{"evenement": "image_enregistree", "camera": "CAM-ENTREE", "sequence": s, "sha256": shas[s], "source": f"{CAM}:4000{s}",
            "produit_a": t(s), "enregistre_a": "2026-12-05T10:00:0%d.050+00:00" % s} for s in shas]
    last = consulted or count
    nvr.append({"evenement": "consultation", "source": f"{SEC}:45000", "camera": "CAM-ENTREE", "sequence_servie": last, "sha256": shas[last]})
    sec = [{"evenement": "image_consultee", "camera": "CAM-ENTREE", "sequence": last, "sha256": shas[last], "age_s": age, "seuil_s": 5.0,
            "produit_a": t(last), "enregistre_a": "x", "consulte_a": "y",
            "verification": {"statut_200": True, "bonne_camera": True, "contenu_intact": True, "identite_dans_l_image": True,
                             "image_recente": age <= 5.0}}]
    stored = dict(shas)
    if bad_disk:
        stored[2] = "0" * 64
    return cam, nvr, sec, stored


class PlanTest(unittest.TestCase):
    def test_addresses_and_provenance(self):
        self.assertEqual(T.ADDR["PC-SEC"]["ip"], "10.20.81.10/27")
        self.assertTrue(T.ADDR["PC-SEC"]["src"].startswith("F"))
        for h in ("CAM-ENTREE", "NVR"):
            self.assertTrue(T.ADDR[h]["src"].startswith("T"))
            self.assertTrue(T.ADDR[h]["ip"].startswith("10.20.80.") and T.ADDR[h]["ip"].endswith("/27"))
        self.assertEqual(T.ADDR["DSW-1.svi80"]["ip"], ["10.20.80.2/27", "10.20.80.1/27"])

    def test_links_exist_in_the_shared_inventory(self):
        for *_, link in T.VETH:
            if link:
                self.assertIn(f'"{link}"', INV)
        # The two planned paths of the "Caméra" route are exactly the hops of the trial.
        self.assertIn('path: ["CAM-ENTREE", "SW-SEC", "DSW-1", "SW-SRV", "NVR"]', INV)
        self.assertIn('path: ["PC-SEC", "SW-SEC", "DSW-1", "SW-SRV", "NVR"]', INV)
        for name, hops in T.PATHS.items():
            self.assertEqual([h[0] for h in hops] + [hops[-1][1]], ["CAM-ENTREE" if name == "enregistrement" else "PC-SEC", "SW-SEC", "DSW-1", "SW-SRV", "NVR"])

    def test_vlans_access_and_trunks(self):
        cmds = flat(T.up_commands())
        sec = next(c for c in cmds if "add-br smc-swsec" in c)
        self.assertIn("add-port smc-swsec ssec-p1 -- set port ssec-p1 tag=80", sec)
        self.assertIn("add-port smc-swsec ssec-p2 -- set port ssec-p2 tag=81", sec)
        self.assertIn("trunks=999,80,81", sec)
        srv = next(c for c in cmds if "add-br smc-swsrv" in c)
        self.assertIn("trunks=999,80 ", srv + " ")            # minimal list towards SW-SRV: VLAN 81 is routed, not carried
        self.assertNotIn("81", srv.replace("trunks=999,80", ""))
        self.assertIn("ssrv-p1 tag=80", srv)
        for c in cmds:
            if "add-br" in c:
                self.assertIn("stp_enable=false", c)

    def test_only_dsw1_routes(self):
        cmds = flat(T.up_commands())
        fwd = [c for c in cmds if "ip_forward=1" in c]
        self.assertEqual(fwd, ["ip netns exec smc-dsw1 sysctl -q -w net.ipv4.ip_forward=1"])
        self.assertIn("ip netns exec smc-pcsec ip route add default via 10.20.81.1", cmds)
        self.assertIn("ip netns exec smc-nvr ip route add default via 10.20.80.1", cmds)
        self.assertFalse(any("iptables" in c or "nft" in c for c in cmds))

    def test_teardown_starts_with_bridges_and_covers_everything(self):
        d = flat(T.down_commands())
        self.assertTrue(d[0].startswith("ovs-vsctl"))
        for b in T.BR.values():
            self.assertIn(f"del-br {b}", d[0])
        for ns in T.NS.values():
            self.assertIn(f"ip netns delete {ns}", d)
        for name in [c for c in T.NS.values()] + list(T.BR.values()):
            self.assertTrue(name.startswith("smc-"))
        for a, _, b, _, _ in T.VETH:
            self.assertLessEqual(max(len(a), len(b)), 15)


class ImageTest(unittest.TestCase):
    def test_identity_is_inside_the_image(self):
        img = PNG["make_png"](["CAM-ENTREE", "IMAGE 003", "10:00:03.000"],
                              {"camera": "CAM-ENTREE", "sequence": 3, "produit_a": "2026-12-05T10:00:03.000+00:00"}, 3 / 8)
        self.assertEqual(img[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(PNG["png_text"](img), {"camera": "CAM-ENTREE", "sequence": "3", "produit_a": "2026-12-05T10:00:03.000+00:00"})
        other = PNG["make_png"](["CAM-ENTREE", "IMAGE 004", "10:00:03.500"], {"camera": "CAM-ENTREE", "sequence": 4}, 4 / 8)
        self.assertNotEqual(hashlib.sha256(img).digest(), hashlib.sha256(other).digest())

    def test_embedded_programs_compile(self):
        for name in ("CAMERA_CODE", "NVR_CODE", "PCSEC_CODE"):
            compile(getattr(T, name), name, "exec")


class AnalysisTest(unittest.TestCase):
    def run_case(self, cap_kw=None, log_kw=None):
        cam, nvr, sec, stored = logs(**(log_kw or {}))
        return T.analyze(cam, nvr, sec, stored, captures(**(cap_kw or {})), MAC, count=3, limit=5.0)

    def test_parser_reads_two_line_packets(self):
        p = T.packets(pkt("10:00:00.000001", MAC["d1-svi80"], MAC["nvr-eth0"], 80, 63, SEC, 45000, NVR, 8080, "S", 777))
        self.assertEqual(len(p), 1)
        self.assertEqual((p[0]["vlan"], p[0]["ttl"], p[0]["src"], p[0]["dport"], p[0]["seq"]), (80, 63, SEC, 8080, 777))

    def test_good_trial(self):
        r = self.run_case()
        self.assertTrue(r["ok"], {k: v for k, v in r["checks"].items() if not v})
        self.assertEqual(len(r["passages"]), 8)
        self.assertTrue(all(p["aller"] and p["retour"] for p in r["passages"]))
        self.assertEqual(r["derniere_sequence_enregistree"], 3)

    def test_old_image_is_not_recent(self):
        r = self.run_case(log_kw={"age": 7.5})
        self.assertFalse(r["ok"])
        self.assertFalse(r["checks"]["image_recente"])

    def test_disk_content_must_match(self):
        r = self.run_case(log_kw={"bad_disk": True})
        self.assertFalse(r["checks"]["contenu_identique_camera_nvr_disque"])
        self.assertFalse(r["images"][1]["meme_contenu"])

    def test_not_the_latest_image(self):
        r = self.run_case(log_kw={"consulted": 2})
        self.assertFalse(r["checks"]["consultation_de_la_derniere_image"])

    def test_missing_uplink_capture_points_the_hop(self):
        r = self.run_case(cap_kw={"drop_p4": True})
        self.assertFalse(r["ok"])
        missing = [p["passage"] for p in r["passages"] if not p["aller"]]
        self.assertEqual(missing, ["DSW-1 → SW-SRV", "DSW-1 → SW-SRV"])

    def test_consultation_must_be_routed_by_dsw1(self):
        r = self.run_case(cap_kw={"routed": False})
        self.assertFalse(r["checks"]["consultation_routee_81_vers_80_par_dsw1"])


if __name__ == "__main__":
    unittest.main()
