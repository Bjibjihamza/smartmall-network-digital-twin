"""LARGE Phase 1: topology-independent engine (no Mininet, no root, no experiments).

Covers topology validation and inventory, forwarding/loop safety, redundancy-aware
expectations, deterministic probe selection, experiment configuration, the generalised
audit paths, dataset/graph compatibility, and SMALL compatibility of all of them.
"""
import copy
import csv
import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from smartmall import dataset as D  # noqa: E402
from smartmall import experiment as X  # noqa: E402
from smartmall import forwarding as F  # noqa: E402
from smartmall import graph_loader  # noqa: E402
from smartmall import probes as P  # noqa: E402
from smartmall import scenarios as S  # noqa: E402
from smartmall import topology as T  # noqa: E402
from smartmall.audit import audit_experiment  # noqa: E402
from smartmall.paths import resolve  # noqa: E402

SMALL = T.load_topology(ROOT / "topologies" / "small.json")
MEDIUM = T.load_topology(ROOT / "topologies" / "medium.json")
LARGE = T.load_topology(ROOT / "topologies" / "large.json")
# Expected STP steady state under default OVS priorities (root DSW-1); a Phase 2 hypothesis.
LARGE_BLOCKED = ["L2", "L5", "L10", "L15", "L20", "L25", "L30", "L35", "L40"]
LARGE_STP = F.normalize_forwarding(LARGE, {"mode": "stp", "blocked_links": LARGE_BLOCKED})
LARGE_STATIC = F.normalize_forwarding(LARGE, {"mode": "static_tree", "blocked_links": LARGE_BLOCKED})
GENUINE = resolve("data/raw/small_v1/scn_20261125T154614Z_d7cbfa")   # LINK_FAILURE L5 @ 5 Mb/s


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TopologyValidationTests(unittest.TestCase):
    def test_small_inventory(self):
        s = T.validate_spec(SMALL)
        self.assertEqual((s["nodes"], s["switches"], s["hosts"], s["links"], s["interfaces"], s["host_pairs"]),
                         (7, 3, 4, 6, 12, 6))
        self.assertTrue(s["is_tree"])
        self.assertEqual(s["independent_cycles"], 0)
        self.assertEqual(s["redundant_links"], [])
        self.assertEqual(T.mininet_names(SMALL), {"DSW-1": "s1", "SW-ADM": "s2", "SW-COM": "s3", "PC-ADM": "h1",
                                                  "SRV-LOCAL": "h2", "PC-SHOP": "h3", "POS": "h4"})
        self.assertEqual([a for _, a in T.host_addresses(SMALL).values()],
                         ["10.42.0.11/24", "10.42.0.12/24", "10.42.0.13/24", "10.42.0.14/24"])

    @unittest.skipUnless(GENUINE.is_dir(), "genuine SMALL experiment not present")
    def test_small_inventory_matches_recorded_mininet_interfaces(self):
        with (GENUINE / "port_samples.csv").open(newline="", encoding="utf-8") as h:
            rows = [r for r in csv.DictReader(h) if r["window_id"] == "w01" and r["sample_position"] == "before"]
        recorded = [(r["link_id"], r["node_id"], r["peer_node_id"], r["interface_name"]) for r in rows]
        predicted = [(r["link_id"], r["node_id"], r["peer_node_id"], r["interface_name"])
                     for r in T.interface_inventory(SMALL)]
        self.assertEqual(recorded, predicted)

    def test_large_parsed_and_validated(self):
        s = T.validate_spec(LARGE)
        self.assertEqual((s["nodes"], s["switches"], s["hosts"], s["links"], s["interfaces"], s["host_pairs"]),
                         (35, 11, 24, 43, 86, 276))
        self.assertFalse(s["is_tree"])
        self.assertEqual(s["independent_cycles"], 9)
        # Every host access link is critical; every switch-to-switch link is redundant.
        self.assertEqual(len(s["bridge_links"]), 24)
        self.assertEqual(len(s["redundant_links"]), 19)
        inventory = T.interface_inventory(LARGE)
        self.assertEqual(len(inventory), 86)
        self.assertEqual(len({r["interface_name"] for r in inventory}), 86)
        self.assertEqual(len(set(T.mininet_names(LARGE).values())), 35)
        self.assertEqual(T.host_addresses(LARGE)["SRV-MONITOR"][1], "10.42.0.34/24")

    def test_medium_parsed(self):
        s = T.validate_spec(MEDIUM)
        self.assertEqual((s["nodes"], s["links"], s["hosts"], s["independent_cycles"]), (14, 17, 8, 4))

    def test_malformed_topologies_rejected(self):
        def broken(mutate):
            spec = copy.deepcopy(SMALL)
            mutate(spec)
            return spec
        cases = {
            "duplicate node": lambda s: s["nodes"].append(dict(s["nodes"][0])),
            "duplicate link": lambda s: s["links"].append(dict(s["links"][0])),
            "unknown endpoint": lambda s: s["links"][0].update(target="NOPE"),
            "self-loop": lambda s: s["links"][0].update(target="DSW-1"),
            "parallel": lambda s: s["links"].append(dict(s["links"][0], id="L99")),
            "zero bandwidth": lambda s: s["links"][0].update(bandwidth_mbps=0),
            "bandwidth above Mininet limit": lambda s: s["links"][0].update(bandwidth_mbps=10000),
            "negative delay": lambda s: s["links"][0].update(delay_ms=-1),
            "unsupported type": lambda s: s["nodes"][0].update(type="router"),
            "multi-homed host": lambda s: s["links"].append(
                {"id": "L99", "source": "SW-COM", "target": "PC-ADM", "bandwidth_mbps": 100, "delay_ms": 1}),
            "host-to-host": lambda s: s["links"].append(
                {"id": "L99", "source": "POS", "target": "PC-SHOP", "bandwidth_mbps": 100, "delay_ms": 1}),
            "disconnected": lambda s: s["links"].pop(0),
            "missing id": lambda s: s.pop("topology_id"),
        }
        for name, mutate in cases.items():
            with self.subTest(name), self.assertRaises(T.TopologyError):
                T.validate_spec(broken(mutate))

    def test_path_requires_forwarding_tree_on_redundant_topology(self):
        with self.assertRaises(T.PathUndetermined):
            T.path_links(LARGE, "PC-SHOP-01", "SRV-WEB")
        with self.assertRaises(T.PathUndetermined):
            T.path_links(LARGE, "PC-SHOP-01", "SRV-WEB", active_links=[l["id"] for l in LARGE["links"]])
        self.assertEqual(T.path_links(LARGE, "PC-SHOP-01", "SRV-WEB", LARGE_STP["active_links"]),
                         ["L11", "L9", "L1", "L39", "L42"])
        # SMALL behaviour unchanged (unique tree path)
        self.assertEqual(T.path_links(SMALL, "PC-SHOP", "SRV-LOCAL"), ["L5", "L2", "L1", "L4"])


