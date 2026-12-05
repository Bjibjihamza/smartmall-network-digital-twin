"use strict";
// SmartMall Enterprise viewer: replay of the recorded parking barrier trial (viewer/enterprise/parking.js).
const test = require("node:test");
const assert = require("node:assert");
const path = require("node:path");
const fs = require("node:fs");
const I = require(path.join(__dirname, "../../viewer/enterprise/inventory.js"));
const PK = require(path.join(__dirname, "../../viewer/enterprise/parking.js"));
const R = require(path.join(__dirname, "../../viewer/enterprise/recorded_parking.js"));

const rec = PK.buildRecorded(R);
const ev = rec.sim.events;
const at = (kind, from) => ev.findIndex((e, i) => i >= (from || 0) && e.kind === kind);
const S = (k, t = 1) => PK.stateAt(rec.sim, k, t);

test("three cases in order, on inventory links, local objects only on local links", () => {
  assert.deepEqual([...new Set(ev.map((e) => e.case))], [1, 2, 3]);
  for (const e of ev.filter((x) => x.kind === "hop")) {
    const l = I.get(e.link);
    assert.equal(l.type, "link");
    assert.equal(l.kind === "local", e.dir === "local", e.link);
    assert.ok(!/^UP2-/.test(e.link));
  }
  // During the cut, nothing crosses UP1-SW-IOT.
  assert.ok(!ev.filter((e) => e.case === 1 && e.kind === "hop").some((e) => e.link === "UP1-SW-IOT"));
  const remote = ev.filter((e) => e.case === 3 && e.kind === "hop" && e.dir !== "local").map((e) => e.from + ">" + e.to);
  assert.deepEqual(remote.slice(0, 4), ["PC-SEC>SW-SEC", "SW-SEC>DSW-1", "DSW-1>SW-IOT", "SW-IOT>IOT-GW"]);
});

test("five reading steps cover every event once, each with proofs", () => {
  assert.equal(rec.steps.length, 5);
  for (let k = 0; k < ev.length; k++) assert.ok(PK.recordedStepOf(rec, k) >= 0, k);
  for (let i = 1; i < rec.steps.length; i++) assert.equal(rec.steps[i].from, rec.steps[i - 1].to + 1);
  for (const s of rec.steps) { assert.ok(s.proofs.length); for (const p of s.proofs) assert.ok(p.lines.length && p.file.startsWith("data/"), p.title); }
});

test("log excerpts are the lines of the trial's files, unchanged", () => {
  const dir = path.join(__dirname, "../../data/validation/enterprise_parking_trial/20261205T214142Z/trial1/");
  const raw = new Set(["poste_PC-SEC", "iot-gw_controleur", "deroulement"].flatMap((f) => fs.readFileSync(dir + f + ".jsonl", "utf8").split("\n")));
  for (const s of rec.steps) for (const p of s.proofs) if (p.kind === "log") for (const l of p.lines) assert.ok(raw.has(l), l.slice(0, 80));
});

test("during the cut, the position known by PC-SEC is shown stale; fresh again before the command", () => {
  const cut = at("cut"), restore = at("restore");
  for (let k = at("unreachable"); k <= restore; k++) assert.equal(S(k).known.fresh, false, `k=${k}`);
  assert.equal(S(at("stale")).known.text, "Position connue : fermée · 13,0 s");
  for (let k = cut; k < restore; k++) assert.equal(S(k).cut, true);
  assert.equal(S(restore).cut, false);
  assert.equal(S(at("send")).known.fresh, true);
  assert.equal(S(at("unreachable")).pc[1], "IOT-GW injoignable");
});

test("badge cases: opens locally with the network cut, refused badge leaves it closed", () => {
  const open = ev.findIndex((e) => e.case === 1 && e.msg.label === "Capteur : ouverte");
  assert.equal(S(open, 0.5).door[1], "Capteur : en mouvement");
  assert.equal(S(open).door[1], "Capteur : ouverte");
  assert.equal(S(open).cut, true);
  const c2 = ev.map((e, k) => k).filter((k) => ev[k].case === 2);
  for (const k of c2) assert.equal(S(k).door[1], "Capteur : fermée");
  assert.equal(S(at("refuse")).gw[1], "Badge BADGE-9999 refusé");
});

test("remote command: « Commande reçue » first, then « Ouverture confirmée par le capteur », same number", () => {
  const ack = at("ack"), conf = at("confirm");
  assert.ok(ack < conf);
  for (let k = at("send"); k < ack; k++) assert.equal(S(k).pc[1], "Commande envoyée");
  for (let k = ack; k < conf; k++) assert.equal(S(k).pc[1], "Commande reçue");
  assert.equal(S(conf).pc[1], "Ouverture confirmée par le capteur");
  for (const e of ev.filter((x) => x.case === 3 && x.kind === "hop" && x.dir !== "local")) assert.ok(e.msg.label.includes(R.command), e.msg.label);
  assert.equal(S(ev.length - 2).door[1], "Capteur : ouverte");
  const p3 = ev.find((e) => e.case === 3 && e.from === "DSW-1" && e.to === "SW-IOT");
  assert.equal(p3.note, "P3 observé · 802.1Q vlan 70 · ttl 63");
});

test("drawing: cut overlay only during the cut, statuses grouped in a narrow pane", () => {
  const G = { hop: () => [[0, 0], [10, 10]], anchor: () => [5, 5], callout: {} };
  const v1 = S(at("unreachable")), v3 = S(at("ack"));
  assert.match(v1.drawWith(v1, G, 1), /class="opcut"/);
  assert.match(v1.drawWith(v1, G, 1), /périmée/);
  assert.doesNotMatch(v3.drawWith(v3, G, 1), /class="opcut"/);
  assert.match(v3.drawWith(v3, Object.assign({ legend: [0, 0] }, G), 1), /cdev legend[\s\S]*PC-SEC · Commande reçue/);
});
