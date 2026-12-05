"""Recorded payment replayed by the Enterprise viewer (viewer/enterprise/recorded_payment.js).

The viewer embeds excerpts of the evidence of trial 1 (commit 2471f77) so the replay works offline.
These tests check that the embedded file is exactly what the generator produces from the committed
evidence, and that the excerpts show what the four reading steps claim.
"""
import importlib.util
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_recorded_payment", ROOT / "scripts" / "build_recorded_payment.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)
DATA = B.build()


def syn(point):
    return next(l for l in DATA["captures"][point]["lines"] if "Flags [S]," in l)


class RecordedPaymentDataTest(unittest.TestCase):
    def test_embedded_file_is_up_to_date(self):
        self.assertEqual(B.OUT.read_text(encoding="utf-8"), B.render(DATA))

    def test_embedded_json_matches_the_generator(self):
        text = B.OUT.read_text(encoding="utf-8")
        body = text[text.index("this, ") + len("this, "):text.rindex(");")]
        self.assertEqual(json.loads(body), DATA)

    def test_source_is_trial_1_of_the_validated_run(self):
        self.assertEqual((DATA["commit"], DATA["run"], DATA["trial"]), ("2471f77", "20261205T171406Z", "trial1"))
        self.assertEqual(DATA["reference"], "TX-POSA-20261205T171406-F73AF2")
        self.assertTrue(all(DATA["checks"].values()))
        for f in [DATA["till"]["file"], DATA["service"]["file"], DATA["nat"]["file"]] + \
                 [c[k] for c in DATA["captures"].values() for k in ("file", "pcap")]:
            self.assertTrue((ROOT / f).is_file(), f)

    def test_same_reference_at_the_till_and_at_the_service(self):
        sent, got = DATA["till"]["entries"]
        svc = DATA["service"]["entries"][0]
        ref = DATA["reference"]
        self.assertEqual(sent["requete"]["reference"], ref)
        self.assertEqual(svc["requete"]["reference"], ref)
        self.assertEqual(svc["reponse"]["reference"], ref)
        self.assertEqual(got["reponse"]["reference"], ref)
        self.assertEqual(got["etat"], "Paiement confirmé")
        self.assertTrue(all(got["verification"].values()))

    def test_vlan_31_on_the_trunk_and_untagged_on_access(self):
        self.assertIn("vlan 31", syn("P2"))
        self.assertTrue(all("vlan 31" in l for l in DATA["captures"]["P2"]["lines"]))
        self.assertFalse(any("802.1Q" in l for l in DATA["captures"]["P1"]["lines"]))

    def test_address_changes_across_r_edge(self):
        self.assertIn("10.20.31.10.41190 > 203.0.113.10.80", syn("P3"))
        self.assertIn("198.51.100.2.41190 > 203.0.113.10.80", syn("P4"))
        self.assertIn("198.51.100.2.41190 > 203.0.113.10.80", syn("P5"))
        self.assertEqual(DATA["service"]["entries"][0]["source"], "198.51.100.2:41190")
        self.assertTrue(DATA["nat"]["rule_before"].startswith("0 "))
        self.assertTrue(DATA["nat"]["rule_after"].startswith("1 "))
        self.assertIn("src=10.20.31.10", DATA["nat"]["conntrack"])
        self.assertIn("dst=198.51.100.2", DATA["nat"]["conntrack"])

    def test_same_connection_at_the_five_points(self):
        seqs = {re.search(r"seq (\d+)", syn(p)).group(1) for p in ("P1", "P2", "P3", "P4", "P5")}
        self.assertEqual(seqs, {"2168790335"})

    def test_excerpts_are_copied_not_invented(self):
        for p, c in DATA["captures"].items():
            raw = (ROOT / c["file"]).read_text(encoding="utf-8")
            for line in c["lines"]:
                ts = line.split(" ")[0]
                self.assertIn(ts, raw, (p, line))
                src = next(l for l in raw.splitlines() if l.startswith(ts))
                self.assertEqual(B.short(src), line)

    def test_nothing_private_is_embedded(self):
        text = B.OUT.read_text(encoding="utf-8")
        for word in ("hamza", "lover", "/home/", "C:\\", "sudo"):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
