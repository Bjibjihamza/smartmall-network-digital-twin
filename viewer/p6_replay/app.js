/* P6 incident replay: DOM rendering. Read-only: no model runs here, no network access.
 *
 * Layers are rendered by separate functions. renderModel() receives only {caseKey, pertKey, method, selected}:
 * the ground-truth reveal state is never passed to it and it never reads bundle.ground_truth.
 */
(function () {
  "use strict";
  /* P7: an optional computed bundle adds cases scored from recorded telemetry. The saved cases stay as they are. */
  function withComputed(saved, computed) {
    if (!computed) return saved;
    const keys = new Set(saved.cases.map((c) => c.key));
    computed.cases.forEach((c) => { if (keys.has(c.key)) throw new Error("duplicate case " + c.key); });
    return Object.assign({}, saved, { cases: saved.cases.concat(computed.cases),
      ground_truth: Object.assign({}, saved.ground_truth, computed.ground_truth) });
  }
  const B = withComputed(window.P6_BUNDLE, window.P6_COMPUTED);
  const L = window.P6Logic;
  const SVGNS = "http://www.w3.org/2000/svg";
  const byId = (id) => document.getElementById(id);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const STATE_TEXT = B.change_states;
  const METHOD_TEXT = { GCN: "GCN", MLP_local: "Local MLP", B3_GB: "B3 gradient boosting" };

  const DEFAULT_METHOD = B.default_method.method;   // led the SMALL -> LARGE benchmark on Top-1 and MRR (see bundle)
  const ORDER = [DEFAULT_METHOD].concat(B.methods.filter((m) => m !== DEFAULT_METHOD));   // display order only
  const state = { caseKey: B.default_case, pertKey: null, method: DEFAULT_METHOD, selected: null, reveal: false,
                  zoom: false, details: false };

  // ---------------------------------------------------------------------------------------- URL state
  function readHash() {
    const h = new URLSearchParams(location.hash.slice(1));
    if (h.get("case") && B.cases.some((c) => c.key === h.get("case"))) state.caseKey = h.get("case");
    const c = L.caseOf(B, state.caseKey);
    state.pertKey = c.perturbations.some((p) => p.key === h.get("pert")) ? h.get("pert") : null;
    state.method = L.methodsOf(B, state.caseKey).includes(h.get("method")) ? h.get("method") : methodFallback(state.caseKey);
    state.selected = B.candidates.includes(h.get("sel")) ? h.get("sel") : L.defaultSelection(B, state.caseKey);
    state.reveal = h.get("reveal") === "1";
    state.zoom = h.get("zoom") === "1";
    state.details = h.get("iface") === "1";
  }
  function writeHash() {
    const h = new URLSearchParams({ case: state.caseKey, method: state.method, sel: state.selected });
    if (state.pertKey) h.set("pert", state.pertKey);
    if (state.reveal) h.set("reveal", "1");
    if (state.zoom) h.set("zoom", "1");
    if (state.details) h.set("iface", "1");
    history.replaceState(null, "", "#" + h.toString());
  }

  // ---------------------------------------------------------------------------------------- actions
  function methodFallback(key) {
    const ms = L.methodsOf(B, key);
    return ms.includes(DEFAULT_METHOD) ? DEFAULT_METHOD : ms[0];
  }
  function setCase(key) {
    state.caseKey = key;
    if (!L.methodsOf(B, key).includes(state.method)) state.method = methodFallback(key);
    state.pertKey = null;
    state.reveal = false;                       // the reveal resets on every case switch
    state.selected = L.defaultSelection(B, key);
    render();
  }
  function select(id) { state.selected = id; render(); }
  function setZoom(on) { state.zoom = on; render(); }

  // ---------------------------------------------------------------------------------------- header
  function renderHeader() {
    byId("notice").textContent = B.notice + (B.cases.some((c) => c.computed)
      ? " Computed cases were scored offline in P7 from the recorded telemetry; the viewer only displays them." : "");
    const bar = byId("case-bar");
    bar.innerHTML = "";
    B.cases.forEach((c, i) => {
      const b = document.createElement("button");
      b.innerHTML = `<span class="n">${i + 1}</span>${esc(c.title)}`;
      if (c.computed) b.classList.add("computed");
      b.setAttribute("aria-pressed", String(c.key === state.caseKey));
      b.dataset.case = c.key;
      b.onclick = () => setCase(c.key);
      bar.appendChild(b);
    });
    const c = L.caseOf(B, state.caseKey);
    byId("case-title").textContent = c.title;
    byId("case-desc").textContent = c.description;
    const pv = byId("case-prov");
    if (c.computed) {
      const p = c.provenance, q = p.parity;
      pv.hidden = false;
      pv.innerHTML = `<b>${esc(p.label)}</b> Scored here by the recreated ${esc(p.method)} model (sha256 ${esc(p.model_sha256.slice(0, 12))}…) ` +
        `from ${esc(p.inputs_read.join(", "))}; warm-up ${esc(p.reference_windows.join(", "))}. ` +
        `<span class="na">Separate parity check against the frozen results: features ${q.features_equal_recorded_export ? "equal" : "differ from"} the recorded export; ` +
        `max |score difference| vs saved v5 ${q.max_abs_score_diff_vs_v5.toExponential(1)} on ${q.v5_windows_compared} windows.</span>`;
    } else { pv.hidden = true; pv.innerHTML = ""; }
    byId("case-meta").textContent = `Recorded window ${c.window_id} of experiment ${c.experiment_id} · values compared with the experiment's own warm-up windows`;
    document.body.classList.toggle("zoom", state.zoom);
    const zb = byId("zoom-btn");
    zb.textContent = state.zoom ? "Close enlarged view (Esc)" : "Enlarge diagram";
    zb.setAttribute("aria-pressed", String(state.zoom));
    zb.onclick = () => setZoom(!state.zoom);
  }

  // ---------------------------------------------------------------------------------------- diagram
  function el(tag, attrs, parent) {
    const e = document.createElementNS(SVGNS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  function renderDiagram(truth) {
    const T = B.topology;
    const svg = byId("diagram");
    svg.setAttribute("viewBox", `0 0 ${T.width} ${T.height}`);
    svg.innerHTML = "";
    const pos = {};
    T.nodes.forEach((n) => (pos[n.id] = n));
    const st = L.states(B, state.caseKey, state.pertKey);
    const view = state.pertKey ? L.perturbedTop(B, state.caseKey, state.pertKey, state.method) : L.recordedTop(B, state.caseKey, state.method, 3);
    const badge = {};
    view.rows.forEach((r) => (badge[r.id] = r.position));
    const gLinks = el("g", {}, svg);
    const gNodes = el("g", {}, svg);
    const gTop = el("g", {}, svg);

    T.links.forEach((lk) => {
      const a = pos[lk.source], b = pos[lk.target];
      const g = el("g", { class: "link", "data-id": lk.id }, gLinks);
      if (st.touched.includes(lk.id)) el("line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y, class: "hyp-halo" }, g);
      const s = (st.recorded[lk.id] || []).map((x) => "st-" + x).join(" ");
      el("line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y, class: "link-base " + s }, g);
      if (lk.id === state.selected) el("line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y, class: "sel", "stroke-width": 1 }, g);
      const hit = el("line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y, class: "link-hit" }, g);
      hit.addEventListener("click", () => select(lk.id));
      el("title", {}, hit).textContent = lk.id + (st.recorded[lk.id] ? " · " + st.recorded[lk.id].map((x) => STATE_TEXT[x]).join("; ") : "");
      const coreA = a.layer === "distribution", coreB = b.layer === "distribution";
      const f = coreA && !coreB ? 0.78 : (!coreA && coreB ? 0.22 : 0.5);   // uplink labels near the access switch
      const mx = a.x + (b.x - a.x) * f, my = a.y + (b.y - a.y) * f;
      const t = el("text", { x: mx + 4, y: my - 4, class: "link-label" }, g);
      t.textContent = lk.id;
      if (lk.id === state.selected) { t.setAttribute("font-weight", "700"); t.setAttribute("fill", "#1d232b"); }
      if (truth && truth.structural_set_G1G2.includes(lk.id)) el("line", { x1: a.x, y1: a.y, x2: b.x, y2: b.y, class: "truth-set", "stroke-width": 7, "stroke-opacity": 0.6 }, gTop);
      if (truth && truth.fault_target === lk.id) {
        el("circle", { cx: mx, cy: my, r: 20, class: "truth-mark" }, gTop);
        el("text", { x: mx + 18, y: my + 16, class: "truth-flag" }, gTop).textContent = "injected fault";
      }
      if (badge[lk.id]) drawBadge(gTop, mx - 18, my + 16, badge[lk.id], !!state.pertKey);
    });

    T.nodes.forEach((n) => {
      const g = el("g", { class: "node " + n.type, "data-id": n.id, transform: `translate(${n.x},${n.y})` }, gNodes);
      if (st.touched.includes(n.id)) el("circle", { r: n.type === "switch" ? 60 : 26, class: "hyp-halo" }, g);
      const body = n.type === "switch" ? el("rect", { x: -50, y: -16, width: 100, height: 32, rx: 6, class: "body" }, g)
                                       : el("circle", { r: 13, class: "body" }, g);
      body.addEventListener("click", () => select(n.id));
      el("title", {}, body).textContent = n.id + (st.recorded[n.id] ? " · " + st.recorded[n.id].map((x) => STATE_TEXT[x]).join("; ") : "");
      const s = st.recorded[n.id] || [];
      if (s.includes("probe_loss")) el("circle", { r: n.type === "switch" ? 26 : 18, class: "st-probe_loss" }, g);
      if (s.includes("device_mbps_change")) el("circle", { cx: n.type === "switch" ? 46 : 13, cy: -13, r: 5, class: "st-device_mbps_change" }, g);
      if (n.id === state.selected) {
        if (n.type === "switch") el("rect", { x: -55, y: -21, width: 110, height: 42, rx: 8, class: "sel" }, g);
        else el("circle", { r: 18, class: "sel" }, g);
      }
      const label = el("text", n.type === "switch" ? { x: 0, y: 5, "text-anchor": "middle" } : { x: 0, y: 32, "text-anchor": "middle" }, g);
      label.textContent = n.id;
      if (truth && truth.structural_set_G1G2.includes(n.id)) el("circle", { cx: n.x, cy: n.y, r: n.type === "switch" ? 58 : 22, class: "truth-set" }, gTop);
      if (truth && truth.fault_target === n.id) {
        el("circle", { cx: n.x, cy: n.y, r: n.type === "switch" ? 63 : 26, class: "truth-mark" }, gTop);
        el("text", { x: n.x + (n.type === "switch" ? 60 : 26), y: n.y - 20, class: "truth-flag" }, gTop).textContent = "injected fault";
      }
      if (badge[n.id]) drawBadge(gTop, n.x - (n.type === "switch" ? 56 : 20), n.y - 20, badge[n.id], !!state.pertKey);
    });
    renderLegend(!!truth);
  }

  function drawBadge(parent, x, y, n, hyp) {
    const g = el("g", { class: "badge" + (hyp ? " hyp" : ""), transform: `translate(${x},${y})` }, parent);
    el("circle", { r: 12 }, g);
    el("text", {}, g).textContent = n;
  }

  function renderLegend(revealed) {
    const sw = (inner) => `<svg viewBox="0 0 30 14">${inner}</svg>`;
    const ln = (cls, extra) => sw(`<line x1="2" y1="7" x2="28" y2="7" class="${cls}" ${extra || ""}/>`);
    const items = [
      `<span class="grp" style="color:var(--measured)">Measured</span>`,
      `<span class="k">${ln("link-base st-silent_link")}reads 0 (active in warm-up)</span>`,
      `<span class="k">${ln("link-base st-link_mbps_drop")}lost ≥ 0.5 Mb/s</span>`,
      `<span class="k">${ln("link-base st-link_mbps_rise")}gained ≥ 0.5 Mb/s</span>`,
      `<span class="k">${sw('<circle cx="15" cy="7" r="5" fill="none" stroke="#1f5fa8" stroke-width="2.5"/>')}fewer probe answers</span>`,
      `<span class="k">${sw('<circle cx="15" cy="7" r="3.5" fill="#1f5fa8"/>')}byte total moved ≥ 0.5 Mb/s</span>`,
      `<span class="grp" style="color:var(--hyp)">Hypothetical input</span>`,
      `<span class="k">${ln("hyp-halo", 'stroke-width="9"')}changed by the selected perturbation</span>`,
      `<span class="grp" style="color:var(--model)">Model ranking</span>`,
      `<span class="k">${sw('<circle cx="15" cy="7" r="6" fill="#b86b00"/>')}top 3 of ${esc(METHOD_TEXT[state.method])}${state.pertKey ? " (hollow: hypothetical run)" : ""}</span>`,
    ];
    if (revealed) items.push(`<span class="grp" style="color:var(--truth)">Ground truth</span>`,
      `<span class="k">${sw('<circle cx="15" cy="7" r="5" fill="none" stroke="#c0392b" stroke-width="2.5"/>')}injected fault</span>`,
      `<span class="k">${ln("truth-set", 'stroke-width="3"')}G1+G2 structural set</span>`);
    byId("legend").innerHTML = items.join("");
  }

  // ---------------------------------------------------------------------------------------- layer 1
  function fmtVal(f) {
    if (!f.observed) return '<span class="na">not observed</span>';
    const v = Math.abs(f.value) >= 100 ? f.value.toFixed(1) : f.value.toFixed(2);
    return `${v} <span class="na">${esc(f.unit)}</span>`;
  }
  function fmtDelta(f) {
    if (!f.observed) return '<span class="na">–</span>';
    const d = Math.abs(f.delta) >= 100 ? f.delta.toFixed(1) : f.delta.toFixed(2);
    return (f.delta > 0 ? "+" : "") + d;
  }

  function partTable(part, hypPart, changed) {
    const showHyp = !!hypPart;
    let h = `<table><tr><th>feature</th><th class="num">recorded value</th><th class="num">Δ vs warm-up</th>` +
      (showHyp ? `<th class="num hypcol">hypothetical value</th><th class="num hypcol">hyp. Δ</th>` : "") + `</tr>`;
    part.features.forEach((f, fi) => {
      const key = part.part + "|" + part.end_device + "|" + f.feature;
      const hf = showHyp ? hypPart.features[fi] : null;
      h += `<tr class="${changed.has(key) ? "changed" : ""}"><td>${esc(f.feature)}</td><td class="num">${fmtVal(f)}</td><td class="num">${fmtDelta(f)}</td>` +
        (showHyp ? `<td class="num hypcol">${changed.has(key) ? fmtVal(hf) : '<span class="na">same</span>'}</td><td class="num hypcol">${changed.has(key) ? fmtDelta(hf) : ""}</td>` : "") + `</tr>`;
    });
    return h + `</table>`;
  }

  /* Short summary by default: the element's measured states and its link- or device-level features.
     The per-interface-end tables (two per link) sit behind "View interface details". */
  function renderMeasured() {
    const st = L.states(B, state.caseKey, state.pertKey);
    const chips = Object.keys(st.recorded).map((id) =>
      `<span class="chip" data-sel="${esc(id)}" title="${esc(st.recorded[id].map((x) => STATE_TEXT[x]).join("; "))}">${esc(id)}</span>`).join("");
    const tChips = st.touched.map((id) => `<span class="chip hyp" data-sel="${esc(id)}">${esc(id)}</span>`).join("");
    const tel = L.telemetry(B, state.caseKey, state.pertKey, state.selected);
    const changed = new Set(tel.changedCells.map((x) => x.part + "|" + x.end_device + "|" + x.feature));
    const hypOf = (pi) => (tel.hypothetical ? tel.hypothetical[pi] : null);
    let html = `<div class="note" style="margin:0 0 3px">Elements with a measured change in this window:</div><div class="chips">${chips || '<span class="na">none</span>'}</div>`;
    if (state.pertKey) html += `<div class="note" style="margin:0 0 3px;color:var(--hyp)">Elements whose input the selected perturbation changes (hypothetical, not measured):</div><div class="chips">${tChips || '<span class="na">none</span>'}</div>`;
    const sts = st.recorded[state.selected];
    html += `<div class="sel-head"><b>${esc(state.selected)}</b><span class="sel-states">${sts ? esc(sts.map((x) => STATE_TEXT[x]).join("; ")) : '<span class="na">no measured change marked</span>'}</span></div>`;
    const ends = [];
    tel.recorded.forEach((part, pi) => {
      if (part.part === "interface_end") { ends.push(pi); return; }
      html += partTable(part, hypOf(pi), changed);
    });
    if (ends.length) {
      const nHyp = tel.changedCells.filter((x) => x.part === "interface_end").length;
      html += `<details class="iface" id="iface-details"${state.details ? " open" : ""}><summary>View interface details ` +
        `<span class="na">(${ends.length} interface ends: ${esc(ends.map((pi) => tel.recorded[pi].end_device).join(", "))})</span>` +
        (nHyp ? ` <span class="hypn">· ${nHyp} hypothetical value${nHyp > 1 ? "s" : ""} changed here</span>` : "") + `</summary>`;
      ends.forEach((pi) => { html += `<div class="part-head">interface end on ${esc(tel.recorded[pi].end_device)}</div>` + partTable(tel.recorded[pi], hypOf(pi), changed); });
      html += `</details>`;
    }
    if (state.pertKey && !tel.hypothetical) html += `<p class="note">The selected perturbation does not change this element's input.</p>`;
    const body = byId("measured-body");
    body.innerHTML = html;
    body.querySelectorAll("[data-sel]").forEach((x) => (x.onclick = () => select(x.dataset.sel)));
    const d = byId("iface-details");
    if (d) d.addEventListener("toggle", () => { state.details = d.open; writeHash(); });
  }

  // ---------------------------------------------------------------------------------------- layer 2
  function seedText(s) {
    return s ? `${s.top1}/${s.n} seeds at rank 1` : null;
  }

  function topTable(view, hyp, method) {
    let h = `<table class="top3"><tr><th>#</th><th>candidate</th><th class="num">model score</th><th class="num">rank</th>${method === "B3_GB" ? "" : "<th>seed agreement</th>"}</tr>`;
    view.rows.forEach((r) => {
      const score = r.score !== null && r.score !== undefined ? L.fmtScore(r.score) : (r.score3 !== undefined ? r.score3.toFixed(3) + ' <span class="na">(3 d.p.)</span>' : L.fmtScore(null));
      const rank = r.rank === null ? '<span class="na">not saved</span>' : (r.tie > 1 ? `${r.rank} <span class="na">(tie ×${r.tie})</span>` : r.rank);
      const seeds = method === "B3_GB" ? "" : `<td>${r.seeds ? esc(seedText(r.seeds)) : '<span class="na">not saved</span>'}</td>`;
      h += `<tr><td>${r.position}</td><td class="id"><a href="#" data-sel="${esc(r.id)}">${esc(r.id)}</a></td><td class="num">${score}</td><td class="num">${rank}</td>${seeds}</tr>`;
    });
    h += `</table>`;
    if (!hyp && view.cutoff.more > 0) h += `<p class="tie">${view.cutoff.more} more candidate${view.cutoff.more > 1 ? "s share" : " shares"} the score of place 3 (pessimistic rank ${view.rows[2].rank}).</p>`;
    if (hyp && view.cutoff.possible) h += `<p class="tie">Place 3 may be part of a tie; only the top 3 were saved for this run, so how far it extends is unknown.</p>`;
    return h;
  }

  function cmpCell(x, method) {
    if (x === null) return '<span class="na">not saved</span>';
    const t = x.tie > 1 ? ` <span class="na">(tie ×${x.tie})</span>` : "";
    const s = method !== "B3_GB" && x.seeds ? `<br><span class="na">${esc(x.seeds.ranks.join(" · "))}</span>` : "";
    return `${x.rank}${t} · ${L.fmtScore(x.score)}${s}`;
  }

  function renderModel(view) {          // view = {caseKey, pertKey, method, selected}; no reveal state
    const c = L.caseOf(B, view.caseKey);
    const sel = byId("pert-select");
    sel.innerHTML = `<option value="">${c.computed ? "Computed from recorded telemetry (measured input)" : "Recorded window (measured input)"}</option>` +
      c.perturbations.map((p) => `<option value="${esc(p.key)}">Hypothetical: ${esc(p.label)}</option>`).join("");
    sel.value = view.pertKey || "";
    sel.onchange = () => { state.pertKey = sel.value || null; render(); };
    const tabs = byId("method-tabs");
    byId("model-sub").textContent = c.computed ? "model scores computed offline from recorded telemetry, not probabilities of a fault"
                                               : "saved model scores, not probabilities of a fault";
    const order = ORDER.filter((m) => L.methodsOf(B, view.caseKey).includes(m));
    tabs.innerHTML = order.map((m) => `<button role="tab" data-m="${m}" aria-selected="${m === view.method}">${esc(METHOD_TEXT[m])}</button>`).join("");
    tabs.querySelectorAll("button").forEach((b) => (b.onclick = () => { state.method = b.dataset.m; render(); }));
    const S = B.default_method.summary, dm = DEFAULT_METHOD;
    const best3 = B.methods.reduce((x, m) => (S[m].top3 > S[x].top3 ? m : x));
    byId("method-lead").textContent = `Opens on ${METHOD_TEXT[dm]}: best SMALL → LARGE Top-1 (${S[dm].top1.toFixed(3)}) and MRR (${S[dm].mrr.toFixed(3)}) ` +
      `over ${B.default_method.n_windows} active windows` + (best3 !== dm ? `; ${METHOD_TEXT[best3]} leads Top-3 (${S[best3].top3.toFixed(3)}).` : ".");
    if (c.computed) byId("method-lead").textContent = `Only ${METHOD_TEXT[order[0]]} was run for this computed window (P7: one model, one experiment).`;

    const p = view.pertKey ? L.pertOf(c, view.pertKey) : null;
    const rz = byId("realism");
    if (p) {
      const r = p.realism;
      rz.className = "realism" + (r.flagged_unrealistic ? " flag" : "");
      rz.innerHTML = `<b>${r.flagged_unrealistic ? "⚠ Flagged unrealistic input" : "Realistic input (not flagged)"}</b>${esc(r.explanation)}` +
        `<div class="checks">Operation: ${esc(p.op_text)}. Automatic checks: mask pattern seen in the data — ${r.mask_patterns_seen ? "yes" : "no"}; values inside the observed range — ${r.values_inside_observed_range ? "yes" : "no"}.</div>`;
    } else { rz.className = ""; rz.innerHTML = ""; }

    const rv = L.rankingView(B, view);
    // all methods at a glance
    let html = `<table class="allm"><tr><th></th><th>${c.computed ? "computed" : "recorded"} top 3</th>${p ? '<th style="color:var(--hyp)">hypothetical top 3</th>' : ""}</tr>`;
    for (const m of order) {
      const rec = rv.methods[m].recorded.rows.map((r) => r.id).join(", ") + (rv.methods[m].recorded.cutoff.more > 0 ? ` <span class="tie">+${rv.methods[m].recorded.cutoff.more} tied</span>` : "");
      const hy = p ? rv.methods[m].hypothetical.rows.map((r) => r.id).join(", ") + (rv.methods[m].hypothetical.cutoff.possible ? ' <span class="tie">tie possible</span>' : "") : null;
      html += `<tr><td>${esc(METHOD_TEXT[m])}</td><td>${rec}</td>${p ? `<td style="color:var(--hyp)">${hy}</td>` : ""}</tr>`;
    }
    html += `</table>`;
    const M = rv.methods[view.method];
    html += `<div class="cmp"><div><h4>${c.computed ? "Computed from recorded telemetry" : "Recorded window"} · ${esc(METHOD_TEXT[view.method])}</h4>${topTable(M.recorded, false, view.method)}</div>` +
      (p ? `<div class="hyp"><h4>Hypothetical input · ${esc(METHOD_TEXT[view.method])}</h4>${topTable(M.hypothetical, true, view.method)}</div>` : "<div></div>") + `</div>`;
    html += `<p class="note">${esc(M.recorded.scoreKind)}. Ranks are pessimistic: a tie counts against the candidate.${view.method === "B3_GB" ? " Single fit: no seed agreement exists." : ` Seed agreement uses the ${M.recorded.seeds} saved seeds.`}</p>`;

    // watched + selected comparison
    const rows = M.watched.slice();
    if (view.selected && !c.watched.includes(view.selected)) rows.push([view.selected, M.selected]);
    html += `<table style="margin-top:8px"><tr><th>candidate</th><th class="num">${c.computed ? "computed" : "recorded"} rank · score${view.method === "B3_GB" ? "" : "<br>(per-seed ranks)"}</th>${p ? '<th class="num" style="color:var(--hyp)">hypothetical rank · score</th>' : ""}</tr>`;
    rows.forEach(([id, x]) => {
      const mark = id === view.selected ? " style=\"font-weight:700\"" : "";
      html += `<tr><td${mark}><a href="#" data-sel="${esc(id)}">${esc(id)}</a>${c.watched.includes(id) ? "" : ' <span class="na">(selected)</span>'}</td><td class="num">${cmpCell(x.recorded, view.method)}</td>` +
        (p ? `<td class="num" style="color:var(--hyp)">${cmpCell(x.hypothetical, view.method)}</td>` : "") + `</tr>`;
    });
    html += `</table>`;
    if (p) html += `<p class="note">Saved for hypothetical runs: ${esc(M.hypothetical.scope)}. Other candidates show “not saved”, never 0.</p>`;
    byId("model-body").innerHTML = html;
    byId("model-body").querySelectorAll("[data-sel]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); select(a.dataset.sel); }));
  }

  // ---------------------------------------------------------------------------------------- layer 3
  function renderTruth() {
    const body = byId("truth-body");
    if (!state.reveal) {
      body.innerHTML = `<p class="hidden-truth">Hidden. The ground truth is not a model output; revealing it changes no measurement or score.</p>` +
        `<button class="reveal" id="reveal-btn">Reveal ground truth</button>`;
      byId("reveal-btn").onclick = () => { state.reveal = true; render(); };
      return null;
    }
    const t = B.ground_truth[state.caseKey];
    const note = state.pertKey ? t.perturbation_notes[state.pertKey] : null;
    body.innerHTML = `<button class="reveal on" id="reveal-btn">Hide ground truth</button>` +
      `<div class="truth-box"><dl><dt>injected fault</dt><dd><b>${esc(t.fault_family)}</b> on <b>${esc(t.fault_target)}</b> (${esc(t.target_kind)})</dd>` +
      `<dt>phase</dt><dd>${esc(t.phase)}</dd><dt>G1+G2 structural set</dt><dd>${esc(t.structural_set_G1G2.join(", "))}</dd>` +
      `<dt>why this window</dt><dd>${esc(t.why_selected)}</dd>` +
      (t.computed_rank_of_target != null ? `<dt>computed rank of the injected target</dt><dd>${t.computed_rank_of_target} <span class="na">(attached after scoring)</span></dd>` : "") +
      (note ? `<dt>perturbation (P5 id)</dt><dd>${esc(note.p5_id)}: ${esc(note.tests)}. ${esc(note.physical_note)}</dd>` : "") + `</dl></div>`;
    byId("reveal-btn").onclick = () => { state.reveal = false; render(); };
    return t;
  }

  // ---------------------------------------------------------------------------------------- render
  function render() {
    renderHeader();
    const truth = renderTruth();
    renderDiagram(truth);
    renderMeasured();
    renderModel({ caseKey: state.caseKey, pertKey: state.pertKey, method: state.method, selected: state.selected });
    writeHash();
    document.body.dataset.ready = "1";
  }

  window.addEventListener("hashchange", () => { readHash(); render(); });
  window.addEventListener("keydown", (e) => { if (e.key === "Escape" && state.zoom) setZoom(false); });
  readHash();
  render();
})();
