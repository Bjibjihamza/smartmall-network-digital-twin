"""Phase 7.1: diagnostic replay in the Enterprise viewer (scripts/build_replay_7_1.py, scripts/replay_server_7_1.py).

The replay server loads Diagnostician() once and diagnoses recorded collector windows posted by the viewer. These
tests start it on a free local port, with the real frozen model, and check what the viewer relies on.
"""
import gzip
import importlib.util
import json
import shutil
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


B = _load("build_replay_7_1")
S = _load("replay_server_7_1")
REPLAY = REPO / "data" / "replay" / "enterprise_7_1"
TRUTH_WORDS = ("etiquette", "scenario", "partie", "essai_plan", "fenetre_du_pilote", "retablissement", "verite", "test_A", "test_B")
OPENED, WATCH = [], [False]


def _hook(event, args):
    if WATCH[0] and event == "open" and args and isinstance(args[0], (str, bytes)):
        OPENED.append(str(args[0]))


sys.addaudithook(_hook)


class ReplayFiles(unittest.TestCase):
    def test_files_are_up_to_date(self):
        self.assertEqual(B.main(["--check"]), 0)

    def test_replayed_inputs_carry_no_ground_truth(self):
        R = json.loads((REPLAY / "rejeux.json").read_text(encoding="utf-8"))
        self.assertEqual([s["id"] for s in R["scenarios"]], ["parcours", "paire", "insuffisante", "cible_reservee"])
        for s in R["scenarios"]:
            for st in s["etapes"]:
                self.assertEqual(set(st["entree"]), set(B.INPUT_KEYS))
                text = json.dumps(st["entree"])
                for w in TRUTH_WORDS:
                    self.assertNotIn(w, text, (s["id"], st["id"], w))
        T = json.loads((REPLAY / "verite.json").read_text(encoding="utf-8"))
        self.assertEqual(set(T["etapes"]), {f"{s['id']}/{st['id']}" for s in R["scenarios"] for st in s["etapes"]})

    def test_the_full_route_is_healthy_fault_restored(self):
        T = json.loads((REPLAY / "verite.json").read_text(encoding="utf-8"))["etapes"]
        self.assertEqual([T[f"parcours/f{i}"]["etiquette"] for i in (1, 2, 3)], ["sain", "panne", "retabli"])
        self.assertEqual(T["paire/f2"]["scenario"], "F-CUT-ACC-POS-A")
        self.assertEqual(T["cible_reservee/f1"]["test"], "B")


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        made = []
        real = S.D.Diagnostician

        def counting():
            made.append(1)
            return real()
        S.D.Diagnostician = counting
        OPENED.clear(); WATCH[0] = True
        try:
            cls.httpd = S.serve(0, quiet=True)
        finally:
            S.D.Diagnostician = real
            WATCH[0] = False
        cls.opened_at_start = list(OPENED)
        cls.made = made
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()
        cls.R = json.loads(cls.get("/api/rejeux"))
        pred = [json.loads(l) for l in gzip.decompress((REPO / "data/results/enterprise_6_3/predictions.jsonl.gz").read_bytes()).decode("utf-8").splitlines() if l.strip()]
        truth = json.loads((REPLAY / "verite.json").read_text(encoding="utf-8"))["etapes"]
        cls.p63 = {}
        for key, t in truth.items():
            cls.p63[key] = next(p for p in pred if p["essai"] == t["essai_plan"] and p["fenetre"] == t["fenetre_du_pilote"])
        cls.out, OPENED[:] = {}, []
        WATCH[0] = True
        for s in cls.R["scenarios"]:
            for st in s["etapes"]:
                cls.out[f"{s['id']}/{st['id']}"] = cls.post(st["entree"])
        WATCH[0] = False
        cls.opened_by_inference = list(OPENED)

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    @classmethod
    def get(cls, path):
        with urllib.request.urlopen(cls.base + path, timeout=30) as r:
            return r.read().decode("utf-8")

    @classmethod
    def post(cls, obj, raw=None):
        data = raw if raw is not None else json.dumps(obj).encode("utf-8")
        req = urllib.request.Request(cls.base + "/api/diagnostic", data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))

    def test_diagnostician_is_loaded_once(self):
        self.assertEqual(len(self.made), 1)
        st = json.loads(self.get("/api/etat"))
        self.assertEqual(st["mode"], "rejeu")
        self.assertEqual((st["modele"]["version"], st["modele"]["gel"]), ("enterprise-6.3", "8fa3958"))
        self.assertEqual(st["modele"]["seuil_detection"], 0.001641)
        self.assertEqual(st["modele"]["paires_indiscernables"], 14)
        self.assertGreaterEqual(st["inferences"]["n"], 8)

    def test_neither_the_dataset_nor_the_truth_reaches_the_inference(self):
        bad = lambda paths: [p for p in paths if "enterprise_5_2" in p or "verite" in p or "plan.json" in p]
        self.assertFalse(bad(self.opened_at_start))
        self.assertTrue(self.out)
        self.assertFalse(bad(self.opened_by_inference))

    def test_replay_reproduces_the_frozen_predictions_of_6_3(self):
        for key, r in self.out.items():
            if key.startswith("insuffisante"):
                continue
            d, p = r["diagnostic"], self.p63[key]
            self.assertEqual(d["statut"], "diagnostic", key)
            self.assertEqual(d["detection"]["alerte"], p["detectee_rl"], key)
            self.assertAlmostEqual(d["detection"]["score"], p["score_rl"], places=6)
            if p["detectee_rl"]:
                self.assertEqual([[c["cause"], c["score_modele"]] for c in d["causes"]], p["classement"][:3], key)
                self.assertEqual(d["groupe_accepte"]["causes"] if d["groupe_accepte"] else [p["sortie"][0]], p["sortie"], key)
            else:
                self.assertEqual(d["causes"], [])

    def test_the_three_situations_of_the_demo(self):
        st = {k: (v["diagnostic"]["detection"] or {}).get("alerte") for k, v in self.out.items()}
        self.assertEqual([st["parcours/f1"], st["parcours/f2"], st["parcours/f3"]], [False, True, False])
        top = self.out["parcours/f2"]["diagnostic"]
        self.assertEqual(top["causes"][0]["cause"], "F-OFF-SW-SEC")
        self.assertIsNone(top["groupe_accepte"])
        pair = self.out["paire/f2"]["diagnostic"]
        self.assertEqual(pair["groupe_accepte"]["cibles"], ["POS-A", "ACC-POS-A"])
        short = self.out["insuffisante/f1"]["diagnostic"]
        self.assertEqual(short["statut"], "entree_insuffisante")
        self.assertIsNone(short["detection"])
        self.assertEqual(short["causes"], [])
        self.assertIn("CNT-IF", short["mesures_indisponibles"]["sources"])
        self.assertEqual(len(short["mesures_indisponibles"]["interfaces"]), 42)

    def test_inference_time_is_returned(self):
        for r in self.out.values():
            self.assertGreater(r["inference_ms"], 0)
            self.assertLess(r["inference_ms"], 5000)

    def test_truth_or_bad_input_is_refused(self):
        w = json.loads(json.dumps(self.R["scenarios"][0]["etapes"][1]["entree"]))
        w["scenario"] = "F-OFF-SW-SEC"
        d = self.post(w)["diagnostic"]
        self.assertEqual(d["statut"], "entree_invalide")
        self.assertIn("scenario", [p["champ"] for p in d["problemes"]])
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.post(None, raw=b"{pas du json")
        self.assertEqual(e.exception.code, 400)

    def test_viewer_and_routes_are_served_locally(self):
        self.assertEqual(self.httpd.server_address[0], "127.0.0.1")
        html = self.get("/")
        self.assertIn('src="diagnostic.js"', html)
        self.assertIn("SMDiagnostic", self.get("/diagnostic.js"))
        self.assertEqual(len(self.R["interfaces"]), 42)
        self.assertIn("parcours/f2", json.loads(self.get("/api/verite"))["etapes"])
        for bad in ("/../scripts/replay_server_7_1.py", "/%2e%2e/README.md", "/api/inconnue"):
            with self.assertRaises(urllib.error.HTTPError):
                self.get(bad)


@unittest.skipUnless(shutil.which("node"), "node absent")
class CauseTexts(unittest.TestCase):
    def test_every_frozen_cause_has_a_french_sentence_and_a_target_in_the_viewer(self):
        d = S.D.Diagnostician()
        causes = [d.k.describe(c, 1, 0.5) for c in d.k.causes]
        js = ("const I=require('./viewer/enterprise/inventory.js'),DG=require('./viewer/enterprise/diagnostic.js');"
              "const C=JSON.parse(require('fs').readFileSync(0,'utf8'));"
              "console.log(JSON.stringify(C.map(c=>[c.cause,!!I.get(c.cible),DG.causeText(c)])));")
        r = subprocess.run(["node", "-e", js], input=json.dumps(causes), capture_output=True, text=True, cwd=REPO, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = json.loads(r.stdout)
        self.assertEqual(len(rows), 77)
        for cause, known, text in rows:
            self.assertTrue(known, cause)
            self.assertNotRegex(text, r"undefined|null|NaN", cause)


if __name__ == "__main__":
    unittest.main()
