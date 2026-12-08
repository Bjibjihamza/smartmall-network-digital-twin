#!/usr/bin/env python3
"""SmartMall Enterprise, phase 7.2: the collector of phase 5.1 in continuous mode (VM side, run as root).

    sudo python3 scripts/live_vm_7_2.py marche --dir /tmp/sml_72          # windows until `arreter` or SIGTERM
    sudo python3 scripts/live_vm_7_2.py commande panne --dir /tmp/sml_72  # one operator command

Same topology, probes, collector (namespace on SW-SRV, VLAN 60) and management network as an essai of
scripts/enterprise_campaign.py, profile `bas`. Windows of 16 s follow one another. When a window closes, after the
grace of the collector (1 s), its record is built from what reached the collector only, by the function of the
campaign (enterprise_diagnostic_inputs.collected_window), and the input of the contract alone is appended to
DIR/direct/flux.jsonl:

    {"type": "fenetre", "n": 7, "t_debut": ..., "t_fin": ..., "t_publie": ..., "entree": {fenetre, duree_s, disponible, mesures}}

plus a heartbeat {"type": "battement", "t": ...} every second. Times are the VM clock (time.time).

Operator commands (written to DIR/commande, read every 0.2 s). They are logged with their time in
DIR/direct/journal.jsonl, the ground truth of the run, which is never written to the stream:

    panne      inject the scenario (F-OFF-SW-SEC unless --scenario) now, in the middle of the running window
    retablir   restore it now
    perdre     the next window is built but not published: a lost window
    suspendre  publish nothing more (windows and heartbeats): the stream stops
    reprendre  publish again, from the next window that closes
    arreter    stop after the current window and tear the topology down
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import signal
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
INPUT_KEYS = ("fenetre", "duree_s", "disponible", "mesures")      # the input of the contract smartmall-diagnostic/1
COMMANDS = ("panne", "retablir", "perdre", "suspendre", "reprendre", "arreter")
HEARTBEAT_S = 1.0
SETUP_ATTEMPTS, SETUP_RETRY_S = 3, 20.0
KEEP_S = 60.0                  # collected lines older than this before the window opened are dropped from memory


def _load(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Tail:
    """JSON lines appended to a file by another process, read incrementally; a partial last line waits."""

    def __init__(self, path: Path):
        self.path, self.pos, self.buf, self.rows = path, 0, b"", []

    def read(self) -> list:
        try:
            with self.path.open("rb") as f:
                f.seek(self.pos)
                chunk = f.read()
        except OSError:
            return self.rows
        self.pos += len(chunk)
        lines = (self.buf + chunk).split(b"\n")
        self.buf = lines.pop()
        for l in lines:
            if l.strip():
                try:
                    self.rows.append(json.loads(l))
                except ValueError:
                    pass
        return self.rows

    def drop_before(self, t: float, key: str = "t_recu"):
        self.rows = [x for x in self.rows if x.get(key, t) >= t]


def jsonl(rows: list) -> str:
    return "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows)


def entree_of(rec: dict) -> dict:
    return {k: rec[k] for k in INPUT_KEYS}


def make_live(DI, scenario: str, out: Path, started: threading.Event | None = None):
    """The `live` hook of enterprise_campaign.essai()."""

    def live(window, apply, off, fault, gt, save, out=out):
        D = out / "direct"
        D.mkdir(exist_ok=True)
        stream, journal, cmd = D / "flux.jsonl", D / "journal.jsonl", out / "commande"
        stream.write_text(""); journal.write_text("")
        cmd.unlink(missing_ok=True)
        vm = DI.VM()
        C, M = out / "collecte", out / "mesures"
        tails = {k: Tail(C / f"{k}.jsonl") for k in ("flux", "battements", "sondages")}
        wins = Tail(M / "fenetres.jsonl")
        st = {"suspendu": False, "perdre": 0, "arret": False, "injecte": False, "n": 0}
        lock, stop = threading.Lock(), threading.Event()

        def note(**k):
            with lock, journal.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"t": time.time(), **k}, ensure_ascii=False) + "\n")

        def publish(obj) -> bool:
            with lock:
                if st["suspendu"]:
                    return False
                with stream.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(obj, ensure_ascii=False) + "\n")
            return True

        def heartbeat():
            while not stop.wait(HEARTBEAT_S):
                publish({"type": "battement", "t": time.time()})

        def control():
            while not stop.wait(0.2):
                try:
                    words = cmd.read_text().split()
                    cmd.unlink()
                except OSError:
                    continue
                for w in words:
                    t0 = time.time()
                    done = True
                    if w == "panne" and not st["injecte"]:
                        apply(fault["inject"], "injection"); off.update(fault["off"]); st["injecte"] = True
                    elif w == "retablir" and st["injecte"]:
                        apply(fault["restore"], "retablissement"); off.clear(); st["injecte"] = False
                    elif w == "perdre":
                        st["perdre"] += 1
                    elif w == "suspendre":
                        st["suspendu"] = True
                    elif w == "reprendre":
                        st["suspendu"] = False
                    elif w == "arreter":
                        st["arret"] = True
                    else:
                        done = False
                    note(commande=w, scenario=scenario if w in ("panne", "retablir") else None, appliquee=done,
                         t_debut=t0, t_fin=time.time(), fenetre_en_cours=st["n"])

        cat = DI.FP.catalog()

        def build(n: int, win: str):
            ev = {e["evenement"]: e for e in wins.read() if e.get("fenetre") == win}
            a, b = ev["debut"]["t"], ev["fin"]["t"]
            time.sleep(max(0.0, b + DI.GRACE_S + 0.2 - time.time()))
            # The record is built by build_collected() of the campaign, unchanged (its file is part of the frozen
            # model): it reads a folder with the same layout as an essai, holding this window and the lines that
            # reached the collector around it. Its window list needs a label; the collector does not know it, the
            # placeholder only feeds the truth half of the result, which is discarded here.
            view = out / "vues" / win
            with lock:                                   # the reads, not the collector: one builder at a time
                rows = {k: list(t.read()) for k, t in tails.items()}
                for t in tails.values():
                    t.drop_before(a - KEEP_S)
            for d in ("collecte", "mesures"):
                (view / d).mkdir(parents=True, exist_ok=True)
            for k, r in rows.items():
                (view / "collecte" / f"{k}.jsonl").write_text(jsonl(r), encoding="utf-8")
            (view / "mesures" / "fenetres.jsonl").write_text(jsonl([ev["debut"], ev["fin"]]), encoding="utf-8")
            (view / "verite_terrain.json").write_text(json.dumps({"essai": win, "profil": "bas", "fenetres": [
                {"fenetre": win, "label": "sain", "scenario": None}]}))
            rec = DI.build_collected(view, cat, vm)[0][0]
            shutil.rmtree(view, ignore_errors=True)
            e = entree_of(rec)
            bad = DI.sanitized(e)
            line = {"type": "fenetre", "n": n, "t_debut": a, "t_fin": b, "t_publie": time.time(), "entree": e}
            if bad:
                note(fenetre=n, refusee=bad)
                return
            if st["perdre"]:
                st["perdre"] -= 1
                note(fenetre=n, perdue=True)
                return
            note(fenetre=n, publiee=publish(line), t_fin_fenetre=b)

        threads = [threading.Thread(target=heartbeat, daemon=True), threading.Thread(target=control, daemon=True)]
        for t in threads:
            t.start()
        errors, builders = [], []
        note(debut=True, scenario=scenario)
        if started is not None:
            started.set()
        try:
            while not st["arret"]:
                st["n"] += 1
                win = f"d{st['n']:04d}"
                errs, _ = window(win)
                errors += errs
                th = threading.Thread(target=build, args=(st["n"], win), daemon=True)
                th.start(); builders.append(th)
                builders = [b for b in builders if b.is_alive()]
        finally:
            for b in builders:
                b.join(30)
            if st["injecte"]:
                apply(fault["restore"], "retablissement"); off.clear()
            stop.set()
            note(fin=True)
        return errors

    return live


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("action", choices=["marche", "commande"])
    ap.add_argument("mot", nargs="?", choices=COMMANDS)
    ap.add_argument("--dir", type=Path, default=Path("/tmp/sml_72"))
    ap.add_argument("--scenario", default="F-OFF-SW-SEC")
    a = ap.parse_args(argv)
    if a.action == "commande":
        if not a.mot:
            ap.error("commande : un mot parmi " + ", ".join(COMMANDS))
        with (a.dir / "commande").open("a") as f:
            f.write(a.mot + "\n")
        return 0
    EC = _load("campaign_for_live", "enterprise_campaign.py")
    DI = _load("inputs_for_live", "enterprise_diagnostic_inputs.py")
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))   # teardown runs
    a.dir.mkdir(parents=True, exist_ok=True)
    (a.dir / "pid").write_text(str(os.getpid()))
    # Set-up can fail when the kernel is still deleting the namespaces of a run stopped a moment ago (an `ip link add`
    # then waits for the network lock beyond its 20 s budget). essai() tears down what it built; the set-up is retried
    # while no window has opened yet.
    for attempt in range(1, SETUP_ATTEMPTS + 1):
        started = threading.Event()
        try:
            return EC.essai(a.scenario, "bas", a.dir, live=make_live(DI, a.scenario, a.dir, started))
        except KeyboardInterrupt:
            return 130
        except Exception as e:                            # noqa: BLE001
            if started.is_set() or attempt == SETUP_ATTEMPTS:
                raise
            print(f"mise en place échouée ({e!r}), nouvel essai dans {SETUP_RETRY_S:.0f} s", file=sys.stderr, flush=True)
            time.sleep(SETUP_RETRY_S)
    return 1


if __name__ == "__main__":
    sys.exit(main())
