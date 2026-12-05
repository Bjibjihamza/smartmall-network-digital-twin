"use strict";
// SmartMall Enterprise viewer: the illustrative test payment from POS-A (viewer/enterprise/payment.js).
const test = require("node:test");
const assert = require("node:assert");
const path = require("node:path");
const I = require(path.join(__dirname, "../../viewer/enterprise/inventory.js"));
const PAY = require(path.join(__dirname, "../../viewer/enterprise/payment.js"));

const sim = PAY.build(PAY.newRef(42));

test("the payment follows the planned path out and back, in order", () => {
  assert.deepEqual(PAY.PATH, ["POS-A", "SW-COM-N", "DSW-1", "R-EDGE", "R-ISP", "SRV-EXTERNAL"]);
  const kinds = sim.events.map((e) => e.kind === "hop" ? e.dir : e.kind);
  assert.deepEqual(kinds, ["start", "aller", "aller", "aller", "aller", "aller", "accept",
                           "retour", "retour", "retour", "retour", "retour", "confirm"]);
  const out = sim.events.filter((e) => e.dir === "aller").map((e) => e.from + ">" + e.to);
  const back = sim.events.filter((e) => e.dir === "retour").map((e) => e.from + ">" + e.to);
  assert.deepEqual(out, ["POS-A>SW-COM-N", "SW-COM-N>DSW-1", "DSW-1>R-EDGE", "R-EDGE>R-ISP", "R-ISP>SRV-EXTERNAL"]);
  assert.deepEqual(back, ["SRV-EXTERNAL>R-ISP", "R-ISP>R-EDGE", "R-EDGE>DSW-1", "DSW-1>SW-COM-N", "SW-COM-N>POS-A"]);
  // Every hop is an existing cable of the shared inventory; the backup uplink to DSW-2 is not used.
  for (const e of sim.events.filter((x) => x.kind === "hop")) assert.equal(I.get(e.link).type, "link");
  assert.ok(!sim.events.some((e) => e.link === "UP2-SW-COM-N"));
});

test("request and response carry the same reference", () => {
  assert.match(sim.ref, /^TX-POSA-\d{4}-[A-Z]\d$/);
  for (const e of sim.events) assert.equal(e.msg.ref, sim.ref, e.kind);
  assert.equal(sim.request.type, "demande");
  assert.equal(sim.response.type, "réponse");
  assert.notEqual(sim.request, sim.response);
  assert.equal(PAY.build(PAY.newRef(42)).ref, sim.ref, "reproducible with a seed");
});

test("the till confirms only when the response is back, the service accepts first", () => {
  const n = sim.events.length, acc = sim.events.findIndex((e) => e.kind === "accept");
  for (let k = 0; k < n; k++) {
    for (const t of [0, 0.5, 1]) {
      const s = PAY.stateAt(sim, k, t);
      assert.equal(s.posText, k === n - 1 ? "Paiement confirmé" : "En attente de confirmation", `k=${k} t=${t}`);
      assert.equal(s.srvText, k >= acc ? "Transaction acceptée par le service" : "En attente de demande");
      assert.equal(s.posRef, sim.ref);
    }
  }
  // Last return hop fully arrived on POS-A, but not yet processed: still waiting.
  assert.equal(PAY.stateAt(sim, n - 2, 1).pos, "waiting");
  assert.equal(PAY.stateAt(sim, n - 1, 1).srvRef, sim.ref);
});

test("the moving marker and the travelled cables follow the events", () => {
  const mid = PAY.stateAt(sim, 2, 0.5);
  assert.deepEqual([mid.marker.from, mid.marker.to, mid.marker.dir, mid.marker.type], ["SW-COM-N", "DSW-1", "aller", "demande"]);
  assert.equal(mid.travelled.length, 1, "only the finished hop is drawn as travelled");
  const back = PAY.stateAt(sim, 8, 0.25);
  assert.deepEqual([back.marker.dir, back.marker.type, back.marker.ref], ["retour", "réponse", sim.ref]);
  assert.equal(PAY.stateAt(sim, 12, 1).travelled.length, 10);
});

// ---------------------------------------------------------------- recorded payment (trial 1, commit 2471f77)
const R = require(path.join(__dirname, "../../viewer/enterprise/recorded_payment.js"));
const rec = PAY.buildRecorded(R);

test("the recorded replay uses the reference of trial 1 and the same 13 events as the planned path", () => {
  assert.equal(R.commit, "2471f77");
  assert.equal(rec.sim.ref, "TX-POSA-20261205T171406-F73AF2");
  assert.equal(rec.sim.events.length, 13);
  const last = PAY.stateAt(rec.sim, 12, 1);
  assert.equal(last.posText, "Paiement confirmé");
  assert.equal(last.posRef, R.reference);
  assert.equal(last.srvRef, R.reference);
});

test("four reading steps cover every event once, in order", () => {
  assert.deepEqual(rec.steps.map((s) => s.title), ["La caisse envoie la requête", "Le trunk montre le VLAN 31",
    "R-EDGE change l'adresse", "Le service accepte, la caisse confirme"]);
  assert.deepEqual(rec.steps.map((s) => [s.from, s.to]), [[0, 1], [2, 2], [3, 4], [5, 12]]);
  for (let k = 0; k < 13; k++) assert.equal(rec.steps[PAY.recordedStepOf(rec, k)].from <= k, true);
  assert.equal(rec.sim.events[2].from + ">" + rec.sim.events[2].to, "SW-COM-N>DSW-1");
  assert.deepEqual([rec.sim.events[3].to, rec.sim.events[4].from], ["R-EDGE", "R-EDGE"]);
});

test("each step opens its own evidence, taken from the trial files", () => {
  const all = (i) => rec.steps[i].proofs.flatMap((p) => p.lines).join("\n");
  rec.steps.forEach((s) => s.proofs.forEach((p) => {
    assert.match(p.file, /^data\/validation\/enterprise_payment_trial\/20261205T171406Z\/trial1\//);
    assert.ok(p.lines.length > 0 && p.lines.every((l) => typeof l === "string"));
  }));
  assert.match(all(0), /demande_envoyee/);
  assert.match(all(0), /TX-POSA-20261205T171406-F73AF2/);
  assert.match(all(1), /vlan 31/);
  assert.match(all(2), /10\.20\.31\.10\.41190 > 203\.0\.113\.10\.80/);
  assert.match(all(2), /198\.51\.100\.2\.41190 > 203\.0\.113\.10\.80/);
  assert.match(all(2), /^1 +60 SNAT/m);
  assert.match(all(3), /"source": "198\.51\.100\.2:41190"/);
  assert.match(all(3), /Paiement confirmé/);
  assert.equal(rec.privateSource, "10.20.31.10");
  assert.equal(rec.natSource, "198.51.100.2");
});

test("the map notes name the capture point that observed each passage", () => {
  const notes = rec.sim.events.filter((e) => e.kind === "hop").map((e) => e.note);
  assert.deepEqual(notes.slice(0, 5), ["P1 observé · sans étiquette VLAN", "P2 observé · 802.1Q · vlan 31",
    "P3 observé · source 10.20.31.10", "P4 observé · source 198.51.100.2", "P5 observé · source 198.51.100.2"]);
  assert.equal(PAY.stateAt(rec.sim, 2, 0.5).marker.note, "P2 observé · 802.1Q · vlan 31");
  assert.equal(PAY.stateAt(sim, 2, 0.5).marker.note, null);          // the simulation claims no observation
});