class ForwardingTests(unittest.TestCase):
    def test_small_default_is_tree(self):
        fwd = F.normalize_forwarding(SMALL, None)
        self.assertEqual((fwd["mode"], fwd["path_model"], fwd["switch_mode"]),
                         ("tree", "unique_tree_path", "OVSBridge standalone"))
        F.assert_emulation_safe(SMALL, fwd)

    def test_loops_refused_for_plain_bridges(self):
        for spec in (LARGE, MEDIUM):
            with self.subTest(spec["topology_id"]), self.assertRaises(F.ForwardingError):
                F.normalize_forwarding(spec, None)

    def test_declared_trees(self):
        self.assertEqual(LARGE_STP["path_model"], "declared_spanning_tree_unverified")
        self.assertEqual(len(LARGE_STP["active_links"]), 34)
        self.assertEqual(LARGE_STATIC["path_model"], "static_forwarding_tree")
        self.assertEqual(F.normalize_forwarding(LARGE, "stp")["path_model"], "undetermined")
        for bad in ({"mode": "static_tree"}, {"mode": "stp", "blocked_links": ["L2"]},
                    {"mode": "stp", "blocked_links": ["L99"]}, {"mode": "tree", "blocked_links": ["L2"]},
                    {"mode": "stp", "blocked_links": LARGE_BLOCKED[:-1] + ["L6"]}, {"mode": "ospf"},
                    {"mode": "stp", "priority": 1}):
            with self.subTest(bad), self.assertRaises(F.ForwardingError):
                F.normalize_forwarding(LARGE, bad)

    def test_unvalidated_redundant_modes_are_not_instantiable(self):
        # Phase 1 refused every redundant mode; Phase 2 validated RSTP (tests/test_phase2_forwarding.py)
        for fwd in (LARGE_STP, LARGE_STATIC):
            with self.subTest(fwd["mode"]), self.assertRaises(F.LoopSafetyError):
                F.assert_emulation_safe(LARGE, fwd)
        F.assert_emulation_safe(LARGE, F.normalize_forwarding(LARGE, "rstp"))


