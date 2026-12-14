// DT-04: live session phases, timeline and delays, control-room client, replay navigation and blind mode, Wi-Fi clients.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const SS = require("../../viewer/enterprise/session.js");
const I = require("../../viewer/enterprise/inventory.js");
const PER = require("../../viewer/enterprise/perimeter.js");

const SRC = (f) => fs.readFileSync(path.join(__dirname, "../../viewer/enterprise", f), "utf8");
const APP = SRC("app.js"), REGIE = SRC("regie.js");
const fn = (src, name, next) => src.slice(src.indexOf(`function ${name}`), src.indexOf(next, src.indexOf(`function ${name}`) + 10));

test("the phase shown is the server's, except when the browser has not heard from it or no longer does", () => {
  const s = { phase: "preparation" };
  assert.equal(SS.phaseOf(s, null, null, 1000, 5000, 0), "client");
  assert.equal(SS.phaseOf(s, null, null, 6000, 5000, 0), "serveur");
  assert.equal(SS.phaseOf(s, null, 1000, 2000, 5000, 0), "preparation");
  assert.equal(SS.phaseOf(s, null, 1000, 7000, 5000, 0), "serveur");
  assert.equal(SS.phaseOf(null, { etat: "perime" }, 1000, 2000, 5000, 0), "perime");     // a 7.2 server
  for (const p of ["sans_vm", "connexion", "vm_indisponible", "preparation", "demarrage", "attente", "a_jour", "perime",
                   "interrompu", "arret_en_cours", "arretee", "echec"]) assert.ok(SS.PHASE[p], p);
});

test("only an up-to-date phase shows the diagnosis as current", () => {
  for (const [p, f] of Object.entries(SS.PHASE)) assert.equal(!!f.current, p === "a_jour", p);
  assert.equal(SS.freshOf("a_jour"), "a_jour");
  assert.equal(SS.freshOf("perime"), "perime");
  for (const p of ["arretee", "echec", "serveur", "vm_indisponible", "interrompu"]) assert.equal(SS.freshOf(p), "interrompu", p);
  for (const p of ["connexion", "preparation", "demarrage", "attente", "client"]) assert.equal(SS.freshOf(p), "attente", p);
});

test("elapsed time comes from the server clock, not from a countdown", () => {
  const s = { depuis: 100, maintenant: 130 };
  assert.equal(SS.sinceS(s, 5000, 7000), 32);
  assert.equal(SS.elapsed(32), "32 s");
  assert.equal(SS.elapsed(125), "2 min 05 s");
  assert.equal(SS.elapsed(3720), "1 h 02 min");
  assert.equal(SS.sinceS(null, 0, 0), null);
  assert.doesNotMatch(fn(APP, "renderLivePanel", "function liveTimeline"), /restant|reste \d|progress|%/);
});

test("a delay is shown with its uncertainty, never more precise than the clocks, or as unavailable", () => {
  const d = { mesure: "alerte", action: "panne", disponible: true, delai_s: 24.62, incertitude_s: 0.054, n: 7, fermeture_s: 20.1, inference_ms: 3.4 };
  assert.equal(SS.delayText(d), "24,6 s ± 0,1 s");
  assert.equal(SS.delayText({ ...d, incertitude_s: 0.31 }), "24,6 s ± 0,4 s");
  assert.match(SS.delayPoints(d), /journal du collecteur/);
  assert.match(SS.delayPoints(d), /inférence 3,4 ms, comprise dans le délai/);
  const na = { mesure: "sans_alerte", action: "retablir", disponible: false, raison: "aucune fenêtre sans alerte reçue après le rétablissement", incertitude_s: 0.1 };
  assert.equal(SS.delayText(na), "indisponible");
  assert.match(SS.delayPoints(na), /Aucune fenêtre sans alerte/);
});

