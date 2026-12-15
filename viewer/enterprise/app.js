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
  // Candidate causes of the frozen model and their targets (generated from the manifest: scripts/build_model_targets.py).
  const MT = window.SMModelTargets || null;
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
      else if (e) for (const l of I.linksAround(e.id)) { links.add(l.id); related.add(I.other(l, e.id)); }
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
    } else if (st.parcours) {
      c = { cls: "", html: `<i></i>Trajet prévu · ${esc(route().name)}${quit("route")}` };
    } else if (dg.on && dg.live) {
      const p = livePhase(), f = liveFresh(), tag = SS.PHASE[p].tag;
      c = { cls: "f-" + f, html: `<i></i>${/^Direct/.test(tag) ? "" : "Direct · "}${esc(tag)}${quit("live")}` };
      if (dg.ev && (p === "perime" || p === "interrompu" || p === "serveur" || p === "arretee"))
        b = { cls: f, text: `${SS.PHASE[p].tag} · le diagnostic affiché n'est plus garanti` };
    } else if (dg.on) {
      const s = dgScen();
      c = { cls: "replay", html: `<i></i>Rejeu${dg.blind ? " à l'aveugle" : ""}${s ? ` · fenêtre ${dg.i + 1}/${s.etapes.length}` : ""}${quit("replay")}` };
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
    renderRegie(); renderPres();
    const lg = $("#legend"); lg.hidden = !st.legend; if (st.legend && !lg.innerHTML) lg.innerHTML = legendHtml();
    const open = !$("#ctx").hidden || !$("#info").hidden;
    if (document.body.classList.contains("panel-open") !== open) document.body.classList.toggle("panel-open", open);
  }
  // Control room card (only when the server offers it, see regie.js).
  function renderRegie() {
    // outside the live display, the state read by the pre-flight check (so a restoration done there shows as confirmed)
    const strip = pres.on, s = dg.on && dg.live ? dg.session : pres.on ? pres.vm : null, h = RG.html(s, { strip });
    const box = $("#regie");
    box.classList.toggle("strip", strip && !RG.R.full && !RG.R.ask);
    box.hidden = !h;
    if (box.dataset.k !== h) { box.innerHTML = h; box.dataset.k = h; }
    $("#regie-open").classList.toggle("on", RG.R.open);
  }
  function toggleRegie() {
    RG.R.open = !RG.R.open;
    if (RG.R.open) { st.legend = false; if (!(dg.on && dg.live)) { openLive(); return; } }
    render();
  }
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
    const T = { plan: `<span class="tag" title="Chemin prévu par la conception, illustratif">Trajet prévu</span>`, sim: `<span class="tag sim" title="Simulation illustrative, référence fictive">Illustratif</span>`,
                rec: `<span class="tag rec" title="Rejeu d'un essai réel dans la VM, avec ses preuves ; pas une opération en direct">Essai enregistré</span>` };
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
        (RPARK ? act('data-op="park"', "Rejouer l'essai", T.rec, isOp("park")) : ""));
  }

  // One switch per service between its planned path, its recorded trial and, for the payment, the illustrative simulation.
  const SVC = { payment: { route: "caisse", rec: "rec", sim: "start" }, camera: { route: "camera", rec: "cam" }, parking: { route: "parking", rec: "park" } };
  const svcOfRoute = (id) => Object.keys(SVC).find((k) => SVC[k].route === id);
  const svcOfOp = (mode) => (mode === "cam" ? "camera" : mode === "park" ? "parking" : "payment");
  function svcSwitch(name, cur) {
    const S = SVC[name], has = name === "payment" ? REC : name === "camera" ? RCAM : RPARK;
    const b = (data, label, on, tip) => `<button ${on ? "disabled" : data} class="${on ? "on" : ""}" title="${tip}">${label}</button>`;
    return `<div class="svcswitch">${b(`data-route="${S.route}"`, "Trajet prévu", cur === "route", "Chemin prévu par la conception, illustratif")}` +
      (has ? b(`data-op="${S.rec}"`, "Essai enregistré", cur === "rec", "Rejeu d'un essai réel dans la VM, avec ses preuves") : "") +
      (S.sim ? b(`data-op="${S.sim}"`, "Simulation", cur === "sim", "Simulation illustrative, référence fictive") : "") + `</div>`;
  }

  // ---------------------------------------------------------------- equipment card
  function zoneTag(z) { if (!z) return ""; const Z = I.ZONES[z]; return `<span class="tag zone" style="--c:${Z.color}">${esc(Z.name)}</span>`; }
  function idLink(id) { return `<a href="#" class="idl" data-goto="${id}">${esc(id)}</a>`; }
  const perTag = (id) => PER.emulated(id) ? `<span class="tag emu">Émulé dans la VM</span>` : `<span class="tag design">Conception seulement</span>`;
  // Whether the model can rank this element at all: the target of at least one candidate cause of the frozen manifest.
  // The inventory flag `candidate` is the fault catalogue's list of inventoried targets, a wider notion.
  function targetText(e) {
    if (e.type === "local") return "Objet local à IOT-GW";
    if (e.type === "client") return "Hors cibles du modèle · aucune mesure";
    const cs = MT ? MT.causesOf(e.id) : [];
    if (cs.length) return `<span title="${esc(cs.map((c) => DG.causeText(c)).join("\n"))}">Cible du modèle · ${cs.length} cause${cs.length > 1 ? "s" : ""} candidate${cs.length > 1 ? "s" : ""}</span>`;
    if (e.candidate === false) return "Hors cibles (Internet simulé)";
    return PER.emulated(e.id) ? "Visé par aucune cause candidate du modèle" : "Conception seulement · visé par aucune cause candidate du modèle";
  }

  // What the current diagnostic says about one element, without ever implying it is healthy.
  function diagLine(id) {
    if (!dg.on || dg.busy || !dg.out) return "";
    const k = DG.kind(dg.out);
    if (k === "insuffisante" || k === "invalide") return `<p class="small"><b>Diagnostic impossible</b> sur cette fenêtre.</p>`;
    const m = DG.marks(dg.out).marks.get(id);
    if (!m && !PER.emulated(id)) return `<p class="small" title="Pas émulé dans la VM : aucune mesure, rien ne peut être dit de son état."><b>Non observé</b> · hors périmètre émulé</p>`;
    if (m) return `<p class="small" style="color:var(--d1)"><b>Cause suspectée</b> · ${m.group ? "paire indiscernable" : `rang${m.ranks.length > 1 ? "s" : ""} ${m.ranks.join(" et ")}`}</p>`;
    if (DG.unmeasured(dg.out, dg.live ? dg.ifOwner : dg.data && dg.data.interfaces).has(id)) return `<p class="small"><b>Mesures indisponibles</b> · état non confirmé</p>`;
    if (MT && !MT.isTarget(id)) return `<p class="small muted" title="Aucune cause candidate du modèle ne vise cet élément : il n'est jamais classé.">Hors causes candidates · non classé par le modèle</p>`;
    return `<p class="small muted" title="Non cité par le modèle dans cette fenêtre : ce n'est pas une preuve de bon fonctionnement.">Non suspecté · État non confirmé</p>`;
  }

  function renderInfo() {
    const box = $("#info");
    const e = st.sel && I.get(st.sel);
    if (!e || st.parcours || op.sim) { box.hidden = true; box.innerHTML = ""; box.dataset.k = ""; return; }
    let html;
    if (e.type === "link") {
      html = phd("link", esc(I.LINK_LABEL[e.kind]), `<span class="eid">${esc(e.id)}</span>`, xbtn("desel", "Fermer la fiche")) +
        `<div class="chips">${perTag(e.id)} ${zoneTag(e.zone)}</div>${diagLine(e.id)}
        <dl class="kv"><dt>Relie</dt><dd>${idLink(e.a)} ↔ ${idLink(e.b)}</dd><dt>Rôle</dt><dd>${esc(e.state)}</dd><dt>Diagnostic</dt><dd>${targetText(e)}</dd></dl>`;
    } else {
      const where = e.area ? AREA[e.area].name : e.type === "client" ? "Aucun : client de test émulé, sans place physique" : "";
      const rows = [["Emplacement", esc(where)], ["VLAN", e.vlan], ["Gestion", e.mgmt && esc(e.mgmt)],
                    ["Usages", e.usages && e.usages.map((u) => esc(I.USAGES[u].name)).join("<br>")],
                    ["Borne", e.ap && idLink(e.ap)],
                    ["Diagnostic", targetText(e)]]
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
    const sv = svcOfRoute(p.id);
    return phd("services", `Trajet ${esc(p.name.toLowerCase())}`, `<span class="tag">Trajet prévu · illustratif</span>`, xbtn("close-route", "Quitter le trajet")) +
      (sv ? svcSwitch(sv, "route") : "") + `<div class="steps">${dots}</div>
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
  // hold: open the usage at rest (the presentation then plays one reading step); otherwise it starts playing.
  function openOp(mode, hold) {
    pause();
    if (dg.on) leaveDiag();
    op.mode = mode; op.proof = -1;
    st.parcours = null; st.sel = opOwner(); st.panel = "op";
    document.body.classList.remove("routing");
    op.rec = mode === "rec" ? PAY.buildRecorded(REC) : mode === "cam" ? CAMR.buildRecorded(RCAM) : mode === "park" ? PARK.buildRecorded(RPARK) : null;
    op.sim = op.rec ? op.rec.sim : PAY.build(PAY.newRef());
    op.k = 0; op.t = 0;
    render();
    requestAnimationFrame(() => { if (st.mode !== "2d") M.zoomRect(opView(), true); frame2d(); if (!hold) play(); });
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
  // Play one reading step of a recorded trial from its start, step by step (the presentation's "next").
  function opPlayStep(i) { if (!op.rec) return; pause(); op.pace = "pas"; op.k = op.rec.steps[Math.max(0, Math.min(op.rec.steps.length - 1, i))].from; op.t = 0; play(); }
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
      svcSwitch("payment", "sim") + `<div class="steps">${ms}</div><div class="stitle">Étape ${op.k + 1} / ${n} · ${esc(e.title)}</div>
      <p class="stext">${esc(e.text)}</p>${stat}<p class="oref">Référence fictive <code>${esc(op.sim.ref)}</code></p>${nav}`;
  }
  function recPanel(v, nav) {
    const R = op.rec, i = recStep(), s = R.steps[i], e = v.event;
    const dots = R.steps.map((q, j) => `<button class="${j === i ? "cur" : j < i ? "done" : ""}" data-rstep="${j}" title="${esc(q.title)}">${j + 1}</button>`).join("");
    const now = e.kind === "hop" ? `Passage ${e.from} → ${e.to} · ${e.capture} observé` : esc(e.title);
    const paces = Object.entries(PACES).map(([id, p]) => `<button data-pace="${id}" class="${op.pace === id ? "on" : ""}">${p.name}</button>`).join("");
    const head = phd(op.mode === "cam" ? "target" : op.mode === "park" ? "building" : "doc", esc(opName()),
      `<span class="tag rec" title="Rejeu d'un essai réel dans la VM ; pas une opération en direct">Essai enregistré${R.rec && R.rec.date ? ` · ${esc(R.rec.date)}` : ""}</span>`, xbtn("close-op", "Terminer")) + svcSwitch(svcOfOp(op.mode), "rec");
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
  const DG = window.SMDiagnostic, SS = window.SMSession, RG = window.SMRegie;
  const dg = { on: false, sc: null, i: 0, data: null, server: null, out: null, inf: null, rtt: null, err: null,
               busy: false, seq: 0, truth: null, auto: null, blind: false, revealed: false,
               live: false, es: null, timer: null, etat: null, lastEv: null, liveStart: 0, ev: null, hist: [], ifOwner: null,
               session: null, sessionAt: 0, chrono: null, replayOk: null, replayCheck: 0, cycle: null };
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
    dg.on = true; dg.err = null; st.panel = "diag"; st.ctxMin = false; M.manual = false;
    showLegendOnce();
    render();
    if (!dg.data) {
      try { [dg.data, dg.server] = await Promise.all([dgFetch(DG.API.replays), dgFetch(DG.API.state)]); }
      catch (e) { dg.err = String(e.message || e); render(); return; }
    }
    if (!dg.on || dg.live) return;
    const ids = dg.data.scenarios.map((s) => s.id);
    dg.sc = (dg.data.scenarios.find((s) => s.id === (ids.includes(sc) ? sc : SS.fromBlindKey(sc, ids))) || dg.data.scenarios[0]).id;
    return diagGo(i || 0);
  }
  function leaveDiag() { stopAuto(); stopLive(); dg.on = false; dg.seq++; dg.out = null; dg.ev = null; dg.busy = false; if (st.panel === "diag") st.panel = null; st.ctxMin = false; }
  function closeDiag() { leaveDiag(); render(); reframe(true); }
  // The legend opens by itself once, at the first diagnostic, when the screen leaves room for it.
  function showLegendOnce() { if (!st.legendSeen && window.innerWidth >= 1400) { st.legend = true; st.legendSeen = true; } }

  // ---------------------------------------------------------------- live mode (phase 7.2)
  // The live server follows the collector of the VM, diagnoses every window when it arrives, with the same
  // Diagnostician, and pushes it here (Server-Sent Events). The browser only draws: the diagnostic output alone drives
  // the marks, as in the replay. Freshness comes from the server every second; if the server itself falls silent the
  // browser says so. A stale screen never turns healthy by itself: only a new window does. Folding the panel away
  // does not stop the stream; only an explicit "Quitter" does.
  // Phase of the session (DT-04): the server's word from real events, or the browser's own when the server is silent.
  function livePhase() { return SS.phaseOf(dg.session, dg.etat, dg.lastEv, Date.now(), DG.SILENT_MS, dg.liveStart); }
  // Stale look only over a diagnosis actually shown; with nothing received yet there is nothing to grey out.
  function liveFresh() { const f = SS.freshOf(livePhase()); return !dg.ev && f === "interrompu" ? "attente" : f; }
  // The replay is offered as a way out only when its server actually answers.
  function checkReplay(force) {
    if (!force && Date.now() - dg.replayCheck < 5000) return;
    dg.replayCheck = Date.now();
    fetch(DG.API.replays, { cache: "no-store" }).then((r) => { dg.replayOk = r.ok; }).catch(() => { dg.replayOk = false; });
  }
  function openLive() {
    if (op.sim) stopPayment(false);
    leaveDiag();
    st.parcours = null; document.body.classList.remove("routing");
    Object.assign(dg, { on: true, live: true, etat: null, lastEv: null, liveStart: Date.now(), ev: null, hist: [], err: null, out: null,
                        session: null, chrono: null });
    checkReplay(true);
    st.panel = "diag"; st.ctxMin = false; M.manual = false;
    showLegendOnce();
    render(); reframe(true);
    const snapshot = (x) => {
      dg.lastEv = Date.now();
      dg.etat = x.etat; dg.etatAt = Date.now(); dg.hist = x.historique || []; dg.ifOwner = x.interfaces; dg.server = x.serveur; dg.clock = x.horloge;
      dg.session = x.session || null; dg.sessionAt = Date.now(); dg.chrono = x.chronologie || null;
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
      seen(); const before = livePhase(); dg.etat = JSON.parse(m.data); dg.etatAt = Date.now();
      if (livePhase() !== before) render(); else { renderCtx(); renderChrome(); }
    });
    es.addEventListener("session", (m) => {
      seen(); const before = livePhase(); dg.session = JSON.parse(m.data); dg.sessionAt = Date.now();
      if (livePhase() !== before) render(); else { renderCtx(); renderChrome(); }
    });
    es.addEventListener("chronologie", (m) => { seen(); dg.chrono = JSON.parse(m.data); renderCtx(); });
    dg.timer = setInterval(() => {
      if (!dg.live) return;
      if (livePhase() === "serveur") checkReplay();
      renderCtx(); renderChrome();
    }, 1000);
  }
  function stopLive() {
    if (dg.live && RG.R.open) RG.R.open = false;
    if (dg.es) dg.es.close();
    if (dg.timer) clearInterval(dg.timer);
    dg.es = null; dg.timer = null; dg.live = false;
  }
  function liveWindow(ev, fresh) {
    const key = (d) => (d ? [...DG.marks(d).marks.keys()].join() : "");
    const before = key(dg.out);
    dg.ev = ev; dg.out = ev.diagnostic; dg.inf = ev.inference_ms; dg.rtt = null;
    render();
    if (key(dg.out) !== before) frameDiag(true, true);
    if (!fresh || /capture=1/.test(location.hash)) return;           // screenshots (headless, virtual clock) do not report
    // once the window is drawn, tell the server when (delay from the close of the window to the browser update)
    const post = (t) => fetch(DG.API.live.shown, { method: "POST", headers: { "Content-Type": "application/json" },
                                                   body: JSON.stringify({ n: ev.n, t_affiche: t / 1000 }) }).catch(() => {});
    if (document.hidden) post(Date.now()); else requestAnimationFrame(() => post(Date.now()));
  }
  const hhmmss = (t) => new Date(t * 1000).toLocaleTimeString("fr-FR");
  // Live panel: the phase of the session, the last diagnosis (marked as history when it is no longer current), the
  // timeline. Every state shown comes from an event the server saw; no progress bar, no countdown.
  function renderLivePanel() {
    const p = livePhase(), P = SS.PHASE[p], f = liveFresh(), ev = dg.ev, kind = DG.kind(dg.out), now = Date.now() / 1000;
    const stale = f !== "a_jour";
    document.body.dataset.flux = f;
    const head = phd("pulse", "Diagnostic IA", "Direct · VM SmartMall", minbtn + xbtn("quit-live", "Quitter le direct"));
    // a silent server: time since its last message; otherwise the server's own time in its phase
    const since = !P.elapsed ? null : p === "serveur" ? (dg.lastEv ? (Date.now() - dg.lastEv) / 1000 : null) : SS.sinceS(dg.session, dg.sessionAt, Date.now());
    const line = `<div class="fresh ${P.cls}"><i></i><span><b>${esc(P.tag)}</b>${since != null ? ` · depuis ${SS.elapsed(since)}` : ""}${ev ? `<small>fenêtre n° ${ev.n} · ${hhmmss(ev.t_fin)}</small>` : ""}</span></div>` +
      (dg.session && dg.session.message && !P.current && p !== "serveur" && p !== "client" ? `<p class="smsg">${esc(dg.session.message)}</p>` : "");
    const toReplay = dg.replayOk ? `<div class="pfoot"><button data-dock="replay">${icon("history")}Ouvrir le rejeu</button></div>` : "";
    if (!ev) {
      const T = { client: ["Connexion au serveur…", ""], serveur: ["Serveur SmartMall injoignable", "Le relancer : <code>.\\smartmall.ps1</code>"],
                  sans_vm: ["Direct non lancé", "Le serveur tourne en rejeu seul. Direct : <code>.\\smartmall.ps1 -Mode direct</code>"],
                  vm_indisponible: ["VM indisponible", "Nouvel essai automatique toutes les 5 s."], echec: ["Démarrage impossible", ""],
                  arretee: ["Session arrêtée", "Aucune fenêtre reçue dans cette session."] }[p];
      if (T) return `<div class="dtop">` + head + line + `</div>` + `<div class="status ${p === "client" ? "busy" : "absent"}"><div class="si">${p === "client" ? "…" : "!"}</div><div><b>${T[0]}</b>${T[1] ? `<small>${T[1]}</small>` : ""}</div></div>` +
        (p === "client" ? "" : toReplay) + liveTimeline();
      const k = SS.STARTUP.indexOf(p);
      return `<div class="dtop">` + head + line + `</div>` + `<div class="status wait"><div class="si">${icon("history")}</div><div><b>Démarrage du direct</b>
        <ol>${SS.STARTUP.map((x, i) => `<li class="${i < k ? "done" : i === k ? "cur" : ""}">${SS.PHASE[x].tag}</li>`).join("")}</ol>
        <small>La première fenêtre de 16 s arrive en général 40 à 55 s après le lancement.</small></div></div>` + liveTimeline();
    }
    const hist = p === "arretee" || p === "serveur" || p === "echec";
    const staleNote = stale ? `<div class="stalebox ${f === "interrompu" ? "off" : ""}">${hist ? "Résultat historique" : "Dernier état connu"} · fenêtre n° ${ev.n}, ${DG.ago(now - ev.t_fin)}. Seule une nouvelle fenêtre valide le remplacera.</div>` : "";
    return `<div class="dtop">` + head + line + staleNote + `<div class="${stale ? "dold" : ""}">` + diagCard(kind, stale) + presUnavLine(stale) + `</div></div>` +
      (p === "serveur" ? toReplay : "") + `<div class="${stale ? "dold" : ""}">` + diagHyp() + `</div>` +
      liveTimeline() + diagDetails(true) +
      `<div class="pfoot"><button data-act="tech">${icon("flask")}Détails techniques</button></div>`;
  }
  // Timeline (DT-05): split into sessions of the collector (SMSession.sessions). The current session is shown, folded
  // by default; earlier sessions stay available apart, whole. The delays shown are those of one injection cycle of the
  // current session (the latest unless the presenter picks another), never those of another session.
  function liveTimeline() {
    const runs = SS.sessions(dg.chrono);
    if (!runs.length) return "";
    const cur = runs[runs.length - 1], old = runs.slice(0, -1);
    return liveDelays(cur) + `<details class="more"><summary>Chronologie de la session (${cur.events.length})</summary>
      <div class="tlkey"><span class="op"><i></i>Action opérateur</span><span class="ia"><i></i>Observé</span></div>
      <ol class="tline">${tlRows(cur.events.slice(-30))}</ol></details>` +
      (old.length ? `<details class="more"><summary>Sessions précédentes (${old.length})</summary>${old.slice().reverse().map((r) =>
        `<div class="oldrun"><h4>Session ${r.index}${r.start != null ? ` · ${hhmmss(r.start)}` : ""}${r.closed ? "" : " · non close"}</h4>
         <ol class="tline">${tlRows(r.events)}</ol>${r.delays.length ? `<div class="delays">${r.delays.map((d) => delayRow(d, false)).join("")}</div>` : ""}</div>`).join("")}</details>` : "");
  }
  const tlRows = (list) => list.map((e) => `<li class="${e.cat === "operateur" ? "op" : "ia"} t-${e.type}"><time>${hhmmss(e.t)}</time><i></i>` +
    `<span>${esc(e.texte)}${e.cause ? ` · ${esc(DG.causeText(e.cause))}` : ""}${e.n != null ? ` <small>n° ${e.n}</small>` : ""}</span></li>`).join("");
  function delayRow(d, waiting) {
    const v = d.disponible ? SS.delayText(d) : waiting ? "pas encore observé" : "indisponible";
    return `<div class="dl${d.disponible ? "" : " na"}" title="${esc(SS.delayPoints(d))}"><span>${esc(SS.MEASURES[d.mesure].name)}</span><b>${esc(v)}</b></div>`;
  }
  // Delays of one injection cycle of the session. While the session runs, a measure not yet observed is "en attente".
  function liveDelays(run) {
    const cy = SS.cycles(run.delays);
    if (dg.cycleN !== cy.length) { dg.cycleN = cy.length; dg.cycle = null; }        // a new injection: back to the latest
    if (!cy.length) return "";
    const k = dg.cycle != null && cy[dg.cycle - 1] ? dg.cycle : cy.length, c = cy[k - 1];
    const waiting = !run.closed && k === cy.length && !run.events.some((e) => e.type === "arreter");
    const pick = cy.length > 1 ? `<span class="cyc">${cy.map((x) => `<button class="${x.index === k ? "on" : ""}" data-cycle="${x.index}" title="Cycle ${x.index} · injection à ${hhmmss(x.t)}">${x.index}</button>`).join("")}</span>` : "";
    return `<div class="dhead"><h3>Délais mesurés · cycle ${k}<small>${hhmmss(c.t)}</small></h3>${pick}</div>
      <div class="delays">${c.delays.map((d) => delayRow(d, waiting)).join("")}</div>`;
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
  // Automatic reading: the next recorded window every AUTO_MS, stopping at the last one. No window in between.
  function stopAuto() { clearTimeout(dg.auto); dg.auto = null; }
  function autoPlay(on) {
    stopAuto();
    if (on) {
      const s = dgScen();
      if (!s) return;
      if (dg.i === s.etapes.length - 1) diagGo(0);
      dg.auto = setTimeout(autoStep, SS.AUTO_MS);
    }
    renderCtx();
  }
  async function autoStep() {
    const s = dgScen(), nx = s && SS.nextStep(dg.i, s.etapes.length);
    if (nx == null) { dg.auto = null; renderCtx(); return; }
    await diagGo(nx);
    if (!dg.auto) return;
    if (SS.nextStep(dg.i, s.etapes.length) == null) { dg.auto = null; renderCtx(); } else dg.auto = setTimeout(autoStep, SS.AUTO_MS);
  }
  async function diagGo(i) {
    const s = dgScen();
    if (!s) return;
    dg.i = SS.clampStep(i, s.etapes.length);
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
    render(); frameDiag(true, true);
    if (!$("#tech").hidden) renderTech();
  }
  // Frame the marked targets with room around them (the 3D view keeps the building readable around a cause).
  // DT-05: at least about half of the building around the causes, so that the zones stay readable and the place of
  // the equipment in the building is understood (the close-up hid the zone labels).
  const ROOM = [44, 30];
  function roomy(rect) {
    if (!rect) return rect;
    let [x0, y0, x1, y1] = rect;
    if (x1 - x0 < ROOM[0]) { const c = (x0 + x1) / 2; x0 = c - ROOM[0] / 2; x1 = c + ROOM[0] / 2; }
    if (y1 - y0 < ROOM[1]) { const c = (y0 + y1) / 2; y0 = c - ROOM[1] / 2; y1 = c + ROOM[1] / 2; }
    const mx = (x1 - x0) * 0.1, my = (y1 - y0) * 0.1;               // a margin of context around the causes
    return [x0 - mx, y0 - my, x1 + mx, y1 + my];
  }
  // auto: a new window arrived (live) or the replay moved. The 3D view then moves only if the marked causes are not
  // already in view, and never after the presenter has zoomed or panned by hand (until "recentrer" or a new step).
  function frameDiag(animate, auto) {
    const ids = DG.frame(dg.out), rect = roomy(DG.worldRect(ids)), ids2d = presNarrowIds(ids);
    const keep3d = auto && (M.manual || (ids.length && M.shows(DG.worldRect(ids), rect)));
    if (ids.length) { NET.frameIds(ids2d, st.mode === "duo", 30); if (st.mode !== "2d" && !keep3d) M.zoomRect(rect, animate); }
    else {
      const pf = presLiveFrame();
      if (pf) { if (!(auto && NET.manual)) { if (pf.ids) NET.frameIds(pf.ids, st.mode === "duo", 30, 0, 0.8); else NET.reset(); } if (st.mode !== "2d" && !(auto && M.manual)) M.zoomTo(pf.zone || "all", animate); }
      else { NET.reset(); if (st.mode !== "2d" && !(auto && M.manual)) M.zoomTo("all", animate); }
    }
  }
  function renderReplayPanel() {
    const head = phd("history", "Diagnostic IA", "Rejeu de fenêtres enregistrées", minbtn + xbtn("quit-replay", "Quitter le rejeu"));
    if (dg.err && !dg.data) return head + `<div class="status absent"><div class="si">!</div><div><b>Serveur de diagnostic non joint</b>
        <span>Le rejeu a besoin du serveur local qui charge le modèle :</span><small><code>python scripts/replay_server_7_1.py</code></small>
        <small>puis ouvrir <code>http://127.0.0.1:8767/</code>.</small></div></div><div class="pfoot"><button data-act="retry">Réessayer</button></div>`;
    const s = dgScen();
    if (!s) return head + `<div class="status busy"><div class="si">…</div><div><b>Chargement des scénarios</b></div></div>`;
    const ids = dg.data.scenarios.map((x) => x.id), n = s.etapes.length;
    const list = dg.blind ? SS.blindOrder(ids).map((id) => dg.data.scenarios.find((x) => x.id === id)) : dg.data.scenarios;
    const name = (x) => (dg.blind ? SS.blindLabel(x.id, ids) : DG.scenarioName(x));
    const opts = list.map((x) => `<option value="${x.id}" ${x.id === dg.sc ? "selected" : ""}>${esc(name(x))}</option>`).join("");
    const wins = s.etapes.map((q, j) => `<button class="${j === dg.i ? "cur" : ""}" data-dg-step="${j}" aria-label="Fenêtre ${j + 1}">${j + 1}</button>`).join("");
    const auto = dg.auto ? `<button class="iconbtn on" data-dg-auto="pause" aria-label="Pause" title="Pause">${icon("pause")}</button>`
      : `<button class="iconbtn" data-dg-auto="play" aria-label="Lecture automatique" title="Lecture : une fenêtre toutes les ${SS.AUTO_MS / 1000} s" ${n < 2 ? "disabled" : ""}>${icon("play")}</button>`;
    const blind = `<div class="blindrow"><label class="switch"><input type="checkbox" id="dg-blind" ${dg.blind ? "checked" : ""}><span>Diagnostic à l'aveugle</span></label>` +
      (dg.blind ? (dg.revealed ? `<span class="revealed">${esc(DG.scenarioName(s))}</span>` : `<button class="linkbtn" data-act="reveal">Révéler la situation</button>`) : "") + `</div>`;
    return `<div class="dtop">` + head + `<select id="dg-scen" aria-label="Scénario" style="width:100%">${opts}</select>${blind}
      <div class="timeline"><button class="iconbtn" data-dg-auto="restart" aria-label="Recommencer" title="Recommencer" ${dg.i === 0 && !dg.auto ? "disabled" : ""}>${icon("redo")}</button>
        <button class="iconbtn" data-dg-move="-1" aria-label="Fenêtre précédente" ${dg.i === 0 ? "disabled" : ""}><svg style="transform:rotate(180deg)"><use href="#i-chev"/></svg></button>
        <div class="wins">${wins}</div>
        <button class="iconbtn" data-dg-move="1" aria-label="Fenêtre suivante" ${dg.i === n - 1 ? "disabled" : ""}>${icon("chev")}</button>${auto}</div>` +
      diagCard(DG.kind(dg.out)) + `</div>` + diagHyp() + diagDetails(false) +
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
    return `<details class="more"><summary>Historique des fenêtres</summary><div class="hist">${dg.hist.slice(-16).map((h) =>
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
        <span><kbd>Espace</kbd></span><span>Lecture ou pause du rejeu ou d'un service</span>
        <span><kbd>V</kbd></span><span>Vérité terrain du rejeu (espace technique)</span>
        <span><kbd>?</kbd></span><span>Cette aide</span>
        <span><kbd>P</kbd></span><span>Présentation de soutenance (entrer ou quitter) ; la visite complète depuis la carte</span>
        <span><kbd>Page suiv.</kbd> <kbd>Page préc.</kbd></span><span>Étape suivante ou précédente de la présentation</span>
        <span><kbd>Alt</kbd>+<kbd>1</kbd>…<kbd>4</kbd></span><span>Soutenance : jumeau, services, direct, rejeu de secours (visite : chapitres 1 à 5)</span>
        <span><kbd>M</kbd> · <kbd>N</kbd> · <kbd>R</kbd></span><span>Carte, fenêtre présentateur (soutenance) ou notes (visite), retour à l'étape</span>
        <span><kbd>F</kbd></span><span>Plein écran pendant la présentation</span></div>
      <p class="note">Les éléments en pointillés appartiennent à la conception seulement : ils ne sont pas émulés dans la VM et ne sont jamais observés.
      Un équipement non marqué par le diagnostic n'est pas déclaré sain : seule la fenêtre analysée est jugée, sur les mesures disponibles.</p></div></div>`;
  }

  // ---------------------------------------------------------------- presentation mode (DT-05.2, defense mode)
  // A guided presentation over the application: two decks written in presentation_script.js, "soutenance" (the short
  // defense demonstration, the default) and "visite" (the complete tour). Each sequence arranges the screen with the
  // existing functions (views, selection, recorded trials, diagnostic replay, live diagnostic); the application stays
  // fully interactive. No sequence sends anything to the control room: a sequence that expects an action only names
  // it, the presenter clicks it. Leaving keeps the screen as it is; going back repeats nothing.
  const PR = window.SMPresentation, PF = window.SMPreflight;
  const pres = { on: false, i: 0, tok: 0, snap: null, view: null, map: false, notes: false, chan: null, deck: "soutenance", last: {}, cur: null, vm: null, pf: null };
  const DK = () => PR.deck(pres.deck);
  const PRES_INSET = 86, BASE_INSET = M.inset.b, NET_BASE_INSET = NET.inset.b;   // room for the bar (the dock is hidden)
  function presEnter(i, deckId) {
    pres.deck = deckId || "soutenance";
    const D = DK();
    const to = i != null ? D.clamp(i) : D.entryIndex({ last: pres.last[pres.deck], live: dg.on && dg.live, replay: dg.on && !dg.live,
                                                       service: !!op.sim, route: !!st.parcours, mode: st.mode });
    pres.on = true; pres.i = to; pres.cur = null;
    document.body.classList.add("present"); document.body.dataset.deck = pres.deck;
    M.inset.b = PRES_INSET; NET.inset.b = PRES_INSET; NET.smooth = true;
    if (PF) PF.start(presPreflight, () => RG.R.on);
    presGo(to, true);
  }
  function presExit() {
    pres.on = false; pres.map = false; pres.notes = false; pres.view = null; RG.R.expect = null; RG.R.full = false;
    pres.cur = null; pres.vm = null; pres.pf = null; if (PF) PF.stop();
    document.body.classList.remove("present"); delete document.body.dataset.deck;
    M.inset.b = BASE_INSET; NET.inset.b = NET_BASE_INSET; NET.smooth = false;
    if (document.fullscreenElement && document.exitFullscreen) document.exitFullscreen().catch(() => {});
    render(); reframe(false); presBroadcast();
  }
  function presToggle() { pres.on ? presExit() : presEnter(); }
  // Change of deck (map): the new deck starts at the given sequence, the screen is rearranged by it.
  function presSwitch(deckId, i) {
    pres.last[pres.deck] = pres.i; pres.deck = deckId; document.body.dataset.deck = deckId;
    presGo(i != null ? i : DK().entryIndex({ last: pres.last[deckId] }));
  }
  function presFullscreen() {
    if (document.fullscreenElement) { if (document.exitFullscreen) document.exitFullscreen().catch(() => {}); }
    else if (document.documentElement.requestFullscreen) document.documentElement.requestFullscreen().catch((e) => {
      // the browser may refuse (window without focus, embedded view): say so instead of failing silently
      console.warn("Plein écran refusé par le navigateur :", e && e.message);
      pres.fsErr = true; renderPres(); setTimeout(() => { pres.fsErr = false; renderPres(); }, 4000);
    });
  }
  async function presGo(i, entering) {
    const D = DK(), to = D.clamp(i), S = D.SEQ[to], from = pres.cur || S, tok = ++pres.tok;
    // what to leave: view states only, never the VM (see SMPresentation.leaving)
    const L = { replay: PR.source(S) !== "replay", live: PR.source(S) !== "live", usage: PR.usage(from) !== PR.usage(S) };
    pres.i = to; pres.cur = S; pres.last[pres.deck] = to; pres.map = false; pres.view = null; pres.snap = null;
    stopAuto(); closeTech(); $("#help").hidden = true; if (op.proof >= 0) closeProof();
    if (dg.on && ((dg.live && L.live) || (!dg.live && L.replay))) leaveDiag();     // the VM session itself goes on
    if (L.usage) { if (op.sim) stopPayment(false); if (st.parcours) { st.parcours = null; document.body.classList.remove("routing"); } }
    st.cables = !!S.cables; st.legend = !!S.legend; st.legendSeen = true; M.manual = false; NET.manual = false;
    RG.R.expect = S.action || null;
    st.mode = S.view || st.mode; document.body.dataset.mode = st.mode;
    if (S.route) {                                     // a step of a guided route: planned path
      if (st.parcours !== S.route.id) { st.parcours = S.route.id; st.physical = true; st.functional = true; }
      st.panel = "route"; goStep(S.route.step, true);
      if (S.sel && S.sel !== st.sel) { st.sel = S.sel; render(); }
    } else if (S.trial) {                              // a reading step of a recorded trial: replayed evidence
      if (!(op.sim && op.rec && op.mode === S.trial.mode)) openOp(S.trial.mode, true);
      st.panel = "op"; opPlayStep(S.trial.step);
    } else if (S.replay) {                             // a recorded window, sent to the model as in the replay
      st.sel = null; dg.blind = !!S.replay.blind; dg.revealed = false;
      if (dg.on && !dg.live) { st.panel = "diag"; st.ctxMin = false; dg.sc = S.replay.sc; await diagGo(S.replay.fen - 1); }
      else await openDiag(S.replay.sc, S.replay.fen - 1);
      if (tok !== pres.tok) return;
      if (S.replay.tech) { if (S.replay.tech === "verite") dg.revealed = true; await openTech(S.replay.tech); }
    } else if (S.live) {                               // the live diagnostic: display only
      if (RG.R.on) { RG.R.open = true; RG.R.mini = false; }
      st.sel = null;
      if (dg.on && dg.live) { st.panel = "diag"; st.ctxMin = false; } else openLive();
    } else {                                           // a view of the twin: framing, selection, panel
      st.parcours = null; document.body.classList.remove("routing");
      st.sel = S.sel || null; st.panel = S.panel || null;
      st.zoom = S.frame && S.frame.zone ? S.frame.zone : S.sel ? M.viewForDevice(e2node(S.sel)) : "all";
      pres.view = S.frame && S.frame.ids ? S.frame.ids : null;
    }
    if (tok !== pres.tok) return;
    render();
    requestAnimationFrame(() => {
      if (tok !== pres.tok) return;
      reframe(true);
      requestAnimationFrame(() => { if (tok === pres.tok) { presSnap(); renderPres(); presBroadcast(); } });
    });
  }
  // The framing of a live step while the diagnosis marks nothing (before the fault, after the restoration): the
  // element the step is about stays in view. As soon as the model marks causes, their framing takes over.
  function presLiveFrame() {
    const S = pres.on ? DK().SEQ[pres.i] : null;
    return S && S.live && S.frame ? S.frame : null;
  }
  // What the sequence put on screen; any difference afterwards is the presenter exploring (zoom, selection, view…).
  const presState = () => ({ mode: st.mode, sel: st.sel, panel: st.panel, parcours: st.parcours, step: st.step,
                             op: op.sim ? op.mode : null, on: dg.on, live: dg.live, sc: dg.sc, i: dg.i, blind: dg.blind });
  function presSnap() { pres.snap = JSON.stringify(presState()); M.manual = false; NET.manual = false; }
  function presDrift() { return !!pres.snap && (pres.snap !== JSON.stringify(presState()) || M.manual || NET.manual); }
  function presResume() { presGo(pres.i); }
  function presMove(by) {
    const D = DK(), i = D.clamp(pres.i + by), spare = (k) => D.CHAPTERS[D.SEQ[k].ci].id === "secours";
    if (i === pres.i || (D.id === "soutenance" && spare(i) !== spare(pres.i))) return;   // the fallback is entered on purpose only
    presGo(i);
  }
  // Live sequences: what really happened in the current session (never made to happen), and how fresh it is.
  function presLatest() {
    const h = dg.hist.filter((x) => x.type !== "manquante");
    return h.length ? h[h.length - 1] : null;
  }
  function presLive(S) {
    if (!S.live || !(dg.on && dg.live)) return null;
    const runs = SS.sessions(dg.chrono), run = runs[runs.length - 1] || null, cy = run ? SS.cycles(run.delays) : [];
    const s = PR.liveStatus(S, run, cy[cy.length - 1] || null, dg.session, hhmmss, presLatest(), PR.windowsAfterInjection(run, dg.hist));
    const warn = PR.freshness(livePhase());
    return warn && !(s && s.warn) ? { done: false, warn: true, text: warn } : s;
  }
  // Estimated deadline of the next window, from the server's own figure; shown only while a live step waits.
  function presDue(S, live) {
    if (!S.live || !PR.waiting(S, live) || !dg.etat || !dg.etatAt) return null;
    return PR.deadline(dg.etat, dg.etat.maintenant + (Date.now() - dg.etatAt) / 1000);
  }
  // State of the VM read by the pre-flight check (read-only polling, preflight.js), used outside the live steps: a
  // fault still injected while the screen shows something else is said, and the control room stays at hand.
  function presPreflight(r) {
    pres.pf = r; pres.vm = r && r.session && r.session.regie ? r.session : null;
    if (pres.on && pres.vm && pres.vm.injecte && RG.R.on && !(dg.on && dg.live)) RG.R.open = true;
    renderRegie(); renderPres(); presBroadcast();
  }
  // Localisation step of the defense: the usages whose measures did not arrive in the window, under the verdict,
  // worded as what they are (absent measures), never as a service declared down.
  function presUnavLine(stale) {
    const S = pres.on ? DK().SEQ[pres.i] : null, u = dg.out && dg.out.mesures_indisponibles;
    if (!S || !S.unav || !u || !u.sources.length) return "";
    return `<div class="unavline${stale ? " dold" : ""}"><b>Mesures non reçues dans cette fenêtre</b><span>${u.sources.map((x) => esc(DG.SOURCES[x] || x)).join(" · ")}</span>` +
      `<small>Cohérent avec la panne ; une mesure absente ne prouve pas à elle seule l'arrêt d'un service.</small></div>`;
  }
  // Presentation with a narrow network half (1280×720): the 2D view frames the first-ranked cause only, so that its
  // rank badge stays in view at a readable scale; the other ranks stay marked in the 3D view and in the list.
  function presNarrowIds(ids) {
    if (!pres.on || st.mode !== "duo" || !dg.out || !dg.out.causes || !dg.out.causes.length) return ids;
    if ($("#net").getBoundingClientRect().width >= 700) return ids;
    const top = DG.frame({ ...dg.out, causes: dg.out.causes.slice(0, 1) });
    return top.length ? top : ids;
  }
  const presStillInjected = () => !!(pres.on && pres.vm && pres.vm.injecte && !(dg.on && dg.live));
  function renderPres() {
    const bar = $("#presbar");
    $("#pres-open").classList.toggle("on", pres.on);
    bar.hidden = !pres.on;
    renderPresMap(); renderPresNotes();
    if (!pres.on) return;
    const D = DK(), S = D.SEQ[pres.i], C = D.CHAPTERS[S.ci], live = presLive(S), drift = presDrift(), due = presDue(S, live);
    const def = D.id === "soutenance", spare = def && C.id === "secours", kind = PR.contentKind(S);
    const main = def ? D.SEQ.filter((x) => D.CHAPTERS[x.ci].id !== "secours") : D.SEQ;
    const where = def ? (spare ? `Secours · ${S.code} · ${S.pos + 1}/${D.inChapter(S.ci).length}` : `Soutenance · ${S.code} · ${S.index + 1}/${main.length}`)
      : `${S.ci + 1} · ${esc(C.name)} <span>${S.pos + 1}/${D.inChapter(S.ci).length}</span>`;
    const chev = (r) => `<svg style="${r ? "transform:rotate(180deg)" : ""}"><use href="#i-chev"/></svg>`;
    const stat = live ? `<span class="pstat ${live.warn ? "warn" : live.done ? "done" : S.action ? "act" : "wait"}" title="${S.action ? "Action à faire par le présentateur dans la régie : la présentation ne l'envoie jamais" : "Observé dans la session en cours"}">${live.done ? "✓ " : ""}${esc(live.text)}</span>` : "";
    const kchip = !S.live && kind.id !== "jumeau" ? `<span class="pkind k-${kind.id}">${esc(kind.text)}${kind.id === "rejeu" ? " · pas le direct" : ""}</span>` : "";
    const vmchip = presStillInjected() ? `<span class="pstat warn" title="État lu sur le serveur">SW-SEC encore injectée : Rétablir dans la régie</span>` : "";
    const h = `<button class="iconbtn" data-pres-move="-1" aria-label="Séquence précédente" title="Précédent (Page préc.)" ${pres.i === 0 ? "disabled" : ""}>${chev(true)}</button>` +
      `<button class="ptitle" data-pres-map title="Carte de la présentation (M)"><small>${where}</small><b>${esc(S.title)}</b></button>` +
      (pres.fsErr ? `<span class="pstat act">Plein écran refusé par le navigateur : touche F11</span>` : "") +
      kchip + stat + (due ? `<span class="pdue${due.late ? " late" : ""}" title="Estimation du serveur : fin de la dernière fenêtre + une période + délai de publication">${esc(due.text)}</span>` : "") + vmchip +
      (def ? "" : `<span class="ppos">${pres.i + 1} / ${D.N}</span>`) +
      `<button class="iconbtn" data-pres-move="1" aria-label="Séquence suivante" title="Suivant (Page suiv.)" ${pres.i === D.N - 1 || (def && !spare && S.index === main.length - 1) ? "disabled" : ""}>${chev(false)}</button>` +
      `<span class="sep"></span>` +
      (drift ? `<button class="resume" data-pres-resume title="Revenir au cadrage de la séquence (R)">${icon("target")}Reprendre</button>` : "") +
      `<button class="iconbtn${pres.map ? " on" : ""}" data-pres-map aria-label="Carte de la présentation" title="Carte (M)">${icon("map")}</button>` +
      (def ? `<button class="iconbtn" data-pres-window aria-label="Fenêtre présentateur" title="Fenêtre présentateur (N)">${icon("present")}</button>`
        : `<button class="iconbtn${pres.notes ? " on" : ""}" data-pres-notes aria-label="Notes du présentateur" title="Notes (N)">${icon("doc")}</button>`) +
      `<button class="iconbtn" data-pres-fs aria-label="Plein écran" title="Plein écran (F)">${icon("expand")}</button>` +
      `<button class="iconbtn" data-pres-quit aria-label="Quitter la présentation" title="Quitter (P)">${icon("x")}</button>`;
    if (bar.dataset.k !== h) { bar.innerHTML = h; bar.dataset.k = h; presBroadcast(); }
  }
  // Presentation map: a temporary floating card. Defense: its steps, the fallback replay, links to the complete tour
  // for the questions, and the pre-flight check. Tour: every chapter and sequence. The current one is marked.
  function renderPresMap() {
    const box = $("#presmap");
    box.hidden = !(pres.on && pres.map);
    if (box.hidden) { box.innerHTML = ""; box.dataset.k = ""; return; }
    const D = DK(), def = D.id === "soutenance";
    const li = (s) => `<li><button class="${s.index === pres.i ? "cur" : s.index < pres.i ? "done" : ""}" data-pres-seq="${s.index}">${def ? `<code>${s.code}</code>` : ""}${s.live && s.action ? `<em>régie</em>` : ""}${esc(s.title)}</button></li>`;
    const sections = D.CHAPTERS.map((c, ci) => `<section><h4><i>${ci + 1}</i>${esc(c.name)}</h4><ol>${D.inChapter(ci).map(li).join("")}</ol></section>`).join("");
    const questions = def ? `<section class="pq"><h4><i>?</i>Pour les questions <small>· visite complète</small></h4><ol>${D.QUESTIONS.map((q) =>
      `<li><button data-pres-tour="${q.index}">${esc(q.label)}</button></li>`).join("")}</ol></section>` : "";
    const pf = def && pres.pf ? `<div class="pmpf">${pres.pf.items.map((x) => `<span class="pf-${x.state}" title="${esc(x.detail || "")}">${x.state === "ok" ? "✓" : x.state === "ko" ? "✕" : x.state === "warn" ? "!" : "?"} ${esc(x.label)}</span>`).join("")}</div>` : "";
    const h = `<div class="mhead"><b>${def ? "Soutenance" : "Visite complète"} <small>· ${def ? `${D.SEQ.filter((x) => D.CHAPTERS[x.ci].id !== "secours").length} étapes, rejeu de secours` : `${D.N} séquences`}</small></b>${xbtn("pres-map-close", "Fermer")}</div>
      <div class="pmap ${def ? "def" : ""}">${sections}${questions}</div>${pf}
      <div class="pmfoot"><button data-pres-deck="${def ? "visite" : "soutenance"}">${icon(def ? "map" : "present")}${def ? `Visite complète (${PR.DECKS.visite.N} séquences)` : "Soutenance"}</button>
        <button data-pres-resume>${icon("target")}Reprendre la séquence en cours</button><button data-pres-window>${icon("present")}Fenêtre présentateur</button></div>`;
    if (box.dataset.k !== h) { box.innerHTML = h; box.dataset.k = h; }
  }
  // Presenter notes: never shown by default. Tour: on demand here, or in the presenter window. Defense: in the
  // presenter window only, never on the projected screen.
  function renderPresNotes() {
    const box = $("#presnotes");
    box.hidden = !(pres.on && pres.notes && pres.deck === "visite");
    if (box.hidden) { box.innerHTML = ""; box.dataset.k = ""; return; }
    const D = DK(), S = D.SEQ[pres.i], nx = D.SEQ[pres.i + 1];
    const h = `<div class="rhead"><b>${icon("doc")}Notes</b><button class="iconbtn" data-pres-notes aria-label="Masquer les notes">${icon("x")}</button></div>
      <p>${esc(S.note)}</p>${nx ? `<small>Ensuite : ${esc(nx.title)}</small>` : ""}`;
    if (box.dataset.k !== h) { box.innerHTML = h; box.dataset.k = h; }
  }
  function presWindow() { presChannel(); window.open("presenter.html", "smartmall-presentateur", "width=560,height=760"); }
  // The presenter window and this one share the position over a BroadcastChannel (same origin, no server).
  function presChannel() {
    if (pres.chan || typeof BroadcastChannel === "undefined") return;
    pres.chan = new BroadcastChannel("smartmall-presentation");
    pres.chan.onmessage = (m) => {
      const c = m.data && m.data.cmd;
      if (c === "hello") { pres.sent = null; presBroadcast(); }
      else if (pres.on && c === "move") presMove(Number(m.data.by) || 0);
      else if (pres.on && c === "seq") presGo(Number(m.data.i));
      else if (pres.on && c === "resume") presResume();
      else if (pres.on && c === "secours" && pres.deck === "soutenance") presGo(DK().replayIndex());
    };
  }
  function presBroadcast() {
    if (!pres.chan) return;
    const S = pres.on ? DK().SEQ[pres.i] : null, live = S ? presLive(S) : null, due = S ? presDue(S, live) : null;
    const m = { on: pres.on, deck: pres.deck, i: pres.i, drift: presDrift(), live, due: due && due.text, late: !!(due && due.late),
                injected: presStillInjected(), pf: pres.pf ? pres.pf.items : null };
    const k = JSON.stringify(m);
    if (k !== pres.sent) { pres.sent = k; pres.chan.postMessage(m); }
  }
  function presKey(k) {
    if (k.type === "toggle") presToggle();
    else if (k.type === "fullscreen") presFullscreen();
    else if (k.type === "move") presMove(k.by);
    else if (k.type === "chapter") { const i = DK().firstOf(k.chapter); if (i !== pres.i) presGo(i); }
    else if (k.type === "map") { pres.map = !pres.map; renderPres(); }
    else if (k.type === "notes") { pres.notes = !pres.notes; renderPres(); }
    else if (k.type === "presenter") presWindow();
    else if (k.type === "resume") presResume();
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
      const target = e.type === "link" ? M.viewForDevice(e.a === "DSW-1" || e.a === "DSW-2" ? e.b : e.a) : M.viewForDevice(e.type === "client" ? e.ap : id);
      st.zoom = target; M.zoomTo(target, true);
    }
    if (!dg.on) frame2d(); else if (id && st.mode !== "3d") NET.center(e2node(id));
    render();
  }
  function frame2d() {
    if (dg.on) { frameDiag(false); return; }
    if (op.sim) { NET.frameIds(opNodes(), st.mode === "duo", 90, 140, 0.4); return; }
    const s = curStep();
    if (s) { const h = highlight(); NET.frameIds([...s.focus, ...h.related], st.mode === "duo"); return; }
    if (pres.on && pres.view && !presDrift()) { if (pres.view.length) NET.frameIds(pres.view, st.mode === "duo"); else NET.reset(); return; }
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
    st.sel = null; st.zoom = "all"; M.manual = false;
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
    // In the presentation, the replay and the live diagnostic are steps: opening one from the dock goes to its step,
    // so that the step bar always says which source is on screen.
    if (pres.on && name === "replay" && !(dg.on && !dg.live)) { presGo(DK().replayIndex()); return; }
    if (pres.on && name === "live" && !(dg.on && dg.live)) { presGo(DK().liveIndex()); return; }
    if (name === "live") { if (dg.on && dg.live) { st.ctxMin = st.panel === "diag" ? !st.ctxMin : false; st.panel = "diag"; render(); } else openLive(); return; }
    if (name === "replay") { if (dg.on && !dg.live) { st.ctxMin = st.panel === "diag" ? !st.ctxMin : false; st.panel = "diag"; render(); } else openDiag(dg.sc || "parcours", 0); return; }
    if (name === "services" && (st.panel === "route" || st.panel === "op")) { st.panel = "services"; render(); return; }
    togglePanel(name);
  }

  // ---------------------------------------------------------------- search: identifiers and names, with feedback
  const norm = (s) => String(s).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  const INDEX = [...I.NODES, ...I.LOCALS, ...I.CLIENTS].map((n) => ({ id: n.id, name: n.label, key: norm(n.id + " " + n.label + " " + (n.func || "")) }))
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
    else if (dg.on) {
      const sc = dg.sc || (st.diag && st.diag[0]) || "parcours";
      if (dg.blind) { q.set("aveugle", "1"); q.set("diag", dg.data ? SS.blindKey(sc, dg.data.scenarios.map((x) => x.id)) : sc); } else q.set("diag", sc);
      q.set("fen", String(dg.i + 1));
    }
    if (st.panel && st.panel !== "diag" && st.panel !== "route" && st.panel !== "op") q.set("panneau", st.panel);
    if (pres.on) q.set("presentation", PR.deckHash(pres.deck, pres.i));
    const h = "#" + q.toString();
    if (location.hash !== h) { writing = true; history.replaceState(null, "", h); writing = false; }
  }
  function readHash() {
    const q = new URLSearchParams(location.hash.slice(1));
    st.mode = ["3d", "2d", "duo"].includes(q.get("vue")) ? q.get("vue") : "3d";
    st.cables = q.get("cables") === "1";
    st.diag = q.get("diag") ? [q.get("diag"), Math.max(0, (Number(q.get("fen")) || 1) - 1)] : null;
    st.live = q.has("direct");
    st.blind = q.get("aveugle") === "1";
    st.panelReq = ["infra", "services"].includes(q.get("panneau")) ? q.get("panneau") : null;
    st.presReq = q.has("presentation") ? PR.parseHash(q.get("presentation")) : null;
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
    if (t.id === "pres-open") { presToggle(); return; }
    if (d.presSeq) { const i = Number(d.presSeq); pres.map = false; if (i !== pres.i) presGo(i); else renderPres(); return; }
    if (d.presDeck) { pres.map = false; presSwitch(d.presDeck); return; }
    if (d.presTour) { pres.map = false; presSwitch("visite", Number(d.presTour)); return; }
    if ("presMap" in d) { pres.map = !pres.map; renderPres(); return; }
    if ("presNotes" in d) { pres.notes = !pres.notes; renderPres(); return; }
    if ("presResume" in d) { presResume(); return; }
    if ("presWindow" in d) { presWindow(); return; }
    if (d.presMove) { presKey({ type: "move", by: Number(d.presMove) }); return; }
    if ("presFs" in d) { presFullscreen(); return; }
    if ("presQuit" in d) { presExit(); return; }
    if (d.cycle) { dg.cycle = Number(d.cycle); renderCtx(); return; }
    if (t.id === "regie-open") { toggleRegie(); return; }
    if (t.closest("#regie") && RG.click(t, renderRegie)) return;
    if (d.dgAuto) { if (d.dgAuto === "restart") { const was = !!dg.auto; stopAuto(); diagGo(0).then(() => { if (was) autoPlay(true); }); } else autoPlay(d.dgAuto === "play"); return; }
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
      else if (a === "pres-map-close") { pres.map = false; renderPres(); }
      else if (a === "proof-close") closeProof();
      else if (a === "retry") { dg.err = null; openDiag(dg.sc || "parcours", dg.i); }
      else if (a === "reveal") { dg.revealed = true; renderCtx(); openTech("verite"); }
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
    if (d.dgStep) { stopAuto(); diagGo(Number(d.dgStep)); return; }
    if (d.dgMove) { stopAuto(); diagGo(dg.i + Number(d.dgMove)); return; }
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
    if (t.id === "home") { M.manual = false; goGeneral(); return; }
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
    // exploring by hand during the presentation shows the way back to the sequence
    M.onZoom = NET.onView = () => { if (pres.on && (M.manual || NET.manual)) renderPres(); };
    bindSplitter();
    render();
    if (st.parcours) goStep(st.step, false); else { M.zoomTo(st.zoom, false); frame2d(); }
    if (st.live) openLive(); else if (st.diag) { dg.blind = st.blind; openDiag(st.diag[0], st.diag[1]); }
    RG.init(() => { $("#regie-open").hidden = !RG.R.on; if (pres.on && DK().SEQ[pres.i].live && dg.live) RG.R.open = true; renderRegie(); });
    presChannel();
    if (st.presReq != null) presEnter(st.presReq.i, st.presReq.deck);
    document.addEventListener("click", onClick);
    document.addEventListener("change", (ev) => {
      if (ev.target.id === "goto" && ev.target.value) { goZone(ev.target.value); ev.target.blur(); }
      if (ev.target.id === "dg-scen") { stopAuto(); dg.sc = ev.target.value; dg.revealed = false; M.manual = false; diagGo(0); }
      if (ev.target.id === "dg-blind") { dg.blind = ev.target.checked; dg.revealed = false; renderCtx(); renderChrome(); writeHash(); }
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
      // presenter keys first: a sequence may have opened a technical tab or a proof, and the next one closes it
      const pk = PR.key({ key: ev.key, code: ev.code, altKey: ev.altKey, ctrlKey: ev.ctrlKey, metaKey: ev.metaKey, targetTag: ev.target.tagName }, pres.on, pres.deck);
      if (pk) { ev.preventDefault(); presKey(pk); return; }
      if (op.proof >= 0) { if (ev.key === "Escape") closeProof(); return; }
      const modal = [...document.querySelectorAll(".modal")].find((x) => !x.hidden);
      if (modal) { if (ev.key === "Escape") modal.hidden = true; return; }
      if (pres.map && ev.key === "Escape") { pres.map = false; renderPres(); return; }
      if (ev.key === "?") { $("#help").hidden = false; return; }
      if (dg.on && !dg.live && (ev.key === "ArrowRight" || ev.key === "ArrowLeft")) { stopAuto(); diagGo(dg.i + (ev.key === "ArrowRight" ? 1 : -1)); return; }
      if (dg.on && !dg.live && ev.key === " ") { ev.preventDefault(); autoPlay(!dg.auto); return; }
      if (dg.on && !dg.live && (ev.key === "v" || ev.key === "V")) { openTech("verite"); return; }
      if (ev.key === "d" || ev.key === "D") { dg.on && !dg.live ? closeDiag() : pres.on ? presGo(DK().replayIndex()) : openDiag(dg.sc || "parcours", 0); return; }
      if (ev.key === "l" || ev.key === "L") { dg.on && dg.live ? closeDiag() : pres.on ? presGo(DK().liveIndex()) : openLive(); return; }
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
      readHash();
      if (st.presReq == null && pres.on) { presExit(); return; }
      if (st.presReq != null && !pres.on) { presEnter(st.presReq.i, st.presReq.deck); return; }
      setMode(st.mode);
      if (st.live) { if (!dg.live) openLive(); }
      else if (st.diag) { dg.blind = st.blind; openDiag(st.diag[0], st.diag[1]); }
      else if (dg.on) closeDiag();                                  // the address no longer names a diagnostic: leave it
      else render();
    });
  }
  window.addEventListener("DOMContentLoaded", start);
  window.SMApp = { pres, presEnter, presExit, presGo, presResume, presDrift, st, op, select, startRoute, goStep, goGeneral, setMode, startPayment, startRecorded, startCamera, startParking, stopPayment, play, pause, opNext, opReplay, opGoStep, setPace, openProof, closeProof, opState, dg, openDiag, closeDiag, diagGo, openLive, liveFresh, livePhase, openTech, dockAction, searchFor, autoPlay, toggleRegie };
})();
