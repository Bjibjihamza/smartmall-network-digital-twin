/* SmartMall Enterprise: "Rejouer l'essai barrière enregistré" from DOOR-PARKING.
 * Pure model (no DOM): the replay of the first parking barrier trial (commit 12d4c53), built from the evidence
 * embedded in recorded_parking.js (window.SMRecordedParking). Three cases in five reading steps:
 *   case 1, network cut: PC-SEC cannot reach IOT-GW, an authorised badge opens the barrier locally, and the
 *           position PC-SEC knows grows stale;
 *   case 2, a refused badge: the barrier stays closed;
 *   case 3, remote command: PC-SEC shows "Commande reçue" on the acknowledgement, then "Ouverture confirmée
 *           par le capteur" on the sensor position, both carrying the command number.
 * Every status shown is read from the recorded logs at the recorded time of its event; the age of the position
 * PC-SEC knows is that time minus the sensor reading time of the last report PC-SEC had received.
 * Exposes window.SMParking in the browser and module.exports in node (tests).
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory(require("./inventory.js"), require("./payment.js"));
  else root.SMParking = factory(root.SMInventory, root.SMPayment);
})(typeof self !== "undefined" ? self : this, function (I, PAY) {
  "use strict";

  const DOOR = "DOOR-PARKING", GW = "IOT-GW", PC = "PC-SEC", BADGE = "BADGE-PARKING", SENSOR = "CAPTEUR-PARKING";
  const PATH = I.PARCOURS.find((p) => p.id === "parking").functional[0].path;   // PC-SEC → SW-SEC → DSW-1 → SW-IOT → IOT-GW
  const LOCAL_PATHS = [[BADGE, GW, DOOR], [SENSOR, GW]];
  const NODES = [...PATH, BADGE, DOOR, SENSOR];
  const CUT = ["DSW-1", "SW-IOT"];                     // UP1-SW-IOT, taken down at DSW-1's end in case 1
  const CAPTURE_OF = { "PC-SEC>SW-SEC": "P1", "SW-SEC>DSW-1": "P2", "DSW-1>SW-IOT": "P3", "SW-IOT>IOT-GW": "P4" };
  const captureOf = (a, b) => CAPTURE_OF[a + ">" + b] || CAPTURE_OF[b + ">" + a];

  const ts = (s) => Date.parse(s) / 1000;
  const sec = (x) => x.toFixed(1).replace(".", ",") + " s";
  const POS_LABEL = { "fermée": "fermée", "ouverte": "ouverte", "en mouvement": "en mouvement" };

  // ------------------------------------------------------------------ what the logs say at a given time
  function reader(R) {
    const gw = R.logs.gw.entries, pc = R.logs.pcsec.entries, jr = R.logs.journal.entries;
    const find = (list, f) => { const e = list.find(f); if (!e) throw new Error("missing evidence"); return e; };
    const rx = pc.filter((e) => e.evenement === "position_periodique_recue").map((e) => ({ t: ts(e.horodatage), position: e.position, mesure: ts(e.mesure_a) }));
    const sensor = gw.filter((e) => e.evenement === "capteur").map((e) => ({ t: ts(e.horodatage), position: e.position }));
    const fresh = R.settings.seuil_position_a_jour_s;
    return {
      gw, pc, jr, find, fresh,
      known(t) {                                   // the position PC-SEC knows at time t, and its age
        const last = rx.filter((r) => r.t <= t).pop();
        if (!last) return null;
        const age = t - last.mesure;
        return { position: last.position, age, fresh: age <= fresh };
      },
      sensorAt(t) { const s = sensor.filter((x) => x.t <= t).pop(); return s ? s.position : "fermée"; },
    };
  }

  // ------------------------------------------------------------------ events
  function buildEvents(R) {
    const L = reader(R), C = R.captures, cid = R.command, ev = [];
    const g = (name, f) => L.find(L.gw, (e) => e.evenement === name && (!f || f(e)));
    const p = (name, f) => L.find(L.pc, (e) => e.evenement === name && (!f || f(e)));
    const j = (name, cas) => L.find(L.jr, (e) => e.evenement === name && e.cas === cas);
    const tag = (line) => /· (vlan \d+|sans étiquette) ·/.exec(line)[1];
    const ttl = (line) => /· ttl (\d+) ·/.exec(line)[1];
    const note = (cap, line) => `${cap} observé · ${tag(line) === "sans étiquette" ? "sans étiquette VLAN" : "802.1Q " + tag(line)}` +
                                (cap === "P1" || cap === "P4" ? "" : ` · ttl ${ttl(line)}`);
    const still = (kind, at, t, label, title, extra) => ev.push(Object.assign({ kind, at, t, msg: { label }, title }, extra || {}));
    const hop = (from, to, dir, t, label, n, extra) => ev.push(Object.assign({ kind: "hop", from, to, dir, t, msg: { label },
      link: I.linkBetween(from, to).id, capture: captureOf(from, to) || null, note: n, title: label }, extra || {}));
    const local = (from, to, t, label) => hop(from, to, "local", t, label, "local à IOT-GW · aucun paquet réseau");
    const path = (back) => (back ? PATH.slice().reverse() : PATH);

    // Case 1: network cut, PC-SEC tries to reach IOT-GW, authorised badge, barrier opens locally.
    const cut = ts(j("reseau_coupe", 1).horodatage);
    const probe = p("test_joignabilite", (e) => e.moment === "pendant_coupure_avant_badge");
    const tProbe = ts(probe.horodatage) - probe.duree_s;
    still("cut", "DSW-1", cut, "Uplink SW-IOT coupé", "Réseau coupé", { case: 1 });
    hop(PC, "SW-SEC", "aller", tProbe, "TCP 7000 et ping vers IOT-GW", note("P1", C.P1.coupure.syn), { case: 1 });
    hop("SW-SEC", "DSW-1", "aller", tProbe, "TCP 7000 et ping vers IOT-GW", note("P2", C.P2.coupure.syn), { case: 1 });
    const tUnr = ts(p("test_joignabilite", (e) => e.moment === "pendant_coupure_apres_badge").horodatage);
    hop("DSW-1", "SW-SEC", "retour", tProbe + probe.duree_s, "Hôte 10.20.70.10 injoignable", "P2 observé · ICMP renvoyé par DSW-1", { case: 1 });
    hop("SW-SEC", PC, "retour", tProbe + probe.duree_s, "Hôte 10.20.70.10 injoignable", "P1 observé · ICMP renvoyé par DSW-1", { case: 1 });
    still("unreachable", PC, ts(probe.horodatage), "IOT-GW injoignable", "PC-SEC ne joint pas IOT-GW", { case: 1 });
    const badge1 = g("badge_presente", (e) => e.badge === R.settings.badges.autorise);
    const acc = g("badge_accepte");
    const ord1 = g("ordre_barriere", (e) => e.origine === "badge");
    const open1 = g("capteur", (e) => e.position === "ouverte" && ts(e.horodatage) > ts(ord1.horodatage));
    const close1 = g("capteur", (e) => e.position === "fermée" && ts(e.horodatage) > ts(open1.horodatage));
    local(BADGE, GW, ts(badge1.horodatage), "Badge " + badge1.badge);
    still("accept", GW, ts(acc.horodatage), "Badge accepté", "IOT-GW accepte le badge", { case: 1 });
    local(GW, DOOR, ts(ord1.horodatage), "Ordre : ouvrir");
    local(SENSOR, GW, ts(open1.horodatage), "Capteur : ouverte");
    local(SENSOR, GW, ts(close1.horodatage), "Capteur : fermée (refermeture automatique)");
    const stale = p("position_connue", (e) => e.moment === "fin_cas_1");
    still("stale", PC, ts(stale.horodatage), "Position connue périmée", "PC-SEC : position périmée", { case: 1, logged: stale });
    still("restore", "DSW-1", ts(j("reseau_retabli", 1).horodatage), "Uplink SW-IOT rétabli", "Réseau rétabli", { case: 1 });
    ev.forEach((e) => { e.case = 1; });

    // Case 2: refused badge, barrier closed.
    const n2 = ev.length;
    const reads = L.gw.filter((e) => e.evenement === "lecture_capteur" && ts(e.horodatage) > ts(j("phase_debut", 2).horodatage)
                                      && ts(e.horodatage) < ts(j("phase_fin", 2).horodatage));
    const badge2 = g("badge_presente", (e) => e.badge === R.settings.badges.inconnu);
    const ref = g("badge_refuse");
    still("read", DOOR, ts(reads[0].horodatage), "Capteur : fermée", "Barrière fermée au départ");
    local(BADGE, GW, ts(badge2.horodatage), "Badge " + badge2.badge);
    still("refuse", GW, ts(ref.horodatage), "Badge refusé · aucun ordre", "IOT-GW refuse le badge");
    still("read", DOOR, ts(reads[reads.length - 1].horodatage), "Capteur : toujours fermée", "La barrière reste fermée");
    ev.slice(n2).forEach((e) => { e.case = 2; });

    // Case 3: remote command, acknowledgement, then the sensor position, all under one command number.
    const n3 = ev.length;
    const sent = p("commande_envoyee"), got = g("commande_recue", (e) => e.commande === cid), ackRx = p("accuse_recu", (e) => e.commande === cid);
    const ord3 = g("ordre_barriere", (e) => e.commande === cid);
    const open3 = g("capteur", (e) => e.position === "ouverte" && ts(e.horodatage) > ts(ord3.horodatage));
    const posRx = p("position_recue", (e) => e.commande === cid);
    still("send", PC, ts(sent.horodatage), "Commande " + cid, "PC-SEC envoie la commande");
    path(false).forEach((a, i, P) => { if (i + 1 < P.length) hop(a, P[i + 1], "aller", ts(sent.horodatage), "Commande " + cid, note(captureOf(a, P[i + 1]), C[captureOf(a, P[i + 1])].commande.commande)); });
    still("received", GW, ts(got.horodatage), "Commande reçue · accusé envoyé", "IOT-GW reçoit la commande");
    path(true).forEach((a, i, P) => { if (i + 1 < P.length) hop(a, P[i + 1], "retour", ts(got.horodatage), "Accusé " + cid, note(captureOf(a, P[i + 1]), C[captureOf(a, P[i + 1])].commande.accuse)); });
    still("ack", PC, ts(ackRx.horodatage), "Commande reçue", "PC-SEC : « Commande reçue »");
    const n35 = ev.length;
    local(GW, DOOR, ts(ord3.horodatage), "Ordre : ouvrir");
    local(SENSOR, GW, ts(open3.horodatage), "Capteur : ouverte");
    path(true).forEach((a, i, P) => { if (i + 1 < P.length) hop(a, P[i + 1], "retour", ts(open3.horodatage), "Position : ouverte · " + cid, note(captureOf(a, P[i + 1]), C[captureOf(a, P[i + 1])].commande.position)); });
    still("confirm", PC, ts(posRx.horodatage), "Ouverture confirmée par le capteur", "PC-SEC : « Ouverture confirmée par le capteur »");
    ev.slice(n3).forEach((e) => { e.case = 3; });
    ev.slice(n35).forEach((e) => { e.confirming = true; });
    return ev;
  }

  // ------------------------------------------------------------------ state
  function stateAt(sim, k, t) {
    const ev = sim.events, e = ev[k], L = sim.L, R = sim.R;
    const idx = (kind) => ev.findIndex((x) => x.kind === kind);
    const T = e.t;
    const cutOn = k >= idx("cut") && k < idx("restore");
    // PC-SEC: its own status, and the position it knows with its age at this moment of the trial.
    let pcStatus = ["idle", "Surveille la barrière"];
    if (k >= idx("confirm")) pcStatus = ["done", "Ouverture confirmée par le capteur"];
    else if (k >= idx("ack")) pcStatus = ["waiting", "Commande reçue"];
    else if (k >= idx("send")) pcStatus = ["waiting", "Commande envoyée"];
    else if (k >= idx("restore")) pcStatus = ["idle", "IOT-GW joignable"];
    else if (k >= idx("unreachable")) pcStatus = ["ko", "IOT-GW injoignable"];
    else if (k >= idx("cut") + 1) pcStatus = ["waiting", "Tente de joindre IOT-GW"];
    const kn = e.kind === "stale" ? { position: e.logged.position, age: e.logged.age_s, fresh: e.logged.a_jour } : L.known(T);
    const known = kn ? { text: `Position connue : ${kn.position} · ${sec(kn.age)}`, fresh: kn.fresh } : { text: "Aucune position connue", fresh: false };
    // IOT-GW: what the controller is doing.
    let gwStatus = ["idle", "Barrière fermée"];
    const after = (kind) => k >= idx(kind);
    const conf = ev.findIndex((x) => x.confirming);
    if (k >= conf + 2) gwStatus = ["done", "Position envoyée à PC-SEC"];
    else if (k === conf + 1) gwStatus = ["done", "Ouverture lue par le capteur"];
    else if (k === conf) gwStatus = ["waiting", "Ordre d'ouverture donné"];
    else if (after("received")) gwStatus = ["done", "Commande reçue · accusé envoyé"];
    else if (e.case === 3) gwStatus = ["idle", "En attente de commande"];
    else if (after("refuse")) gwStatus = ["ko", `Badge ${R.settings.badges.inconnu} refusé`];
    else if (after("accept")) gwStatus = ["done", `Badge ${R.settings.badges.autorise} accepté`];
    const gwNet = cutOn ? "réseau coupé : uplink SW-IOT" : "réseau disponible";
    // Barrier: what the sensor reads now (at the end of the hop that brings its reading).
    const reading = L.sensorAt(e.kind === "hop" && e.from === SENSOR && t < 1 ? T - 0.001 : T + 0.0005);   // the sensor's own hop brings its reading
    const door = [reading === "ouverte" ? "done" : reading === "en mouvement" ? "waiting" : "idle", `Capteur : ${POS_LABEL[reading] || reading}`];
    const marker = e.kind === "hop"
      ? { dir: e.dir, from: e.from, to: e.to, t, label: e.msg.label, note: e.note }
      : { dir: ["unreachable", "ack", "confirm", "stale"].includes(e.kind) ? "retour" : e.kind === "read" || e.kind === "accept" || e.kind === "refuse" ? "local" : "aller",
          from: e.at, to: e.at, t: 1, label: e.msg.label, still: true };
    const travelled = ev.slice(0, k + (e.kind === "hop" && t < 1 ? 0 : 1)).filter((x) => x.kind === "hop")
      .map((x) => ({ dir: x.dir, from: x.from, to: x.to, link: x.link, past: x.case !== e.case }));
    return { k, t, event: e, case: e.case, marker, travelled, cut: cutOn, done: k === ev.length - 1,
             pc: pcStatus, known, gw: gwStatus, gwNet, door, drawWith: draw };
  }

  // ------------------------------------------------------------------ drawing (same rules as payment.js)
  const H = PAY.helpers;
  function draw(v, G, s) {
    if (!v) return "";
    let out = "";
    if (v.cut) {                                   // the cut uplink: a red dashed overlay and a label
      const p = G.hop(CUT[0], CUT[1], "aller"), [x, y] = H.along(p, 0.5);
      out += `<polyline class="opcut" points="${H.pts(p)}"/>`;
      out += `<g class="opcutx" ${H.scr(x, y)}><circle r="13"/><path d="M-6,-6 L6,6 M6,-6 L-6,6"/></g>`;
      out += H.pill(x, y, [{ t: "Uplink SW-IOT coupé", c: "cutl" }], "cutpill", [0, 22, "middle"]);
    }
    for (const h of v.travelled) out += `<polyline class="optrail ${h.dir}${h.past ? " past" : ""}" points="${H.pts(G.hop(h.from, h.to, h.dir))}"/>`;
    const m = v.marker;
    let x, y, a = 0;
    if (!m.still) {
      const p = G.hop(m.from, m.to, m.dir);
      out += `<polyline class="ophop ${m.dir}" points="${H.pts(p)}"/>` + H.chevrons(p, s, m.dir);
      [x, y, a] = H.along(p, H.ease(m.t));
    } else [x, y] = G.anchor(m.from);
    const pcLines = [{ t: "Poste PC-SEC", c: "k" }, { t: v.pc[1], big: true }, { t: v.known.text + (v.known.fresh ? " · à jour" : " · périmée"), c: v.known.fresh ? "fresh" : "stale" }];
    const gwLines = [{ t: "Contrôleur IOT-GW", c: "k" }, { t: v.gw[1], big: true }, { t: v.gwNet, c: v.cut ? "stale" : "fresh" }];
    const doorLines = [{ t: "Barrière DOOR-PARKING", c: "k" }, { t: v.door[1], big: true }];
    if (G.legend) {
      out += H.pill(G.legend[0], G.legend[1], [
        { t: `PC-SEC · ${v.pc[1]}`, c: "st-" + v.pc[0] }, { t: v.known.text + (v.known.fresh ? " · à jour" : " · périmée"), c: v.known.fresh ? "fresh" : "stale" },
        { t: `IOT-GW · ${v.gw[1]}`, c: "st-" + v.gw[0] }, { t: `Barrière · ${v.door[1]}`, c: "st-" + v.door[0] }], "cdev legend", [0, -1, "start"]);
    } else if (G.statuses !== false) {
      const box = (id, lines, st) => { const [ax, ay] = G.anchor(id); return H.pill(ax, ay, lines, "cdev " + st, G.callout[id + "@park"] || G.callout[id] || [0, -30, "middle"]); };
      out += box(PC, pcLines, v.pc[0]) + box(GW, gwLines, v.gw[0]) + box(DOOR, doorLines, v.door[0]);
    }
    out += `<g class="opmark ${m.dir}" ${H.scr(x, y)}><circle r="11"/>` +
           (m.still ? "" : `<path d="M-4,-6 L6,0 L-4,6 Z" transform="rotate(${a.toFixed(1)})"/>`) + `</g>`;
    const lab = m.label + (m.still || m.dir === "local" ? "" : m.dir === "aller" ? " →" : " ←");
    if (G.message !== false) out += H.pill(x, y, m.note ? [{ t: lab, mono: true }, { t: m.note, c: "obs" }] : [{ t: lab, mono: true }], "msg " + m.dir,
                  m.still && m.from === PC ? [0, 24, "middle"] : [0, -20, "middle"]);
    return out;
  }

  // ------------------------------------------------------------------ recorded trial: reading steps and proofs
  // Python's json.dumps(o, ensure_ascii=False): separators ", " and ": ", so excerpts read as the trial's files.
  function pyjson(o) {
    if (Array.isArray(o)) return "[" + o.map(pyjson).join(", ") + "]";
    if (o && typeof o === "object") return "{" + Object.entries(o).map(([k, v]) => JSON.stringify(k) + ": " + pyjson(v)).join(", ") + "}";
    return JSON.stringify(o);
  }
  function buildRecorded(R) {
    const events = buildEvents(R), L = reader(R), C = R.captures, cid = R.command;   // L: logs read at a given time
    const sim = { R, L, ref: cid, events };
    const at = (kind, from) => events.findIndex((e, i) => i >= (from || 0) && e.kind === kind);
    const line = pyjson;                             // one entry per line, written as the trial wrote its .jsonl
    const logp = (title, src, f) => ({ title, file: R.logs[src].file, kind: "log", lines: R.logs[src].entries.filter(f).map(line) });
    const capt = (p, part, keys, why) => ({ title: `Capture ${p} · ${C[p].where}`, file: C[p].file, kind: "capture",
      lines: keys.map((k) => C[p][part][k]).filter(Boolean), total: C[p].packets, unit: "paquet", why });
    const between = (a, b) => (e) => { const t = Date.parse(e.horodatage); return t >= Date.parse(a) && t <= Date.parse(b); };
    const J = (name, cas) => R.logs.journal.entries.find((e) => e.evenement === name && e.cas === cas).horodatage;
    const stale = R.logs.pcsec.entries.find((e) => e.evenement === "position_connue" && e.moment === "fin_cas_1");
    const before = R.logs.pcsec.entries.find((e) => e.evenement === "position_connue" && e.moment === "avant_commande");
    const cut = C.P4.coupure;
    const steps = [
      { title: "Réseau coupé : PC-SEC ne joint plus IOT-GW", from: 0, to: at("unreachable"),
        text: `Cas 1. L'uplink SW-IOT est coupé du côté de DSW-1 ; la liaison de secours n'existe pas dans l'essai. PC-SEC tente une ` +
              `connexion TCP et un ping vers IOT-GW : les deux échouent, et DSW-1 répond « hôte 10.20.70.10 injoignable ». ` +
              `Pendant la coupure, aucun paquet ne passe sur l'uplink SW-IOT (P3).`,
        proofs: [
          logp("Déroulement · coupure, état des interfaces", "journal", (e) => e.evenement === "reseau_coupe"),
          logp("Journal de PC-SEC · tests de joignabilité pendant la coupure", "pcsec", (e) => e.evenement === "test_joignabilite"),
          capt("P1", "coupure", ["syn", "ping", "injoignable"], "Sur le câble de PC-SEC : tentatives vers 10.20.70.10, puis l'ICMP « injoignable » envoyé par DSW-1 (10.20.81.2)."),
          capt("P2", "coupure", ["syn", "injoignable"], "Sur le trunk vers DSW-1 : les mêmes paquets, en vlan 81."),
          { title: `Capture P3 · ${C.P3.where}`, file: C.P3.file, kind: "capture", lines: [`(${C.P3.coupure.count} paquet entre la coupure et le rétablissement)`],
            why: "Rien ne franchit l'uplink coupé, ni de PC-SEC vers IOT-GW, ni l'inverse." },
        ] },
      { title: "Badge autorisé : ouverture locale", from: at("unreachable") + 1, to: at("restore"),
        text: `Le badge ${R.settings.badges.autorise} est accepté par IOT-GW, qui donne l'ordre d'ouvrir. Le capteur lit « ouverte », puis ` +
              `« fermée » après la refermeture automatique. Tout reste local à IOT-GW. Sur PC-SEC, la dernière position connue ` +
              `vieillit : ${sec(stale.age_s)} en fin de coupure, au-delà du seuil de ${sec(R.settings.seuil_position_a_jour_s)}, elle est périmée.`,
        proofs: [
          logp("Journal d'IOT-GW · événements locaux, du badge à la refermeture", "gw",
               (e) => e.canal === "local" && between(J("reseau_coupe", 1), J("retablissement_demande", 1))(e)),
          capt("P4", "coupure", ["periodique"], `Sur le câble d'IOT-GW, seuls ses rapports périodiques passent (${cut.periodiques} pendant la coupure). ` +
               "Ils s'arrêtent à SW-IOT : aucun n'arrive à PC-SEC. Rien ne concerne le badge."),
          logp("Journal de PC-SEC · position connue en fin de coupure", "pcsec", (e) => e.evenement === "position_connue" && e.moment === "fin_cas_1"),
          logp("Déroulement · rétablissement", "journal", (e) => e.evenement === "reseau_retabli"),
        ] },
      { title: "Badge refusé : la barrière reste fermée", from: at("read"), to: at("read", at("refuse")),
        text: `Cas 2. La barrière est fermée au départ. Le badge ${R.settings.badges.inconnu} est refusé : aucun ordre n'est donné. ` +
              `${R.settings.course_s + R.settings.maintien_ouverte_s} s plus tard, le capteur lit toujours « fermée ».`,
        proofs: [
          logp("Journal d'IOT-GW · relevé du capteur, badge refusé, second relevé", "gw",
               (e) => e.canal === "local" && between(J("phase_debut", 2), J("phase_fin", 2))(e)),
        ] },
      { title: "Commande distante : « Commande reçue »", from: at("send"), to: at("ack"),
        text: `Cas 3. Avec une position connue de ${sec(before.age_s)} (à jour), PC-SEC envoie la commande ${cid}. Elle est routée ` +
              `de 81 vers 70 par DSW-1 (TTL 63 en P3). IOT-GW la reçoit et renvoie aussitôt un accusé portant le même numéro : ` +
              `PC-SEC affiche « Commande reçue ».`,
        proofs: [
          logp("Journal de PC-SEC · position connue, commande envoyée", "pcsec", (e) => (e.evenement === "position_connue" && e.moment === "avant_commande") || e.evenement === "commande_envoyee"),
          capt("P1", "commande", ["syn", "commande"], "Ouverture de la connexion et commande, sur le câble de PC-SEC."),
          capt("P2", "commande", ["commande"], "Trunk vers DSW-1 : vlan 81, TTL 64."),
          capt("P3", "commande", ["commande"], "Après DSW-1 : vlan 70, TTL 63, source MAC de l'interface VLAN 70 de DSW-1 : routée."),
          capt("P4", "commande", ["syn", "commande"], "Arrivée sur le câble d'IOT-GW, même numéro de séquence qu'en P1."),
          logp("Journal d'IOT-GW · commande reçue, accusé envoyé", "gw", (e) => e.commande === cid && ["commande_recue", "accuse_envoye"].includes(e.evenement)),
          capt("P1", "commande", ["accuse"], "L'accusé revient sur le câble de PC-SEC, avec le numéro de la commande."),
          logp("Journal de PC-SEC · accusé reçu", "pcsec", (e) => e.evenement === "accuse_recu"),
        ] },
      { title: "« Ouverture confirmée par le capteur »", from: at("ack") + 1, to: events.length - 1,
        text: `IOT-GW donne l'ordre d'ouvrir. Quand le capteur lit « ouverte », IOT-GW envoie cette position pour la commande ${cid}, ` +
              `sur la même connexion. PC-SEC la reçoit après l'accusé, avec le même numéro : « Ouverture confirmée par le capteur ».`,
        proofs: [
          logp("Journal d'IOT-GW · ordre, capteur, position envoyée", "gw",
               (e) => e.commande === cid && ["ordre_barriere", "position_envoyee"].includes(e.evenement) ||
                      (e.evenement === "capteur" && Date.parse(e.horodatage) > Date.parse(R.logs.gw.entries.find((x) => x.evenement === "commande_recue").horodatage)
                       && Date.parse(e.horodatage) < Date.parse(R.logs.gw.entries.find((x) => x.evenement === "position_envoyee").horodatage) + 1)),
          capt("P4", "commande", ["accuse", "position"], "Sur le câble d'IOT-GW : l'accusé, puis la position, même numéro de commande."),
          capt("P3", "commande", ["accuse", "position"], "Vers DSW-1 : vlan 70, TTL 64."),
          capt("P2", "commande", ["accuse", "position"], "Après DSW-1 : vlan 81, TTL 63 : routées de 70 vers 81."),
          capt("P1", "commande", ["accuse", "position"], "Sur le câble de PC-SEC, dans le même ordre."),
          logp("Journal de PC-SEC · position reçue et vérification", "pcsec", (e) => ["position_recue", "verification"].includes(e.evenement)),
          { title: `Capture P2 · ${C.P2.where} · retour périodique`, file: C.P2.file, kind: "capture", lines: [C.P2.periodique], total: C.P2.packets,
            unit: "paquet", why: "Retour périodique : un rapport de position, routé de 70 vers 81 comme la réponse." },
          logp("Journal de PC-SEC · position connue en fin d'essai", "pcsec", (e) => e.evenement === "position_connue" && e.moment === "fin_essai"),
        ] },
    ];
    const meta = {
      title: "Essai barrière enregistré · DOOR-PARKING", mention: "Mode ouvert : rejeu de l'essai réel enregistré",
      refLabel: "Commande", ref: cid, banner: `Essai barrière enregistré · essai réel · commit ${R.commit}`,
      note: `Choix d'affichage, pas la durée réelle de l'essai. Âges et états lus dans les journaux à l'heure de chaque événement ; ` +
            `passages réseau observés aux 4 points de capture, échanges locaux lus dans le journal d'IOT-GW.`,
      marks: [cid, "vlan 81", "vlan 70", "ttl 63", "ICMP host 10.20.70.10 unreachable", R.settings.badges.autorise, R.settings.badges.inconnu,
              "\"a_jour\": false", "\"joignable\": false", "NO-CARRIER", "Ouverture confirmée par le capteur", "\"position\": \"ouverte\"",
              "\"evenement\": \"badge_refuse\"", "\"ordre_barriere\": false"],
    };
    return { sim, steps, rec: R, meta, nodes: NODES, paths: [PATH, ...LOCAL_PATHS] };
  }
  function recordedStepOf(rec, k) { return rec.steps.findIndex((s) => k >= s.from && k <= s.to); }

  return { DOOR, GW, PC, PATH, LOCAL_PATHS, NODES, captureOf, buildEvents, stateAt, draw, buildRecorded, recordedStepOf };
});
