"""DT-04: session, control room and timeline of scripts/smartmall_server.py, with a stand-in for the VM."""
from __future__ import annotations

import http.client
import importlib.util
import json
import threading
import time
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("smartmall_server", REPO / "scripts" / "smartmall_server.py")
S = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(S)
LS = S.LS

STEPS = {s["id"]: s["etapes"] for s in json.loads((REPO / "data/replay/enterprise_7_1/rejeux.json").read_text(encoding="utf-8"))["scenarios"]}
HEALTHY, FAULT, BACK = (st["entree"] for st in STEPS["parcours"])
REPLAY = None


class CountingReplay:
    """The real Replay, counting what reaches diagnose()."""

    def __init__(self):
        global REPLAY
        if REPLAY is None:
            REPLAY = LS.RS.Replay()
        self.R, self.calls = REPLAY, []
        self.replays = REPLAY.replays

    def diagnose(self, window):
        self.calls.append(window)
        return self.R.diagnose(window)

    def state(self):
        return self.R.state()


class Clock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


class FakeVM:
    def __init__(self, reachable=True, running=False):
        self.up, self.is_running = reachable, running
        self.words, self.deployed, self.started = [], 0, 0
        self.rc, self.gate = 0, None
        self.session = None
        self.apply = True                      # the collector writes the word to its journal

    def reachable(self):
        return self.up

    def deploy(self):
        self.deployed += 1

    def start(self):
        self.started += 1
        self.is_running = True
        return "lancé"

    def running(self):
        return self.is_running

    def command(self, word):
        if self.gate is not None:
            self.gate.wait(5)
        self.words.append(word)
        if self.rc == 0 and self.apply and self.session is not None:
            t = time.time()
            self.session.journal_line(json.dumps({"t": t, "commande": word, "scenario": "F-OFF-SW-SEC" if word in ("panne", "retablir") else None,
                                                  "appliquee": True, "t_debut": t, "t_fin": t + 0.05, "fenetre_en_cours": 3}))
            if word == "arreter":
                self.is_running = False
        return self.rc, "refusé par sudo" if self.rc else ""

    def leftovers(self):
        return {"namespaces": "0", "bridges": "0"}


def line(n, entree, t_fin, publish_after=1.25):
    return json.dumps({"type": "fenetre", "n": n, "t_debut": t_fin - 16.0, "t_fin": t_fin, "t_publie": t_fin + publish_after,
                       "entree": entree})


def session(vm=None, regie=True, clock=None):
    clock = clock or time.time
    live = S.SessionLive(CountingReplay(), clock=clock)
    live.connected, live.connections = True, 1
    vm = vm if vm is not None else FakeVM()
    s = S.Session(live, vm, regie=regie, clock=clock)
    vm.session = s
    return s, live, vm


def wait(pred, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.02)
    return False


def running_session():
    """A session whose collector is up and has sent its first window."""
    s, live, vm = session()
    s.setup()
    t = time.time()
    live.ingest(json.dumps({"type": "battement", "t": t}))
    live.ingest(line(1, HEALTHY, t - 1))
    s.tick()
    return s, live, vm


class Server:
    def __init__(self, sess, live):
        self.httpd = S.serve(0, live, sess, quiet=True)
        self.port = self.httpd.server_address[1]
        # the handler checks the port it was built for
        self.httpd.RequestHandlerClass = S.make_handler(live.R, live, sess, self.port, True)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": f"127.0.0.1:{self.port}"}
        h.update(headers or {})
        data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        out = r.status, json.loads(r.read() or b"null")
        c.close()
        return out

    def act(self, action, token, confirme=None, **headers):
        h = {"Origin": f"http://127.0.0.1:{self.port}", "Content-Type": "application/json"}
        h.update(headers)
        return self.req("POST", "/api/regie/action", {"action": action, "jeton": token, "confirme": confirme}, h)

    def close(self):
        self.httpd.shutdown(); self.httpd.server_close()


