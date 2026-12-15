#!/usr/bin/env python3
"""SmartMall DT-04: the one local server of the viewer: replay, live session and, on request, the operator control room.

    python scripts/smartmall_server.py                                    # replay only (no VM)
    python scripts/smartmall_server.py --vm USER@HOST --cle KEY           # + live session: collector deployed and started
    python scripts/smartmall_server.py --vm USER@HOST --cle KEY --regie   # + operator control room in the viewer

Usually started by smartmall.ps1. --vm and --cle default to SMARTMALL_VM and SMARTMALL_VM_CLE. Listens on 127.0.0.1 only.

Built on the servers of phases 7.1 and 7.2, reused unchanged: the replay (one Diagnostician loaded once), the live
stream of the VM collector (Live, SSHStream: every window diagnosed on arrival, freshness by the 7.2 rules) and the
VM operations (deploy, start_collector, command_text). Added here:

  * a session: what the live mode is doing, from real events only (VM reachable or not, scripts copied, collector
    launched, first heartbeat, first window, freshness, stop confirmed by the VM);
  * a control room (--regie only): a closed list of actions, the operator words of live_vm_7_2.py plus starting the
    collector; local origin, per-run token, JSON body, one action at a time, confirmation for the ones that stop data;
  * a timeline: operator actions as applied on the VM (its journal, followed over SSH) and what the diagnostic
    observed (diagnosed windows, freshness), kept in two categories, with the delays that both clocks allow.

Separation. The journal and the control room feed the timeline only. Live receives the windows of the stream and
nothing else; diagnose() sees the input of the contract alone, as in 7.2. The highlight in the viewer is driven by
the diagnostic output alone. The delays are computed from both, after the fact, for the operator.

Routes added to those of 7.1 and 7.2:

  GET  /api/session        phase of the live session, its timeline and delays, whether a control room is offered
  GET  /api/regie          control room only: the per-run token and the actions (same origin only)
  POST /api/regie/action   control room only: {"action", "jeton", "confirme"}; 202 accepted, 4xx refused
"""
from __future__ import annotations

import argparse
import hmac
import importlib.util
import json
import os
import secrets
import shlex
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("live_server_7_2", HERE / "live_server_7_2.py")
LS = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(LS)
RS = LS.RS

PHASES = {
    "sans_vm": "Direct non lancé (rejeu seul)",
    "connexion": "Connexion à la VM",
    "vm_indisponible": "VM indisponible",
    "preparation": "Préparation de l'environnement",
    "demarrage": "Collecteur en démarrage",
    "attente": "Attente de la première fenêtre",
    "a_jour": "Données à jour",
    "perime": "Données périmées",
    "interrompu": "Flux interrompu",
    "arret_en_cours": "Arrêt en cours",
    "arretee": "Session arrêtée",
    "echec": "Échec du démarrage",
}
# The closed list of the control room. Each word but "demarrer" is an operator word of live_vm_7_2.py, sent unchanged.
ACTIONS = {
    "demarrer": "Démarrer la session",
    "panne": "Injecter la panne SW-SEC",
    "retablir": "Rétablir le réseau",
    "suspendre": "Suspendre le flux",
    "reprendre": "Reprendre le flux",
    "arreter": "Arrêter la session",
}
CONFIRM = ("suspendre", "arreter")                    # they stop the data of a running session
OPERATOR = {"panne": "Panne injectée", "retablir": "Rétablissement demandé", "suspendre": "Flux suspendu",
            "reprendre": "Flux repris", "arreter": "Arrêt demandé", "perdre": "Fenêtre perdue à dessein"}
CONFIRM_WAIT_S = 10.0                                 # an applied word reaches the journal within ~0.5 s
STOP_WAIT_S = 150.0                                   # the collector ends its window (16 s) then tears the topology down
RETRY_S = 5.0
STOP_POLL_S = 3.0
COLLECTOR = "pgrep -f '[l]ive_vm_7_2.py marche'"      # [l]: the pattern never matches the shell that runs it
ALERT = ("alerte", "paire")


def _cause(c: dict | None) -> dict | None:
    return None if c is None else {k: c.get(k) for k in ("cause", "cible", "famille", "objet")}


