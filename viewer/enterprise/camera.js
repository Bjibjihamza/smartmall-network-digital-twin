/* SmartMall Enterprise: "Rejouer l'essai caméra enregistré" from CAM-ENTREE.
 * Pure model (no DOM): the replay of the first camera healthy-operation trial (commit 67fe39d), built from the
 * evidence embedded in recorded_camera.js (window.SMRecordedCamera). CAM-ENTREE sends image 008 to the NVR on
 * VLAN 80; PC-SEC then asks the NVR for the latest image through DSW-1, which routes it between VLAN 81 and 80.
 * The final step shows the PNG PC-SEC really received, its measured age and the SHA-256 of the three copies,
 * recomputed here from the embedded bytes. Shares the event/state model and the drawing rules of payment.js.
 * Exposes window.SMCamera in the browser and module.exports in node (tests).
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory(require("./inventory.js"), require("./payment.js"));
  else root.SMCamera = factory(root.SMInventory, root.SMPayment);
})(typeof self !== "undefined" ? self : this, function (I, PAY) {
  "use strict";

  const CAM = "CAM-ENTREE", NVR = "NVR", PC = "PC-SEC";
  const route = I.PARCOURS.find((p) => p.id === "camera");
  const REC_PATH = route.functional[0].path;          // CAM-ENTREE → SW-SEC → DSW-1 → SW-SRV → NVR
  const CON_PATH = route.functional[1].path;          // PC-SEC → SW-SEC → DSW-1 → SW-SRV → NVR
  const NODES = [...new Set([...REC_PATH, ...CON_PATH])];

  // Capture points of the trial (scripts/enterprise_camera_trial.py, CAPTURES and PATHS).
  const CAPTURE_OF = { "CAM-ENTREE>SW-SEC": "P1", "PC-SEC>SW-SEC": "P2", "SW-SEC>DSW-1": "P3", "DSW-1>SW-SRV": "P4", "SW-SRV>NVR": "P5" };
  const captureOf = (a, b) => CAPTURE_OF[a + ">" + b] || CAPTURE_OF[b + ">" + a];

  // ------------------------------------------------------------------ SHA-256 (FIPS 180-4), to check the copies offline
  const K = [0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01,
    0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f,
    0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70,
    0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
    0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2];
  function sha256(bytes) {
    const n = bytes.length, len = ((n + 9 + 63) >> 6) << 6, m = new Uint8Array(len);
    m.set(bytes); m[n] = 0x80;
    const bits = n * 8;
    for (let i = 0; i < 4; i++) m[len - 1 - i] = (bits >>> (8 * i)) & 0xff;
    m[len - 5] = Math.floor(bits / 0x100000000) & 0xff;
    const H = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19], w = new Array(64);
    const r = (x, c) => (x >>> c) | (x << (32 - c));
    for (let o = 0; o < len; o += 64) {
      for (let i = 0; i < 16; i++) w[i] = (m[o + 4 * i] << 24) | (m[o + 4 * i + 1] << 16) | (m[o + 4 * i + 2] << 8) | m[o + 4 * i + 3];
      for (let i = 16; i < 64; i++) {
        const s0 = r(w[i - 15], 7) ^ r(w[i - 15], 18) ^ (w[i - 15] >>> 3), s1 = r(w[i - 2], 17) ^ r(w[i - 2], 19) ^ (w[i - 2] >>> 10);
        w[i] = (w[i - 16] + s0 + w[i - 7] + s1) | 0;
      }
      let [a, b, c, d, e, f, g, h] = H;
      for (let i = 0; i < 64; i++) {
        const t1 = (h + (r(e, 6) ^ r(e, 11) ^ r(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i]) | 0;
        const t2 = ((r(a, 2) ^ r(a, 13) ^ r(a, 22)) + ((a & b) ^ (a & c) ^ (b & c))) | 0;
        h = g; g = f; f = e; e = (d + t1) | 0; d = c; c = b; b = a; a = (t1 + t2) | 0;
      }
      H[0] = (H[0] + a) | 0; H[1] = (H[1] + b) | 0; H[2] = (H[2] + c) | 0; H[3] = (H[3] + d) | 0;
      H[4] = (H[4] + e) | 0; H[5] = (H[5] + f) | 0; H[6] = (H[6] + g) | 0; H[7] = (H[7] + h) | 0;
    }
    return H.map((x) => (x >>> 0).toString(16).padStart(8, "0")).join("");
  }
  const B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
  function fromBase64(s) {
    s = s.replace(/=+$/, "");
    const out = new Uint8Array(Math.floor(s.length * 3 / 4));
    let bits = 0, acc = 0, j = 0;
    for (const ch of s) { acc = (acc << 6) | B64.indexOf(ch); bits += 6; if (bits >= 8) { bits -= 8; out[j++] = (acc >> bits) & 0xff; } }
    return out;
  }

  // ------------------------------------------------------------------ events and state
  const IMG = (R) => "Image " + String(R.sequence).padStart(3, "0");
  const ms = (s) => s.toFixed(3).replace(".", ",") + " s";
  const short = (h) => h.slice(0, 8) + "…";

  function buildEvents(R) {
    const img = IMG(R), ev = [];
    const hops = (path, back, dir, msg, phase, note) => {
      const p = back ? path.slice().reverse() : path;
      for (let i = 0; i + 1 < p.length; i++) {
        const from = p[i], to = p[i + 1], capture = captureOf(from, to);
        ev.push({ kind: "hop", dir, from, to, msg, phase, capture, link: I.linkBetween(from, to).id, note: note(capture, from, to),
                  title: msg.label, text: `${msg.label} : ${from} → ${to}, ${capture} observé.` });
      }
    };
    const frame = (phase) => (cap, aller) => {
      const C = R.captures[cap][phase].syn, vlan = /· (vlan \d+|sans étiquette) ·/.exec(C)[1], ttl = /ttl (\d+)/.exec(C)[1];
      return `${cap} observé · ${vlan === "sans étiquette" ? "sans étiquette VLAN" : "802.1Q " + vlan}` + (cap === "P1" || cap === "P2" ? "" : ` · ttl ${ttl}`);
    };
    const recNote = frame("enregistrement"), conNote = frame("consultation");
    // The return packets carry the mirror of the outbound tag; the TTL shown is that of the outbound packets.
    const back = (phase) => (cap) => {
      const C = R.captures[cap][phase].reponse, vlan = /· (vlan \d+|sans étiquette) ·/.exec(C)[1];
      return `${cap} observé · ${vlan === "sans étiquette" ? "sans étiquette VLAN" : "802.1Q " + vlan}`;
    };
    const image = { type: "image", label: `${img} (PNG, ${R.copies[0].bytes} octets)` };
    const ack = { type: "accusé", label: "Accusé 201 Created" };
    const req = { type: "demande", label: "Demande GET …/latest" };
    const served = { type: "image", label: `${img} servie (HTTP 200)` };
    ev.push({ kind: "produce", at: CAM, msg: image, phase: "enregistrement", title: `${img} produite` });
    hops(REC_PATH, false, "aller", image, "enregistrement", recNote);
    ev.push({ kind: "store", at: NVR, msg: image, phase: "enregistrement", title: `${img} enregistrée par le NVR` });
    hops(REC_PATH, true, "retour", ack, "enregistrement", back("enregistrement"));
    ev.push({ kind: "ack", at: CAM, msg: ack, phase: "enregistrement", title: "Accusé conforme reçu par la caméra" });
    ev.push({ kind: "ask", at: PC, msg: req, phase: "consultation", title: "PC-SEC demande la dernière image" });
    hops(CON_PATH, false, "aller", req, "consultation", conNote);
    ev.push({ kind: "serve", at: NVR, msg: served, phase: "consultation", title: `Le NVR sert l'${img.toLowerCase()}` });
    hops(CON_PATH, true, "retour", served, "consultation", back("consultation"));
    ev.push({ kind: "verify", at: PC, msg: { type: "image", label: `${img} affichée sur PC-SEC` }, phase: "consultation", title: "PC-SEC vérifie l'image reçue" });
    return ev;
  }

  function stateAt(sim, k, t) {
    const ev = sim.events, e = ev[k], at = (kind) => ev.findIndex((x) => x.kind === kind);
    const R = sim.R, img = IMG(R), sha = short(R.consultation.sha256);
    const cam = k >= at("ack") ? ["done", "Accusé 201 conforme", sha] : ["waiting", `${img} envoyée`, sha];
    const nvr = k >= at("serve") ? ["done", `${img} servie à PC-SEC`, sha] : k >= at("store") ? ["done", `${img} enregistrée`, sha]
              : ["idle", "En attente d'images", "—"];
    const pc = k >= at("verify") ? ["done", `${img} reçue · âge ${ms(R.consultation.age_s)}`, "empreinte conforme ✓"]
             : k >= at("ask") ? ["waiting", "Demande la dernière image", "—"] : ["idle", "Pas encore de consultation", "—"];
    const marker = e.kind === "hop"
      ? { dir: e.dir, from: e.from, to: e.to, t, label: e.msg.label, note: e.note }
      : { dir: e.kind === "ack" || e.kind === "verify" ? "retour" : "aller", from: e.at, to: e.at, t: 1, label: e.msg.label, still: true };
    const travelled = ev.slice(0, k + (e.kind === "hop" && t < 1 ? 0 : 1)).filter((x) => x.kind === "hop")
      .map((x) => ({ dir: x.dir, from: x.from, to: x.to, link: x.link, past: x.phase !== e.phase }));
    return { k, t, event: e, phase: e.phase, marker, travelled, done: k === ev.length - 1,
             received: k === ev.length - 1 && t >= 1 ? sim.result : null,
             cam, nvr, pc, drawWith: draw };
  }

  // ------------------------------------------------------------------ drawing (same rules as payment.js)
  const H = PAY.helpers;
  function draw(v, G, s) {
    if (!v) return "";
    let out = "";
    for (const h of v.travelled) out += `<polyline class="optrail ${h.dir}${h.past ? " past" : ""}" points="${H.pts(G.hop(h.from, h.to, h.dir))}"/>`;
    const m = v.marker;
    let x, y, a = 0;
    if (!m.still) {
      const p = G.hop(m.from, m.to, m.dir);
      out += `<polyline class="ophop ${m.dir}" points="${H.pts(p)}"/>` + H.chevrons(p, s, m.dir);
      [x, y, a] = H.along(p, H.ease(m.t));
    } else [x, y] = G.anchor(m.from);
    const box = (id, who, st) => {
      const [ax, ay] = G.anchor(id);
      return H.pill(ax, ay, [{ t: who, c: "k" }, { t: st[1], big: true }, { t: st[2], mono: true }], "cdev " + st[0], G.callout[id] || [0, -30, "middle"]);
    };
    if (G.legend) {                                   // narrow pane: one box, one line per device
      const row = (id, st) => ({ t: `${id} · ${st[1]}`, c: "st-" + st[0] });
      out += H.pill(G.legend[0], G.legend[1], [row(CAM, v.cam), row(NVR, v.nvr), row(PC, v.pc)], "cdev legend", [0, -1, "start"]);
    } else if (G.statuses !== false) out += box(CAM, "Caméra CAM-ENTREE", v.cam) + box(NVR, "Enregistreur NVR", v.nvr) + box(PC, "Poste PC-SEC", v.pc);
    out += `<g class="opmark ${m.dir}" ${H.scr(x, y)}><circle r="11"/>` +
           (m.still ? "" : `<path d="M-4,-6 L6,0 L-4,6 Z" transform="rotate(${a.toFixed(1)})"/>`) + `</g>`;
    const lab = m.label + (m.still ? "" : m.dir === "aller" ? " →" : " ←");
    if (G.message !== false) out += H.pill(x, y, m.note ? [{ t: lab, mono: true }, { t: m.note, c: "obs" }] : [{ t: lab, mono: true }], "msg " + m.dir,
                  m.still && m.from !== PC ? [0, -20, "middle"] : m.still ? [0, 24, "middle"] : [0, -20, "middle"]);   // clear of the device callouts
    return out;
  }

  // ------------------------------------------------------------------ recorded trial: reading steps and proofs
  function buildRecorded(R) {
    const events = buildEvents(R);
    const img = IMG(R), C = R.captures, cons = R.consultation;
    const sim = { R, ref: `${R.camera} · ${img}`, events };
    // Verification of the received image, recomputed from the embedded bytes of the three copies.
    const copies = R.copies.map((c) => { const b = fromBase64(c.base64); return Object.assign({}, c, { computed: sha256(b), length: b.length }); });
    const expected = R.camera_log.produced.sha256;
    const refs = [
      { who: "Journal de la caméra (image produite)", file: R.camera_log.file, sha: expected },
      { who: "Index de stockage du NVR", file: R.nvr_index.file, sha: R.nvr_index.sha256 },
      { who: "Journal de PC-SEC (image consultée)", file: R.pcsec_log.file, sha: R.pcsec_log.consulted.sha256 },
    ];
    const age = (Date.parse(cons.consulte_a) - Date.parse(cons.produit_a)) / 1000;
    const pcCopy = copies.find((c) => c.who === PC);
    sim.result = {
      png: "data:image/png;base64," + pcCopy.base64, width: R.png.width, height: R.png.height, text: R.png.text,
      sequence: R.sequence, camera: R.camera, ageS: age, loggedAgeS: cons.age_s, thresholdS: R.threshold_s, fresh: age <= R.threshold_s,
      produced: cons.produit_a, consulted: cons.consulte_a, sha: expected,
      copies: copies.map((c) => ({ who: c.who, file: c.file, sha: c.computed, ok: c.computed === expected && c.computed === c.sha256 })),
      refs: refs.map((r) => Object.assign(r, { ok: r.sha === expected })),
    };
    sim.result.ok = sim.result.copies.every((c) => c.ok) && sim.result.refs.every((r) => r.ok) && sim.result.fresh;

    const json = (o) => JSON.stringify(o, null, 2).split("\n");
    const capt = (p, phase, keys, why) => ({ title: `Capture ${p} · ${C[p].where}`, file: C[p].file, kind: "capture",
      lines: keys.map((k) => C[p][phase][k]), total: C[p].packets, unit: "paquet", why });
    const at = (kind) => events.findIndex((e) => e.kind === kind);
    const macs = R.macs, svi80 = macs["DSW-1 · interface VLAN 80"];
    const steps = [
      { title: `La caméra envoie l'${img.toLowerCase()}`, from: 0, to: at("store") - 1,
        text: `CAM-ENTREE produit l'${img.toLowerCase()} et l'envoie au NVR (POST /images/CAM-ENTREE). Elle reste dans le VLAN 80 : ` +
              `sans étiquette sur les câbles d'accès (P1, P5), étiquetée « vlan 80 » sur les deux trunks (P3, P4). ` +
              `Même source MAC (la caméra) et TTL 64 jusqu'au NVR : commutée par DSW-1, pas routée.`,
        proofs: [
          { title: `Journal de la caméra · ${img.toLowerCase()} produite`, file: R.camera_log.file, kind: "log", lines: json(R.camera_log.produced) },
          capt("P1", "enregistrement", ["syn", "requete", "image"], "Sur le câble de la caméra : ouverture, requête, puis les 471 octets du PNG. Pas d'étiquette VLAN."),
          capt("P3", "enregistrement", ["syn", "image"], "Uplink SW-SEC → DSW-1 : mêmes trames, étiquetées vlan 80."),
          capt("P4", "enregistrement", ["syn", "image"], `Uplink DSW-1 → SW-SRV : toujours vlan 80, source MAC ${macs["CAM-ENTREE"]} (la caméra), TTL 64. Aucun routage.`),
          capt("P5", "enregistrement", ["syn", "image"], "Arrivée sur le câble du NVR, sans étiquette. Même numéro de séquence qu'en P1 : même connexion."),
        ] },
      { title: "Le NVR l'enregistre et accuse réception", from: at("store"), to: at("ack"),
        text: `Le NVR enregistre l'image (${R.nvr_log.recorded.fichier}), ${Math.round(R.recording_delay_s * 1000)} ms après sa production, ` +
              `et répond 201 Created avec son empreinte. La caméra compare l'accusé à ce qu'elle a envoyé : conforme.`,
        proofs: [
          { title: "Journal du NVR · image enregistrée", file: R.nvr_log.file, kind: "log", lines: json(R.nvr_log.recorded) },
          capt("P5", "enregistrement", ["reponse"], "La réponse 201 part du NVR."),
          capt("P1", "enregistrement", ["reponse"], "Elle arrive sur le câble de la caméra."),
          { title: "Journal de la caméra · accusé reçu et comparé", file: R.camera_log.file, kind: "log", lines: json(R.camera_log.sent) },
        ] },
      { title: "PC-SEC demande l'image via DSW-1", from: at("ask"), to: at("serve") - 1,
        text: `PC-SEC (VLAN 81) demande la dernière image de CAM-ENTREE au NVR (VLAN 80). Sur le trunk SW-SEC → DSW-1 (P3), la demande porte « vlan 81 ». ` +
              `Après DSW-1 (P4), elle porte « vlan 80 », avec la source MAC de l'interface VLAN 80 de DSW-1 et un TTL de 63 : DSW-1 l'a routée de 81 vers 80.`,
        proofs: [
          { title: "Journal de PC-SEC · demande", file: R.pcsec_log.file, kind: "log", lines: json(R.pcsec_log.request) },
          capt("P2", "consultation", ["syn", "requete"], "Sur le câble de PC-SEC, sans étiquette, vers la passerelle (MAC de l'interface VLAN 81 de DSW-1)."),
          capt("P3", "consultation", ["syn", "requete"], "Trunk SW-SEC → DSW-1 : vlan 81, TTL 64."),
          capt("P4", "consultation", ["syn", "requete"], `Trunk DSW-1 → SW-SRV : vlan 80, source ${svi80} (DSW-1, interface VLAN 80), TTL 63. C'est la trace du routage.`),
          capt("P5", "consultation", ["syn", "requete"], "Arrivée au NVR, même numéro de séquence qu'en P2."),
        ] },
      { title: `Le NVR renvoie l'${img.toLowerCase()}`, from: at("serve"), to: at("verify") - 1,
        text: `Le NVR journalise la consultation et sert sa dernière image, l'${img.toLowerCase()}, en HTTP 200. ` +
              `Elle revient par le même chemin : vlan 80 jusqu'à DSW-1, routée vers le vlan 81, puis sans étiquette jusqu'à PC-SEC.`,
        proofs: [
          { title: "Journal du NVR · consultation", file: R.nvr_log.file, kind: "log", lines: json(R.nvr_log.served) },
          capt("P5", "consultation", ["reponse", "image"], "Le NVR répond 200 OK puis envoie les 471 octets du PNG."),
          capt("P4", "consultation", ["image"], "Vers DSW-1 : vlan 80."),
          capt("P3", "consultation", ["image"], "Après DSW-1 : vlan 81, TTL 63."),
          capt("P2", "consultation", ["reponse", "image"], "Sur le câble de PC-SEC, depuis la passerelle, TTL 63."),
        ] },
      { title: "PC-SEC vérifie l'image reçue", from: at("verify"), to: at("verify"),
        text: `PC-SEC affiche le PNG reçu. Son identité est lue dans l'image (caméra, numéro, heure de production). ` +
              `Âge mesuré à la consultation : ${ms(age)}, sous le seuil de ${ms(R.threshold_s)} fixé pour cet essai. ` +
              `Son empreinte SHA-256, recalculée ici, est celle des copies de la caméra et du NVR.`,
        proofs: [
          { title: "Image reçue par PC-SEC", file: pcCopy.file, kind: "png" },
          { title: "Empreintes SHA-256 recalculées par la visionneuse", file: R.report, kind: "hashes" },
          { title: "Journal de PC-SEC · image consultée et vérifiée", file: R.pcsec_log.file, kind: "log", lines: json(R.pcsec_log.consulted) },
        ] },
    ];
    const meta = {
      title: "Essai caméra enregistré · CAM-ENTREE", mention: "Mode ouvert : rejeu de l'essai réel enregistré",
      refLabel: "Caméra", ref: `${R.camera} · ${img.toLowerCase()} sur ${R.images}`, banner: `Essai caméra enregistré · essai réel · commit ${R.commit}`,
      note: "Choix d'affichage, pas la durée réelle de l'essai. Passages observés aux 5 points de capture ; l'acheminement dans chaque équipement est déduit.",
      marks: ["vlan 80", "vlan 81", "ttl 63", R.consultation.sha256, svi80, macs["CAM-ENTREE"], "seq " + /seq (\d+)/.exec(C.P1.enregistrement.syn)[1],
              "seq " + /seq (\d+)/.exec(C.P2.consultation.syn)[1], "Image récente affichée", "201 Created", "200 OK"],
    };
    return { sim, steps, rec: R, meta, nodes: NODES, paths: [REC_PATH, CON_PATH] };
  }
  function recordedStepOf(rec, k) { return rec.steps.findIndex((s) => k >= s.from && k <= s.to); }

  return { CAMERA: CAM, NVR, PC, REC_PATH, CON_PATH, NODES, captureOf, sha256, fromBase64, buildEvents, stateAt, draw, buildRecorded, recordedStepOf };
});
