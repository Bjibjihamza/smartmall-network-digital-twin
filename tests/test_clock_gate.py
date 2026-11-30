"""Portable clock gate (scripts/check_clock.py): NTP arithmetic, reference elapsed time and the
verdict. The thresholds must stay those validated on WSL2 (no relaxation by the port)."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

spec = importlib.util.spec_from_file_location("check_clock", ROOT / "scripts" / "check_clock.py")
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)


def summary(**kw):
    base = {"raw_vs_host": 0.0, "mono_vs_host": 0.0001, "reference_uncertainty": 0.00001,
            "realtime_steps": 0, "max_abs_step_s": 0.0, "max_abs_window_mono_vs_host": 0.001,
            "flow_rate_dev_unloaded": [-0.001, 0.001]}
    base.update(kw)
    return base


class ThresholdTests(unittest.TestCase):
    def test_thresholds_unchanged(self):
        from smartmall import clockcheck as CK
        self.assertEqual((G.HOST_RATE_TOL, G.WINDOW_TOL, G.FLOW_TOL), (0.001, 0.002, 0.005))
        self.assertEqual((CK.STEP_TOL_S, CK.RATE_TOL), (0.005, 0.002))


class NTPArithmeticTests(unittest.TestCase):
    def test_theta_symmetric_path(self):
        # server 10 s ahead, 20 ms each way, 1 ms server processing
        theta, delay = G.ntp_theta(100.000, 110.020, 110.021, 100.041)
        self.assertAlmostEqual(theta, 10.0, places=6)
        self.assertAlmostEqual(delay, 0.040, places=6)

    def test_elapsed_uses_median_server_and_raw(self):
        h0 = {"raw": 1000.0, "rtt": 0.04, "per_server": {"a": {"theta": 5.0}, "b": {"theta": 7.0}, "c": {"theta": 9.0}}}
        # RAW ran 300 s; servers say 300.03, 300.03 and 300.50 (an outlier) -> median 300.03
        h1 = {"raw": 1300.0, "rtt": 0.06, "per_server": {"a": {"theta": 5.03}, "b": {"theta": 7.03}, "c": {"theta": 9.5}}}
        d, unc = G.NTPReference.elapsed(h0, h1)
        self.assertAlmostEqual(d, 300.03, places=6)
        self.assertAlmostEqual(unc, 0.05, places=6)

    def test_elapsed_needs_two_common_servers(self):
        h0 = {"raw": 0, "rtt": 0, "per_server": {"a": {"theta": 0}, "b": {"theta": 0}}}
        h1 = {"raw": 1, "rtt": 0, "per_server": {"a": {"theta": 0}, "c": {"theta": 0}}}
        with self.assertRaises(RuntimeError):
            G.NTPReference.elapsed(h0, h1)

    @unittest.skipUnless(G.RAW is not None, "CLOCK_MONOTONIC_RAW is Linux-only")
    def test_ntp_mode_times_windows_on_raw(self):
        ref = G.NTPReference(["x", "y"])
        self.assertFalse(ref.per_window)
        r = G.window_reference_reader(ref)()
        self.assertEqual(r["rtt"], 0.0)


class VerdictTests(unittest.TestCase):
    def test_clean_pass(self):
        self.assertEqual(G.evaluate(summary()), [])

    def test_step_fails(self):
        self.assertTrue(G.evaluate(summary(realtime_steps=1, max_abs_step_s=0.0069)))

    def test_rate_fails_and_uncertainty_is_added(self):
        self.assertTrue(G.evaluate(summary(mono_vs_host=0.0012)))
        # 0.09 % measured with a 0.02 % uncertain reference cannot be shown to be within 0.1 %
        self.assertTrue(G.evaluate(summary(mono_vs_host=0.0009, reference_uncertainty=0.0002)))
        self.assertEqual(G.evaluate(summary(mono_vs_host=0.0005, reference_uncertainty=0.0002)), [])

    def test_unusable_reference(self):
        self.assertTrue(any("too uncertain" in f for f in G.evaluate(summary(reference_uncertainty=0.0006))))

    def test_window_and_flow(self):
        self.assertTrue(G.evaluate(summary(max_abs_window_mono_vs_host=0.0021)))
        self.assertTrue(G.evaluate(summary(flow_rate_dev_unloaded=[-0.006, 0.0])))


if __name__ == "__main__":
    unittest.main()