class RedundancyExpectationTests(unittest.TestCase):
    def sc(self, ft, target=None, params=None):
        return S.validate_scenario(LARGE, ft, target, params)

    def test_small_expectations_unchanged(self):
        e = S.expected_effects(SMALL, S.validate_scenario(SMALL, "LINK_DELAY", "L5", {"added_delay_ms": 20}))
        self.assertEqual(e["impaired_pairs"], [["PC-ADM", "PC-SHOP"], ["PC-SHOP", "POS"], ["PC-SHOP", "SRV-LOCAL"]])
        self.assertEqual(e["path_model"], "unique_tree_path")
        f = S.flow_affected(SMALL, S.validate_scenario(SMALL, "LINK_FAILURE", "L5"), "PC-SHOP", "SRV-LOCAL")
        self.assertEqual((f["relation"], f["endpoint_isolated"]), ("flow_disconnected", "source"))
        f = S.flow_affected(SMALL, S.validate_scenario(SMALL, "LINK_FAILURE", "L4"), "PC-SHOP", "SRV-LOCAL")
        self.assertEqual(f["endpoint_isolated"], "destination")

    def test_redundant_link_failure_does_not_disconnect(self):
        for fwd in (LARGE_STP, F.normalize_forwarding(LARGE, "stp")):
            e = S.expected_effects(LARGE, self.sc("LINK_FAILURE", "L9"), fwd)
            self.assertEqual(e["disrupted_pairs_failed_phase"], [])
        # Without reconvergence, the active-tree uplink of SW-RETAIL-A isolates its 3 hosts.
        e = S.expected_effects(LARGE, self.sc("LINK_FAILURE", "L9"), LARGE_STATIC)
        self.assertEqual(len(e["disrupted_pairs_failed_phase"]), 3 * 21)

    def test_access_link_failure_isolates_host(self):
        e = S.expected_effects(LARGE, self.sc("LINK_FAILURE", "L11"), LARGE_STP)
        self.assertEqual(len(e["disrupted_pairs_failed_phase"]), 23)
        self.assertTrue(all("PC-SHOP-01" in p for p in e["disrupted_pairs_failed_phase"]))

    def test_distribution_switch_failure_vs_blackhole(self):
        # Power-off is detected by STP and reconverges through DSW-1/DSW-3: nothing disconnected.
        e = S.expected_effects(LARGE, self.sc("NODE_FAILURE", "DSW-2"), LARGE_STP)
        self.assertEqual(e["disrupted_pairs_failed_phase"], [])
        # A silent black hole is not seen by STP: pairs whose active path crosses DSW-2 are lost.
        e = S.expected_effects(LARGE, self.sc("SWITCH_BLACKHOLE", "DSW-2"), LARGE_STP)
        self.assertGreater(len(e["disrupted_pairs_failed_phase"]), 0)
        self.assertIsNone(S.expected_effects(LARGE, self.sc("SWITCH_BLACKHOLE", "DSW-2"),
                                             F.normalize_forwarding(LARGE, "stp"))["disrupted_pairs_failed_phase"])

    def test_degradation_needs_a_path_model(self):
        sc = self.sc("LINK_DELAY", "L39", {"added_delay_ms": 20})
        self.assertIsNone(S.expected_effects(LARGE, sc, F.normalize_forwarding(LARGE, "stp"))["impaired_pairs"])
        impaired = S.expected_effects(LARGE, sc, LARGE_STP)["impaired_pairs"]
        services = {"SRV-DNS", "SRV-MONITOR", "SRV-WEB"}
        self.assertEqual(len(impaired), 3 * 21)
        self.assertTrue(all(len(set(p) & services) == 1 for p in impaired))

    def test_flow_relation_on_redundant_topology(self):
        f = S.flow_affected(LARGE, self.sc("LINK_FAILURE", "L9"), "PC-SHOP-01", "SRV-WEB", LARGE_STP)
        self.assertEqual(f["relation"], "flow_on_failed_path")
        f = S.flow_affected(LARGE, self.sc("LINK_FAILURE", "L9"), "PC-SHOP-01", "SRV-WEB",
                            F.normalize_forwarding(LARGE, "stp"))
        self.assertEqual(f["relation"], "flow_path_undetermined")
        f = S.flow_affected(LARGE, self.sc("LINK_FAILURE", "L11"), "PC-SHOP-01", "SRV-WEB", LARGE_STP)
        self.assertEqual((f["relation"], f["endpoint_isolated"]), ("flow_disconnected", "source"))


