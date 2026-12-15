/* SmartMall DT-04: client of the operator control room. Offered only when the server was started with --regie
 * (GET /api/regie answers 404 otherwise, and nothing of this file shows). It asks the server for its per-run token,
 * readable by the same origin only, and posts one action of the server's closed list to /api/regie/action. It acts on
 * the experimental environment of the VM; it never reads, changes or sends a diagnosis.
 */
(function () {
  "use strict";
  const ROUTE = "/api/regie", ACTION = "/api/regie/action";
  const R = { on: false, open: false, mini: false, full: false, expect: null, token: null, labels: {}, confirmer: [], ask: null, err: null };
  const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const icon = (n) => `<svg><use href="#i-${n}"/></svg>`;
  const hms = (t) => new Date(t * 1000).toLocaleTimeString("fr-FR");
  const CONFIRM_TEXT = {
    suspendre: "Plus aucune fenêtre ne sera publiée : le direct passera en « flux interrompu ».",
    arreter: "Le collecteur termine sa fenêtre puis démonte le réseau émulé.",
  };
  const STATE = { en_cours: "en cours…", envoyee: "envoyée, attente du journal de la VM…", appliquee: "appliquée",
                  sans_effet: "sans effet", non_confirmee: "non confirmée par la VM", echec: "échec" };

  async function init(onChange) {
    try {
      const r = await fetch(ROUTE, { cache: "no-store" });
      if (!r.ok) return false;
      const j = await r.json();
      Object.assign(R, { on: true, token: j.jeton, labels: j.actions, confirmer: j.confirmer });
      onChange();
      return true;
    } catch (e) { return false; }
  }

  async function send(action, confirmed, onChange) {
    R.err = null; R.ask = null; onChange();
    try {
      const r = await fetch(ACTION, { method: "POST", cache: "no-store", headers: { "Content-Type": "application/json" },
                                      body: JSON.stringify({ action, jeton: R.token, confirme: confirmed === true }) });
      const j = await r.json().catch(() => ({}));
      if (r.status === 428) R.ask = action;
      else if (!r.ok) R.err = j.erreur || `HTTP ${r.status}`;
    } catch (e) { R.err = "serveur injoignable"; }
    onChange();
  }

  // Short labels for the buttons; the server's full label stays in the tooltip and in the confirmation.
  const SHORT = { demarrer: "Démarrer la session", panne: "Injecter SW-SEC", retablir: "Rétablir", suspendre: "Suspendre",
                  reprendre: "Reprendre", arreter: "Arrêter" };
  // The card. s: the session state pushed by the server every second (phase, injected, suspended, possible actions).
  // Folded (R.mini), it keeps the state of the environment and the last action, without the buttons.
  // o.strip (presentation): one compact line with the two actions of the demonstration and the last action's state;
  // the full card (suspend, stop, confirmations) one click away.
  function html(s, o) {
    if (!R.on || !R.open) return "";
    const ok = (a) => s && s.possibles && s.possibles[a];
    const why = (a) => (s && s.refus && s.refus[a]) || "";
    const run = s && s.action && (s.action.etat === "en_cours" || s.action.etat === "envoyee") ? s.action.action : null;
    const btn = (a, cls, ic) => `<button data-regie="${a}" class="${cls || ""}${run === a ? " run" : ""}${R.expect === a && ok(a) ? " expect" : ""}" ${ok(a) ? "" : "disabled"} title="${esc(ok(a) ? R.labels[a] : why(a))}">` +
      `${ic ? icon(ic) : ""}<span>${esc(SHORT[a] || R.labels[a])}</span></button>`;
    const flux = s && s.suspendu ? btn("reprendre", "", "play") : btn("suspendre", "", "pause");
    const a = s && s.action;
    const last = a ? `<p class="rlast ${a.etat}"><b>${esc(a.texte)}</b> · ${STATE[a.etat] || esc(a.etat)}${a.t_fin && a.etat === "appliquee" ? ` à ${hms(a.t_fin)}` : ""}${a.message ? `<small>${esc(a.message)}</small>` : ""}</p>` : "";
    const ask = R.ask ? `<div class="rask"><b>${esc(R.labels[R.ask])} ?</b><span>${esc(CONFIRM_TEXT[R.ask] || "")}</span>
        <div class="btnrow"><button class="danger" data-regie-ok="${R.ask}">Confirmer</button><button data-regie-cancel>Annuler</button></div></div>` : "";
    const env = s ? `<div class="rstate"><span class="${s.injecte ? "on" : ""}">Panne SW-SEC : ${s.injecte ? "injectée" : "non injectée"}</span>
        <span class="${s.suspendu ? "on" : ""}">Flux : ${s.suspendu ? "suspendu" : "publié"}</span></div>` : "";
    const start = s && s.phase && ["arretee", "echec"].includes(s.phase) ? btn("demarrer", "primary", "play") : "";
    const head = `<div class="rhead"><b>${icon("sliders")}Régie opérateur</b><span>` +
      `<button class="iconbtn" data-regie-mini aria-label="${R.mini ? "Déplier la régie" : "Replier la régie"}" title="${R.mini ? "Déplier" : "Replier"}"><svg style="${R.mini ? "" : "transform:rotate(180deg)"}"><use href="#i-min"/></svg></button>` +
      `<button class="iconbtn" data-regie-close aria-label="Fermer la régie" title="Fermer">${icon("x")}</button></span></div>`;
    const err = R.err ? `<p class="rlast echec"><b>Refusée</b><small>${esc(R.err)}</small></p>` : "";
    if (o && o.strip && !R.full && !R.ask) {
      const lt = a ? `<span class="rslast ${a.etat}" title="${esc(a.texte + (a.message ? " · " + a.message : ""))}">${esc(SHORT[a.action] || a.texte)} : ${STATE[a.etat] || esc(a.etat)}${a.t_fin && a.etat === "appliquee" ? ` à ${hms(a.t_fin)}` : ""}</span>` : "";
      const inj = s ? `<span class="rsinj ${s.injecte ? "on" : ""}">Panne SW-SEC : ${s.injecte ? "injectée" : "non injectée"}</span>` : `<span class="rsinj">État de la VM inconnu</span>`;
      return `<b class="rstitle">${icon("sliders")}Régie</b>${inj}${start}${btn("panne", "danger", "pulse")}${btn("retablir", "", "redo")}${lt}` +
        (R.err ? `<span class="rslast echec" title="${esc(R.err)}">Refusée</span>` : "") +
        `<button class="iconbtn" data-regie-full aria-label="Toutes les actions de la régie" title="Suspendre, arrêter…">${icon("sliders")}</button>`;
    }
    if (R.mini && !R.ask) return head + env + last + err;
    return head + `<p class="rnote">Agit sur le réseau émulé de la VM. Le modèle n'en reçoit rien.</p>${env}
      <div class="ractions">${start}${btn("panne", "danger", "pulse")}${btn("retablir", "", "redo")}${flux}${btn("arreter", "", "x")}</div>
      ${ask}${last}${err}`;
  }

  // Clicks inside the card; true when handled.
  function click(t, onChange) {
    const d = t.dataset;
    if (d.regie) { send(d.regie, false, onChange); return true; }
    if (d.regieOk) { send(d.regieOk, true, onChange); return true; }
    if ("regieCancel" in d) { R.ask = null; onChange(); return true; }
    if ("regieClose" in d) { R.open = false; R.ask = null; onChange(); return true; }
    if ("regieMini" in d) { if (R.full) R.full = false; else R.mini = !R.mini; onChange(); return true; }
    if ("regieFull" in d) { R.full = true; R.mini = false; onChange(); return true; }
    return false;
  }

  window.SMRegie = { R, init, html, click };
})();