class Timeline:
    """Events of the live session, in two categories that never mix: "operateur" (what was done on the VM, at the time
    the VM applied it) and "observe" (what the diagnostic produced, at the time the server received it). Local clock."""

    def __init__(self, maxlen: int = 300):
        self.lock = threading.RLock()
        self.events: list[dict] = []
        self.maxlen, self.version = maxlen, 0
        self.ops: list[dict] = []                     # applied operator actions, with their measured time
        self.wins: list[dict] = []                    # diagnosed windows (what the delays are measured on)
        self.prev_kind = self.prev_top = None
        self.first = False

    def add(self, cat: str, kind: str, t: float, text: str, **extra) -> dict:
        assert cat in ("operateur", "observe")
        e = {"cat": cat, "type": kind, "t": t, "texte": text, **extra}
        with self.lock:
            self.events.append(e)
            self.events.sort(key=lambda x: x["t"])
            del self.events[:-self.maxlen]
            self.version += 1
        return e

    # ---- operator side: one line of the VM journal, VM clock moved to the local one
    def journal(self, row: dict, offset_s: float, offset_err_s: float | None):
        loc = lambda t: t - offset_s
        err = offset_err_s or 0.0
        if row.get("debut") or row.get("fin"):
            t = loc(row["t"])
            with self.lock:                              # a run boundary: no delay is measured across it
                self.ops.append({"w": "debut" if row.get("debut") else "fin", "t": t, "t1": t, "err": 0.0, "u": 0.0, "scenario": None})
            if row.get("debut"):
                return self.add("operateur", "debut", t, "Session démarrée · réseau émulé prêt", scenario=row.get("scenario"))
            return self.add("operateur", "fin", t, "Session arrêtée · réseau émulé démonté")
        elif "commande" in row:
            # The VM logs when it started and when it finished applying the word (t_debut, t_fin). The change takes
            # effect somewhere in between: the event is placed at t_debut, the delays count from t_fin (the change is
            # then certainly in place) and carry the bounds of that interval plus the clock offset error.
            w, ok = row["commande"], bool(row.get("appliquee"))
            t0, t1 = loc(row.get("t_debut", row["t"])), loc(row.get("t_fin", row["t"]))
            text = OPERATOR.get(w, w) + ("" if ok else " · sans effet")
            e = self.add("operateur", w, t0, text, applique=ok, scenario=row.get("scenario"), t_fin_application=t1,
                         incertitude_s=round((t1 - t0) + err, 3), fenetre_en_cours=row.get("fenetre_en_cours"))
            if ok:
                with self.lock:
                    self.ops.append({"w": w, "t": t0, "t1": t1, "err": err, "u": (t1 - t0) + err, "scenario": row.get("scenario")})
            return e
        return None

    def new_run(self):
        """A collector launched by this server: its first window is a first window again."""
        with self.lock:
            self.first, self.prev_kind, self.prev_top = False, None, None

    def unconfirmed(self, word: str, t: float):
        """A word sent by the control room that the journal never confirmed: listed, but it times no delay."""
        self.add("operateur", word, t, OPERATOR.get(word, word) + " · application non confirmée", applique=None)

    # ---- observed side: one diagnosed window of the stream, and the freshness transitions
    def window(self, ev: dict):
        d, k, n = ev["diagnostic"], ev["type_diagnostic"], ev["n"]
        causes = d.get("causes") or []
        top = causes[0] if causes else None
        group = list((d.get("groupe_accepte") or {}).get("causes") or [])
        t = ev["t_recu"]
        for m in ev.get("manquantes_avant") or []:
            self.add("observe", "manquante", t, f"Fenêtre n° {m} manquante", n=m)
        if not self.first:
            self.first = True
            self.add("observe", "premiere", t, "Première fenêtre valide", n=n)
        if k in ALERT and self.prev_kind not in ALERT:
            self.add("observe", "alerte", t, "Alerte détectée", n=n, cause=_cause(top), paire=k == "paire")
        elif k in ALERT and top and self.prev_top and top.get("cause") != self.prev_top:
            self.add("observe", "hypothese", t, "Nouvelle hypothèse principale", n=n, cause=_cause(top))
        elif k == "sain" and self.prev_kind in ALERT:
            self.add("observe", "sain", t, "Fenêtre sans alerte", n=n)
        elif k in ("insuffisante", "invalide") and self.prev_kind != k:
            self.add("observe", k, t, "Diagnostic impossible · " + ("mesures insuffisantes" if k == "insuffisante" else "entrée invalide"), n=n)
        with self.lock:
            self.wins.append({"n": n, "t_debut": ev["t_debut"], "t_fin": ev["t_fin"], "t_recu": t, "kind": k,
                              "top": top and top.get("cause"), "group": group, "inference_ms": ev.get("inference_ms")})
            del self.wins[:-400]
            self.prev_kind, self.prev_top = k, top and top.get("cause")
            self.version += 1

    def state(self, prev: str | None, new: str, t: float):
        if prev == "interrompu" and new in ("attente", "a_jour", "perime"):
            self.add("observe", "reconnexion", t, "Reconnexion du flux")
        elif new == "perime":
            self.add("observe", "perime", t, "Données périmées")
        elif new == "interrompu":
            self.add("observe", "interrompu", t, "Flux interrompu")

    # ---- delays, from the applied actions (journal) and the received windows (stream)
    def delays(self) -> list[dict]:
        with self.lock:
            ops, wins = sorted(self.ops, key=lambda o: o["t"]), list(self.wins)
        out = []
        for i, o in enumerate(ops):
            if o["w"] not in ("panne", "retablir"):
                continue
            # the windows that can answer this action: closed after it, opened before the next opposite action
            stop = next((p["t"] for p in ops[i + 1:] if p["w"] in ("panne", "retablir", "fin", "debut")), float("inf"))
            after = [w for w in wins if w["t_fin"] > o["t"] and w["t_debut"] < stop]
            base = {"action": o["w"], "t_action": o["t"], "t_applique": o["t1"], "application_s": round(o["t1"] - o["t"], 3),
                    "incertitude_s": round(o["u"], 3), "scenario": o["scenario"]}

            def item(kind, w, why):
                if w is None:
                    return base | {"mesure": kind, "disponible": False, "raison": why}
                # from the end of the application to the reception of the window; bounds: the change took effect
                # between t_debut and t_fin of the journal, and the VM clock is known to within err
                return base | {"mesure": kind, "disponible": True, "n": w["n"], "delai_s": round(w["t_recu"] - o["t1"], 2),
                               "delai_min_s": round(w["t_recu"] - o["t1"] - o["err"], 3),
                               "delai_max_s": round(w["t_recu"] - o["t"] + o["err"], 3),
                               "fermeture_s": round(w["t_fin"] - o["t1"], 2), "inference_ms": w["inference_ms"]}
            if o["w"] == "panne":
                al = next((w for w in after if w["kind"] in ALERT), None)
                loc = next((w for w in after if o["scenario"] and (w["top"] == o["scenario"] or o["scenario"] in w["group"])), None)
                out.append(item("alerte", al, "aucune fenêtre en alerte reçue après l'injection"))
                out.append(item("localisation", loc, "la cause injectée n'est pas encore au rang 1"))
            else:
                ok = next((w for w in after if w["kind"] == "sain"), None)
                out.append(item("sans_alerte", ok, "aucune fenêtre sans alerte reçue après le rétablissement"))
        return out

    def export(self) -> dict:
        with self.lock:
            return {"evenements": list(self.events), "delais": self.delays(), "version": self.version}