class ProbeSelectionTests(unittest.TestCase):
    def test_small_keeps_all_pairs(self):
        pairs, desc = P.select_probe_pairs(SMALL)
        self.assertEqual(pairs, T.host_pairs(SMALL))
        self.assertEqual(desc["n_pairs"], 6)

    def test_access_coverage_is_deterministic_and_covering(self):
        a, desc = P.select_probe_pairs(LARGE, "access_coverage")
        b, _ = P.select_probe_pairs(copy.deepcopy(LARGE), {"policy": "access_coverage"})
        self.assertEqual(a, b)
        self.assertEqual(len(a), 36)                          # 28 inter-switch + 8 intra-switch
        self.assertEqual(desc["n_all_host_pairs"], 276)
        self.assertEqual(a, sorted(a))
        self.assertTrue(all(x < y for x, y in a))
        groups = {h: T.access_switch(LARGE, h) for h in T.hosts(LARGE)}
        covered = {frozenset((groups[x], groups[y])) for x, y in a}
        access = set(groups.values())
        self.assertTrue(all(frozenset(p) in covered for p in __import__("itertools").combinations(access, 2)))
        self.assertTrue(all(frozenset((g,)) in covered for g in access))
        cov = P.coverage(LARGE, a, LARGE_STP["active_links"])
        self.assertEqual(cov["hosts_unprobed"], [])
        # DSW-3 has no host below it in the declared tree, so L3 carries no host-to-host traffic.
        self.assertEqual(cov["uncovered_links"], ["L3"])

    def test_explicit_pairs_validated(self):
        pairs, _ = P.select_probe_pairs(LARGE, {"policy": "explicit", "pairs": [["SRV-WEB", "PC-SHOP-01"]]})
        self.assertEqual(pairs, [("PC-SHOP-01", "SRV-WEB")])
        for bad in ([["SRV-WEB", "DSW-1"]], [["SRV-WEB", "SRV-WEB"]], [["SRV-WEB", "POS-01"], ["POS-01", "SRV-WEB"]],
                    [], [["SRV-WEB"]]):
            with self.subTest(bad), self.assertRaises(P.ProbeError):
                P.select_probe_pairs(LARGE, {"policy": "explicit", "pairs": bad})
        with self.assertRaises(P.ProbeError):
            P.select_probe_pairs(LARGE, {"policy": "random"})


