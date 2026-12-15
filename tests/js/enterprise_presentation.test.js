// DT-05.2: guided presentation. The script (chapters and sequences) refers only to real features; navigation walks the
// sequences and crosses chapters; no navigation sends an operator action; live sequences only read the real timeline;
// blind sequences reveal nothing before the voluntary reveal; the documents are generated from the script.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const PR = require("../../viewer/enterprise/presentation.js");
const SCRIPT = require("../../viewer/enterprise/presentation_script.js");
const I = require("../../viewer/enterprise/inventory.js");
const DOCS = require("../../scripts/build_presentation_docs.js");

const SRC = (f) => fs.readFileSync(path.join(__dirname, "../../viewer/enterprise", f), "utf8");
const APP = SRC("app.js"), PRES = SRC("presentation.js"), SCR = SRC("presentation_script.js"), PRESENTER = SRC("presenter.html");
const between = (src, a, b) => src.slice(src.indexOf(a), src.indexOf(b, src.indexOf(a)));
const ENGINE = between(APP, "presentation mode (DT-05.2", "// ---------------------------------------------------------------- actions");
const REPLAYS = new Map([["parcours", 3], ["paire", 3], ["insuffisante", 1], ["cible_reservee", 1]]);   // windows of the 7.1 replay

test("five chapters kept, each with its sequences, in order", () => {
  assert.deepEqual(PR.CHAPTERS.map((c) => c.id), ["jumeau", "reseau", "services", "rejeu", "direct"]);
  assert.deepEqual(PR.CHAPTERS.map((c, i) => PR.inChapter(i).length), [4, 6, 25, 9, 9]);
  assert.equal(PR.N, SCRIPT.SEQUENCES.length);
  const ids = PR.SEQ.map((s) => s.id);
  assert.equal(new Set(ids).size, ids.length, "unique ids");
  for (let i = 1; i < PR.N; i++) assert.ok(PR.SEQ[i].ci >= PR.SEQ[i - 1].ci, "chapters are contiguous");
  for (const s of PR.SEQ) {
    assert.ok(s.title && s.note && s.note.length > 30, s.id);
    assert.ok(["3d", "2d", "duo"].includes(s.view), s.id);
  }
});

test("every sequence refers to a real feature: devices, zones, route steps, trial steps, recorded windows", () => {
  const trials = { park: 5, rec: 4, cam: 5 };                      // reading steps of the recorded trials
  for (const s of PR.SEQ) {
    if (s.sel) assert.ok(I.get(s.sel), `${s.id}: ${s.sel}`);
    if (s.frame && s.frame.zone) assert.ok(I.VIEWS.some((v) => v.id === s.frame.zone), `${s.id}: zone`);
    if (s.frame && s.frame.ids) for (const id of s.frame.ids) assert.ok(I.get(id), `${s.id}: ${id}`);
    if (s.route) { const r = I.PARCOURS.find((x) => x.id === s.route.id); assert.ok(r && r.steps[s.route.step], `${s.id}: route`); }
    if (s.trial) assert.ok(s.trial.step >= 0 && s.trial.step < trials[s.trial.mode], `${s.id}: trial`);
    if (s.replay) {
      assert.ok(REPLAYS.has(s.replay.sc), `${s.id}: scenario`);
      assert.ok(s.replay.fen >= 1 && s.replay.fen <= REPLAYS.get(s.replay.sc), `${s.id}: window`);
      if (s.replay.tech) assert.ok(["modele", "verite"].includes(s.replay.tech));
    }
    const kinds = [s.route, s.trial, s.replay, s.live].filter(Boolean).length;
    assert.ok(kinds <= 1, `${s.id}: one source at most`);
  }
  // the three services are developed: parking, payment, camera, each with planned route and recorded trial
  for (const [route, trial] of [["parking", "park"], ["caisse", "rec"], ["camera", "cam"]]) {
    assert.ok(PR.SEQ.some((s) => s.route && s.route.id === route), route);
    assert.ok(PR.SEQ.some((s) => s.trial && s.trial.mode === trial), trial);
  }
});

