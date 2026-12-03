"""P8 final report (contract p8-final-report-v1): tables regenerate byte for byte, every headline figure in the
report equals its source, and the bundled replay a fresh clone needs is tracked by git. Standard library only."""
import csv
import hashlib
import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "results" / "p8_report_v1"
REPORT = ROOT / "docs" / "graph_ai" / "P8_FINAL_REPORT.md"
DEMO = ROOT / "docs" / "graph_ai" / "P8_DEMO_SCRIPT.md"


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def rows(rel):
    with (ROOT / rel).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def selector(s):
    return dict(part.strip().split("=", 1) for part in s.split(", "))


class Tables(unittest.TestCase):
    def test_regenerates_byte_for_byte(self):
        names = ("main_table.csv", "breakdown.csv", "TABLES.md", "headline.json", "sources.json")
        before = {n: sha256(OUT / n) for n in names}
        r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "build_p8_report.py")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertEqual({n: sha256(OUT / n) for n in names}, before)

    def test_sources_are_the_frozen_files(self):
        src = json.loads((OUT / "sources.json").read_text(encoding="utf-8"))
        for rel, h in src["sources"].items():
            self.assertEqual(sha256(ROOT / rel), h, rel)
        self.assertIn("data/results/p4_transfer_v5/small_dataset_v2__to__dataset-large-phase4c-final/window_metrics.csv", src["sources"])

    def test_main_table_structure(self):
        main = rows("data/results/p8_report_v1/main_table.csv")
        regimes = {r["regime"] for r in main}
        self.assertEqual(regimes, {"repetition", "unseen target", "grouped unseen target", "SMALL -> LARGE transfer"})
        for r in main:
            self.assertEqual(sum(int(x) for x in r["fold_windows"].split("|")), int(r["n_windows"]))
            self.assertEqual(int(r["n_windows"]), 450 if r["dataset"] == "SMALL" else 540)
            if r["method"] == "K0_kind":
                self.assertEqual(float(r["top1_pooled"]), 0.0)
            if r["regime"] == "SMALL -> LARGE transfer":
                self.assertEqual(r["top1_fold_mean"], "")              # one fit: no fold mean is claimed
            else:
                self.assertNotEqual(r["top1_fold_mean"], "")


class Headlines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.h = json.loads((OUT / "headline.json").read_text(encoding="utf-8"))
        cls.report = REPORT.read_text(encoding="utf-8")

    def test_each_headline_equals_its_source(self):
        for x in self.h:
            src, sel = x["source"], x["selector"]
            if src.endswith("main_table.csv"):
                s = selector(sel)
                r = next(r for r in rows(src) if r["regime"] == s["regime"] and r["dataset"] == s["dataset"] and r["method"] == s["method"])
                self.assertEqual(f"{float(r[s['column']]):.3f}", x["value"], x["id"])
            elif src.endswith("transfer_v5/small_dataset_v2__to__dataset-large-phase4c-final/metrics.csv"):
                s = selector(sel)
                r = next(r for r in rows(src) if r["method"] == s["method"] and r["breakout"] == s["breakout"])
                self.assertEqual(f"{float(r[s['column']]):.3f}", x["value"], x["id"])
            elif src.endswith("scores.csv"):
                s = selector(sel)
                r = next(r for r in rows(src) if r["case"] == s["case"] and r["perturbation"] == s["perturbation"] and r["method"] == s["method"])
                self.assertEqual(r[s["column"]], x["value"], x["id"])
            elif src.endswith("inference.json"):
                inf = json.loads((ROOT / src).read_text(encoding="utf-8"))["selected_top3"]
                want = f"{inf['rows'][0]['id']} {inf['rows'][0]['score']:.6f}" if x["id"] == "H19" else str(inf["more_at_cutoff"])
                self.assertEqual(want, x["value"], x["id"])
            elif src.endswith("parity.json"):
                par = json.loads((ROOT / src).read_text(encoding="utf-8"))
                want = (f"{max(w['max_abs_score_diff'] for w in par['scores_vs_v5']['windows'] if w['v5_saved']):.1e}" if x["id"] == "H21"
                        else str(par["features_vs_recorded_export"]["all_equal"]).lower())
                self.assertEqual(want, x["value"], x["id"])
            else:
                self.fail(f"unknown source {src}")

    def test_report_quotes_every_headline_with_its_source(self):
        for x in self.h:
            row = f"| {x['id']} | {x['label']} | **{x['value']}** | `{x['source']}` | {x['selector']} |"
            self.assertIn(row, self.report, x["id"])
            self.assertTrue((ROOT / x["source"]).is_file(), x["source"])

    def test_main_table_in_report_matches_generated(self):
        names = {"grouped unseen target": "grouped unseen", "SMALL -> LARGE transfer": "SMALL → LARGE"}
        cells = {}
        for r in rows("data/results/p8_report_v1/main_table.csv"):
            if r["method"] in ("GCN", "MLP_local", "B3_GB"):
                cells.setdefault((r["regime"], r["dataset"]), []).append(r)
        for (regime, ds), rs in cells.items():
            line = next(l for l in self.report.splitlines()
                        if l.startswith(f"| {names.get(regime, regime)} | {ds.replace('SMALL -> LARGE', 'SMALL → LARGE')} |"))
            cols = [c.strip().replace("**", "") for c in line.strip("|").split("|")]
            self.assertEqual(cols[2], f"{rs[0]['n_windows']} / {rs[0]['n_experiments']}")
            for col, r in zip(cols[3:6], rs):                      # GCN, MLP_local, B3_GB in table order
                fm = "–" if not r["top1_fold_mean"] else f"{float(r['top1_fold_mean']):.3f} ± {float(r['top1_fold_sd']):.3f}"
                self.assertEqual(col, f"{fm} · {float(r['top1_pooled']):.3f}", (regime, ds, r["method"]))

    def test_known_incident_is_stated(self):
        self.assertIn("known incident", self.report)
        self.assertIn("Detection is not part of these numbers", self.report)
        self.assertIn("*know*", DEMO.read_text(encoding="utf-8"))


@unittest.skipUnless(shutil.which("git") and (ROOT / ".git").exists(), "git missing")
class FreshClone(unittest.TestCase):
    def test_bundled_replay_is_tracked(self):
        r = subprocess.run(["git", "-C", str(ROOT), "ls-files", "viewer/p6_replay", "envs"], capture_output=True, text=True)
        tracked = set(r.stdout.split())
        for f in ("index.html", "app.js", "logic.js", "style.css", "data/bundle.js", "data/computed_bundle.js"):
            self.assertIn(f"viewer/p6_replay/{f}", tracked)
        self.assertIn("envs/p7-inference.txt", tracked)
        html = (ROOT / "viewer" / "p6_replay" / "index.html").read_text(encoding="utf-8")
        for src in re.findall(r'(?:src|href)="([^"#]+)"', html):
            self.assertIn(f"viewer/p6_replay/{src}", tracked, src)


if __name__ == "__main__":
    unittest.main()
