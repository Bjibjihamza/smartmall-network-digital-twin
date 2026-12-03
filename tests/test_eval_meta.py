"""P3 step 3: evaluation metadata (rule flags, structural sets, S3_grouped_G1G2, inner validation).

Reads the generated files in data/eval_meta/ and data/splits/. Checks that need the recorded tensor
exports (data/interim, git-ignored) or the raw evidence (archive) skip when those are missing.
"""
import csv
import filecmp
import hashlib
import importlib.util
import json
import re
import shutil
import sys
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from smartmall.paths import resolve  # noqa: E402

try:
    import numpy as np
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False

PROCESSED = ROOT / "data" / "processed"
EVAL = ROOT / "data" / "eval_meta"
SPLITS = ROOT / "data" / "splits"
EXPORTS = ROOT / "data" / "interim" / "graph_tensors"
DATASETS = {"SMALL": "small_dataset_v2", "LARGE": "dataset-large-phase4c-final"}
PROFILES = {"G1": "G1__recorded", "G1G2": "G1_G2__recorded"}
KEYS = ("sample_index", "experiment_id", "window_id")
MODEL_INPUT_CODE = ("src/smartmall/graph_export.py", "src/smartmall/feature_profiles.py",
                    "src/smartmall/graph_loader.py", "src/smartmall/dataset.py",
                    "scripts/export_graph_tensors.py", "scripts/build_feature_dictionary_v3.py")


