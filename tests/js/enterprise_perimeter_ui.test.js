// DT-03 interface: emulated perimeter, separation from the diagnostic, scenario names, interactions kept by the shell.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const I = require("../../viewer/enterprise/inventory.js");
const PER = require("../../viewer/enterprise/perimeter.js");
const DG = require("../../viewer/enterprise/diagnostic.js");

const SRC = (f) => fs.readFileSync(path.join(__dirname, "../../viewer/enterprise", f), "utf8");
const APP = SRC("app.js");
const fn = (name, next) => APP.slice(APP.indexOf(`function ${name}`), APP.indexOf(next, APP.indexOf(`function ${name}`) + 10));

test("the emulated perimeter names only inventory elements, and the known design-only ones are outside", () => {
  for (const id of PER.noeuds.concat(PER.locaux, PER.liens)) assert.ok(I.get(id), `${id} is in the inventory`);
  for (const id of ["SW-SEC", "POS-A", "DSW-1", "R-EDGE", "UP1-SW-SEC", "ACC-POS-A", "EDGE-1", "BADGE-PARKING"]) assert.ok(PER.emulated(id), id);
  for (const id of ["DSW-2", "POS-B", "SW-COM-S", "AP-GUEST-B", "PC-IT", "UP2-SW-SEC", "EDGE-2", "TRUNK", "SMOKE-1", "SIREN-1"]) assert.ok(!PER.emulated(id), id);
  assert.equal(PER.noeuds.length, 19);
  assert.deepEqual(PER.hors_inventaire, []);                       // DT-04: the two Wi-Fi test clients joined the inventory
  assert.deepEqual(PER.clients, ["GUEST-1", "STAFF-1"]);
});

test("the perimeter is presentation only: the diagnostic model never reads it", () => {
  assert.doesNotMatch(SRC("diagnostic.js"), /SMPerimeter|perimeter/i);
  const diag = { contrat: DG.CONTRACT, statut: "diagnostic", detection: { alerte: true, score: 1, seuil: 0.001641 },
    causes: [{ rang: 1, cause: "F-OFF-DSW-2", cible: "DSW-2", famille: "EXTINCTION", objet: null, score_modele: 0.5 },
             { rang: 2, cause: "F-OFF-SW-SEC", cible: "SW-SEC", famille: "EXTINCTION", objet: null, score_modele: 0.4 },
             { rang: 3, cause: "F-CUT-UP1-SW-SEC", cible: "UP1-SW-SEC", famille: "COUPURE", objet: null, score_modele: 0.3 }],
    groupe_accepte: null, mesures_indisponibles: { sources: [], equipements: [], interfaces: [], nat: [], acl: [] }, problemes: [] };
  const m = DG.marks(diag).marks;
  // a design-only target named by the model is marked exactly like an emulated one: the ranking is the model's
  assert.deepEqual([...m.keys()], ["DSW-2", "SW-SEC", "UP1-SW-SEC"]);
  assert.equal(m.get("DSW-2").rank, 1);
  assert.doesNotMatch(fn("diagHighlight", "async function openDiag"), /PER|emulated/);
});

test("the replay scenarios get functional names, one per scenario of the replay file", () => {
  const R = JSON.parse(fs.readFileSync(path.join(__dirname, "../../data/replay/enterprise_7_1/rejeux.json"), "utf8"));
  assert.deepEqual(Object.keys(DG.SCENARIO_NAMES).sort(), R.scenarios.map((s) => s.id).sort());
  assert.equal(DG.scenarioName({ id: "cible_reservee" }), "Panne du service Web sur une cible inédite");
  assert.equal(DG.scenarioName({ id: "inconnu", titre: "T" }), "T");
  assert.doesNotMatch(Object.values(DG.SCENARIO_NAMES).join(" "), /inconnue du modèle/);
});

test("selecting an equipment during a diagnostic keeps the diagnostic, its stream and its marks", () => {
  const sel = fn("select", "function frame2d");
  assert.doesNotMatch(sel, /leaveDiag|closeDiag|stopLive/);
  assert.match(sel, /if \(id && !dg\.on/);                       // no reframing of the building during a diagnostic
  const hl = fn("diagHighlight", "async function openDiag");
  assert.match(hl, /DG\.marks\(dg\.out\)/);
  assert.match(hl, /sel: st\.sel/);
});

test("folding the diagnostic panel does not stop the live stream; only an explicit quit does", () => {
  const click = fn("onClick", "function focusCause");
  assert.match(click, /a === "min"\) \{ st\.ctxMin = true; render\(\); \}/);
  assert.match(click, /a === "quit-live" \|\| a === "quit-replay"\) closeDiag\(\)/);
  const dock = fn("dockAction", "const norm");
  assert.doesNotMatch(dock.slice(0, dock.indexOf("else openLive")), /stopLive|closeDiag/);
});

test("an address without diag or direct leaves the diagnostic", () => {
  const h = APP.slice(APP.indexOf('addEventListener("hashchange"'));
  assert.match(h, /else if \(dg\.on\) closeDiag\(\)/);
});

test("scores stay model scores: never turned into percentages, and the ground truth stays in the technical space", () => {
  const det = fn("diagDetails", "function diagHistory");
  assert.doesNotMatch(det, /%|\* ?100/);
  assert.doesNotMatch(fn("diagHyp", "// Level 2"), /h\.score|score_modele/);  // level 1 list: no score
  for (const f of ["diagCard", "diagHyp", "diagDetails", "renderReplayPanel", "renderLivePanel"]) {
    const body = APP.slice(APP.indexOf(`function ${f}`), APP.indexOf("\n  }\n", APP.indexOf(`function ${f}`)));
    assert.doesNotMatch(body, /dg\.truth|API\.truth/, f);
  }
  assert.match(fn("openTech", "function closeTech"), /DG\.API\.truth/);
});

test("the search finds equipment by identifier or by name and says when nothing matches", () => {
  assert.match(APP, /Aucun équipement ni lien ne correspond/);
  const norm = (s) => String(s).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const sw = I.get("SW-SEC");
  assert.ok(norm(sw.id + " " + sw.label).includes(norm("sécurité")));
});
