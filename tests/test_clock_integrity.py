"""LARGE Phase 4C: clock integrity of measurement windows (smartmall.clockcheck), its audit
check, and compatibility with incidents recorded before clock records existed."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from smartmall import clockcheck as CK  # noqa: E402
from smartmall.audit import audit_experiment  # noqa: E402

SMOKE = ROOT / "data" / "validation" / "large_phase2_runner_smoke"
NONE_RUN = SMOKE / "scn_20261128T202136Z_3570bf"


def trip(real, mono, raw):
    return {"real": real, "mono": mono, "raw": raw}


def win(wid, d_real, d_mono, d_raw, t=1000.0):
    return {"window_id": wid, "timing": {"clock": {"start": trip(t, 50.0, 40.0),
                                                   "end": trip(t + d_real, 50.0 + d_mono, 40.0 + d_raw)}}}


class ClockCheckTests(unittest.TestCase):
    def test_triplet_and_interval(self):
        a = CK.triplet()
        b = CK.triplet()
        iv = CK.interval(a, b)
        self.assertGreaterEqual(iv["mono_s"], 0)
        self.assertLess(abs(iv["step_s"]), 0.05)

    def test_triplet_retries_preempted_read(self):
        """A pre-emption inside the read bracket must not become a fake realtime step."""
        from unittest import mock
        seq = iter([10.0, 10.006, 20.0, 20.0001])          # first bracket 6 ms (pre-empted), then 0.1 ms
        with mock.patch.object(CK.time, "monotonic", lambda: next(seq)):
            t = CK.triplet()
        self.assertLessEqual(t["span"], CK.READ_SPAN_MAX_S)
        self.assertAlmostEqual(t["mono"], 20.00005, places=5)

    def test_clean_windows_pass(self):
        ok, detail = CK.assess_windows([win("w01", 4.30, 4.30, 4.3001), win("w02", 4.25, 4.2501, 4.25)])
        self.assertTrue(ok, detail)

    def test_normal_ntp_slew_passes(self):
        # 500 ppm slewing (the NTP maximum) is legitimate
        ok, _ = CK.assess_windows([win("w01", 4.3, 4.3 * 1.0005, 4.3)])
        self.assertTrue(ok)

    def test_realtime_step_fails(self):
        # attempt 1: realtime stepped back ~0.68 s inside a window
        ok, detail = CK.assess_windows([win("w01", 4.3, 4.3, 4.3), win("w02", 3.62, 4.30, 4.30)])
        self.assertFalse(ok)
        self.assertIn("w02", detail)
        self.assertIn("realtime step", detail)

    def test_small_step_within_tolerance(self):
        ok, _ = CK.assess_windows([win("w01", 4.304, 4.300, 4.300)])
        self.assertTrue(ok)

    def test_disciplined_rate_far_from_raw_fails(self):
        # measured on 2026-11-30: monotonic +2 % vs raw while timesync and hv_utils disagreed
        ok, detail = CK.assess_windows([win("w01", 4.3 * 1.02, 4.3 * 1.02, 4.3)])
        self.assertFalse(ok)
        self.assertIn("monotonic rate", detail)

    def test_missing_raw_is_not_trusted(self):
        w = win("w01", 4.3, 4.3, 4.3)
        w["timing"]["clock"]["start"]["raw"] = None
        ok, detail = CK.assess_windows([w])
        self.assertFalse(ok)
        self.assertIn("no raw clock", detail)

    def test_without_records_not_applicable(self):
        ok, _ = CK.assess_windows([{"window_id": "w01", "timing": {}}])
        self.assertIsNone(ok)


@unittest.skipUnless(NONE_RUN.is_dir(), "Phase 2 smoke runs not present")
class ClockAuditTests(unittest.TestCase):
    def _audit_with(self, mutate):
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / NONE_RUN.name
            shutil.copytree(NONE_RUN, dst)
            gt = json.loads((dst / "incident.json").read_text(encoding="utf-8"))
            mutate(gt)
            (dst / "incident.json").write_text(json.dumps(gt), encoding="utf-8")
            return audit_experiment(dst)

    def test_old_incident_unchanged(self):
        """Incidents recorded before Phase 4C have no clock records: no new check, same verdict."""
        res = audit_experiment(NONE_RUN)
        self.assertNotIn("clock_integrity", {c["check"] for c in res["checks"]})
        self.assertTrue(res["passed"])

    def _add_clock(self, gt, step_window=None, rate=1.0):
        for w in gt["windows"]:
            d = w["end_unix"] - w["start_unix"]
            d_mono = d - (0.6 if w["window_id"] == step_window else 0.0)
            w["timing"]["clock"] = {"start": trip(w["start_unix"], 100.0, 90.0),
                                    "end": trip(w["end_unix"], 100.0 + d_mono, 90.0 + d_mono / rate)}

    def test_consistent_clock_passes(self):
        res = self._audit_with(lambda gt: self._add_clock(gt))
        chk = {c["check"]: c for c in res["checks"]}
        self.assertTrue(chk["clock_integrity"]["pass"], chk["clock_integrity"]["detail"])
        self.assertTrue(res["passed"])

    def test_step_rejects_experiment(self):
        res = self._audit_with(lambda gt: self._add_clock(gt, step_window="w05"))
        self.assertFalse(res["passed"])
        self.assertIn("clock_integrity", res["failed_checks"])

    def test_bad_rate_rejects_experiment(self):
        res = self._audit_with(lambda gt: self._add_clock(gt, rate=1.02))
        self.assertIn("clock_integrity", res["failed_checks"])


if __name__ == "__main__":
    unittest.main()