class ControlRoomAuthorization(unittest.TestCase):
    def setUp(self):
        self.s, self.live, self.vm = running_session()
        self.srv = Server(self.s, self.live)
        self.tok = self.srv.req("GET", "/api/regie")[1]["jeton"]

    def tearDown(self):
        self.srv.close()

    def test_token_is_given_to_the_same_origin_only(self):
        self.assertEqual(self.srv.req("GET", "/api/regie", headers={"Host": "evil.example:80"})[0], 403)
        self.assertEqual(self.srv.req("GET", "/api/regie", headers={"Origin": "http://evil.example"})[0], 403)
        self.assertEqual(self.srv.req("GET", "/api/regie", headers={"Sec-Fetch-Site": "cross-site"})[0], 403)
        self.assertTrue(len(self.tok) >= 24)

    def test_requests_from_elsewhere_are_refused_and_nothing_runs(self):
        p = self.srv.port
        cases = [({"Origin": "http://evil.example"}, 403), ({"Origin": ""}, 403), ({"Host": "evil.example"}, 403),
                 ({"Sec-Fetch-Site": "cross-site"}, 403), ({"Content-Type": "text/plain"}, 415),
                 ({"Origin": f"http://localhost:{p + 1}"}, 403)]
        for h, code in cases:
            self.assertEqual(self.srv.act("panne", self.tok, **h)[0], code, h)
        self.assertEqual(self.srv.act("panne", "faux-jeton")[0], 403)
        self.assertEqual(self.vm.words, [])

    def test_only_the_closed_list_of_actions_is_accepted(self):
        for bad in ("perdre", "panne; rm -rf /", "commande panne", "", "ARRETER", "__import__('os')"):
            self.assertEqual(self.srv.act(bad, self.tok)[0], 400, bad)
        self.assertEqual(self.srv.req("POST", "/api/regie/action", b"{not json", {"Origin": f"http://127.0.0.1:{self.srv.port}", "Content-Type": "application/json"})[0], 400)
        self.assertEqual(self.vm.words, [])
        self.assertEqual(set(S.ACTIONS), {"demarrer", "panne", "retablir", "suspendre", "reprendre", "arreter"})

    def test_an_accepted_action_reaches_the_vm_unchanged_and_is_confirmed_by_its_journal(self):
        code, out = self.srv.act("panne", self.tok)
        self.assertEqual((code, out["action"]["etat"]), (202, "en_cours"))
        self.assertTrue(wait(lambda: self.s.action["etat"] == "appliquee"))
        self.assertEqual(self.vm.words, ["panne"])
        self.assertTrue(self.s.injected)

    def test_actions_that_stop_data_ask_for_a_confirmation(self):
        self.assertEqual(self.srv.act("arreter", self.tok)[0], 428)
        self.assertEqual(self.srv.act("suspendre", self.tok, confirme="oui")[0], 428)
        self.assertEqual(self.vm.words, [])
        self.assertEqual(self.srv.act("suspendre", self.tok, confirme=True)[0], 202)

    def test_without_the_option_there_is_no_control_room(self):
        s, live, vm = running_session()
        s.regie, s.token = False, None
        srv = Server(s, live)
        try:
            self.assertEqual(srv.req("GET", "/api/regie")[0], 404)
            self.assertEqual(srv.act("panne", "x")[0], 404)
            self.assertNotIn("possibles", srv.req("GET", "/api/session")[1])
        finally:
            srv.close()
        self.assertEqual(vm.words, [])


