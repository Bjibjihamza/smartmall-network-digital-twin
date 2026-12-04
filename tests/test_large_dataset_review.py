"""LARGE dataset review (contract large-dataset-review-v1): the summary regenerates byte for byte from hashed
sources, and every figure the review document states equals the summary. Standard library only."""
import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "results" / "large_dataset_review_v1"
DOC = ROOT / "docs" / "large" / "LARGE_DATASET_REVIEW.md"


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = json.loads((OUT / "summary.json").read_text(encoding="utf-8"))
        cls.doc = DOC.read_text(encoding="utf-8")

    def test_regenerates_byte_for_byte(self):
        before = {n: sha256(OUT / n) for n in ("summary.json", "sources.json")}
        r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / "build_large_dataset_review.py")],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])
        self.assertEqual({n: sha256(OUT / n) for n in before}, before)

    def test_sources_are_unchanged(self):
        src = json.loads((OUT / "sources.json").read_text(encoding="utf-8"))["sources"]
        for rel, h in src.items():
            self.assertEqual(sha256(ROOT / rel), h, rel)

    def test_coverage_figures_in_document(self):
        c = self.s["coverage"]
        self.assertEqual((c["candidates"], c["faulted_targets"]), (78, 22))
        self.assertIn(f"**{c['faulted_targets']} of {c['candidates']}** candidates are ever faulted", self.doc)
        for kind, n in c["candidates_by_kind"].items():
            self.assertIn(f"| {kind} | {n} | {c['faulted_targets_by_kind'][kind]}", self.doc)
        for t in c["faulted_target_ids"]["switch"] + c["faulted_target_ids"]["host"]:
            self.assertIn(t, self.doc)
        self.assertIn(f"{c['fault_conditions']} fault conditions × {c['repetitions_per_condition'][0]} repetitions", self.doc)
        lo, hi = c["fault_runs_per_target_min_max"]
        self.assertIn(f"{lo} to {hi} fault runs", self.doc)

    def test_observability_and_balance_figures_in_document(self):
        o, t, b = self.s["observability"], self.s["traffic"], self.s["balance"]
        self.assertIn(f"{o['probe_invisible_conditions']} conditions ({o['probe_invisible_fault_runs']} of "
                      f"{self.s['coverage']['fault_runs']} fault runs)", self.doc)
        self.assertIn(f"**{o['ambiguous_windows']} of {o['active_windows']}** active windows", self.doc)
        self.assertIn(", ".join(o["startup_blocked_links"]), self.doc)
        self.assertIn(f"F1 has {t['flow_runs']['F1']} of 225 runs ({round(t['flow_share_max'] * 100)} %)", self.doc)
        for fam, n in b["fault_family_runs"].items():
            self.assertIn(f"| `{fam}` | {n} |", self.doc)

    def test_score_table_matches_summary(self):
        sc = self.s["scores_pooled"]["S3_location"]
        labels = {"all_active": "all active", "unambiguous": "unambiguous", "ambiguous": "ambiguous",
                  "kind_link": "link targets", "kind_switch": "switch targets", "kind_host": "host targets"}
        for b, label in labels.items():
            n = sc["GCN"][b]["n_windows"]
            cells = " | ".join(f"{sc[m][b]['top1']:.3f} / {sc[m][b]['set_hit']:.3f}" for m in ("GCN", "MLP_local", "B3_GB"))
            self.assertIn(f"| {label} ({n}) | {cells} |", self.doc, b)


if __name__ == "__main__":
    unittest.main()
