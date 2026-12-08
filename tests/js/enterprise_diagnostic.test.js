"use strict";
// SmartMall Enterprise viewer: diagnostic replay model (viewer/enterprise/diagnostic.js), phase 7.1.
// Inputs are the three diagnostic outputs of phase 6.4 (data/examples/diagnostic_6_4/) and an insufficient one.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const I = require(path.join(__dirname, "../../viewer/enterprise/inventory.js"));
const DG = require(path.join(__dirname, "../../viewer/enterprise/diagnostic.js"));

const EX = path.join(__dirname, "../../data/examples/diagnostic_6_4");
const load = (n) => JSON.parse(fs.readFileSync(path.join(EX, n + ".sortie.json"), "utf8"));
const healthy = load("1_reseau_sain"), cause = load("2_panne_cause_proposee"), pair = load("3_panne_paire_ambigue");
const short = { contrat: DG.CONTRACT, statut: "entree_insuffisante", detection: null, causes: [], groupe_accepte: null,
                mesures_indisponibles: { sources: ["CNT-IF"], equipements: [], interfaces: ["ssec-p1"], nat: [], acl: [] },
                problemes: [{ champ: "disponible.CNT-IF", message: "compteurs d'interfaces indisponibles" }] };

test("one panel state per situation: healthy, alert, pair, insufficient, invalid", () => {
  assert.equal(DG.kind(healthy), "sain");
  assert.equal(DG.kind(cause), "alerte");
  assert.equal(DG.kind(pair), "paire");
  assert.equal(DG.kind(short), "insuffisante");
  assert.equal(DG.kind({ statut: "entree_invalide", detection: null, causes: [] }), "invalide");
  assert.equal(DG.kind(null), "absent");
});

test("the three ranked hypotheses keep the order and the model scores of the output", () => {
  const H = DG.hypotheses(cause);
  assert.deepEqual(H.map((h) => h.rank), [1, 2, 3]);
  assert.deepEqual(H.map((h) => h.cause), cause.causes.map((c) => c.cause));
  assert.deepEqual(H.map((h) => h.score), cause.causes.map((c) => c.score_modele));
  assert.equal(H[0].text, "Switch SW-SEC éteint");
  assert.equal(H[1].text, "Câble UP1-SW-SEC coupé");
  assert.ok(H[1].isLink && !H[0].isLink);
  assert.deepEqual(DG.hypotheses(healthy), []);
  assert.deepEqual(DG.hypotheses(short), []);
});

test("the accepted pair reads « caisse éteinte ou câble coupé »", () => {
  assert.equal(DG.groupText(pair), "Caisse POS-A éteinte ou câble ACC-POS-A coupé");
  assert.equal(DG.groupText(cause), "");
  const H = DG.hypotheses(pair);
  assert.deepEqual(H.map((h) => h.inGroup), [true, true, false]);
});

test("marks: same ids for both views, rank 1 first, the pair both in rank 1", () => {
  const a = DG.marks(cause);
  assert.deepEqual([...a.marks.keys()].sort(), ["SW-SEC", "UP1-SW-SEC"]);
  assert.equal(a.marks.get("SW-SEC").rank, 1);
  assert.deepEqual(a.marks.get("SW-SEC").ranks, [1, 3]);          // "éteint" and "trou noir" name the same switch
  assert.equal(a.marks.get("UP1-SW-SEC").rank, 2);
  assert.ok(a.links.has("UP1-SW-SEC") && a.related.has("DSW-1"));
  const b = DG.marks(pair);
  assert.deepEqual([b.marks.get("POS-A").rank, b.marks.get("ACC-POS-A").rank, b.marks.get("UP1-SW-COM-N").rank], [1, 1, 3]);
  assert.ok(b.marks.get("POS-A").group && b.marks.get("ACC-POS-A").group && !b.marks.get("UP1-SW-COM-N").group);
  for (const id of [...a.marks.keys(), ...b.marks.keys()]) assert.ok(I.get(id), id);
});

test("no mark and no framing on a healthy or an insufficient window", () => {
  for (const d of [healthy, short]) {
    assert.equal(DG.marks(d).marks.size, 0);
    assert.deepEqual(DG.frame(d), []);
    assert.equal(DG.worldRect(DG.frame(d)), null);
  }
  const r = DG.worldRect(DG.frame(pair));
  assert.ok(r && r[2] - r[0] >= 14 && r[3] - r[1] >= 10);
});

test("the ground truth is never an input of the highlight", () => {
  // marks, frame and hypotheses take the diagnostic output only; a truth field added to it changes nothing.
  for (const f of [DG.marks, DG.frame, DG.hypotheses, DG.kind]) assert.equal(f.length, 1);
  const withTruth = Object.assign({}, pair, { scenario: "F-CUT-ACC-POS-A", etiquette: "panne" });
  assert.deepEqual([...DG.marks(withTruth).marks.entries()], [...DG.marks(pair).marks.entries()]);
  for (const f of [DG.marks, DG.frame, DG.hypotheses, DG.kind, DG.unmeasured, DG.worldRect]) assert.doesNotMatch(f.toString(), /verite|truth|scenario|etiquette/);
});

test("unavailable measures: listed equipment and owners of the interfaces without counters", () => {
  const u = DG.unmeasured(cause, { "ssec-p1": "SW-SEC", "ssec-up1": "SW-SEC" });
  assert.deepEqual([...u], ["SW-SEC"]);
  assert.deepEqual([...DG.unmeasured(healthy, {})], []);
  for (const s of Object.keys(DG.SOURCES)) assert.match(s, /^(U|S|CNT)-/);
  assert.equal(Object.keys(DG.SOURCES).length, 15);
});

test("detector score is compared with the frozen threshold", () => {
  assert.equal(DG.detectionText(healthy), "score 0,000172 < seuil 0,001641");
  assert.match(DG.detectionText(cause), /^score 1,0000 ≥ seuil 0,001641$/);
  assert.equal(DG.detectionText(short), "");
});
