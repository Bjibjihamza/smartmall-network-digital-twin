/* SmartMall: pre-flight check of the defense demonstration. While the presentation runs, it reads (GET only) the live
 * state of the local server and whether the replay answers, and says for each condition whether it is verified,
 * failed, or not verified yet. A condition is never reported as satisfied without an observation that shows it.
 * It never acts on the VM and never reads or changes a diagnosis.
 */
(function (root, factory) {
  const m = factory();
  if (typeof module === "object" && module.exports) module.exports = m;
  else root.SMPreflight = m;
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";
  const ALERT = new Set(["alerte", "paire"]);
  const STALE = { perime: "données périmées", interrompu: "flux interrompu", attente: "en attente de la première fenêtre" };

  // obs: { reachable, snap (GET /api/direct/etat or null), seen ([{n, at}] window numbers seen and when, ms),
  //        regieOn (the control room answered), replayOk (true / false / null), now (ms) }
  // Returns { items: [{ id, label, state: "ok" | "ko" | "warn" | "unknown", detail }], ready }.
  function evaluate(obs) {
    const o = obs || {}, snap = o.snap || null, e = snap && snap.etat, s = snap && snap.session, now = o.now || Date.now();
    const items = [];
    const add = (id, label, state, detail) => items.push({ id, label, state, detail: detail || "" });
    // 1. live connection
    if (!o.reachable) add("connexion", "Connexion au direct", "ko", "serveur local injoignable");
    else if (!e) add("connexion", "Connexion au direct", "unknown", "pas encore de réponse du direct");
    else if (s && s.vm === false) add("connexion", "Connexion au direct", "ko", "serveur lancé sans VM (rejeu seul)");
    else add("connexion", "Connexion au direct", e.connecte ? "ok" : "ko", e.connecte ? "VM jointe" : "VM non jointe");
    // 2. freshness of the observations
    if (!e) add("fraicheur", "Observations à jour", "unknown", "état du flux inconnu");
    else add("fraicheur", "Observations à jour", e.etat === "a_jour" ? "ok" : "ko", e.etat === "a_jour" ? `fenêtre n° ${e.derniere_fenetre}` : STALE[e.etat] || e.etat);
    // 3. windows advancing: at least two different window numbers seen, increasing, the latest within 40 s
    const seen = (o.seen || []).filter((x) => x.n != null);
    const distinct = [...new Set(seen.map((x) => x.n))];
    const lastSeen = seen.length ? seen[seen.length - 1] : null, firstOfLast = lastSeen ? seen.find((x) => x.n === lastSeen.n) : null;
    if (distinct.length >= 2 && distinct[distinct.length - 1] > distinct[distinct.length - 2] && now - firstOfLast.at < 40000)
      add("avance", "Fenêtres qui avancent", "ok", `n° ${distinct[distinct.length - 2]} → ${distinct[distinct.length - 1]}`);
    else if (lastSeen && now - firstOfLast.at >= 40000) add("avance", "Fenêtres qui avancent", "ko", `toujours n° ${lastSeen.n} depuis ${Math.round((now - firstOfLast.at) / 1000)} s`);
    else add("avance", "Fenêtres qui avancent", "unknown", distinct.length ? `une seule fenêtre vue (n° ${distinct[0]}) : attendre la suivante` : "aucune fenêtre vue");
    // 4. fault not injected (only the control room knows it)
    if (!s || !s.regie) add("panne", "Panne non injectée", "unknown", "non vérifiable sans la régie");
    else add("panne", "Panne non injectée", s.injecte ? "ko" : "ok", s.injecte ? "panne SW-SEC injectée : rétablir avant de commencer" : "SW-SEC non injectée");
    // 5. recent verdicts: the last windows received
    const hist = (snap && snap.historique ? snap.historique : []).filter((x) => x.type !== "manquante").slice(-4);
    const alerts = hist.filter((x) => ALERT.has(x.type)).length;
    if (hist.length < 2) add("verdicts", "Verdicts récents", "unknown", "moins de deux fenêtres reçues");
    else add("verdicts", "Verdicts récents", alerts ? "warn" : "ok", alerts ? `${alerts} alerte${alerts > 1 ? "s" : ""} sur les ${hist.length} dernières fenêtres` : `${hist.length} dernières fenêtres sans alerte`);
    // 6. control room ready to inject
    if (!o.regieOn) add("regie", "Régie disponible", o.reachable ? "ko" : "unknown", o.reachable ? "serveur lancé sans régie (option -Regie)" : "serveur injoignable");
    else if (!s || !s.possibles) add("regie", "Régie disponible", "unknown", "état de la régie inconnu");
    else add("regie", "Régie disponible", s.possibles.panne || s.possibles.retablir ? "ok" : "ko", s.possibles.panne || s.possibles.retablir ? "actions possibles" : (s.refus && s.refus.panne) || "aucune action possible");
    // 7. replay fallback
    add("rejeu", "Rejeu de secours", o.replayOk === true ? "ok" : o.replayOk === false ? "ko" : "unknown", o.replayOk === true ? "scénarios enregistrés disponibles" : o.replayOk === false ? "le serveur de rejeu ne répond pas" : "pas encore vérifié");
    return { items, ready: items.every((x) => x.state === "ok"), session: s || null };
  }

  // Polling (browser only): GET /api/direct/etat every 4 s, GET /api/rejeux every 20 s. onUpdate(result) each time.
  // regieOn: whether the control room answered when the page loaded (regie.js asks for it once).
  const P = { timer: null, seen: [], replayOk: null, replayAt: 0, regieOn: () => false };
  async function poll(onUpdate) {
    const now = Date.now();
    let reachable = true, snap = null;
    try {
      const r = await fetch("/api/direct/etat", { cache: "no-store" });
      snap = r.ok ? await r.json() : null;
    } catch (e) { reachable = false; }
    if (snap && snap.etat && snap.etat.derniere_fenetre != null) {
      P.seen.push({ n: snap.etat.derniere_fenetre, at: now });
      P.seen = P.seen.slice(-30);
    }
    if (now - P.replayAt > 20000 || P.replayOk !== true) {
      P.replayAt = now;
      try { P.replayOk = (await fetch("/api/rejeux", { cache: "no-store" })).ok; } catch (e) { P.replayOk = false; }
    }
    if (P.timer) onUpdate(evaluate({ reachable, snap, seen: P.seen, regieOn: !!P.regieOn(), replayOk: P.replayOk, now }));
  }
  function start(onUpdate, regieOn) {
    if (P.timer || typeof fetch === "undefined") return;
    P.regieOn = regieOn || (() => false); P.seen = []; P.replayOk = null; P.replayAt = 0;
    P.timer = setInterval(() => poll(onUpdate), 4000);
    poll(onUpdate);
  }
  function stop() { if (P.timer) clearInterval(P.timer); P.timer = null; }

  return { evaluate, start, stop };
});
