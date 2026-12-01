"""LARGE Phase 2: loop-safe RSTP emulation, forwarding-state parsing, batched telemetry.

Pure tests run anywhere (no Mininet, no root). The fixtures tests/fixtures/rstp_show_large_*.txt
are real ``ovs-appctl rstp/show`` outputs captured on LARGE (OVS 2.17.12) during the Phase 2
validation: converged start-up tree, active uplink L9 down, and DSW-2 black-holed.
The EmulationRSTPTests class runs only where Mininet is installed (WSL) and never starts a network.
"""
import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from smartmall import collector as C  # noqa: E402
from smartmall import experiment as X  # noqa: E402
from smartmall import forwarding as F  # noqa: E402
from smartmall import l2safety as L2  # noqa: E402
from smartmall import topology as T  # noqa: E402
from smartmall.audit import audit_experiment  # noqa: E402
from smartmall.paths import resolve  # noqa: E402

FIX = ROOT / "tests" / "fixtures"
SMALL = T.load_topology(ROOT / "topologies" / "small.json")
LARGE = T.load_topology(ROOT / "topologies" / "large.json")
PRIORITIES = {"DSW-1": 4096, "DSW-2": 8192}
MEASURED_BLOCKED = ["L2", "L5", "L10", "L15", "L20", "L25", "L30", "L35", "L40"]
GENUINE = resolve("data/raw/small_v1/scn_20261125T154614Z_d7cbfa")   # LINK_FAILURE L5 @ 5 Mb/s


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rstp_fixture(name):
    return L2.parse_rstp_show((FIX / name).read_text(encoding="utf-8"))


class RSTPConfigurationTests(unittest.TestCase):
    def test_deterministic_bridge_settings(self):
        cfg, root = L2.bridge_config(LARGE, PRIORITIES)
        self.assertEqual(root, "DSW-1")
        self.assertEqual(cfg["DSW-1"], {"mininet_name": "s1", "priority": 4096, "address": "02:00:00:00:00:01"})
        self.assertEqual(cfg["DSW-2"]["priority"], 8192)
        self.assertEqual(cfg["SW-SERVICES"], {"mininet_name": "s11", "priority": 32768,
                                              "address": "02:00:00:00:00:0b"})
        self.assertEqual(len({c["address"] for c in cfg.values()}), 11)   # unique system IDs
        # without priorities the lowest system ID (first switch in file order) wins
        self.assertEqual(L2.bridge_config(LARGE)[1], "DSW-1")
        self.assertEqual(L2.bridge_config(LARGE, {"DSW-3": 0})[1], "DSW-3")

    def test_priority_validation(self):
        for bad in ({"DSW-1": 5000}, {"DSW-1": 65536}, {"DSW-1": -4096}, {"NOPE": 4096}, {"DSW-1": True},
                    {"PC-SHOP-01": 4096}):
            with self.subTest(bad), self.assertRaises(ValueError):
                L2.validate_priorities(LARGE, bad)

    def test_port_settings(self):
        ports = L2.port_config(LARGE)
        self.assertEqual(len(ports), 62)                                    # switch-side interfaces
        edge = sorted(p["link_id"] for p in ports.values() if p["admin_edge"])
        self.assertEqual(len(edge), 24)                                     # one per host
        self.assertTrue(all(not p["auto_edge"] for p in ports.values()))
        self.assertEqual(ports["s1-eth1"], {"link_id": "L1", "node_id": "DSW-1", "admin_edge": False,
                                            "auto_edge": False, "path_cost": 20000})
        self.assertEqual({p["path_cost"] for p in ports.values() if p["admin_edge"]}, {200000})
        self.assertEqual(L2.path_cost(1000), 20000)
        self.assertEqual(L2.path_cost(100), 200000)
        self.assertEqual(L2.path_cost(10000), 2000)
        with self.assertRaises(ValueError):
            L2.path_cost(0)


