"""P7 v1 offline inference (contract p7-offline-inference-v1).

* committed outputs: model manifest, parity record, computed bundle (always run);
* label removal: inference on a copy of the raw folder that holds only the two telemetry files, with every
  file access recorded, gives the committed scores byte for byte and opens no label, incident or prediction;
* rerun: the full pipeline reproduces every committed output byte for byte;
* rendering: the computed case renders from file:// and the reveal does not change its ranking panel.

The pipeline tests need the local raw experiment, the git-ignored model artifact (scripts/p7_prepare_model.py)
and the recorded exports; they skip when those are missing.
"""
import builtins
import csv
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
C = json.loads((ROOT / "configs" / "p7_inference_v1.json").read_text(encoding="utf-8"))
RES = ROOT / C["outputs"]["results"]
DATA = ROOT / C["outputs"]["bundle"]
RAW = ROOT / C["inference"]["raw_dir"]
PY = sys.executable
CHROME = next((p for p in (Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
                           Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")) if p.is_file()), None)
PIPELINE_READY = RAW.is_dir() and (ROOT / C["model"]["artifact"]).is_file() and \
    (ROOT / "data" / "interim" / "graph_tensors" / "dataset-large-phase4c-final" / "G1_G2__recorded").is_dir()
OUTPUTS = [RES / "computed_scores.csv", RES / "inference.json", RES / "parity.json", RES / "model_manifest.json",
           DATA / "computed_bundle.json", DATA / "computed_bundle.js", DATA / "computed_bundle_manifest.json"]


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def runner():
    import importlib.util
    spec = importlib.util.spec_from_file_location("run_p7_inference", ROOT / "scripts" / "run_p7_inference.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Committed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.man = json.loads((RES / "model_manifest.json").read_text(encoding="utf-8"))
        cls.inf = json.loads((RES / "inference.json").read_text(encoding="utf-8"))
        cls.par = json.loads((RES / "parity.json").read_text(encoding="utf-8"))
        cls.b = json.loads((DATA / "computed_bundle.json").read_text(encoding="utf-8"))
        cls.p6 = json.loads((DATA / "bundle.json").read_text(encoding="utf-8"))

    def test_model_manifest(self):
        m = self.man
        self.assertEqual((m["method"], m["params"]), ("B3_GB", {"learning_rate": 0.05, "max_depth": 3, "max_iter": 200}))
        for k in ("python", "numpy", "scikit-learn"):
            self.assertTrue(m["versions"][k])
        v = m["verification_against_v5"]
        self.assertEqual((v["windows"], v["target_rank_mismatches"]), (540, 0))
        self.assertLessEqual(v["max_abs_score_diff"], C["model"]["verification"]["max_abs_score_diff"])
        self.assertTrue(v["selected_window"]["same_order"])
        self.assertEqual(v["selected_window"]["window_id"], C["inference"]["selected_window"])
        self.assertEqual(m["contract_sha256"], sha256(ROOT / "configs" / "p7_inference_v1.json"))
        if (ROOT / m["artifact"]["path"]).is_file():
            self.assertEqual(sha256(ROOT / m["artifact"]["path"]), m["artifact"]["sha256"])

    def test_scores_file_is_complete_and_label_free(self):
        rows = list(csv.DictReader((RES / "computed_scores.csv").open(encoding="utf-8")))
        wins = sorted({r["window_id"] for r in rows})
        self.assertEqual(wins, self.inf["scored_windows"])
        self.assertEqual(self.inf["reference_windows"], ["w01", "w02", "w03"])
        for w in wins:
            self.assertEqual(sorted(r["candidate"] for r in rows if r["window_id"] == w), sorted(self.p6["candidates"]))
        self.assertEqual(set(rows[0]), {"experiment_id", "window_id", "window_position", "candidate", "score", "rank", "tie_size"})
        blob = json.dumps(self.inf)
        for word in ("LINK_FAILURE", "fault", "target", "label", "phase"):
            self.assertNotIn(word, blob)
        self.assertEqual(self.inf["inputs_read"], ["icmp_probes.csv", "port_window_deltas.csv", "topologies/large.json"])

    def test_top3_with_ties(self):
        t = self.inf["selected_top3"]
        self.assertEqual([r["id"] for r in t["rows"]], ["L40", "L8", "L11"])
        self.assertEqual([r["rank"] for r in t["rows"]], [1, 9, 9])
        self.assertEqual(t["rows"][2]["tie_size"], 8)
        self.assertEqual(t["more_at_cutoff"], 6)
        rows = [r for r in csv.DictReader((RES / "computed_scores.csv").open(encoding="utf-8")) if r["window_id"] == "w05"]
        for r in rows:                                       # ranks and tie sizes follow from the written scores
            s = float(r["score"])
            self.assertEqual(int(r["rank"]), 1 + sum(1 for x in rows if x is not r and float(x["score"]) >= s))
            self.assertEqual(int(r["tie_size"]), sum(1 for x in rows if float(x["score"]) == s))

    def test_parity_with_v5_and_the_recorded_export(self):
        p = self.par
        self.assertTrue(p["passed"])
        self.assertTrue(p["features_vs_recorded_export"]["all_equal"])
        self.assertEqual(len(p["features_vs_recorded_export"]["arrays"]), 12)
        saved = [w for w in p["scores_vs_v5"]["windows"] if w["v5_saved"]]
        self.assertEqual([w["window_id"] for w in saved], ["w04", "w05", "w06"])     # v5 saved active windows only
        for w in saved:
            self.assertLessEqual(w["max_abs_score_diff"], 1e-6)
            self.assertEqual(w["computed_rank_of_that_target"], w["v5_rank_of_its_target"])
            self.assertTrue(w["full_order_equal_at_v5_precision"])

    def test_bundle_matches_inference_and_keeps_truth_apart(self):
        b, case = self.b, self.b["cases"][0]
        self.assertEqual(b["label"], "Computed from recorded telemetry")
        self.assertTrue(case["computed"])
        self.assertEqual(case["methods"], ["B3_GB"])
        self.assertNotIn(case["key"], [c["key"] for c in self.p6["cases"]])          # the five saved cases stay
        rk = case["rankings"]["B3_GB"]
        self.assertEqual(rk["order"][:3], [r["id"] for r in self.inf["selected_top3"]["rows"]])
        self.assertEqual(sorted(rk["rank"]), sorted(self.p6["candidates"]))
        self.assertEqual(b["scored_before_labels"]["computed_scores.csv"], sha256(RES / "computed_scores.csv"))
        blob = json.dumps(case)
        for word in ("LINK_FAILURE", "fault_target", "fault_family", "injected"):
            self.assertNotIn(word, blob)
        rx = re.compile(json.loads((ROOT / "configs" / "p6_replay_v1.json").read_text(encoding="utf-8"))["neutral_forbidden_regex"], re.I)
        self.assertIsNone(rx.search(case["title"] + " " + case["description"]))
        t = b["ground_truth"][case["key"]]
        self.assertEqual((t["fault_family"], t["fault_target"], t["computed_rank_of_target"]), ("LINK_FAILURE", "L40", 1))
        # same window as the saved P6 case 1: the computed telemetry equals the recorded telemetry shown there
        saved = next(c for c in self.p6["cases"] if (c["experiment_id"], c["window_id"]) == (case["experiment_id"], case["window_id"]))
        self.assertEqual(case["telemetry"], saved["telemetry"])
        self.assertEqual(case["states"], saved["states"])
        self.assertEqual(json.loads((DATA / "computed_bundle.js").read_text(encoding="utf-8")[len("window.P6_COMPUTED = "):-2]), b)

    def test_inference_code_never_names_label_sources(self):
        src = (ROOT / "src" / "smartmall" / "inference.py").read_text(encoding="utf-8")
        code = re.sub(r'""".*?"""', "", src, flags=re.S)
        for word in ("labels_window", "incident.json", "per_sample_scores", "tc_samples", "admin_up", "carrier"):
            self.assertNotIn(word, code)


@unittest.skipUnless(PIPELINE_READY, "raw experiment, model artifact or recorded export missing")
class Pipeline(unittest.TestCase):
    def test_removing_labels_leaves_the_ranking_unchanged(self):
        R = runner()
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            raw.mkdir()
            for n in ("icmp_probes.csv", "port_window_deltas.csv"):          # no incident.json, tc_samples, audits
                shutil.copy(RAW / n, raw / n)
            opened = []
            real_open, real_io_open = builtins.open, io.open

            def spy(real):
                def f(file, *a, **k):
                    opened.append(str(file).replace("\\", "/"))
                    return real(file, *a, **k)
                return f
            with mock.patch("builtins.open", spy(real_open)), mock.patch("io.open", spy(real_io_open)):
                res = R.infer(C, raw, Path(tmp) / "stage", Path(tmp) / "out")
            self.assertEqual(sha256(Path(tmp) / "out" / "computed_scores.csv"), sha256(RES / "computed_scores.csv"))
            self.assertEqual(json.loads((Path(tmp) / "out" / "inference.json").read_text(encoding="utf-8")),
                             json.loads((RES / "inference.json").read_text(encoding="utf-8")))
            self.assertEqual(res["selected"]["top3"]["rows"][0]["id"], "L40")
        self.assertTrue(opened)
        for p in opened:
            for bad in ("labels", "incident", "per_sample_scores", "data/processed", "eval_meta", "graph_tensors",
                        "p5_explain", "p4_transfer", "tc_samples", "audits"):
                self.assertNotIn(bad, p)

    def test_rerun_reproduces_every_output(self):
        before = {p.name: sha256(p) for p in OUTPUTS}
        r = subprocess.run([PY, "-I", str(ROOT / "scripts" / "run_p7_inference.py")], capture_output=True, text=True, timeout=600)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        self.assertEqual({p.name: sha256(p) for p in OUTPUTS}, before)
        man = json.loads((DATA / "computed_bundle_manifest.json").read_text(encoding="utf-8"))
        for n, h in man["files"].items():
            self.assertEqual(sha256(DATA / n), h)


@unittest.skipUnless(CHROME, "Chrome/Edge missing")
class Rendering(unittest.TestCase):
    @staticmethod
    def dom(hash_):
        url = (ROOT / "viewer" / "p6_replay" / "index.html").resolve().as_uri() + "#" + hash_
        r = subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions",
                            "--virtual-time-budget=3000", "--dump-dom", url], capture_output=True, text=True, timeout=120,
                           encoding="utf-8")
        return r.stdout

    def test_computed_case_renders_and_reveal_is_display_only(self):
        hidden, shown = self.dom("case=computed-1"), self.dom("case=computed-1&reveal=1")
        sec = lambda h: re.search(r'<div id="model-body"[^>]*>(.*?)</div>\s*</section>', h, re.S).group(1)  # noqa: E731
        self.assertEqual(sec(hidden), sec(shown))
        self.assertIn("Computed from recorded telemetry", hidden)
        self.assertIn('data-m="B3_GB" aria-selected="true"', hidden)
        self.assertNotIn('data-m="GCN"', hidden)                                     # only the model that was run
        self.assertNotIn("LINK_FAILURE", hidden)
        self.assertIn("LINK_FAILURE", shown)
        self.assertIn("6 more candidates share the score of place 3", hidden)
        self.assertIn('data-case="computed-1"', hidden)
        for k in range(1, 6):                                                        # the saved cases stay available
            self.assertIn(f'data-case="case-{k}"', hidden)


if __name__ == "__main__":
    unittest.main()
