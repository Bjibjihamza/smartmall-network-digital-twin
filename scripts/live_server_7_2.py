#!/usr/bin/env python3
"""SmartMall Enterprise, phase 7.2: live diagnostic of the VM collector in the Enterprise viewer.

    python scripts/live_server_7_2.py --vm USER@HOST --cle KEY --deployer --demarrer   # http://127.0.0.1:8767/#direct
    python scripts/live_server_7_2.py --vm USER@HOST --cle KEY commande panne           # operator, from another terminal

--vm and --cle default to the environment variables SMARTMALL_VM and SMARTMALL_VM_CLE.

One Python process, the replay server of phase 7.1 (scripts/replay_server_7_1.py) extended:

  * it loads Diagnostician() once (model frozen in 8fa3958) and still serves the replay routes;
  * it follows, over SSH, the stream that the collector of the VM writes (scripts/live_vm_7_2.py): one line per
    closed window, holding the input of the contract only, and a heartbeat every second;
  * every window is diagnosed as soon as it arrives, by that same Diagnostician, and pushed to the browsers
    (Server-Sent Events). Nothing else reaches the model or the highlight: the operator's commands (inject,
    restore) and the VM's journal stay on the VM and are never read by this process;
  * a watchdog says whether the screen is up to date, stale (the next window is overdue or a window is missing)
    or interrupted (no line at all, or the SSH stream ended). Only a new valid window brings it back up to date.

Routes added to those of 7.1:

  GET  /api/direct/etat      state of the stream, last window and its diagnostic, history, clock offset, delays
  GET  /api/direct/flux      Server-Sent Events: "fenetre" (one diagnosed window), "etat" (freshness, every second)
  POST /api/direct/affiche   the browser says when it drew window n (to measure close -> browser update)

Times: the VM stamps its windows with its clock; the offset between the two clocks is measured over the SSH
connection (the sample with the shortest round trip, uncertainty half of it) and every VM time is converted to
the local clock before any delay is computed.
"""
from __future__ import annotations

import argparse
import collections
import importlib.util
import json
import os
import queue
import shlex
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

HERE = Path(__file__).resolve().parent
REPO = HERE.parent

_spec = importlib.util.spec_from_file_location("replay_server_7_1", HERE / "replay_server_7_1.py")
RS = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(RS)

REMOTE_DIR = "/tmp/sml_72"                       # working folder of the live collector on the VM
REMOTE_REPO = "sml-72"                           # copy of the scripts on the VM, relative to the home folder
NOMINAL_PERIOD_S = 16.0                          # WINDOW_MIN_S of the campaign
LATE_MARGIN_S = 4.0                              # a window is overdue this long after its expected close + publication
SILENCE_S = 4.0                                  # no line at all (heartbeats every second) for this long: interrupted
HISTORY = 40
DEPLOY = ["live_vm_7_2.py", "enterprise_campaign.py", "enterprise_fault_pilots.py", "enterprise_integrated_trial.py",
          "enterprise_payment_trial.py", "enterprise_camera_trial.py", "enterprise_parking_trial.py",
          "enterprise_wifi_trial.py", "enterprise_diagnostic_inputs.py", "build_fault_catalog.py"]
STATES = {
    "attente": "en attente de la première fenêtre",
    "a_jour": "à jour",
    "perime": "données périmées",
    "interrompu": "flux interrompu",
}


def ssh_base(vm: str, key: str | None) -> list[str]:
    a = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=2", "-o", "ServerAliveCountMax=2"]
    if key:
        a += ["-i", key]
    return a + [vm]


def kind_of(diag: dict) -> str:
    """Same classes as SMDiagnostic.kind() in the viewer."""
    if diag.get("statut") == "entree_invalide":
        return "invalide"
    if diag.get("statut") == "entree_insuffisante":
        return "insuffisante"
    if not (diag.get("detection") or {}).get("alerte"):
        return "sain"
    return "paire" if diag.get("groupe_accepte") else "alerte"