class ForwardingPolicyTests(unittest.TestCase):
    def test_rstp_policy(self):
        fwd = F.normalize_forwarding(LARGE, {"mode": "rstp", "bridge_priorities": PRIORITIES,
                                             "blocked_links": MEASURED_BLOCKED})
        self.assertEqual(fwd["path_model"], "declared_spanning_tree")
        self.assertTrue(fwd["runtime_tree_check"])
        self.assertEqual(fwd["expected_root"], "DSW-1")
        self.assertEqual(fwd["bridge_priorities"], PRIORITIES)
        self.assertTrue(fwd["emulation_supported"])
        F.assert_emulation_safe(LARGE, fwd)                                 # loops OK with RSTP
        undecl = F.normalize_forwarding(LARGE, "rstp")
        self.assertEqual(undecl["path_model"], "undetermined")
        self.assertFalse(undecl["runtime_tree_check"])

    def test_only_tree_and_rstp_are_instantiable(self):
        for policy in ({"mode": "stp", "blocked_links": MEASURED_BLOCKED},
                       {"mode": "static_tree", "blocked_links": MEASURED_BLOCKED}):
            fwd = F.normalize_forwarding(LARGE, policy)
            with self.subTest(policy["mode"]), self.assertRaises(F.LoopSafetyError):
                F.assert_emulation_safe(LARGE, fwd)
        with self.assertRaises(F.ForwardingError):
            F.normalize_forwarding(LARGE, None)                            # plain bridges on loops
        F.assert_emulation_safe(SMALL, F.normalize_forwarding(SMALL, None))
        F.assert_emulation_safe(SMALL, F.normalize_forwarding(SMALL, "rstp"))

    def test_bad_priorities(self):
        with self.assertRaises(F.ForwardingError):
            F.normalize_forwarding(LARGE, {"mode": "stp", "bridge_priorities": PRIORITIES})
        with self.assertRaises(F.ForwardingError):
            F.normalize_forwarding(LARGE, {"mode": "rstp", "bridge_priorities": {"DSW-1": 100}})

    def test_small_tree_descriptor_unchanged(self):
        fwd = F.normalize_forwarding(SMALL, None)
        self.assertEqual((fwd["mode"], fwd["path_model"], fwd["switch_mode"]),
                         ("tree", "unique_tree_path", "OVSBridge standalone"))
        self.assertNotIn("bridge_priorities", fwd)

    def test_large_rstp_plan_is_ready(self):
        plan = X.build_plan(LARGE, "LINK_FAILURE", "L9", load_mbps=5, flow_source="PC-SHOP-01",
                            flow_target="SRV-WEB", probe_policy="access_coverage",
                            forwarding={"mode": "rstp", "bridge_priorities": PRIORITIES,
                                        "blocked_links": MEASURED_BLOCKED})
        self.assertTrue(plan["emulation_ready"]["ready"], plan["emulation_ready"])
        self.assertIsNone(plan["expectation_undetermined"])
        # detected failure on an active uplink with a standby: nobody stays disconnected
        self.assertEqual(plan["expected"]["disrupted_pairs_failed_phase"], [])
        bh = X.build_plan(LARGE, "SWITCH_BLACKHOLE", "DSW-2", probe_policy="access_coverage",
                          forwarding={"mode": "rstp", "bridge_priorities": PRIORITIES,
                                      "blocked_links": MEASURED_BLOCKED})
        self.assertTrue(bh["expected"]["disrupted_pairs_failed_phase"])     # measured: no reconvergence
        plain = X.build_plan(LARGE, "SWITCH_BLACKHOLE", "DSW-2", probe_policy="access_coverage", forwarding="rstp")
        self.assertFalse(plain["emulation_ready"]["ready"])   # black hole stays on the tree: undeclared -> undetermined