test("next and previous walk the sequences and cross chapters; direct access by chapter or sequence", () => {
  const last = (ci) => PR.inChapter(ci).slice(-1)[0].index;
  assert.equal(PR.SEQ[last(0) + 1].ci, 1);                        // the next of a chapter's last is the next chapter's first
  assert.equal(last(0) + 1, PR.firstOf(1));
  assert.equal(PR.clamp(-1), 0); assert.equal(PR.clamp(PR.N), PR.N - 1);
  assert.equal(PR.hashOf(PR.firstOf(2) + 3), "3.4");
  assert.equal(PR.fromHash("3.4"), PR.firstOf(2) + 3);
  assert.equal(PR.fromHash("4"), PR.firstOf(3));                  // a chapter alone: its first sequence
  assert.equal(PR.fromHash("9.99"), PR.N - 1);
  assert.equal(PR.fromHash("x"), 0);
  for (let i = 0; i < PR.N; i++) assert.equal(PR.fromHash(PR.hashOf(i)), i);
  // the bar's buttons and keys go through presMove / presGo; the map lists every sequence
  assert.match(ENGINE, /function presMove\(by\) \{\n    const D = DK\(\), i = D\.clamp\(pres\.i \+ by\)/);
  assert.match(ENGINE, /data-pres-seq="\$\{s\.index\}"/);
});

test("entering keeps what runs; leaving a sequence only leaves view states", () => {
  assert.equal(PR.entryIndex({ live: true }), PR.firstOf(4));
  assert.equal(PR.SEQ[PR.entryIndex({ replay: true })].replay.fen, 1);
  assert.equal(PR.entryIndex({ service: true }), PR.firstOf(2));
  assert.equal(PR.entryIndex({ mode: "2d" }), PR.firstOf(1));
  assert.equal(PR.entryIndex({}), 0);
  const l = PR.leaving(PR.firstOf(4), 0);
  assert.deepEqual(Object.keys(l).sort(), ["live", "replay", "tech", "usage"]);
  assert.equal(l.live, true);
  // inside one usage the trial or route stays open (next only moves its step)
  const t = PR.SEQ.filter((s) => s.trial && s.trial.mode === "park").map((s) => s.index);
  assert.equal(PR.leaving(t[0], t[1]).usage, false);
  assert.equal(PR.leaving(t[t.length - 1], t[t.length - 1] + 1).usage, true);
  // inside the live chapter the stream is never left
  for (let i = PR.firstOf(4); i < PR.N; i++) assert.equal(PR.leaving(PR.firstOf(4), i).live, false);
});

test("no navigation sends an operator action; expected actions are only named", () => {
  for (const src of [PRES, SCR, ENGINE]) {
    assert.doesNotMatch(src, /RG\.send|regie\/action|data-regie=|\.click\(|fetch\(/);
    assert.doesNotMatch(src, /DG\.marks|\.diagnose\(|dg\.out\s*=|dg\.truth\s*=/);
  }
  assert.match(ENGINE, /RG\.R\.expect = S\.action \|\| null;/);       // display only (a ring on the régie button)
  const exit = between(APP, "function presExit", "function presToggle");
  assert.doesNotMatch(exit, /leaveDiag|stopLive|closeDiag|stopPayment|openDiag|openLive/);
  const acts = PR.SEQ.filter((s) => s.action);
  assert.deepEqual(acts.map((s) => s.action), ["panne", "retablir"]);
  for (const s of acts) assert.ok(s.live, s.id);                    // only in the live chapter
  // the presenter window only moves the presentation
  assert.doesNotMatch(PRESENTER, /fetch\(|\/api\//);
  assert.match(PRESENTER, /cmd: "move"/);
});

test("live sequences read what really happened and never make it so", () => {
  const hms = (t) => `t${t}`;
  const S = (id) => PR.SEQ[PR.find(id)];
  const run = (events, delays) => ({ events, delays: delays || [] });
  // nothing injected yet
  let r = run([{ type: "debut", t: 1 }, { type: "premiere", t: 5, n: 1 }]);
  assert.deepEqual(PR.liveStatus(S("injection"), r, null, { phase: "a_jour", injecte: false }, hms), { done: false, text: "Dans la régie : Injecter SW-SEC" });
  assert.equal(PR.liveStatus(S("premiere-alerte"), r, null, { phase: "a_jour" }, hms).done, false);
  assert.deepEqual(PR.liveStatus(S("etat-initial"), r, null, { phase: "a_jour" }, hms), { done: true, text: "Données à jour" });
  // injected, no alert yet: said so, not faked
  r = run([{ type: "debut", t: 1 }, { type: "panne", t: 10 }]);
  assert.deepEqual(PR.liveStatus(S("injection"), r, null, { injecte: true }, hms), { done: true, text: "Fait à t10" });
  assert.deepEqual(PR.liveStatus(S("premiere-alerte"), r, null, {}, hms), { done: false, text: "Pas encore d'alerte depuis l'injection" });
  // the alert came, with whatever the model put first
  r.events.push({ type: "alerte", t: 16, n: 9, cause: { cause: "F-NAT-R-EDGE-NAT_SRV-INFRA" } });
  assert.deepEqual(PR.liveStatus(S("premiere-alerte"), r, null, {}, hms), { done: true, text: "Première alerte à t16 · n° 9" });
  const cyc = { delays: [{ mesure: "localisation", disponible: false }] };
  assert.equal(PR.liveStatus(S("localisation"), r, cyc, {}, hms).text, "Panne injectée pas encore classée 1re");
  cyc.delays[0] = { mesure: "localisation", disponible: true, n: 10 };
  assert.equal(PR.liveStatus(S("localisation"), r, cyc, {}, hms).done, true);
  // an alert before the injection does not count as the first alert
  const before = run([{ type: "alerte", t: 3, n: 1 }, { type: "panne", t: 10 }]);
  assert.equal(PR.liveStatus(S("premiere-alerte"), before, null, {}, hms).done, false);
  // the restoration: done only once the journal confirmed it and the fault is no longer injected
  r.events.push({ type: "retablir", t: 40 });
  assert.equal(PR.liveStatus(S("retablissement"), r, null, { injecte: true }, hms).done, false);
  assert.equal(PR.liveStatus(S("retablissement"), r, null, { injecte: false }, hms).done, true);
  assert.equal(PR.liveStatus(S("nouvelles-fenetres"), r, null, {}, hms).done, false);
  r.events.push({ type: "sain", t: 64, n: 12 });
  assert.equal(PR.liveStatus(S("nouvelles-fenetres"), r, null, {}, hms).text, "Fenêtre sans alerte à t64 · n° 12");
  // liveStatus reads only: no assignment to its inputs
  assert.doesNotMatch(between(PRES, "function liveStatus", "return { CHAPTERS"), /(run|cycle|session|seq)\.\w+\s*=[^=]/);
});

test("blind sequences reveal nothing before the voluntary reveal", () => {
  const blind = PR.SEQ.filter((s) => s.replay && s.replay.blind);
  assert.ok(blind.length >= 2);
  const [show, reveal] = blind;
  assert.equal(show.replay.tech, undefined);                         // shown first without the ground truth
  assert.equal(reveal.replay.tech, "verite");
  assert.ok(reveal.index > show.index);
  for (const w of ["SRV-APP", "Web", "service", "inédit", "jamais vue", "test B"]) {
    assert.ok(!show.title.includes(w) && !show.note.includes(w), `blind sequence mentions ${w}`);
  }
  assert.equal(show.sel, undefined); assert.equal(show.frame, undefined);           // framing from the model output only
  assert.match(ENGINE, /dg\.blind = !!S\.replay\.blind; dg\.revealed = false;/);
  assert.match(ENGINE, /if \(S\.replay\.tech === "verite"\) dg\.revealed = true;/);
  // the documents name the blind window by its mode only
  assert.match(DOCS["PRESENTATION_MAP.md"], /rejeu à l'aveugle, fenêtre 1 \|/);
});

test("free exploration is detected and the current sequence can be resumed", () => {
  assert.match(ENGINE, /function presDrift\(\) \{ return !!pres\.snap && \(pres\.snap !== JSON\.stringify\(presState\(\)\) \|\| M\.manual \|\| NET\.manual\); \}/);
  assert.match(ENGINE, /function presResume\(\) \{ presGo\(pres\.i\); \}/);
  assert.match(ENGINE, /data-pres-resume/);
  assert.match(APP, /M\.onZoom = NET\.onView = /);
  assert.match(SRC("net2d.js"), /this\.manual = true/);
});

test("presenter notes are never shown by default; presenter keys do not clash", () => {
  assert.match(ENGINE, /const pres = \{ on: false, i: 0, tok: 0, snap: null, view: null, map: false, notes: false/);
  assert.match(APP, /pres\.on = false; pres\.map = false; pres\.notes = false;/);
  const k = (key, extra) => PR.key(Object.assign({ key, code: "", targetTag: "BODY" }, extra || {}), true);
  assert.deepEqual(k("m"), { type: "map" }); assert.deepEqual(k("n"), { type: "notes" }); assert.deepEqual(k("r"), { type: "resume" });
  assert.deepEqual(k("f"), { type: "fullscreen" }); assert.deepEqual(k("p"), { type: "toggle" });
  assert.deepEqual(k("PageDown"), { type: "move", by: 1 }); assert.deepEqual(k("PageUp"), { type: "move", by: -1 });
  assert.deepEqual(k("&", { altKey: true, code: "Digit3" }), { type: "chapter", chapter: 2 });
  assert.equal(k("6", { altKey: true, code: "Digit6" }), null);
  for (const used of ["ArrowLeft", "ArrowRight", " ", "1", "2", "3", "c", "d", "l", "v", "?", "Escape"]) assert.equal(k(used), null, used);
  assert.equal(PR.key({ key: "m", targetTag: "BODY" }, false), null);
  for (const tag of ["INPUT", "SELECT", "TEXTAREA"]) assert.equal(k("n", { targetTag: tag }), null);
});

test("the map and script documents are generated from the script and up to date", () => {
  for (const [f, text] of Object.entries(DOCS)) {
    const cur = fs.readFileSync(path.join(__dirname, "../../docs/presentation", f), "utf8").replace(/\r\n/g, "\n");
    assert.equal(cur, text, `${f} is out of date: node scripts/build_presentation_docs.js`);
  }
  for (const s of PR.SEQ) assert.ok(DOCS["PRESENTATION_SCRIPT.md"].includes(s.note), s.id);
});

test("presenter notes stay scientifically precise (DT-05 closing review)", () => {
  const notes = PR.SEQ.map((s) => s.note).join("\n");
  // no absolute claims, no proven causes for transition windows, no guaranteed localisation or recovery
  for (const bad of ["ne peut rien dire", "car la panne", "La fenêtre saine arrive", "l'hypothèse principale change.", "dans 100 % des cas"]) {
    assert.ok(!notes.includes(bad), bad);
  }
  const N = (id) => PR.SEQ[PR.find(id)].note;
  assert.match(N("premiere-alerte"), /Explication possible, non démontrée/);
  assert.match(N("nouvelles-fenetres"), /pas un bon état démontré/);
  assert.match(N("localisation"), /garanti à aucune fenêtre/);
  assert.match(N("bilan"), /En DT-04, le départ était le début de l'application/);       // two methodologies kept apart
  assert.match(N("perimetre"), /77 causes candidates du modèle figé/);
  // a refused fullscreen is reported, not swallowed
  assert.doesNotMatch(between(APP, "function presFullscreen", "async function presGo"), /requestFullscreen\(\)\.catch\(\(\) => \{\}\)/);
});
