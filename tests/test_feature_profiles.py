"""P3 step 1: explicit feature profiles (src/smartmall/feature_profiles.py).

Runs on the committed datasets in data/processed (no external archive needed):
  * G1 and G1+G2 cannot tell how a probe failed: turning every route_unreachable probe into a
    sent-but-unanswered probe leaves their values and masks identical, on SMALL and LARGE,
    including nodes that mix answered and failed probes;
  * G3 keeps the mechanism signals;
  * legacy_v2 is exactly graph_loader.load_snapshots();
  * missing/unparseable probes are not counted as failures;
  * graph_loader.py and the files the builder hashes still match the committed manifests;
  * the v3 dictionaries are the deterministic transform of the untouched v2 dictionaries.
"""
import csv
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall import dataset as D  # noqa: E402
from smartmall import feature_profiles as FP  # noqa: E402
from smartmall import graph_loader  # noqa: E402
from smartmall import topology as T  # noqa: E402

PROCESSED = ROOT / "data" / "processed"
DATASETS = {"SMALL": PROCESSED / "small_dataset_v2", "LARGE": PROCESSED / "dataset-large-phase4c-final"}
NEW_PROFILES = ("G1", "G1+G2", "G1+G2+G3")
TABLES = ("pair_window", "interface_window", "labels_window")


def read(path):
    with path.open(newline="", encoding="utf-8") as h:
        r = csv.DictReader(h)
        return r.fieldnames, list(r)


