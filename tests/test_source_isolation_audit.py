"""traffic_failed_phase_explained for a source-isolated flow: both supported iperf3 behaviours
(3.9 aborts with "Network is unreachable"; 3.22.1 keeps running and transmits nothing) and the
false positives the equivalent rule must reject. Timing mirrors the VMware tranche-1 run
scn_20261201T201045Z_e43af3 (0.5 s sender intervals, injection 14.4 s after first data)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from smartmall import audit as A  # noqa: E402

BASE = 1000.0                                   # alignment base (first data)
INJ_CALL, INJ, REST = BASE + 14.413, BASE + 14.419, BASE + 28.126
FAILED = [(BASE + 15.701, BASE + 19.827), (BASE + 19.836, BASE + 23.956), (BASE + 23.968, BASE + 28.105)]
OFFERED, BYTES_PER_HALF_S = 5, 312_500


def client_report(rates=None, n=74, error=None):
    """iperf3 client JSON: n intervals of 0.5 s; rates(t_mid) -> bytes."""
    rates = rates or (lambda t: BYTES_PER_HALF_S if BASE + t < INJ else 0)
    ivs = []
    for k in range(n):
        b = int(rates(k * 0.5 + 0.25))
        ivs.append({"sum": {"start": k * 0.5, "end": (k + 1) * 0.5, "bytes": b, "packets": b // 1200}})
    return {"intervals": ivs, **({"error": error} if error else {})}


def scenario(rc=0, stderr="", nic=(0.003, 0.036, 0.10)):
    seg1 = {"segment_id": "seg1", "offered_mbps": OFFERED, "duration_s": 37, "client_rc": rc,
            "client_stderr_tail": stderr, "client_error": None, "alignment_base_unix": BASE,
            "first_data_unix": BASE, "client_launch_unix": BASE - 0.07, "client_exit_unix": BASE + 37.0}
    seg2 = dict(seg1, segment_id="seg2", client_rc=0, client_stderr_tail="")
    gt = {"traffic": {"offered_mbps": OFFERED, "payload_bytes": 1200, "segments": [seg1, seg2],
                      "flow_relation": {"relation": "flow_disconnected", "endpoint_isolated": "source"}},
          "protocol": {"forwarding": {"mode": "rstp"}},
          "injected_at_unix": INJ, "inject_call_started_unix": INJ_CALL, "restored_at_unix": REST}
    windows = [{"window_id": f"w0{i + 4}", "phase": "failed", "start_unix": s, "end_unix": e}
               for i, (s, e) in enumerate(FAILED)]
    traffic = [{"window_id": w["window_id"], "phase": "failed", "dst_nic_rx_mbps": n,
                "receiver_mbps": 0.0, "receiver_coverage": 1.0, "receiver_alignment_reliable": 1,
                "flow_active_s": 4.1, "client_alive_at_window_end": True}
               for w, n in zip(windows, nic)]
    return gt, windows, traffic


def rule(report, **kw):
    """Full traffic_failed_phase_explained verdict with the client report written to a folder."""
    gt, windows, traffic = scenario(**kw)
    with tempfile.TemporaryDirectory() as tmp:
        if report is not None:
            (Path(tmp) / "traffic").mkdir()
            (Path(tmp) / "traffic" / "iperf3_client_seg1.json").write_text(json.dumps(report))
        checks = A.Checks()
        A._check_traffic(checks, gt, traffic, windows, 3, tmp)
    item = next(c for c in checks.items if c["check"] == "traffic_failed_phase_explained")
    return item["pass"], item["detail"]


class SupportedBehaviourTests(unittest.TestCase):
    def test_iperf3_39_abort_on_unreachable_passes_unchanged(self):
        ok, detail = rule(None, rc=1, stderr="iperf3: error - unable to write to stream socket: Network is unreachable\n")
        self.assertTrue(ok, detail)
        self.assertNotIn("sender reports zero", detail)          # legacy path decides alone

    def test_iperf3_39_network_down_message_passes(self):
        self.assertTrue(rule(None, rc=1, stderr="Network is down")[0])

    def test_iperf3_322_zero_transmission_passes(self):
        ok, detail = rule(client_report())
        self.assertTrue(ok, detail)
        self.assertIn("failed-phase intervals at 0 bytes", detail)

    def test_injection_interval_may_carry_pre_injection_traffic(self):
        # the interval containing the injection (14.0-14.5 s) still carries most of its 0.5 s of data
        rep = client_report(lambda t: BYTES_PER_HALF_S * (0.88 if 14.0 < t < 14.5 else 1) if BASE + t < INJ + 0.1 else 0)
        self.assertGreater(rep["intervals"][28]["sum"]["bytes"], 0)
        self.assertTrue(rule(rep)[0])

    def test_restore_interval_may_carry_post_restore_traffic(self):
        rep = client_report(lambda t: BYTES_PER_HALF_S if BASE + t < INJ or BASE + t > REST - 0.2 else 0)
        self.assertTrue(rule(rep)[0])

    def test_real_run_timing_matches_the_failed_windows(self):
        gt, windows, _ = scenario()
        ok, detail = A.sender_observed_isolation(client_report(), gt["traffic"]["segments"][0], gt, windows, 0.5)
        self.assertTrue(ok, detail)
        self.assertIn("27 pre-injection intervals sending", detail)


class FalsePositiveTests(unittest.TestCase):
    def assertRejected(self, report, reason, **kw):
        ok, detail = rule(report, **kw)
        self.assertFalse(ok, detail)
        self.assertIn(reason, detail)

    def test_traffic_inside_the_failed_phase_rejected(self):
        # one interval entirely inside the failed phase (20.0-20.5 s) still transmits
        self.assertRejected(client_report(lambda t: BYTES_PER_HALF_S if BASE + t < INJ or 20 < t < 20.5 else 0),
                            "sender transmitted inside the failed phase (1/")

    def test_traffic_in_the_settle_gap_before_the_first_failed_window_rejected(self):
        self.assertRejected(client_report(lambda t: BYTES_PER_HALF_S if BASE + t < INJ or 15.0 < t < 15.5 else 0),
                            "sender transmitted inside the failed phase")

    def test_packets_without_bytes_rejected(self):
        rep = client_report()
        rep["intervals"][40]["sum"]["packets"] = 3
        self.assertRejected(rep, "sender transmitted inside the failed phase")

    def test_sender_never_transmitting_rejected(self):
        self.assertRejected(client_report(lambda t: 0), "sender not transmitting before the injection")

    def test_sender_reports_ending_before_the_failed_windows_end_rejected(self):
        self.assertRejected(client_report(n=50), "sender intervals do not cover the failed windows")

    def test_gap_in_sender_intervals_rejected(self):
        rep = client_report()
        del rep["intervals"][40]
        self.assertRejected(rep, "sender intervals do not cover the failed windows")

    def test_missing_or_errored_client_report_rejected(self):
        self.assertRejected(None, "no usable client report")
        self.assertRejected(client_report(error="unable to send"), "no usable client report")

    def test_nonzero_exit_without_unreachable_message_rejected(self):
        self.assertRejected(client_report(), "client rc=1", rc=1, stderr="iperf3: error - control socket closed")

    def test_destination_nic_traffic_still_fails_on_either_path(self):
        self.assertFalse(rule(client_report(), nic=(0.003, 0.30, 0.10))[0])      # 0.30 >= 5% of 5 Mb/s
        self.assertFalse(rule(None, rc=1, stderr="Network is unreachable", nic=(0.3, 0.0, 0.0))[0])

    def test_rule_does_not_apply_when_the_destination_is_isolated(self):
        gt, windows, traffic = scenario(rc=0)
        gt["traffic"]["flow_relation"]["endpoint_isolated"] = "destination"
        checks = A.Checks()
        A._check_traffic(checks, gt, traffic, windows, 3, None)
        item = next(c for c in checks.items if c["check"] == "traffic_failed_phase_explained")
        self.assertTrue(item["pass"], item["detail"])
        self.assertNotIn("sender", item["detail"])


if __name__ == "__main__":
    unittest.main()
