"""Recorded camera trial replayed by the Enterprise viewer (viewer/enterprise/recorded_camera.js).

The viewer embeds excerpts of the evidence of camera trial 1 (commit 67fe39d) and the three copies of image 008
so the replay works offline. These tests check that the embedded file is exactly what the generator produces
from the committed evidence, and that the excerpts show what the five reading steps claim.
"""
import base64
import hashlib
import importlib.util
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_recorded_camera", ROOT / "scripts" / "build_recorded_camera.py")
B = importlib.util.module_from_spec(spec)
spec.loader.exec_module(B)
DATA = B.build()
C = DATA["captures"]
SHA8 = "a0aec61eabc879910c915646fb532ebbcba687fa3d62183f752848c4f028652f"


class RecordedCameraDataTest(unittest.TestCase):
    def test_embedded_file_is_up_to_date(self):
        self.assertEqual(B.OUT.read_text(encoding="utf-8"), B.render(DATA))

    def test_embedded_json_matches_the_generator(self):
        text = B.OUT.read_text(encoding="utf-8")
        self.assertEqual(json.loads(text[text.index("this, ") + len("this, "):text.rindex(");")]), DATA)

    def test_source_is_trial_1_of_the_validated_run(self):
        self.assertEqual((DATA["commit"], DATA["run"], DATA["trial"], DATA["sequence"]), ("67fe39d", "20261205T181326Z", "trial1", 8))
        self.assertTrue(all(DATA["checks"].values()))
        files = [DATA[k]["file"] for k in ("camera_log", "nvr_log", "pcsec_log", "nvr_index")] + [c["file"] for c in DATA["copies"]] + \
                [c[k] for c in C.values() for k in ("file", "pcap")] + [DATA["report"]]
        for f in files:
            self.assertTrue((ROOT / f).is_file(), f)

    def test_the_three_copies_are_the_files_byte_for_byte(self):
        self.assertEqual([c["who"] for c in DATA["copies"]], ["CAM-ENTREE", "NVR", "PC-SEC"])
        for c in DATA["copies"]:
            raw = (ROOT / c["file"]).read_bytes()
            self.assertEqual(base64.b64decode(c["base64"]), raw)
            self.assertEqual(hashlib.sha256(raw).hexdigest(), SHA8)
        self.assertEqual(DATA["camera_log"]["produced"]["sha256"], SHA8)
        self.assertEqual(DATA["nvr_index"]["sha256"], SHA8)
        self.assertEqual(DATA["pcsec_log"]["consulted"]["sha256"], SHA8)
        self.assertEqual(DATA["png"]["text"], {"camera": "CAM-ENTREE", "sequence": "8", "produit_a": DATA["consultation"]["produit_a"]})

    def test_age_and_threshold(self):
        cons = DATA["consultation"]
        self.assertEqual((cons["sequence"], cons["age_s"], DATA["threshold_s"]), (8, 1.098, 5.0))
        self.assertEqual(DATA["pcsec_log"]["consulted"]["etat"], "Image récente affichée")
        self.assertTrue(all(DATA["pcsec_log"]["consulted"]["verification"].values()))

    def test_recording_stays_in_vlan_80_and_is_switched(self):
        cam = DATA["macs"]["CAM-ENTREE"]
        self.assertEqual(set(C), {"P1", "P2", "P3", "P4", "P5"})
        self.assertNotIn("enregistrement", C["P2"])
        for p, tag in (("P1", "sans étiquette"), ("P3", "vlan 80"), ("P4", "vlan 80"), ("P5", "sans étiquette")):
            for k, line in C[p]["enregistrement"].items():
                self.assertIn(f" · {tag} · ", line, (p, k))
            self.assertIn(f"{cam} > ", C[p]["enregistrement"]["syn"])
            self.assertIn("ttl 64", C[p]["enregistrement"]["syn"])
        self.assertIn("POST /images/CAM-ENTREE", C["P1"]["enregistrement"]["requete"])
        self.assertIn("201 Created", C["P5"]["enregistrement"]["reponse"])

    def test_consultation_is_routed_from_vlan_81_to_80_by_dsw1(self):
        svi80, pc = DATA["macs"]["DSW-1 · interface VLAN 80"], DATA["macs"]["PC-SEC"]
        self.assertNotIn("consultation", C["P1"])
        self.assertIn(" · sans étiquette · ttl 64 ", C["P2"]["consultation"]["syn"])
        self.assertIn(f"{pc} > ", C["P3"]["consultation"]["syn"])
        self.assertIn(" · vlan 81 · ttl 64 ", C["P3"]["consultation"]["syn"])
        self.assertIn(f"{svi80} > ", C["P4"]["consultation"]["syn"])
        self.assertIn(" · vlan 80 · ttl 63 ", C["P4"]["consultation"]["syn"])
        self.assertIn("GET /cameras/CAM-ENTREE/latest", C["P5"]["consultation"]["requete"])
        self.assertIn("200 OK", C["P2"]["consultation"]["reponse"])
        self.assertIn(" · vlan 81 · ttl 63 ", C["P3"]["consultation"]["image"])

    def test_same_connections_at_every_point(self):
        for path, points, port in (("enregistrement", ("P1", "P3", "P4", "P5"), 43160), ("consultation", ("P2", "P3", "P4", "P5"), 53926)):
            seqs = {re.search(r"seq (\d+)", C[p][path]["syn"]).group(1) for p in points}
            self.assertEqual(len(seqs), 1, path)
            self.assertEqual(DATA["ports"][path], port)
            for p in points:
                self.assertTrue(all(f".{port}" in l for l in C[p][path].values()), (path, p))

    def test_excerpts_are_copied_not_invented(self):
        for p, c in C.items():
            raw = (ROOT / c["file"]).read_text(encoding="utf-8")
            pk = {x["time"]: x for x in B.packets(raw)}
            for path in ("enregistrement", "consultation"):
                for line in c.get(path, {}).values():
                    ts = line.split(" · ")[0]
                    self.assertIn(ts, raw, (p, line))
                    self.assertEqual(B.compact(pk[ts]), line)

    def test_nothing_private_is_embedded(self):
        text = B.OUT.read_text(encoding="utf-8")
        for word in ("hamza", "lover", "/home/", "C:\\", "sudo"):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()