class RSTPStateParsingTests(unittest.TestCase):
    def test_converged_large_tree(self):
        parsed = rstp_fixture("rstp_show_large_converged.txt")
        self.assertEqual(len(parsed), 11)
        self.assertTrue(parsed["s1"]["is_root"])
        self.assertEqual(parsed["s1"]["bridge"]["priority"], 4096)
        self.assertEqual(parsed["s2"]["root"]["system_id"], "02:00:00:00:00:01")
        self.assertEqual(sum(len(b["ports"]) for b in parsed.values()), 62)
        obs = L2.observe_tree(LARGE, parsed)
        self.assertTrue(obs["stable"])
        self.assertEqual(obs["root_bridges"], ["DSW-1"])
        self.assertEqual(obs["blocked_links"], MEASURED_BLOCKED)
        self.assertEqual(len(obs["active_links"]), 34)
        self.assertEqual(obs["down_links"], [])
        self.assertEqual(len(obs["components"]), 1)
        self.assertTrue(obs["spanning_tree"])
        cmp = L2.compare_trees(LARGE, obs, MEASURED_BLOCKED, "DSW-1")
        self.assertTrue(cmp["root_matches"] and cmp["active_set_matches"])
        # every blocked link: Alternate/Discarding on one end, Designated/Forwarding on the other
        for lid in obs["blocked_links"]:
            roles = sorted(f"{e['role']}/{e['state']}" for e in obs["links"][lid]["ends"].values())
            self.assertEqual(roles, ["Alternate/Discarding", "Designated/Forwarding"], lid)

    def test_link_down_tree(self):
        obs = L2.observe_tree(LARGE, rstp_fixture("rstp_show_large_L9_down.txt"))
        self.assertEqual(obs["down_links"], ["L9"])
        self.assertNotIn("L10", obs["blocked_links"])                       # standby took over
        self.assertIn("L10", obs["active_links"])
        self.assertTrue(obs["stable"])
        # a down link is not "blocked": the physical component count stays 1 over active links
        self.assertEqual(len(obs["components"]), 1)

    def test_blackhole_is_invisible_to_rstp(self):
        converged = L2.observe_tree(LARGE, rstp_fixture("rstp_show_large_converged.txt"))
        bh = L2.observe_tree(LARGE, rstp_fixture("rstp_show_large_blackhole_DSW2.txt"))
        self.assertEqual(L2.tree_signature(bh), L2.tree_signature(converged))

    def test_transitional_and_missing_states_are_not_stable(self):
        text = (FIX / "rstp_show_large_converged.txt").read_text(encoding="utf-8")
        learning = text.replace("s5-eth1    Root       Forwarding", "s5-eth1    Root       Learning  ", 1)
        obs = L2.observe_tree(LARGE, L2.parse_rstp_show(learning))
        self.assertFalse(obs["stable"])
        self.assertIn("L9", obs["transitional_links"])
        parsed = L2.parse_rstp_show(text)
        del parsed["s7"]
        obs = L2.observe_tree(LARGE, parsed)
        self.assertFalse(obs["stable"])
        self.assertEqual(obs["bridges_missing"], ["SW-PAYMENT"])
        two_roots = L2.parse_rstp_show(text)
        two_roots["s2"]["is_root"] = True
        self.assertFalse(L2.observe_tree(LARGE, two_roots)["stable"])

    def test_format_drift_raises(self):
        text = (FIX / "rstp_show_large_converged.txt").read_text(encoding="utf-8")
        with self.assertRaises(ValueError):
            L2.parse_rstp_show(text.replace("Designated Forwarding 20000    128.7", "Designated ??? 1", 1))

    def test_storm_check(self):
        prev = {"a": (100, 100), "b": (0, 0)}
        cur = {"a": (100 + 40000, 120), "b": (10, 10), "c": (5, 5)}
        self.assertEqual(L2.storm_check(prev, cur, 1.0, 30000), [("a", 40000.0, 20.0)])
        self.assertEqual(L2.storm_check(prev, cur, 2.0, 30000), [])
        self.assertEqual(L2.storm_check(prev, cur, 0, 30000), [])

    def test_fdb_path_walk(self):
        text = ("  port  VLAN  MAC                Age\n"
                "     3     0  aa:aa:aa:aa:aa:02    1\n"
                "     1     0  aa:aa:aa:aa:aa:01    2\n"
                " LOCAL     0  02:00:00:00:00:01    5\n")
        table = L2.parse_fdb_show(text)
        self.assertEqual(table, {"aa:aa:aa:aa:aa:02": 3, "aa:aa:aa:aa:aa:01": 1, "02:00:00:00:00:01": "LOCAL"})
        # SMALL: PC-SHOP (h3, on SW-COM s3) -> SRV-LOCAL (h2, on SW-ADM s2): L5, L2, L1, L4
        macs = {"PC-SHOP": "aa:aa:aa:aa:aa:03", "SRV-LOCAL": "aa:aa:aa:aa:aa:02"}
        inv = T.interface_inventory(SMALL)
        ofp = {}
        for i, p in enumerate(inv):
            if p["node_name"].startswith("s"):
                ofp.setdefault(p["node_name"], {})[100 + i] = p["interface_name"]   # arbitrary ofports
        def port(br, link):
            return next(k for k, v in ofp[br].items()
                        if next(q for q in inv if q["interface_name"] == v)["link_id"] == link)
        fdb = {"s3": {macs["SRV-LOCAL"]: port("s3", "L2")}, "s1": {macs["SRV-LOCAL"]: port("s1", "L1")},
               "s2": {macs["SRV-LOCAL"]: port("s2", "L4")}}
        walk = L2.fdb_path(SMALL, fdb, macs, "PC-SHOP", "SRV-LOCAL", ofp)
        self.assertEqual(walk, {"links": ["L5", "L2", "L1", "L4"], "complete": True, "reason": None})
        self.assertEqual(walk["links"], T.path_links(SMALL, "PC-SHOP", "SRV-LOCAL"))
        del fdb["s1"]
        self.assertFalse(L2.fdb_path(SMALL, fdb, macs, "PC-SHOP", "SRV-LOCAL", ofp)["complete"])


