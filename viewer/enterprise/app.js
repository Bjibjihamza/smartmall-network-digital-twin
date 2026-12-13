/* SmartMall: application shell (DT-03). One shared state (selection, view, route, usage, diagnostic) drives the
 * 3D building view (where) and the 2D network view (what it connects to). State lives in the URL hash.
 *
 * Composition: minimal header (identity, search, active mode, help, technical space), the two views as the stage,
 * floating view controls, contextual floating panels on the right (a context panel and an equipment card that can
 * stand side by side), and a floating dock for the main functions (Infrastructure, Services, Diagnostic IA, Rejeu).
 *
 * Information levels: 1 (operation) in the panels by default; 2 (analysis) in collapsible sections; 3 (scientific
 * evaluation: model, threshold, delays, ground truth, perimeter source, proofs) in the technical space only.
 */
(function () {
  "use strict";
  const I = window.SMInventory, M = window.SMMall, NET = window.SMNet, PAY = window.SMPayment, CAMR = window.SMCamera, PARK = window.SMParking;
  const PER = window.SMPerimeter || { emulated: () => true, noeuds: [], locaux: [], liens: [] };
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const icon = (n) => `<svg><use href="#i-${n}"/></svg>`;
  const AREA = Object.fromEntries(I.AREAS.map((a) => [a.id, a]));

  // panel: the context panel shown on the right: infra | services | route | op | diag | null. ctxMin: the diagnostic
  // panel is folded away while the replay or the live stream keeps running.
  const st = { mode: "3d", sel: null, parcours: null, step: 0, physical: true, functional: true, cables: false, zoom: "all",
               panel: null, ctxMin: false, legend: false, legendSeen: false };

  // ---------------------------------------------------------------- highlight model shared by both views
  function highlight() {
    if (dg.on) return diagHighlight();
    const related = new Set(), links = new Set();
    let flows = [];
    const p = route(), s = p && p.steps[st.step];
    if (op.sim) {                                 // operation: its path(s), their cables and devices
      for (const path of opPaths()) { path.forEach((n) => related.add(n)); I.pathLinks(path).forEach((id) => links.add(id)); }
    } else if (s) {
      s.focus.forEach((n) => related.add(n));
      if (st.physical) for (const id of s.links) { const l = I.get(id); links.add(id); related.add(l.a); related.add(l.b); }
      if (st.functional) {
        flows = s.flows.map((i) => Object.assign({ ci: i }, p.functional[i]));
        for (const f of flows) f.path.forEach((n) => related.add(n));   // traffic is drawn as an overlay, not as cabling
      }
    } else if (st.sel) {
      const e = I.get(st.sel);
      if (e && e.type === "link") { related.add(e.a); related.add(e.b); links.add(e.id); }
      else if (e) for (const l of I.linksOf(e.id)) { links.add(l.id); related.add(I.other(l, e.id)); }
    }
    related.delete(st.sel);
    return { sel: st.sel, related, links, flows, showAll: st.cables, focus: !!(st.sel || p || op.sim), route: !!(p || op.sim) };
  }
  function route() { return st.parcours ? I.PARCOURS.find((q) => q.id === st.parcours) : null; }
  function curStep() { const p = route(); return p ? p.steps[st.step] : null; }

  function render() {
    const h = highlight();
    M.render(h); NET.render(h);
    document.body.dataset.mode = st.mode;
    for (const b of document.querySelectorAll(".seg [data-mode]")) b.classList.toggle("on", b.dataset.mode === st.mode);
    $("#tg-cables").classList.toggle("on", st.cables);
    $("#tg-legend").classList.toggle("on", st.legend);
    $("#goto").value = st.parcours || op.sim || dg.on ? "" : (st.zoom || "all");
    renderCtx(); renderInfo(); renderOpViews(); renderChrome(); writeHash();
  }

  // Header chip, scene banner, dock state, legend, panel space.
  function renderChrome() {
    const chip = $("#modechip"), ban = $(".scenebanner");
    let c = null, b = null;
    const quit = (what) => `<button class="q" data-quit="${what}" aria-label="Quitter">${icon("x")}</button>`;
    if (op.sim) {
      const rec = !!op.rec, name = opName();
      c = { cls: "op" + (rec ? " rec" : ""), html: `<i></i>${rec ? "Essai enregistré" : "Simulation illustrative"} · ${esc(name)}${quit("op")}` };
      b = { cls: rec ? "rec" : "sim", text: rec ? `Essai enregistré · ${name} · rejeu des preuves de l'essai` : "Simulation illustrative · trajet prévu, référence fictive" };
    } else if (st.parcours) {
      c = { cls: "", html: `<i></i>Trajet prévu · ${esc(route().name)}${quit("route")}` };
    } else if (dg.on && dg.live) {
      const f = liveFresh(), F = DG.FRESH[f];
      c = { cls: "f-" + f, html: `<i></i>Direct · ${esc(cap(F.tag))}${quit("live")}` };
      if (f === "perime" || f === "interrompu") b = { cls: f, text: `${F.tag} · le diagnostic affiché n'est plus garanti` };
    } else if (dg.on) {
      const s = dgScen();
      c = { cls: "replay", html: `<i></i>Rejeu${s ? ` · fenêtre ${dg.i + 1}/${s.etapes.length}` : ""}${quit("replay")}` };
      b = { cls: "", text: `Rejeu · fenêtre enregistrée${s ? ` ${dg.i + 1}/${s.etapes.length}` : ""}, pas le réseau en direct` };
    }
    const k = dg.on && !dg.busy ? DG.kind(dg.out) : null;
    if (!op.sim && (k === "insuffisante" || k === "invalide")) b = { cls: "insuffisante", text: "Diagnostic impossible sur cette fenêtre : rien n'est surligné" };
    chip.hidden = !c; if (c) { chip.className = "chip " + c.cls; chip.innerHTML = c.html; }
    ban.className = "scenebanner" + (b && b.cls ? " " + b.cls : ""); ban.textContent = b ? b.text : "";
    document.body.dataset.diag = dg.on ? (dg.busy ? "busy" : k) : "";
    document.body.classList.toggle("live", dg.on && dg.live);
    if (dg.on && dg.live) document.body.dataset.flux = liveFresh(); else delete document.body.dataset.flux;
    const dockOn = st.panel === "diag" && !st.ctxMin ? (dg.live ? "live" : "replay") : st.panel === "route" || st.panel === "op" ? "services" : st.panel;
    for (const d of document.querySelectorAll(".dock [data-dock]")) {
      d.classList.toggle("on", d.dataset.dock === dockOn);
      d.classList.toggle("mode", dg.on && d.dataset.dock === (dg.live ? "live" : "replay"));
    }
    const lg = $("#legend"); lg.hidden = !st.legend; if (st.legend && !lg.innerHTML) lg.innerHTML = legendHtml();
    const open = !$("#ctx").hidden || !$("#info").hidden;
    if (document.body.classList.contains("panel-open") !== open) document.body.classList.toggle("panel-open", open);
  }
  const cap = (t) => t.charAt(0) + t.slice(1).toLowerCase();
  function legendHtml() {
    return `<h4>Périmètre</h4><div>
        <div class="lrow"><span class="sw emu"></span><span>Émulé dans la VM <small>(${PER.noeuds.length} équipements, ${PER.locaux.length} objets IoT)</small></span></div>
        <div class="lrow"><span class="sw design"></span><span>Conception seulement <small>· non observé</small></span></div></div>
      <h4>Diagnostic</h4><div>
        <div class="lrow"><span class="sw r">1</span><span>Cause suspectée, par rang</span></div>
        <div class="lrow"><span class="sw r" style="background:#fff;color:var(--d1);border:2px dashed var(--d1)">1</span><span>Paire indiscernable : l'une ou l'autre</span></div>
        <div class="lrow"><span class="sw unm"></span><span>Mesures indisponibles dans la fenêtre</span></div>
        <div class="lrow"><small>Non marqué ne veut pas dire sain : seule la fenêtre analysée est jugée.</small></div></div>
      <h4>Liens</h4><div>
        <div class="lrow"><span class="sw ln up"></span><span>Uplink principal</span></div>
        <div class="lrow"><span class="sw ln bk"></span><span>Liaison de secours</span></div>
        <div class="lrow"><span class="sw ln tr"></span><span>Trunk</span> <span class="sw ln acc"></span><span>Accès</span></div>
        <div class="lrow"><span class="sw ln lo"></span><span>Liaison locale IoT</span></div></div>`;
  }

  // ---------------------------------------------------------------- panels
  const phd = (ic, title, sub, btns) => `<div class="phd"><div class="pic">${icon(ic)}</div><div><h2>${title}</h2>${sub ? `<small>${sub}</small>` : ""}</div>` +
    `<div class="sp">${btns || ""}</div></div>`;
  const xbtn = (act, label) => `<button class="iconbtn" data-act="${act}" aria-label="${label}" title="${label}">${icon("x")}</button>`;
  const minbtn = `<button class="iconbtn" data-act="min" aria-label="Réduire le panneau" title="Réduire (le suivi continue)">${icon("min")}</button>`;

  function renderCtx() {
    const box = $("#ctx");
    let html = "";
    if (st.panel === "diag" && dg.on && !st.ctxMin) html = dg.live ? renderLivePanel() : renderReplayPanel();
    else if (st.panel === "op" && op.sim) { html = renderOpPanel(); }
    else if (st.panel === "route" && route()) html = renderRoute();
    else if (st.panel === "infra") html = renderInfra();
    else if (st.panel === "services") html = renderServices();
    box.hidden = !html;
    if (html && box.dataset.k !== html) swap(box, html);
    if (!html) { box.innerHTML = ""; box.dataset.k = ""; }
  }
  // Replace a panel's content and keep the sections the user opened or closed (the live panel redraws every second).
  const folds = {};
  function swap(box, html) {
    for (const d of box.querySelectorAll("details > summary")) folds[d.textContent.replace(/\s*\(.*$|\s*:.*$/, "")] = d.parentElement.open;
    box.innerHTML = html; box.dataset.k = html;
    for (const d of box.querySelectorAll("details > summary")) { const k = d.textContent.replace(/\s*\(.*$|\s*:.*$/, ""); if (k in folds) d.parentElement.open = folds[k]; }
    for (const d of box.querySelectorAll("details")) d.addEventListener("toggle", () => { folds[d.querySelector("summary").textContent.replace(/\s*\(.*$|\s*:.*$/, "")] = d.open; });
  }

  function renderInfra() {
    const c = I.counts();
    const emuLinks = I.allLinks().filter((l) => PER.emulated(l.id)).length;
    const zones = I.VIEWS.filter((v) => !v.route && v.id !== "all").map((v) =>
      `<button data-zoom="${v.id}" style="--c:${zoneColor(v.id)}"><i></i>${esc(v.name)}</button>`).join("");
    return phd("building", "Infrastructure", "Topologie de conception du centre", xbtn("close", "Fermer")) +
      `<div class="stats"><div><b>${c.nodes}</b><span>équipements</span></div><div><b>${PER.noeuds.length}</b><span>émulés dans la VM</span></div><div><b>${c.links}</b><span>liens (${emuLinks} émulés)</span></div></div>
      <p class="small muted">Les éléments en pointillés ne sont pas émulés : ils ne sont pas observés et rien ne peut être dit de leur état.</p>
      <h3>Zones</h3><div class="zonelist">${zones}</div>
      <div class="btnrow"><button data-act="legend">${icon("layers")}Légende</button><button data-act="cables">${icon("link")}${st.cables ? "Masquer" : "Afficher"} les connexions</button></div>`;
  }
  const ZCOL = { entree: "#7a3b1d", nord: "#c2185b", sud: "#e07b24", serveurs: "#2e6f95", securite: "#b23a48", parking: "#6b8f23",
                 restauration: "#0f8b8d", admin: "#5b7db1", internet: "#5c6f82" };
  const zoneColor = (id) => ZCOL[id] || "#64748b";

  function renderServices() {
    const svc = (ic, name, who, acts) => `<div class="svc"><div class="sh"><div class="pic" style="width:30px;height:30px;border-radius:9px;display:grid;place-items:center;background:var(--accent-soft);color:var(--accent-2)">${icon(ic)}</div>
        <div><b>${name}</b><small>${who}</small></div></div><div class="acts">${acts}</div></div>`;
    const act = (data, label, tag, on) => `<button ${data} class="${on ? "on" : ""}"><span>${label}</span>${tag}</button>`;
    const T = { plan: `<span class="tag">Trajet prévu</span>`, sim: `<span class="tag sim">Illustratif</span>`, rec: `<span class="tag rec">Essai enregistré</span>` };
    const isOp = (m) => op.sim && op.mode === m, isR = (r) => st.parcours === r;
    return phd("services", "Services", "Usages métier du centre", xbtn("close", "Fermer")) +
      svc("doc", "Paiement", "Caisse POS-A vers le service de paiement externe",
        act('data-route="caisse"', "Parcourir le trajet", T.plan, isR("caisse")) +
        (REC ? act('data-op="rec"', "Rejouer l'essai", T.rec, isOp("rec")) : "") +
        act('data-op="start"', "Simuler un paiement", T.sim, isOp("sim"))) +
      svc("target", "Vidéosurveillance", "CAM-ENTREE, enregistreur NVR et poste PC-SEC",
        act('data-route="camera"', "Parcourir le trajet", T.plan, isR("camera")) +
        (RCAM ? act('data-op="cam"', "Rejouer l'essai", T.rec, isOp("cam")) : "")) +
      svc("building", "Parking", "Barrière, badge et capteur pilotés par IOT-GW",
        act('data-route="parking"', "Parcourir le trajet", T.plan, isR("parking")) +
        (RPARK ? act('data-op="park"', "Rejouer l'essai", T.rec, isOp("park")) : "")) +
      `<p class="note">Trajet prévu et simulation : illustration de la conception. Essai enregistré : rejeu d'un essai réel dans la VM, avec ses preuves.</p>`;
  }

  // ---------------------------------------------------------------- equipment card
  function zoneTag(z) { if (!z) return ""; const Z = I.ZONES[z]; return `<span class="tag zone" style="--c:${Z.color}">${esc(Z.name)}</span>`; }
  function idLink(id) { return `<a href="#" class="idl" data-goto="${id}">${esc(id)}</a>`; }
  const perTag = (id) => PER.emulated(id) ? `<span class="tag emu">Émulé dans la VM</span>` : `<span class="tag design">Conception seulement</span>`;

  // What the current diagnostic says about one element, without ever implying it is healthy.
  function diagLine(id) {
    if (!dg.on || dg.busy || !dg.out) return "";
    const k = DG.kind(dg.out);
    if (k === "insuffisante" || k === "invalide") return `<p class="small"><b>Diagnostic impossible</b> sur cette fenêtre.</p>`;
    const m = DG.marks(dg.out).marks.get(id);
    if (!m && !PER.emulated(id)) return `<p class="small"><b>Hors périmètre émulé</b> : aucune mesure, état inconnu.</p>`;
    if (m) return `<p class="small" style="color:var(--d1)"><b>Cause suspectée</b> · ${m.group ? "paire indiscernable" : `rang${m.ranks.length > 1 ? "s" : ""} ${m.ranks.join(" et ")}`}</p>`;
    if (DG.unmeasured(dg.out, dg.live ? dg.ifOwner : dg.data && dg.data.interfaces).has(id)) return `<p class="small"><b>Mesures indisponibles</b> dans cette fenêtre.</p>`;
    return `<p class="small muted">Non cité par le modèle dans cette fenêtre (ce n'est pas une preuve de bon fonctionnement).</p>`;
  }

  function renderInfo() {
    const box = $("#info");
    const e = st.sel && I.get(st.sel);
    if (!e || st.parcours || op.sim) { box.hidden = true; box.innerHTML = ""; box.dataset.k = ""; return; }
    let html;
    if (e.type === "link") {
      html = phd("link", esc(I.LINK_LABEL[e.kind]), `<span class="eid">${esc(e.id)}</span>`, xbtn("desel", "Fermer la fiche")) +
        `<div class="chips">${perTag(e.id)} ${zoneTag(e.zone)}</div>${diagLine(e.id)}
        <dl class="kv"><dt>Relie</dt><dd>${idLink(e.a)} ↔ ${idLink(e.b)}</dd><dt>Rôle</dt><dd>${esc(e.state)}</dd></dl>`;
    } else {
      const where = e.area ? AREA[e.area].name : "";
      const rows = [["Emplacement", esc(where)], ["VLAN", e.vlan], ["Gestion", e.mgmt && esc(e.mgmt)],
                    ["Usages", e.usages && e.usages.map((u) => esc(I.USAGES[u].name)).join("<br>")],
                    ["Diagnostic", e.type === "local" ? "Objet local à IOT-GW" : e.candidate ? "Cible du modèle" : "Hors cibles (Internet simulé)"]]
        .filter((r) => r[1]).map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");
      const conn = I.connection(e.id).map((c) => `<li class="c-${c.kind}${PER.emulated(c.link) ? "" : " design"}"><i></i>` +
        `<span>${esc(I.LINK_LABEL[c.kind])} vers ${idLink(c.peer)}</span></li>`).join("");
      const svc = e.id === PAY.POS ? "payment" : e.id === CAM_ID ? "camera" : e.id === DOOR_ID ? "parking" : null;
      html = phd(e.kind === "switch" || e.kind === "l3switch" || e.kind === "router" ? "net" : "cube", esc(e.label), `<span class="eid">${esc(e.id)}</span>`, xbtn("desel", "Fermer la fiche")) +
        `<div class="chips">${perTag(e.id)} ${zoneTag(e.zone)}</div>${diagLine(e.id)}
        <p class="func">${esc(e.func)}</p><dl class="kv">${rows}</dl>
        <details class="more" ${dg.on ? "" : "open"}><summary>Connexions (${I.connection(e.id).length})</summary><ul class="conn">${conn}</ul></details>
        ${svc ? `<div class="btnrow"><button data-act="services">${icon("services")}Voir le service</button></div>` : ""}`;
    }
    box.hidden = false;
    if (box.dataset.k !== html) swap(box, html);
  }

  // ---------------------------------------------------------------- guided routes (illustrative, planned path)
  const FLOW_COLORS = ["#e8590c", "#7048e8"];
  function renderRoute() {
    const p = route();
    document.body.classList.toggle("routing", !!p);
    const s = p.steps[st.step], n = p.steps.length;
    const flows = s.flows.map((i) => { const f = p.functional[i];
      return `<div class="small" title="${esc(f.path.join(" → "))}"><i style="display:inline-block;width:16px;height:4px;border-radius:2px;vertical-align:middle;margin-right:6px;background:${FLOW_COLORS[i]}"></i>${esc(f.name)}</div>`; }).join("");
    const dots = p.steps.map((q, i) => `<button class="${i === st.step ? "cur" : i < st.step ? "done" : ""}" data-step="${i}" title="${esc(q.title)}">${i + 1}</button>`).join("");
    return phd("services", `Trajet ${esc(p.name.toLowerCase())}`, `<span class="tag">Trajet prévu · illustratif</span>`, xbtn("close-route", "Quitter le trajet")) +
      `<div class="steps">${dots}</div>
      <div class="stitle">Étape ${st.step + 1} / ${n} · ${esc(s.title)}</div>
      <p class="stext">${esc(s.text)}</p>${flows}
      <div class="navrow"><button data-step-move="-1" ${st.step === 0 ? "disabled" : ""}>Précédent</button>
        <button class="primary" data-step-move="1" ${st.step === n - 1 ? "disabled" : ""}>Suivant</button></div>
      <div class="toggles"><button class="${st.physical ? "on" : ""}" data-tg="physical"><i class="sw-phys"></i>Câblage</button>
        <button class="${st.functional ? "on" : ""}" data-tg="functional"><i class="sw-func"></i>Chemin prévu</button></div>`;
  }

  // ---------------------------------------------------------------- usages: payment, camera, parking
  // Two modes share one controller and one state (event k, progress t), so both views always show the same point:
  //   "sim": an illustrative simulation of the planned path (fictitious reference);
  //   "rec" / "cam" / "park": the recorded trials replayed from their embedded evidence, step by step, with proofs.
  // Animation pace is a reading choice, never a timing.
  const REC = window.SMRecordedPayment || null, RCAM = window.SMRecordedCamera || null, RPARK = window.SMRecordedParking || null;
  const DOOR_ID = PARK ? PARK.DOOR : "DOOR-PARKING";
  const PARK_VIEW = [2, -1, 68, 51];
  const CAM_ID = CAMR ? CAMR.CAMERA : "CAM-ENTREE";
  const op = { mode: "sim", sim: null, rec: null, k: 0, t: 0, playing: false, timer: null, last: 0, pace: "pas", proof: -1, shownKey: "" };
  const OP_VIEW = [7, -11, 86, 14];
  const CAM_VIEW = [10, -2, 71, 38];
  const opMod = () => (op.mode === "cam" ? CAMR : op.mode === "park" ? PARK : PAY);
  const opOwner = () => (op.mode === "cam" ? CAM_ID : op.mode === "park" ? DOOR_ID : PAY.POS);
  const opPaths = () => (op.mode === "cam" || op.mode === "park" ? op.rec.paths : [PAY.PATH]);
  const opNodes = () => (op.mode === "cam" || op.mode === "park" ? op.rec.nodes : PAY.PATH);
  const opView = () => (op.mode === "cam" ? CAM_VIEW : op.mode === "park" ? PARK_VIEW : OP_VIEW);
  const opName = () => (op.mode === "cam" ? "Vidéosurveillance" : op.mode === "park" ? "Parking" : "Paiement");
  const HOP_MS = 1400, DWELL_MS = 2600;
  const PACES = { pas: { name: "Pas à pas", f: 1, stop: true }, lent: { name: "Lent", f: 1.8, stop: false }, normal: { name: "Continu", f: 1, stop: false } };
  const MILESTONES = [["start", "Demande"], ["aller", "Aller"], ["accept", "Acceptée"], ["retour", "Retour"], ["confirm", "Confirmée"]];

  function opState() { return op.sim ? opMod().stateAt(op.sim, op.k, op.t) : null; }
  const recStep = () => (op.rec ? opMod().recordedStepOf(op.rec, op.k) : -1);
  function startPayment() { openOp("sim"); }
  function startRecorded() { if (REC) openOp("rec"); }
  function startCamera() { if (RCAM && CAMR) openOp("cam"); }
  function startParking() { if (RPARK && PARK) openOp("park"); }
  function openOp(mode) {
    pause();
    if (dg.on) leaveDiag();
    op.mode = mode; op.proof = -1;
    st.parcours = null; st.sel = opOwner(); st.panel = "op";
    document.body.classList.remove("routing");
    op.rec = mode === "rec" ? PAY.buildRecorded(REC) : mode === "cam" ? CAMR.buildRecorded(RCAM) : mode === "park" ? PARK.buildRecorded(RPARK) : null;
    op.sim = op.rec ? op.rec.sim : PAY.build(PAY.newRef());
    op.k = 0; op.t = 0;
    render();
    requestAnimationFrame(() => { if (st.mode !== "2d") M.zoomRect(opView(), true); frame2d(); play(); });
  }
  function stopPayment(toServices) {
    pause(); op.sim = null; op.rec = null; op.proof = -1; renderProof();
    if (st.panel === "op") st.panel = toServices === false ? null : "services";
    render();
  }
  function play() {
    if (!op.sim) return;
    const last = op.sim.events.length - 1;
    if (op.k === last && op.t >= 1) { op.k = 0; op.t = 0; }
    else if (op.t >= 1) { op.k++; op.t = 0; }
    op.playing = true; op.last = performance.now();
    clearInterval(op.timer); op.timer = setInterval(tick, 40);
    renderCtx(); renderOpViews();
  }
  function pause() { op.playing = false; clearInterval(op.timer); op.timer = null; if (op.sim) { renderCtx(); renderOpViews(); } }
  function tick() {
    const now = performance.now(), dt = now - op.last; op.last = now;
    const e = op.sim.events[op.k], pace = op.rec ? PACES[op.pace] : PACES.normal;
    op.t += dt / ((e.kind === "hop" ? HOP_MS : DWELL_MS) * pace.f);
    if (op.t >= 1) {
      op.t = 1;
      const endOfStep = op.rec && op.k === op.rec.steps[recStep()].to;
      if (op.k === op.sim.events.length - 1 || (endOfStep && pace.stop)) pause();
      else { op.k++; op.t = 0; }
    }
    renderCtx(); renderOpViews();
  }
  function opNext() {
    pause();
    if (op.rec) {
      const i = recStep(), s = op.rec.steps[i];
      if (op.k < s.to || op.t < 1) { op.k = s.to; op.t = 1; }
      else if (i < op.rec.steps.length - 1) { op.k = op.rec.steps[i + 1].to; op.t = 1; }
    } else if (op.t < 1) op.t = 1;
    else if (op.k < op.sim.events.length - 1) { op.k++; op.t = 1; }
    renderCtx(); renderOpViews();
  }
  function opGoStep(i) { pause(); op.k = op.rec.steps[i].to; op.t = 1; renderCtx(); renderOpViews(); }
  function opReplay() { op.k = 0; op.t = 0; play(); }
  function setPace(p) { if (PACES[p]) { op.pace = p; renderCtx(); } }

  function renderOpViews() {
    const v = opState();
    M.renderOp(v); NET.renderOp(v);
    document.body.classList.toggle("operating", !!v);
  }
  function renderOpPanel() {
    const v = opState();
    if (!v) return "";
    const finished = v.done && op.t >= 1;
    const nav = `<div class="navrow"><button class="primary" data-op="toggle" ${finished ? "disabled" : ""}>${op.playing ? icon("pause") + "Pause" : finished ? "Terminé" : icon("play") + "Lecture"}</button>
        <button data-op="next" ${finished ? "disabled" : ""}>${icon("next")}Étape</button>
        <button data-op="replay" aria-label="Rejouer">${icon("redo")}</button></div>`;
    if (op.rec) return recPanel(v, nav);
    const ev = op.sim.events, e = v.event, n = ev.length;
    const phase = e.kind === "hop" ? e.dir : e.kind;
    const ms = MILESTONES.map(([id, name], i) => {
      const idx = ev.findIndex((x) => (x.kind === "hop" ? x.dir : x.kind) === id);
      return `<button class="${id === phase ? "cur" : op.k > idx ? "done" : ""}" tabindex="-1" title="${esc(name)}">${i + 1}</button>`;
    }).join("");
    const stat = `<div class="ostat"><div class="${v.pos}"><small>Caisse POS-A</small><b>${esc(v.posText)}</b></div>
        <div class="${v.srv}"><small>Service de paiement</small><b>${esc(v.srvText)}</b></div></div>`;
    return phd("doc", "Paiement", `<span class="tag sim">Simulation illustrative</span>`, xbtn("close-op", "Terminer")) +
      `<div class="steps">${ms}</div><div class="stitle">Étape ${op.k + 1} / ${n} · ${esc(e.title)}</div>
      <p class="stext">${esc(e.text)}</p>${stat}<p class="oref">Référence fictive <code>${esc(op.sim.ref)}</code></p>${nav}`;
  }
  function recPanel(v, nav) {
    const R = op.rec, i = recStep(), s = R.steps[i], e = v.event;
    const dots = R.steps.map((q, j) => `<button class="${j === i ? "cur" : j < i ? "done" : ""}" data-rstep="${j}" title="${esc(q.title)}">${j + 1}</button>`).join("");
    const now = e.kind === "hop" ? `Passage ${e.from} → ${e.to} · ${e.capture} observé` : esc(e.title);
    const paces = Object.entries(PACES).map(([id, p]) => `<button data-pace="${id}" class="${op.pace === id ? "on" : ""}">${p.name}</button>`).join("");
    const head = phd(op.mode === "cam" ? "target" : op.mode === "park" ? "building" : "doc", esc(opName()), `<span class="tag rec">Essai enregistré</span>`, xbtn("close-op", "Terminer"));
    const proof = `<button data-proof="${i}">${icon("doc")}Voir la preuve</button>`;
    if (v.received) return head + `<div class="steps">${dots}</div><div class="stitle">Étape ${i + 1} / ${R.steps.length} · ${esc(s.title)}</div>
      ${receivedCard(v.received)}<div class="btnrow">${proof}</div>${nav}`;
    return head + `<div class="steps">${dots}</div><div class="stitle">Étape ${i + 1} / ${R.steps.length} · ${esc(s.title)}</div>
      <p class="stext">${esc(s.text)}</p><p class="small muted">${now}</p>
      <div class="btnrow">${proof}</div>${nav}<div class="pace"><span>Rythme</span>${paces}</div>`;
  }
  const sec = (x) => x.toFixed(3).replace(".", ",") + " s";
  function receivedCard(r) {
    return `<div class="orecv ${r.ok ? "ok" : "ko"}">
      <figure><img src="${r.png}" width="${r.width}" height="${r.height}" alt="Image ${r.sequence} de ${esc(r.camera)} reçue par PC-SEC">
        <figcaption>Image reçue par PC-SEC · ${esc(r.text.camera)}, n° ${esc(r.text.sequence)}</figcaption></figure>
      <div class="oage"><b>Âge à la consultation : ${sec(r.ageS)}</b><span>seuil de l'essai ${sec(r.thresholdS)} · ${r.fresh ? "image récente" : "trop ancienne"}</span></div>
      <div class="overdict">${r.ok ? "Empreinte identique sur la caméra, le NVR et PC-SEC" : "Empreintes différentes"}</div></div>`;
  }

  // Proof window (level 3): the excerpts of the evidence behind one reading step, embedded in recorded_*.js.
  function renderProof() {
    const box = $("#proof");
    if (!op.rec || op.proof < 0) { box.hidden = true; box.innerHTML = ""; return; }
    const R = op.rec, s = R.steps[op.proof];
    const marks = R.meta ? R.meta.marks : [R.rec.reference, "vlan 31", R.privateSource, R.natSource, "seq " + R.seq, "Paiement confirmé", "acceptée", "to:198.51.100.2"];
    const rx = new RegExp(marks.map((m) => m.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|"), "g");
    const hl = (l) => esc(l).replace(rx, (m) => `<mark>${m}</mark>`);
    const res = R.sim.result;
    const body = (p) => {
      if (p.kind === "png") return `<div class="ppng"><img src="${res.png}" alt="PNG reçu par PC-SEC">
          <table><tr><th>Lu dans l'image</th><td>${Object.entries(res.text).map(([k, x]) => `${esc(k)} = <code>${esc(x)}</code>`).join("<br>")}</td></tr>
          <tr><th>Produite</th><td><code>${esc(res.produced)}</code></td></tr><tr><th>Consultée</th><td><code>${esc(res.consulted)}</code></td></tr>
          <tr><th>Âge</th><td><b>${sec(res.ageS)}</b> (journal de PC-SEC : ${sec(res.loggedAgeS)}), seuil de l'essai ${sec(res.thresholdS)}</td></tr></table></div>`;
      if (p.kind === "hashes") return `<table class="phash">
          ${res.copies.map((c) => `<tr><th>Copie ${esc(c.who)}<small>${esc(c.file)}</small></th><td><code>${hl(c.sha)}</code></td><td class="${c.ok ? "ok" : "ko"}">${c.ok ? "✓" : "✗"}</td></tr>`).join("")}
          ${res.refs.map((c) => `<tr><th>${esc(c.who)}<small>${esc(c.file)}</small></th><td><code>${hl(c.sha)}</code></td><td class="${c.ok ? "ok" : "ko"}">${c.ok ? "✓" : "✗"}</td></tr>`).join("")}</table>
          <p>Les trois copies sont recalculées ici depuis leurs octets, embarqués dans la visionneuse ; les trois empreintes journalisées sont recopiées des fichiers.</p>`;
      return `<pre>${p.lines.map(hl).join("\n")}</pre>`;
    };
    const items = s.proofs.map((p) => `<section><h4>${esc(p.title)}</h4>${p.why ? `<p>${esc(p.why)}</p>` : ""}${body(p)}
        <div class="pfile">Fichier : <code>${esc(p.file)}</code>${p.total ? ` · extrait, ${p.lines.length} ${p.unit || "ligne"}${p.lines.length > 1 ? "s" : ""} sur ${p.total}` : ""}</div></section>`).join("");
    box.innerHTML = `<div class="mcard" role="dialog" aria-modal="true" aria-label="Preuve de l'étape ${op.proof + 1}">
        <div class="mhead"><b>Preuve · étape ${op.proof + 1} / ${R.steps.length} · ${esc(s.title)}</b>${xbtn("proof-close", "Fermer")}</div>
        <div class="mbody"><div class="banner">Essai du ${esc(R.rec.date)}, VM ${esc(R.rec.vm)} · commit ${esc(R.rec.commit)} · extraits recopiés des preuves du dépôt.
          Compte rendu : <code>${esc(R.rec.report)}</code>. ${esc((R.meta && R.meta.note) || "Passages observés aux points de capture ; l'acheminement dans chaque équipement est déduit.")}</div>${items}</div>
        <div class="mfoot"><button data-proof="${op.proof - 1}" ${op.proof === 0 ? "disabled" : ""}>Preuve précédente</button>
          <button data-proof="${op.proof + 1}" ${op.proof === R.steps.length - 1 ? "disabled" : ""}>Preuve suivante</button></div></div>`;
    box.hidden = false;
    box.querySelector(".mbody").scrollTop = 0;
  }
  function openProof(i) { if (!op.rec) return; pause(); op.proof = Math.max(0, Math.min(op.rec.steps.length - 1, i)); renderProof(); }
  function closeProof() { op.proof = -1; renderProof(); }

  // ---------------------------------------------------------------- diagnostic replay (phase 7.1)
  // Recorded collector windows are sent, one at a time and with only the input of the contract, to the replay
  // server, which runs Diagnostician() loaded once. The answer alone drives the marks of both views
  // (SMDiagnostic.marks). The ground truth is fetched from its own route, only when the technical space shows it,
  // and is never read by highlight() or by the framing.
  const DG = window.SMDiagnostic;
  const dg = { on: false, sc: null, i: 0, data: null, server: null, out: null, inf: null, rtt: null, err: null,
               busy: false, seq: 0, truth: null,
               live: false, es: null, timer: null, etat: null, lastEv: null, liveStart: 0, ev: null, hist: [], ifOwner: null };
  const dgScen = () => (dg.data ? dg.data.scenarios.find((s) => s.id === dg.sc) : null);
  async function dgFetch(url, opt) {
    const r = await fetch(url, Object.assign({ cache: "no-store" }, opt || {}));
    if (!r.ok) throw new Error(`${url} : HTTP ${r.status}`);
    return r.json();
  }
  function diagHighlight() {
    const k = DG.marks(dg.out), related = new Set(k.related), links = new Set(k.links);
    for (const id of k.marks.keys()) if (I.get(id) && I.get(id).type !== "link") related.add(id);
    // the user's selection stays visible next to the marks; it never changes them
    if (st.sel) { const e = I.get(st.sel); if (e && e.type === "link") links.add(e.id); }
    const any = k.marks.size > 0 || !!st.sel;
    return { sel: st.sel, related, links, flows: [], showAll: st.cables, focus: any, route: any,
             diag: k.marks, unmeasured: DG.unmeasured(dg.out, dg.live ? dg.ifOwner : dg.data && dg.data.interfaces) };
  }
  async function openDiag(sc, i) {
    if (op.sim) stopPayment(false);
    if (dg.live) stopLive();
    st.parcours = null; document.body.classList.remove("routing");
    dg.on = true; dg.err = null; st.panel = "diag"; st.ctxMin = false;
    showLegendOnce();
    render();
    if (!dg.data) {
      try { [dg.data, dg.server] = await Promise.all([dgFetch(DG.API.replays), dgFetch(DG.API.state)]); }
      catch (e) { dg.err = String(e.message || e); render(); return; }
    }
    if (!dg.on || dg.live) return;
    dg.sc = (dg.data.scenarios.find((s) => s.id === sc) || dg.data.scenarios[0]).id;
    diagGo(i || 0);
  }
  function leaveDiag() { stopLive(); dg.on = false; dg.seq++; dg.out = null; dg.ev = null; dg.busy = false; if (st.panel === "diag") st.panel = null; st.ctxMin = false; }
  function closeDiag() { leaveDiag(); render(); reframe(true); }
  // The legend opens by itself once, at the first diagnostic, when the screen leaves room for it.
  function showLegendOnce() { if (!st.legendSeen && window.innerWidth >= 1400) { st.legend = true; st.legendSeen = true; } }

  // ---------------------------------------------------------------- live mode (phase 7.2)
  // The live server follows the collector of the VM, diagnoses every window when it arrives, with the same
  // Diagnostician, and pushes it here (Server-Sent Events). The browser only draws: the diagnostic output alone drives
  // the marks, as in the replay. Freshness comes from the server every second; if the server itself falls silent the
  // browser says so. A stale screen never turns healthy by itself: only a new window does. Folding the panel away
  // does not stop the stream; only an explicit "Quitter" does.
  function liveFresh() {
    if (dg.lastEv == null && Date.now() - dg.liveStart > DG.SILENT_MS) return "interrompu";
    return DG.liveFreshness(dg.etat, dg.lastEv, Date.now());
  }
  function openLive() {
    if (op.sim) stopPayment(false);
    leaveDiag();
    st.parcours = null; document.body.classList.remove("routing");
    Object.assign(dg, { on: true, live: true, etat: null, lastEv: null, liveStart: Date.now(), ev: null, hist: [], err: null, out: null });
    st.panel = "diag"; st.ctxMin = false;
    showLegendOnce();
    render(); reframe(true);
    const snapshot = (x) => {
      dg.lastEv = Date.now();
      dg.etat = x.etat; dg.hist = x.historique || []; dg.ifOwner = x.interfaces; dg.server = x.serveur; dg.clock = x.horloge;
      // a new server (restarted) may have no window yet: forget what the previous one showed
      if (x.derniere) liveWindow(x.derniere, false); else { dg.ev = null; dg.out = null; render(); }
    };
    if (/capture=1/.test(location.hash)) {            // screenshots: one read of the state, no stream
      dgFetch(DG.API.live.state).then(snapshot).catch(() => render());
      dg.timer = setInterval(() => { if (dg.live) { renderCtx(); renderChrome(); } }, 1000);
      return;
    }
    if (!/^https?:/.test(location.protocol)) { dg.timer = setInterval(() => { if (dg.live) { renderCtx(); renderChrome(); } }, 1000); return; }
    const es = new EventSource(DG.API.live.stream);
    dg.es = es;
    const seen = () => { dg.lastEv = Date.now(); };
    es.addEventListener("instantane", (m) => snapshot(JSON.parse(m.data)));
    es.addEventListener("fenetre", (m) => {
      seen(); const x = JSON.parse(m.data);
      for (const k of x.manquantes_avant) dg.hist.push({ n: k, type: "manquante" });
      dg.hist.push({ n: x.n, type: x.type_diagnostic, cause: x.diagnostic.causes.length ? x.diagnostic.causes[0].cause : null, t_fin: x.t_fin });
      dg.hist = dg.hist.slice(-40);
      liveWindow(x, true);
    });
    es.addEventListener("etat", (m) => {
      seen(); const before = liveFresh(); dg.etat = JSON.parse(m.data);
      if (liveFresh() !== before) render(); else { renderCtx(); renderChrome(); }
    });
    dg.timer = setInterval(() => { if (dg.live) { renderCtx(); renderChrome(); } }, 1000);
  }
  function stopLive() {
    if (dg.es) dg.es.close();
    if (dg.timer) clearInterval(dg.timer);
    dg.es = null; dg.timer = null; dg.live = false;
  }
  function liveWindow(ev, fresh) {
    const key = (d) => (d ? [...DG.marks(d).marks.keys()].join() : "");
    const before = key(dg.out);
    dg.ev = ev; dg.out = ev.diagnostic; dg.inf = ev.inference_ms; dg.rtt = null;
    render();
    if (key(dg.out) !== before) frameDiag(true);
    if (!fresh || /capture=1/.test(location.hash)) return;           // screenshots (headless, virtual clock) do not report
    // once the window is drawn, tell the server when (delay from the close of the window to the browser update)
    const post = (t) => fetch(DG.API.live.shown, { method: "POST", headers: { "Content-Type": "application/json" },
                                                   body: JSON.stringify({ n: ev.n, t_affiche: t / 1000 }) }).catch(() => {});
    if (document.hidden) post(Date.now()); else requestAnimationFrame(() => post(Date.now()));
  }
  const hhmmss = (t) => new Date(t * 1000).toLocaleTimeString("fr-FR");
  const WAIT_STEPS = ["Connexion au serveur direct", "Collecteur de la VM lancé, réseau émulé en cours de montage", "Première fenêtre de 16 s fermée et diagnostiquée"];
  function renderLivePanel() {
    const f = liveFresh(), F = DG.FRESH[f], ev = dg.ev, kind = DG.kind(dg.out), now = Date.now() / 1000;
    const stale = f !== "a_jour";
    document.body.dataset.flux = f;
    const age = ev ? DG.ago(now - ev.t_fin) : "";
    const head = phd("pulse", "Diagnostic IA", "Direct · VM SmartMall", minbtn + xbtn("quit-live", "Quitter le direct"));
    const fresh = `<div class="fresh ${f}"><i></i><span><b>${esc(cap(F.tag))}</b>${ev ? ` · fenêtre n° ${ev.n} fermée à ${hhmmss(ev.t_fin)} (${age})` : ""}</span></div>`;
    if (!ev) {
      const none = dg.lastEv == null && f === "interrompu";
      if (none) {
        const served = /^https?:/.test(location.protocol);
        return head + fresh + `<div class="status absent"><div class="si">!</div><div><b>Serveur direct non joint</b>
          <span>Le direct a besoin du serveur local qui suit le collecteur de la VM :</span>
          <small><code>python scripts/live_server_7_2.py --vm &lt;utilisateur@vm&gt; --cle &lt;clé SSH&gt; --deployer --demarrer</code></small>
          <small>puis ouvrir <code>http://127.0.0.1:8767/#direct</code>.</small></div></div>` +
          (served ? `<div class="pfoot"><button data-dock="replay">${icon("history")}Ouvrir le rejeu</button></div>` : "");
      }
      const el = Math.round((Date.now() - dg.liveStart) / 1000), k = dg.lastEv == null ? 0 : 1;
      return head + fresh + `<div class="status wait"><div class="si">${icon("history")}</div><div><b>En attente de la première fenêtre</b>
        <span>Au démarrage, la première fenêtre arrive en général après 40 à 55 s. Depuis ${el} s.</span>
        <ol>${WAIT_STEPS.map((t, i) => `<li class="${i < k ? "done" : ""}">${t}</li>`).join("")}</ol></div></div>` +
        (f === "interrompu" ? `<div class="stalebox off">Plus rien ne parvient du collecteur de la VM.</div>` : "") + diagHistory();
    }
    const staleNote = stale ? `<div class="stalebox ${f === "interrompu" ? "off" : ""}">Fenêtre n° ${ev.n}, fermée ${age} : dernier état connu, plus garanti. Il ne sera remplacé que par une nouvelle fenêtre valide.</div>` : "";
    return head + fresh + staleNote + `<div class="${stale ? "dold" : ""}">` + diagCard(kind, stale) + diagHyp() + `</div>` +
      diagDetails(true) + `<div class="pfoot"><button data-act="tech">${icon("flask")}Détails techniques</button></div>`;
  }
  // Level 3 timings of the live window, for the technical space.
  function diagLiveTimes() {
    const ev = dg.ev;
    if (!ev) return "";
    const s = (x) => DG.num(x, 2);
    return `<tr><th>Fenêtre</th><td>n° ${ev.n} · fermée à ${hhmmss(ev.t_fin)}</td></tr>
      <tr><th>Fermeture → publication par la VM</th><td>${s(ev.t_publie - ev.t_fin)} s</td></tr>
      <tr><th>Publication → réception</th><td>${s(ev.t_recu - ev.t_publie)} s</td></tr>
      <tr><th>Inférence</th><td>${DG.num(ev.inference_ms, 1)} ms</td></tr>
      ${dg.clock ? `<tr><th>Horloges VM − poste</th><td>${DG.num(dg.clock.decalage_vm_moins_local_s, 3)} s (± ${DG.num((dg.clock.incertitude_s || 0) * 1000, 1)} ms), déjà corrigé</td></tr>` : ""}`;
  }
  async function diagGo(i) {
    const s = dgScen();
    if (!s) return;
    dg.i = Math.max(0, Math.min(s.etapes.length - 1, i));
    const step = s.etapes[dg.i], seq = ++dg.seq;
    dg.busy = true; dg.out = null; dg.err = null;
    render();
    const t0 = performance.now();
    try {
      const r = await dgFetch(DG.API.diagnose, { method: "POST", headers: { "Content-Type": "application/json" },
                                                  body: JSON.stringify(step.entree) });
      if (seq !== dg.seq) return;                       // a later window was asked meanwhile
      dg.out = r.diagnostic; dg.inf = r.inference_ms; dg.rtt = performance.now() - t0;
      dg.server = await dgFetch(DG.API.state).catch(() => dg.server);
    } catch (e) { if (seq === dg.seq) dg.err = String(e.message || e); }
    if (seq !== dg.seq) return;
    dg.busy = false;
    render(); frameDiag(true);
    if (!$("#tech").hidden) renderTech();
  }
  // Frame the marked targets with room around them (the 3D view keeps the building readable around a cause).
  function roomy(rect) {
    if (!rect) return rect;
    let [x0, y0, x1, y1] = rect;
    if (x1 - x0 < 30) { const c = (x0 + x1) / 2; x0 = c - 15; x1 = c + 15; }
    if (y1 - y0 < 22) { const c = (y0 + y1) / 2; y0 = c - 11; y1 = c + 11; }
    return [x0, y0, x1, y1];
  }
  function frameDiag(animate) {
    const ids = DG.frame(dg.out), rect = roomy(DG.worldRect(ids));
    if (ids.length) { NET.frameIds(ids, st.mode === "duo", 30); if (st.mode !== "2d") M.zoomRect(rect, animate); }
    else { NET.reset(); if (st.mode !== "2d") M.zoomTo("all", animate); }
  }
  function renderReplayPanel() {
    const head = phd("history", "Diagnostic IA", "Rejeu de fenêtres enregistrées", minbtn + xbtn("quit-replay", "Quitter le rejeu"));
    if (dg.err && !dg.data) return head + `<div class="status absent"><div class="si">!</div><div><b>Serveur de diagnostic non joint</b>
        <span>Le rejeu a besoin du serveur local qui charge le modèle :</span><small><code>python scripts/replay_server_7_1.py</code></small>
        <small>puis ouvrir <code>http://127.0.0.1:8767/</code>.</small></div></div><div class="pfoot"><button data-act="retry">Réessayer</button></div>`;
    const s = dgScen();
    if (!s) return head + `<div class="status busy"><div class="si">…</div><div><b>Chargement des scénarios</b></div></div>`;
    const opts = dg.data.scenarios.map((x) => `<option value="${x.id}" ${x.id === dg.sc ? "selected" : ""}>${esc(DG.scenarioName(x))}</option>`).join("");
    const wins = s.etapes.map((q, j) => `<button class="${j === dg.i ? "cur" : ""}" data-dg-step="${j}" aria-label="Fenêtre ${j + 1}">${j + 1}</button>`).join("");
    return head + `<select id="dg-scen" aria-label="Scénario" style="width:100%">${opts}</select>
      <div class="timeline"><button class="iconbtn" data-dg-move="-1" aria-label="Fenêtre précédente" ${dg.i === 0 ? "disabled" : ""}><svg style="transform:rotate(180deg)"><use href="#i-chev"/></svg></button>
        <div class="wins">${wins}</div>
        <button class="iconbtn" data-dg-move="1" aria-label="Fenêtre suivante" ${dg.i === s.etapes.length - 1 ? "disabled" : ""}>${icon("chev")}</button></div>` +
      diagCard(DG.kind(dg.out)) + diagHyp() + diagDetails(false) +
      `<div class="pfoot"><button data-act="tech">${icon("flask")}Détails techniques</button></div>`;
  }
  function problems(list) { return `<ul>${list.map((p) => `<li>${esc(p.message)}</li>`).join("")}</ul>`; }
  function diagCard(kind, stale) {
    if (dg.busy) return `<div class="status busy"><div class="si">…</div><div><b>Analyse de la fenêtre…</b></div></div>`;
    if (dg.err) return `<div class="status absent"><div class="si">!</div><div><b>Échec de l'appel au diagnostic</b><small>${esc(dg.err)}</small></div></div><div class="pfoot"><button data-act="retry">Réessayer</button></div>`;
    const o = dg.out, where = dg.live && dg.ev ? `Fenêtre n° ${dg.ev.n} · ${hhmmss(dg.ev.t_fin)}` : dgScen() ? `Fenêtre enregistrée ${dg.i + 1} / ${dgScen().etapes.length}` : "";
    const ok = `<svg><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>`, warn = `<svg><path d="M12 7v6 M12 16.8h.01"/></svg>`;
    if (kind === "sain") return `<div class="status ok${stale ? " stale" : ""}"><div class="si">${ok}</div><div><b>${stale ? "Dernier état connu : pas d'alerte" : "Aucune panne détectée"}</b>
        <span>dans la fenêtre analysée, sur les mesures disponibles.</span><small>${where}</small></div></div>`;
    if (kind === "insuffisante") return `<div class="status short"><div class="si">?</div><div><b>Diagnostic impossible : mesures insuffisantes</b>
        <span>Le modèle ne se prononce pas. Cela ne signifie pas l'absence de panne.</span>${problems(o.problemes)}<small>${where}</small></div></div>`;
    if (kind === "invalide") return `<div class="status bad"><div class="si">!</div><div><b>Diagnostic impossible : entrée invalide</b>${problems(o.problemes)}<small>${where}</small></div></div>`;
    const grp = kind === "paire" ? `<div class="pair"><small>Deux hypothèses indiscernables</small><b>${esc(DG.groupText(o))}</b>
        <span>L'une ou l'autre, pas les deux à la fois : les mesures ne les séparent pas. Vérifier les deux sur place.</span></div>` : "";
    return `<div class="status alert${stale ? " stale" : ""}"><div class="si">${warn}</div><div><b>${stale ? "Dernier état connu : alerte" : "Incident détecté"}</b>
        <span>Le détecteur dépasse son seuil.</span><small>${where}</small></div></div>${grp}`;
  }
  function diagHyp() {
    const H = DG.hypotheses(dg.out);
    if (!H.length) return "";
    const count = {}; H.forEach((h) => { count[h.target] = (count[h.target] || 0) + 1; });
    const li = H.map((h) => `<li class="r${h.inGroup ? 1 : h.rank}${h.inGroup ? " grp" : ""}" data-dg-goto="${h.target}" tabindex="0">
        <i>${h.rank}</i><div><b>${esc(h.text)}</b><small><code>${esc(h.target)}</code> · ${esc(DG.familyText(h.family))}${h.inGroup ? " · paire indiscernable" : ""}</small></div>
        <span class="go">${icon("chev")}</span></li>`).join("");
    const multi = Object.entries(count).filter(([, n]) => n > 1).map(([t]) => t);
    return `<h3>Hypothèses de panne</h3><ol class="hyp">${li}</ol>` +
      (multi.length ? `<p class="note">${multi.map(esc).join(", ")} : plusieurs mécanismes de panne possibles pour le même équipement (rangs ${H.filter((h) => multi.includes(h.target)).map((h) => h.rank).join(" et ")}), marqué « ${H.filter((h) => multi.includes(h.target)).map((h) => h.rank).join("·")} » sur les vues.</p>` : "");
  }
  // Level 2: scores, unavailable measures, history of the live windows.
  function diagDetails(live) {
    if (dg.busy || !dg.out) return live ? diagHistory() : "";
    const o = dg.out, H = DG.hypotheses(o);
    const scores = H.length ? `<details class="more"><summary>Scores du modèle</summary>
        <table class="scores"><tr><th>Hypothèse</th><th style="text-align:right">Score</th></tr>${H.map((h) => `<tr><td>${h.rank}. ${esc(h.text)}</td><td class="n">${DG.num(h.score, 4)}</td></tr>`).join("")}</table>
        <p class="note">Chaque cause est notée à part par le modèle : les scores servent au classement, ne somment pas à 1 et ne sont pas des probabilités.
        Détecteur : ${esc(DG.detectionText(o))} (indicateur de détection, pas une probabilité).</p></details>` : "";
    const u = o.mesures_indisponibles, SRC = DG.SOURCES, rows = [];
    if (u.sources.length) rows.push(["Usages", `<div class="chips">${u.sources.map((x) => `<span class="chipm" title="${esc(SRC[x] || "")}">${esc(SRC[x] || x)}</span>`).join("")}</div>`]);
    if (u.equipements.length) rows.push(["Équipements", `<div class="chips">${u.equipements.map((x) => `<span class="chipm eq">${esc(x)}</span>`).join("")}</div>`]);
    if (u.interfaces.length) rows.push(["Interfaces", u.interfaces.length > 8 ? `toutes sans compteur (${u.interfaces.length} / 42)` : `<div class="chips">${u.interfaces.map((x) => `<span class="chipm">${esc(x)}</span>`).join("")}</div>`]);
    if (u.nat.length) rows.push(["NAT", `<div class="chips">${u.nat.map((x) => `<span class="chipm">${esc(x)}</span>`).join("")}</div>`]);
    if (u.acl.length) rows.push(["ACL", `<div class="chips">${u.acl.map((x) => `<span class="chipm">${esc(x)}</span>`).join("")}</div>`]);
    const n = u.sources.length + u.equipements.length + u.interfaces.length + u.nat.length + u.acl.length;
    const unav = `<details class="more"><summary>Mesures indisponibles${n ? ` (${n})` : " : aucune"}</summary>` +
      (rows.length ? `<dl class="unav">${rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl>` : `<p class="note">Toutes les mesures du collecteur sont disponibles dans cette fenêtre.</p>`) +
      `<p class="note">Les équipements de la conception qui ne sont pas émulés (en pointillés) ne sont jamais mesurés.</p></details>`;
    return scores + unav + (live ? diagHistory() : "");
  }
  function diagHistory() {
    if (!dg.hist.length) return "";
    const ev = dg.ev;
    return `<details class="more" open><summary>Historique des fenêtres</summary><div class="hist">${dg.hist.slice(-16).map((h) =>
      `<i class="h-${h.type}${ev && h.n === ev.n ? " cur" : ""}" title="n° ${h.n} · ${DG.HIST[h.type] || h.type}${h.cause ? " · " + esc(h.cause) : ""}">${h.n}</i>`).join("")}</div></details>`;
  }

  // ---------------------------------------------------------------- technical space (level 3)
  const tech = { tab: "modele" };
  async function openTech(tab) {
    if (tab) tech.tab = tab;
    if (tech.tab === "verite" && dg.on && !dg.live && !dg.truth) {
      try { dg.truth = await dgFetch(DG.API.truth); } catch (e) { dg.truth = { erreur: String(e.message || e) }; }
    }
    renderTech(); $("#tech").hidden = false;
  }
  function closeTech() { $("#tech").hidden = true; }
  const PHASE = { w01: "avant la panne", w02: "pendant la panne", w03: "après le rétablissement" };
  const LABEL = { sain: "réseau sain", panne: "panne en cours", retabli: "panne levée, réseau rétabli" };
  function renderTech() {
    const tabs = [["modele", "Modèle"], ["fenetre", "Fenêtre"], ["verite", "Vérité terrain"], ["perimetre", "Périmètre"]];
    let body = "";
    const m = dg.server && dg.server.modele;
    if (tech.tab === "modele") {
      body = m ? `<table><tr><th>Modèle</th><td><b>${esc(m.version)}</b>, figé au commit <code>${esc(m.gel)}</code></td></tr>
        ${dg.out && dg.out.modele ? `<tr><th>Manifeste</th><td><code>${esc(dg.out.modele.manifeste_sha256)}</code></td></tr>` : ""}
        <tr><th>Seuil de détection</th><td>${DG.num(m.seuil_detection, 6)}</td></tr>
        <tr><th>Paires indiscernables</th><td>${m.paires_indiscernables}</td></tr>
        <tr><th>Contrat</th><td><code>${esc(DG.CONTRACT)}</code></td></tr>
        ${dg.server.chargement_modele_s != null ? `<tr><th>Chargement</th><td>une fois, en ${DG.num(dg.server.chargement_modele_s, 2)} s, par le serveur local</td></tr>` : ""}
        ${dg.server.inferences ? `<tr><th>Inférences</th><td>médiane ${DG.num(dg.server.inferences.mediane_ms, 1)} ms sur ${dg.server.inferences.n} appels</td></tr>` : ""}
        <tr><th>Évaluation</th><td>tests A et B mesurés une fois en phase 6.3 : <code>docs/enterprise_study/MODELS_6_3.md</code></td></tr></table>`
        : `<p class="muted">Ouvrir le rejeu ou le direct pour interroger le serveur du modèle.</p>`;
    } else if (tech.tab === "fenetre") {
      const o = dg.out;
      body = !o ? `<p class="muted">Aucune fenêtre diagnostiquée.</p>` : `<table>
        <tr><th>Statut</th><td><code>${esc(o.statut)}</code></td></tr>
        <tr><th>Détecteur</th><td>${esc(DG.detectionText(o))}</td></tr>
        ${o.detection && o.detection.nature_du_score ? `<tr><th>Nature du score</th><td>${esc(o.detection.nature_du_score)}</td></tr>` : ""}
        ${o.causes.map((c) => `<tr><th>Rang ${c.rang} · <code>${esc(c.cause)}</code></th><td>score du modèle ${DG.num(c.score_modele, 4)}</td></tr>`).join("")}
        ${o.groupe_accepte ? `<tr><th>Groupe accepté</th><td>${o.groupe_accepte.causes.map((x) => `<code>${esc(x)}</code>`).join(" ou ")} · ${esc(o.groupe_accepte.motif)}</td></tr>` : ""}
        ${dg.live ? diagLiveTimes() : dg.inf != null ? `<tr><th>Inférence</th><td>${DG.num(dg.inf, 1)} ms dans le serveur${dg.rtt >= dg.inf ? `, aller-retour ${DG.num(dg.rtt, 1)} ms` : ""}</td></tr>` : ""}</table>`;
    } else if (tech.tab === "verite") {
      if (!dg.on || dg.live) body = `<p class="muted">La vérité terrain n'existe que pour les fenêtres enregistrées du rejeu.</p>`;
      else if (!dg.truth) body = `<p class="muted">Chargement…</p>`;
      else if (dg.truth.erreur) body = `<p>${esc(dg.truth.erreur)}</p>`;
      else {
        const s = dgScen(), t = s && dg.truth.etapes[`${s.id}/${s.etapes[dg.i].id}`];
        let rank = "";
        if (t && t.scenario && dg.out && dg.out.causes) {
          const c = dg.out.causes.find((x) => x.cause === t.scenario);
          rank = c ? `rang ${c.rang} dans le classement du modèle` : (DG.kind(dg.out) === "sain" ? "non détectée" : "hors des trois premières");
        }
        body = !t ? "" : `<div class="banner">Hors inférence · lue sur sa propre route, jamais envoyée au modèle, ne pilote pas le surlignage.</div><table>
          <tr><th>Moment</th><td>${esc(PHASE[t.fenetre_du_pilote] || t.fenetre_du_pilote)} · ${esc(LABEL[t.etiquette] || t.etiquette)}</td></tr>
          <tr><th>Panne injectée</th><td>${t.scenario ? `<code>${esc(t.scenario)}</code>${rank ? ` · ${esc(rank)}` : ""}` : "aucune dans cette fenêtre"}</td></tr>
          <tr><th>Essai</th><td><code>${esc(t.essai_plan)}</code> · test ${esc(t.test)}</td></tr>
          ${t.modification ? `<tr><th>Modification</th><td>${esc(t.modification)}</td></tr>` : ""}</table>`;
      }
    } else {
      const notEmu = I.NODES.filter((n) => !PER.emulated(n.id)).map((n) => n.id);
      body = `<table><tr><th>Source</th><td><code>${esc(PER.source || "")}</code></td></tr>
        <tr><th>Émulés (${PER.noeuds.length} + ${PER.locaux.length} objets locaux)</th><td>${PER.noeuds.concat(PER.locaux).map((x) => `<code>${esc(x)}</code>`).join(", ")}</td></tr>
        <tr><th>Liens émulés (${PER.liens.length})</th><td>${PER.liens.map((x) => `<code>${esc(x)}</code>`).join(", ")}</td></tr>
        <tr><th>Conception seulement (${notEmu.length})</th><td>${notEmu.map((x) => `<code>${esc(x)}</code>`).join(", ")}</td></tr>
        ${PER.hors_inventaire && PER.hors_inventaire.length ? `<tr><th>Clients de test de la VM</th><td>${PER.hors_inventaire.map((x) => `<code>${esc(x)}</code>`).join(", ")} (hors inventaire)</td></tr>` : ""}</table>
        <p class="note">Attribut de présentation seulement : il n'entre ni dans le diagnostic ni dans le classement des causes.</p>`;
    }
    $("#tech").innerHTML = `<div class="mcard" role="dialog" aria-modal="true" aria-label="Espace technique">
      <div class="mhead"><b>Espace technique <small>· évaluation et traçabilité</small></b>${xbtn("tech-close", "Fermer")}</div>
      <div class="mtabs">${tabs.map(([id, n]) => `<button data-tab="${id}" class="${tech.tab === id ? "on" : ""}">${n}</button>`).join("")}</div>
      <div class="mbody">${body}</div></div>`;
  }
  function renderHelp() {
    $("#help").innerHTML = `<div class="mcard narrow" role="dialog" aria-modal="true" aria-label="Aide">
      <div class="mhead"><b>Aide</b>${xbtn("help-close", "Fermer")}</div><div class="mbody">
      <div class="keys"><span><kbd>1</kbd> <kbd>2</kbd> <kbd>3</kbd></span><span>Bâtiment 3D, réseau 2D, vue combinée</span>
        <span><kbd>Molette</kbd> · glisser</span><span>Zoomer, déplacer la vue</span>
        <span><kbd>Échap</kbd></span><span>Fermer la fiche ou le panneau, puis recentrer</span>
        <span><kbd>C</kbd></span><span>Afficher ou masquer toutes les connexions</span>
        <span><kbd>L</kbd></span><span>Diagnostic IA en direct (ouvrir ou quitter)</span>
        <span><kbd>D</kbd></span><span>Rejeu de fenêtres enregistrées (ouvrir ou quitter)</span>
        <span><kbd>←</kbd> <kbd>→</kbd></span><span>Fenêtre précédente ou suivante, étape d'un trajet</span>
        <span><kbd>Espace</kbd></span><span>Lecture ou pause d'un service</span>
        <span><kbd>V</kbd></span><span>Vérité terrain du rejeu (espace technique)</span>
        <span><kbd>?</kbd></span><span>Cette aide</span></div>
      <p class="note">Les éléments en pointillés appartiennent à la conception seulement : ils ne sont pas émulés dans la VM et ne sont jamais observés.
      Un équipement non marqué par le diagnostic n'est pas déclaré sain : seule la fenêtre analysée est jugée, sur les mesures disponibles.</p></div></div>`;
  }

  // ---------------------------------------------------------------- actions
  function select(id, opts) {
    opts = opts || {};
    if (op.sim && id !== opOwner()) stopPayment(false);
    st.sel = id;
    if (!opts.keepRoute && st.parcours) { st.parcours = null; document.body.classList.remove("routing"); if (st.panel === "route") st.panel = "services"; }
    // During a diagnostic the selection only adds the equipment card: the marks, the stream and the framing stay.
    if (id && !dg.on && st.mode !== "2d" && opts.zoom !== false) {
      const e = I.get(id);
      const target = e.type === "link" ? M.viewForDevice(e.a === "DSW-1" || e.a === "DSW-2" ? e.b : e.a) : M.viewForDevice(id);
      st.zoom = target; M.zoomTo(target, true);
    }
    if (!dg.on) frame2d(); else if (id && st.mode !== "3d") NET.center(e2node(id));
    render();
    if (dg.on && id) requestAnimationFrame(() => $("#info").scrollIntoView({ block: "nearest", behavior: "smooth" }));
  }
  function frame2d() {
    if (dg.on) { frameDiag(false); return; }
    if (op.sim) { NET.frameIds(opNodes(), st.mode === "duo", 90, 140, 0.4); return; }
    const s = curStep();
    if (s) { const h = highlight(); NET.frameIds([...s.focus, ...h.related], st.mode === "duo"); return; }
    if (st.mode === "duo" && st.sel) NET.focus(e2node(st.sel));
    else { NET.reset(); if (st.sel) NET.center(e2node(st.sel)); }
  }
  function e2node(id) { const e = I.get(id); return e && e.type === "link" ? e.a : id; }

  function startRoute(pid) {
    if (op.sim) stopPayment(false);
    if (dg.on) leaveDiag();
    st.parcours = pid; st.physical = true; st.functional = true; st.panel = "route";
    goStep(0, true);
  }
  function goStep(i, animate) {
    const p = route();
    st.step = Math.max(0, Math.min(p.steps.length - 1, i));
    const s = p.steps[st.step];
    st.sel = s.sel; st.zoom = p.view;
    if (st.mode !== "2d") M.zoomRect(s.view, animate !== false);
    render();
    frame2d();
  }
  function endRoute() { st.parcours = null; document.body.classList.remove("routing"); st.panel = "services"; render(); reframe(true); }
  function goGeneral() {
    if (op.sim) stopPayment(false);
    if (st.parcours) { st.parcours = null; document.body.classList.remove("routing"); if (st.panel === "route") st.panel = null; }
    st.sel = null; st.zoom = "all";
    if (dg.on) { render(); frameDiag(true); return; }
    M.zoomTo("all", true); NET.reset(); render();
  }
  function setMode(m) {
    if (m !== "2d" && st.mode === "2d" && st.sel && !st.parcours) st.zoom = M.viewForDevice(e2node(st.sel));
    st.mode = m; document.body.dataset.mode = m;
    requestAnimationFrame(() => { reframe(false); render(); });
  }
  function reframe(animate) {
    if (dg.on) { frameDiag(!!animate); return; }
    const s = curStep();
    if (op.sim) M.zoomRect(opView(), !!animate); else if (s) M.zoomRect(s.view, !!animate); else M.zoomTo(st.zoom, !!animate);
    frame2d();
  }
  function togglePanel(name) { st.panel = st.panel === name ? null : name; if (name !== "diag") st.ctxMin = dg.on; render(); }
  function dockAction(name) {
    if (name === "live") { if (dg.on && dg.live) { st.ctxMin = st.panel === "diag" ? !st.ctxMin : false; st.panel = "diag"; render(); } else openLive(); return; }
    if (name === "replay") { if (dg.on && !dg.live) { st.ctxMin = st.panel === "diag" ? !st.ctxMin : false; st.panel = "diag"; render(); } else openDiag(dg.sc || "parcours", 0); return; }
    if (name === "services" && (st.panel === "route" || st.panel === "op")) { st.panel = "services"; render(); return; }
    togglePanel(name);
  }

  // ---------------------------------------------------------------- search: identifiers and names, with feedback
  const norm = (s) => String(s).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const INDEX = [...I.NODES, ...I.LOCALS].map((n) => ({ id: n.id, name: n.label, key: norm(n.id + " " + n.label + " " + (n.func || "")) }))
    .concat(I.allLinks().map((l) => ({ id: l.id, name: `${I.LINK_LABEL[l.kind]} ${l.a} – ${l.b}`, key: norm(l.id + " " + I.LINK_LABEL[l.kind] + " " + l.a + " " + l.b) })));
  const srch = { list: [], cur: 0 };
  function searchFor(q) {
    const t = norm(q.trim());
    if (!t) return [];
    const words = t.split(/\s+/);
    return INDEX.map((x) => ({ x, s: norm(x.id) === t ? 0 : norm(x.id).startsWith(t) ? 1 : words.every((w) => x.key.includes(w)) ? 2 : 9 }))
      .filter((r) => r.s < 9).sort((a, b) => a.s - b.s || a.x.id.localeCompare(b.x.id)).slice(0, 8).map((r) => r.x);
  }
  function renderResults() {
    const ul = $("#results"), q = $("#search").value.trim();
    if (!q) { ul.hidden = true; return; }
    srch.list = searchFor(q); srch.cur = Math.min(srch.cur, Math.max(0, srch.list.length - 1));
    ul.innerHTML = srch.list.length ? srch.list.map((x, i) => `<li role="option" data-pick="${x.id}" class="${i === srch.cur ? "cur" : ""}"><b>${esc(x.id)}</b><span>${esc(x.name)}</span></li>`).join("")
      : `<li class="none">Aucun équipement ni lien ne correspond à « ${esc(q)} »</li>`;
    ul.hidden = false;
  }
  function pick(id) { $("#search").value = ""; $("#results").hidden = true; $("#search").blur(); select(id); }

  // ---------------------------------------------------------------- URL hash (shareable, survives reload)
  let writing = false;
  function writeHash() {
    const q = new URLSearchParams();
    q.set("vue", st.mode);
    if (st.sel) q.set("sel", st.sel);
    if (st.parcours) { q.set("parcours", st.parcours); q.set("etape", String(st.step + 1)); }
    if (st.zoom !== "all" && !st.parcours && !dg.on) q.set("zone", st.zoom);
    if (st.cables) q.set("cables", "1");
    if (dg.on && dg.live) { q.set("direct", "1"); if (/capture=1/.test(location.hash)) q.set("capture", "1"); }
    else if (dg.on) { q.set("diag", dg.sc || "parcours"); q.set("fen", String(dg.i + 1)); }
    if (st.panel && st.panel !== "diag" && st.panel !== "route" && st.panel !== "op") q.set("panneau", st.panel);
    const h = "#" + q.toString();
    if (location.hash !== h) { writing = true; history.replaceState(null, "", h); writing = false; }
  }
  function readHash() {
    const q = new URLSearchParams(location.hash.slice(1));
    st.mode = ["3d", "2d", "duo"].includes(q.get("vue")) ? q.get("vue") : "3d";
    st.cables = q.get("cables") === "1";
    st.diag = q.get("diag") ? [q.get("diag"), Math.max(0, (Number(q.get("fen")) || 1) - 1)] : null;
    st.live = q.has("direct");
    st.panelReq = ["infra", "services"].includes(q.get("panneau")) ? q.get("panneau") : null;
    const pr = q.get("parcours");
    if (pr && I.PARCOURS.some((p) => p.id === pr)) {
      const p = I.PARCOURS.find((x) => x.id === pr);
      st.parcours = pr; st.zoom = p.view; st.panel = "route";
      st.step = Math.max(0, Math.min(p.steps.length - 1, (Number(q.get("etape")) || 1) - 1));
      st.sel = p.steps[st.step].sel;
    } else {
      st.parcours = null;
      st.sel = q.get("sel") && I.get(q.get("sel")) ? q.get("sel") : null;
      st.zoom = I.VIEWS.some((v) => v.id === q.get("zone")) ? q.get("zone") : (st.sel ? M.viewForDevice(e2node(st.sel)) : "all");
    }
  }

  // ---------------------------------------------------------------- wiring
  function buildChrome() {
    const dest = I.VIEWS.filter((v) => !v.route);
    $("#goto").innerHTML = `<option value="" disabled>Aller à…</option>` + dest.map((v) => `<option value="${v.id}">${esc(v.name)}</option>`).join("");
    renderHelp();
  }
  function goZone(v) {
    if (st.parcours) endRoute();
    st.zoom = v; if (st.mode === "2d") setMode("3d");
    M.zoomTo(v, true); render();
  }
  function zoomBy(f) { if (st.mode !== "2d") M.zoomBy(f); if (st.mode !== "3d") NET.zoomBy(f); }

  function onClick(ev) {
    if (ev.target.classList && ev.target.classList.contains("modal")) { ev.target.id === "proof" ? closeProof() : (ev.target.hidden = true); return; }
    const t = ev.target.closest("button, [data-goto], [data-step], [data-dg-goto], [data-pick]");
    if (!t) { if (!ev.target.closest(".searchbox")) $("#results").hidden = true; return; }
    const d = t.dataset;
    if (d.pick) { pick(d.pick); return; }
    if (d.quit) { if (d.quit === "op") stopPayment(false); else if (d.quit === "route") endRoute(); else closeDiag(); return; }
    if (d.dock) { dockAction(d.dock); return; }
    if (d.act) {
      const a = d.act;
      if (a === "close") { st.panel = null; render(); }
      else if (a === "min") { st.ctxMin = true; render(); }
      else if (a === "quit-live" || a === "quit-replay") closeDiag();
      else if (a === "desel") { st.sel = null; render(); if (!dg.on) frame2d(); }
      else if (a === "close-route") endRoute();
      else if (a === "close-op") stopPayment();
      else if (a === "services") { st.panel = "services"; st.ctxMin = dg.on; render(); }
      else if (a === "legend") { st.legend = !st.legend; render(); }
      else if (a === "cables") { st.cables = !st.cables; render(); }
      else if (a === "tech") openTech();
      else if (a === "tech-close") closeTech();
      else if (a === "help-close") $("#help").hidden = true;
      else if (a === "proof-close") closeProof();
      else if (a === "retry") { dg.err = null; openDiag(dg.sc || "parcours", dg.i); }
      return;
    }
    if (d.op) {
      const a = d.op;
      if (a === "start") startPayment(); else if (a === "rec") startRecorded(); else if (a === "cam") startCamera(); else if (a === "park") startParking();
      else if (a === "toggle") op.playing ? pause() : play(); else if (a === "next") opNext(); else if (a === "replay") opReplay();
      return;
    }
    if (d.route) { st.parcours === d.route ? endRoute() : startRoute(d.route); return; }
    if (d.tab) { openTech(d.tab); return; }
    if (t.id === "help-open") { $("#help").hidden = false; return; }
    if (t.id === "tech-open") { openTech(); return; }
    if (t.id === "zoom-in") { zoomBy(1 / 1.3); return; }
    if (t.id === "zoom-out") { zoomBy(1.3); return; }
    if (t.id === "tg-legend") { st.legend = !st.legend; st.legendSeen = true; render(); return; }
    if (d.dgStep) { diagGo(Number(d.dgStep)); return; }
    if (d.dgMove) { diagGo(dg.i + Number(d.dgMove)); return; }
    if (d.dgGoto) { ev.preventDefault(); focusCause(d.dgGoto); return; }
    if (d.pace) { setPace(d.pace); return; }
    if (d.rstep) { opGoStep(Number(d.rstep)); return; }
    if (d.proof) { openProof(Number(d.proof)); return; }
    if (d.goto) { ev.preventDefault(); select(d.goto); return; }
    if (d.mode) { setMode(d.mode); return; }
    if (d.zoom) { goZone(d.zoom); return; }
    if (d.tg) { st[d.tg] = !st[d.tg]; render(); return; }
    if (d.stepMove) { goStep(st.step + Number(d.stepMove)); return; }
    if (d.step) { goStep(Number(d.step)); return; }
    if (t.id === "home") { goGeneral(); return; }
    if (t.id === "tg-cables") { st.cables = !st.cables; render(); return; }
  }
  // Frame one cause of the list in both views and open its card, without leaving the diagnostic.
  function focusCause(id) {
    const ids = DG.frame({ ...dg.out, causes: dg.out.causes.filter((c) => c.cible === id), groupe_accepte: null });
    NET.frameIds(ids, st.mode === "duo", 30); if (st.mode !== "2d") M.zoomRect(roomy(DG.worldRect(ids)), true);
    st.sel = id; render();
  }

  function bindSplitter() {
    const sp = $(".splitter"), views = $(".views");
    let drag = false;
    const set = (pct) => { pct = Math.max(25, Math.min(75, pct)); document.body.style.setProperty("--split", pct + "%"); };
    sp.addEventListener("pointerdown", (e) => { drag = true; sp.classList.add("drag"); sp.setPointerCapture(e.pointerId); });
    sp.addEventListener("pointermove", (e) => { if (!drag) return; const r = views.getBoundingClientRect(); set((e.clientX - r.left) / r.width * 100); });
    sp.addEventListener("pointerup", () => { drag = false; sp.classList.remove("drag"); });
    sp.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      const cur = parseFloat(getComputedStyle(document.body).getPropertyValue("--split")) || 52;
      set(cur + (e.key === "ArrowRight" ? 4 : -4)); e.preventDefault();
    });
  }

  function start() {
    buildChrome();
    readHash();
    if (st.panelReq) st.panel = st.panelReq;
    document.body.dataset.mode = st.mode;
    M.init($("#mall"), {
      onSelect: (id) => select(id, { zoom: false }),
      onArea: (a) => { if (dg.on) return; const v = M.viewForArea(a); if (v !== st.zoom) { st.zoom = v; M.zoomTo(v, true); writeHash(); } },
    });
    NET.init($("#net"), { onSelect: (id) => select(id) });
    bindSplitter();
    render();
    if (st.parcours) goStep(st.step, false); else { M.zoomTo(st.zoom, false); frame2d(); }
    if (st.live) openLive(); else if (st.diag) openDiag(st.diag[0], st.diag[1]);
    document.addEventListener("click", onClick);
    document.addEventListener("change", (ev) => {
      if (ev.target.id === "goto" && ev.target.value) { goZone(ev.target.value); ev.target.blur(); }
      if (ev.target.id === "dg-scen") { dg.sc = ev.target.value; diagGo(0); }
    });
    const sx = $("#search");
    sx.addEventListener("input", () => { srch.cur = 0; renderResults(); });
    sx.addEventListener("focus", renderResults);
    sx.addEventListener("keydown", (ev) => {
      if (ev.key === "ArrowDown" || ev.key === "ArrowUp") { srch.cur = Math.max(0, Math.min(srch.list.length - 1, srch.cur + (ev.key === "ArrowDown" ? 1 : -1))); renderResults(); ev.preventDefault(); }
      else if (ev.key === "Enter") { if (srch.list[srch.cur]) pick(srch.list[srch.cur].id); else renderResults(); }
      else if (ev.key === "Escape") { sx.value = ""; $("#results").hidden = true; sx.blur(); }
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.target.tagName === "INPUT" || ev.target.tagName === "SELECT") return;
      if (op.proof >= 0) { if (ev.key === "Escape") closeProof(); return; }
      const modal = [...document.querySelectorAll(".modal")].find((x) => !x.hidden);
      if (modal) { if (ev.key === "Escape") modal.hidden = true; return; }
      if (ev.key === "?") { $("#help").hidden = false; return; }
      if (dg.on && !dg.live && (ev.key === "ArrowRight" || ev.key === "ArrowLeft")) { diagGo(dg.i + (ev.key === "ArrowRight" ? 1 : -1)); return; }
      if (dg.on && !dg.live && (ev.key === "v" || ev.key === "V")) { openTech("verite"); return; }
      if (ev.key === "d" || ev.key === "D") { dg.on && !dg.live ? closeDiag() : openDiag(dg.sc || "parcours", 0); return; }
      if (ev.key === "l" || ev.key === "L") { dg.on && dg.live ? closeDiag() : openLive(); return; }
      if (op.sim && ev.key === " ") { ev.preventDefault(); op.playing ? pause() : play(); }
      else if (op.sim && ev.key === "ArrowRight") opNext();
      else if (ev.key === "Escape") {
        if (st.sel && !st.parcours && !op.sim) { st.sel = null; render(); if (!dg.on) frame2d(); }
        else if (st.panel === "infra" || st.panel === "services") { st.panel = null; render(); }
        else goGeneral();
      }
      else if (ev.key === "1") setMode("3d");
      else if (ev.key === "2") setMode("2d");
      else if (ev.key === "3") setMode("duo");
      else if (ev.key === "c" || ev.key === "C") { st.cables = !st.cables; render(); }
      else if (st.parcours && (ev.key === "ArrowRight" || ev.key === "ArrowLeft")) goStep(st.step + (ev.key === "ArrowRight" ? 1 : -1));
    });
    // The views resize when a panel opens, the splitter moves or the window changes: keep the framing.
    let rz = null;
    new ResizeObserver(() => { cancelAnimationFrame(rz); rz = requestAnimationFrame(() => reframe(false)); }).observe($(".views"));
    window.addEventListener("hashchange", () => {
      if (writing) return;
      readHash(); setMode(st.mode);
      if (st.live) { if (!dg.live) openLive(); }
      else if (st.diag) openDiag(st.diag[0], st.diag[1]);
      else if (dg.on) closeDiag();                                  // the address no longer names a diagnostic: leave it
      else render();
    });
  }
  window.addEventListener("DOMContentLoaded", start);
  window.SMApp = { st, op, select, startRoute, goStep, goGeneral, setMode, startPayment, startRecorded, startCamera, startParking, stopPayment, play, pause, opNext, opReplay, opGoStep, setPace, openProof, closeProof, opState, dg, openDiag, closeDiag, diagGo, openLive, liveFresh, openTech, dockAction, searchFor };
})();