class VMOps:
    """The VM operations of 7.2, unchanged; one object so that tests can stand in for the VM."""

    def __init__(self, vm: str, key: str | None, repo: str = LS.REMOTE_REPO, remote_dir: str = LS.REMOTE_DIR):
        self.vm, self.key, self.repo, self.dir = vm, key, repo, remote_dir
        self.ssh = LS.ssh_base(vm, key)

    def reachable(self) -> bool:
        return LS.reachable(self.vm, self.key)

    def deploy(self):
        LS.deploy(self.vm, self.key, self.repo)

    def start(self) -> str:
        return LS.start_collector(self.vm, self.key, self.repo, self.dir)

    def running(self) -> bool:
        return LS.remote(self.ssh, COLLECTOR, timeout=20).returncode == 0

    def command(self, word: str) -> tuple[int, str]:
        r = LS.remote(self.ssh, LS.command_text(word, self.repo, self.dir), timeout=40)
        return r.returncode, (r.stderr or r.stdout).strip()

    def leftovers(self) -> dict:
        r = LS.remote(self.ssh, "echo $(ip netns list | wc -l) $(sudo -n ovs-vsctl list-br 2>/dev/null | wc -l)", timeout=20)
        ns, br = (r.stdout.split() + ["?", "?"])[:2]
        return {"namespaces": ns, "bridges": br}


