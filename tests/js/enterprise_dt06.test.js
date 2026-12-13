// DT-06: what the viewer says about the model's targets comes from the frozen 6.3 manifest, never from the perimeter
// or the catalogue alone.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const ROOT = path.join(__dirname, "..", "..");
const MT = require(path.join(ROOT, "viewer", "enterprise", "model_targets.js"));
const I = require(path.join(ROOT, "viewer", "enterprise", "inventory.js"));
const PER = require(path.join(ROOT, "viewer", "enterprise", "perimeter.js"));
const MANIFEST = JSON.parse(fs.readFileSync(path.join(ROOT, "data", "results", "enterprise_6_3", "fige", "manifeste.json"), "utf8"));
const APP = fs.readFileSync(path.join(ROOT, "viewer", "enterprise", "app.js"), "utf8");
const DESIGN_ONLY = [...I.NODES, ...I.LINKS].filter((e) => !PER.emulated(e.id)).map((e) => e.id);

test("model targets are exactly the candidate causes of the frozen manifest", () => {
  assert.deepEqual(MT.DATA.causes.map((c) => c.cause), MANIFEST.entrees.causes_candidates);
  const sha = require("node:crypto").createHash("sha256")
    .update(fs.readFileSync(path.join(ROOT, "data", "results", "enterprise_6_3", "fige", "manifeste.json"))).digest("hex");
  assert.equal(MT.DATA.manifeste_sha256, sha);
  assert.equal(MT.DATA.causes.length, 77);
  assert.equal(MT.targets().length, 34);                               // 77 causes, 34 distinct elements
  for (const id of MT.targets()) assert.ok(I.get(id), id);
});

test("no design-only element is a model target; PC-IT is not one", () => {
  assert.ok(DESIGN_ONLY.length > 0);
  for (const id of DESIGN_ONLY) assert.equal(MT.isTarget(id), false, id);
  assert.equal(MT.isTarget("PC-IT"), false);
  assert.deepEqual(MT.causesOf("PC-IT"), []);
  // an emulated element is not necessarily a target either
  assert.equal(PER.emulated("R-ISP"), true); assert.equal(MT.isTarget("R-ISP"), false);
  assert.deepEqual(MT.causesOf("SW-SEC").map((c) => c.cause).sort(),
    ["F-BH-SW-SEC", "F-OFF-SW-SEC"]);
});

test("the card takes its model-target wording from the manifest, not from the catalogue flag", () => {
  const fn = APP.slice(APP.indexOf("function targetText"), APP.indexOf("// What the current diagnostic says"));
  assert.match(fn, /MT \? MT\.causesOf\(e\.id\)/);
  assert.doesNotMatch(APP, /e\.candidate \? "Cible du modèle"/);
  assert.match(APP, /\["Diagnostic", targetText\(e\)\]/);
  assert.match(APP, /<dt>Diagnostic<\/dt><dd>\$\{targetText\(e\)\}<\/dd>/);   // links too
  // "not suspected" is never said of an element the model cannot rank, and never "healthy"
  assert.match(APP, /Hors causes candidates · non classé par le modèle/);
  assert.doesNotMatch(APP.slice(APP.indexOf("function diagLine"), APP.indexOf("function renderInfo")), /[Ss]ain\b|bon état/);
});
