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
