"""Phase 7.2: live diagnostic of the VM collector (scripts/live_vm_7_2.py, scripts/live_server_7_2.py).

The VM is not needed here: the stream of the collector is fed line by line to the live server (the same parsing as
over SSH), with recorded windows of phase 7.1 as content and a fake clock for the freshness. The real frozen model
is loaded once.
"""
import importlib.util
import json
import queue
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def _load(name):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


LS = _load("live_server_7_2")
LV = _load("live_vm_7_2")
B = _load("build_replay_7_1")
STEPS = {s["id"]: s["etapes"] for s in json.loads((REPO / "data/replay/enterprise_7_1/rejeux.json").read_text(encoding="utf-8"))["scenarios"]}
HEALTHY, FAULT, BACK = (st["entree"] for st in STEPS["parcours"])
SHORT = STEPS["insuffisante"][0]["entree"]
REPLAY = None


def replay():
    global REPLAY
    if REPLAY is None:
        REPLAY = LS.RS.Replay()
    return REPLAY


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def line(n, entree, t_fin, publish_after=1.25):
    return json.dumps({"type": "fenetre", "n": n, "t_debut": t_fin - 16.0, "t_fin": t_fin, "t_publie": t_fin + publish_after,
                       "entree": entree})


def connected(clock):
    L = LS.Live(replay(), clock=clock)
    L.connected, L.connected_at, L.connections = True, clock(), 1
    return L