class SessionLive(LS.Live):
    """Live of 7.2 with one hook: each diagnosed window is also handed to the session timeline (after diagnosis)."""

    def __init__(self, R, clock=time.time):
        super().__init__(R, clock)
        self.session = None

    def _window(self, m: dict, t_recu: float) -> dict:
        ev = super()._window(m, t_recu)
        if self.session is not None:
            self.session.on_window(ev)
        return ev

    def snapshot(self) -> dict:
        s = super().snapshot()
        if self.session is not None:
            s["session"] = self.session.state()
            s["chronologie"] = self.session.tl.export()
        return s


class Session:
    def __init__(self, live: SessionLive, ops: VMOps | None, regie: bool = False, deployer: bool = True,
                 demarrer: bool = True, clock=time.time):
        self.live, self.ops, self.clock = live, ops, clock
        self.regie, self.deployer, self.demarrer = regie, deployer, demarrer
        self.tl = Timeline()
        self.lock = threading.RLock()
        self.busy = threading.Lock()                   # one control-room action at a time
        self.orch, self.orch_since, self.message = ("connexion" if ops else "sans_vm"), clock(), None
        self.phase_name, self.phase_since = None, clock()
        self.started_at = 0.0                          # heartbeats and windows older than this belong to a previous run
        self.injected = self.suspended = False         # as the VM journal says
        self.action = None
        self.token = secrets.token_urlsafe(24) if regie else None
        self.journal_seen: set[str] = set()
        self.health_at = 0.0
        self.stopping = threading.Event()
        live.session = self

    # ---- orchestration
    def set_orch(self, name: str, message: str | None = None):
        with self.lock:
            if name != self.orch:
                self.orch, self.orch_since = name, self.clock()
            self.message = message
        self.tick()

    def setup(self):
        """Reach the VM, copy the scripts, start the collector; retried while the VM does not answer or a step fails."""
        while not self.stopping.is_set():
            if self.orch != "vm_indisponible":            # retries keep the phase and its elapsed time
                self.set_orch("connexion")
            if not self.ops.reachable():
                self.set_orch("vm_indisponible", "la VM ne répond pas en SSH ; nouvel essai toutes les 5 s")
                self.stopping.wait(RETRY_S)
                continue
            try:
                if self.ops.running():
                    self.set_orch("en_marche", "collecteur déjà en marche")
                    return
                if not self.demarrer:
                    self.set_orch("arretee", "collecteur à l'arrêt")
                    return
                self.start()
                return
            except (OSError, subprocess.SubprocessError, SystemExit) as e:
                self.set_orch("echec", f"{e} ; nouvel essai dans 15 s")
                self.stopping.wait(15.0)

    def start(self):
        self.set_orch("preparation", "copie des scripts du collecteur" if self.deployer else None)
        if self.deployer:
            self.ops.deploy()
        with self.lock:
            self.started_at = self.clock()
        self.tl.new_run()
        said = self.ops.start()
        self.set_orch("demarrage", f"collecteur {said}")

    # ---- inputs
    def on_window(self, ev: dict):
        self.tl.window(ev)
        self.live.broadcast({"type": "chronologie", **self.tl.export()})

    def journal_line(self, text: str):
        text = text.strip()
        if not text or text in self.journal_seen:
            return
        try:
            row = json.loads(text)
        except ValueError:
            return
        self.journal_seen.add(text)
        with self.live.lock:
            off, err = self.live.offset_s, self.live.offset_err_s
        # The journal file is the previous run's until the collector this server launched truncates it: older lines
        # belong to that run and are not part of this session.
        with self.lock:
            since = self.started_at
        if since and isinstance(row.get("t"), (int, float)) and row["t"] - off < since - 2.0:
            return
        e = self.tl.journal(row, off, err)
        w = row.get("commande")
        if w and row.get("appliquee"):
            with self.lock:
                if w in ("panne", "retablir"):
                    self.injected = w == "panne"
                elif w in ("suspendre", "reprendre"):
                    self.suspended = w == "suspendre"
        if row.get("debut"):
            with self.lock:
                self.injected = self.suspended = False
        if e is not None or row.get("debut") or row.get("fin"):
            self.live.broadcast({"type": "chronologie", **self.tl.export()})

    # ---- phase
    def phase(self, s: dict | None = None) -> str:
        with self.lock:
            o, since = self.orch, self.started_at
        if o in ("sans_vm", "connexion", "vm_indisponible", "preparation", "echec", "arretee", "arret_en_cours"):
            return o
        L = self.live
        with L.lock:
            last_msg, last = L.last_msg, L.last
        e = (s or L.evaluate())["etat"]
        if last_msg is None or last_msg < since:
            return "demarrage"
        if last is None or last["t_recu"] < since:
            return "interrompu" if e == "interrompu" else "attente"
        return e

    def tick(self):
        s = self.live.tick()
        p = self.phase(s)
        now = self.clock()
        with self.lock:
            prev = self.phase_name
            if p != prev:
                self.phase_name, self.phase_since = p, now
            if self.orch == "demarrage" and p not in ("demarrage", "interrompu"):
                self.orch = "en_marche"
        if p != prev and prev is not None:
            self.tl.state(prev, p, now)
            self.live.broadcast({"type": "chronologie", **self.tl.export()})
        if p == "interrompu" and self.ops and now - self.health_at > 15 and not self.busy.locked():
            self.health_at = now
            threading.Thread(target=self.check_collector, daemon=True).start()
        self.live.broadcast({"type": "session", **self.state()})
        return p

    def check_collector(self):
        """The stream is silent: the VM is down, or its collector stopped without being asked."""
        try:
            if not self.ops.reachable():
                with self.lock:
                    self.message = "VM injoignable ; le flux reprendra seul quand elle répondra"
                return
            if not self.ops.running() and self.orch in ("en_marche", "demarrage"):
                self.tl.add("observe", "collecteur_arrete", self.clock(), "Collecteur arrêté sans demande")
                self.set_orch("arretee", "le collecteur s'est arrêté sans demande")
        except (OSError, subprocess.SubprocessError):
            pass

    def state(self) -> dict:
        p = self.phase_name or self.phase()
        with self.lock:
            out = {"phase": p, "texte": PHASES[p], "depuis": self.phase_since, "maintenant": self.clock(),
                   "message": self.message, "vm": self.ops is not None, "regie": self.regie}
            if self.regie:
                out |= {"injecte": self.injected, "suspendu": self.suspended, "action": self.action,
                        "possibles": {a: self.refusal(a, p) is None for a in ACTIONS},
                        "refus": {a: self.refusal(a, p) for a in ACTIONS}}
        return out

    # ---- control room
    def refusal(self, action: str, phase: str | None = None) -> str | None:
        phase = phase or self.phase_name or self.phase()
        if self.ops is None:
            return "aucune VM configurée"
        if self.action and self.action["etat"] in ("en_cours", "envoyee"):
            return "une action est déjà en cours"
        o = self.orch
        if action == "demarrer":
            return None if o in ("arretee", "echec") else "la session est déjà lancée"
        if o == "arret_en_cours":
            return "arrêt en cours"
        if o not in ("demarrage", "en_marche"):
            return "aucune session en cours"
        if action == "arreter":
            return None
        if phase == "demarrage":
            return "le collecteur n'est pas encore prêt"
        if action == "panne":
            return "la panne est déjà injectée" if self.injected else None
        if action == "retablir":
            return None if self.injected else "aucune panne injectée"
        if action == "suspendre":
            return "le flux est déjà suspendu" if self.suspended else None
        if action == "reprendre":
            return None if self.suspended else "le flux n'est pas suspendu"
        return "action inconnue"

    def request(self, action: str, confirmed: bool) -> tuple[int, dict]:
        if action not in ACTIONS:
            return 400, {"erreur": "action inconnue"}
        if action in CONFIRM and confirmed is not True:
            return 428, {"erreur": "confirmation requise", "action": action}
        if not self.busy.acquire(blocking=False):
            return 409, {"erreur": "une action est déjà en cours"}
        why = self.refusal(action)
        if why:
            self.busy.release()
            return 409, {"erreur": why}
        with self.lock:
            accepted = self.action = {"action": action, "texte": ACTIONS[action], "etat": "en_cours", "t": self.clock(), "message": None}
        threading.Thread(target=self._execute, args=(action,), daemon=True).start()
        self.tick()
        return 202, {"action": dict(accepted)}

    def _done(self, etat: str, message: str | None = None):
        with self.lock:
            self.action = dict(self.action, etat=etat, message=message, t_fin=self.clock())

    def _execute(self, action: str):
        try:
            if action == "demarrer":
                try:
                    if not self.ops.reachable():
                        self.set_orch("vm_indisponible", "la VM ne répond pas en SSH")
                        return self._done("echec", "VM injoignable")
                    self.start()
                    self._done("appliquee")
                except (OSError, subprocess.SubprocessError, SystemExit) as e:
                    self.set_orch("echec", str(e))
                    self._done("echec", str(e))
                return
            t0 = self.clock()
            rc, msg = self.ops.command(action)
            if rc != 0:
                return self._done("echec", msg or f"code {rc}")
            self._done("envoyee")
            if action == "arreter":
                self.set_orch("arret_en_cours", "fin de la fenêtre en cours, puis démontage du réseau émulé")
            row = self._confirmation(action, t0)
            if row is None:
                self.tl.unconfirmed(action, t0)
                self._done("non_confirmee", "envoyée, mais le journal de la VM ne l'a pas confirmée")
            else:
                self._done("appliquee" if row.get("appliquee") else "sans_effet")
            if action == "arreter":
                self._await_stop()
        except (OSError, subprocess.SubprocessError) as e:
            self._done("echec", str(e))
        finally:
            self.busy.release()
            self.tick()

    def _confirmation(self, word: str, t0: float) -> dict | None:
        end = time.monotonic() + CONFIRM_WAIT_S
        while time.monotonic() < end:
            with self.tl.lock:
                for e in reversed(self.tl.events):
                    if e["cat"] == "operateur" and e["type"] == word and e.get("applique") is not None and e["t"] >= t0 - 5:
                        return {"appliquee": e["applique"]}
            time.sleep(0.2)
        return None

    def _await_stop(self):
        end = time.monotonic() + STOP_WAIT_S
        while time.monotonic() < end:
            if not self.ops.running():
                left = self.ops.leftovers()
                clean = left["namespaces"] == "0" and left["bridges"] == "0"
                self.set_orch("arretee", "réseau émulé démonté" if clean else
                              f"collecteur arrêté ; restes : {left['namespaces']} namespaces, {left['bridges']} bridges")
                return
            time.sleep(STOP_POLL_S)
        self.set_orch("echec", "le collecteur ne s'est pas arrêté dans le délai")