class ExperimentPlanTests(unittest.TestCase):
    def test_small_default_plan(self):
        plan = X.build_plan(SMALL, "LINK_FAILURE", "L2", load_mbps=5)
        self.assertEqual(plan["protocol_version"], "small_scenario_v2")
        self.assertEqual((plan["flow_source"], plan["flow_target"]), ("PC-SHOP", "SRV-LOCAL"))
        self.assertEqual(plan["inventory"], {"interfaces": 12, "probe_pairs": 6, "windows": 9, "icmp_rows": 54,
                                             "port_sample_rows": 216, "port_delta_rows": 108})
        self.assertTrue(plan["emulation_ready"]["ready"])
        self.assertEqual(X.build_plan(SMALL, "NONE", probe_policy="access_coverage")["protocol_version"], "scenario_v3")

    def test_large_plan_prepared_but_not_instantiable(self):
        plan = X.build_plan(LARGE, "LINK_FAILURE", "L9", load_mbps=5, flow_source="PC-SHOP-01",
                            flow_target="SRV-WEB", probe_policy="access_coverage",
                            forwarding={"mode": "stp", "blocked_links": LARGE_BLOCKED})
        self.assertEqual(plan["protocol_version"], "scenario_v3")
        self.assertEqual(plan["inventory"]["interfaces"], 86)
        self.assertEqual(plan["inventory"]["icmp_rows"], 9 * 36)
        self.assertFalse(plan["emulation_ready"]["ready"])

    def test_invalid_inputs_rejected_against_selected_topology(self):
        stp = {"mode": "stp", "blocked_links": LARGE_BLOCKED}
        cases = [
            dict(fault_type="LINK_FAILURE", target="L44", forwarding=stp),              # no such link
            dict(fault_type="SWITCH_BLACKHOLE", target="PC-SHOP-01", forwarding=stp),   # host, not switch
            dict(fault_type="NODE_FAILURE", target="PC-SHOP", forwarding=stp),          # SMALL name
            dict(fault_type="NONE", load_mbps=5, forwarding=stp),                       # load without flow
            dict(fault_type="NONE", flow_source="PC-SHOP-01", flow_target="DSW-1", forwarding=stp),
            dict(fault_type="NONE", flow_source="SRV-WEB", flow_target="SRV-WEB", forwarding=stp),
            dict(fault_type="NONE", flow_source="SRV-WEB", forwarding=stp),
            dict(fault_type="NONE"),                                                    # loops, no policy
            dict(fault_type="NONE", forwarding=stp, protocol={"rounds": 3, "transient_grace_windows": 3}),
            dict(fault_type="NONE", forwarding=stp, protocol={"unknown": 1}),
        ]
        for kwargs in cases:
            with self.subTest(kwargs), self.assertRaises(X.ConfigError):
                X.build_plan(LARGE, **kwargs)
        with self.assertRaises(X.ConfigError):
            X.build_plan(SMALL, "LINK_FAILURE", "L9")

    def test_parse_pairs(self):
        self.assertEqual(X.parse_pairs("PC-SHOP-01~SRV-WEB, POS-01~NVR-01"),
                         [["PC-SHOP-01", "SRV-WEB"], ["POS-01", "NVR-01"]])
        with self.assertRaises(X.ConfigError):
            X.parse_pairs("PC-SHOP-01-SRV-WEB")


class CampaignTests(unittest.TestCase):
    campaign = load_script("run_small_scenario_campaign")

    def test_small_runner_commands_carry_no_new_options(self):
        config = json.loads((ROOT / "configs" / "small_stageC_full.json").read_text(encoding="utf-8"))
        runs = self.campaign.expand_plan(config, SMALL)
        self.assertEqual(len(runs), 36)
        for run in runs:
            cmd = self.campaign.runner_cmd(run, "CID", config)
            for flag in ("--topology", "--probe-policy", "--forwarding", "--flow-source"):
                self.assertNotIn(flag, cmd)
            self.assertEqual(run["plan"]["protocol_version"], "small_scenario_v2")

    def test_large_dryrun_config(self):
        config = json.loads((ROOT / "configs" / "large_phase1_dryrun.json").read_text(encoding="utf-8"))
        runs = self.campaign.expand_plan(config, LARGE)
        self.assertEqual(len(runs), 16)
        self.assertTrue(all(not r["plan"]["emulation_ready"]["ready"] for r in runs))
        cmd = self.campaign.runner_cmd(runs[0], "CID", config)
        self.assertIn("--topology", cmd)
        self.assertIn("L2,L5,L10,L15,L20,L25,L30,L35,L40", cmd)

    def test_unknown_campaign_key_rejected(self):
        with self.assertRaises(X.ConfigError):
            self.campaign.expand_plan({"seed": 1, "scenarios": [], "topolgy": "x"}, SMALL)


