/* SmartMall Enterprise: diagnostic replay (phase 7.1). Pure model (no DOM, no network).
 *
 * The replay server (scripts/replay_server_7_1.py) loads Diagnostician() once and diagnoses recorded collector
 * windows sent by the viewer. This module turns ONE diagnostic output (contract smartmall-diagnostic/1) into what
 * both views draw and what the panel says. Its inputs are the diagnostic output and the static inventory only:
 * the ground truth of the replay is never an argument of marks(), frame() or hypotheses(), so it cannot drive
 * the highlight. It is shown elsewhere, in its own box.
 *
 * Exposes window.SMDiagnostic in the browser and module.exports in node (tests).
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory(require("./inventory.js"));
  else root.SMDiagnostic = factory(root.SMInventory);
})(typeof self !== "undefined" ? self : this, function (I) {
  "use strict";

  const CONTRACT = "smartmall-diagnostic/1";
  const API = { state: "/api/etat", replays: "/api/rejeux", truth: "/api/verite", diagnose: "/api/diagnostic",
                live: { state: "/api/direct/etat", stream: "/api/direct/flux", shown: "/api/direct/affiche" } };

  // What each source of the contract measures (FAULT_PROTOCOL_4_4.md §2), for the "mesures indisponibles" box.
  const SOURCES = {
    "U-PAY": "paiement de POS-A", "U-VID": "envoi vidéo de CAM-ENTREE", "S-NVR": "enregistrements du NVR",
    "U-CONS": "consultation vidéo depuis PC-SEC", "U-PARK-CMD": "commande de la barrière depuis PC-SEC",
    "U-PARK-RAP": "rapports de position du parking", "S-IOTGW": "journal d'IOT-GW", "U-WIFI-V": "Wi-Fi visiteurs (GUEST-1)",
    "U-WIFI-P": "Wi-Fi personnel (STAFF-1)", "S-DHCP": "DHCP et DNS de SRV-INFRA", "S-INTRANET": "intranet de SRV-APP",
    "S-RELAIS": "relais DHCP de DSW-1", "CNT-IF": "compteurs d'interfaces", "CNT-NAT": "compteurs NAT de R-EDGE",
    "CNT-ACL": "compteurs ACL de DSW-1",
  };
  const FEMININE = new Set(["pos", "camera", "ap", "gateway"]);
  const NOUN = { pos: "Caisse", camera: "Caméra", ap: "Borne Wi-Fi", gateway: "Passerelle IoT", switch: "Switch",
                 l3switch: "Switch de distribution", router: "Routeur", server: "Serveur", pc: "Poste" };

  // A short French sentence for one cause, built from its family, its target and its object (never from the truth).
  function causeText(c) {
    const e = I.get(c.cible), kind = e && e.kind, obj = c.objet;
    const thing = e && e.type !== "link" ? `${NOUN[kind] || "Équipement"} ${c.cible}` : `câble ${c.cible}`;
    const fem = FEMININE.has(kind);
    switch (c.famille) {
      case "EXTINCTION": return `${thing} ${fem ? "éteinte" : "éteint"}`;
      case "COUPURE": return `Câble ${c.cible} coupé`;
      case "PERTE": return `Pertes de paquets sur le câble ${c.cible}`;
      case "TROU_NOIR": return `${thing} : trafic avalé (trou noir)`;
      case "ACL": return `Règle ${obj} bloquante sur ${c.cible}`;
      case "NAT": return `Traduction ${obj} absente sur ${c.cible}`;
      case "ROUTE": return `${obj[0].toUpperCase() + obj.slice(1)} absente sur ${c.cible}`;
      case "SERVICE": return `Service ${obj} arrêté sur ${c.cible}`;
      case "SVI": return `Interface ${obj} arrêtée sur ${c.cible}`;
      case "VLAN_TRUNK": return `${obj} retiré du trunk ${c.cible}`;
      default: return `${c.famille} sur ${c.cible}`;
    }
  }
  // "Caisse POS-A éteinte ou câble ACC-POS-A coupé"
  function groupText(diag) {
    const g = diag.groupe_accepte;
    if (!g) return "";
    const byCause = Object.fromEntries(diag.causes.map((c) => [c.cause, c]));
    return g.causes.map((k, i) => { const t = causeText(byCause[k]); return i ? t[0].toLowerCase() + t.slice(1) : t; }).join(" ou ");
  }

  // State of the panel: which card to show.
  function kind(diag) {
    if (!diag) return "absent";
    if (diag.statut === "entree_insuffisante") return "insuffisante";
    if (diag.statut === "entree_invalide") return "invalide";
    if (!diag.detection.alerte) return "sain";
    return diag.groupe_accepte ? "paire" : "alerte";
  }

  // The three ranked hypotheses, as the panel lists them. Scores are model scores, shown as they are.
  function hypotheses(diag) {
    if (kind(diag) !== "alerte" && kind(diag) !== "paire") return [];
    const grp = new Set(diag.groupe_accepte ? diag.groupe_accepte.causes : []);
    return diag.causes.map((c) => ({ rank: c.rang, cause: c.cause, target: c.cible, family: c.famille, text: causeText(c),
                                     score: c.score_modele, inGroup: grp.has(c.cause), isLink: !!(I.get(c.cible) && I.get(c.cible).type === "link") }));
  }

  // Equipment whose measures are missing in this window: the equipment the contract lists, and the owners of the
  // interfaces without counters (ifOwner: interface -> equipment, served by the replay server from the topology).
  function unmeasured(diag, ifOwner) {
    const out = new Set();
    if (!diag || !diag.mesures_indisponibles) return out;
    const u = diag.mesures_indisponibles;
    for (const e of u.equipements || []) if (I.get(e)) out.add(e);
    for (const i of u.interfaces || []) { const o = ifOwner && ifOwner[i]; if (o && I.get(o)) out.add(o); }
    return out;
  }

  // What both views mark: target id -> {rank, group, ranks}. A target named by two hypotheses keeps its best rank
  // and lists both (ranks [1, 3]: "SW-SEC éteint" and "SW-SEC trou noir"). A cause on a link marks the link; its two ends are related.
  // When the first two causes form the accepted pair, both carry rank 1 and group true ("l'un ou l'autre").
  function marks(diag) {
    const m = new Map(), related = new Set(), links = new Set();
    for (const h of hypotheses(diag)) {
      const rank = h.inGroup ? 1 : h.rank;
      const prev = m.get(h.target);
      if (!prev) m.set(h.target, { rank, group: h.inGroup, cause: h.cause, ranks: [h.rank] });
      else { prev.ranks.push(h.rank); if (rank < prev.rank) Object.assign(prev, { rank, group: h.inGroup, cause: h.cause }); }
      const e = I.get(h.target);
      if (e && e.type === "link") { links.add(e.id); related.add(e.a); related.add(e.b); }
    }
    for (const id of m.keys()) related.delete(id);
    return { marks: m, links, related };
  }

  // Objects to frame in both views: the marked targets and their ends; nothing on a healthy or insufficient window.
  function frame(diag) {
    const k = marks(diag), ids = new Set(k.related);
    for (const id of k.marks.keys()) { const e = I.get(id); if (e && e.type === "link") { ids.add(e.a); ids.add(e.b); } else ids.add(id); }
    return [...ids];
  }
  // World rectangle [x0, y0, x1, y1] (metres) around devices, for the 3D view; at least 14 × 10 m.
  function worldRect(ids) {
    const ps = ids.map((id) => I.get(id)).filter((e) => e && e.pos).map((e) => e.pos);
    if (!ps.length) return null;
    let x0 = Math.min(...ps.map((p) => p[0])) - 6, x1 = Math.max(...ps.map((p) => p[0])) + 6;
    let y0 = Math.min(...ps.map((p) => p[1])) - 6, y1 = Math.max(...ps.map((p) => p[1])) + 6;
    if (x1 - x0 < 14) { const c = (x0 + x1) / 2; x0 = c - 7; x1 = c + 7; }
    if (y1 - y0 < 10) { const c = (y0 + y1) / 2; y0 = c - 5; y1 = c + 5; }
    return [x0, y0, x1, y1];
  }

  // French number with a comma, as many decimals as given.
  const num = (x, d) => Number(x).toFixed(d).replace(".", ",");
  // Detector score against the frozen threshold: "0,000172 < seuil 0,001641".
  function detectionText(diag) {
    const d = diag && diag.detection;
    if (!d) return "";
    const fmt = (x) => (x >= 0.01 ? num(x, 4) : num(x, 6));
    return `score ${fmt(d.score)} ${d.alerte ? "≥" : "<"} seuil ${fmt(d.seuil)}`;
  }

  // ---- live mode (phase 7.2). The server (scripts/live_server_7_2.py) decides the freshness of the stream:
  // a_jour, perime (the next window is overdue), interrompu (no line, or the stream from the VM ended), attente.
  // The browser adds one case of its own: no event from the server for SILENT_MS (server stopped).
  const SILENT_MS = 5000;
  const FRESH = {
    attente: { tag: "EN ATTENTE", text: "en attente de la première fenêtre du collecteur" },
    a_jour: { tag: "À JOUR", text: "dernière fenêtre reçue et diagnostiquée" },
    perime: { tag: "DONNÉES PÉRIMÉES", text: "la fenêtre suivante n'est pas arrivée à temps : le diagnostic affiché n'est plus garanti" },
    interrompu: { tag: "FLUX INTERROMPU", text: "plus rien ne parvient du collecteur de la VM : le diagnostic affiché n'est plus garanti" },
  };
  // Freshness seen by the browser: the server's state, or "interrompu" if the server itself fell silent.
  function liveFreshness(etat, lastEventMs, nowMs) {
    if (lastEventMs == null) return "attente";
    if (nowMs - lastEventMs > SILENT_MS) return "interrompu";
    return etat && FRESH[etat.etat] ? etat.etat : "attente";
  }
  // "il y a 12 s", "il y a 2 min 05 s"
  function ago(s) {
    if (s == null || !isFinite(s)) return "";
    s = Math.max(0, Math.round(s));
    return s < 60 ? `il y a ${s} s` : `il y a ${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s`;
  }
  // Short label of one window of the history strip.
  const HIST = { sain: "pas d'alerte", alerte: "alerte", paire: "alerte (paire)", insuffisante: "entrée insuffisante",
                 invalide: "entrée invalide", manquante: "fenêtre manquante" };

  // ---- presentation names (DT-03). Functional names of the four replay scenarios, chosen from what each recorded
  // window shows; the scenario id comes from the replay file, never from the diagnostic output.
  const SCENARIO_NAMES = {
    parcours: "Défaillance du switch de sécurité",
    paire: "Caisse ou liaison d'accès",
    insuffisante: "Mesures insuffisantes",
    cible_reservee: "Panne du service Web sur une cible inédite",
  };
  function scenarioName(s) { return SCENARIO_NAMES[s.id] || s.titre; }
  // Failure family of a hypothesis, in words.
  const FAMILY = { EXTINCTION: "extinction", COUPURE: "coupure de câble", PERTE: "pertes de paquets", TROU_NOIR: "trou noir",
                   ACL: "règle de filtrage", NAT: "traduction d'adresses", ROUTE: "route absente", SERVICE: "service arrêté",
                   SVI: "interface VLAN arrêtée", VLAN_TRUNK: "VLAN retiré du trunk", DELAI: "délai", DEBIT: "débit" };
  function familyText(f) { return FAMILY[f] || String(f).toLowerCase().replace("_", " "); }

  return { CONTRACT, API, SOURCES, SCENARIO_NAMES, scenarioName, familyText, causeText, groupText, kind, hypotheses, unmeasured, marks, frame, worldRect, detectionText, num,
           SILENT_MS, FRESH, liveFreshness, ago, HIST };
});