def write(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def as_sent_no_reply(row):
    """Same observed outcome (no reply), different mechanism: probe sent, nothing came back."""
    if row["probe_status"] != "route_unreachable":
        return row
    out = dict(row)
    out.update(packets_sent="3", packets_received="0", loss_pct="100.0", rtt_avg_ms="", reachable="0",
               route_unreachable="0", probe_status="icmp_stats")
    if "rtt_mdev_ms" in out:
        out["rtt_mdev_ms"] = ""
    return out


def features(snaps):
    return [(s["experiment_id"], s["window_id"], s["x_node"], s["node_mask"], s["x_edge"], s["edge_mask"],
             s["node_feature_names"], s["edge_feature_names"]) for s in snaps]


class MechanismInvarianceTests(unittest.TestCase):
    """Every committed experiment with a route_unreachable probe, as recorded and as rewritten."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        cls.dirs = {}
        cls.mixed = {}
        for name, src in DATASETS.items():
            pf, pairs = read(src / "pair_window.csv")
            exps = {r["experiment_id"] for r in pairs if r["probe_status"] == "route_unreachable"}
            base, variant = cls.tmp / name / "recorded", cls.tmp / name / "sent_no_reply"
            for out in (base, variant):
                out.mkdir(parents=True)
                shutil.copyfile(src / "graph_schema.json", out / "graph_schema.json")
            for table in TABLES:
                fields, rows = read(src / f"{table}.csv")
                rows = [r for r in rows if r["experiment_id"] in exps]
                write(base / f"{table}.csv", fields, rows)
                write(variant / f"{table}.csv", fields,
                      [as_sent_no_reply(r) for r in rows] if table == "pair_window" else rows)
            # nodes whose window mixes answered probes with route_unreachable ones
            by_key = defaultdict(list)
            for r in pairs:
                if r["experiment_id"] in exps:
                    by_key[(r["experiment_id"], r["window_id"])].append(r)
            mixed = set()
            for key, prs in by_key.items():
                for n in {p["source_node_id"] for p in prs} | {p["target_node_id"] for p in prs}:
                    inv = [p for p in prs if n in (p["source_node_id"], p["target_node_id"])]
                    if any(p["reachable"] == "1" for p in inv) and any(p["probe_status"] == "route_unreachable"
                                                                         for p in inv):
                        mixed.add((key, n))
            cls.dirs[name] = (base, variant, len(exps))
            cls.mixed[name] = mixed

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_fixture_covers_mechanism_and_mixed_nodes(self):
        for name in DATASETS:
            with self.subTest(name):
                self.assertGreater(self.dirs[name][2], 0)
                self.assertGreater(len(self.mixed[name]), 0, "no node mixing answered and route_unreachable probes")

    def test_g1_and_g1g2_identical_under_mechanism_change(self):
        for name in DATASETS:
            base, variant, _ = self.dirs[name]
            for profile in ("G1", "G1+G2"):
                with self.subTest(name=name, profile=profile):
                    a = features(FP.load_profile_snapshots(base, profile))
                    b = features(FP.load_profile_snapshots(variant, profile))
                    self.assertGreater(len(a), 0)
                    self.assertEqual(a, b)

    def test_mixed_nodes_identical_and_counted_as_failures(self):
        for name in DATASETS:
            base, variant, _ = self.dirs[name]
            snaps = {(s["experiment_id"], s["window_id"]): s for s in FP.load_profile_snapshots(base, "G1")}
            other = {(s["experiment_id"], s["window_id"]): s for s in FP.load_profile_snapshots(variant, "G1")}
            with self.subTest(name):
                for key, node in self.mixed[name]:
                    s, o = snaps[key], other[key]
                    i = s["node_ids"].index(node)
                    self.assertEqual((s["x_node"][i], s["node_mask"][i]), (o["x_node"][i], o["node_mask"][i]))
                    reach, loss = s["x_node"][i][0], s["x_node"][i][1]
                    self.assertTrue(0.0 < reach < 1.0, (key, node, reach))
                    self.assertGreater(loss, 0.0)
                    self.assertEqual(s["node_mask"][i][:2], [1, 1])

    def test_g3_and_legacy_still_see_the_mechanism(self):
        for name in DATASETS:
            base, variant, _ = self.dirs[name]
            for profile in ("G1+G2+G3", "legacy_v2"):
                with self.subTest(name=name, profile=profile):
                    self.assertNotEqual(features(FP.load_profile_snapshots(base, profile)),
                                        features(FP.load_profile_snapshots(variant, profile)))


class ProfileContentTests(unittest.TestCase):
    def test_profile_is_required_and_validated(self):
        with self.assertRaises(TypeError):
            FP.load_profile_snapshots(DATASETS["SMALL"])            # pylint: disable=no-value-for-parameter
        with self.assertRaises(ValueError):
            FP.load_profile_snapshots(DATASETS["SMALL"], "G2")

    def test_feature_names_by_profile(self):
        node, edge = FP.profile_features("G1")
        self.assertEqual(node, ["probe_reachable_fraction", "probe_effective_loss_pct", "probe_mean_rtt_ms"])
        self.assertEqual(edge, [])
        forbidden_g12 = {"probe_route_unreachable_fraction", "tx_dropped_delta", "qdisc_drops_delta",
                         "qdisc_backlog_pkts", "qdisc_overlimits_delta", "admin_up", "carrier", "oper_up"}
        for profile in NEW_PROFILES:
            node, edge = FP.profile_features(profile)
            names = set(node) | set(edge)
            self.assertNotIn("rx_dropped_delta", names, profile)
            self.assertFalse(names & {"packets_sent", "route_unreachable", "probe_status", "duration_s",
                                      "receiver_mbps", "offered_mbps"}, profile)
            if profile != "G1+G2+G3":
                self.assertFalse(names & forbidden_g12, profile)
        node, edge = FP.profile_features("G1+G2+G3")
        self.assertIn("probe_route_unreachable_fraction", node)
        self.assertTrue(forbidden_g12 - {"probe_route_unreachable_fraction"} <= set(edge))

    def test_metadata_records_profile(self):
        exp = "scn_20261125T155105Z_9fd310"
        for profile in FP.PROFILES:
            s = next(iter(FP.load_profile_snapshots(DATASETS["SMALL"], profile, experiments={exp})))
            self.assertEqual(s["meta"]["feature_profile"], profile)
            self.assertEqual(s["meta"]["profile_spec_version"], FP.PROFILE_SPEC_VERSION)
            if profile != "legacy_v2":
                self.assertEqual(len(s["meta"]["edge_feature_groups"]), len(s["edge_feature_names"]))
                self.assertEqual(len(s["meta"]["node_feature_groups"]), len(s["node_feature_names"]))
                self.assertEqual(len(s["x_edge"][0]), len(s["edge_feature_names"]))

    def test_g3_retains_mechanism_signals_on_real_failures(self):
        cases = {"SMALL": ("scn_20261125T155105Z_9fd310", "w04"),            # LINK_FAILURE L5
                 "LARGE": ("scn_20261202T122708Z_45c281", "w04")}             # LINK_FAILURE L43
        for name, (exp, win) in cases.items():
            with self.subTest(name):
                s = next(x for x in FP.load_profile_snapshots(DATASETS[name], "G1+G2+G3", experiments={exp})
                         if x["window_id"] == win)
                ru = s["node_feature_names"].index("probe_route_unreachable_fraction")
                self.assertTrue(any(v[ru] > 0 for v in s["x_node"]))
                admin = s["edge_feature_names"].index("src_end.admin_up"), s["edge_feature_names"].index("dst_end.admin_up")
                self.assertTrue(any(e[admin[0]] == 0 or e[admin[1]] == 0 for e in s["x_edge"]))
        # LARGE: tx_dropped on a NODE_FAILURE target, qdisc drops on a LINK_LOSS target
        _, labels = read(DATASETS["LARGE"] / "labels_window.csv")
        found = {"tx_dropped_delta": False, "qdisc_drops_delta": False}
        wanted = {"NODE_FAILURE": "tx_dropped_delta", "LINK_LOSS": "qdisc_drops_delta"}
        for fam, col in wanted.items():
            exp = next(r["experiment_id"] for r in labels if r["fault_family"] == fam and r["phase"] == "failed")
            for s in FP.load_profile_snapshots(DATASETS["LARGE"], "G1+G2+G3", experiments={exp}):
                idx = [i for i, n in enumerate(s["edge_feature_names"]) if n.endswith("." + col)]
                found[col] |= any(e[i] > 0 for e in s["x_edge"] for i in idx)
        self.assertEqual(found, {"tx_dropped_delta": True, "qdisc_drops_delta": True})


class ProbeNormalisationTests(unittest.TestCase):
    ROW = {"packets_sent": "3", "packets_received": "3", "loss_pct": "0.0", "rtt_avg_ms": "1.5",
           "reachable": "1", "route_unreachable": "0", "probe_status": "icmp_stats"}

    def row(self, **kw):
        return {**self.ROW, **kw}

    def test_two_failure_mechanisms_give_one_outcome(self):
        unsent = self.row(packets_sent="0", packets_received="0", loss_pct="", rtt_avg_ms="", reachable="0",
                          route_unreachable="1", probe_status="route_unreachable")
        lost = self.row(packets_received="0", loss_pct="100.0", rtt_avg_ms="", reachable="0")
        self.assertEqual(FP.normalize_probe(unsent), FP.normalize_probe(lost))
        self.assertEqual(FP.normalize_probe(lost), {"reachable": 0, "effective_loss_pct": 100.0, "rtt_ms": None})
        self.assertEqual(FP.normalize_probe(self.row()), {"reachable": 1, "effective_loss_pct": 0.0, "rtt_ms": 1.5})

    def test_missing_or_unparseable_is_not_a_failure(self):
        for bad in (self.row(packets_sent="", packets_received="", loss_pct="", rtt_avg_ms="", reachable="",
                             probe_status="parse_error"),
                    self.row(probe_status=""),
                    self.row(loss_pct=""),
                    self.row(packets_sent="0", route_unreachable="1")):     # inconsistent row
            self.assertIsNone(FP.normalize_probe(bad), bad)

    def test_missing_probe_is_left_out_of_node_aggregates(self):
        """A parse_error probe gives the same node values as no probe; a failed one does not."""
        small = T.load_topology(ROOT / "topologies" / "small.json")
        ok = {"experiment_id": "e1", "window_id": "w01", "source_node_id": "PC-ADM", "target_node_id": "SRV-LOCAL",
              "packets_sent": "3", "packets_received": "3", "loss_pct": "0.0", "rtt_avg_ms": "2.0",
              "reachable": "1", "route_unreachable": "0", "probe_status": "icmp_stats"}
        second = dict(ok, source_node_id="PC-SHOP")
        unparseable = dict(second, packets_sent="", packets_received="", loss_pct="", rtt_avg_ms="", reachable="",
                           probe_status="parse_error")
        failed = dict(second, packets_sent="0", packets_received="0", loss_pct="", rtt_avg_ms="", reachable="0",
                      route_unreachable="1", probe_status="route_unreachable")
        intf = [{"experiment_id": "e1", "window_id": "w01", "link_id": r["link_id"], "node_id": r["node_id"],
                 "peer_node_id": r["peer_node_id"], "rx_mbps": "1.0", "tx_mbps": "1.0"}
                for r in T.interface_inventory(small)]
        results = {}
        tmp = Path(tempfile.mkdtemp())
        try:
            for label, pairs in (("one", [ok]), ("parse_error", [ok, unparseable]), ("failed", [ok, failed])):
                d = tmp / label
                d.mkdir()
                (d / "graph_schema.json").write_text(json.dumps(D.graph_schema(small)), encoding="utf-8")
                D.write_csv(d / "interface_window.csv", D.INTF_FIELDS, intf)
                D.write_csv(d / "pair_window.csv", D.PAIR_FIELDS, pairs)
                s = next(iter(FP.load_profile_snapshots(d, "G1")))
                i = s["node_ids"].index("SRV-LOCAL")
                results[label] = (s["x_node"][i], s["node_mask"][i])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertEqual(results["parse_error"], results["one"])
        self.assertEqual(results["one"], ([1.0, 0.0, 2.0], [1, 1, 1]))
        self.assertEqual(results["failed"], ([0.5, 50.0, 2.0], [1, 1, 1]))


class LegacyEquivalenceTests(unittest.TestCase):
    def test_legacy_v2_is_graph_loader_output(self):
        for name, d in DATASETS.items():
            _, exps = read(d / "experiments.csv")
            chosen = {r["experiment_id"] for r in exps[:3]} | {"scn_20261125T155105Z_9fd310",
                                                                "scn_20261202T122708Z_45c281"}
            with self.subTest(name):
                legacy = list(graph_loader.load_snapshots(d, with_labels=True, experiments=chosen))
                profiled = list(FP.load_profile_snapshots(d, "legacy_v2", with_labels=True, experiments=chosen))
                self.assertGreater(len(legacy), 0)
                for s in profiled:
                    self.assertEqual(s.pop("meta")["feature_profile"], "legacy_v2")
                self.assertEqual(profiled, legacy)


def content_sha256s(path):
    """SHA-256 of the working copy as it is, and with CRLF -> LF.

    .gitattributes stores these files with LF (eol=lf), but a Windows working copy may hold CRLF.
    The builder hashes the bytes it ran from, which were LF (LARGE, built on Linux) or CRLF (SMALL's
    topology), so the content is unchanged when either form matches the recorded digest.
    """
    raw = path.read_bytes()
    return {hashlib.sha256(raw).hexdigest(), hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()}


class ProvenanceTests(unittest.TestCase):
    def test_builder_tracked_sources_match_committed_manifests(self):
        # LARGE was built from the current sources: every tracked file must still match.
        large = json.loads((DATASETS["LARGE"] / "build_manifest.json").read_text(encoding="utf-8"))
        for rel, digest in large["source_sha256"].items():
            self.assertIn(digest, content_sha256s(ROOT / rel), rel)
        # SMALL predates later builder/dataset/audit revisions; the loader and topology are unchanged.
        small = json.loads((DATASETS["SMALL"] / "build_manifest.json").read_text(encoding="utf-8"))
        for rel in ("src/smartmall/graph_loader.py", "topologies/small.json"):
            self.assertIn(small["source_sha256"][rel], content_sha256s(ROOT / rel), rel)
        # graph_loader.py is byte-identical (no line-ending tolerance needed)
        self.assertEqual(hashlib.sha256((ROOT / "src/smartmall/graph_loader.py").read_bytes()).hexdigest(),
                         large["source_sha256"]["src/smartmall/graph_loader.py"])

    def test_v2_dictionaries_untouched_and_v3_derived(self):
        catalog = dict(reversed(line.split("  ", 1)) for line in
                       (ROOT / "data" / "catalog" / "SHA256SUMS").read_text(encoding="utf-8").splitlines())
        rel = "data/processed/small_dataset_v2/feature_dictionary.csv"
        self.assertEqual(hashlib.sha256((ROOT / rel).read_bytes()).hexdigest(), catalog[rel])
        for name, d in DATASETS.items():
            with self.subTest(name):
                _, v2 = read(d / "feature_dictionary.csv")
                fields, v3 = read(d / "feature_dictionary_v3.csv")
                self.assertEqual(fields, FP.V3_FIELDS)
                self.assertEqual(v3, FP.v3_dictionary_rows(v2))
                self.assertEqual([(r["table"], r["column"]) for r in v3[:len(v2)]],
                                 [(r["table"], r["column"]) for r in v2])
                groups = {(r["table"], r["column"]): r["feature_group"] for r in v3}
                for col, group in FP.EDGE_FEATURE_GROUPS.items():
                    self.assertEqual(groups[("interface_window", col)], group, col)
                for col, group in FP.NODE_FEATURE_GROUPS.items():
                    self.assertEqual(groups[("derived_node", col)], group, col)
                self.assertEqual(groups[("interface_window", "rx_dropped_delta")], "excluded")
                self.assertIn("probe_effective_loss_pct",
                              next(r["description"] for r in v3 if r["column"] == "loss_pct"))


if __name__ == "__main__":
    unittest.main()