class BatchedCollectorTests(unittest.TestCase):
    def link_json(self, names):
        rows = []
        for i, n in enumerate(names):
            rows.append({"ifname": n, "flags": ["BROADCAST", "MULTICAST", "UP", "LOWER_UP"], "operstate": "UP",
                         "stats64": {"rx": {"bytes": 1000 + i, "packets": 10 + i, "errors": 0, "dropped": 1},
                                     "tx": {"bytes": 2000 + i, "packets": 20 + i, "errors": 0, "dropped": 0}}})
        rows.append({"ifname": "lo", "flags": ["LOOPBACK", "UP"], "operstate": "UNKNOWN",
                     "stats64": {"rx": {"bytes": 0, "packets": 0, "errors": 0, "dropped": 0},
                                 "tx": {"bytes": 0, "packets": 0, "errors": 0, "dropped": 0}}})
        return json.dumps(rows)

    def output(self, key, names, drop=None):
        q = (FIX / "tc_qdisc_baseline.txt").read_text(encoding="utf-8")
        c = (FIX / "tc_class_baseline.txt").read_text(encoding="utf-8")
        lines = [f"{C.MARK} G {key} 100.000", f"{C.MARK} L {key} 100.001", self.link_json(names),
                 f"{C.MARK} LE {key} 100.002"]
        for i, n in enumerate(names):
            if n == drop:
                continue
            lines += [f"{C.MARK} Q {n} 100.0{10 + i}", q.rstrip("\n"), f"{C.MARK} C {n} 100.0{50 + i}", c.rstrip("\n")]
        lines.append(f"{C.MARK} E {key} 100.200")
        return "\n".join(lines) + "\n"

    def test_script_runs_the_legacy_commands(self):
        script = C.group_script("root", ["s1-eth1", "s1-eth2"])
        self.assertIn("ip -j -s link show\n", script)
        self.assertIn("tc -s qdisc show dev s1-eth1\n", script)
        self.assertIn("tc class show dev s1-eth2\n", script)
        self.assertEqual(script.count("$EPOCHREALTIME"), 3 + 2 * 2 + 1)      # G L LE, Q C per dev, E
        self.assertEqual(C.group_command(None, "x"), ["bash", "-c", "x"])
        self.assertEqual(C.group_command(4242, "x"), ["nsenter", "-t", "4242", "-n", "bash", "-c", "x"])

    def test_parse_matches_legacy_fields(self):
        names = ["s1-eth1", "s1-eth2"]
        ports, tcs, timing = C.parse_group_output(self.output("root", names), names)
        self.assertEqual(set(ports), set(names))
        self.assertEqual(ports["s1-eth2"], {"sample_unix": 100.001, "admin_up": 1, "carrier": 1, "operstate": "UP",
                                            "rx_bytes": 1001, "rx_packets": 11, "rx_errors": 0, "rx_dropped": 1,
                                            "tx_bytes": 2001, "tx_packets": 21, "tx_errors": 0, "tx_dropped": 0})
        t = tcs["s1-eth1"]
        self.assertEqual((t["cfg_rate_mbps"], t["cfg_delay_ms"], t["cfg_loss_pct"], t["cfg_limit_pkts"]),
                         (100.0, 1.0, None, 1000))
        self.assertEqual(t["sample_unix"], 100.010)
        self.assertEqual((t["htb_sent_pkts"], t["netem_sent_pkts"]), (12, 12))
        self.assertEqual(timing, {"group_start_unix": 100.0, "link_sample_unix": 100.001,
                                  "link_sample_end_unix": 100.002, "group_end_unix": 100.2})

    def test_incomplete_output_raises(self):
        names = ["s1-eth1", "s1-eth2"]
        with self.assertRaises(RuntimeError):
            C.parse_group_output(self.output("root", names, drop="s1-eth2"), names)
        with self.assertRaises(RuntimeError):
            C.parse_group_output(self.output("root", names)[:-30], names)          # no end marker
        with self.assertRaises(RuntimeError):
            C.parse_group_output(self.output("root", ["s1-eth1"]), ["s1-eth1", "s9-eth9"])

    def test_json_batch_preserves_units_counters_and_query_timestamp(self):
        name = "s1-eth1"
        qdisc = [
            {"kind": "htb", "packets": 21, "drops": 2, "overlimits": 8},
            {"kind": "netem", "packets": 19, "drops": 1, "qlen": 3, "options": {
                "delay": {"delay": 0.02}, "loss-random": {"loss": 0.05}, "limit": 100}},
        ]
        out = "\n".join([
            f"{C.MARK} G root 100", f"{C.MARK} L root 101", self.link_json([name]),
            f"{C.MARK} LE root 102", f"{C.MARK} Q {name} 103", json.dumps(qdisc),
            f"{C.MARK} C {name} 104", '[{"class":"htb","rate":1250000}]', f"{C.MARK} E root 105",
        ])
        _, tc, _ = C.parse_group_output(out, [name], tc_batch=True)
        self.assertEqual(tc[name], {
            "sample_unix": 103, "cfg_rate_mbps": 10, "cfg_delay_ms": 20, "cfg_loss_pct": 5,
            "cfg_limit_pkts": 100, "htb_sent_pkts": 21, "htb_dropped": 2, "htb_overlimits": 8,
            "netem_sent_pkts": 19, "netem_dropped": 1, "netem_backlog_pkts": 3,
        })
        with self.assertRaises(RuntimeError):
            C.parse_group_output(out.replace(json.dumps(qdisc), "{"), [name], tc_batch=True)

    def test_split_groups_deterministic(self):
        groups = [(f"g{i}", None, []) for i in range(25)]
        chunks = C.split_groups(groups, 8)
        self.assertEqual(len(chunks), 8)
        self.assertEqual(sorted(g for c in chunks for g in c), sorted(groups))
        self.assertEqual(chunks, C.split_groups(groups, 8))
        self.assertEqual(len(C.split_groups(groups[:3], 8)), 3)

    def test_window_timing_and_overrun(self):
        ok = C.window_timing(0.0, 0.3, 0.8, 4.0, 4.3, 4.0)
        self.assertFalse(ok["overrun"])
        self.assertEqual((ok["before_collect_s"], ok["probes_s"], ok["after_collect_s"], ok["total_s"]),
                         (0.3, 0.5, 0.3, 4.3))
        late = C.window_timing(0.0, 1.5, 4.6, 4.6, 5.0, 4.0)     # probes ran past the window end
        self.assertTrue(late["overrun"])
        self.assertAlmostEqual(late["after_start_lateness_s"], 0.6)
        self.assertFalse(C.window_timing(0.0, 0.3, 0.8, 4.15, 4.4, 4.0)["overrun"])   # within 5 % tolerance


