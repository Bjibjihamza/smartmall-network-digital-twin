"""Recount of the archived SMALL, MEDIUM and LARGE campaigns (scripts/review_archived_campaigns.py)."""
import importlib.util
import json
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("review", REPO / "scripts" / "review_archived_campaigns.py")
review = importlib.util.module_from_spec(spec)
spec.loader.exec_module(review)

TOPO = {"topology_id": "t", "nodes": [
    {"id": "D1", "type": "switch", "layer": "distribution"},
    {"id": "D2", "type": "switch", "layer": "distribution"},
    {"id": "A1", "type": "switch", "layer": "access", "zone": "retail"},
    {"id": "H1", "type": "host", "zone": "retail"},
    {"id": "H2", "type": "host", "zone": "retail"}],
    "links": [{"id": "L1", "source": "D1", "target": "D2"},
              {"id": "L2", "source": "D1", "target": "A1"},
              {"id": "L3", "source": "D2", "target": "A1"},
              {"id": "L4", "source": "A1", "target": "H1"},
              {"id": "L5", "source": "A1", "target": "H2"}]}


def exp(eid, fam, target, key, rep="1", cid="c1", proto="v2"):
    return {"experiment_id": eid, "fault_family": fam, "fault_target": target, "scenario_key": key,
            "repetition": rep, "campaign_id": cid, "protocol_version": proto, "probe_mode": "concurrent",
            "offered_mbps": "5"}


def win(eid, wid, active, fam="NONE", cat="none"):
    return {"experiment_id": eid, "window_id": wid, "fault_active": "1" if active else "0",
            "phase": "failed" if active else "healthy", "fault_category": cat if active else "none",
            "fault_family": fam}


class Candidates(unittest.TestCase):
    def test_roles_blocked_root_and_zones(self):
        c = {x["id"]: x for x in review.candidates(TOPO, blocked=("L3",), root="D1")}
        self.assertEqual(len(c), 10)
        self.assertEqual(c["D1"]["role"], "distribution_switch_root")
        self.assertEqual(c["D2"]["role"], "distribution_switch")
        self.assertEqual(c["L1"]["role"], "inter_distribution")
        self.assertEqual(c["L2"]["role"], "uplink")
        self.assertEqual(c["L3"]["role"], "uplink_blocked")
        self.assertEqual((c["L4"]["role"], c["L4"]["zone"]), ("access_link", "retail"))
        self.assertEqual(c["L2"]["zone"], "retail")
        self.assertEqual(c["H1"]["kind"], "host")