class ControlRoomStates(unittest.TestCase):
    def test_concurrent_actions_are_refused_while_one_runs(self):
        s, live, vm = running_session()
        vm.gate = threading.Event()
        self.assertEqual(s.request("panne", None)[0], 202)
        code, out = s.request("arreter", True)
        self.assertEqual((code, out["erreur"]), (409, "une action est déjà en cours"))
        vm.gate.set()
        self.assertTrue(wait(lambda: not s.busy.locked()))
        self.assertEqual(vm.words, ["panne"])

    def test_incompatible_actions_are_refused_with_a_reason(self):
        s, live, vm = running_session()
        self.assertEqual(s.request("retablir", None), (409, {"erreur": "aucune panne injectée"}))
        self.assertEqual(s.request("reprendre", None), (409, {"erreur": "le flux n'est pas suspendu"}))
        self.assertEqual(s.request("demarrer", None), (409, {"erreur": "la session est déjà lancée"}))
        s.request("panne", None); wait(lambda: not s.busy.locked())
        self.assertEqual(s.request("panne", None), (409, {"erreur": "la panne est déjà injectée"}))
        self.assertTrue(s.state()["possibles"]["retablir"])

    def test_a_failed_command_is_reported_and_frees_the_room(self):
        s, live, vm = running_session()
        vm.rc = 1
        s.request("panne", None)
        self.assertTrue(wait(lambda: s.action["etat"] == "echec"))
        self.assertEqual(s.action["message"], "refusé par sudo")
        self.assertFalse(s.injected)
        self.assertFalse(s.busy.locked())

    def test_a_word_the_journal_never_confirms_is_listed_without_timing_anything(self):
        s, live, vm = running_session()
        vm.apply = False
        old = S.CONFIRM_WAIT_S
        S.CONFIRM_WAIT_S = 0.3
        try:
            s.request("panne", None)
            self.assertTrue(wait(lambda: s.action["etat"] == "non_confirmee"))
        finally:
            S.CONFIRM_WAIT_S = old
        e = [x for x in s.tl.events if x["cat"] == "operateur"][-1]
        self.assertEqual((e["type"], e["applique"]), ("panne", None))
        self.assertEqual(s.tl.ops, [])
        self.assertEqual(s.tl.delays(), [])

    def test_stop_waits_for_the_collector_and_checks_the_clean_up(self):
        s, live, vm = running_session()
        old = S.STOP_POLL_S
        S.STOP_POLL_S = 0.05
        try:
            self.assertEqual(s.request("arreter", True)[0], 202)
            self.assertTrue(wait(lambda: s.orch == "arretee"))
        finally:
            S.STOP_POLL_S = old
        self.assertEqual(s.message, "réseau émulé démonté")
        self.assertEqual(s.tick(), "arretee")
        self.assertTrue(s.state()["possibles"]["demarrer"])
        self.assertFalse(s.state()["possibles"]["panne"])


class Separation(unittest.TestCase):
    def test_control_room_and_journal_never_reach_the_diagnostic(self):
        s, live, vm = running_session()
        before = list(live.R.calls)
        self.assertEqual(before, [HEALTHY])
        s.request("panne", None); wait(lambda: not s.busy.locked())
        s.journal_line(json.dumps({"t": time.time(), "debut": True, "scenario": "F-OFF-SW-SEC"}))
        live.ingest(json.dumps({"t": time.time(), "commande": "panne", "appliquee": True}))   # a journal row on the stream
        self.assertEqual(live.R.calls, before)
        live.ingest(line(2, FAULT, time.time()))
        self.assertEqual(live.R.calls, [HEALTHY, FAULT])                  # the input of the contract, and nothing else
        self.assertEqual(live.last["diagnostic"], live.R.R.diagnose(FAULT)[0])

    def test_sources_keep_the_journal_away_from_live_and_the_model(self):
        src = (REPO / "scripts/smartmall_server.py").read_text(encoding="utf-8")
        journal = src[src.index("class JournalStream"):src.index("def make_handler")]
        self.assertNotIn("ingest", journal)
        self.assertNotIn(".diagnose(", src)                      # windows are diagnosed by Live of 7.2 only
        for f in ("diagnostic_6_4.py", "live_server_7_2.py", "replay_server_7_1.py"):
            self.assertNotIn("smartmall_server", (REPO / "scripts" / f).read_text(encoding="utf-8"), f)


def win(n, kind, t_fin, top=None, group=None, recu=1.5):
    causes = [{"rang": 1, "cause": top, "cible": top.split("-", 2)[-1] if top else None, "famille": "EXTINCTION", "objet": None, "score_modele": 0.9}] if top else []
    return {"n": n, "t_debut": t_fin - 16, "t_fin": t_fin, "t_recu": t_fin + recu, "inference_ms": 3.2, "manquantes_avant": [],
            "type_diagnostic": kind, "diagnostic": {"causes": causes, "groupe_accepte": {"causes": group} if group else None}}


