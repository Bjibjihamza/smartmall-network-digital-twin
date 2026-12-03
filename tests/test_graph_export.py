"""P3 step 2: incidence-graph export, causal baselines and split manifests.

Uses the committed datasets in data/processed (no archive). The numpy writer tests skip without numpy.
"""
import csv
import filecmp
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall import dataset as D  # noqa: E402
from smartmall import feature_profiles as FP  # noqa: E402
from smartmall import graph_export as GX  # noqa: E402
from smartmall import splits as SP  # noqa: E402
from smartmall import topology as T  # noqa: E402

try:
    import numpy  # noqa: F401
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False

PROCESSED = ROOT / "data" / "processed"
DATASETS = {"SMALL": PROCESSED / "small_dataset_v2", "LARGE": PROCESSED / "dataset-large-phase4c-final"}
SHAPES = {"SMALL": dict(S=954, dev=7, links=6, ifaces=12), "LARGE": dict(S=1350, dev=35, links=43, ifaces=86)}
FEATURE_TABLES = ("graph_schema.json", "interface_window.csv", "pair_window.csv", "experiments.csv")
ARRAY_KEYS = ("dev", "dev_mask", "dev_delta", "dev_delta_mask", "end", "end_mask", "end_delta", "end_delta_mask",
              "link", "link_mask", "link_delta", "link_delta_mask")


def read(path):
    with path.open(newline="", encoding="utf-8") as h:
        r = csv.DictReader(h)
        return r.fieldnames, list(r)


