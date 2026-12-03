"""P6 v1 incident replay (contract p6-replay-v1): bundle integrity, ranks against the frozen sources, neutrality,
offline viewer, and that revealing the ground truth cannot change any rendered score.

Bundle tests need only the committed bundle; source tests need the frozen P5 / v5 results; the logic tests need node;
the rendering tests need a local Chrome. Each skips when its tool is missing.
"""
import csv
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
CONTRACT = ROOT / "configs" / "p6_replay_v1.json"
VIEWER = ROOT / "viewer" / "p6_replay"
DATA = VIEWER / "data"
P5 = ROOT / "data" / "results" / "p5_explain_v1" / "small_dataset_v2__to__dataset-large-phase4c-final"
V5 = ROOT / "data" / "results" / "p4_transfer_v5" / "small_dataset_v2__to__dataset-large-phase4c-final"
CHROME = next((p for p in (Path("C:/Program Files/Google/Chrome/Application/chrome.exe"),
                           Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"))
               if p.is_file()), None) or (shutil.which("google-chrome") and Path(shutil.which("google-chrome")))


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read(path):
    with Path(path).open(newline="", encoding="utf-8") as h:
        return list(csv.DictReader(h))


def load_bundle():
    return json.loads((DATA / "bundle.json").read_text(encoding="utf-8"))


class Bundle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = load_bundle()
        cls.c = json.loads(CONTRACT.read_text(encoding="utf-8"))
        cls.ids = {n["id"] for n in cls.b["topology"]["nodes"]} | {l["id"] for l in cls.b["topology"]["links"]}

    def test_manifest_and_js_copy(self):
        m = json.loads((DATA / "bundle_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m["contract_sha256"], sha256(CONTRACT))
        for n, h in m["files"].items():
            self.assertEqual(sha256(DATA / n), h, n)
        js = (DATA / "bundle.js").read_text(encoding="utf-8")
        self.assertEqual(json.loads(js[len("window.P6_BUNDLE = "):-2]), self.b)
        self.assertEqual(m["inputs"]["p5_run_manifest"], self.c["sources"]["p5_run_manifest_sha256"])
        self.assertEqual(m["inputs"]["topology"], sha256(ROOT / "topologies" / "large.json"))

    def test_candidates_resolve_to_the_topology(self):
        b, ids = self.b, self.ids
        self.assertEqual(set(b["candidates"]), ids)
        nodes = {n["id"] for n in b["topology"]["nodes"]}
        for l in b["topology"]["links"]:
            self.assertIn(l["source"], nodes)
            self.assertIn(l["target"], nodes)
        for c in b["cases"]:
            self.assertEqual(set(c["telemetry"]), ids)
            self.assertLessEqual(set(c["watched"]) | set(c["states"]), ids)
            for m in b["methods"]:
                R = c["rankings"][m]
                self.assertEqual(sorted(R["order"]), sorted(ids))
                self.assertEqual(set(R["rank"]), ids)
            for p in c["perturbations"]:
                self.assertLessEqual(set(p["hypothetical_telemetry"]), ids)
                for m in b["methods"]:
                    self.assertLessEqual({t["id"] for t in p["rankings"][m]["top3"]} | set(p["rankings"][m]["watched"]), ids)
        for t in b["ground_truth"].values():
            self.assertIn(t["fault_target"], ids)
            self.assertLessEqual(set(t["structural_set_G1G2"]), ids)

    def test_ranks_and_ties_are_consistent(self):
        for c in self.b["cases"]:
            for m in self.b["methods"]:
                R = c["rankings"][m]
                for id_ in R["order"]:
                    better_or_equal = sum(1 for x in R["order"] if x != id_ and round(R["score"][x], 9) >= round(R["score"][id_], 9))
                    self.assertEqual(R["rank"][id_], 1 + better_or_equal, (c["key"], m, id_))
                    self.assertEqual(R["tie_size"][id_], sum(1 for x in R["order"] if round(R["score"][x], 9) == round(R["score"][id_], 9)))
                scores = [R["score"][x] for x in R["order"]]
                self.assertEqual(scores, sorted(scores, reverse=True))

    def test_missing_comparisons_are_null_not_zero(self):
        for c in self.b["cases"]:
            for p in c["perturbations"]:
                for m in self.b["methods"]:
                    P = p["rankings"][m]
                    self.assertEqual(set(P["watched"]), set(c["watched"]))
                    for t in P["top3"]:
                        if t["id"] not in P["watched"]:
                            self.assertIsNone(t["score"])
                            self.assertIsNone(t["rank"])
                    for w in P["watched"].values():
                        if m == "B3_GB":
                            self.assertIsNone(w["per_seed_rank"])
            for m in self.b["methods"]:
                self.assertEqual(c["rankings"][m]["per_seed_rank"] is None, m == "B3_GB")

    def test_cases_are_neutral_until_revealed(self):
        rx = re.compile(self.c["neutral_forbidden_regex"], re.I)
        p5_ids = [x["p5_case"] for x in self.c["cases"]]
        for c in self.b["cases"]:
            t = self.b["ground_truth"][c["key"]]
            text = c["title"] + " " + c["description"]
            self.assertIsNone(rx.search(text), c["key"])
            self.assertIsNone(re.search(rf"\b{re.escape(t['fault_target'])}\b", text), c["key"])
            for p in c["perturbations"]:
                self.assertIsNone(rx.search(p["label"] + " " + p["realism"]["explanation"]), p["key"])
            blob = json.dumps({k: v for k, v in c.items() if k not in ("telemetry",)})
            for s in p5_ids + ["LINK_FAILURE", "NODE_FAILURE", "SWITCH_BLACKHOLE", "target_pps", "fault_target"]:
                self.assertNotIn(s, blob, (c["key"], s))
        self.assertEqual(self.b["default_case"], "case-1")
        self.assertEqual(self.b["ground_truth"]["case-1"]["fault_target"], "L40")

    def test_realism_flags_carried(self):
        rz = {(r["case"], r["perturbation"]): r for r in read(P5 / "realism.csv")} if (P5 / "realism.csv").is_file() else None
        for c in self.b["cases"]:
            for p in c["perturbations"]:
                self.assertIsInstance(p["realism"]["flagged_unrealistic"], bool)
                self.assertTrue(p["realism"]["explanation"])
                if rz:
                    t = self.b["ground_truth"][c["key"]]
                    r = rz[(t["p5_case_id"], t["perturbation_notes"][p["key"]]["p5_id"])]
                    self.assertEqual(p["realism"]["flagged_unrealistic"], r["flagged_unrealistic"] == "1")

    def test_viewer_is_offline_and_model_free(self):
        for f in ("index.html", "app.js", "logic.js", "style.css", "data/bundle.js", "data/computed_bundle.js"):
            s = (VIEWER / f).read_text(encoding="utf-8")
            urls = set(re.findall(r"https?://[^\s\"'<>)]+", s)) - {"http://www.w3.org/2000/svg"}
            self.assertEqual(urls, set(), f)
            for bad in ("fetch(", "XMLHttpRequest", "WebSocket", "import(", "torch"):
                self.assertNotIn(bad, s, (f, bad))
        builder = (ROOT / "scripts" / "build_p6_replay_bundle.py").read_text(encoding="utf-8")
        self.assertNotIn("import torch", builder)
        self.assertNotIn("fit_predict", builder)
        app = (VIEWER / "app.js").read_text(encoding="utf-8")
        self.assertIn("state.reveal = false;                       // the reveal resets on every case switch", app)
        model_fn = app[app.index("function renderModel"):app.index("// ---", app.index("function renderModel"))]
        self.assertNotIn("ground_truth", model_fn)
        self.assertNotIn("state.reveal", model_fn)
        self.assertNotIn("renderTruth", model_fn)


@unittest.skipUnless((P5 / "scores.csv").is_file() and (V5 / "per_sample_scores.csv").is_file(), "frozen P5/v5 results missing")
class AgainstSources(unittest.TestCase):
    """Displayed ranks and scores match the frozen P5 outputs and the v5 saved scores."""

    @classmethod
    def setUpClass(cls):
        cls.b = load_bundle()
        cls.truth = cls.b["ground_truth"]
        cls.p5 = {(r["case"], r["perturbation"], r["method"]): r for r in read(P5 / "scores.csv")}

    def test_recorded_watched_and_top3_match_p5(self):
        for c in self.b["cases"]:
            cid = self.truth[c["key"]]["p5_case_id"]
            for m in self.b["methods"]:
                r = self.p5[(cid, "none", m)]
                R = c["rankings"][m]
                self.assertEqual([x.rsplit(":", 1)[0] for x in r["top3"].split("|")], R["order"][:3])
                for w in c["watched"]:
                    self.assertEqual(R["rank"][w], int(r[f"{w}_rank_mean_prob"]))
                    self.assertTrue(math.isclose(R["score"][w], float(r[f"{w}_prob"]), rel_tol=1e-4, abs_tol=1e-6))
                    if m != "B3_GB":
                        self.assertEqual("|".join(map(str, R["per_seed_rank"][w])), r[f"{w}_rank_per_seed"])

    def test_perturbed_values_match_p5(self):
        for c in self.b["cases"]:
            t = self.truth[c["key"]]
            for p in c["perturbations"]:
                pid = t["perturbation_notes"][p["key"]]["p5_id"]
                for m in self.b["methods"]:
                    r = self.p5[(t["p5_case_id"], pid, m)]
                    P = p["rankings"][m]
                    self.assertEqual([(x["id"], x["score_3dp"]) for x in P["top3"]],
                                     [(x.rsplit(":", 1)[0], float(x.rsplit(":", 1)[1])) for x in r["top3"].split("|")])
                    for w, v in P["watched"].items():
                        self.assertEqual(v["rank"], int(r[f"{w}_rank_mean_prob"]))
                        self.assertTrue(math.isclose(v["score"], float(r[f"{w}_prob"]), rel_tol=1e-6, abs_tol=1e-9))

    def test_default_method_leads_v5_top1_and_mrr(self):
        rows = [r for r in read(V5 / "metrics.csv") if r["outer_fold"] == "all" and r["breakout"] == "all_active"
                and r["method"] in self.b["methods"]]
        dm = self.b["default_method"]
        self.assertEqual(dm["method"], "B3_GB")
        for k in ("top1", "mrr"):
            self.assertEqual(max(rows, key=lambda r: float(r[k]))["method"], dm["method"], k)
        for r in rows:
            for k in ("top1", "top3", "mrr"):
                self.assertAlmostEqual(dm["summary"][r["method"]][k], float(r[k]), places=3)

    def test_target_rank_matches_v5_saved_rank(self):
        rows = [r for r in read(V5 / "window_metrics.csv") if r["method"] in ("GCN", "MLP_local", "B3_GB")]
        idx = {(r["experiment_id"], r["method"]): r for r in rows}
        for c in self.b["cases"]:
            tgt = self.truth[c["key"]]["fault_target"]
            for m in self.b["methods"]:
                w = [x for x in rows if x["experiment_id"] == c["experiment_id"] and x["method"] == m]
                saved = [x for x in w if x["target"] == tgt]
                self.assertTrue(saved)
                if m != "B3_GB":
                    ranks = {x["per_seed_rank"] for x in saved}
                    self.assertIn("|".join(map(str, c["rankings"][m]["per_seed_rank"][tgt])), ranks)
        self.assertTrue(idx)


@unittest.skipUnless(shutil.which("node"), "node missing")
class Logic(unittest.TestCase):
    def test_node_logic_tests(self):
        r = subprocess.run(["node", "--test", str(ROOT / "tests" / "js" / "p6_logic.test.js")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        self.assertIn("# fail 0", r.stdout)


@unittest.skipUnless(CHROME, "Chrome/Edge missing")
class Rendering(unittest.TestCase):
    """The viewer runs from file:// (no server, no network) and the reveal does not change rendered rankings."""

    @staticmethod
    def dom(hash_):
        url = (VIEWER / "index.html").resolve().as_uri() + "#" + hash_
        r = subprocess.run([str(CHROME), "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions",
                            "--virtual-time-budget=3000", "--dump-dom", url], capture_output=True, text=True, timeout=120,
                           encoding="utf-8")
        return r.stdout

    @staticmethod
    def section(html, id_):
        m = re.search(rf'<div id="{id_}"[^>]*>(.*?)</div>\s*</section>', html, re.S)
        return m.group(1) if m else None

    def test_reveal_does_not_change_scores(self):
        b = load_bundle()
        for c in b["cases"]:
            for pert in [None] + [p["key"] for p in c["perturbations"][:1]]:
                for method in ("GCN", "B3_GB"):
                    h = f"case={c['key']}&method={method}&sel={c['watched'][0]}" + (f"&pert={pert}" if pert else "")
                    hidden, shown = self.dom(h), self.dom(h + "&reveal=1")
                    self.assertIn('data-ready="1"', hidden)
                    a, z = self.section(hidden, "model-body"), self.section(shown, "model-body")
                    self.assertTrue(a)
                    self.assertEqual(a, z, h)
                    self.assertNotIn(b["ground_truth"][c["key"]]["fault_family"], hidden)
                    self.assertIn(b["ground_truth"][c["key"]]["fault_family"], shown)
                    self.assertNotIn("injected fault</text>", hidden)
                    badges = lambda s: re.findall(r'<g class="badge[^"]*" transform="[^"]+"><circle r="12"></circle><text>\d</text>', s)  # noqa: E731
                    self.assertEqual(badges(hidden), badges(shown))

    def test_default_view_and_compact_telemetry(self):
        html = self.dom("")
        self.assertIn('data-m="B3_GB" aria-selected="true"', html)                 # opens on B3_GB ...
        self.assertIn('data-m="GCN" aria-selected="false"', html)                  # ... GCN and MLP one click away
        self.assertIn('data-m="MLP_local" aria-selected="false"', html)
        self.assertIn('id="reveal-btn"', html)
        self.assertRegex(html, r'<details class="iface" id="iface-details"><summary>View interface details')   # closed by default
        self.assertIn('id="iface-details" open', self.dom("case=case-1&sel=L40&iface=1"))
        self.assertNotIn('class="zoom"', html)
        self.assertIn('class="zoom"', self.dom("case=case-1&zoom=1"))

    def test_hypothetical_cells_are_marked_and_missing_never_zero(self):
        html = self.dom("case=case-3&method=MLP_local&sel=L39&pert=case-3-p1")
        self.assertIn("hypothetical value", html)
        self.assertIn("Realistic input", html)
        html = self.dom("case=case-1&method=GCN&sel=L2&pert=case-1-p3")
        self.assertIn("Flagged unrealistic input", html)
        self.assertIn("not saved", html)


if __name__ == "__main__":
    unittest.main()