test("the timeline keeps the two categories apart and every event the server gave", () => {
  const ev = [{ cat: "observe", type: "premiere", t: 1 }, { cat: "operateur", type: "panne", t: 2 }, { cat: "observe", type: "alerte", t: 3 },
              { cat: "operateur", type: "retablir", t: 4 }, { cat: "observe", type: "hypothese", t: 5, cause: { cause: "F-ACL-DSW-1" } }];
  assert.deepEqual(SS.lastEvents({ evenements: ev }, 14), ev);           // nothing filtered, transient alert included
  const tl = fn(APP, "liveTimeline", "  // Level 3 timings");
  assert.match(tl, /e\.cat === "operateur" \? "op" : "ia"/);
  assert.doesNotMatch(tl, /filter\(/);
});

test("replay navigation stays on the recorded windows", () => {
  assert.equal(SS.clampStep(-1, 3), 0);
  assert.equal(SS.clampStep(5, 3), 2);
  assert.equal(SS.nextStep(1, 3), 2);
  assert.equal(SS.nextStep(2, 3), null);                              // automatic reading stops at the last window
  assert.equal(SS.nextStep(0, 1), null);
  const auto = fn(APP, "autoStep", "async function diagGo");
  assert.match(auto, /diagGo\(nx\)/);
  assert.doesNotMatch(auto, /interpol|\+ 0\.5|\/ 2/);
});

test("blind mode hides the scenario names and ids, and the truth stays a deliberate action", () => {
  const ids = ["parcours", "paire", "insuffisante", "cible_reservee"];
  const labels = ids.map((id) => SS.blindLabel(id, ids));
  assert.deepEqual([...labels].sort(), ["Enregistrement A", "Enregistrement B", "Enregistrement C", "Enregistrement D"]);
  assert.notDeepEqual(SS.blindOrder(ids), ids);                       // not the announced order
  for (const id of ids) {
    const k = SS.blindKey(id, ids);
    assert.match(k, /^e\d$/);
    assert.equal(SS.fromBlindKey(k, ids), id);
  }
  assert.equal(SS.fromBlindKey("parcours", ids), null);
  const panel = fn(APP, "renderReplayPanel", "function problems");
  assert.match(panel, /dg\.blind \? SS\.blindLabel/);
  assert.match(panel, /dg\.revealed \?/);
  assert.match(APP, /a === "reveal"\) \{ dg\.revealed = true; renderCtx\(\); openTech\("verite"\)/);
  // presentation only: the same window is sent to the same route
  assert.doesNotMatch(fn(APP, "diagGo", "function roomy"), /blind/);
});

test("operator words live in the control-room client only, sent to its route only", () => {
  for (const w of ['"panne"', '"retablir"', '"suspendre"', "/commande"]) assert.ok(!APP.includes(w), w);
  assert.match(REGIE, /const ROUTE = "\/api\/regie", ACTION = "\/api\/regie\/action"/);
  assert.equal((REGIE.match(/fetch\(/g) || []).length, 2);
  assert.doesNotMatch(REGIE, /SMDiagnostic|\.marks\(|frame\(|\/api\/diagnostic|\/api\/direct/);
  assert.match(REGIE, /confirme: confirmed === true/);
  assert.match(APP, /\$\("#regie-open"\)\.hidden = !RG\.R\.on/);       // the button appears only when the server offers it
});

test("the Wi-Fi test clients of the VM are in the inventory without place, measure or target", () => {
  assert.deepEqual(I.CLIENTS.map((c) => c.id), ["GUEST-1", "STAFF-1"]);
  for (const c of I.CLIENTS) {
    const e = I.get(c.id);
    assert.equal(e.type, "client");
    assert.equal(e.candidate, false);
    assert.equal(e.pos, undefined);
    assert.equal(e.area, undefined);
    assert.ok(PER.emulated(c.id) && PER.emulated("WIFI-" + c.id));
    assert.deepEqual(I.linksAround(c.id).map((l) => l.b), [c.ap]);
    assert.deepEqual(I.linksOf(c.ap).filter((l) => l.kind === "wifi"), []);   // the wired view of the access point is unchanged
  }
  assert.equal(I.counts().nodes, 36);                                 // not counted with the wired network
  assert.ok(!I.allLinks().some((l) => l.kind === "wifi"));            // not drawn as cables in the 3D view
});