@unittest.skipUnless(GENUINE.is_dir(), "genuine SMALL experiment not present")
class GeneralizedAuditTests(unittest.TestCase):
    """The genuine SMALL run re-labelled as written by the generalised runner."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.exp = self.tmp / GENUINE.name
        shutil.copytree(GENUINE, self.exp)
        self.edit_incident(lambda gt: gt["protocol"].update(
            probe_policy={"policy": "all_pairs"}, transient_grace_windows=0,
            forwarding={"mode": "tree", "blocked_links": [], "path_model": "unique_tree_path"}))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def edit_incident(self, mutate):
        path = self.exp / "incident.json"
        gt = json.loads(path.read_text(encoding="utf-8"))
        mutate(gt)
        path.write_text(json.dumps(gt), encoding="utf-8")

    def check(self, res, name):
        return next(c for c in res["checks"] if c["check"] == name)["pass"]

    def test_generalized_incident_passes_with_new_checks(self):
        res = audit_experiment(self.exp)
        self.assertTrue(res["passed"], res["failed_checks"])
        for name in ("icmp_pairs_match_probe_policy", "expectations_determined",
                     "interface_inventory_matches_topology"):
            self.assertTrue(self.check(res, name), name)

    def test_legacy_incident_has_no_new_checks(self):
        res = audit_experiment(GENUINE)
        names = {c["check"] for c in res["checks"]}
        self.assertFalse(names & {"icmp_pairs_match_probe_policy", "expectations_determined",
                                  "interface_inventory_matches_topology"})

    def test_undetermined_expectation_fails(self):
        self.edit_incident(lambda gt: gt["expected"].update(disrupted_pairs_failed_phase=None))
        res = audit_experiment(self.exp)
        self.assertFalse(res["passed"])
        self.assertIn("expectations_determined", res["failed_checks"])

    def test_probe_rows_must_match_policy(self):
        self.edit_incident(lambda gt: gt["protocol"].update(probe_pairs=gt["protocol"]["probe_pairs"][:5]))
        res = audit_experiment(self.exp)
        self.assertIn("icmp_pairs_match_probe_policy", res["failed_checks"])
        self.assertIn("icmp_row_count", res["failed_checks"])

    def test_reconvergence_grace(self):
        # Pretend the topology were redundant: no pair is expected to stay disconnected.
        self.edit_incident(lambda gt: gt["expected"].update(disrupted_pairs_failed_phase=[]))
        strict = audit_experiment(self.exp)
        self.assertFalse(self.check(strict, "connectivity_signature_matches_expectation"))
        self.edit_incident(lambda gt: gt["protocol"].update(transient_grace_windows=1))
        one = audit_experiment(self.exp)            # windows w05, w06 still disconnected -> FAIL
        self.assertFalse(self.check(one, "connectivity_signature_matches_expectation"))
        self.edit_incident(lambda gt: gt["protocol"].update(transient_grace_windows=3))
        allw = audit_experiment(self.exp)
        self.assertTrue(self.check(allw, "connectivity_signature_matches_expectation"))
        self.assertEqual(sorted(allw["transient_unreachable_pairs"]), ["w04", "w05", "w06"])
        self.assertTrue(any("reconvergence grace" in w for w in allw["warnings"]))


class DatasetGraphCompatibilityTests(unittest.TestCase):
    def test_graph_schema_large(self):
        schema = D.graph_schema(LARGE, [("PC-SHOP-01", "SRV-WEB")])
        self.assertEqual((len(schema["nodes"]), len(schema["edges"])), (35, 43))
        self.assertIn("PC-SHOP-01->SRV-WEB", schema["flow_features_from"])
        for e in schema["edges"]:
            self.assertEqual(schema["nodes"][e["source_index"]]["node_id"], e["source"])
            self.assertEqual(schema["nodes"][e["target_index"]]["node_id"], e["target"])

    def test_small_graph_schema_text_unchanged(self):
        committed = json.loads((ROOT / "data" / "processed" / "small_dataset_v2" / "graph_schema.json")
                               .read_text(encoding="utf-8"))
        self.assertEqual(D.graph_schema(SMALL, [("PC-SHOP", "SRV-LOCAL"), (None, None)]), committed)

    def test_graph_loader_on_large_shaped_dataset(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "graph_schema.json").write_text(json.dumps(D.graph_schema(LARGE)), encoding="utf-8")
            intf = [{"experiment_id": "e1", "window_id": "w01", "link_id": r["link_id"], "node_id": r["node_id"],
                     "peer_node_id": r["peer_node_id"], "rx_mbps": "1.0", "tx_mbps": "2.0"}
                    for r in T.interface_inventory(LARGE)]
            pairs, _ = P.select_probe_pairs(LARGE, "access_coverage")
            pair_rows = [{"experiment_id": "e1", "window_id": "w01", "source_node_id": a, "target_node_id": b,
                          "reachable": "1", "route_unreachable": "0", "rtt_avg_ms": "4.0", "loss_pct": "0"}
                         for a, b in pairs]
            D.write_csv(tmp / "interface_window.csv", D.INTF_FIELDS, intf)
            D.write_csv(tmp / "pair_window.csv", D.PAIR_FIELDS, pair_rows)
            snaps = list(graph_loader.load_snapshots(tmp))
            self.assertEqual(len(snaps), 1)
            snap = snaps[0]
            self.assertEqual((len(snap["x_node"]), len(snap["x_edge"])), (35, 43))
            self.assertEqual(len(snap["x_edge"][0]), 2 * len(graph_loader.EDGE_FEATURES))
            self.assertEqual(len(snap["edge_index"][0]), 43)
            hosts = set(T.hosts(LARGE))
            for node_id, mask in zip(snap["node_ids"], snap["node_mask"]):
                self.assertEqual(mask[0], int(node_id in hosts))   # every host probed, switches never
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


try:
    import mininet.topo  # noqa: F401
    HAVE_MININET = True
except ImportError:
    HAVE_MININET = False


@unittest.skipUnless(HAVE_MININET, "Mininet not installed (runs in WSL)")
class EmulationTopoTests(unittest.TestCase):
    """Builds Mininet Topo DESCRIPTIONS only; no network, namespace or bridge is created."""

    def test_topo_matches_topology_inventory(self):
        from smartmall.emulation import SmartMallSmall, SmartMallTopo
        self.assertIs(SmartMallSmall, SmartMallTopo)
        for spec in (SMALL, MEDIUM, LARGE):
            with self.subTest(spec["topology_id"]):
                t = SmartMallTopo(spec=spec)
                self.assertEqual(sorted(t.switches()), sorted(n for n in T.mininet_names(spec).values()
                                                              if n.startswith("s")))
                self.assertEqual(len(t.links()), len(spec["links"]))
                predicted = {(r["node_name"], r["interface_name"]) for r in T.interface_inventory(spec)}
                actual = set()
                for a, b, info in t.links(withInfo=True):
                    actual.add((info["node1"], f"{info['node1']}-eth{info['port1']}"))
                    actual.add((info["node2"], f"{info['node2']}-eth{info['port2']}"))
                self.assertEqual(actual, predicted)
                names = T.mininet_names(spec)
                by_ends = {frozenset((names[l["source"]], names[l["target"]])): l for l in spec["links"]}
                for a, b, info in t.links(withInfo=True):
                    link = by_ends[frozenset((info["node1"], info["node2"]))]
                    self.assertEqual(info["bw"], float(link["bandwidth_mbps"]))
                    self.assertEqual(info["delay"], f"{float(link['delay_ms']):g}ms")

    def test_build_network_refuses_loops_before_creating_anything(self):
        from smartmall.emulation import build_network
        with self.assertRaises(F.LoopSafetyError):
            build_network(LARGE, LARGE_STP)
        with self.assertRaises(F.ForwardingError):
            build_network(LARGE, None)


if __name__ == "__main__":
    unittest.main()
