"use strict";
// SmartMall Enterprise viewer: replay of the recorded camera trial (viewer/enterprise/camera.js).
const test = require("node:test");
const assert = require("node:assert");
const path = require("node:path");
const crypto = require("node:crypto");
const I = require(path.join(__dirname, "../../viewer/enterprise/inventory.js"));
const CAM = require(path.join(__dirname, "../../viewer/enterprise/camera.js"));
const R = require(path.join(__dirname, "../../viewer/enterprise/recorded_camera.js"));

const rec = CAM.buildRecorded(R);
const ev = rec.sim.events;
const hops = (phase, dir) => ev.filter((e) => e.kind === "hop" && e.phase === phase && e.dir === dir).map((e) => e.from + ">" + e.to);

test("sha256 matches node's crypto, including multi-block inputs", () => {
  for (const s of ["", "abc", "x".repeat(55), "x".repeat(56), "x".repeat(64), "y".repeat(1000)])
    assert.equal(CAM.sha256(Buffer.from(s)), crypto.createHash("sha256").update(s).digest("hex"), s.length);
  for (const c of R.copies) assert.deepEqual(Buffer.from(CAM.fromBase64(c.base64)), Buffer.from(c.base64, "base64"));
});

test("the camera first records image 008 on VLAN 80, then PC-SEC asks for it through DSW-1", () => {
  assert.deepEqual(CAM.REC_PATH, ["CAM-ENTREE", "SW-SEC", "DSW-1", "SW-SRV", "NVR"]);
  assert.deepEqual(CAM.CON_PATH, ["PC-SEC", "SW-SEC", "DSW-1", "SW-SRV", "NVR"]);
  assert.deepEqual(ev.map((e) => e.kind === "hop" ? e.dir : e.kind),
    ["produce", "aller", "aller", "aller", "aller", "store", "retour", "retour", "retour", "retour", "ack",
     "ask", "aller", "aller", "aller", "aller", "serve", "retour", "retour", "retour", "retour", "verify"]);
  assert.deepEqual(hops("enregistrement", "aller"), ["CAM-ENTREE>SW-SEC", "SW-SEC>DSW-1", "DSW-1>SW-SRV", "SW-SRV>NVR"]);
  assert.deepEqual(hops("consultation", "retour"), ["NVR>SW-SRV", "SW-SRV>DSW-1", "DSW-1>SW-SEC", "SW-SEC>PC-SEC"]);
  for (const e of ev.filter((x) => x.kind === "hop")) { assert.equal(I.get(e.link).type, "link"); assert.ok(!/^UP2-/.test(e.link)); }
});

test("each hop shows what its capture point observed", () => {
  const note = (phase, from, to) => ev.find((e) => e.phase === phase && e.from === from && e.to === to).note;
  assert.equal(note("enregistrement", "CAM-ENTREE", "SW-SEC"), "P1 observé · sans étiquette VLAN");
  assert.equal(note("enregistrement", "SW-SEC", "DSW-1"), "P3 observé · 802.1Q vlan 80 · ttl 64");
  assert.equal(note("enregistrement", "DSW-1", "SW-SRV"), "P4 observé · 802.1Q vlan 80 · ttl 64");
  assert.equal(note("consultation", "SW-SEC", "DSW-1"), "P3 observé · 802.1Q vlan 81 · ttl 64");
  assert.equal(note("consultation", "DSW-1", "SW-SRV"), "P4 observé · 802.1Q vlan 80 · ttl 63");
  assert.equal(note("consultation", "DSW-1", "SW-SEC"), "P3 observé · 802.1Q vlan 81");
});

test("five reading steps cover every event once, each with its proofs", () => {
  assert.deepEqual(rec.steps.map((s) => [s.from, s.to]), [[0, 4], [5, 10], [11, 15], [16, 20], [21, 21]]);
  for (let k = 0; k < ev.length; k++) assert.ok(CAM.recordedStepOf(rec, k) >= 0, k);
  for (const s of rec.steps) for (const p of s.proofs) {
    assert.ok(p.file.startsWith("data/") || p.file.startsWith("docs/"), p.file);
    if (p.lines) assert.ok(p.lines.length && p.lines.every((l) => typeof l === "string" && l.length), p.title);
  }
  const p4 = rec.steps[2].proofs.find((p) => p.title.startsWith("Capture P4"));
  assert.ok(p4.lines.every((l) => l.includes("vlan 80 · ttl 63")));
});

test("the end shows the received PNG, its age and matching fingerprints", () => {
  const r = rec.sim.result;
  assert.ok(r.png.startsWith("data:image/png;base64,iVBORw0KGgo"));
  assert.equal(r.ageS, 1.098);
  assert.equal(r.ageS, r.loggedAgeS);
  assert.equal(r.thresholdS, 5);
  assert.deepEqual(r.copies.map((c) => [c.who, c.sha, c.ok]), ["CAM-ENTREE", "NVR", "PC-SEC"].map((w) => [w, R.consultation.sha256, true]));
  assert.ok(r.refs.every((x) => x.ok));
  assert.equal(r.ok, true);
  // Tampering with one byte of the received copy is detected.
  const bad = JSON.parse(JSON.stringify(R));
  const b = Buffer.from(bad.copies[2].base64, "base64"); b[40] ^= 1; bad.copies[2].base64 = b.toString("base64");
  const r2 = CAM.buildRecorded(bad).sim.result;
  assert.equal(r2.copies[2].ok, false);
  assert.equal(r2.ok, false);
});

test("device statuses follow the trial: recorded, acknowledged, then consulted and verified", () => {
  const at = (kind) => ev.findIndex((e) => e.kind === kind);
  const s = (k, t = 1) => CAM.stateAt(rec.sim, k, t);
  assert.equal(s(0).nvr[1], "En attente d'images");
  assert.equal(s(at("store")).nvr[1], "Image 008 enregistrée");
  assert.equal(s(at("ack") - 1).cam[1], "Image 008 envoyée");
  assert.equal(s(at("ack")).cam[1], "Accusé 201 conforme");
  assert.equal(s(at("ask") - 1).pc[0], "idle");
  assert.equal(s(at("ask")).pc[1], "Demande la dernière image");
  assert.equal(s(at("verify") - 1).received, null);
  assert.equal(s(at("verify"), 0.5).received, null);
  assert.equal(s(at("verify")).received, rec.sim.result);
  assert.equal(s(at("verify")).pc[1], "Image 008 reçue · âge 1,098 s");
});

test("both views draw the same state from the same geometry rules", () => {
  const G = { hop: (a, b) => [[0, 0], [10, 10]], anchor: () => [5, 5], callout: {} };
  const v = CAM.stateAt(rec.sim, 14, 0.5);
  const svg = v.drawWith(v, G, 1);
  assert.match(svg, /P4 observé · 802\.1Q vlan 80 · ttl 63/);
  assert.match(svg, /Demande la dernière image/);
  assert.equal((svg.match(/class="optrail/g) || []).length, 4 + 4 + 2);   // recording out and back, two consultation hops done
  assert.equal((svg.match(/optrail [a-z]+ past/g) || []).length, 8);
  const narrow = v.drawWith(v, Object.assign({ legend: [0, 0] }, G), 1);
  assert.match(narrow, /cdev legend/);
  assert.match(narrow, /NVR · Image 008 enregistrée/);
});
