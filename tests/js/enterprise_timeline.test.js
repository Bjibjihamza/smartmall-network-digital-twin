// DT-05: timeline split by session, delays of a
// cycle with the bounds of the application interval, diagnostic framing and labels, control room card.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const SS = require("../../viewer/enterprise/session.js");

const SRC = (f) => fs.readFileSync(path.join(__dirname, "../../viewer/enterprise", f), "utf8");
const APP = SRC("app.js"), PRES = SRC("presentation.js"), REGIE = SRC("regie.js"), CSS = SRC("style.css"), MALL = SRC("mall3d.js");
const between = (src, a, b) => src.slice(src.indexOf(a), src.indexOf(b, src.indexOf(a)));
const RECORDED = JSON.parse(fs.readFileSync(path.join(__dirname, "../../data/results/live_sessions/2026-12-13_operator_cycles/cycle2_session.json"), "utf8"));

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