class TimelineAndDelays(unittest.TestCase):
    def journal(self, tl, w, t, scenario="F-OFF-SW-SEC", ok=True, offset=2.0, err=0.004):
        tl.journal({"t": t + offset, "commande": w, "scenario": scenario, "appliquee": ok,
                    "t_debut": t + offset, "t_fin": t + offset + 0.1}, offset, err)

    def test_two_categories_real_times_and_the_measured_delays(self):
        tl = S.Timeline()
        tl.window(win(1, "sain", 100))
        self.journal(tl, "panne", 110.0)                 # VM clock 112.0, offset 2.0 -> local 110.0
        tl.window(win(2, "alerte", 116, top="F-CUT-UP1-SW-SEC"))      # alert, wrong cause first
        tl.window(win(3, "alerte", 132, top="F-OFF-SW-SEC"))
        self.journal(tl, "retablir", 140.0)
        tl.window(win(4, "alerte", 148, top="F-ACL-DSW-1"))          # transient alert after the restore: kept
        tl.window(win(5, "sain", 164))
        kinds = [(e["cat"], e["type"]) for e in tl.events]
        self.assertEqual(kinds, [("observe", "premiere"), ("operateur", "panne"), ("observe", "alerte"),
                                 ("observe", "hypothese"), ("operateur", "retablir"), ("observe", "hypothese"), ("observe", "sain")])
        self.assertEqual(tl.events[1]["t"], 110.0)
        self.assertEqual(tl.events[5]["cause"]["cause"], "F-ACL-DSW-1")
        d = {x["mesure"]: x for x in tl.delays()}
        # counted from the end of the application (t_fin of the journal, local 110.1), bounded by its start (110.0)
        self.assertEqual((d["alerte"]["n"], d["alerte"]["delai_s"], d["alerte"]["fermeture_s"]), (2, 7.4, 5.9))
        self.assertEqual((d["alerte"]["delai_min_s"], d["alerte"]["delai_max_s"]), (7.396, 7.504))
        self.assertEqual((d["alerte"]["t_action"], d["alerte"]["t_applique"]), (110.0, 110.1))
        self.assertEqual((d["localisation"]["n"], d["localisation"]["delai_s"]), (3, 23.4))
        self.assertEqual((d["sans_alerte"]["n"], d["sans_alerte"]["delai_s"]), (5, 25.4))
        self.assertAlmostEqual(d["alerte"]["incertitude_s"], 0.104, places=3)     # apply duration + clock offset
        self.assertEqual(d["alerte"]["inference_ms"], 3.2)

    def test_a_delay_without_its_observation_is_unavailable(self):
        tl = S.Timeline()
        tl.window(win(1, "sain", 100))
        self.journal(tl, "panne", 110.0)
        d = {x["mesure"]: x for x in tl.delays()}
        self.assertFalse(d["alerte"]["disponible"])
        self.assertNotIn("delai_s", d["alerte"])
        self.assertEqual(S.Timeline().delays(), [])     # no journal, no action time: nothing is timed

    def test_a_pair_containing_the_injected_cause_localises_it(self):
        tl = S.Timeline()
        self.journal(tl, "panne", 10.0, scenario="F-OFF-POS-A")
        tl.window(win(1, "paire", 20, top="F-CUT-ACC-POS-A", group=["F-CUT-ACC-POS-A", "F-OFF-POS-A"]))
        d = {x["mesure"]: x for x in tl.delays()}
        self.assertEqual(d["localisation"]["n"], 1)

    def test_freshness_missing_windows_and_reconnection_are_observed(self):
        tl = S.Timeline()
        e = win(4, "sain", 100); e["manquantes_avant"] = [3]
        tl.window(e)
        tl.state("a_jour", "perime", 120); tl.state("perime", "interrompu", 125); tl.state("interrompu", "a_jour", 140)
        self.assertEqual([x["type"] for x in tl.events], ["manquante", "premiere", "perime", "interrompu", "reconnexion"])
        self.assertTrue(all(x["cat"] == "observe" for x in tl.events))

    def test_no_delay_is_measured_across_the_end_of_a_run(self):
        tl = S.Timeline()
        self.journal(tl, "retablir", 10.0)
        tl.journal({"t": 40.0 + 2.0, "fin": True}, 2.0, 0.0)
        tl.window(win(9, "sain", 3600.0))              # a window of a later run
        d = {x["mesure"]: x for x in tl.delays()}
        self.assertFalse(d["sans_alerte"]["disponible"])

    def test_a_refused_word_is_logged_without_timing(self):
        tl = S.Timeline()
        self.journal(tl, "retablir", 10.0, ok=False)
        self.assertEqual(tl.events[0]["texte"], "Rétablissement demandé · sans effet")
        self.assertEqual(tl.delays(), [])


