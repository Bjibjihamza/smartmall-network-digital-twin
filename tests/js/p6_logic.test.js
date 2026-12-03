// P6 replay logic tests (node --test). Loads the generated bundle and the viewer's pure logic module.
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const ROOT = path.resolve(__dirname, "..", "..");
const L = require(path.join(ROOT, "viewer", "p6_replay", "logic.js"));
const B = JSON.parse(fs.readFileSync(path.join(ROOT, "viewer", "p6_replay", "data", "bundle.json"), "utf8"));
const IDS = new Set([...B.topology.nodes.map((n) => n.id), ...B.topology.links.map((l) => l.id)]);

test("missing values are shown as 'not saved', never 0", () => {
  assert.equal(L.fmtScore(null), "not saved");
  assert.equal(L.fmtScore(undefined), "not saved");
  assert.equal(L.fmtRank(null), "not saved");
  assert.equal(L.fmtScore(0), "0.000");
  assert.equal(L.fmtScore(1e-7), "<0.001");
});

test("every displayed candidate resolves to the topology", () => {
  for (const c of B.cases) {
    for (const m of B.methods) {
      const rec = L.recordedTop(B, c.key, m, 3);
      rec.rows.forEach((r) => assert.ok(IDS.has(r.id), r.id));
      for (const p of c.perturbations) {
        L.perturbedTop(B, c.key, p.key, m).rows.forEach((r) => assert.ok(IDS.has(r.id), r.id));
      }
    }
    c.watched.forEach((id) => assert.ok(IDS.has(id)));
    Object.keys(c.telemetry).forEach((id) => assert.ok(IDS.has(id)));
    assert.ok(IDS.has(L.defaultSelection(B, c.key)));
  }
});

test("unsaved hypothetical comparisons are null, not 0", () => {
  let checked = 0;
  for (const c of B.cases) {
    for (const p of c.perturbations) {
      for (const m of B.methods) {
        for (const id of B.candidates) {
          const x = L.comparison(B, c.key, p.key, m, id);
          if (c.watched.includes(id)) {
            assert.equal(typeof x.hypothetical.rank, "number");
          } else {
            assert.equal(x.hypothetical, null);
            checked++;
          }
          assert.equal(typeof x.recorded.rank, "number");         // recorded ranking is complete
        }
        for (const r of L.perturbedTop(B, c.key, p.key, m).rows) {
          if (!c.watched.includes(r.id)) {
            assert.equal(r.score, null);
            assert.equal(r.rank, null);
          }
        }
      }
    }
  }
  assert.ok(checked > 1000);
});

test("ties at the top-3 cutoff are reported", () => {
  const b3 = L.recordedTop(B, "case-1", "B3_GB", 3);
  assert.equal(b3.rows[0].id, "L40");
  assert.ok(b3.cutoff.more > 0);                       // B3 scores 0.345 for 8 candidates
  assert.equal(b3.rows[2].tie, b3.cutoff.more + 2);
  const gcn = L.recordedTop(B, "case-1", "GCN", 3);
  assert.equal(gcn.cutoff.more, 0);
});

test("seed agreement only where per-seed results exist", () => {
  for (const c of B.cases) {
    assert.equal(L.recordedTop(B, c.key, "B3_GB", 3).rows[0].seeds, null);
    const g = L.recordedTop(B, c.key, "GCN", 3).rows[0].seeds;
    assert.equal(g.n, 5);
  }
  assert.equal(L.recordedTop(B, "case-1", "GCN", 3).rows[0].seeds.top1, 4);   // L40 first on 4 of 5 seeds
});

test("default case is the L40 window and selects L40", () => {
  assert.equal(B.default_case, "case-1");
  assert.equal(B.ground_truth["case-1"].fault_target, "L40");
  assert.equal(L.defaultSelection(B, "case-1"), "L40");
});

test("the ranking view does not depend on the ground truth", () => {
  const src = fs.readFileSync(path.join(ROOT, "viewer", "p6_replay", "logic.js"), "utf8");
  assert.ok(!/ground_truth\b(?!,)/.test(src.replace(/\/\*[\s\S]*?\*\//g, "")), "logic.js must not read ground_truth");
  for (const c of B.cases) {
    const view = { caseKey: c.key, pertKey: c.perturbations[0].key, method: "GCN", selected: c.watched[0] };
    const before = JSON.stringify(L.rankingView(B, view));
    const stripped = Object.assign({}, B, { ground_truth: undefined });   // no ground truth at all
    assert.equal(JSON.stringify(L.rankingView(stripped, view)), before);
  }
});

test("default method is the v5 Top-1 and MRR leader", () => {
  const dm = B.default_method;
  assert.equal(dm.method, "B3_GB");
  for (const k of ["top1", "mrr"]) {
    for (const m of B.methods) assert.ok(dm.summary[dm.method][k] >= dm.summary[m][k], k + " " + m);
  }
});

test("computed case (P7): only its model, full ranking, independent of the ground truth", (t) => {
  const p = path.join(ROOT, "viewer", "p6_replay", "data", "computed_bundle.json");
  if (!fs.existsSync(p)) return t.skip("no computed bundle");
  const CB = JSON.parse(fs.readFileSync(p, "utf8"));
  const M = Object.assign({}, B, { cases: B.cases.concat(CB.cases), ground_truth: Object.assign({}, B.ground_truth, CB.ground_truth) });
  const key = CB.cases[0].key;
  assert.deepEqual(L.methodsOf(M, key), ["B3_GB"]);
  assert.deepEqual(L.methodsOf(M, "case-1"), B.methods);
  const top = L.recordedTop(M, key, "B3_GB", 3);
  assert.deepEqual(top.rows.map((r) => r.id), ["L40", "L8", "L11"]);
  assert.equal(top.cutoff.more, 6);
  assert.equal(L.defaultSelection(M, key), "L40");
  const view = { caseKey: key, pertKey: null, method: "B3_GB", selected: "L40" };
  const rv = L.rankingView(M, view);
  assert.deepEqual(Object.keys(rv.methods), ["B3_GB"]);
  assert.equal(JSON.stringify(L.rankingView(Object.assign({}, M, { ground_truth: undefined }), view)), JSON.stringify(rv));
});