class VMSide(unittest.TestCase):
    def test_only_the_contract_leaves_the_vm(self):
        rec = {"essai": "x", "fenetre": "f", "duree_s": 16.0, "disponible": {}, "mesures": {}}
        self.assertEqual(set(LV.entree_of(rec)), set(B.INPUT_KEYS))
        self.assertEqual(LV.INPUT_KEYS, B.INPUT_KEYS)

    def test_tail_waits_for_the_end_of_a_line(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "f.jsonl"
            p.write_text('{"a": 1}\n{"a": 2')
            t = LV.Tail(p)
            self.assertEqual(t.read(), [{"a": 1}])
            with p.open("a") as f:
                f.write('}\n{"a": 3}\n')
            self.assertEqual(t.read(), [{"a": 1}, {"a": 2}, {"a": 3}])

    def test_the_frozen_window_builder_is_used_unchanged(self):
        src = (REPO / "scripts/live_vm_7_2.py").read_text(encoding="utf-8")
        self.assertIn("DI.build_collected(view, cat, vm)", src)
        # the frozen model refuses to load if a file of its manifest changed (enterprise_diagnostic_inputs.py is one)
        self.assertIsNotNone(replay().d.manifest)

    def test_set_up_is_retried_only_before_the_first_window(self):
        calls = []

        class EC:
            @staticmethod
            def essai(sid, profil, out, live=None):
                calls.append(sid)
                if len(calls) == 1:
                    raise RuntimeError("ip link add : délai dépassé")     # kernel still deleting the last run
                return 0

        load, wait = LV._load, LV.SETUP_RETRY_S
        LV._load = lambda name, file: EC if "campaign" in name else object()
        LV.SETUP_RETRY_S = 0.0
        try:
            with tempfile.TemporaryDirectory() as d:
                self.assertEqual(LV.main(["marche", "--dir", d]), 0)
        finally:
            LV._load, LV.SETUP_RETRY_S = load, wait
            import signal
            signal.signal(signal.SIGTERM, signal.SIG_DFL)
        self.assertEqual(len(calls), 2)

    def test_the_campaign_essai_still_runs_three_windows_without_the_hook(self):
        src = (REPO / "scripts/enterprise_campaign.py").read_text(encoding="utf-8")
        self.assertIn("def essai(sid: str, profil: str, out: Path, live=None) -> int:", src)
        self.assertIn('labels = ["sain", "panne", "retabli"] if fault else ["sain", "sain", "sain"]', src)


class Stream(unittest.TestCase):
    def test_every_window_is_diagnosed_by_the_one_diagnostician(self):
        c = Clock()
        L = connected(c)
        n0 = len(L.R.times_ms)
        ev = [L.ingest(line(k, e, c.t + 16 * k), c.t + 16 * k + 1.3) for k, e in enumerate((HEALTHY, FAULT, BACK), 1)]
        self.assertEqual([e["type_diagnostic"] for e in ev], ["sain", "alerte", "sain"])
        self.assertEqual(ev[1]["diagnostic"]["causes"][0]["cause"], "F-OFF-SW-SEC")
        self.assertEqual(len(L.R.times_ms) - n0, 3)
        self.assertIs(L.R, replay())

    def test_heartbeats_and_garbage_are_not_windows(self):
        c = Clock()
        L = connected(c)
        self.assertIsNone(L.ingest('{"type": "battement", "t": 1}', c.t))
        self.assertIsNone(L.ingest("pas du json", c.t))
        self.assertEqual(L.last_msg, c.t)
        self.assertIsNone(L.last)

    def test_insufficient_window_is_shown_apart(self):
        c = Clock()
        L = connected(c)
        self.assertEqual(L.ingest(line(1, SHORT, c.t), c.t)["type_diagnostic"], "insuffisante")

    def test_vm_times_are_moved_to_the_local_clock(self):
        c = Clock()
        L = connected(c)
        L.offset_s = 0.25
        ev = L.ingest(line(1, HEALTHY, 2000.0), c.t)
        self.assertAlmostEqual(ev["t_fin"], 1999.75)
        self.assertAlmostEqual(ev["t_publie"], 2001.0)

    def test_a_missing_window_is_reported_by_the_next_one(self):
        c = Clock()
        L = connected(c)
        L.ingest(line(1, HEALTHY, c.t), c.t)
        ev = L.ingest(line(3, HEALTHY, c.t + 32), c.t + 33)
        self.assertEqual(ev["manquantes_avant"], [2])
        self.assertEqual([h["type"] for h in L.history], ["sain", "manquante", "sain"])

    def test_display_time_is_kept_once(self):
        c = Clock()
        L = connected(c)
        L.ingest(line(1, HEALTHY, c.t), c.t)
        self.assertTrue(L.shown(1, c.t + 0.1))
        self.assertFalse(L.shown(1, c.t + 0.5))
        self.assertFalse(L.shown(9, c.t))
        self.assertEqual(L.report()["delais"][0]["t_affiche"], c.t + 0.1)


class Freshness(unittest.TestCase):
    def test_waiting_up_to_date_stale_interrupted_and_back_only_with_a_new_window(self):
        c = Clock(1000.0)
        L = connected(c)
        self.assertEqual(L.evaluate()["etat"], "attente")
        L.ingest(line(1, FAULT, 1000.0), 1001.3)
        c.t = 1001.3
        self.assertEqual(L.evaluate()["etat"], "a_jour")
        # the next window is due 16 s later, plus its publication delay and a margin
        for t in (1010.0, 1018.0, 1020.0):
            c.t = t; L.ingest('{"type": "battement"}', t)
            self.assertEqual(L.evaluate()["etat"], "a_jour", t)
        c.t = 1022.0; L.ingest('{"type": "battement"}', 1022.0)
        self.assertEqual(L.evaluate()["etat"], "perime")
        # silence: interrupted, whatever the last window said
        c.t = 1027.0
        self.assertEqual(L.evaluate()["etat"], "interrompu")
        # heartbeats again: still stale, the alert is not turned into anything by time
        L.ingest('{"type": "battement"}', 1027.5); c.t = 1027.5
        self.assertEqual(L.evaluate()["etat"], "perime")
        self.assertEqual(L.last["type_diagnostic"], "alerte")
        # only a new valid window brings the screen up to date
        L.ingest(line(2, BACK, 1040.0), 1041.3); c.t = 1041.3
        s = L.evaluate()
        self.assertEqual((s["etat"], s["derniere_fenetre"]), ("a_jour", 2))
        self.assertEqual(L.last["type_diagnostic"], "sain")

    def test_lost_ssh_stream_is_interrupted_at_once(self):
        c = Clock()
        L = connected(c)
        L.ingest(line(1, HEALTHY, c.t), c.t)
        L.connected = False
        self.assertEqual(L.evaluate()["etat"], "interrompu")

    def test_cold_start_is_waiting_while_connected_and_interrupted_when_the_vm_does_not_answer(self):
        c = Clock(1000.0)
        L = connected(c)
        c.t = 1030.0                      # the collector sets its topology up: no line yet, SSH connected
        self.assertEqual(L.evaluate()["etat"], "attente")
        L.connected = False               # ssh could not connect (VM down)
        self.assertEqual(L.evaluate()["etat"], "interrompu")

    def test_period_follows_the_windows(self):
        c = Clock()
        L = connected(c)
        for k in range(1, 5):
            L.ingest(line(k, HEALTHY, 1000.0 + 17 * k), 0)
        self.assertAlmostEqual(L.period(), 17.0)


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.clock = Clock(1000.0)
        cls.L = connected(cls.clock)
        cls.httpd = LS.serve(0, cls.L, quiet=True)
        cls.base = f"http://127.0.0.1:{cls.httpd.server_address[1]}"
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown(); cls.httpd.server_close()

    def get(self, route):
        with urllib.request.urlopen(self.base + route, timeout=10) as r:
            return json.loads(r.read())

    def test_stream_pushes_the_diagnosed_window(self):
        with urllib.request.urlopen(self.base + "/api/direct/flux", timeout=10) as r:
            first = r.readline().decode()
            self.assertEqual(first.strip(), "event: instantane")
            snap = json.loads(r.readline().decode()[len("data: "):])
            self.assertIn("interfaces", snap)
            r.readline()
            self.L.ingest(line(1, FAULT, self.clock.t), self.clock.t)
            ev = None
            while ev is None:
                head = r.readline().decode().strip()
                data = r.readline().decode()
                r.readline()
                if head == "event: fenetre":
                    ev = json.loads(data[len("data: "):])
            self.assertEqual(ev["diagnostic"]["causes"][0]["cause"], "F-OFF-SW-SEC")
        s = self.get("/api/direct/etat")
        self.assertEqual(s["derniere"]["n"], 1)
        self.assertEqual(s["serveur"]["mode"], "direct")

    def test_browser_reports_when_it_drew_a_window(self):
        self.L.ingest(line(5, HEALTHY, self.clock.t), self.clock.t)
        req = urllib.request.Request(self.base + "/api/direct/affiche", data=json.dumps({"n": 5, "t_affiche": 1000.2}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as r:
            self.assertTrue(json.loads(r.read())["enregistre"])
        d = next(x for x in self.get("/api/direct/mesures")["delais"] if x["n"] == 5)
        self.assertEqual(d["t_affiche"], 1000.2)

    def test_replay_routes_are_still_served(self):
        self.assertEqual(self.get("/api/etat")["contrat"], "smartmall-diagnostic/1")
        self.assertEqual(len(self.get("/api/rejeux")["scenarios"]), 4)


class Separation(unittest.TestCase):
    def test_the_live_server_never_reads_the_vm_journal_or_sends_commands_from_the_browser(self):
        src = (REPO / "scripts/live_server_7_2.py").read_text(encoding="utf-8")
        self.assertNotIn("journal.jsonl", src)
        handler = src[src.index("def make_handler"):src.index("def serve(")]
        self.assertNotIn("command(", handler)
        self.assertNotIn("commande", handler.replace('"commande"', ""))

    def test_the_viewer_has_no_operator_command(self):
        js = (REPO / "viewer/enterprise/app.js").read_text(encoding="utf-8")
        for w in ("panne", "retablir", "suspendre", "/commande"):
            self.assertNotIn(f'"{w}"', js)


if __name__ == "__main__":
    unittest.main()