class RunnerOptionTests(unittest.TestCase):
    runner = load_script("run_small_scenario")
    campaign = load_script("run_small_scenario_campaign")

    def args(self, *argv):
        return self.runner.build_parser().parse_args(list(argv))

    def test_priorities_and_telemetry_mode(self):
        self.assertEqual(self.runner.parse_priorities("DSW-1=4096, DSW-2=8192"), PRIORITIES)
        with self.assertRaises(X.ConfigError):
            self.runner.parse_priorities("DSW-1:4096")
        small = self.args("--fault-type", "NONE")
        plan = self.runner.plan_from_args(SMALL, small)
        self.assertEqual(self.runner.telemetry_mode(small, plan), "legacy")
        large = self.args("--topology", "topologies/large.json", "--fault-type", "LINK_FAILURE", "--target", "L9",
                          "--forwarding", "rstp", "--bridge-priorities", "DSW-1=4096,DSW-2=8192",
                          "--blocked-links", ",".join(MEASURED_BLOCKED), "--probe-policy", "access_coverage")
        lplan = self.runner.plan_from_args(LARGE, large)
        self.assertEqual(self.runner.telemetry_mode(large, lplan), "batched")
        self.assertTrue(lplan["emulation_ready"]["ready"])
        self.assertEqual(lplan["forwarding"]["bridge_priorities"], PRIORITIES)

    def test_campaign_passes_rstp_options(self):
        config = json.loads((ROOT / "configs" / "large_phase2_smoke.json").read_text(encoding="utf-8"))
        runs = self.campaign.expand_plan(config, LARGE)
        self.assertTrue(all(r["plan"]["emulation_ready"]["ready"] for r in runs))
        cmd = self.campaign.runner_cmd(runs[0], "CID", config)
        self.assertEqual(cmd[cmd.index("--forwarding") + 1], "rstp")
        self.assertEqual(cmd[cmd.index("--bridge-priorities") + 1], "DSW-1=4096,DSW-2=8192")
        self.assertEqual(cmd[cmd.index("--blocked-links") + 1], ",".join(MEASURED_BLOCKED))

    def test_small_campaign_commands_unchanged(self):
        config = json.loads((ROOT / "configs" / "small_stageC_full.json").read_text(encoding="utf-8"))
        for run in self.campaign.expand_plan(config, SMALL):
            cmd = self.campaign.runner_cmd(run, "CID", config)
            self.assertNotIn("--bridge-priorities", cmd)
            self.assertNotIn("--telemetry", cmd)


