"""Environment checker version and service identity tests without system access."""
import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("check_environment", ROOT / "scripts" / "check_environment.py")
E = importlib.util.module_from_spec(spec)
spec.loader.exec_module(E)


class VersionTests(unittest.TestCase):
    def test_ubuntu_reference_versions_match(self):
        self.assertTrue(E.version_matches("2.17.12-0ubuntu0.22.04.1", "2.17"))
        self.assertTrue(E.version_matches("3.9-1+deb11u1ubuntu0.1", "3.9"))
        self.assertTrue(E.version_matches("3:20211215-1ubuntu0.1", "20211215"))
        self.assertTrue(E.version_matches("5.15.0-1ubuntu2.2", "5.15"))

    def test_arch_versions_differ_from_reference(self):
        # versions in Arch's official repositories on 2026-11-30
        self.assertFalse(E.version_matches("4.0.0-2", "2.17"))
        self.assertFalse(E.version_matches("3.22.1-1", "3.9"))
        self.assertFalse(E.version_matches("7.3.0-1", "5.15"))
        self.assertFalse(E.version_matches("20250605-1", "20211215"))

    def test_no_false_prefix_match(self):
        self.assertFalse(E.version_matches("2.170-1", "2.17"))
        self.assertFalse(E.version_matches("3.90-1", "3.9"))
        self.assertFalse(E.version_matches(None, "3.9"))

    def test_reference_pinned(self):
        self.assertEqual(E.REFERENCE["openvswitch"], "2.17")
        self.assertEqual(E.REFERENCE["iperf3"], "3.9")
        self.assertEqual(E.REFERENCE["python"], "3.10")
        self.assertEqual(E.REFERENCE["mininet"], "2.3.0")

    def test_mininet_runtime_tools_required(self):
        for tool in ("mnexec", "ifconfig", "route", "killall"):
            self.assertIn(tool, E.COMMANDS)


class ActiveServiceTests(unittest.TestCase):
    def test_active_chrony_aliases_count_once(self):
        responses = [(0, "active"), (0, "chrony.service"),
                     (0, "active"), (0, "chrony.service"), (3, "inactive")]
        with patch.object(E, "sh", side_effect=responses):
            self.assertEqual(E.active_service_ids(["chrony", "chronyd", "ntp"]), {"chrony.service"})

    def test_distinct_active_services_are_preserved(self):
        responses = [(0, "active"), (0, "chrony.service"),
                     (0, "active"), (0, "systemd-timesyncd.service")]
        with patch.object(E, "sh", side_effect=responses):
            self.assertEqual(E.active_service_ids(["chrony", "systemd-timesyncd"]),
                             {"chrony.service", "systemd-timesyncd.service"})

    def test_failed_identity_lookup_keeps_active_service(self):
        with patch.object(E, "sh", side_effect=[(0, "active"), (1, "lookup failed")]):
            self.assertEqual(E.active_service_ids(["chronyd"]), {"chronyd.service"})


if __name__ == "__main__":
    unittest.main()
