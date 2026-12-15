/* SmartMall: navigation of the guided presentations. Pure functions over the scripts (presentation_script.js), shared
 * by the viewer, the presenter window and the tests.
 *
 * Two scripts, two decks: "soutenance", the short defense demonstration (the default of the P key), and "visite", the
 * complete tour of 53 sequences. Each deck has chapters, then sequences; next and previous walk the sequences and cross
 * chapters at the ends. A sequence only arranges what is on screen; it never sends an operator action. A sequence that
 * expects an action (inject, restore) only names it: the presenter clicks it in the control room. A live sequence that
 * waits for an observation reads it from the real timeline and says whether it has happened yet; it never makes it so.
 *
 * The top-level fields (CHAPTERS, SEQ, N, clamp, …) are those of the complete tour, as before; DECKS holds both.
 */
(function (root, factory) {
  const script = typeof module === "object" && module.exports ? require("./presentation_script.js") : root.SMPresentationScript;
  const m = factory(script);
  if (typeof module === "object" && module.exports) module.exports = m;
  else root.SMPresentation = m;
})(this, function (SCRIPT) {
  "use strict";

  // Which diagnostic source a sequence shows: a change of source is always a change of sequence that says so.
  const source = (s) => (s.live ? "live" : s.replay ? "replay" : "none");
  const usage = (s) => (s.trial ? "trial:" + s.trial.mode : s.route ? "route:" + s.route.id : null);
  // What kind of content a sequence shows, as announced on screen: never one passed off as another.
  function contentKind(s) {
    if (s.live) return { id: "direct", text: "Direct" };
    if (s.replay) return { id: "rejeu", text: "Rejeu enregistré" };
    if (s.trial) return { id: "essai", text: "Essai enregistré" };
    if (s.route) return { id: "illustratif", text: "Trajet prévu · illustratif" };
    return { id: "jumeau", text: "Jumeau numérique" };
  }

  function build(id, name, chapters, sequences, opts) {
    const SEQ = sequences.map((s, i) => Object.assign({ note: s.say }, s, { index: i, ci: chapters.findIndex((x) => x.id === s.chapter) }));
    SEQ.forEach((s) => { s.pos = SEQ.filter((x) => x.ci === s.ci && x.index < s.index).length; });
    const N = SEQ.length;
    const inChapter = (ci) => SEQ.filter((s) => s.ci === ci);
    const clamp = (i) => Math.max(0, Math.min(N - 1, i | 0));
    const firstOf = (ci) => inChapter(ci)[0].index;
    const find = (sid) => { const s = SEQ.find((x) => x.id === sid); return s ? s.index : -1; };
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
    return Object.assign({ id, name, CHAPTERS: chapters, SEQ, N, clamp, firstOf, find, inChapter, leaving }, opts(SEQ, { inChapter, clamp, firstOf, find }));
  }

  // ---- the complete tour: address "<chapter>.<sequence>" (from 1); "<chapter>" alone goes to its first sequence
  const visite = build("visite", "Visite complète", SCRIPT.CHAPTERS, SCRIPT.SEQUENCES, (SEQ, f) => ({
    hashOf: (i) => { const s = SEQ[f.clamp(i)]; return `${s.ci + 1}.${s.pos + 1}`; },
    fromHash(v) {
      const m = /^(\d+)(?:\.(\d+))?$/.exec(String(v || ""));
      if (!m) return 0;
      const ci = Math.max(0, Math.min(SCRIPT.CHAPTERS.length - 1, Number(m[1]) - 1)), list = f.inChapter(ci);
      return list[Math.max(0, Math.min(list.length - 1, (Number(m[2]) || 1) - 1))].index;
    },
    // the sequence to start from: the one that matches what is on screen, so that nothing running is interrupted
    entryIndex(st) {
      st = st || {};
      if (st.live) return f.firstOf(4);
      if (st.replay) return f.find("sans-alerte");
      if (st.service || st.route) return f.firstOf(2);
      if (st.mode === "2d") return f.firstOf(1);
      return 0;
    },
    liveIndex: () => f.firstOf(4), replayIndex: () => f.find("sans-alerte"),
  }));

  // ---- the defense: address by step code ("D04", "R1"); "soutenance" alone goes to the first step
  const D = SCRIPT.DEFENSE;
  const soutenance = build("soutenance", "Soutenance", D.CHAPTERS, D.SEQUENCES, (SEQ, f) => ({
    hashOf: (i) => SEQ[f.clamp(i)].code,
    fromHash(v) {
      const k = String(v || "").toUpperCase(), i = SEQ.findIndex((s) => s.code === k);
      return i >= 0 ? i : 0;
    },
    // the defense starts from its first step, or from where it was left (kept by the viewer)
    entryIndex: (st) => (st && st.last != null ? f.clamp(st.last) : 0),
    liveIndex: () => f.find("d-direct"), replayIndex: () => f.firstOf(D.CHAPTERS.length - 1),
    QUESTIONS: D.QUESTIONS.map((q) => Object.assign({ index: visite.find(q.id) }, q)),
  }));
  const DECKS = { soutenance, visite };
  const deck = (d) => DECKS[d] || soutenance;

  // Address of the presentation in the page hash: "presentation=D04" (defense), "presentation=3.4" (tour),
  // "presentation=soutenance" or "presentation=visite" (first step). Returns { deck, i }.
  function parseHash(v) {
    const s = String(v == null ? "" : v).trim();
    if (/^visite$/i.test(s)) return { deck: "visite", i: 0 };
    if (/^\d+(\.\d+)?$/.test(s)) return { deck: "visite", i: visite.fromHash(s) };
    return { deck: "soutenance", i: soutenance.fromHash(s) };
  }
  const deckHash = (d, i) => deck(d).hashOf(i);

  // Presenter keys. Null when the key is not for the presentation or when typing in a field.
  //   P  enter (defense) or leave        PageDown / PageUp  next or previous sequence (presentation remotes send these)
  //   Alt+1 … Alt+n  start of a chapter (physical key: AZERTY and QWERTY)
  //   M  map      N  notes (tour) or presenter window (defense: its notes never go to the projected screen)
  //   R  back to the current sequence      F  full screen
  function key(ev, presenting, deckId) {
    const tag = ev.targetTag || "", dk = deck(deckId || "visite");
    if (tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA" || ev.ctrlKey || ev.metaKey) return null;
    if (ev.altKey) {
      const m = /^Digit([1-9])$/.exec(ev.code || "");
      return m && presenting && Number(m[1]) <= dk.CHAPTERS.length ? { type: "chapter", chapter: Number(m[1]) - 1 } : null;
    }
    if (ev.key === "p" || ev.key === "P") return { type: "toggle" };
    if (!presenting) return null;
    const k = String(ev.key).toLowerCase();
    if (k === "n") return { type: dk.id === "soutenance" ? "presenter" : "notes" };
    const t = { f: "fullscreen", m: "map", r: "resume" }[k];
    if (t) return { type: t };
    if (ev.key === "PageDown") return { type: "move", by: 1 };
    if (ev.key === "PageUp") return { type: "move", by: -1 };
    return null;
  }

  // ---- live sequences: what has really happened, from the timeline of the current session (SMSession.sessions)
  // run: the current session ({events, delays}); cycle: its latest injection cycle (SMSession.cycles); session: the
  // server's state (phase, injecte, action). hms: time formatter. latest: the latest received window ({n, type}) or
  // null. after: windows received since the latest injection, or null when unknown.
  // Returns { done, text, warn? }; never changes anything.
  const ACTION_TEXT = { panne: "Injecter SW-SEC", retablir: "Rétablir", arreter: "Arrêter" };
  const ALERT = new Set(["alerte", "paire"]);
  function liveStatus(seq, run, cycle, session, hms, latest, after) {
    const ev = run ? run.events : [];
    const last = (type, after) => ev.filter((e) => e.type === type && (after == null || e.t > after)).pop() || null;
    const firstAfter = (type, after) => ev.find((e) => e.type === type && e.t > after) || null;
    const panne = last("panne"), ret = panne ? last("retablir", panne.t) : null;
    const verdict = latest && latest.n != null ? ` · fenêtre n° ${latest.n} ${ALERT.has(latest.type) ? "en alerte" : latest.type === "sain" ? "sans alerte" : "sans diagnostic"}` : "";
    if (seq.action) {
      // the control room's own word about the action in progress or refused: shown as it is
      const a = session && session.action && session.action.action === seq.action ? session.action : null;
      const done = seq.action === "panne" ? !!(session && session.injecte) && !!panne
        : seq.action === "retablir" ? !!ret && !(session && session.injecte) : !!last(seq.action);
      if (!done && a && (a.etat === "en_cours" || a.etat === "envoyee")) return { done: false, text: `${ACTION_TEXT[seq.action]} : en cours…` };
      if (!done && a && a.etat === "non_confirmee") return { done: false, warn: true, text: `${ACTION_TEXT[seq.action]} : non confirmé par la VM` };
      if (!done && a && (a.etat === "echec" || a.etat === "sans_effet")) return { done: false, warn: true, text: `${ACTION_TEXT[seq.action]} : ${a.etat === "echec" ? "échec" : "sans effet"}` };
      if (!done) return { done: false, text: `Dans la régie : ${ACTION_TEXT[seq.action] || seq.action}` };
      const at = seq.action === "panne" ? panne : seq.action === "retablir" ? ret : last(seq.action);
      if (seq.action !== "retablir") return { done: true, text: `Fait à ${hms(at.t)}` };
      // restoration and cycle summary: the first window without alert, the latest verdict when an alert came back,
      // and the delays the server measured on this cycle
      const e = firstAfter("sain", ret.t), n = cycle ? cycle.delays.filter((x) => x.disponible).length : 0;
      const back = e && latest && latest.n > e.n && ALERT.has(latest.type) ? verdict : "";
      const dl = n ? ` · ${n} délai${n > 1 ? "s" : ""} mesuré${n > 1 ? "s" : ""} sur ce cycle` : "";
      return { done: true, text: `Fait à ${hms(at.t)} · ${e ? `fenêtre sans alerte n° ${e.n}` : "pas encore de fenêtre sans alerte"}${back}${dl}` };
    }
    switch (seq.observe) {
      case "a_jour": {
        const ok = session && session.phase === "a_jour";
        return { done: !!ok, text: ok ? `Données à jour${verdict}` : "Pas encore de données à jour" };
      }
      case "alerte": case "hypothese": {
        if (!panne) return { done: false, text: "Aucune panne injectée dans cette session" };
        const e = firstAfter(seq.observe, panne.t);
        if (e) return { done: true, text: `${seq.observe === "alerte" ? "Première alerte" : "Nouvelle hypothèse"} à ${hms(e.t)} · n° ${e.n}` };
        if (seq.observe !== "alerte") return { done: false, text: "Hypothèse principale inchangée pour l'instant" };
        // delayed detection: after two windows received since the injection, the fallback instruction applies
        if (after != null && after >= 2) return { done: false, warn: true, text: `Pas d'alerte après ${after} fenêtres reçues depuis l'injection` };
        return { done: false, text: "Pas encore d'alerte depuis l'injection" + (after ? ` · ${after} fenêtre reçue` : "") };
      }
      case "localisation": {
        const d = cycle && cycle.delays.find((x) => x.mesure === "localisation");
        if (!panne || !d) return { done: false, text: panne ? "En attente des fenêtres" : "Aucune panne injectée dans cette session" };
        return d.disponible ? { done: true, text: `Panne injectée classée 1re · n° ${d.n}` } : { done: false, text: `Panne injectée pas encore classée 1re${verdict}` };
      }
      case "sain": {
        if (!ret) return { done: false, text: "Réseau pas encore rétabli" };
        const e = firstAfter("sain", ret.t);
        return e ? { done: true, text: `Fenêtre sans alerte à ${hms(e.t)} · n° ${e.n}` } : { done: false, text: "Pas encore de fenêtre sans alerte depuis le rétablissement" };
      }
      case "delais": {
        const n = cycle ? cycle.delays.filter((x) => x.disponible).length : 0;
        return { done: n > 0, text: n ? `${n} délai${n > 1 ? "s" : ""} mesuré${n > 1 ? "s" : ""} sur ce cycle` : "Aucun délai mesuré dans cette session" };
      }
      default: return null;
    }
  }

  // Windows received that end after the latest injection of the session (the server times the delays the same
  // way: window end against the injection, on the timeline's clock), or null when it cannot be counted.
  function windowsAfterInjection(run, hist) {
    const p = run ? run.events.filter((e) => e.type === "panne").pop() : null, H = (hist || []).filter((h) => h.type !== "manquante");
    if (!p || !H.length || !H.every((h) => h.t_fin != null)) return null;
    return H.filter((h) => h.t_fin > p.t).length;
  }

  // Whether a live step still waits for something the next windows may bring (its status not reached yet, or a
  // restoration not yet followed by a window without alert): the deadline of the next window is shown only then.
  function waiting(seq, status) {
    if (!status) return false;
    if (!status.done) return true;
    return seq.action === "retablir" && (!/sans alerte n°/.test(status.text) || / en alerte/.test(status.text));
  }

  // Freshness of the live data, as the server and the browser see it (SMSession phases): a warning, or null when
  // the data are up to date. A stale or interrupted stream is never presented as a result.
  const STALE = {
    perime: "Données périmées : attendre une nouvelle fenêtre", interrompu: "Flux interrompu : ne rien conclure",
    serveur: "Serveur injoignable", arretee: "Session arrêtée", echec: "Démarrage impossible", vm_indisponible: "VM injoignable",
    sans_vm: "Serveur lancé sans VM (rejeu seul)",
  };
  function freshness(phase) {
    if (!phase || phase === "a_jour") return null;
    return STALE[phase] || "Direct pas encore prêt";
  }

  // Estimated deadline of the next window, from the server's own figure (attendue_avant, server clock): the end of the
  // last window, plus one period, plus the last publication delay and a margin. An estimate, labelled as such; never
  // a progress indicator. etat: the server's freshness message; nowS: the server clock now (estimated by the caller).
  function deadline(etat, nowS) {
    if (!etat || nowS == null) return null;
    if (etat.etat === "interrompu") return { late: true, s: null, text: "Flux interrompu : pas d'échéance" };
    if (etat.attendue_avant == null) return null;
    const s = Math.round(etat.attendue_avant - nowS);
    if (etat.etat === "perime" || s < 0) return { late: true, s, text: `Échéance estimée dépassée${s < 0 ? ` de ${-s} s` : ""}` };
    return { late: false, s, text: `Prochaine fenêtre attendue d'ici ${s} s (estimation)` };
  }

  return Object.assign({}, {
    CHAPTERS: visite.CHAPTERS, SEQ: visite.SEQ, N: visite.N, clamp: visite.clamp, firstOf: visite.firstOf, find: visite.find,
    inChapter: visite.inChapter, entryIndex: visite.entryIndex, leaving: visite.leaving, hashOf: visite.hashOf, fromHash: visite.fromHash,
  }, { DECKS, deck, parseHash, deckHash, source, usage, contentKind, key, liveStatus, windowsAfterInjection, waiting, freshness, deadline });
});
