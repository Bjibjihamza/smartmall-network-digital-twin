"use strict";
// SmartMall Enterprise viewer: live mode helpers (viewer/enterprise/diagnostic.js), phase 7.2.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const DG = require(path.join(__dirname, "../../viewer/enterprise/diagnostic.js"));

test("freshness: the server's state while it speaks, interrupted when it falls silent", () => {
  const now = 100000;
  assert.equal(DG.liveFreshness(null, null, now), "attente");
  assert.equal(DG.liveFreshness({ etat: "a_jour" }, now - 1000, now), "a_jour");
  assert.equal(DG.liveFreshness({ etat: "perime" }, now - 1000, now), "perime");
  assert.equal(DG.liveFreshness({ etat: "interrompu" }, now - 1000, now), "interrompu");
  assert.equal(DG.liveFreshness({ etat: "a_jour" }, now - DG.SILENT_MS - 1, now), "interrompu");
  assert.equal(DG.liveFreshness({ etat: "inconnu" }, now, now), "attente");
});

test("every freshness state has a tag and a sentence", () => {
  for (const k of ["attente", "a_jour", "perime", "interrompu"]) {
    assert.ok(DG.FRESH[k].tag && DG.FRESH[k].text, k);
  }
  assert.match(DG.FRESH.perime.text, /plus garanti/);
  assert.match(DG.FRESH.interrompu.text, /plus garanti/);
});

test("ages in French", () => {
  assert.equal(DG.ago(3.4), "il y a 3 s");
  assert.equal(DG.ago(125), "il y a 2 min 05 s");
  assert.equal(DG.ago(null), "");
});

test("the live panel never turns a stale screen healthy and draws only from the diagnostic", () => {
  const src = fs.readFileSync(path.join(__dirname, "../../viewer/enterprise/app.js"), "utf8");
  const panel = src.slice(src.indexOf("function renderLivePanel"), src.indexOf("function diagLiveTimes"));
  assert.match(panel, /Dernier état connu|diagCard\(kind, stale\)/);
  assert.match(src, /Dernier état connu : pas d'alerte/);
  const win = src.slice(src.indexOf("function liveWindow"), src.indexOf("const hhmmss"));
  assert.match(win, /dg\.out = ev\.diagnostic/);
  assert.doesNotMatch(win, /verite|truth/);
});
