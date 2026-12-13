// DT-05: presentation mode (steps, entry and exit, keys, no operator action), timeline split by session, delays of a
// cycle with the bounds of the application interval, diagnostic framing and labels, control room card.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const PR = require("../../viewer/enterprise/presentation.js");
const SS = require("../../viewer/enterprise/session.js");

const SRC = (f) => fs.readFileSync(path.join(__dirname, "../../viewer/enterprise", f), "utf8");
const APP = SRC("app.js"), PRES = SRC("presentation.js"), REGIE = SRC("regie.js"), CSS = SRC("style.css"), MALL = SRC("mall3d.js");
const between = (src, a, b) => src.slice(src.indexOf(a), src.indexOf(b, src.indexOf(a)));
const PRES_APP = between(APP, "presentation mode (DT-05)", "// ---------------------------------------------------------------- actions");
const RECORDED = JSON.parse(fs.readFileSync(path.join(__dirname, "../../dt04_review/mesures/cycle2_session.json"), "utf8"));

test("five steps, in order, the replay and the live diagnostic never on the same step", () => {
  assert.deepEqual(PR.STEPS.map((s) => s.id), ["jumeau", "reseau", "services", "rejeu", "direct"]);
  assert.deepEqual(PR.STEPS.map((s) => s.source), ["none", "none", "none", "replay", "live"]);
  assert.equal(PR.STEPS[0].mode, "3d"); assert.equal(PR.STEPS[0].panel, null);            // no technical panel at first
  assert.equal(PR.STEPS[1].mode, "2d"); assert.equal(PR.STEPS[1].legend, true);           // emulated vs design: the legend
  assert.equal(PR.STEPS[2].panel, "services");
  assert.match(PR.STEPS[3].name, /rejeu/); assert.match(PR.STEPS[4].name, /direct/);
  assert.equal(PR.clamp(-3), 0); assert.equal(PR.clamp(9), 4);
});

test("entering keeps what runs: the entry step is the one that matches the screen", () => {
  assert.equal(PR.entryStep({ live: true }), 4);
  assert.equal(PR.entryStep({ replay: true }), 3);
  assert.equal(PR.entryStep({ service: true }), 2);
  assert.equal(PR.entryStep({ route: true }), 2);
  assert.equal(PR.entryStep({ mode: "2d" }), 1);
  assert.equal(PR.entryStep({}), 0);
  for (let i = 0; i < 5; i++) {
    const l = PR.leaving(i, i);                                     // entering at the matching step leaves nothing
    assert.equal(l.selection, false);
    assert.equal(l.replay, PR.STEPS[i].source !== "replay");
    assert.equal(l.live, PR.STEPS[i].source !== "live");
  }
});

test("a step change only leaves view states; going back repeats nothing", () => {
  const l = PR.leaving(4, 0);
  assert.deepEqual(Object.keys(l).sort(), ["live", "replay", "selection", "service"]);     // nothing about the VM
  assert.equal(l.live, true);
  assert.equal(PR.leaving(3, 4).replay, true);
  assert.equal(PR.leaving(4, 3).live, true);
  assert.equal(PR.leaving(2, 3).service, true);
  assert.equal(PR.leaving(1, 2).service, false);
  // No step carries an action: the plans are view settings only.
  const allowed = new Set(["id", "name", "short", "mode", "panel", "legend", "source", "keepService", "regie"]);
  for (const s of PR.STEPS) for (const k of Object.keys(s)) assert.ok(allowed.has(k), `${s.id}.${k}`);
});