class FastPingParserTests(unittest.TestCase):
    validator = load_script("validate_large_forwarding")

    def test_outages_and_sender_stall(self):
        lines = [f"[100.{i:03d}] 64 bytes from 10.42.0.34: icmp_seq={i} ttl=64 time=10.1 ms" for i in range(1, 6)]
        lines += ["[100.070] no answer yet for icmp_seq=6", "[100.080] no answer yet for icmp_seq=7"]
        lines += ["[100.090] 64 bytes from 10.42.0.34: icmp_seq=8 ttl=64 time=10.0 ms",
                  "[106.000] 64 bytes from 10.42.0.34: icmp_seq=10 ttl=64 time=10.0 ms"]
        r = self.validator.parse_fast_ping("\n".join(lines), 0.01)
        self.assertEqual((r["sent"], r["received"], r["lost"]), (10, 7, 3))
        first, second = r["outages"]
        self.assertEqual((first["first_lost_seq"], first["last_lost_seq"], first["lost"]), (6, 7, 2))
        self.assertAlmostEqual(first["reply_gap_s"], 0.085, places=3)
        self.assertFalse(first["sender_stall_suspected"])
        self.assertEqual(second["lost"], 1)
        self.assertTrue(second["sender_stall_suspected"])                   # 1 lost probe, 5.9 s gap