def write(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def subset(src, out, exps, with_labels=True, pair_transform=None, intf_transform=None):
    """Copy of a dataset restricted to some experiments, optionally rewriting rows."""
    out.mkdir(parents=True)
    shutil.copyfile(src / "graph_schema.json", out / "graph_schema.json")
    tables = ["interface_window", "pair_window", "experiments"] + (["labels_window"] if with_labels else [])
    for t in tables:
        fields, rows = read(src / f"{t}.csv")
        rows = [r for r in rows if r["experiment_id"] in exps]
        if t == "pair_window" and pair_transform:
            rows = [pair_transform(r) for r in rows]
        if t == "interface_window" and intf_transform:
            rows = [intf_transform(r) for r in rows]
        write(out / f"{t}.csv", fields, rows)
    return out


def comparable(res):
    return ({k: res["arrays"][k] for k in ARRAY_KEYS}, res["samples"], res["stats"])


def as_sent_no_reply(row):
    if row["probe_status"] != "route_unreachable":
        return row
    out = dict(row, packets_sent="3", packets_received="0", loss_pct="100.0", rtt_avg_ms="", reachable="0",
               route_unreachable="0", probe_status="icmp_stats")
    if "rtt_mdev_ms" in out:
        out["rtt_mdev_ms"] = ""
    return out


class FullExportTests(unittest.TestCase):
    """Shapes and alignment on the full SMALL and LARGE datasets (primary policy, G1+G2)."""

    @classmethod
    def setUpClass(cls):
        cls.res = {name: GX.build_features(d, "G1+G2") for name, d in DATASETS.items()}

    def test_shapes(self):
        for name, res in self.res.items():
            s = SHAPES[name]
            with self.subTest(name):
                g = res["graph"]
                self.assertEqual((g["n_devices"], g["n_links"], len(g["interfaces"])), (s["dev"], s["links"], s["ifaces"]))
                self.assertEqual(len(g["node_kind"]), s["dev"] + s["links"])
                self.assertEqual(len(g["candidates"]), s["dev"] + s["links"])
                self.assertEqual([len(x) for x in g["edge_index"]], [2 * s["ifaces"]] * 2)
                a = res["arrays"]
                self.assertEqual(len(res["samples"]), s["S"])
                for key, rows, cols in (("dev", s["dev"], 5), ("end", s["ifaces"], 6), ("link", s["links"], 4)):
                    for suffix in ("", "_mask", "_delta", "_delta_mask"):
                        grid = a[key + suffix]
                        self.assertEqual(len(grid), s["S"])
                        self.assertTrue(all(len(r) == rows and all(len(c) == cols for c in r) for r in grid))

    def test_interface_rows_align_with_incidence_edges(self):
        for name, d in DATASETS.items():
            res = self.res[name]
            g = res["graph"]
            schema = json.loads((d / "graph_schema.json").read_text(encoding="utf-8"))
            for i, (dev, e, end, link_id, node_id) in enumerate(g["interfaces"]):
                edge = schema["edges"][e]
                self.assertEqual(link_id, edge["link_id"])
                self.assertEqual(node_id, edge["source"] if end == 0 else edge["target"])
                self.assertEqual(g["devices"][dev], node_id)
                self.assertEqual((g["edge_index"][0][i], g["edge_index"][1][i]), (dev, g["n_devices"] + e))
            _, rows = read(d / "interface_window.csv")
            by_window = defaultdict(dict)
            for r in rows:
                by_window[(r["experiment_id"], r["window_id"])][(r["link_id"], r["node_id"])] = r
            cols = res["feature_names"]["interface_end"]
            with self.subTest(name):
                for s, values, masks in zip(res["samples"], res["arrays"]["end"], res["arrays"]["end_mask"]):
                    win = by_window[(s["experiment_id"], s["window_id"])]
                    self.assertEqual(len(win), len(g["interfaces"]))       # one row per interface
                    for (_d, _e, _end, link_id, node_id), v, m in zip(g["interfaces"], values, masks):
                        row = win[(link_id, node_id)]
                        for c, x, mk in zip(cols, v, m):
                            self.assertEqual(mk, int(row[c] != ""))
                            self.assertEqual(x, float(row[c]) if row[c] != "" else 0.0)

    def test_recorded_policy_matches_feature_profiles(self):
        exps = {"SMALL": {"scn_20261125T155105Z_9fd310", "exp_20261125T134917Z_51d622"},
                "LARGE": {"scn_20261201T194338Z_25be1e", "scn_20261202T122708Z_45c281"}}
        for name, d in DATASETS.items():
            res = self.res[name]
            for snap in FP.load_profile_snapshots(d, "G1+G2", experiments=exps[name]):
                idx = [i for i, s in enumerate(res["samples"])
                       if (s["experiment_id"], s["window_id"]) == (snap["experiment_id"], snap["window_id"])]
                if not idx:
                    continue                                      # a reference window, not a sample
                i = idx[0]
                with self.subTest(name=name, window=snap["window_id"]):
                    self.assertEqual(res["arrays"]["dev"][i], snap["x_node"])
                    self.assertEqual(res["arrays"]["dev_mask"][i], snap["node_mask"])
                    ends = [row[:6] for row in snap["x_edge"]], [row[6:] for row in snap["x_edge"]]
                    flat = [v for pair in zip(*ends) for v in pair]
                    self.assertEqual(res["arrays"]["end"][i], flat)

    def test_samples_follow_reference_windows_and_carry_no_labels(self):
        for name, res in self.res.items():
            with self.subTest(name):
                for s in res["samples"]:
                    self.assertGreater(s["window_position"], s["reference_windows"])
                    self.assertEqual(s["reference_windows"], GX.REFERENCE_WINDOWS[s["protocol_version"]])
                self.assertFalse({"phase", "fault_family", "fault_target", "fault_active"} & set(res["samples"][0]))
                # same delta-mask pattern wherever the value itself is available: no position signal
                by_pos = defaultdict(set)
                for s, m, md in zip(res["samples"], res["arrays"]["end_mask"], res["arrays"]["end_delta_mask"]):
                    by_pos[s["window_position"]].add(m == md)
                self.assertEqual(set().union(*by_pos.values()), {True})


class LabelIndependenceTests(unittest.TestCase):
    def test_features_identical_without_labels(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            for name, d in DATASETS.items():
                _, exps = read(d / "experiments.csv")
                chosen = {r["experiment_id"] for r in exps[:20]}
                with_l = subset(d, tmp / name / "with", chosen)
                without = subset(d, tmp / name / "without", chosen, with_labels=False)
                for profile in GX.EXPORT_PROFILES:
                    with self.subTest(name=name, profile=profile):
                        self.assertEqual(comparable(GX.build_features(with_l, profile)),
                                         comparable(GX.build_features(without, profile)))
                self.assertEqual(comparable(GX.build_features(with_l, "G1+G2", "zero_traffic_inband")),
                                 comparable(GX.build_features(without, "G1+G2", "zero_traffic_inband")))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class ProbeRewriteInvarianceTests(unittest.TestCase):
    def test_exports_identical_when_unsent_probes_become_unanswered(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            for name, d in DATASETS.items():
                _, pairs = read(d / "pair_window.csv")
                exps = {r["experiment_id"] for r in pairs if r["probe_status"] == "route_unreachable"}
                base = subset(d, tmp / name / "recorded", exps)
                variant = subset(d, tmp / name / "rewritten", exps, pair_transform=as_sent_no_reply)
                for profile, availability in (("G1", "recorded"), ("G1+G2", "recorded"),
                                              ("G1+G2", "zero_traffic_inband")):
                    with self.subTest(name=name, profile=profile, availability=availability):
                        a = GX.build_features(base, profile, availability)
                        self.assertGreater(len(a["samples"]), 0)
                        self.assertEqual(comparable(a), comparable(GX.build_features(variant, profile, availability)))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class SyntheticBaselineTests(unittest.TestCase):
    """One SMALL-topology experiment, protocol v2 (3 reference windows), 6 windows."""

    WINDOWS = ["w01", "w02", "w03", "w04", "w05", "w06"]

    def make(self, folder, blank=(), changes=None):
        small = T.load_topology(ROOT / "topologies" / "small.json")
        folder.mkdir(parents=True)
        (folder / "graph_schema.json").write_text(json.dumps(D.graph_schema(small)), encoding="utf-8")
        intf, pairs = [], []
        for k, w in enumerate(self.WINDOWS, start=1):
            for r in T.interface_inventory(small):
                row = {"experiment_id": "e1", "window_id": w, "link_id": r["link_id"], "node_id": r["node_id"],
                       "peer_node_id": r["peer_node_id"], "rx_mbps": str(float(k)), "tx_mbps": "1.0",
                       "rx_pps": str(10.0 * k), "tx_pps": "5.0", "rx_errors_delta": "0", "tx_errors_delta": "0"}
                if (w, r["link_id"], r["node_id"]) in blank:
                    row["rx_mbps"] = ""
                if changes and (w, r["link_id"], r["node_id"]) in changes:
                    row.update(changes[(w, r["link_id"], r["node_id"])])
                intf.append(row)
            pairs.append({"experiment_id": "e1", "window_id": w, "source_node_id": "PC-ADM",
                          "target_node_id": "SRV-LOCAL", "packets_sent": "3", "packets_received": "3",
                          "loss_pct": "0.0", "rtt_avg_ms": str(float(k)), "reachable": "1",
                          "route_unreachable": "0", "probe_status": "icmp_stats"})
        D.write_csv(folder / "interface_window.csv", D.INTF_FIELDS, intf)
        D.write_csv(folder / "pair_window.csv", D.PAIR_FIELDS, pairs)
        write(folder / "experiments.csv", ["experiment_id", "protocol_version", "repetition", "offered_mbps"],
              [{"experiment_id": "e1", "protocol_version": "small_scenario_v2", "repetition": "1", "offered_mbps": "5"}])
        return GX.build_features(folder, "G1+G2")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.small = T.load_topology(ROOT / "topologies" / "small.json")
        self.iface = next(r for r in T.interface_inventory(self.small))
        self.key = (self.iface["link_id"], self.iface["node_id"])

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cell(self, res, sample, name):
        i = [(l, n) for _d, _e, _end, l, n in res["graph"]["interfaces"]].index(self.key)
        c = res["feature_names"]["interface_end"].index("rx_mbps")
        a = res["arrays"]
        return tuple(a[name + s][sample][i][c] for s in ("", "_mask", "_delta", "_delta_mask"))

    def test_baseline_is_mean_of_reference_windows(self):
        res = self.make(self.tmp / "plain")
        self.assertEqual([s["window_id"] for s in res["samples"]], ["w04", "w05", "w06"])
        self.assertEqual(self.cell(res, 0, "end"), (4.0, 1, 2.0, 1))          # 4 - mean(1, 2, 3)
        self.assertEqual(self.cell(res, 2, "end"), (6.0, 1, 4.0, 1))
        dev = res["graph"]["devices"].index("SRV-LOCAL")
        rtt = res["feature_names"]["device"].index("probe_mean_rtt_ms")
        self.assertEqual(res["arrays"]["dev_delta"][0][dev][rtt], 2.0)

    def test_missing_current_reading(self):
        res = self.make(self.tmp / "cur", blank={("w04", *self.key)})
        self.assertEqual(self.cell(res, 0, "end"), (0.0, 0, 0.0, 0))
        self.assertEqual(self.cell(res, 1, "end"), (5.0, 1, 3.0, 1))

    def test_missing_reference_readings(self):
        one = self.make(self.tmp / "one", blank={("w02", *self.key)})
        self.assertEqual(self.cell(one, 0, "end"), (4.0, 1, 2.0, 1))           # 4 - mean(1, 3)
        allr = self.make(self.tmp / "all", blank={(w, *self.key) for w in ("w01", "w02", "w03")})
        self.assertEqual(self.cell(allr, 0, "end"), (4.0, 1, 0.0, 0))          # value kept, no baseline

    def test_later_windows_cannot_change_earlier_samples(self):
        base = self.make(self.tmp / "base")
        later = self.make(self.tmp / "later", changes={("w06", *self.key): {"rx_mbps": "99.0", "rx_pps": "0"},
                                                       ("w05", *self.key): {"rx_mbps": ""}})
        for key in ARRAY_KEYS:
            self.assertEqual(base["arrays"][key][0], later["arrays"][key][0], key)
        self.assertNotEqual(base["arrays"]["end"][2], later["arrays"]["end"][2])
        ref = self.make(self.tmp / "ref", changes={("w01", *self.key): {"rx_mbps": "7.0"}})
        self.assertEqual(ref["arrays"]["end"][0], base["arrays"]["end"][0])
        self.assertNotEqual(ref["arrays"]["end_delta"][0], base["arrays"]["end_delta"][0])

    def test_zero_traffic_policy_masks_only_silent_devices(self):
        silent = {(w, l["link_id"], l["node_id"]): {"rx_pps": "0.0", "tx_pps": "0.0"}
                  for w in ("w04",) for l in T.interface_inventory(self.small) if l["node_id"] == "PC-SHOP"}
        folder = self.tmp / "zt"
        self.make(folder, changes=silent)
        res = GX.build_features(folder, "G1+G2", "zero_traffic_inband")
        self.assertEqual(res["samples"][0]["unreachable_devices"], "PC-SHOP")
        self.assertEqual(res["samples"][1]["unreachable_devices"], "")
        d = res["graph"]["devices"].index("PC-SHOP")
        self.assertEqual(res["arrays"]["dev_mask"][0][d][3:], [0, 0])
        with self.assertRaises(ValueError):
            GX.build_features(folder, "G1", "zero_traffic_inband")


class ZeroTrafficCoverageTests(unittest.TestCase):
    def test_flags_walkthrough_windows_and_never_healthy_windows(self):
        expected = {("SMALL", "scn_20261125T155105Z_9fd310", "w04"): ["PC-SHOP"],
                    ("LARGE", "scn_20261201T194338Z_25be1e", "w04"): ["SW-RETAIL-A", "PC-SHOP-01", "PC-SHOP-02",
                                                                     "POS-RETAIL-01"]}
        for name, d in DATASETS.items():
            res = GX.build_features(d, "G1+G2", "zero_traffic_inband")
            _, labels = read(d / "labels_window.csv")
            phase = {(r["experiment_id"], r["window_id"]): r["phase"] for r in labels}
            with self.subTest(name):
                flagged_healthy = [w for w in res["window_log"] if w["unreachable_devices"]
                                   and phase[(w["experiment_id"], w["window_id"])] == "healthy"]
                self.assertEqual(flagged_healthy, [])
                for (ds, exp, win), devs in expected.items():
                    if ds == name:
                        w = next(x for x in res["window_log"] if (x["experiment_id"], x["window_id"]) == (exp, win))
                        self.assertEqual(sorted(w["unreachable_devices"]), sorted(devs))


class SplitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.built = {}
        for name, d in DATASETS.items():
            exps, rows, target_fold = SP.build_splits(d, SP.S1_SOURCE[d.name])
            cls.built[name] = (exps, rows, target_fold)

    def folds(self, rows, split):
        out = defaultdict(lambda: {"test": set(), "train": set()})
        for s, f, exp, role in rows:
            if s == split:
                out[f][role].add(exp)
        return out

    def test_no_prohibited_overlap(self):
        for name, (exps, rows, _) in self.built.items():
            ids = {e["experiment_id"] for e in exps}
            by_id = {e["experiment_id"]: e for e in exps}
            for split in ("S1_repetition", "S2_severity", "S3_location"):
                folds = self.folds(rows, split)
                with self.subTest(name=name, split=split):
                    self.assertGreater(len(folds), 1)
                    for f, r in folds.items():
                        self.assertFalse(r["test"] & r["train"], f)
                        self.assertEqual(r["test"] | r["train"], ids, f)
                        self.assertTrue(r["test"], f)
                    if split != "S2_severity":                       # partitions: exactly one test fold each
                        tests = [e for r in folds.values() for e in r["test"]]
                        self.assertEqual(sorted(tests), sorted(ids))
                    if split == "S3_location":
                        for f, r in folds.items():
                            test_t = {by_id[e]["fault_target"] for e in r["test"]} - {""}
                            train_t = {by_id[e]["fault_target"] for e in r["train"]} - {""}
                            self.assertFalse(test_t & train_t, f)

    def test_s1_folds(self):
        exps, rows, _ = self.built["LARGE"]
        folds = self.folds(rows, "S1_repetition")
        self.assertEqual(sorted(folds), ["1", "2", "3", "4", "5"])
        by_id = {e["experiment_id"]: e for e in exps}
        for f, r in folds.items():
            self.assertEqual(len(r["test"]), 45)
            self.assertEqual({by_id[e]["repetition"] for e in r["test"]}, {f})
        exps, rows, _ = self.built["SMALL"]
        by_id = {e["experiment_id"]: e for e in exps}
        for f, r in self.folds(rows, "S1_repetition").items():
            self.assertEqual({by_id[e]["split_fold"] for e in r["test"]}, {f})
            self.assertEqual(len(r["test"]), 55)

    def test_committed_manifests_reproduce(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            subprocess.run([sys.executable, str(ROOT / "scripts" / "build_split_manifests.py"),
                            *map(str, DATASETS.values()), "--out-root", str(tmp)], check=True, capture_output=True)
            for d in DATASETS.values():
                for f in ("splits.csv", "splits_manifest.json", "SPLITS_REPORT.md"):
                    with self.subTest(dataset=d.name, file=f):
                        self.assertTrue(filecmp.cmp(tmp / d.name / f, ROOT / "data" / "splits" / d.name / f,
                                                    shallow=False))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


@unittest.skipUnless(HAVE_NUMPY, "numpy not installed")
class ExportReproducibilityTests(unittest.TestCase):
    def export(self, dataset, out, profile, availability="recorded"):
        subprocess.run([sys.executable, str(ROOT / "scripts" / "export_graph_tensors.py"), str(dataset),
                        "--profile", profile, "--availability", availability, "--out", str(out)],
                       check=True, capture_output=True)

    def test_repeated_export_is_byte_identical(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            runs = [("SMALL", "G1", "recorded"), ("SMALL", "G1+G2", "zero_traffic_inband"),
                    ("LARGE", "G1+G2", "recorded")]
            for name, profile, availability in runs:
                a, b = tmp / f"{name}_{profile}_{availability}_a", tmp / f"{name}_{profile}_{availability}_b"
                self.export(DATASETS[name], a, profile, availability)
                self.export(DATASETS[name], b, profile, availability)
                files = sorted(p.relative_to(a) for p in a.rglob("*") if p.is_file())
                with self.subTest(name=name, profile=profile, availability=availability):
                    self.assertEqual(files, sorted(p.relative_to(b) for p in b.rglob("*") if p.is_file()))
                    self.assertIn(Path("labels") / "y_target.npy", files)
                    for f in files:
                        self.assertTrue(filecmp.cmp(a / f, b / f, shallow=False), f)
                    m = json.loads((a / "manifest.json").read_text(encoding="utf-8"))
                    self.assertEqual(m["profile"], profile)
                    self.assertEqual(m["availability_policy"]["name"], availability)
                    self.assertEqual(m["baseline_policy"]["name"], GX.BASELINE_POLICY)
                    self.assertEqual(set(m["inputs"]), set(FEATURE_TABLES))
                    self.assertNotIn("labels_window.csv", m["inputs"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_label_free_export_writes_identical_feature_files(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            d = DATASETS["SMALL"]
            _, exps = read(d / "experiments.csv")
            chosen = {r["experiment_id"] for r in exps[:15]}
            with_l, without = subset(d, tmp / "with", chosen), subset(d, tmp / "without", chosen, with_labels=False)
            # the folder name is the dataset name recorded in the manifest: give both the same name
            self.export(with_l, tmp / "a" / "out", "G1+G2")
            self.export(without, tmp / "b" / "out", "G1+G2")
            for f in ["manifest.json", "samples.csv"] + [f"features/{p.name}" for p in (tmp / "a/out/features").iterdir()]:
                with self.subTest(file=f):
                    a, b = json.loads((tmp / "a/out/manifest.json").read_text()), None
                    if f == "manifest.json":
                        b = json.loads((tmp / "b/out/manifest.json").read_text())
                        a.pop("dataset"), b.pop("dataset")
                        self.assertEqual(a, b)
                    else:
                        self.assertTrue(filecmp.cmp(tmp / "a/out" / f, tmp / "b/out" / f, shallow=False))
            self.assertFalse((tmp / "b/out/labels").exists())
            self.assertFalse((tmp / "b/out/availability_report.json").exists())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