class Live:
    """The stream of one VM collector, its diagnoses and its freshness. Transport-free: lines are given to ingest()."""

    def __init__(self, R, clock=time.time):
        self.R, self.clock = R, clock
        self.lock = threading.RLock()
        self.offset_s, self.offset_err_s = 0.0, None   # VM clock - local clock
        self.connected, self.connections, self.connected_at = False, 0, None
        self.last_msg = None                           # local time of the last line (heartbeat or window)
        self.last = None                               # last diagnosed window (full event)
        self.history = collections.deque(maxlen=HISTORY)
        self.missing: list[int] = []
        self.fins: collections.deque = collections.deque(maxlen=6)
        self.delays: list[dict] = []
        self.state_name, self.state_since = "attente", clock()
        self.clients: list[queue.Queue] = []

    # ---- input
    def ingest(self, text: str, t_local: float | None = None):
        t_local = self.clock() if t_local is None else t_local
        try:
            m = json.loads(text)
        except ValueError:
            return None
        with self.lock:
            self.last_msg = t_local
        if m.get("type") != "fenetre":
            return None
        return self._window(m, t_local)

    def _window(self, m: dict, t_recu: float) -> dict:
        n = int(m["n"])
        out, ms = self.R.diagnose(m["entree"])
        t_diag = self.clock()
        with self.lock:
            prev = self.last["n"] if self.last else None
            gap = list(range(prev + 1, n)) if prev is not None and n > prev + 1 else []
            self.missing += gap
            local = lambda t: t - self.offset_s
            ev = {"type": "fenetre", "n": n, "fenetre": m["entree"].get("fenetre"),
                  "t_debut": local(m["t_debut"]), "t_fin": local(m["t_fin"]), "t_publie": local(m["t_publie"]),
                  "t_recu": t_recu, "t_diagnostic": t_diag, "inference_ms": round(ms, 2),
                  "manquantes_avant": gap, "type_diagnostic": kind_of(out), "diagnostic": out}
            self.fins.append(ev["t_fin"])
            self.last = ev
            for k in gap:
                self.history.append({"n": k, "type": "manquante"})
            top = out["causes"][0]["cause"] if out.get("causes") else None
            self.history.append({"n": n, "type": ev["type_diagnostic"], "cause": top, "t_fin": ev["t_fin"]})
            self.delays.append({"n": n, "t_fin": ev["t_fin"], "t_publie": ev["t_publie"], "t_recu": t_recu,
                                "t_diagnostic": t_diag, "inference_ms": round(ms, 2), "type": ev["type_diagnostic"],
                                "cause": top, "t_affiche": None})
        self.broadcast(ev)
        self.tick()
        return ev

    def shown(self, n: int, t_shown: float) -> bool:
        with self.lock:
            d = next((x for x in reversed(self.delays) if x["n"] == n), None)
            if d is None or d["t_affiche"] is not None:
                return False
            d["t_affiche"] = t_shown
        return True

    # ---- freshness
    def period(self) -> float:
        f = list(self.fins)
        if len(f) < 3:
            return NOMINAL_PERIOD_S
        return statistics.median(b - a for a, b in zip(f, f[1:]))

    def evaluate(self, now: float | None = None) -> dict:
        now = self.clock() if now is None else now
        with self.lock:
            last, last_msg, connected = self.last, self.last_msg, self.connected
        per = self.period()
        silence = None if last_msg is None else now - last_msg
        age = None if last is None else now - last["t_fin"]
        due = None if last is None else last["t_fin"] + per + (last["t_publie"] - last["t_fin"]) + LATE_MARGIN_S
        # Connected but nothing ever received: the VM answers SSH and its collector is still setting up (cold start,
        # about 20 s) -> waiting. Once lines have come, silence means the stream stopped.
        if not connected:
            name = "interrompu" if (last is not None or self.connections > 0) else "attente"
        elif silence is None:
            name = "attente"
        elif silence > SILENCE_S:
            name = "interrompu"
        elif last is None:
            name = "attente"
        elif now > due:
            name = "perime"
        else:
            name = "a_jour"
        return {"type": "etat", "etat": name, "texte": STATES[name], "maintenant": now, "connecte": connected,
                "silence_s": None if silence is None else round(silence, 1), "age_fenetre_s": None if age is None else round(age, 1),
                "derniere_fenetre": last and last["n"], "attendue_avant": due, "periode_s": round(per, 2),
                "manquantes": list(self.missing[-10:]), "depuis": self.state_since if name == self.state_name else now}

    def tick(self, now: float | None = None) -> dict:
        s = self.evaluate(now)
        with self.lock:
            if s["etat"] != self.state_name:
                self.state_name, self.state_since = s["etat"], s["maintenant"]
                s["depuis"] = self.state_since
        self.broadcast(s)
        return s

    # ---- output
    def broadcast(self, ev: dict):
        with self.lock:
            clients = list(self.clients)
        for q in clients:
            try:
                q.put_nowait(ev)
            except queue.Full:
                pass

    def subscribe(self) -> queue.Queue:
        q = queue.Queue(maxsize=200)
        with self.lock:
            self.clients.append(q)
        q.put(self.snapshot())
        return q

    def unsubscribe(self, q):
        with self.lock:
            if q in self.clients:
                self.clients.remove(q)

    def snapshot(self) -> dict:
        s = self.evaluate()
        with self.lock:
            return {"type": "instantane", "etat": s, "derniere": self.last, "historique": list(self.history),
                    "horloge": {"decalage_vm_moins_local_s": round(self.offset_s, 4),
                                "incertitude_s": None if self.offset_err_s is None else round(self.offset_err_s, 4)},
                    "connexions": self.connections, "interfaces": self.R.replays["interfaces"],
                    "serveur": self.R.state() | {"mode": "direct"}}

    def report(self) -> dict:
        s = self.evaluate()
        with self.lock:
            return {"etat": s, "delais": [dict(d) for d in self.delays], "manquantes": list(self.missing),
                    "horloge": {"decalage_vm_moins_local_s": self.offset_s, "incertitude_s": self.offset_err_s}}


