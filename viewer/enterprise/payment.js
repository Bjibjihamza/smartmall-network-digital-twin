/* SmartMall Enterprise: "Lancer un paiement test" from POS-A, an illustrative simulation of the planned path.
 * Pure model (no DOM): the ordered events of one successful payment, and the state shown at any point
 * (event index k, progress t within a hop). Nothing is measured: no latency, no telemetry, no fault.
 * Exposes window.SMPayment in the browser and module.exports in node (tests).
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory(require("./inventory.js"));
  else root.SMPayment = factory(root.SMInventory);
})(typeof self !== "undefined" ? self : this, function (I) {
  "use strict";

  const POS = "POS-A", SERVICE = "SRV-EXTERNAL";
  // Planned path of the Caisse route (HEALTHY_OPERATION.md §1): DSW-1 is the active gateway, the
  // service address 203.0.113.10 is taken as already known (the tills' DNS server is still open, Q-22).
  const PATH = I.PARCOURS.find((p) => p.id === "caisse").functional[0].path;

  const HOP_NOTE = {
    "POS-A>SW-COM-N": "câble d'accès de la caisse",
    "SW-COM-N>DSW-1": "uplink vers DSW-1, chemin principal prévu",
    "DSW-1>R-EDGE": "DSW-1, passerelle des caisses, vers la bordure",
    "R-EDGE>R-ISP": "traduction d'adresse (NAT), puis sortie vers le fournisseur",
    "R-ISP>SRV-EXTERNAL": "Internet simulé, jusqu'au service de paiement",
  };
  const note = (a, b) => HOP_NOTE[a + ">" + b] || HOP_NOTE[b + ">" + a] || "";

  const POS_STATUS = { idle: "Prête", waiting: "En attente de confirmation", confirmed: "Paiement confirmé" };
  const SRV_STATUS = { idle: "En attente de demande", accepted: "Transaction acceptée par le service" };

  // A fictitious reference, e.g. TX-POSA-4821-K7. `seed` makes it reproducible in tests.
  function newRef(seed) {
    let x = seed != null ? seed : Math.floor(Math.random() * 1e9);
    const rnd = () => { x = (x * 1103515245 + 12345) % 2147483648; return x; };
    const L = "ABCDEFGHJKLMNPQRSTUVWXYZ";
    return `TX-POSA-${String(1000 + (rnd() % 9000))}-${L[rnd() % L.length]}${rnd() % 10}`;
  }

  // Ordered events. Messages are objects: the response copies the reference of the request the
  // service received, never the till's own copy, so a matching reference proves a real round trip.
  function build(ref) {
    const request = { type: "demande", ref, from: POS, to: SERVICE, amount: "1,00 MAD (test)" };
    const ev = [];
    ev.push({ kind: "start", at: POS, msg: request,
              title: "Demande créée", text: `POS-A crée la transaction ${ref} et l'envoie. La caisse attend la confirmation.` });
    for (let i = 0; i + 1 < PATH.length; i++)
      ev.push({ kind: "hop", dir: "aller", from: PATH[i], to: PATH[i + 1], msg: request, link: I.linkBetween(PATH[i], PATH[i + 1]).id,
                title: "Aller : demande", text: `La demande ${ref} va de ${PATH[i]} à ${PATH[i + 1]} : ${note(PATH[i], PATH[i + 1])}.` });
    const received = ev[ev.length - 1].msg;                       // what the service actually got
    const response = { type: "réponse", ref: received.ref, from: SERVICE, to: POS, result: "acceptée" };
    ev.push({ kind: "accept", at: SERVICE, msg: response,
              title: "Acceptée par le service", text: `Le service de paiement accepte la transaction ${received.ref} et renvoie la réponse.` });
    for (let i = PATH.length - 1; i > 0; i--)
      ev.push({ kind: "hop", dir: "retour", from: PATH[i], to: PATH[i - 1], msg: response, link: I.linkBetween(PATH[i], PATH[i - 1]).id,
                title: "Retour : réponse", text: `La réponse ${response.ref} revient de ${PATH[i]} à ${PATH[i - 1]}.` });
    ev.push({ kind: "confirm", at: POS, msg: response,
              title: "Confirmé à la caisse", text: `POS-A reçoit la réponse ${response.ref}, même référence que sa demande : paiement confirmé.` });
    return { ref, request, response, events: ev };
  }

  // State displayed once event k is reached with progress t (0..1) inside it. A hop is "reached" when it
  // starts; its message has arrived only at t = 1. The till confirms only on the confirm event, i.e.
  // after the response has arrived back on POS-A.
  function stateAt(sim, k, t) {
    const ev = sim.events, e = ev[k];
    const acc = ev.findIndex((x) => x.kind === "accept"), conf = ev.length - 1;
    const pos = k >= conf ? "confirmed" : "waiting";
    const srv = k >= acc ? "accepted" : "idle";
    const posRef = k >= conf ? ev[conf].msg.ref : sim.request.ref;
    let marker = null;
    if (e.kind === "hop") marker = { dir: e.dir, from: e.from, to: e.to, t, ref: e.msg.ref, type: e.msg.type, note: e.note || null };
    else marker = { dir: e.kind === "start" ? "aller" : "retour", from: e.at, to: e.at, t: 1, ref: e.msg.ref, type: e.msg.type, still: true };
    const travelled = ev.slice(0, k + (e.kind === "hop" && t < 1 ? 0 : 1)).filter((x) => x.kind === "hop").map((x) => ({ dir: x.dir, link: x.link, from: x.from, to: x.to }));
    return { k, t, event: e, pos, posText: POS_STATUS[pos], posRef, srv, srvText: SRV_STATUS[srv],
             srvRef: k >= acc ? ev[acc].msg.ref : null, marker, travelled, done: k >= conf };
  }

  // ------------------------------------------------------------------ drawing (SVG strings, shared by both views)
  // G: geometry of one view. G.hop(from, to, dir) -> points of that hop in svg units, oriented from -> to;
  // G.anchor(id) -> [x, y] where the device's marker sits; G.callout[id] -> [dx px, dy px, anchor].
  // s: svg units per screen pixel, so labels keep a constant size on screen (CSS var --s does the same).
  const esc = (x) => String(x).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const pts = (p) => p.map((q) => q[0].toFixed(1) + "," + q[1].toFixed(1)).join(" ");
  const ease = (t) => (t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2);
  const scr = (x, y, extra) => `style="transform: translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)${extra || ""} scale(var(--s))"`;

  function along(p, t) {
    const seg = [];
    let L = 0;
    for (let i = 0; i + 1 < p.length; i++) { const d = Math.hypot(p[i + 1][0] - p[i][0], p[i + 1][1] - p[i][1]); seg.push(d); L += d; }
    let r = Math.max(0, Math.min(1, t)) * L;
    for (let i = 0; i < seg.length; i++) {
      if (r <= seg[i] || i === seg.length - 1) {
        const f = seg[i] ? Math.min(1, r / seg[i]) : 0, a = p[i], b = p[i + 1];
        return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI];
      }
      r -= seg[i];
    }
    return [p[0][0], p[0][1], 0];
  }
  function chevrons(p, s, dir) {                    // direction marks every ~70 screen px along the hop
    let out = "", L = 0;
    for (let i = 0; i + 1 < p.length; i++) L += Math.hypot(p[i + 1][0] - p[i][0], p[i + 1][1] - p[i][1]);
    const n = Math.max(1, Math.floor(L / (70 * s)));
    for (let k = 1; k <= n; k++) {
      const [x, y, a] = along(p, (k - 0.5) / n);
      out += `<path class="opchev ${dir}" ${scr(x, y, ` rotate(${a.toFixed(1)}deg)`)} d="M-6,-7 L4,0 L-6,7"/>`;
    }
    return out;
  }
  function pill(x, y, lines, cls, place) {           // a callout of a few lines, constant size on screen
    const [dx, dy, anchor] = place;
    const w = Math.max(...lines.map((l) => l.t.length * (l.mono ? 8.1 : l.big ? 9.4 : 7.4))) + 22;
    const h = lines.length * 19 + 12;
    const x0 = anchor === "end" ? -w : anchor === "start" ? 0 : -w / 2;
    const y0 = dy < 0 ? -h : dy > 0 ? 0 : -h / 2;
    let s = `<g class="oppill ${cls}" ${scr(x, y)}><g transform="translate(${dx},${dy})">` +
            `<rect x="${x0}" y="${y0}" width="${w}" height="${h}" rx="9"/>`;
    lines.forEach((l, i) => { s += `<text class="${l.c || ""}${l.mono ? " mono" : ""}${l.big ? " big" : ""}" x="${x0 + 11}" y="${y0 + 21 + i * 19}">${esc(l.t)}</text>`; });
    return s + `</g></g>`;
  }

  function draw(v, G, s) {
    if (!v) return "";
    let out = "";
    for (const h of v.travelled) out += `<polyline class="optrail ${h.dir}" points="${pts(G.hop(h.from, h.to, h.dir))}"/>`;
    const m = v.marker;
    let x, y, a = 0;
    if (!m.still) {
      const p = G.hop(m.from, m.to, m.dir);
      out += `<polyline class="ophop ${m.dir}" points="${pts(p)}"/>` + chevrons(p, s, m.dir);
      [x, y, a] = along(p, ease(m.t));
    } else [x, y] = G.anchor(m.from);
    // Status callouts on the till and on the service (not repeated in the 2D pane of the combined view).
    const pa = G.anchor(POS), sa = G.anchor(SERVICE);
    if (G.statuses !== false) out += pill(pa[0], pa[1], [{ t: "Caisse POS-A", c: "k" }, { t: v.posText, big: true }, { t: v.posRef, mono: true }],
                "pos " + v.pos, G.callout[POS]);
    if (G.statuses !== false) out += pill(sa[0], sa[1], [{ t: "Service de paiement · SRV-EXTERNAL", c: "k" }, { t: v.srvText, big: true },
                               { t: v.srvRef || "—", mono: true }], "srv " + v.srv, G.callout[SERVICE]);
    // The moving message: a dot with an arrow in the direction of travel, and its label.
    const lab = (m.type === "demande" ? "Demande " : "Réponse ") + m.ref + (m.dir === "aller" ? " →" : " ←");
    out += `<g class="opmark ${m.dir}" ${scr(x, y)}><circle r="11"/>` +
           (m.still ? "" : `<path d="M-4,-6 L6,0 L-4,6 Z" transform="rotate(${a.toFixed(1)})"/>`) + `</g>`;
    if (G.message !== false) out += pill(x, y, m.note ? [{ t: lab, mono: true }, { t: m.note, c: "obs" }] : [{ t: lab, mono: true }], "msg " + m.dir,
                m.still && m.from === POS ? [0, 24, "middle"] : [0, -20, "middle"]);   // below the till, clear of its callout
    return out;
  }

  // ------------------------------------------------------------------ recorded payment (trial 1, commit 2471f77)
  // Same 13 events as the simulation, but carrying what was observed at the five capture points of the
  // trial, grouped in four reading steps; each step points to the evidence that shows it. `R` is the
  // data embedded by scripts/build_recorded_payment.py (window.SMRecordedPayment).
  const CAPTURE_OF = { "POS-A>SW-COM-N": "P1", "SW-COM-N>DSW-1": "P2", "DSW-1>R-EDGE": "P3", "R-EDGE>R-ISP": "P4", "R-ISP>SRV-EXTERNAL": "P5" };
  const captureOf = (a, b) => CAPTURE_OF[a + ">" + b] || CAPTURE_OF[b + ">" + a];
  const RX = { syn: /Flags \[S\],/, post: /POST \/paiement/, ok: /200 OK/ };

  function buildRecorded(R) {
    const sim = build(R.reference);
    const C = R.captures, find = (p, rx) => C[p].lines.find((l) => rx.test(l));
    const privSrc = /([\d.]+)\.(\d+) > /.exec(find("P1", RX.syn));          // 10.20.31.10, client port
    const natSrc = /([\d.]+)\.(\d+) > /.exec(find("P4", RX.syn));           // 198.51.100.2, same port
    const seq = /seq (\d+)/.exec(find("P1", RX.syn))[1];
    const svc = R.service.entries[0], sent = R.till.entries[0], got = R.till.entries[1];
    const hopNote = (from, to, dir) => {
      const p = captureOf(from, to);
      const lab = { P1: "sans étiquette VLAN", P2: "802.1Q · vlan 31" }[p] ||
                  (p === "P3" ? (dir === "aller" ? "source " : "destination ") + privSrc[1]
                              : (dir === "aller" ? "source " : "destination ") + natSrc[1]);
      return `${p} observé · ${lab}`;
    };
    sim.events.forEach((e) => { if (e.kind === "hop") { e.capture = captureOf(e.from, e.to); e.note = hopNote(e.from, e.to, e.dir); } });

    const json = (o) => JSON.stringify(o, null, 2).split("\n");
    const capt = (p, rxs, why) => ({ title: `Capture ${p} · ${C[p].where}`, file: C[p].file, kind: "capture",
      lines: rxs.map((rx) => find(p, rx)), total: C[p].lines.length, why });
    const steps = [
      { title: "La caisse envoie la requête", from: 0, to: 1,
        text: `POS-A envoie POST /paiement avec son identifiant et la référence ${R.reference} (1,00 MAD, transaction de test). ` +
              `Sur son câble d'accès, la capture P1 voit partir la connexion vers 203.0.113.10, sans étiquette VLAN.`,
        proofs: [
          { title: "Journal de la caisse POS-A · demande envoyée", file: R.till.file, kind: "log", lines: json(sent) },
          capt("P1", [RX.syn, RX.post], "Ouverture de la connexion, puis la requête HTTP. Aucune étiquette VLAN sur le port d'accès."),
        ] },
      { title: "Le trunk montre le VLAN 31", from: 2, to: 2,
        text: `Sur l'uplink SW-COM-N → DSW-1, la capture P2 montre les mêmes trames étiquetées 802.1Q « vlan 31 ». ` +
              `Le numéro de séquence ${seq} est celui vu en P1 : c'est la même connexion.`,
        proofs: [
          capt("P2", [RX.syn, RX.post, RX.ok], "Aller et retour portent l'étiquette vlan 31 sur le trunk."),
          capt("P1", [RX.syn], "Pour comparaison : la même ouverture en P1, sans étiquette."),
        ] },
      { title: "R-EDGE change l'adresse", from: 3, to: 4,
        text: `Avant R-EDGE (P3), la source est encore ${privSrc[1]}. Après R-EDGE (P4), elle devient ${natSrc[1]}, ` +
              `même port ${natSrc[2]}, même séquence. Le compteur de la règle NAT du VLAN 31 passe de 0 à 1.`,
        proofs: [
          capt("P3", [RX.syn, RX.post], "Côté intérieur : source privée."),
          capt("P4", [RX.syn, RX.post], "Côté extérieur : source traduite, même port, même séquence."),
          { title: `Compteur de la règle NAT de R-EDGE (${R.nat.tool}), avant puis après`, file: R.nat.file, kind: "capture",
            lines: [R.nat.rule_before, R.nat.rule_after], why: "Règle des sources 10.20.31.0/28 (VLAN 31). Première colonne : paquets traduits, 0 avant l'essai, 1 après (l'ouverture de la connexion)." },
          { title: "Suivi de connexion (conntrack) sur R-EDGE", file: R.nat.file, kind: "capture", lines: [R.nat.conntrack],
            why: "Aller : source privée ; retour attendu vers l'adresse traduite." },
        ] },
      { title: "Le service accepte, la caisse confirme", from: 5, to: sim.events.length - 1,
        text: `SRV-EXTERNAL journalise la requête reçue de ${svc.source} et répond « ${svc.reponse.resultat} » avec la même référence. ` +
              `La réponse revient par le même chemin ; POS-A vérifie le résultat, la référence et la caisse : « ${got.etat} ».`,
        proofs: [
          { title: "Journal du service SRV-EXTERNAL · requête reçue et réponse", file: R.service.file, kind: "log", lines: json(svc) },
          capt("P5", [RX.post, RX.ok], "Arrivée au service depuis l'adresse traduite, puis la réponse HTTP 200."),
          capt("P1", [RX.ok], "La réponse revient sur le câble de la caisse, vers l'adresse privée."),
          { title: "Journal de la caisse POS-A · réponse reçue et vérifiée", file: R.till.file, kind: "log", lines: json(got) },
        ] },
    ];
    return { sim, steps, rec: R, seq, privateSource: privSrc[1], natSource: natSrc[1], port: natSrc[2] };
  }
  function recordedStepOf(rec, k) { return rec.steps.findIndex((s) => k >= s.from && k <= s.to); }

  return { POS, SERVICE, PATH, POS_STATUS, SRV_STATUS, newRef, build, stateAt, draw, along, buildRecorded, recordedStepOf, captureOf,
           helpers: { esc, pts, ease, scr, along, chevrons, pill } };   // shared with camera.js (same look, same scale rules)
});
