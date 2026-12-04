/* SmartMall Enterprise: application shell. One shared state (selection, mode, route, toggles) drives
 * the 3D building view (where) and the 2D network view (what it connects to). State lives in the URL hash.
 */
(function () {
  "use strict";
  const I = window.SMInventory, M = window.SMMall, NET = window.SMNet;
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const AREA = Object.fromEntries(I.AREAS.map((a) => [a.id, a]));

  const st = { mode: "3d", sel: null, parcours: null, step: 0, physical: true, functional: true, cables: false, zoom: "all" };

  // ---------------------------------------------------------------- highlight model shared by both views
  function highlight() {
    const related = new Set(), links = new Set();
    let flows = [];
    const p = st.parcours && I.PARCOURS.find((q) => q.id === st.parcours);
    if (p) {
      if (st.physical) for (const id of p.physical) { const l = I.get(id); links.add(id); related.add(l.a); related.add(l.b); }
      if (st.functional) {
        flows = p.functional;
        for (const f of flows) f.path.forEach((n) => related.add(n));   // traffic is drawn as an overlay, not as cabling
      }
    } else if (st.sel) {
      const e = I.get(st.sel);
      if (e && e.type === "link") { related.add(e.a); related.add(e.b); links.add(e.id); }
      else if (e) for (const l of I.linksOf(e.id)) { links.add(l.id); related.add(I.other(l, e.id)); }
    }
    related.delete(st.sel);
    return { sel: st.sel, related, links, flows, showAll: st.cables, focus: !!(st.sel || p) };
  }

  function render() {
    const h = highlight();
    M.render(h); NET.render(h);
    document.body.dataset.mode = st.mode;
    for (const b of document.querySelectorAll("[data-mode]")) b.classList.toggle("on", b.dataset.mode === st.mode);
    for (const b of document.querySelectorAll("[data-parcours]")) b.classList.toggle("on", b.dataset.parcours === st.parcours);
    $("#tg-cables").classList.toggle("on", st.cables);
    renderInfo(); renderRoute(); writeHash();
  }

  // ---------------------------------------------------------------- info panel
  function zonePill(z) {
    if (!z) return "";
    const Z = I.ZONES[z];
    return `<span class="pill" style="--c:${Z.color}">${esc(Z.name)}</span>`;
  }
  function idLink(id) { return `<a href="#" class="idl" data-goto="${id}">${esc(id)}</a>`; }

  function renderInfo() {
    const box = $("#info");
    const e = st.sel && I.get(st.sel);
    if (!e) {
      const c = I.counts();
      box.innerHTML = `<h2>Le centre en un coup d'œil</h2>
        <p class="lead">Cliquez une zone pour vous en approcher, puis un équipement pour savoir ce qu'il fait et à quoi il est relié.</p>
        <div class="kpis"><div><b>${c.nodes}</b><span>équipements réseau</span></div><div><b>${c.links}</b><span>liens</span></div>
        <div><b>${c.uplinks}</b><span>uplinks</span></div><div><b>${c.candidates}</b><span>cibles de diagnostic</span></div></div>
        <p class="note">Les ${c.candidates} cibles sont les ${c.elements} éléments du réseau moins l'Internet simulé (R-ISP, SRV-EXTERNAL et leur lien).
        Les ${c.locals} objets locaux du contrôleur IoT (badge, barrière, capteur, fumée, sirène) sont montrés mais pas comptés.</p>`;
      return;
    }
    let rows = "";
    const row = (k, v) => { if (v) rows += `<tr><th>${k}</th><td>${v}</td></tr>`; };
    if (e.type === "link") {
      box.innerHTML = `<div class="kind">${esc(I.LINK_LABEL[e.kind])}</div><h2>${esc(e.id)}</h2>
        <p class="func">${esc(e.state)}</p>
        <table>${(row("Relie", idLink(e.a) + " ↔ " + idLink(e.b)), row("Zone", zonePill(e.zone)),
          row("Diagnostic", e.candidate ? "Cible candidate (lien)" : "Hors des cibles"), rows)}</table>
        ${navButtons()}`;
      return;
    }
    const where = e.area ? AREA[e.area].name : "";
    row("Fonction", esc(e.func));
    row("Zone réseau", zonePill(e.zone));
    row("Emplacement", esc(where));
    if (e.vlan) row("VLAN", e.vlan);
    if (e.mgmt) row("Gestion", esc(e.mgmt));
    if (e.usages) row("Usages", e.usages.map((u) => `<div class="usage u-${u}">${esc(I.USAGES[u].name)} <small>pour ${esc(I.USAGES[u].who)}</small></div>`).join(""));
    row("Diagnostic", e.type === "local" ? "Non compté : objet local au contrôleur IOT-GW, sans câble réseau"
      : e.candidate ? "Cible candidate" : "Hors des cibles : Internet simulé");
    row("Source", `<code>${esc(e.src || "")}</code>`);
    const conn = I.connection(e.id).map((c) =>
      `<li class="c-${c.kind}"><span class="lk" data-goto="${c.link}">${esc(I.LINK_LABEL[c.kind])}</span> vers ${idLink(c.peer)}</li>`).join("");
    box.classList.toggle("compact", !!st.parcours);
    box.innerHTML = `<div class="kind">${esc(I.KIND_LABEL[e.kind])}</div><h2>${esc(e.label)}</h2><div class="eid">${esc(e.id)}</div>
      <table>${rows}</table><h3>Raccordement</h3><ul class="conn">${conn}</ul>${navButtons()}`;
  }
  function navButtons() {
    return `<div class="navb"><button data-mode="3d" class="${st.mode === "3d" ? "on" : ""}">Où est-il ? (bâtiment)</button>` +
           `<button data-mode="2d" class="${st.mode === "2d" ? "on" : ""}">À quoi est-il relié ? (réseau)</button></div>`;
  }

  // ---------------------------------------------------------------- guided routes
  const FLOW_COLORS = ["#e8590c", "#7048e8"];
  function renderRoute() {
    const box = $("#route");
    const p = st.parcours && I.PARCOURS.find((q) => q.id === st.parcours);
    if (!p) { box.hidden = true; return; }
    box.hidden = false;
    const flows = p.functional.map((f, i) => `<span class="fl"><i style="background:${FLOW_COLORS[i]}"></i>${esc(f.name)} : ${f.path.map(esc).join(" → ")}</span>`).join("");
    box.innerHTML = `<div class="rhead"><b>Parcours ${esc(p.name)}</b>
        <button class="tg ${st.physical ? "on" : ""}" data-tg="physical"><i class="sw-phys"></i>Câblage physique</button>
        <button class="tg ${st.functional ? "on" : ""}" data-tg="functional"><i class="sw-func"></i>Trajet fonctionnel</button>
        <button class="close" data-close-route title="Quitter le parcours (Échap)">✕</button></div>
      <ol>${p.steps.map((s, i) => `<li class="${i === st.step ? "cur" : ""}" data-step="${i}">${esc(s)}</li>`).join("")}</ol>
      <div class="flows">${flows}</div>
      <div class="rnav"><button data-step-move="-1" ${st.step === 0 ? "disabled" : ""}>◀ Étape précédente</button>
        <span>${st.step + 1} / ${p.steps.length}</span>
        <button data-step-move="1" ${st.step === p.steps.length - 1 ? "disabled" : ""}>Étape suivante ▶</button></div>`;
  }

  // ---------------------------------------------------------------- actions
  function select(id, opts) {
    opts = opts || {};
    st.sel = id;
    if (!opts.keepRoute) st.parcours = null;
    if (id && st.mode !== "2d" && opts.zoom !== false) {
      const e = I.get(id);
      const target = e.type === "link" ? M.viewForDevice(e.a === "DSW-1" || e.a === "DSW-2" ? e.b : e.a) : M.viewForDevice(id);
      st.zoom = target; M.zoomTo(target, true);
    }
    frame2d();
    render();
  }
  function frame2d() {
    if (st.mode === "duo" && st.sel) NET.focus(e2node(st.sel));
    else { NET.reset(); if (st.sel) NET.center(e2node(st.sel)); }
  }
  function e2node(id) { const e = I.get(id); return e && e.type === "link" ? e.a : id; }

  function startRoute(pid) {
    const p = I.PARCOURS.find((q) => q.id === pid);
    st.parcours = pid; st.sel = p.select; st.step = 0; st.physical = true; st.functional = true;
    st.zoom = p.view; M.zoomTo(p.view, true); frame2d();
    render();
  }
  function goGeneral() {
    st.parcours = null; st.sel = null; st.zoom = "all";
    M.zoomTo("all", true); NET.reset(); render();
  }
  function setMode(m) {
    if (m !== "2d" && st.mode === "2d" && st.sel && !st.parcours) st.zoom = M.viewForDevice(e2node(st.sel));
    st.mode = m; document.body.dataset.mode = m;
    requestAnimationFrame(() => { M.zoomTo(st.zoom, false); frame2d(); render(); });
  }

  // ---------------------------------------------------------------- URL hash (shareable, survives reload)
  let writing = false;
  function writeHash() {
    const q = new URLSearchParams();
    q.set("vue", st.mode);
    if (st.sel) q.set("sel", st.sel);
    if (st.parcours) { q.set("parcours", st.parcours); q.set("etape", String(st.step + 1)); }
    if (st.zoom !== "all") q.set("zone", st.zoom);
    if (st.cables) q.set("cables", "1");
    writing = true; history.replaceState(null, "", "#" + q.toString()); writing = false;
  }
  function readHash() {
    const q = new URLSearchParams(location.hash.slice(1));
    st.mode = ["3d", "2d", "duo"].includes(q.get("vue")) ? q.get("vue") : "3d";
    st.cables = q.get("cables") === "1";
    const pr = q.get("parcours");
    if (pr && I.PARCOURS.some((p) => p.id === pr)) {
      const p = I.PARCOURS.find((x) => x.id === pr);
      st.parcours = pr; st.sel = p.select; st.zoom = p.view;
      st.step = Math.max(0, Math.min(p.steps.length - 1, (Number(q.get("etape")) || 1) - 1));
    } else {
      st.sel = q.get("sel") && I.get(q.get("sel")) ? q.get("sel") : null;
      st.zoom = I.VIEWS.some((v) => v.id === q.get("zone")) ? q.get("zone") : (st.sel ? M.viewForDevice(e2node(st.sel)) : "all");
    }
  }

  // ---------------------------------------------------------------- wiring
  function buildChrome() {
    $("#zones").innerHTML = I.VIEWS.filter((v) => !v.route).map((v) => `<button data-zoom="${v.id}">${esc(v.name)}</button>`).join("");
    $("#parcours").innerHTML = I.PARCOURS.map((p) => `<button data-parcours="${p.id}">${esc(p.name)}</button>`).join("");
    const opts = [...I.NODES, ...I.LOCALS].map((n) => `<option value="${n.id}">${esc(n.label)}</option>`).join("") +
                 I.allLinks().map((l) => `<option value="${l.id}">${esc(I.LINK_LABEL[l.kind] + " " + l.a + " – " + l.b)}</option>`).join("");
    $("#ids").innerHTML = opts;
  }

  function onClick(ev) {
    const t = ev.target.closest("button, [data-goto], [data-step]");
    if (!t) return;
    if (t.dataset.goto) { ev.preventDefault(); select(t.dataset.goto); return; }
    if (t.dataset.mode) { setMode(t.dataset.mode); return; }
    if (t.dataset.zoom) { st.zoom = t.dataset.zoom; if (st.mode === "2d") setMode("3d"); M.zoomTo(t.dataset.zoom, true); writeHash(); return; }
    if (t.dataset.parcours) { st.parcours === t.dataset.parcours ? goGeneral() : startRoute(t.dataset.parcours); return; }
    if (t.dataset.tg) { st[t.dataset.tg] = !st[t.dataset.tg]; render(); return; }
    if (t.hasAttribute("data-close-route")) { st.parcours = null; render(); return; }
    if (t.dataset.stepMove) { st.step += Number(t.dataset.stepMove); render(); return; }
    if (t.dataset.step) { st.step = Number(t.dataset.step); render(); return; }
    if (t.id === "home") { goGeneral(); return; }
    if (t.id === "tg-cables") { st.cables = !st.cables; render(); return; }
  }

  function start() {
    buildChrome();
    readHash();
    document.body.dataset.mode = st.mode;
    M.init($("#mall"), {
      onSelect: (id) => select(id, { zoom: false }),
      onArea: (a) => { const v = M.viewForArea(a); if (v !== st.zoom) { st.zoom = v; M.zoomTo(v, true); writeHash(); } },
    });
    NET.init($("#net"), { onSelect: (id) => select(id) });
    M.zoomTo(st.zoom, false); frame2d();
    document.addEventListener("click", onClick);
    $("#search").addEventListener("change", (ev) => {
      const v = ev.target.value.trim().toUpperCase();
      if (I.get(v)) { select(v); ev.target.value = ""; ev.target.blur(); }
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.target.tagName === "INPUT") return;
      if (ev.key === "Escape") goGeneral();
      else if (ev.key === "1") setMode("3d");
      else if (ev.key === "2") setMode("2d");
      else if (ev.key === "3") setMode("duo");
      else if (ev.key === "c") { st.cables = !st.cables; render(); }
      else if (st.parcours && (ev.key === "ArrowRight" || ev.key === "ArrowLeft")) {
        const p = I.PARCOURS.find((q) => q.id === st.parcours);
        st.step = Math.max(0, Math.min(p.steps.length - 1, st.step + (ev.key === "ArrowRight" ? 1 : -1))); render();
      }
    });
    window.addEventListener("resize", () => { M.zoomTo(st.zoom, false); frame2d(); });
    window.addEventListener("hashchange", () => { if (!writing) { readHash(); setMode(st.mode); } });
    render();
  }
  window.addEventListener("DOMContentLoaded", start);
  window.SMApp = { st, select, startRoute, goGeneral, setMode };
})();
