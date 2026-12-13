/* SmartMall DT-05.2: navigation of the guided presentation. Pure functions over the script (presentation_script.js),
 * shared by the viewer and the tests.
 *
 * Two levels: chapters, then sequences. Next and previous walk the sequences and cross into the next or previous
 * chapter at the ends. A sequence only arranges what is on screen; it never sends an operator action. A sequence that
 * expects an action (inject, restore) only names it: the presenter clicks it in the control room. A live sequence that
 * waits for an observation reads it from the real timeline and says whether it has happened yet; it never makes it so.
 */
(function (root, factory) {
  const script = typeof module === "object" && module.exports ? require("./presentation_script.js") : root.SMPresentationScript;
  const m = factory(script);
  if (typeof module === "object" && module.exports) module.exports = m;
  else root.SMPresentation = m;
})(this, function (SCRIPT) {
  "use strict";
  const CHAPTERS = SCRIPT.CHAPTERS;
  // Flat list of sequences, each with its chapter index and its position in the chapter.
  const SEQ = SCRIPT.SEQUENCES.map((s, i) => {
    const c = CHAPTERS.findIndex((x) => x.id === s.chapter);
    return Object.assign({}, s, { index: i, ci: c });
  });
  SEQ.forEach((s) => { s.pos = SEQ.filter((x) => x.ci === s.ci && x.index < s.index).length; });
  const inChapter = (ci) => SEQ.filter((s) => s.ci === ci);
  const N = SEQ.length;
  const clamp = (i) => Math.max(0, Math.min(N - 1, i | 0));
  const firstOf = (ci) => inChapter(ci)[0].index;
  const find = (id) => { const s = SEQ.find((x) => x.id === id); return s ? s.index : -1; };

  // Which diagnostic source a sequence shows: a change of source is always a change of sequence that says so.
  const source = (s) => (s.live ? "live" : s.replay ? "replay" : "none");
  const usage = (s) => (s.trial ? "trial:" + s.trial.mode : s.route ? "route:" + s.route.id : null);

  // The sequence to start from: the one that matches what is on screen, so that nothing running is interrupted.
  function entryIndex(st) {
    st = st || {};
    if (st.live) return firstOf(4);
    if (st.replay) return find("sans-alerte");
    if (st.service || st.route) return firstOf(2);
    if (st.mode === "2d") return firstOf(1);
    return 0;
  }
  // What to leave when going from one sequence to another: view states only, never the VM.
  function leaving(from, to) {
    const a = SEQ[clamp(from)], b = SEQ[clamp(to)];
    return {
      replay: source(b) !== "replay",                // the replay keeps its scenario and window for a later return
      live: source(b) !== "live",                    // the stream display only: the VM session goes on untouched
      usage: usage(a) !== usage(b),                  // another usage, or none: the running trial or route is closed
      tech: true,                                    // a technical tab opened by a sequence is closed
    };
  }

  // Presenter keys. Null when the key is not for the presentation or when typing in a field.
  //   P  enter or leave        PageDown / PageUp  next or previous sequence (presentation remotes send these)
  //   Alt+1 … Alt+5  start of a chapter (physical key: AZERTY and QWERTY)
  //   M  presentation map      N  presenter notes      R  back to the current sequence      F  full screen
  function key(ev, presenting) {
    const tag = ev.targetTag || "";
    if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA" || ev.ctrlKey || ev.metaKey) return null;
    if (ev.altKey) {
      const m = /^Digit([1-9])$/.exec(ev.code || "");
      return m && presenting && Number(m[1]) <= CHAPTERS.length ? { type: "chapter", chapter: Number(m[1]) - 1 } : null;
    }
    if (ev.key === "p" || ev.key === "P") return { type: "toggle" };
    if (!presenting) return null;
    const k = { f: "fullscreen", m: "map", n: "notes", r: "resume" }[String(ev.key).toLowerCase()];
    if (k) return { type: k };
    if (ev.key === "PageDown") return { type: "move", by: 1 };
    if (ev.key === "PageUp") return { type: "move", by: -1 };
    return null;
  }

  // Address: "presentation=<chapter>.<sequence>" (from 1); "presentation=<chapter>" goes to its first sequence.
  const hashOf = (i) => { const s = SEQ[clamp(i)]; return `${s.ci + 1}.${s.pos + 1}`; };
  function fromHash(v) {
    const m = /^(\d+)(?:\.(\d+))?$/.exec(String(v || ""));
    if (!m) return 0;
    const ci = Math.max(0, Math.min(CHAPTERS.length - 1, Number(m[1]) - 1)), list = inChapter(ci);
    return list[Math.max(0, Math.min(list.length - 1, (Number(m[2]) || 1) - 1))].index;
  }

  // ---- live sequences: what has really happened, from the timeline of the current session (SMSession.sessions)
  // run: the current session ({events, delays}); cycle: its latest injection cycle (SMSession.cycles); session: the
  // server's state (phase, injecte). hms: time formatter. Returns { done, text }; never changes anything.
  const ACTION_TEXT = { panne: "Injecter SW-SEC", retablir: "Rétablir", arreter: "Arrêter" };
  function liveStatus(seq, run, cycle, session, hms) {
    const ev = run ? run.events : [];
    const last = (type, after) => ev.filter((e) => e.type === type && (after == null || e.t > after)).pop() || null;
    const firstAfter = (type, after) => ev.find((e) => e.type === type && e.t > after) || null;
    const panne = last("panne"), ret = panne ? last("retablir", panne.t) : null;
    if (seq.action) {
      const done = seq.action === "panne" ? !!(session && session.injecte) && !!panne
        : seq.action === "retablir" ? !!ret && !(session && session.injecte) : !!last(seq.action);
      const at = seq.action === "panne" ? panne : seq.action === "retablir" ? ret : last(seq.action);
      return done ? { done, text: `Fait à ${hms(at.t)}` } : { done, text: `Dans la régie : ${ACTION_TEXT[seq.action] || seq.action}` };
    }
    switch (seq.observe) {
      case "a_jour": {
        const ok = session && session.phase === "a_jour";
        return { done: !!ok, text: ok ? "Données à jour" : "Pas encore de données à jour" };
      }
      case "alerte": case "hypothese": {
        if (!panne) return { done: false, text: "Aucune panne injectée dans cette session" };
        const e = firstAfter(seq.observe, panne.t);
        return e ? { done: true, text: `${seq.observe === "alerte" ? "Première alerte" : "Nouvelle hypothèse"} à ${hms(e.t)} · n° ${e.n}` }
          : { done: false, text: seq.observe === "alerte" ? "Pas encore d'alerte depuis l'injection" : "Hypothèse principale inchangée pour l'instant" };
      }
      case "localisation": {
        const d = cycle && cycle.delays.find((x) => x.mesure === "localisation");
        if (!panne || !d) return { done: false, text: panne ? "En attente des fenêtres" : "Aucune panne injectée dans cette session" };
        return d.disponible ? { done: true, text: `Cause injectée au rang 1 · n° ${d.n}` } : { done: false, text: "Cause injectée pas encore au rang 1" };
      }
      case "sain": {
        if (!ret) return { done: false, text: "Réseau pas encore rétabli" };
        const e = firstAfter("sain", ret.t);
        return e ? { done: true, text: `Fenêtre saine à ${hms(e.t)} · n° ${e.n}` } : { done: false, text: "Pas encore de fenêtre saine depuis le rétablissement" };
      }
      case "delais": {
        const n = cycle ? cycle.delays.filter((x) => x.disponible).length : 0;
        return { done: n > 0, text: n ? `${n} délai${n > 1 ? "s" : ""} mesuré${n > 1 ? "s" : ""} sur ce cycle` : "Aucun délai mesuré dans cette session" };
      }
      default: return null;
    }
  }

  return { CHAPTERS, SEQ, N, clamp, firstOf, find, inChapter, source, usage, entryIndex, leaving, key, hashOf, fromHash, liveStatus };
});