class JournalStream:
    """Follows DIR/direct/journal.jsonl on the VM (operator words as applied, start and end of the run) for the timeline.
    Read by the session only: never by Live, never by the diagnostic."""

    def __init__(self, session: Session, ssh: list[str], remote_dir: str = LS.REMOTE_DIR):
        self.session, self.ssh, self.dir = session, ssh, remote_dir
        self.proc = None
        self.stopped = threading.Event()

    def run(self):
        path = shlex.quote(f"{self.dir}/direct/journal.jsonl")
        while not self.stopped.is_set():
            try:
                self.proc = subprocess.Popen(self.ssh + [f"tail -n +1 -F {path} 2>/dev/null"], stdin=subprocess.DEVNULL,
                                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                             encoding="utf-8", bufsize=1)
                for line in self.proc.stdout:
                    self.session.journal_line(line)
                self.proc.wait()
            except (OSError, subprocess.SubprocessError):
                pass
            self.stopped.wait(2.0)

    def stop(self):
        self.stopped.set()
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()


def make_handler(R, live: SessionLive, session: Session, port: int, quiet: bool = False):
    Base = LS.make_handler(R, live, quiet)
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    origins = {f"http://{h}" for h in hosts}

    class H(Base):
        server_version = "SmartMall/DT-04"

        def _local(self) -> str | None:
            """Why a control-room request is refused, or None. Same machine, same page, nothing from another site."""
            if self.headers.get("Host") not in hosts:
                return "hôte non autorisé"
            if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin"):
                return "requête d'un autre site"
            origin = self.headers.get("Origin")
            if self.command == "POST" and origin not in origins:
                return "origine non autorisée"
            if origin is not None and origin not in origins:
                return "origine non autorisée"
            return None

        def do_GET(self):
            path = unquote(urlparse(self.path).path)
            if path == "/api/session":
                return self._json(200, {**session.state(), "chronologie": session.tl.export()})
            if path == "/api/regie":
                if not session.regie:
                    return self._json(404, {"erreur": "régie non activée (option --regie)"})
                why = self._local()
                if why:
                    return self._json(403, {"erreur": why})
                return self._json(200, {"jeton": session.token, "actions": ACTIONS, "confirmer": list(CONFIRM)})
            return super().do_GET()

        def do_POST(self):
            if urlparse(self.path).path != "/api/regie/action":
                return super().do_POST()
            if not session.regie:
                return self._json(404, {"erreur": "régie non activée (option --regie)"})
            why = self._local()
            if why:
                return self._json(403, {"erreur": why})
            if (self.headers.get("Content-Type") or "").split(";")[0].strip() != "application/json":
                return self._json(415, {"erreur": "corps JSON attendu"})
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > 4096:
                return self._json(400, {"erreur": "corps absent ou trop grand"})
            try:
                body = json.loads(self.rfile.read(n).decode("utf-8"))
                action, jeton = body["action"], body["jeton"]
            except (ValueError, KeyError, TypeError, UnicodeDecodeError):
                return self._json(400, {"erreur": "attendu : {action, jeton, confirme}"})
            if not isinstance(jeton, str) or not hmac.compare_digest(jeton, session.token):
                return self._json(403, {"erreur": "jeton invalide"})
            if not isinstance(action, str):
                return self._json(400, {"erreur": "action inconnue"})
            code, out = session.request(action, body.get("confirme"))
            return self._json(code, out)

    return H


