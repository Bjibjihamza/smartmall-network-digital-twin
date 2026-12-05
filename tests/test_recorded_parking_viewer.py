"""Recorded parking barrier trial replayed by the Enterprise viewer (viewer/enterprise/recorded_parking.js).

The viewer embeds the logs and capture excerpts of parking trial 1 (commit 12d4c53) so the replay works offline.
These tests check that the embedded file is exactly what the generator produces from the committed evidence,
and that the excerpts show what the five reading steps claim.
"""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_recorded_parking", ROOT / "scripts" / "build_recorded_parking.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)
DATA = B.build()
C = DATA["captures"]
CID = "CMD-PCSEC-20261205T214211652"


class RecordedParkingDataTest(unittest.TestCase):
    def test_embedded_file_is_up_to_date(self):
        self.assertEqual(B.OUT.read_text(encoding="utf-8"), B.render(DATA))

    def test_embedded_json_matches_the_generator(self):
        text = B.OUT.read_text(encoding="utf-8")
        self.assertEqual(json.loads(text[text.index("this, ") + len("this, "):text.rindex(");")]), DATA)

    def test_source_is_trial_1_of_the_validated_run(self):
        self.assertEqual((DATA["commit"], DATA["run"], DATA["trial"], DATA["command"]), ("12d4c53", "20261205T214142Z", "trial1", CID))
        self.assertTrue(all(all(v.values()) for v in DATA["cases"].values()))
        for f in [l["file"] for l in DATA["logs"].values()] + [c[k] for c in C.values() for k in ("file", "pcap")] + [DATA["report"]]:
            self.assertTrue((ROOT / f).is_file(), f)

    def test_logs_are_embedded_as_they_are(self):
        for key, name in (("gw", "iot-gw_controleur"), ("pcsec", "poste_PC-SEC"), ("journal", "deroulement")):
            raw = [json.loads(l) for l in (B.SRC / f"{name}.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
            self.assertEqual(DATA["logs"][key]["entries"], raw)

    def test_cut_seen_at_the_four_points(self):
        self.assertEqual(C["P3"]["coupure"]["count"], 0)
        self.assertIn("ICMP host 10.20.70.10 unreachable", C["P1"]["coupure"]["injoignable"])
        self.assertIn("10.20.81.2 > 10.20.81.10", C["P1"]["coupure"]["injoignable"])
        self.assertIn(" · vlan 81 · ", C["P2"]["coupure"]["syn"])
        self.assertEqual(C["P4"]["coupure"]["periodiques"], C["P4"]["coupure"]["count"])   # only the periodic reports on IOT-GW's cable

    def test_command_acknowledgement_and_position_at_each_point(self):
        for p in ("P1", "P2", "P3", "P4"):
            c = C[p]["commande"]
            for k in ("commande", "accuse", "position"):
                self.assertIn(CID, c[k], (p, k))
            self.assertLess(c["accuse"][:15], c["position"][:15], p)
        self.assertIn(" · vlan 70 · ttl 63 ", C["P3"]["commande"]["commande"])
        self.assertIn(f"{DATA['macs']['d1-svi70']} > ", C["P3"]["commande"]["commande"])
        self.assertIn(" · vlan 81 · ttl 63 ", C["P2"]["commande"]["position"])
        self.assertIn('"position": "ouverte"', C["P1"]["commande"]["position"])
        seqs = {c["commande"]["syn"].split("seq ")[1].split(",")[0] for c in C.values()}
        self.assertEqual(len(seqs), 1)

    def test_excerpts_are_copied_not_invented(self):
        for p, c in C.items():
            raw = (ROOT / c["file"]).read_text(encoding="utf-8")
            pk = B.packets(raw)
            lines = [v for part in ("coupure", "commande") for k, v in c[part].items() if isinstance(v, str)] + ([c["periodique"]] if c["periodique"] else [])
            for line in lines:
                self.assertIn(line, {B.compact(x) for x in pk}, (p, line[:60]))

    def test_nothing_private_is_embedded(self):
        text = B.OUT.read_text(encoding="utf-8")
        for word in ("hamza", "lover", "/home/", "C:\\", "sudo"):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