def read(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def experiments(ds):
    return {e["experiment_id"]: e for e in read(PROCESSED / ds / "experiments.csv")}


def have_exports(ds):
    return all((EXPORTS / ds / d / "samples.csv").is_file() for d in PROFILES.values())


def have_raw(ds):
    return all(resolve(e["raw_relative_path"]).is_dir() for e in experiments(ds).values())


def split_folds(rows, split=None):
    folds = defaultdict(lambda: {"test": set(), "train": set()})
    for r in rows:
        if split is None or r["split"] == split:
            folds[(r["split"], r["fold"])][r["role"]].add(r["experiment_id"])
    return folds


class Isolation(unittest.TestCase):
    """Evaluation metadata cannot become a model input."""

    def test_model_input_code_never_reads_eval_metadata(self):
        pat = re.compile(r"eval_meta|ambiguity|build_eval_meta|sample_eval|experiment_eval|inner_validation"
                         r"|S3_grouped")
        for rel in MODEL_INPUT_CODE:
            self.assertIsNone(pat.search((ROOT / rel).read_text(encoding="utf-8")), rel)

    def test_ambiguity_module_does_not_import_export_code(self):
        imports = [ln for ln in (ROOT / "src/smartmall/ambiguity.py").read_text(encoding="utf-8").splitlines()
                   if ln.startswith(("import ", "from "))]
        for mod in ("graph_export", "feature_profiles", "graph_loader"):
            self.assertFalse([ln for ln in imports if mod in ln], mod)

    def test_export_manifests_have_no_eval_inputs(self):
        for ds in DATASETS.values():
            for d in PROFILES.values():
                m = EXPORTS / ds / d / "manifest.json"
                if not m.is_file():
                    self.skipTest("recorded exports not generated")
                self.assertNotIn("eval_meta", m.read_text(encoding="utf-8"))

    def test_eval_columns_are_not_feature_names(self):
        for ds in DATASETS.values():
            if not have_exports(ds):
                self.skipTest("recorded exports not generated")
            for p, d in PROFILES.items():
                feats = json.loads((EXPORTS / ds / d / "manifest.json").read_text(encoding="utf-8"))["features"]
                names = {n for v in feats.values() if isinstance(v, list) for n in v}
                cols = set(read(EVAL / ds / f"sample_eval_{p}.csv")[0]) - set(KEYS)
                self.assertFalse(cols & names, (ds, p, cols & names))


class Joins(unittest.TestCase):
    def test_sample_rows_match_exported_samples(self):
        for ds in DATASETS.values():
            if not have_exports(ds):
                self.skipTest("recorded exports not generated")
            for p, d in PROFILES.items():
                exported = [tuple(s[k] for k in KEYS) for s in read(EXPORTS / ds / d / "samples.csv")]
                ev = [tuple(s[k] for k in KEYS) for s in read(EVAL / ds / f"sample_eval_{p}.csv")]
                self.assertEqual(ev, exported, (ds, p))

    def test_experiment_rows_match_fault_experiments(self):
        for ds in DATASETS.values():
            exps = experiments(ds)
            ids = [r["experiment_id"] for r in read(EVAL / ds / "experiment_eval.csv")]
            self.assertEqual(len(ids), len(set(ids)))
            self.assertEqual(set(ids), {x for x, e in exps.items() if e["fault_family"] != "NONE"})

    def test_manifest_hashes_match_files(self):
        for ds in DATASETS.values():
            m = json.loads((EVAL / ds / "eval_manifest.json").read_text(encoding="utf-8"))
            for name, h in m["files"].items():
                self.assertEqual(sha256(EVAL / ds / name), h, (ds, name))
            self.assertEqual(m["inputs"]["splits.csv"], sha256(SPLITS / ds / "splits.csv"))
            self.assertEqual(m["inputs"]["experiments.csv"], sha256(PROCESSED / ds / "experiments.csv"))


class RuleFlags(unittest.TestCase):
    def test_tolerances_and_flag_consistency(self):
        for ds in DATASETS.values():
            m = json.loads((EVAL / ds / "eval_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(m["tolerance_version"], "p3s3-v1")
            self.assertIn(">= 2.0 ms", m["rules"]["g1_rtt_marginal"])
            self.assertIn(">= 4.0 ms", m["rules"]["g1_rtt_visible"])
            for p in PROFILES:
                for r in read(EVAL / ds / f"sample_eval_{p}.csv"):
                    vis, mar = int(r["observable_visible"]), int(r["observable_marginal"])
                    self.assertLessEqual(vis, mar)
                    self.assertLessEqual(int(r["g1_rtt_visible"]), int(r["g1_rtt_marginal"]))
                    g2 = int(r["g2_rate"]) if p == "G1G2" else 0
                    self.assertEqual(mar, max(int(r["g1_reach"]), int(r["g1_loss"]), int(r["g1_rtt_marginal"]), g2))
                    self.assertEqual(vis, max(int(r["g1_reach"]), int(r["g1_loss"]), int(r["g1_rtt_visible"]), g2))

    @unittest.skipUnless(HAVE_NUMPY, "numpy not installed")
    def test_large_l10_l40_undetected_but_packet_rate_signal_present(self):
        ds = DATASETS["LARGE"]
        if not have_exports(ds):
            self.skipTest("recorded exports not generated")
        exps = experiments(ds)
        act = np.load(EXPORTS / ds / PROFILES["G1G2"] / "labels" / "y_fault_active.npy")
        rows = read(EVAL / ds / "sample_eval_G1G2.csv")
        for target in ("L10", "L40"):
            sel = [r for r, a in zip(rows, act) if a == 1
                   and exps[r["experiment_id"]]["fault_family"] == "LINK_FAILURE"
                   and exps[r["experiment_id"]]["fault_target"] == target]
            self.assertEqual(len(sel), 15, target)
            self.assertTrue(all(r["observable_marginal"] == "0" for r in sel), target)
            self.assertTrue(all(int(r["pps_silenced_interfaces"]) > 0 for r in sel), target)
        ev = {r["experiment_id"]: r for r in read(EVAL / ds / "experiment_eval.csv")}
        for x, e in exps.items():
            if e["fault_family"] == "LINK_FAILURE" and e["fault_target"] in ("L10", "L40"):
                self.assertEqual(ev[x]["undetectable_G1G2"], "1")


class StructuralSets(unittest.TestCase):
    def test_small_pc_shop_and_l5_are_equivalent(self):
        ds = DATASETS["SMALL"]
        exps = experiments(ds)
        ev = {r["experiment_id"]: r for r in read(EVAL / ds / "experiment_eval.csv")}
        seen = set()
        for x, r in ev.items():
            fam, t = exps[x]["fault_family"], exps[x]["fault_target"]
            if (fam, t) in (("NODE_FAILURE", "PC-SHOP"), ("LINK_FAILURE", "L5")):
                seen.add(t)
                for kind in ("pair_G1", "device_G1", "device_G1G2"):
                    self.assertEqual(r[f"set_{kind}"].split("|"), ["L5", "PC-SHOP"], (x, kind))
        self.assertEqual(seen, {"L5", "PC-SHOP"})

    def test_sets_hold_own_target_and_official_sets_nest(self):
        for ds in DATASETS.values():
            exps = experiments(ds)
            for r in read(EVAL / ds / "experiment_eval.csv"):
                t = exps[r["experiment_id"]]["fault_target"]
                sets = {k: set(r[f"set_{k}"].split("|")) for k in
                        ("pair_G1", "device_G1", "device_G1G2", "perfect_G1", "perfect_G1G2")}
                for k, s in sets.items():
                    self.assertIn(t, s, (r["experiment_id"], k))
                    self.assertEqual(len(s), int(r[f"n_{k}"]))
                # exact device values never separate less than tolerance-resolution values
                self.assertLessEqual(sets["perfect_G1"], sets["device_G1"])
                self.assertLessEqual(sets["perfect_G1G2"], sets["device_G1G2"])


class GroupedSplit(unittest.TestCase):
    def test_existing_split_manifests_unchanged(self):
        for ds in DATASETS.values():
            m = json.loads((SPLITS / ds / "splits_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(sha256(SPLITS / ds / "splits.csv"), m["splits_csv_sha256"])
            self.assertNotIn("S3_grouped_G1G2", {r["split"] for r in read(SPLITS / ds / "splits.csv")})

    def test_grouped_split_is_a_partition_and_keeps_groups_whole(self):
        for ds in DATASETS.values():
            exps = experiments(ds)
            gdir = SPLITS / ds / "S3_grouped_G1G2"
            m = json.loads((gdir / "splits_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(sha256(gdir / "splits.csv"), m["splits_csv_sha256"])
            folds = split_folds(read(gdir / "splits.csv"))
            tested = [x for f in folds.values() for x in f["test"]]
            self.assertEqual(sorted(tested), sorted(exps))
            member = {t: g for g, ts in m["groups_with_several_targets"].items() for t in ts}
            for f in folds.values():
                self.assertEqual(f["test"] | f["train"], set(exps))
                self.assertFalse(f["test"] & f["train"])
                test_t = {exps[x]["fault_target"] for x in f["test"]} - {""}
                train_t = {exps[x]["fault_target"] for x in f["train"]} - {""}
                self.assertFalse(test_t & train_t)
                test_g = {member.get(t, t) for t in test_t}
                self.assertFalse(test_g & {member.get(t, t) for t in train_t})

    def test_no_detectable_crossing_after_grouping(self):
        for ds in DATASETS.values():
            exps = experiments(ds)
            ev = {r["experiment_id"]: r for r in read(EVAL / ds / "experiment_eval.csv")}
            for f in split_folds(read(SPLITS / ds / "S3_grouped_G1G2" / "splits.csv")).values():
                train_t = {exps[x]["fault_target"] for x in f["train"]} - {""}
                for x in f["test"]:
                    if x in ev and ev[x]["undetectable_G1G2"] == "0":
                        others = set(ev[x]["set_device_G1G2"].split("|")) - {exps[x]["fault_target"]}
                        self.assertFalse(others & train_t, x)


class InnerValidation(unittest.TestCase):
    def test_inner_sets_inside_outer_training(self):
        for ds in DATASETS.values():
            outer = split_folds(read(SPLITS / ds / "splits.csv") + read(SPLITS / ds / "S3_grouped_G1G2" / "splits.csv"))
            inner = defaultdict(lambda: defaultdict(lambda: defaultdict(set)))
            for r in read(EVAL / ds / "inner_validation.csv"):
                self.assertIn(r["role"], ("inner_train", "inner_val"))
                inner[(r["split"], r["outer_fold"])][r["inner_fold"]][r["role"]].add(r["experiment_id"])
            self.assertEqual(set(inner), set(outer))
            for key, folds in inner.items():
                for k, f in folds.items():
                    self.assertTrue(f["inner_val"], (key, k))
                    self.assertFalse(f["inner_val"] & f["inner_train"], (key, k))
                    self.assertEqual(f["inner_val"] | f["inner_train"], outer[key]["train"], (key, k))
                    self.assertFalse((f["inner_val"] | f["inner_train"]) & outer[key]["test"], (key, k))
                # partition splits: every outer-training experiment is validated exactly once
                # (S2 holds out other levels/loads only, so majority-level experiments stay in inner training)
                vals = [x for f in folds.values() for x in f["inner_val"]]
                if key[0] != "S2_severity":
                    self.assertEqual(sorted(vals), sorted(outer[key]["train"]), key)
                else:
                    self.assertEqual(len(vals), len(set(vals)), key)


@unittest.skipUnless(HAVE_NUMPY, "numpy not installed")
class Determinism(unittest.TestCase):
    def test_small_regeneration_is_byte_identical(self):
        ds = DATASETS["SMALL"]
        if not have_exports(ds) or not have_raw(ds):
            self.skipTest("recorded exports or raw evidence not available")
        spec = importlib.util.spec_from_file_location("build_eval_meta", ROOT / "scripts" / "build_eval_meta.py")
        B = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(B)
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / "splits" / ds).mkdir(parents=True)
            for name in ("splits.csv", "splits_manifest.json", "SPLITS_REPORT.md"):
                shutil.copyfile(SPLITS / ds / name, tmp / "splits" / ds / name)
            before = sha256(tmp / "splits" / ds / "splits.csv")
            B.build(PROCESSED / ds, tmp / "eval", tmp / "splits", EXPORTS)
            self.assertEqual(sha256(tmp / "splits" / ds / "splits.csv"), before)
            for got, ref in ((tmp / "eval" / ds, EVAL / ds),
                             (tmp / "splits" / ds / "S3_grouped_G1G2", SPLITS / ds / "S3_grouped_G1G2")):
                names = sorted(p.name for p in ref.iterdir())
                self.assertEqual(sorted(p.name for p in got.iterdir()), names)
                match, mismatch, errors = filecmp.cmpfiles(got, ref, names, shallow=False)
                self.assertEqual((mismatch, errors), ([], []), ref)


if __name__ == "__main__":
    unittest.main()