def serve(port: int, live: SessionLive, session: Session, quiet: bool = False):
    httpd = RS.ThreadingHTTPServer(("127.0.0.1", port), make_handler(live.R, live, session, port, quiet))
    httpd.daemon_threads = True
    httpd.replay, httpd.live, httpd.session = live.R, live, session
    return httpd


def watchdog(session: Session, stop: threading.Event):
    while not stop.wait(1.0):
        session.tick()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--vm", default=os.environ.get("SMARTMALL_VM"), help="utilisateur@adresse de la VM (SMARTMALL_VM)")
    ap.add_argument("--cle", default=os.environ.get("SMARTMALL_VM_CLE"), help="clé SSH (SMARTMALL_VM_CLE)")
    ap.add_argument("--port", type=int, default=8767)
    ap.add_argument("--regie", action="store_true", help="proposer la régie opérateur dans le viewer")
    ap.add_argument("--rejeu", action="store_true", help="rejeu seul, même si SMARTMALL_VM est défini")
    ap.add_argument("--sans-deploiement", action="store_true", help="ne pas recopier les scripts du collecteur")
    ap.add_argument("--sans-demarrage", action="store_true", help="suivre le collecteur sans le lancer")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    live = SessionLive(RS.Replay())
    ops = VMOps(a.vm, a.cle) if a.vm and not a.rejeu else None
    session = Session(live, ops, regie=a.regie and ops is not None, deployer=not a.sans_deploiement,
                      demarrer=not a.sans_demarrage)
    try:
        httpd = serve(a.port, live, session, a.quiet)
    except OSError as e:
        print(f"port {a.port} indisponible : {e}", file=sys.stderr, flush=True)
        return 3
    stop = threading.Event()
    threads = [threading.Thread(target=watchdog, args=(session, stop), daemon=True)]
    stream = journal = None
    if ops:
        stream = LS.SSHStream(live, ops.ssh)
        journal = JournalStream(session, ops.ssh)
        threads += [threading.Thread(target=f, daemon=True) for f in (stream.run, journal.run, session.setup)]
    for t in threads:
        t.start()
    mode = "direct + rejeu" + (" + régie" if session.regie else "") if ops else "rejeu seul (aucune VM configurée)"
    print(f"SmartMall prêt en {time.perf_counter() - t0:.2f} s · {mode} · modèle chargé une fois en {live.R.load_s:.2f} s", flush=True)
    print(f"http://127.0.0.1:{a.port}/", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set(); session.stopping.set()
        for s in (stream, journal):
            if s:
                s.stop()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
