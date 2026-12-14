"""DT-06: the camera of the continuous live collector does not stop by itself; campaign essais are unchanged."""
import importlib.util
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def _campaign():
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("campaign_dt06", SCRIPTS / "enterprise_campaign.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class LiveCamera(unittest.TestCase):
    def test_campaign_bound_kept_and_live_unbounded(self):
        E = _campaign()
        self.assertEqual(E.camera_images(None), 4000)                  # campaign protocol unchanged
        hours = E.camera_images(lambda *a: None) * E.IT.IMAGE_INTERVAL_S / 3600
        self.assertGreater(hours, 24 * 30)                              # a live session never reaches it

    def test_camera_started_with_the_mode_bound(self):
        src = (SCRIPTS / "enterprise_campaign.py").read_text(encoding="utf-8")
        self.assertIn("CAM.CAMERA, camera_images(live),", src)
        self.assertNotIn("CAM.CAMERA, 4000,", src)


if __name__ == "__main__":
    unittest.main()
