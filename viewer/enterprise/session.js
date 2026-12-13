/* SmartMall DT-04: presentation of the live session, its timeline and delays, and of the replay (navigation, blind
 * mode). Pure functions, shared by the viewer and the tests. Nothing here reads or changes a diagnosis: the phases and
 * events come from the server (scripts/smartmall_server.py), the marks from SMDiagnostic.marks() alone.
 */
(function (root, factory) {
  const m = factory();
  if (typeof module === "object" && module.exports) module.exports = m;
  else root.SMSession = m;
})(this, function () {
  "use strict";

  // Phases reported by the server, plus two of the browser: "client" (no answer yet) and "serveur" (silent server).
  // current: the diagnosis on screen is the current one. elapsed: show the time spent in the phase.
  const PHASE = {
    client: { cls: "wait", tag: "Connexion au serveur", elapsed: false },
    serveur: { cls: "interrompu", tag: "Serveur injoignable", elapsed: true },
    sans_vm: { cls: "off", tag: "Direct non lancé", elapsed: false },
    connexion: { cls: "wait", tag: "Connexion à la VM", elapsed: true },
    vm_indisponible: { cls: "off", tag: "VM indisponible", elapsed: true },
    preparation: { cls: "wait", tag: "Préparation de l'environnement", elapsed: true },
    demarrage: { cls: "wait", tag: "Collecteur en démarrage", elapsed: true },
    attente: { cls: "wait", tag: "Attente de la première fenêtre", elapsed: true },
    a_jour: { cls: "a_jour", tag: "Données à jour", elapsed: false, current: true },
    perime: { cls: "perime", tag: "Données périmées", elapsed: true },
    interrompu: { cls: "interrompu", tag: "Flux interrompu", elapsed: true },
    arret_en_cours: { cls: "wait", tag: "Arrêt en cours", elapsed: true },
    arretee: { cls: "off", tag: "Session arrêtée", elapsed: true },
    echec: { cls: "interrompu", tag: "Échec du démarrage", elapsed: true },
  };
  // The start-up steps, in the order the server goes through them.
  const STARTUP = ["connexion", "preparation", "demarrage", "attente"];

  // The phase to show. The server's own word, unless the browser has not heard from it (start) or no longer does.
  function phaseOf(session, etat, lastEventMs, nowMs, silentMs, startMs) {
    if (lastEventMs == null) return nowMs - startMs > silentMs ? "serveur" : "client";
    if (nowMs - lastEventMs > silentMs) return "serveur";
    if (session && PHASE[session.phase]) return session.phase;
    return etat && PHASE[etat.etat] ? etat.etat : "attente";            // a 7.2 server: freshness only
  }
  // Freshness classes of the 7.2 viewer, for the marks and the stale look of the last diagnosis.
  function freshOf(phase) {
    if (phase === "a_jour" || phase === "perime") return phase;
    if (phase === "client" || STARTUP.includes(phase)) return "attente";
    return "interrompu";
  }
  // Seconds spent in the server's phase, from the server's own clock plus the time since its message arrived.
  function sinceS(session, receivedMs, nowMs) {
    if (!session || session.depuis == null || session.maintenant == null) return null;
    return Math.max(0, session.maintenant - session.depuis + (nowMs - receivedMs) / 1000);
  }
  // "12 s", "2 min 05 s", "1 h 03 min"
  function elapsed(s) {
    if (s == null || !isFinite(s)) return "";
    s = Math.max(0, Math.floor(s));
    if (s < 60) return `${s} s`;
    if (s < 3600) return `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s`;
    return `${Math.floor(s / 3600)} h ${String(Math.floor(s % 3600 / 60)).padStart(2, "0")} min`;
  }

  // ---- delays (computed by the server from the VM journal and the received windows)
  const MEASURES = {
    alerte: { name: "Injection → première alerte", end: "la réception de la première fenêtre en alerte" },
    localisation: { name: "Injection → cause au rang 1", end: "la réception de la première fenêtre où la panne injectée est classée première" },
    sans_alerte: { name: "Rétablissement → fenêtre sans alerte", end: "la réception de la première fenêtre sans alerte" },
  };
  const dec = (x, d) => x.toFixed(d).replace(".", ",");
  // The delay counts from the end of the application of the command on the VM (the change is then certainly in place)
  // to the reception of the window. The change took effect somewhere between the start and the end of the application,
  // and the VM clock is known to within a few ms: the true value lies in [delai_min_s, delai_max_s], shown as such,
  // each bound to the nearest tenth (one value when both round alike). Older servers (no bounds): value ± uncertainty.
  function delayText(d) {
    if (!d.disponible) return "indisponible";
    if (d.delai_min_s != null && d.delai_max_s != null) {
      const lo = Math.round(d.delai_min_s * 10) / 10, hi = Math.round(d.delai_max_s * 10) / 10;
      return lo === hi ? `${dec(lo, 1)} s` : `${dec(lo, 1)} – ${dec(hi, 1)} s`;
    }
    const u = Math.max(0.1, Math.ceil(d.incertitude_s * 10) / 10);
    return `${dec(d.delai_s, 1)} s ± ${dec(u, 1)} s`;
  }
  function delayPoints(d) {
    const m = MEASURES[d.mesure], what = d.action === "panne" ? "de la panne" : "du rétablissement";
    let t = d.t_applique != null
      ? `Départ : fin de l'application ${what} sur la VM (journal du collecteur, horloge de la VM ramenée à celle du poste) ; ` +
        `l'application a duré ${dec((d.application_s || 0) * 1000, 0)} ms, l'intervalle en tient compte. Arrivée : ${m.end} par le serveur local.`
      : `De l'application ${what} sur la VM (journal du collecteur) à ${m.end} par le serveur local.`;
    if (d.disponible) t += ` Fenêtre n° ${d.n}, fermée ${dec(d.fermeture_s, 1)} s après le départ ; inférence ${dec(d.inference_ms, 1)} ms, comprise dans le délai.`;
    else t += ` ${d.raison[0].toUpperCase() + d.raison.slice(1)}.`;
    return t;
  }

  // ---- sessions and cycles of the timeline. A session starts at a "debut" event of the VM journal (collector started)
  // and ends at the next one; events before the first "debut" form a session of their own (a collector the server found
  // running). The delays of a session are those whose action falls inside it. Nothing is dropped: the earlier sessions
  // stay available apart.
  function sessions(chrono) {
    const ev = chrono && chrono.evenements ? chrono.evenements : [], del = chrono && chrono.delais ? chrono.delais : [];
    const runs = [];
    let cur = { start: null, events: [] };
    for (const e of ev) {
      if (e.type === "debut") { if (cur.events.length) runs.push(cur); cur = { start: e.t, events: [] }; }
      cur.events.push(e);
    }
    if (cur.events.length) runs.push(cur);
    runs.forEach((r, i) => {
      r.index = i + 1;
      r.end = i + 1 < runs.length ? runs[i + 1].start : Infinity;
      const from = r.start == null ? -Infinity : r.start;
      r.delays = del.filter((d) => d.t_action >= from && d.t_action < r.end);
      r.closed = r.events.some((e) => e.type === "fin");
    });
    return runs;
  }
  // Cycles of a session: one per injection, with the restoration that follows it. Each carries its own delays.
  function cycles(delays) {
    const out = [];
    for (const d of delays || []) {
      if (d.action === "panne") {
        let c = out.find((x) => x.t === d.t_action);
        if (!c) { c = { t: d.t_action, delays: [] }; out.push(c); }
        c.delays.push(d);
      } else if (d.action === "retablir") {                  // a restoration with no injection before it: a cycle of its own
        if (out.length) out[out.length - 1].delays.push(d); else out.push({ t: d.t_action, delays: [d] });
      }
    }
    out.forEach((c, i) => { c.index = i + 1; });
    return out;
  }

  // ---- timeline: the last events, oldest first; categories kept as the server gave them
  function lastEvents(chrono, n) {
    const ev = chrono && chrono.evenements ? chrono.evenements : [];
    return ev.slice(-n);
  }

  // ---- replay
  // Blind mode: neutral labels in a fixed order unrelated to the announced list; the hash carries an alias, not the id.
  const BLIND = ["paire", "cible_reservee", "parcours", "insuffisante"];
  const blindIndex = (id, ids) => { const i = BLIND.indexOf(id); return i >= 0 ? i : BLIND.length + ids.filter((x) => !BLIND.includes(x)).indexOf(id); };
  const blindLabel = (id, ids) => `Enregistrement ${String.fromCharCode(65 + blindIndex(id, ids || []))}`;
  const blindKey = (id, ids) => `e${blindIndex(id, ids || []) + 1}`;
  function fromBlindKey(key, ids) {
    const m = /^e(\d+)$/.exec(key || "");
    return m ? (ids || []).find((id) => blindKey(id, ids) === key) || null : null;
  }
  function blindOrder(ids) { return ids.slice().sort((a, b) => blindIndex(a, ids) - blindIndex(b, ids)); }
  // Window navigation over the recorded windows only: no step between two windows, none past the ends.
  const clampStep = (i, n) => Math.max(0, Math.min(n - 1, i));
  const nextStep = (i, n) => (i + 1 < n ? i + 1 : null);
  const AUTO_MS = 4000;

  return { PHASE, STARTUP, phaseOf, freshOf, sinceS, elapsed, MEASURES, delayText, delayPoints, lastEvents, sessions, cycles,
           BLIND, blindLabel, blindKey, fromBlindKey, blindOrder, clampStep, nextStep, AUTO_MS };
});
