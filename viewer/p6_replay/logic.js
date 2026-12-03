/* P6 incident replay: pure data logic (no DOM). Works in the browser (window.P6Logic) and in node (require).
 *
 * Every function reads the measured telemetry or the saved model scores of the bundle. None of them reads
 * bundle.ground_truth, so revealing the ground truth cannot change a score, a rank or a comparison.
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.P6Logic = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const NOT_SAVED = "not saved";

  function caseOf(bundle, key) {
    const c = bundle.cases.find((x) => x.key === key);
    if (!c) throw new Error("unknown case " + key);
    return c;
  }

  function pertOf(c, key) {
    if (key == null) return null;
    const p = c.perturbations.find((x) => x.key === key);
    if (!p) throw new Error("unknown perturbation " + key);
    return p;
  }

  /** A model score for display; null (not saved) never becomes 0. */
  function fmtScore(v, decimals) {
    if (v === null || v === undefined) return NOT_SAVED;
    const d = decimals == null ? 3 : decimals;
    if (v !== 0 && Math.abs(v) < Math.pow(10, -d)) return "<" + Math.pow(10, -d).toFixed(d);
    return v.toFixed(d);
  }

  function fmtRank(r) {
    return r === null || r === undefined ? NOT_SAVED : String(r);
  }

  /** Seed agreement from per-seed ranks; null when the method has no per-seed results (B3_GB) or none were saved. */
  function seedAgreement(perSeed) {
    if (!perSeed) return null;
    const n = perSeed.length;
    const top1 = perSeed.filter((r) => r === 1).length;
    return { n: n, top1: top1, ranks: perSeed.slice(), text: "rank 1 on " + top1 + " of " + n + " seeds" };
  }

  /** Methods with a ranking for this case: every bundle method, or only those a computed case was scored with. */
  function methodsOf(bundle, caseKey) {
    const c = caseOf(bundle, caseKey);
    return c.methods || bundle.methods;
  }

  /** Recorded ranking (full, from the frozen saved scores, or computed in P7): first n rows and how a tie at the cutoff continues. */
  function recordedTop(bundle, caseKey, method, n) {
    const c = caseOf(bundle, caseKey);
    const R = c.rankings[method];
    const k = n || 3;
    const rows = R.order.slice(0, k).map((id, i) => ({
      id: id, position: i + 1, score: R.score[id], rank: R.rank[id], tie: R.tie_size[id],
      seeds: R.per_seed_rank ? seedAgreement(R.per_seed_rank[id]) : null,
    }));
    const last = rows[rows.length - 1];
    const beyond = R.order.slice(k).filter((id) => R.rank[id] === last.rank).length;
    return { rows: rows, cutoff: { known: true, more: beyond }, scoreKind: R.score_kind, seeds: R.seeds };
  }

  /** Hypothetical ranking: only what P5 saved (top 3 to 3 decimals, watched candidates exactly). */
  function perturbedTop(bundle, caseKey, pertKey, method) {
    const c = caseOf(bundle, caseKey);
    const P = pertOf(c, pertKey).rankings[method];
    const rows = P.top3.map((t, i) => {
      const w = P.watched[t.id];
      return {
        id: t.id, position: i + 1, score: w ? w.score : null, score3: t.score_3dp,
        rank: w ? w.rank : null, tie: null, seeds: w ? seedAgreement(w.per_seed_rank) : null,
      };
    });
    return { rows: rows, cutoff: { known: false, possible: P.cutoff_tie.indexOf("possible") === 0, text: P.cutoff_tie },
             scope: P.saved_scope, seeds: P.seeds };
  }

  /** One candidate, recorded vs hypothetical. A side that was not saved is null, never 0. */
  function comparison(bundle, caseKey, pertKey, method, id) {
    const c = caseOf(bundle, caseKey);
    const R = c.rankings[method];
    if (!(id in R.rank)) throw new Error("candidate " + id + " does not resolve");
    const recorded = { rank: R.rank[id], score: R.score[id], tie: R.tie_size[id],
                       seeds: R.per_seed_rank ? seedAgreement(R.per_seed_rank[id]) : null };
    if (pertKey == null) return { recorded: recorded, hypothetical: undefined };
    const w = pertOf(c, pertKey).rankings[method].watched[id];
    const hypothetical = w ? { rank: w.rank, score: w.score, seeds: seedAgreement(w.per_seed_rank),
                               dRank: w.rank - recorded.rank, dScore: w.score - recorded.score } : null;
    return { recorded: recorded, hypothetical: hypothetical };
  }

  /** Telemetry of one element: recorded, and the hypothetical input of a perturbation when it changed this element. */
  function telemetry(bundle, caseKey, pertKey, id) {
    const c = caseOf(bundle, caseKey);
    const rec = c.telemetry[id];
    if (!rec) throw new Error("element " + id + " does not resolve");
    let hyp = null;
    let cells = [];
    if (pertKey != null) {
      const p = pertOf(c, pertKey);
      hyp = p.hypothetical_telemetry[id] || null;
      cells = p.changed_cells[id] || [];
    }
    return { recorded: rec, hypothetical: hyp, changedCells: cells };
  }

  function states(bundle, caseKey, pertKey) {
    const c = caseOf(bundle, caseKey);
    const out = { recorded: c.states, hypothetical: null, touched: [] };
    if (pertKey != null) {
      const p = pertOf(c, pertKey);
      out.touched = Object.keys(p.hypothetical_telemetry);
      out.hypothetical = p.hypothetical_states;
    }
    return out;
  }

  /** The element selected by default: the first one with a measured state, in topology order. */
  function defaultSelection(bundle, caseKey) {
    const c = caseOf(bundle, caseKey);
    const order = { silent_link: 0, probe_loss: 1, link_mbps_drop: 2, device_mbps_change: 3, link_mbps_rise: 4 };
    const ids = Object.keys(c.states).sort((a, b) =>
      Math.min(...c.states[a].map((s) => order[s])) - Math.min(...c.states[b].map((s) => order[s])) ||
      bundle.candidates.indexOf(a) - bundle.candidates.indexOf(b));
    return ids.length ? ids[0] : bundle.candidates[0];
  }

  /** Everything the ranking layer displays, as one plain object (used to prove reveal-independence). */
  function rankingView(bundle, view) {
    const out = { methods: {} };
    for (const m of methodsOf(bundle, view.caseKey)) {
      out.methods[m] = {
        recorded: recordedTop(bundle, view.caseKey, m, 3),
        hypothetical: view.pertKey ? perturbedTop(bundle, view.caseKey, view.pertKey, m) : null,
        selected: view.selected ? comparison(bundle, view.caseKey, view.pertKey, m, view.selected) : null,
        watched: caseOf(bundle, view.caseKey).watched.map((id) => [id, comparison(bundle, view.caseKey, view.pertKey, m, id)]),
      };
    }
    return out;
  }

  return { NOT_SAVED, caseOf, pertOf, fmtScore, fmtRank, seedAgreement, recordedTop, perturbedTop, comparison,
           telemetry, states, defaultSelection, rankingView, methodsOf };
});
