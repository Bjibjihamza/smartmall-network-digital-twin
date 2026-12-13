"""DT-03: the emulated perimeter shown by the viewer comes from the VM topology and stays out of the diagnostic."""
from __future__ import annotations

import importlib.util
import shutil
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@unittest.skipUnless(shutil.which("node"), "Node.js is needed to read viewer/enterprise/inventory.js")
class Perimeter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.B = _load("build_perimeter_dt03")
        cls.P = cls.B.perimeter()

    def test_the_generated_file_is_up_to_date(self):
        self.assertEqual(self.B.main(["--check"]), 0)

    def test_every_emulated_node_and_cable_is_built_by_the_vm(self):
        IT = _load("enterprise_integrated_trial")
        built = set(IT.NS) | set(IT.BR)
        cables = {c for *_, c in IT.VETH if c}
        self.assertTrue(set(self.P["noeuds"]) <= built)
        for link in self.P["liens"]:
            self.assertTrue(link in cables or link.startswith("LOC-") or link.startswith("WIFI-"), link)
            if link.startswith("WIFI-"):                     # DT-04: the veth of a Wi-Fi test client to its access point
                ap = {"GUEST-1": "AP-GUEST-A", "STAFF-1": "AP-STAFF"}[link[5:]]
                self.assertTrue(any(v[1] == ("ns", IT.NS[link[5:]]) and v[3][:2] == ("br", IT.BR[ap]) for v in IT.VETH), link)
        self.assertEqual(sorted(self.P["clients"]), ["GUEST-1", "STAFF-1"])
        self.assertFalse(set(self.P["noeuds"]) & set(self.P["absents_de_la_vm"]))

    def test_the_diagnostic_and_its_servers_never_read_the_perimeter(self):
        for f in ("diagnostic_6_4.py", "replay_server_7_1.py", "live_server_7_2.py", "enterprise_diagnostic_inputs.py"):
            self.assertNotIn("perimeter", (SCRIPTS / f).read_text(encoding="utf-8").lower(), f)


if __name__ == "__main__":
    unittest.main()
