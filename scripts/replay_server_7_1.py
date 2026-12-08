#!/usr/bin/env python3
"""SmartMall Enterprise, phase 7.1: replay server of the diagnostic for the Enterprise viewer.

    python scripts/replay_server_7_1.py                # http://127.0.0.1:8767/  (Ctrl+C to stop)
    python scripts/replay_server_7_1.py --port 8800

One Python process loads Diagnostician() (scripts/diagnostic_6_4.py, model frozen in 8fa3958) once at start-up,
then serves the viewer (viewer/enterprise/) and four routes:

  GET  /api/etat        replay mode, model version, frozen threshold, load time, inference times so far
  GET  /api/rejeux      the replay scenarios: per step, only the input of the contract (data/replay/enterprise_7_1/
                        rejeux.json), plus the interface -> equipment map of the topology
  GET  /api/verite      the ground truth of the same steps (verite.json), for the separate explanation box only
  POST /api/diagnostic  body: one window of the contract; answer: {"diagnostic": <smartmall-diagnostic/1>,
                        "inference_ms": <time of diagnose()>}

The diagnostic route passes the posted window, and nothing else, to Diagnostician.diagnose(); that function refuses
ground-truth fields in its input. The truth file is read by its own route and never reaches the model. This is a
replay of recorded windows: nothing here talks to the VM or to a live collector. The server listens on 127.0.0.1 only.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import mimetypes
import statistics
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
VIEWER = REPO / "viewer" / "enterprise"
REPLAY = REPO / "data" / "replay" / "enterprise_7_1"
MAX_BODY = 1 << 20

_spec = importlib.util.spec_from_file_location("diagnostic_6_4", HERE / "diagnostic_6_4.py")
D = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(D)


class Replay:
    """Everything the handler needs, loaded once."""

    def __init__(self, diag=None):
        t0 = time.perf_counter()
        self.d = diag or D.Diagnostician()
        self.load_s = time.perf_counter() - t0
        self.lock = threading.Lock()                 # one inference at a time: the frozen models are shared
        self.times_ms: list[float] = []
        self.replays = json.loads((REPLAY / "rejeux.json").read_text(encoding="utf-8"))
        # interface -> equipment that owns it (static topology of the VM), to mark equipment without counters
        self.replays["interfaces"] = {i: self.d.k.vm.owner[i] for i in self.d.interfaces}
        self.replays_text = json.dumps(self.replays, ensure_ascii=False)

    def diagnose(self, window) -> tuple[dict, float]:
        with self.lock:
            t0 = time.perf_counter()
            out = self.d.diagnose(window)
            ms = (time.perf_counter() - t0) * 1000
            self.times_ms.append(ms)
        return out, ms

    def state(self) -> dict:
        t = sorted(self.times_ms)
        stats = None
        if t:
            stats = {"n": len(t), "mediane_ms": round(statistics.median(t), 1),
                     "p95_ms": round(t[min(len(t) - 1, int(0.95 * len(t)))], 1), "max_ms": round(t[-1], 1)}
        return {"mode": "rejeu", "contrat": D.CONTRACT, "modele": self.d._model(),
                "chargement_modele_s": round(self.load_s, 3), "inferences": stats}


def make_handler(R: Replay, quiet: bool = False):
    class H(BaseHTTPRequestHandler):
        server_version = "SmartMallReplay/7.1"

        def log_message(self, fmt, *args):
            if not quiet:
                sys.stderr.write("%s\n" % (fmt % args))

        def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj, extra=None):
            text = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
            self._send(code, text.encode("utf-8"), "application/json; charset=utf-8", extra)

        def do_GET(self):
            path = unquote(urlparse(self.path).path)
            if path == "/api/etat":
                return self._json(200, R.state())
            if path == "/api/rejeux":
                return self._json(200, R.replays_text)
            if path == "/api/verite":
                return self._json(200, (REPLAY / "verite.json").read_text(encoding="utf-8"))   # read here, and only here
            if path.startswith("/api/"):
                return self._json(404, {"erreur": "route inconnue"})
            rel = "index.html" if path in ("", "/") else path.lstrip("/")
            f = (VIEWER / rel).resolve()
            if VIEWER.resolve() not in f.parents or not f.is_file():
                return self._send(404, b"introuvable", "text/plain; charset=utf-8")
            ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            if ctype.startswith("text/") or f.suffix == ".js":
                ctype = ("text/javascript" if f.suffix == ".js" else ctype) + "; charset=utf-8"
            self._send(200, f.read_bytes(), ctype)

        def do_POST(self):
            if urlparse(self.path).path != "/api/diagnostic":
                return self._json(404, {"erreur": "route inconnue"})
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_BODY:
                return self._json(413 if n > MAX_BODY else 400, {"erreur": "corps absent ou trop grand"})
            try:
                window = json.loads(self.rfile.read(n).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return self._json(400, {"erreur": "JSON illisible"})
            out, ms = R.diagnose(window)
            self._json(200, {"diagnostic": out, "inference_ms": round(ms, 2)},
                       {"Server-Timing": f"inference;dur={ms:.2f}"})

    return H


def serve(port: int, quiet: bool = False, replay: Replay | None = None) -> ThreadingHTTPServer:
    R = replay or Replay()
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(R, quiet))
    httpd.replay = R
    return httpd


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8767)
    ap.add_argument("--quiet", action="store_true", help="no request log")
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    httpd = serve(a.port, a.quiet)
    R = httpd.replay
    print(f"Diagnostician() chargé une fois en {R.load_s:.2f} s (modèle {D.MODEL_VERSION}, gel {D.FREEZE_COMMIT}, "
          f"seuil {R.d.threshold}) ; serveur prêt en {time.perf_counter() - t0:.2f} s", flush=True)
    print(f"Rejeu du diagnostic : http://127.0.0.1:{a.port}/#diag=parcours", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