class Recount(unittest.TestCase):
    def setUp(self):
        self.cands = review.candidates(TOPO)
        self.ex = [exp("e1", "LINK_FAILURE", "L2", "LINK_FAILURE|L2||load=5", "1"),
                   exp("e2", "LINK_FAILURE", "L2", "LINK_FAILURE|L2||load=5", "2"),
                   exp("e3", "NODE_FAILURE", "H1", "NODE_FAILURE|H1||load=5", "1", cid="c2"),
                   exp("e4", "NONE", "", "NONE|-||load=5", "1", cid="c2")]
        self.lab = []
        for e in self.ex:
            act = e["fault_family"] != "NONE"
            self.lab += [win(e["experiment_id"], "w01", False),
                         win(e["experiment_id"], "w04", act, e["fault_family"], "failure")]

    def test_counts(self):
        r = review.recount(self.ex, self.lab, self.cands)
        self.assertEqual((r["accepted_runs"], r["fault_runs"], r["control_runs"]), (4, 3, 1))
        self.assertEqual((r["conditions"], r["fault_conditions"]), (3, 2))
        self.assertEqual(r["runs_per_condition"], {1: 2, 2: 1})
        self.assertEqual((r["windows"], r["active_windows"]), (8, 3))
        self.assertEqual((r["candidate_targets"], r["faulted_targets"]), (10, 2))
        self.assertEqual(r["by_kind"]["link"], {"candidates": 5, "faulted": 1, "fault_runs": 2,
                                                "active_windows": 2, "targets": ["L2"]})
        self.assertEqual(r["by_role"]["host"]["faulted"], 1)
        self.assertEqual(r["by_fault_family"]["LINK_FAILURE"]["conditions"], 1)

    def test_one_campaign_only_sees_its_windows(self):
        r = review.recount([e for e in self.ex if e["campaign_id"] == "c2"], self.lab, self.cands)
        self.assertEqual((r["accepted_runs"], r["windows"], r["active_windows"]), (2, 4, 1))

    def test_protocols_with_the_same_scenario_key_are_two_conditions(self):
        ex = [exp("a", "LINK_FAILURE", "L2", "k", proto="v1"), exp("b", "LINK_FAILURE", "L2", "k", proto="v2")]
        self.assertEqual(review.recount(ex, [], self.cands)["conditions"], 2)

    def test_unknown_target_is_reported(self):
        ex = [exp("a", "LINK_FAILURE", "L99", "k")]
        self.assertEqual(review.recount(ex, [], self.cands)["unknown_targets"], ["L99"])

    def test_measured_visibility_counts_active_windows_only(self):
        ev = [{"experiment_id": e, "pred_obs_G1": "probe_invisible", "undetectable_G1": "1",
               "undetectable_G1G2": "1", "n_pair_G1": "2", "n_device_G1": "2", "n_device_G1G2": "2",
               "n_perfect_G1G2": "1"} for e in ("e1", "e2", "e3")]
        se = [{"experiment_id": "e1", "window_id": "w01", "observable_marginal": "0", "pps_silenced_interfaces": "0"},
              {"experiment_id": "e1", "window_id": "w04", "observable_marginal": "0", "pps_silenced_interfaces": "2"},
              {"experiment_id": "e3", "window_id": "w04", "observable_marginal": "1", "pps_silenced_interfaces": "0"}]
        o = review.recount(self.ex, self.lab, self.cands, ev, se)["observability"]
        self.assertEqual((o["measured_active_windows"], o["measured_undetected_windows_G1G2"]), (2, 1))
        self.assertEqual(o["measured_undetected_with_silenced_interface"], 1)
        self.assertEqual(o["predicted_undetectable_G1G2_conditions"],
                         {"LINK_FAILURE|L2||load=5": 2, "NODE_FAILURE|H1||load=5": 1})
        self.assertEqual(o["ambiguous_active_windows"]["n_device_G1G2"], 3)


class Design(unittest.TestCase):
    def test_study_family_keys_match_scenario_keys(self):
        cfg = {"scenarios": [
            {"fault_type": "NONE", "loads_mbps": [0]},
            {"fault_type": "LINK_BANDWIDTH", "target": "L42", "loads_mbps": [5],
             "params": {"queue_pkts": 100, "bw_mbps": 50}, "condition": {"family": "capacity_not_binding"}}]}
        self.assertEqual(review.study_families(cfg),
                         {"LINK_BANDWIDTH|L42|bw_mbps=50,queue_pkts=100|load=5": "capacity_not_binding"})
        self.assertEqual(review.designed_conditions(cfg)["conditions"], 2)


def tag_available() -> bool:
    return subprocess.run(["git", "rev-parse", "--verify", "--quiet", review.TAG + "^{commit}"], cwd=REPO,
                          capture_output=True).returncode == 0


@unittest.skipUnless(tag_available(), "archive tag not fetched (git fetch --tags)")
class OnTheArchive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.summary = review.build(review.TagReader())

    def test_headline_figures(self):
        s, l = self.summary["campaigns"]["SMALL"], self.summary["campaigns"]["LARGE"]
        self.assertEqual((s["candidate_targets"], s["dataset"]["faulted_targets"]), (13, 13))
        self.assertEqual((s["dataset"]["accepted_runs"], s["dataset"]["windows"], s["dataset"]["active_windows"]),
                         (165, 1431, 450))
        self.assertEqual((l["candidate_targets"], l["dataset"]["faulted_targets"]), (78, 22))
        self.assertEqual((l["dataset"]["accepted_runs"], l["dataset"]["windows"], l["dataset"]["active_windows"]),
                         (225, 2025, 540))
        self.assertEqual(l["excluded_runs"]["count"], 47)
        self.assertEqual(l["dataset"]["observability"]["ambiguous_active_windows"]["n_device_G1G2"], 255)
        self.assertFalse(self.summary["campaigns"]["MEDIUM"]["emulated"])

    def test_committed_summary_is_up_to_date(self):
        committed = json.loads((review.OUT / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(committed, json.loads(json.dumps(self.summary, ensure_ascii=False)))


if __name__ == "__main__":
    unittest.main()
