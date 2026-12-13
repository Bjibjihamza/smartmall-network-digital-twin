"""DT-06: viewer/enterprise/model_targets.js is generated from the frozen manifest and up to date."""
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


class ModelTargets(unittest.TestCase):
    def test_generated_file_is_up_to_date(self):
        r = subprocess.run([sys.executable, "-X", "utf8", str(REPO / "scripts" / "build_model_targets.py"), "--check"],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