@unittest.skipUnless(GENUINE.is_dir(), "genuine SMALL experiment not present")
class Phase2AuditTests(unittest.TestCase):
    """The genuine SMALL run, re-labelled as written by the Phase 2 runner."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.exp = self.tmp / GENUINE.name
        shutil.copytree(GENUINE, self.exp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def edit(self, mutate):
        path = self.exp / "incident.json"
        gt = json.loads(path.read_text(encoding="utf-8"))
        mutate(gt)
        path.write_text(json.dumps(gt), encoding="utf-8")

    def names(self, res):
        return {c["check"] for c in res["checks"]}

    def test_overrun_check_only_with_timing(self):
        self.assertNotIn("no_sampling_overrun", self.names(audit_experiment(GENUINE)))

        def add_timing(gt, late_window=None):
            for w in gt["windows"]:
                w["timing"] = {"overrun": w["window_id"] == late_window}
        self.edit(add_timing)
        res = audit_experiment(self.exp)
        self.assertTrue(res["passed"], res["failed_checks"])
        self.assertIn("no_sampling_overrun", self.names(res))
        self.edit(lambda gt: add_timing(gt, "w05"))
        res = audit_experiment(self.exp)
        self.assertIn("no_sampling_overrun", res["failed_checks"])

    def test_rstp_checks(self):
        def as_rstp(gt, matches=True, restored=True, tripped=None):
            gt["protocol"]["forwarding"] = {"mode": "rstp", "blocked_links": [], "path_model": "unique_tree_path"}
            gt["bringup"] = {"tree_check": {"matches": matches}}
            gt["recovery"]["rstp"] = {"restored_to_startup_tree": restored}
            gt["cleanup"]["storm_guard"] = {"tripped": tripped}
        self.edit(as_rstp)
        res = audit_experiment(self.exp)
        self.assertTrue(res["passed"], res["failed_checks"])
        self.edit(lambda gt: as_rstp(gt, matches=False, restored=False, tripped={"violations": []}))
        res = audit_experiment(self.exp)
        for name in ("rstp_startup_tree_matches_declared", "rstp_tree_restored_before_recovered_phase",
                     "storm_guard_never_tripped"):
            self.assertIn(name, res["failed_checks"])

    def test_cleanup_rejects_an_ovs_restart_even_with_no_bridges(self):
        self.edit(lambda gt: gt["cleanup"].update(
            resources_after_stop={"clean": True, "ovs_daemon_unchanged": False}))
        self.assertIn("cleanup_resources_and_ovs_health", audit_experiment(self.exp)["failed_checks"])


try:
    import mininet  # noqa: F401
    HAVE_MININET = True
except ImportError:
    HAVE_MININET = False


@unittest.skipUnless(HAVE_MININET, "Mininet not installed (runs in WSL)")
class EmulationRSTPTests(unittest.TestCase):
    """RSTP options are part of the bridge-creating transaction (no network is started)."""

    def fake_bridge(self, cls, name):
        br = cls.__new__(cls)
        br.name, br.dpid, br.failMode, br.inband = name, "0000000000000001", "standalone", False
        br.datapath, br.protocols, br.stp = "kernel", None, False
        br.isOldOVS = lambda: False
        br.ports = {}
        return br

    def test_bridge_and_port_options(self):
        from smartmall import emulation as E
        fwd = F.normalize_forwarding(LARGE, {"mode": "rstp", "bridge_priorities": PRIORITIES})
        cls = E.make_rstp_bridge_class(LARGE, fwd)
        br = self.fake_bridge(cls, "s2")
        opts = br.bridgeOpts()
        for piece in ("fail_mode=standalone", "stp_enable=false", "rstp_enable=true",
                      "other_config:rstp-priority=8192", "other_config:rstp-address=02:00:00:00:00:02"):
            self.assertIn(piece, opts)

        class FakeIntf(str):
            pass
        intf = FakeIntf("s2-eth1")
        from mininet.node import OVSSwitch
        base = OVSSwitch.intfOpts
        try:
            OVSSwitch.intfOpts = lambda self, i: ""          # isolate the RSTP part
            port = br.intfOpts(intf)
        finally:
            OVSSwitch.intfOpts = base
        self.assertEqual(port, " -- set Port s2-eth1 other_config:rstp-port-admin-edge=false"
                               " other_config:rstp-port-auto-edge=false other_config:rstp-path-cost=20000")
        with self.assertRaises(E.L2.L2SafetyError):
            self.fake_bridge(cls, "s99").bridgeOpts()

    def test_build_network_refuses_unvalidated_modes(self):
        from smartmall.emulation import build_network
        with self.assertRaises(F.LoopSafetyError):
            build_network(LARGE, F.normalize_forwarding(LARGE, {"mode": "stp", "blocked_links": MEASURED_BLOCKED}))
        with self.assertRaises(F.ForwardingError):
            build_network(LARGE, None)

    def test_emergency_stop_noop(self):
        from smartmall import emulation as E
        E.emergency_stop_bridges([])                          # nothing to delete, no command run

    def test_stop_detaches_rstp_bridges_before_links_are_deleted(self):
        from smartmall import emulation as E
        operations = Mock()
        with patch.object(E, "_run", operations.command):
            E.stop_network(operations.network, ["s1", "s2"])
        self.assertEqual([call[0] for call in operations.mock_calls], ["command", "network.stop"])
        self.assertIn("del-br", operations.command.call_args.args[0])
        operations.command.side_effect = RuntimeError("OVS unreachable")
        with patch.object(E, "_run", operations.command), self.assertRaises(RuntimeError):
            E.stop_network(operations.network, ["s1"])
        self.assertEqual(operations.network.stop.call_count, 2)


if __name__ == "__main__":
    unittest.main()