test("navigation never sends an operator action, never touches the diagnosis, and leaving keeps the VM session", () => {
  for (const src of [PRES, PRES_APP]) {
    assert.doesNotMatch(src, /RG\.send|regie\/action|data-regie=|\.click\(|fetch\(/);
    assert.doesNotMatch(src, /"panne"|"retablir"|"suspendre"|"reprendre"|"arreter"|"demarrer"/);
    assert.doesNotMatch(src, /DG\.marks|\.diagnose|dg\.out\s*=|dg\.truth/);
  }
  assert.doesNotMatch(PRES, /SMDiagnostic|SMRegie/);
  // the control room card is only opened for display; the exit leaves the stream and the replay as they are
  assert.match(PRES_APP, /RG\.R\.open = true/);
  const exit = between(APP, "function presExit", "function presToggle");
  assert.doesNotMatch(exit, /leaveDiag|stopLive|closeDiag|stopPayment|openDiag|openLive/);
  // the live display is left only for another step; the VM session goes on (no stop, no suspend)
  const go = between(APP, "function presGo", "function renderPres");
  assert.match(go, /leaveDiag\(\);\s*\/\/ the VM session itself goes on/);
});

test("in the presentation, opening the replay or the live diagnostic from the dock or the keys goes to its step", () => {
  const dock = between(APP, "function dockAction", "if (name === \"services\"");
  assert.match(dock, /pres\.on && name === "replay"[^\n]*presGo\(3\)/);
  assert.match(dock, /pres\.on && name === "live"[^\n]*presGo\(4\)/);
  assert.match(APP, /pres\.on \? presGo\(3\) : openDiag/);
  assert.match(APP, /pres\.on \? presGo\(4\) : openLive/);
});

test("presenter keys: no clash with the existing keys nor with typing", () => {
  const k = (key, extra) => PR.key(Object.assign({ key, code: "", targetTag: "BODY" }, extra || {}), true);
  assert.deepEqual(k("p"), { type: "toggle" });
  assert.deepEqual(PR.key({ key: "P", targetTag: "BODY" }, false), { type: "toggle" });
  assert.deepEqual(k("f"), { type: "fullscreen" });
  assert.equal(PR.key({ key: "f", targetTag: "BODY" }, false), null);                    // F only while presenting
  assert.deepEqual(k("PageDown"), { type: "move", by: 1 });
  assert.deepEqual(k("PageUp"), { type: "move", by: -1 });
  assert.deepEqual(k("&", { altKey: true, code: "Digit1" }), { type: "go", step: 0 });   // AZERTY: physical key
  assert.deepEqual(k("5", { altKey: true, code: "Digit5" }), { type: "go", step: 4 });
  assert.equal(k("6", { altKey: true, code: "Digit6" }), null);
  for (const used of ["ArrowLeft", "ArrowRight", " ", "1", "2", "3", "c", "d", "l", "v", "?", "Escape"]) assert.equal(k(used), null, used);
  for (const tag of ["INPUT", "SELECT", "TEXTAREA"]) assert.equal(k("p", { targetTag: tag }), null, tag);
  assert.equal(k("p", { ctrlKey: true }), null);
  assert.equal(k("PageDown", { metaKey: true }), null);
  // the help lists them, the app routes them before its own keys
  assert.match(APP, /<kbd>P<\/kbd>/); assert.match(APP, /Alt<\/kbd>\+<kbd>1/);
  assert.match(APP, /const pk = PR\.key\(/);
});

test("the presentation state is in the address and survives a reload", () => {
  assert.match(APP, /if \(pres\.on\) q\.set\("presentation", String\(pres\.step \+ 1\)\)/);
  assert.match(APP, /st\.presReq = q\.has\("presentation"\)/);
  assert.match(APP, /if \(st\.presReq != null\) presEnter\(st\.presReq\)/);
});

test("the timeline is split by session; nothing is dropped and no delay crosses a session", () => {
  const c = RECORDED.chronologie, runs = SS.sessions(c);
  assert.equal(runs.length, 2);
  assert.equal(runs.reduce((n, r) => n + r.events.length, 0), c.evenements.length);
  assert.equal(runs.reduce((n, r) => n + r.delays.length, 0), c.delais.length);
  for (const r of runs) {
    assert.equal(r.events[0].type, "debut");
    assert.equal(r.closed, true);
    for (const d of r.delays) assert.ok(d.t_action >= r.start && d.t_action < r.end);
  }
  const cy = SS.cycles(runs[1].delays);
  assert.equal(cy.length, 1);
  assert.deepEqual(cy[0].delays.map((d) => d.mesure), ["alerte", "localisation", "sans_alerte"]);
  // a collector found already running: its events before any "debut" form a session of their own
  const pre = SS.sessions({ evenements: [{ type: "premiere", t: 5 }, { type: "debut", t: 10 }, { type: "panne", t: 11 }], delais: [{ action: "panne", t_action: 11 }] });
  assert.deepEqual(pre.map((r) => [r.start, r.events.length, r.delays.length]), [[null, 1, 0], [10, 2, 1]]);
  assert.deepEqual(SS.sessions(null), []);
});

test("cycles: one per injection with its restoration; a restoration alone is kept", () => {
  const D = (action, t, mesure) => ({ action, t_action: t, mesure });
  const cy = SS.cycles([D("panne", 1, "alerte"), D("panne", 1, "localisation"), D("retablir", 5, "sans_alerte"),
                        D("panne", 9, "alerte"), D("panne", 9, "localisation")]);
  assert.deepEqual(cy.map((c) => [c.index, c.t, c.delays.length]), [[1, 1, 3], [2, 9, 2]]);
  assert.deepEqual(SS.cycles([D("retablir", 3, "sans_alerte")]).map((c) => c.delays.length), [1]);
});

test("the panel shows the current session and the delays of one cycle; earlier sessions stay apart, whole", () => {
  const tl = between(APP, "function liveTimeline", "const tlRows");
  assert.match(tl, /SS\.sessions\(dg\.chrono\)/);
  assert.match(tl, /Sessions précédentes/);
  assert.doesNotMatch(tl, /details class="more" open/);                     // folded by default
  const dl = between(APP, "function liveDelays", "// Level 3 timings");
  assert.match(dl, /SS\.cycles\(run\.delays\)/);
  assert.match(dl, /pas encore|waiting/);
});

test("delays count from the end of the application and show its interval", () => {
  const d = { mesure: "alerte", action: "panne", disponible: true, delai_s: 7.4, delai_min_s: 7.396, delai_max_s: 7.504,
              t_applique: 110.1, application_s: 0.1, n: 2, fermeture_s: 5.9, inference_ms: 3.2, incertitude_s: 0.104 };
  assert.equal(SS.delayText(d), "7,4 – 7,5 s");
  assert.equal(SS.delayText({ ...d, delai_min_s: 5.89, delai_max_s: 5.91 }), "5,9 s");
  assert.match(SS.delayPoints(d), /fin de l'application de la panne/);
  assert.match(SS.delayPoints(d), /100 ms/);
  assert.equal(SS.delayText({ ...d, disponible: false }), "indisponible");
});

test("the summary of a diagnostic stays in view; the equipment card no longer scrolls it away", () => {
  assert.match(CSS, /\.dtop \{ position: sticky; top: 0;/);
  assert.match(CSS, /#ctx \{ flex: 0 1 auto; overflow-y: auto;/);
  assert.match(APP, /return `<div class="dtop">` \+ head \+ line \+ staleNote/);
  assert.doesNotMatch(APP, /scrollIntoView/);
  // a non-suspected device is never called healthy
  assert.match(APP, /Non suspecté · État non confirmé/);
});

test("framing: room around the causes, no move when they are in view, the presenter's framing kept", () => {
  assert.match(APP, /const ROOM = \[44, 30\]/);
  const f = between(APP, "function frameDiag", "function renderReplayPanel");
  assert.match(f, /auto && \(M\.manual \|\| \(ids\.length && M\.shows\(/);
  assert.match(APP, /frameDiag\(true, true\)/);
  assert.match(MALL, /this\.manual = true/);
  // zone labels stay during a diagnostic, hidden only on a route
  assert.doesNotMatch(CSS, /#mall\.routing \.alabels \{ display: none; \}/);
  assert.match(CSS, /#mall\.routing:not\(\.diag\) \.alabels \{ display: none; \}/);
  assert.match(MALL, /if \(!near \|\| diag\) for \(const g of this\.svg\.querySelectorAll\("\.alabel"\)\)/);
});

test("control room card: buttons inside the card, foldable, the running action shown", () => {
  assert.match(CSS, /\.ractions button \{ min-width: 0; white-space: normal;/);
  assert.match(REGIE, /data-regie-mini/);
  assert.match(REGIE, /run === a \? " run" : ""/);
  assert.match(REGIE, /if \(R\.mini && !R\.ask\) return head \+ env \+ last \+ err;/);       // a confirmation is never hidden
});