class SessionTransitions(unittest.TestCase):
    def test_from_unreachable_vm_to_stopped_session(self):
        clock = Clock()
        vm = FakeVM(reachable=False)
        s, live, _ = session(vm, clock=clock)
        self.assertEqual(s.tick(), "connexion")
        th = threading.Thread(target=s.setup, daemon=True)
        old = S.RETRY_S
        S.RETRY_S = 0.05
        try:
            th.start()
            self.assertTrue(wait(lambda: s.orch == "vm_indisponible"))
            since = s.orch_since
            time.sleep(0.2)                              # several retries: still unavailable, same start time
            self.assertEqual((s.tick(), s.orch_since), ("vm_indisponible", since))
            vm.up = True
            th.join(5)
        finally:
            S.RETRY_S = old
        self.assertEqual((vm.deployed, vm.started), (1, 1))
        self.assertEqual(s.tick(), "demarrage")
        clock.t += 20
        live.ingest(json.dumps({"type": "battement"}))
        self.assertEqual(s.tick(), "attente")
        live.ingest(line(1, HEALTHY, clock.t - 1))
        self.assertEqual(s.tick(), "a_jour")
        live.ingest(json.dumps({"type": "battement"}))
        clock.t += 30; live.ingest(json.dumps({"type": "battement"}))
        self.assertEqual(s.tick(), "perime")
        clock.t += 10
        self.assertEqual(s.tick(), "interrompu")
        live.ingest(json.dumps({"type": "battement"}))
        self.assertEqual(s.tick(), "perime")             # heartbeats again: still stale, not up to date
        live.ingest(line(3, HEALTHY, clock.t - 1))
        self.assertEqual(s.tick(), "a_jour")             # only a new valid window brings it back
        types = [e["type"] for e in s.tl.events]
        self.assertIn("reconnexion", types)
        self.assertEqual(s.state()["texte"], "Données à jour")

    def test_a_restarted_session_waits_for_its_own_first_window(self):
        clock = Clock()
        s, live, vm = session(clock=clock)
        s.setup()
        live.ingest(json.dumps({"type": "battement"})); live.ingest(line(1, HEALTHY, clock.t - 1))
        clock.t += 1
        s.orch = "arretee"
        self.assertEqual(s.tick(), "arretee")
        vm.is_running = False
        s.start()
        self.assertEqual(s.tick(), "demarrage")          # the old heartbeats and window do not count
        clock.t += 1; live.ingest(json.dumps({"type": "battement"}))
        self.assertEqual(s.tick(), "attente")

    def test_the_journal_of_a_previous_run_is_not_part_of_this_session(self):
        clock = Clock(5000.0)
        s, live, vm = session(clock=clock)
        s.setup()                                       # launches the collector at t = 5000
        old = {"t": 1400.0, "commande": "panne", "scenario": "F-OFF-SW-SEC", "appliquee": True, "t_debut": 1400.0, "t_fin": 1400.1}
        s.journal_line(json.dumps({"t": 1390.0, "debut": True}))
        s.journal_line(json.dumps(old))
        self.assertEqual((s.tl.events, s.tl.ops, s.injected), ([], [], False))
        s.journal_line(json.dumps({"t": 5020.0, "debut": True, "scenario": "F-OFF-SW-SEC"}))
        self.assertEqual([e["type"] for e in s.tl.events], ["debut"])

    def test_collector_stopping_unasked_is_seen(self):
        s, live, vm = running_session()
        vm.is_running = False
        s.check_collector()
        self.assertEqual((s.orch, s.message), ("arretee", "le collecteur s'est arrêté sans demande"))
        self.assertEqual(s.tl.events[-1]["type"], "collecteur_arrete")
        self.assertIsNotNone(live.last)                  # the last diagnosis is kept, shown as history

    def test_a_failed_start_is_reported_and_retried(self):
        s, live, vm = session()

        def boom():
            raise SystemExit("collecteur non lancé : sudo: a password is required")
        vm.start = boom
        threading.Thread(target=s.setup, daemon=True).start()
        self.assertTrue(wait(lambda: s.orch == "echec"))
        self.assertIn("sudo", s.message)
        s.stopping.set()

    def test_without_a_vm_the_server_is_a_replay_server(self):
        live = S.SessionLive(CountingReplay())
        s = S.Session(live, None, regie=True)
        self.assertEqual(s.tick(), "sans_vm")
        self.assertEqual(s.request("panne", None), (409, {"erreur": "aucune VM configurée"}))


if __name__ == "__main__":
    unittest.main()