class SSHStream:
    """Follows DIR/direct/flux.jsonl on the VM with `tail -F` over SSH; reconnects; measures the clock offset."""

    def __init__(self, live: Live, ssh: list[str], remote_dir: str = REMOTE_DIR):
        self.live, self.ssh, self.remote_dir = live, ssh, remote_dir
        self.proc = None
        self.stopped = threading.Event()

    def measure_offset(self, samples: int = 12):
        code = "import sys,time\nfor l in sys.stdin:\n    print(repr(time.time()), flush=True)\n"
        p = subprocess.Popen(self.ssh + ["python3", "-u", "-c", shlex.quote(code)], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, text=True, bufsize=1)
        best = None
        try:
            for _ in range(samples):
                t0 = time.time()
                p.stdin.write("x\n"); p.stdin.flush()
                vm = float(p.stdout.readline())
                t1 = time.time()
                if best is None or t1 - t0 < best[0]:
                    best = (t1 - t0, vm - (t0 + t1) / 2)
        finally:
            p.stdin.close(); p.wait(5)
        with self.live.lock:
            self.live.offset_s, self.live.offset_err_s = best[1], best[0] / 2
        return best

    def run(self):
        while not self.stopped.is_set():
            try:
                self.measure_offset()
            except (OSError, ValueError, TypeError, subprocess.SubprocessError):
                # no answer over SSH: the VM is down or unreachable. The stream is not opened (an ssh still trying to
                # connect would look connected); the screen says interrupted, and this is tried again in 2 s.
                with self.live.lock:
                    self.live.connected = False
                    self.live.connections += 1
                self.live.tick()
                self.stopped.wait(2.0)
                continue
            path =shlex.quote(f"{self.remote_dir}/direct/flux.jsonl")
            self.proc = subprocess.Popen(self.ssh + [f"tail -n 0 -F {path} 2>/dev/null"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, text=True, encoding="utf-8", bufsize=1)
            with self.live.lock:
                self.live.connected, self.live.connected_at = True, time.time()
                self.live.connections += 1
            for line in self.proc.stdout:
                if line.strip():
                    self.live.ingest(line)
            self.proc.wait()
            with self.live.lock:
                self.live.connected = False
            self.live.tick()
            self.stopped.wait(2.0)

    def stop(self):
        self.stopped.set()
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()


def make_handler(R, live: Live, quiet: bool = False):
    Base = RS.make_handler(R, quiet)

    class H(Base):
        server_version = "SmartMallLive/7.2"

        def do_GET(self):
            path = unquote(urlparse(self.path).path)
            if path == "/api/direct/etat":
                return self._json(200, live.snapshot())
            if path == "/api/direct/mesures":
                return self._json(200, live.report())
            if path == "/api/direct/flux":
                return self._sse()
            return super().do_GET()

        def _sse(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            q = live.subscribe()
            try:
                while True:
                    try:
                        ev = q.get(timeout=15)
                    except queue.Empty:
                        self.wfile.write(b": rien\n\n"); self.wfile.flush(); continue
                    self.wfile.write(f"event: {ev['type']}\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n".encode("utf-8"))
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            finally:
                live.unsubscribe(q)

        def do_POST(self):
            if urlparse(self.path).path != "/api/direct/affiche":
                return super().do_POST()
            n = int(self.headers.get("Content-Length") or 0)
            try:
                body = json.loads(self.rfile.read(min(n, 4096)).decode("utf-8"))
                ok = live.shown(int(body["n"]), float(body["t_affiche"]))
            except (ValueError, KeyError, TypeError, UnicodeDecodeError):
                return self._json(400, {"erreur": "attendu : {n, t_affiche}"})
            return self._json(200, {"enregistre": ok})

    return H


def serve(port: int, live: Live, quiet: bool = False):
    httpd = RS.ThreadingHTTPServer(("127.0.0.1", port), make_handler(live.R, live, quiet))
    httpd.daemon_threads = True
    httpd.replay, httpd.live = live.R, live
    return httpd


def watchdog(live: Live, stop: threading.Event):
    while not stop.wait(1.0):
        live.tick()


def remote(ssh: list[str], cmd: str, timeout=60) -> subprocess.CompletedProcess:
    # stdin closed: an ssh or scp started without a console (an IDE, a launcher) must never wait on its input
    return subprocess.run(ssh + [cmd], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)


def reachable(vm: str, key: str | None) -> bool:
    try:
        return remote(ssh_base(vm, key), "true", timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def deploy(vm: str, key: str | None, repo: str = REMOTE_REPO) -> None:
    ssh = ssh_base(vm, key)
    remote(ssh, f"mkdir -p {repo}/scripts {repo}/docs/enterprise_study/fault_catalog")
    scp = ["scp", "-q", "-o", "BatchMode=yes"] + (["-i", key] if key else [])
    subprocess.run(scp + [str(HERE / f) for f in DEPLOY] + [f"{vm}:{repo}/scripts/"], check=True, stdin=subprocess.DEVNULL, timeout=120)
    subprocess.run(scp + [str(REPO / "docs/enterprise_study/fault_catalog/catalog.json"),
                          f"{vm}:{repo}/docs/enterprise_study/fault_catalog/"], check=True, stdin=subprocess.DEVNULL, timeout=120)


def start_collector(vm: str, key: str | None, repo: str = REMOTE_REPO, remote_dir: str = REMOTE_DIR) -> str:
    ssh = ssh_base(vm, key)
    if remote(ssh, "pgrep -f 'live_vm_7_2.py marche'").returncode == 0:
        return "déjà en marche"
    d = shlex.quote(remote_dir)
    r = remote(ssh, f"cd {repo} && sudo -n mkdir -p {d} && (sudo -n nohup python3 -B scripts/live_vm_7_2.py marche "
                    f"--dir {d} > {d}.log 2>&1 &) && echo lance")
    if r.returncode != 0:
        raise SystemExit(f"collecteur non lancé : {r.stderr.strip()}")
    return "lancé"


def command_text(word: str, repo: str = REMOTE_REPO, remote_dir: str = REMOTE_DIR) -> str:
    """The shell line, run on the VM, that hands one operator word to the collector (DIR/commande)."""
    return (f"cd {repo} && sudo -n python3 -B scripts/live_vm_7_2.py commande {shlex.quote(word)} "
            f"--dir {shlex.quote(remote_dir)}")


def command(vm: str, key: str | None, word: str, repo: str = REMOTE_REPO, remote_dir: str = REMOTE_DIR) -> int:
    r = remote(ssh_base(vm, key), command_text(word, repo, remote_dir))
    sys.stdout.write(r.stdout); sys.stderr.write(r.stderr)
    return r.returncode


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("action", nargs="?", default="serveur", choices=["serveur", "commande"])
    ap.add_argument("mot", nargs="?", choices=["panne", "retablir", "perdre", "suspendre", "reprendre", "arreter"])
    ap.add_argument("--vm", default=os.environ.get("SMARTMALL_VM"), help="utilisateur@adresse de la VM (SMARTMALL_VM)")
    ap.add_argument("--cle", default=os.environ.get("SMARTMALL_VM_CLE"), help="clé SSH (SMARTMALL_VM_CLE)")
    ap.add_argument("--port", type=int, default=8767)
    ap.add_argument("--deployer", action="store_true", help="copier les scripts du collecteur dans la VM")
    ap.add_argument("--demarrer", action="store_true", help="lancer le collecteur continu dans la VM s'il ne tourne pas")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    if not a.vm:
        ap.error("--vm utilisateur@adresse (ou SMARTMALL_VM) est requis")
    if a.action == "commande":
        if not a.mot:
            ap.error("commande : panne, retablir, perdre, suspendre, reprendre ou arreter")
        return command(a.vm, a.cle, a.mot)
    t0 = time.perf_counter()
    # The web server starts first. The VM is reached in the background: if it is down or still booting, the live
    # screen says the stream is interrupted and the replay of phase 7.1 (#diag=parcours) is the fallback, served by
    # this same process; as soon as the VM answers, the scripts are copied and the collector started.
    def setup_vm():
        said = False
        while a.deployer or a.demarrer:
            if reachable(a.vm, a.cle):
                try:
                    if a.deployer:
                        deploy(a.vm, a.cle); print("scripts du collecteur copiés dans la VM", flush=True)
                    if a.demarrer:
                        print("collecteur de la VM :", start_collector(a.vm, a.cle), flush=True)
                    return
                except (OSError, subprocess.SubprocessError, SystemExit) as e:
                    print(f"VM : échec du déploiement ou du lancement ({e}) ; nouvel essai dans 5 s", flush=True)
            elif not said:
                print("VM injoignable pour l'instant : le direct affiche « flux interrompu » ; secours : le rejeu, "
                      "touche D ou #diag=parcours. Nouvel essai toutes les 5 s.", flush=True)
                said = True
            time.sleep(5)
    live = Live(RS.Replay())
    httpd = serve(a.port, live, a.quiet)
    stream = SSHStream(live, ssh_base(a.vm, a.cle))
    stop = threading.Event()
    threading.Thread(target=stream.run, daemon=True).start()
    threading.Thread(target=watchdog, args=(live, stop), daemon=True).start()
    threading.Thread(target=setup_vm, daemon=True).start()
    print(f"Diagnostician chargé une fois en {live.R.load_s:.2f} s ; serveur prêt en {time.perf_counter() - t0:.2f} s")
    print(f"Direct : http://127.0.0.1:{a.port}/#direct   (rejeu 7.1 : http://127.0.0.1:{a.port}/#diag=parcours)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set(); stream.stop(); httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
