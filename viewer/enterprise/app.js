/* SmartMall Enterprise: application shell. One shared state (selection, mode, route, toggles) drives
 * the 3D building view (where) and the 2D network view (what it connects to). State lives in the URL hash.
 */
(function () {
  "use strict";
  const I = window.SMInventory, M = window.SMMall, NET = window.SMNet, PAY = window.SMPayment, CAMR = window.SMCamera, PARK = window.SMParking;
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const AREA = Object.fromEntries(I.AREAS.map((a) => [a.id, a]));

  const st = { mode: "3d", sel: null, parcours: null, step: 0, physical: true, functional: true, cables: false, zoom: "all" };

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
    for (const b of document.querySelectorAll("[data-mode]")) b.classList.toggle("on", b.dataset.mode === st.mode);
    for (const b of document.querySelectorAll("[data-parcours]")) b.classList.toggle("on", b.dataset.parcours === st.parcours);
    $("#tg-cables").classList.toggle("on", st.cables);
    $("#goto").value = st.parcours ? "" : (st.zoom || "all");
    renderInfo(); renderRoute(); renderOpPanel(); renderOpViews(); renderDiagPanel(); writeHash();
    $("#diag-open").classList.toggle("on", dg.on && !dg.live);
    $("#live-open").classList.toggle("on", dg.on && dg.live);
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
      box.classList.remove("compact");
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
      box.classList.remove("compact");
      box.innerHTML = `<div class="kind">${esc(I.LINK_LABEL[e.kind])}</div><h2>${esc(e.id)}</h2>
        <p class="func">${esc(e.state)}</p>
        <table>${(row("Relie", idLink(e.a) + " ↔ " + idLink(e.b)), row("Zone", zonePill(e.zone)),
          row("Diagnostic", e.candidate ? "Cible candidate (lien)" : "Hors des cibles"), rows)}</table>
        ${navButtons()}`;
      return;
    }
    const where = e.area ? AREA[e.area].name : "";
    if (st.parcours || op.sim) {             // during a route or an operation: the object only, so the step and buttons stay on screen
      box.classList.add("compact");
      box.innerHTML = `<div class="kind">Objet présenté · ${esc(I.KIND_LABEL[e.kind])}</div><h2>${esc(e.label)}</h2>
        <div class="eid">${esc(e.id)}</div><p class="func">${esc(e.func)}</p>
        <p class="where">${zonePill(e.zone)} ${esc(where)}</p>`;
      return;
    }
    box.classList.remove("compact");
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
    box.innerHTML = `<div class="kind">${esc(I.KIND_LABEL[e.kind])}</div><h2>${esc(e.label)}</h2><div class="eid">${esc(e.id)}</div>
      ${e.id === PAY.POS ? opButtons() : e.id === CAM_ID ? camButtons() : e.id === DOOR_ID ? parkButtons() : ""}
      <table>${rows}</table><h3>Raccordement</h3><ul class="conn">${conn}</ul>${navButtons()}`;
  }
  function opButtons() {
    const open = op.sim && (op.mode === "rec" || op.mode === "sim") ? op.mode : "";
    const tag = (m) => (open === m ? ` <em>· ouvert</em>` : "");
    return `<div class="opact">
      ${REC ? `<button class="opbtn rec ${open === "rec" ? "on" : ""}" data-op="rec">▶ Rejouer le paiement enregistré${tag("rec")}</button>
        <small>Essai réel validé dans la VM le ${esc(REC.date)} (commit ${esc(REC.commit)}), preuves consultables à chaque étape</small>` : ""}
      <button class="opbtn sim ${open === "sim" ? "on" : ""}" data-op="start">▶ Lancer un paiement test${tag("sim")}</button>
        <small>Simulation illustrative du trajet prévu, référence fictive</small></div>`;
  }
  function camButtons() {
    if (!RCAM) return "";
    const open = op.sim && op.mode === "cam";
    return `<div class="opact">
      <button class="opbtn rec ${open ? "on" : ""}" data-op="cam">▶ Rejouer l'essai caméra enregistré${open ? ` <em>· ouvert</em>` : ""}</button>
        <small>Essai réel validé dans la VM le ${esc(RCAM.date)} (commit ${esc(RCAM.commit)}) : image ${String(RCAM.sequence).padStart(3, "0")}
        enregistrée par le NVR puis consultée depuis PC-SEC, preuves consultables à chaque étape</small></div>`;
  }
  function parkButtons() {
    if (!RPARK) return "";
    const open = op.sim && op.mode === "park";
    return `<div class="opact">
      <button class="opbtn rec ${open ? "on" : ""}" data-op="park">▶ Rejouer l'essai barrière enregistré${open ? ` <em>· ouvert</em>` : ""}</button>
        <small>Essai réel validé dans la VM le ${esc(RPARK.date)} (commit ${esc(RPARK.commit)}) : badge réseau coupé, badge refusé,
        commande distante depuis PC-SEC ; preuves consultables à chaque étape</small></div>`;
  }
  function navButtons() {
    return `<div class="navb"><button data-mode="3d" class="${st.mode === "3d" ? "on" : ""}">Où est-il ? (bâtiment)</button>` +
           `<button data-mode="2d" class="${st.mode === "2d" ? "on" : ""}">À quoi est-il relié ? (réseau)</button></div>`;
  }

  // ---------------------------------------------------------------- guided routes
  const FLOW_COLORS = ["#e8590c", "#7048e8"];
  function renderRoute() {
    const box = $("#route");
    const p = route();
    document.body.classList.toggle("routing", !!p);
    if (!p) { box.hidden = true; return; }
    box.hidden = false;
    const s = p.steps[st.step], n = p.steps.length;
    const flows = s.flows.map((i) => { const f = p.functional[i];
      return `<span class="fl" title="${esc(f.path.join(" → "))}"><i style="background:${FLOW_COLORS[i]}"></i>${esc(f.name)} : chemin principal prévu</span>`; }).join("");
    const dots = p.steps.map((q, i) => `<button class="dot ${i === st.step ? "cur" : i < st.step ? "done" : ""}" data-step="${i}" title="${esc(q.title)}">${i + 1}</button>`).join("");
    box.innerHTML = `<div class="rhead"><b>Parcours ${esc(p.name)}</b><span class="dots">${dots}</span>
        <button class="close" data-close-route title="Quitter le parcours (Échap)">✕</button></div>
      <div class="stitle">Étape ${st.step + 1} / ${n} · ${esc(s.title)}</div>
      <p class="stext">${esc(s.text)}</p>
      ${flows ? `<div class="flows">${flows}</div>` : ""}
      <div class="rnav"><button data-step-move="-1" ${st.step === 0 ? "disabled" : ""}>◀ Précédent</button>
        <button class="next" data-step-move="1" ${st.step === n - 1 ? "disabled" : ""}>Suivant ▶</button></div>
      <div class="rtg"><button class="tg ${st.physical ? "on" : ""}" data-tg="physical"><i class="sw-phys"></i>Câblage</button>
        <button class="tg ${st.functional ? "on" : ""}" data-tg="functional"><i class="sw-func"></i>Chemin principal prévu</button></div>`;
  }

  // ---------------------------------------------------------------- operation: payment from POS-A
  // Two modes share one controller and one state (event k, progress t), so both views always show the
  // same transaction at the same point:
  //   "sim": "Lancer un paiement test", an illustrative simulation of the planned path (fictitious reference);
  //   "rec": "Rejouer le paiement enregistré", trial 1 of commit 2471f77 replayed from its embedded evidence,
  //          in four reading steps, each with its proof. Animation pace is a reading choice, never a timing.
  //   "cam": "Rejouer l'essai caméra enregistré", the camera trial of commit 67fe39d (camera.js), same controller.
  //   "park": "Rejouer l'essai barrière enregistré", the parking trial of commit 12d4c53 (parking.js), same controller.
  const REC = window.SMRecordedPayment || null, RCAM = window.SMRecordedCamera || null, RPARK = window.SMRecordedParking || null;
  const DOOR_ID = PARK ? PARK.DOOR : "DOOR-PARKING";
  const PARK_VIEW = [2, -1, 68, 51];                 // building framing: security post, IoT room, server room and parking
  const CAM_ID = CAMR ? CAMR.CAMERA : "CAM-ENTREE";
  const op = { mode: "sim", sim: null, rec: null, k: 0, t: 0, playing: false, timer: null, last: 0,
               pace: "pas", proof: -1, shownKey: "" };
  const OP_VIEW = [7, -11, 86, 14];                  // building framing: POS-A to the simulated Internet
  const CAM_VIEW = [10, -2, 71, 38];                 // building framing: entrance, security post and server room
  const opMod = () => (op.mode === "cam" ? CAMR : op.mode === "park" ? PARK : PAY);
  const opOwner = () => (op.mode === "cam" ? CAM_ID : op.mode === "park" ? DOOR_ID : PAY.POS);
  const opPaths = () => (op.mode === "cam" || op.mode === "park" ? op.rec.paths : [PAY.PATH]);
  const opNodes = () => (op.mode === "cam" || op.mode === "park" ? op.rec.nodes : PAY.PATH);
  const opView = () => (op.mode === "cam" ? CAM_VIEW : op.mode === "park" ? PARK_VIEW : OP_VIEW);
  const HOP_MS = 1400, DWELL_MS = 2600;
  const PACES = { pas: { name: "Pas à pas", f: 1, stop: true }, lent: { name: "Lent", f: 1.8, stop: false }, normal: { name: "Continu", f: 1, stop: false } };
  const MILESTONES = [["start", "Demande créée"], ["aller", "Aller"], ["accept", "Acceptée par le service"], ["retour", "Retour"], ["confirm", "Confirmée à la caisse"]];

  function opState() { return op.sim ? opMod().stateAt(op.sim, op.k, op.t) : null; }
  const recStep = () => (op.rec ? opMod().recordedStepOf(op.rec, op.k) : -1);
  function startPayment() { openOp("sim"); }
  function startRecorded() { if (REC) openOp("rec"); }
  function startCamera() { if (RCAM && CAMR) openOp("cam"); }
  function startParking() { if (RPARK && PARK) openOp("park"); }
  function openOp(mode) {
    pause();
    op.mode = mode; op.proof = -1;
    st.parcours = null; st.sel = opOwner();
    op.rec = mode === "rec" ? PAY.buildRecorded(REC) : mode === "cam" ? CAMR.buildRecorded(RCAM) : mode === "park" ? PARK.buildRecorded(RPARK) : null;
    op.sim = op.rec ? op.rec.sim : PAY.build(PAY.newRef());
    op.k = 0; op.t = 0;
    if (st.mode !== "2d") M.zoomRect(opView(), true);
    render(); frame2d(); play();
  }
  function stopPayment() { pause(); op.sim = null; op.rec = null; op.proof = -1; renderProof(); render(); }
  function play() {
    if (!op.sim) return;
    const last = op.sim.events.length - 1;
    if (op.k === last && op.t >= 1) { op.k = 0; op.t = 0; }
    else if (op.t >= 1) { op.k++; op.t = 0; }      // resume after a pause at the end of an event or step
    op.playing = true; op.last = performance.now();
    clearInterval(op.timer); op.timer = setInterval(tick, 40);
    renderOpPanel(); renderOpViews();
  }
  function pause() { op.playing = false; clearInterval(op.timer); op.timer = null; if (op.sim) { renderOpPanel(); renderOpViews(); } }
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
    renderOpPanel(); renderOpViews();
  }
  // "Étape suivante": simulation, finish the current event or show the next one finished;
  // recorded replay, show the current reading step finished, then the next one.
  function opNext() {
    pause();
    if (op.rec) {
      const i = recStep(), s = op.rec.steps[i];
      if (op.k < s.to || op.t < 1) { op.k = s.to; op.t = 1; }
      else if (i < op.rec.steps.length - 1) { op.k = op.rec.steps[i + 1].to; op.t = 1; }
    } else if (op.t < 1) op.t = 1;
    else if (op.k < op.sim.events.length - 1) { op.k++; op.t = 1; }
    renderOpPanel(); renderOpViews();
  }
  function opGoStep(i) { pause(); op.k = op.rec.steps[i].to; op.t = 1; renderOpPanel(); renderOpViews(); }
  function opReplay() { op.k = 0; op.t = 0; play(); }
  function setPace(p) { if (PACES[p]) { op.pace = p; op.shownKey = ""; renderOpPanel(); } }

  function renderOpViews() {
    const v = opState();
    M.renderOp(v); NET.renderOp(v);
    document.body.classList.toggle("operating", !!v);
    document.body.classList.toggle("op-rec", !!v && !!op.rec);
    $(".opbanner").innerHTML = op.rec
      ? (op.rec.meta ? esc(op.rec.meta.banner) : `Paiement enregistré · essai réel · commit ${esc(op.rec.rec.commit)}`)
      : "Simulation illustrative · trajet prévu";
  }
  function renderOpPanel() {
    const box = $("#op");
    const v = opState();
    if (!v) { box.hidden = true; op.shownKey = ""; return; }
    const key = [op.mode, op.k, op.t >= 1, op.playing, op.pace, !!v.received].join("|");
    if (key === op.shownKey && !box.hidden) return;                                // rebuild only on change
    op.shownKey = key; box.hidden = false;
    box.classList.toggle("rec", !!op.rec);
    const finished = v.done && op.t >= 1;
    const nav = `<div class="onav"><button data-op="toggle" ${finished ? "disabled" : ""}>${op.playing ? "⏸ Pause" : (finished ? "Terminé ✓" : "▶ Lecture")}</button>
        <button data-op="next" ${finished ? "disabled" : ""}>Étape suivante ⏭</button>
        <button data-op="replay">↺ Rejouer</button></div>`;
    const stat = `<div class="ostat"><div class="pos ${v.pos}"><small>Caisse POS-A</small><b>${esc(v.posText)}</b></div>
        <div class="srv ${v.srv}"><small>Service de paiement</small><b>${esc(v.srvText)}</b></div></div>`;
    if (op.rec) { box.innerHTML = recPanel(v, nav); return; }   // statuses stay on the map callouts
    const ev = op.sim.events, e = v.event, n = ev.length;
    const phase = e.kind === "hop" ? e.dir : e.kind;
    const ms = MILESTONES.map(([id, name]) => {
      const idx = ev.findIndex((x) => (x.kind === "hop" ? x.dir : x.kind) === id);
      const cls = id === phase ? "cur" : op.k > idx ? "done" : "";
      return `<li class="${cls}">${esc(name)}</li>`;
    }).join("");
    box.innerHTML = `<div class="ohead"><b>Paiement test · POS-A</b>
        <button class="close" data-op="close" title="Terminer (Échap)">✕</button></div>
      <div class="omention">Mode ouvert : simulation illustrative · trajet prévu</div>
      <div class="oref">Référence fictive <code>${esc(op.sim.ref)}</code></div>
      <ol class="oms">${ms}</ol>
      <div class="ostep">Étape ${op.k + 1} / ${n} · ${esc(e.title)}</div>
      <p class="otext">${esc(e.text)}</p>${stat}${nav}`;
  }
  function recPanel(v, nav) {
    const R = op.rec, i = recStep(), s = R.steps[i], e = v.event;
    const dots = R.steps.map((q, j) => `<li class="${j === i ? "cur" : j < i ? "done" : ""}"><button data-rstep="${j}" title="${esc(q.title)}">${j + 1}</button><span>${esc(q.title)}</span></li>`).join("");
    const now = e.kind === "hop" ? `Passage ${e.from} → ${e.to} · ${e.capture} observé` : esc(e.title);
    const paces = Object.entries(PACES).map(([id, p]) => `<button data-pace="${id}" class="${op.pace === id ? "on" : ""}">${p.name}</button>`).join("");
    const meta = R.meta || { title: "Paiement enregistré · POS-A", mention: "Mode ouvert : rejeu de l'essai réel enregistré", refLabel: "Réf.", ref: R.rec.reference,
                             note: "Choix d'affichage, pas la durée réelle de l'essai. Passages observés aux 5 points de capture ; l'acheminement dans chaque équipement est déduit." };
    if (v.received) return `<div class="ohead"><b>${esc(meta.title)}</b>
        <button class="close" data-op="close" title="Terminer (Échap)">✕</button></div>
      <ol class="rsteps">${dots}</ol>
      <div class="ostep">Étape ${i + 1} / ${R.steps.length} · ${esc(s.title)}</div>
      ${receivedCard(v.received)}
      <div class="onow"><span>Captures, journaux et empreintes</span>
        <button class="proofbtn" data-proof="${i}">📄 Voir la preuve</button></div>
      ${nav}`;
    return `<div class="ohead"><b>${esc(meta.title)}</b>
        <button class="close" data-op="close" title="Terminer (Échap)">✕</button></div>
      <div class="omention">${esc(meta.mention)}</div>
      <div class="oref">${esc(meta.refLabel)} <code>${esc(meta.ref)}</code></div>
      <ol class="rsteps">${dots}</ol>
      <div class="ostep">Étape ${i + 1} / ${R.steps.length} · ${esc(s.title)}</div>
      <p class="otext">${esc(s.text)}</p>
      <div class="onow"><span>${now}</span>
        <button class="proofbtn" data-proof="${i}">📄 Voir la preuve</button></div>
      ${nav}
      <div class="opace"><span>Rythme de lecture :</span>${paces}</div>
      <p class="onote">${esc(meta.note)}</p>`;
  }
  // Camera replay, last step: the PNG PC-SEC really received, its measured age and the three fingerprints.
  const sec = (x) => x.toFixed(3).replace(".", ",") + " s";
  function receivedCard(r) {
    const rows = r.copies.map((c) => `<tr><th>${esc(c.who)}</th><td><code>${esc(c.sha.slice(0, 16))}…</code></td><td class="${c.ok ? "ok" : "ko"}">${c.ok ? "✓" : "✗"}</td></tr>`).join("");
    return `<div class="orecv ${r.ok ? "ok" : "ko"}">
      <figure><img src="${r.png}" width="${r.width}" height="${r.height}" alt="Image ${r.sequence} de ${esc(r.camera)} reçue par PC-SEC">
        <figcaption>PNG reçu par PC-SEC · ${r.width}×${r.height} · lu dans l'image : ${esc(r.text.camera)}, n° ${esc(r.text.sequence)}</figcaption></figure>
      <div class="oage"><b>Âge à la consultation : ${sec(r.ageS)}</b><span>seuil de l'essai ${sec(r.thresholdS)} · ${r.fresh ? "image récente ✓" : "trop ancienne ✗"}</span></div>
      <table class="osha"><caption>SHA-256 recalculé par la visionneuse</caption>${rows}</table>
      <div class="overdict">${r.ok ? "Même empreinte que les copies de la caméra et du NVR ✓" : "Empreintes différentes ✗"}</div></div>`;
  }

  // Proof window: the excerpts of the evidence behind one reading step, embedded in recorded_payment.js.
  function renderProof() {
    const box = $("#proof");
    if (!op.rec || op.proof < 0) { box.hidden = true; return; }
    const R = op.rec, s = R.steps[op.proof];
    const marks = R.meta ? R.meta.marks : [R.rec.reference, "vlan 31", R.privateSource, R.natSource, "seq " + R.seq, "Paiement confirmé", "acceptée", "to:198.51.100.2"];
    const rx = new RegExp(marks.map((m) => m.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|"), "g");
    const hl = (l) => esc(l).replace(rx, (m) => `<mark>${m}</mark>`);
    const res = R.sim.result;
    const body = (p) => {
      if (p.kind === "png") return `<div class="ppng"><img src="${res.png}" alt="PNG reçu par PC-SEC">
          <table><tr><th>Lu dans l'image (texte PNG)</th><td>${Object.entries(res.text).map(([k, x]) => `${esc(k)} = <code>${esc(x)}</code>`).join("<br>")}</td></tr>
          <tr><th>Produite</th><td><code>${esc(res.produced)}</code></td></tr><tr><th>Consultée</th><td><code>${esc(res.consulted)}</code></td></tr>
          <tr><th>Âge</th><td><b>${sec(res.ageS)}</b> (journal de PC-SEC : ${sec(res.loggedAgeS)}), seuil de l'essai ${sec(res.thresholdS)}</td></tr></table></div>`;
      if (p.kind === "hashes") return `<table class="phash">
          ${res.copies.map((c) => `<tr><th>Copie ${esc(c.who)}<small>${esc(c.file)}</small></th><td><code>${hl(c.sha)}</code></td><td class="${c.ok ? "ok" : "ko"}">${c.ok ? "✓" : "✗"}</td></tr>`).join("")}
          ${res.refs.map((c) => `<tr><th>${esc(c.who)}<small>${esc(c.file)}</small></th><td><code>${hl(c.sha)}</code></td><td class="${c.ok ? "ok" : "ko"}">${c.ok ? "✓" : "✗"}</td></tr>`).join("")}</table>
          <p>Les trois copies sont recalculées ici depuis leurs octets, embarqués dans la visionneuse ; les trois empreintes journalisées sont recopiées des fichiers.</p>`;
      return `<pre>${p.lines.map(hl).join("\n")}</pre>`;
    };
    const items = s.proofs.map((p) => `<section><h4>${esc(p.title)}</h4>
        ${p.why ? `<p>${esc(p.why)}</p>` : ""}
        ${body(p)}
        <div class="pfile">Fichier : <code>${esc(p.file)}</code>${p.total ? ` · extrait, ${p.lines.length} ${p.unit || "ligne"}${p.lines.length > 1 ? "s" : ""} sur ${p.total}` : ""}</div></section>`).join("");
    box.innerHTML = `<div class="pcard" role="dialog" aria-modal="true" aria-label="Preuve de l'étape ${op.proof + 1}">
        <div class="phead"><b>Preuve · étape ${op.proof + 1} / ${R.steps.length} · ${esc(s.title)}</b>
          <button class="close" data-proof-close title="Fermer (Échap)">✕</button></div>
        <div class="pmeta">Essai 1 du ${esc(R.rec.date)}, VM ${esc(R.rec.vm)} · commit ${esc(R.rec.commit)} ·
          extraits recopiés des preuves du dépôt, consultables hors ligne. Compte rendu : <code>${esc(R.rec.report)}</code></div>
        <div class="pbody">${items}</div>
        <div class="pnav"><button data-proof="${op.proof - 1}" ${op.proof === 0 ? "disabled" : ""}>◀ Preuve précédente</button>
          <button data-proof="${op.proof + 1}" ${op.proof === R.steps.length - 1 ? "disabled" : ""}>Preuve suivante ▶</button></div></div>`;
    box.hidden = false;
    box.querySelector(".pbody").scrollTop = 0;
  }
  function openProof(i) { if (!op.rec) return; pause(); op.proof = Math.max(0, Math.min(op.rec.steps.length - 1, i)); renderProof(); }
  function closeProof() { op.proof = -1; renderProof(); }

  // ---------------------------------------------------------------- diagnostic replay (phase 7.1)
  // Recorded collector windows are sent, one at a time and with only the input of the contract, to the replay
  // server (scripts/replay_server_7_1.py), which runs Diagnostician() loaded once. The answer alone drives the
  // marks of both views (SMDiagnostic.marks). The ground truth is fetched from its own route, only when the
  // presenter opens its box, and is never read by highlight() or by the framing.
  const DG = window.SMDiagnostic;
  const dg = { on: false, sc: null, i: 0, data: null, server: null, out: null, inf: null, rtt: null, err: null,
               busy: false, seq: 0, showTruth: false, truth: null,
               live: false, es: null, timer: null, etat: null, lastEv: null, liveStart: 0, ev: null, hist: [], ifOwner: null };
  const dgScen = () => (dg.data ? dg.data.scenarios.find((s) => s.id === dg.sc) : null);
  async function dgFetch(url, opt) {
    const r = await fetch(url, Object.assign({ cache: "no-store" }, opt || {}));
    if (!r.ok) throw new Error(`${url} : HTTP ${r.status}`);
    return r.json();
  }
  function diagHighlight() {
    const k = DG.marks(dg.out), related = new Set(k.related);
    for (const id of k.marks.keys()) if (I.get(id) && I.get(id).type !== "link") related.add(id);
    const any = k.marks.size > 0;
    return { sel: null, related, links: k.links, flows: [], showAll: st.cables, focus: any, route: any,
             diag: k.marks, unmeasured: DG.unmeasured(dg.out, dg.live ? dg.ifOwner : dg.data && dg.data.interfaces) };
  }
  async function openDiag(sc, i) {
    if (op.sim) stopPayment();
    if (dg.live) stopLive();
    st.parcours = null; st.sel = null; dg.on = true; dg.err = null;
    render();
    if (!dg.data) {
      try { [dg.data, dg.server] = await Promise.all([dgFetch(DG.API.replays), dgFetch(DG.API.state)]); }
      catch (e) { dg.err = String(e.message || e); render(); return; }
    }
    if (!dg.on) return;
    if (dg.showTruth && !dg.truth) dg.truth = await dgFetch(DG.API.truth).catch((e) => ({ erreur: String(e.message || e) }));
    dg.sc = (dg.data.scenarios.find((s) => s.id === sc) || dg.data.scenarios[0]).id;
    diagGo(i || 0);
  }
  function leaveDiag() { stopLive(); dg.on = false; dg.seq++; dg.out = null; dg.busy = false; }
  function closeDiag() { leaveDiag(); render(); M.zoomTo(st.zoom, true); NET.reset(); }

  // ---------------------------------------------------------------- live mode (phase 7.2)
  // The live server (scripts/live_server_7_2.py) follows the collector of the VM, diagnoses every window when it
  // arrives, with the same Diagnostician, and pushes it here (Server-Sent Events). The browser only draws: the
  // diagnostic output alone drives the marks, as in the replay. Freshness comes from the server every second; if the
  // server itself falls silent the browser says so. A stale screen never turns healthy by itself: only a new
  // window does.
  function liveFresh() {
    if (dg.lastEv == null && Date.now() - dg.liveStart > DG.SILENT_MS) return "interrompu";
    return DG.liveFreshness(dg.etat, dg.lastEv, Date.now());
  }
  function openLive() {
    if (op.sim) stopPayment();
    leaveDiag();
    st.parcours = null; st.sel = null;
    Object.assign(dg, { on: true, live: true, etat: null, lastEv: null, liveStart: Date.now(), ev: null, hist: [], err: null });
    render(); NET.reset(); M.zoomTo("all", true);
    const snapshot = (x) => {
      dg.lastEv = Date.now();
      dg.etat = x.etat; dg.hist = x.historique || []; dg.ifOwner = x.interfaces; dg.server = x.serveur; dg.clock = x.horloge;
      // a new server (restarted) may have no window yet: forget what the previous one showed
      if (x.derniere) liveWindow(x.derniere, false); else { dg.ev = null; dg.out = null; render(); }
    };
    if (/capture=1/.test(location.hash)) {            // screenshots: one read of the state, no stream
      dgFetch(DG.API.live.state).then(snapshot).catch(() => render());
      return;
    }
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
      if (liveFresh() !== before) render(); else renderDiagPanel();
    });
    dg.timer = setInterval(() => { if (dg.live) renderDiagPanel(); }, 1000);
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
    // the time is taken in the frame callback (the views are drawn), then sent: a throttled timer never delays it
    const post = (t) => fetch(DG.API.live.shown, { method: "POST", headers: { "Content-Type": "application/json" },
                                                   body: JSON.stringify({ n: ev.n, t_affiche: t / 1000 }) }).catch(() => {});
    if (document.hidden) post(Date.now()); else requestAnimationFrame(() => post(Date.now()));
  }
  const hhmmss = (t) => new Date(t * 1000).toLocaleTimeString("fr-FR");
  function renderLivePanel(box, ban) {
    const f = liveFresh(), F = DG.FRESH[f], ev = dg.ev, kind = DG.kind(dg.out), now = Date.now() / 1000;
    const stale = f !== "a_jour";
    document.body.dataset.diag = kind; document.body.dataset.flux = f;
    const age = ev ? DG.ago(now - ev.t_fin) : "";
    ban.innerHTML = `<b>DIRECT · VM SmartMall</b> · ` + (f === "a_jour" ? `fenêtre n° ${ev.n} fermée ${age}`
      : `<b>${F.tag}</b>${ev ? ` · dernière fenêtre n° ${ev.n} fermée ${age}` : ""}`);
    const head = `<div class="dhead"><b>Diagnostic · direct</b><button class="close" data-dg="close" title="Quitter le direct (Échap)">✕</button></div>
      <div class="dmention live">Mode direct : fenêtres successives du collecteur de la VM SmartMall, diagnostiquées à leur fermeture. Seules les mesures du collecteur entrent dans le diagnostic et le surlignage.</div>`;
    const miss = dg.etat && dg.etat.manquantes && dg.etat.manquantes.length ? `<small>Fenêtre${dg.etat.manquantes.length > 1 ? "s" : ""} manquante${dg.etat.manquantes.length > 1 ? "s" : ""} : n° ${dg.etat.manquantes.join(", ")}</small>` : "";
    const status = `<div class="dfresh ${f}"><b>${F.tag}</b><span>${F.text}</span>
      ${ev ? `<small>Fenêtre n° ${ev.n} · fermée à ${hhmmss(ev.t_fin)} · ${age}</small>` : ""}${miss}</div>`;
    const strip = dg.hist.length ? `<div class="dhist"><span>Fenêtres</span>${dg.hist.slice(-14).map((h) =>
      `<i class="h-${h.type}${ev && h.n === ev.n ? " cur" : ""}" title="n° ${h.n} · ${DG.HIST[h.type] || h.type}${h.cause ? " · " + esc(h.cause) : ""}">${h.n}</i>`).join("")}</div>` : "";
    if (!ev) {
      const none = dg.lastEv == null && f === "interrompu";
      box.innerHTML = head + status + strip + (none ? `<div class="dcard absent"><b>Serveur direct non joint</b>
        <p>Le direct a besoin du processus Python qui suit le collecteur de la VM. Lancez :</p>
        <code>python scripts/live_server_7_2.py --demarrer</code><p>puis ouvrez <code>http://127.0.0.1:8767/#direct</code>.</p></div>`
        : `<div class="dcard busy">Aucune fenêtre diagnostiquée pour l'instant.</div>`) +
        (f === "interrompu" ? `<div class="dcard absent"><b>VM indisponible ?</b><span>Solution de secours : le rejeu des fenêtres
          enregistrées, servi par le même processus.</span><button data-dg="fallback">Passer au rejeu (touche D)</button></div>` : "");
      return;
    }
    const staleNote = stale ? `<div class="dstale">Diagnostic de la fenêtre n° ${ev.n}, fermée ${age} : dernier état connu, plus garanti. Il ne sera remplacé que par une nouvelle fenêtre valide.</div>` : "";
    box.innerHTML = head + status + strip + staleNote + `<div class="${stale ? "dold" : ""}">` + diagCard(kind, stale) + diagHyp() + diagUnav() + `</div>` + diagLiveTimes();
  }
  function diagLiveTimes() {
    const ev = dg.ev, m = dg.server && dg.server.modele;
    if (!ev || !m) return "";
    const s = (x) => DG.num(x, 2);
    return `<div class="dmodel">Modèle <b>${esc(m.version)}</b> figé en <code>${esc(m.gel)}</code> · seuil ${DG.num(m.seuil_detection, 6)}, chargé une fois par le serveur
      <br>Fenêtre n° ${ev.n} : fermée → publiée par la VM ${s(ev.t_publie - ev.t_fin)} s · → reçue ${s(ev.t_recu - ev.t_publie)} s · inférence ${DG.num(ev.inference_ms, 1)} ms
      ${dg.clock ? `<br>Horloges : VM − poste = ${DG.num(dg.clock.decalage_vm_moins_local_s, 3)} s (± ${DG.num((dg.clock.incertitude_s || 0) * 1000, 1)} ms), déjà corrigé` : ""}</div>`;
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
  }
  async function toggleTruth() {
    dg.showTruth = !dg.showTruth;
    if (dg.showTruth && !dg.truth) { try { dg.truth = await dgFetch(DG.API.truth); } catch (e) { dg.truth = { erreur: String(e.message || e) }; } }
    renderDiagPanel(); writeHash();
  }
  function frameDiag(animate) {
    const ids = DG.frame(dg.out), rect = DG.worldRect(ids);
    if (ids.length) { NET.frameIds(ids, st.mode === "duo", 30); if (st.mode !== "2d") M.zoomRect(rect, animate); }
    else { NET.reset(); if (st.mode !== "2d") M.zoomTo("all", animate); }
  }
  const SRC = DG ? DG.SOURCES : {};
  function renderDiagPanel() {
    const box = $("#diag");
    document.body.classList.toggle("diagnosing", dg.on);
    const ban = $(".diagbanner");
    document.body.classList.toggle("live", dg.on && dg.live);
    if (!dg.on) { box.hidden = true; ban.textContent = ""; delete document.body.dataset.flux; return; }
    box.hidden = false;
    if (dg.live) { renderLivePanel(box, ban); return; }
    delete document.body.dataset.flux;
    const s = dgScen(), kind = DG.kind(dg.out);
    document.body.dataset.diag = dg.busy ? "busy" : kind;
    const mod = s && s.etapes[dg.i].modification;
    ban.innerHTML = `<b>REJEU</b> · fenêtre enregistrée du collecteur${s ? ` ${dg.i + 1} / ${s.etapes.length}` : ""}${mod ? ", modifiée pour la démo" : ""} · pas le réseau en direct` +
      (kind === "insuffisante" ? " · <b>entrée insuffisante</b>" : "");
    const head = `<div class="dhead"><b>Diagnostic · rejeu</b><button class="close" data-dg="close" title="Quitter le rejeu (Échap)">✕</button></div>
      <div class="dmention">Mode rejeu : fenêtres du collecteur enregistrées pendant les essais, pas le réseau en direct</div>`;
    if (dg.err && !dg.data) {
      box.innerHTML = head + `<div class="dcard absent"><b>Serveur de diagnostic non joint</b>
        <p>Le rejeu a besoin du processus Python qui charge le modèle figé. Lancez :</p>
        <code>python scripts/replay_server_7_1.py</code><p>puis ouvrez <code>http://127.0.0.1:8767/</code>.</p>
        <small>${esc(dg.err)}</small><button data-dg="retry">Réessayer</button></div>`;
      return;
    }
    if (!s) { box.innerHTML = head + `<div class="dcard busy">Chargement des scénarios…</div>`; return; }
    const scen = dg.data.scenarios.map((x, j) => `<button data-dg-sc="${x.id}" class="${x.id === dg.sc ? "on" : ""}" title="${esc(x.texte)}">${j + 1}. ${esc(x.titre)}</button>`).join("");
    const dots = s.etapes.map((q, j) => `<button class="dot ${j === dg.i ? "cur" : ""}" data-dg-step="${j}">${j + 1}</button>`).join("");
    const nav = `<div class="dsteps"><span>Fenêtre</span>${dots}
        <span class="dmv"><button data-dg-move="-1" ${dg.i === 0 ? "disabled" : ""}>◀ Précédente</button>
        <button class="next" data-dg-move="1" ${dg.i === s.etapes.length - 1 ? "disabled" : ""}>Suivante ▶</button></span></div>`;
    const modNote = mod ? `<p class="dmod">Entrée modifiée : ${esc(mod)}.</p>` : "";
    box.innerHTML = head + `<div class="dscen">${scen}</div><p class="dtext">${esc(s.texte)}</p>${modNote}${nav}` +
      diagCard(kind) + diagHyp() + diagUnav() + diagModel() + diagTruth();
  }
  function problems(list) { return `<ul class="dprob">${list.map((p) => `<li><code>${esc(p.champ)}</code> ${esc(p.message)}</li>`).join("")}</ul>`; }
  function diagCard(kind, stale) {
    if (dg.busy) return `<div class="dcard busy">Diagnostic de la fenêtre en cours…</div>`;
    if (dg.err) return `<div class="dcard absent"><b>Échec de l'appel au diagnostic</b><small>${esc(dg.err)}</small><button data-dg="retry">Réessayer</button></div>`;
    const o = dg.out, det = DG.detectionText(o);
    if (kind === "sain") return `<div class="dcard ok"><b>${stale ? "Dernier état connu : pas d'alerte" : "Pas d'alerte"}</b><span>Le détecteur ne signale pas de panne · ${esc(det)}</span></div>`;
    if (kind === "insuffisante") return `<div class="dcard short"><b>Entrée insuffisante · aucun diagnostic</b>
        <span>La fenêtre respecte le format, mais sort de ce que le modèle a vu à l'entraînement : il ne se prononce pas, et rien n'est surligné.</span>${problems(o.problemes)}</div>`;
    if (kind === "invalide") return `<div class="dcard bad"><b>Entrée invalide · aucun diagnostic</b>${problems(o.problemes)}</div>`;
    const grp = kind === "paire" ? `<div class="dgroup"><small>Cause acceptée : paire indiscernable</small><b>${esc(DG.groupText(o))}</b>
        <span>Les mesures du contrat ne séparent pas ces deux causes : vérifier les deux sur place.</span></div>` : "";
    return `<div class="dcard alert"><b>${stale ? "Dernier état connu : alerte" : "Alerte : panne détectée"}</b><span>${esc(det)}</span></div>${grp}`;
  }
  function diagHyp() {
    const H = DG.hypotheses(dg.out);
    if (!H.length) return "";
    const li = H.map((h) => `<li class="r${h.inGroup ? 1 : h.rank}${h.inGroup ? " grp" : ""}"><i>${h.rank}</i>
        <div><b>${esc(h.text)}</b><small><a href="#" class="idl" data-dg-goto="${h.target}">${esc(h.target)}</a> · ${esc(h.family.toLowerCase().replace("_", " "))}${h.inGroup ? " · dans la paire acceptée" : ""}</small>
</div>
        <em title="Score du modèle">${DG.num(h.score, 4)}</em></li>`).join("");
    return `<h3>Trois hypothèses classées</h3><ol class="dhyp">${li}</ol>
      <p class="dnote">Scores du modèle (forêt figée, moyenne des 200 arbres) : chaque cause est notée à part, les scores ne somment pas à 1 et ne sont pas des probabilités.</p>`;
  }
  function diagUnav() {
    const o = dg.out;
    if (!o || dg.busy) return "";
    const u = o.mesures_indisponibles, rows = [];
    if (u.sources.length) rows.push(["Sources", u.sources.map((x) => `<span class="chip" title="${esc(SRC[x] || "")}">${esc(x)}</span>`).join("")]);
    if (u.equipements.length) rows.push(["Équipements", u.equipements.map((x) => `<span class="chip eq">${esc(x)}</span>`).join("")]);
    if (u.interfaces.length) rows.push([`Interfaces (${u.interfaces.length} / 42)`, u.interfaces.length > 8 ? `<span class="chip">toutes sans compteur</span>`
                                        : u.interfaces.map((x) => `<span class="chip">${esc(x)}</span>`).join("")]);
    if (u.nat.length) rows.push(["Compteurs NAT", u.nat.map((x) => `<span class="chip">${esc(x)}</span>`).join("")]);
    if (u.acl.length) rows.push(["Compteurs ACL", u.acl.map((x) => `<span class="chip">${esc(x)}</span>`).join("")]);
    const body = rows.length ? `<table class="dunav">${rows.map(([k, v]) => `<tr><th>${k}</th><td>${v}</td></tr>`).join("")}</table>
        ${u.sources.length ? `<p class="dnote">${u.sources.map((x) => `${esc(x)} : ${esc(SRC[x] || "")}`).join(" · ")}</p>` : ""}`
      : `<p class="dnote">Toutes les mesures du contrat sont disponibles dans cette fenêtre.</p>`;
    return `<h3>Mesures indisponibles</h3>${body}`;
  }
  function diagModel() {
    const m = dg.server && dg.server.modele;
    if (!m) return "";
    const st2 = dg.server.inferences;
    return `<div class="dmodel">Modèle <b>${esc(m.version)}</b> figé en <code>${esc(m.gel)}</code> · seuil ${DG.num(m.seuil_detection, 6)} · ${m.paires_indiscernables} paires indiscernables
      ${dg.inf != null ? `<br>Cette fenêtre : inférence ${DG.num(dg.inf, 1)} ms dans le serveur${dg.rtt >= dg.inf ? `, aller-retour ${DG.num(dg.rtt, 1)} ms` : ""}` : ""}
      ${st2 ? ` · médiane ${DG.num(st2.mediane_ms, 1)} ms sur ${st2.n} appels` : ""}
      <br>Modèle chargé une fois en ${DG.num(dg.server.chargement_modele_s, 2)} s par le serveur.</div>`;
  }
  const PHASE = { w01: "avant la panne", w02: "pendant la panne", w03: "après le rétablissement" };
  const LABEL = { sain: "réseau sain", panne: "panne en cours", retabli: "panne levée, réseau rétabli" };
  function diagTruth() {
    const btn = `<button class="dtbtn" data-dg="truth">${dg.showTruth ? "Masquer" : "Afficher"} la vérité terrain <small>(touche V)</small></button>`;
    if (!dg.showTruth) return `<div class="dtruth closed">${btn}</div>`;
    if (!dg.truth) return `<div class="dtruth">${btn}<p>Chargement…</p></div>`;
    if (dg.truth.erreur) return `<div class="dtruth">${btn}<p>${esc(dg.truth.erreur)}</p></div>`;
    const s = dgScen(), t = dg.truth.etapes[`${s.id}/${s.etapes[dg.i].id}`];
    if (!t) return `<div class="dtruth">${btn}</div>`;
    let rank = "";
    if (t.scenario && dg.out && dg.out.causes) {
      const c = dg.out.causes.find((x) => x.cause === t.scenario);
      rank = c ? `rang ${c.rang} dans le classement du modèle` : (DG.kind(dg.out) === "sain" ? "non détectée" : "hors des trois premières");
    }
    return `<div class="dtruth">${btn}<div class="dttag">Hors inférence · affichée à part pour expliquer le scénario · jamais envoyée au modèle, ne pilote pas le surlignage</div>
      <table><tr><th>Moment</th><td>${esc(PHASE[t.fenetre_du_pilote] || t.fenetre_du_pilote)} · ${esc(LABEL[t.etiquette] || t.etiquette)}</td></tr>
      <tr><th>Panne injectée</th><td>${t.scenario ? `<code>${esc(t.scenario)}</code>${rank ? ` · ${esc(rank)}` : ""}` : "aucune dans cette fenêtre"}</td></tr>
      <tr><th>Essai</th><td><code>${esc(t.essai_plan)}</code> · test ${esc(t.test)}</td></tr>
      ${t.modification ? `<tr><th>Modification</th><td>${esc(t.modification)}</td></tr>` : ""}</table></div>`;
  }

  // ---------------------------------------------------------------- actions
  function select(id, opts) {
    opts = opts || {};
    if (op.sim && id !== opOwner()) stopPayment();
    if (dg.on) leaveDiag();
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
    if (dg.on) { frameDiag(false); return; }
    if (op.sim) { NET.frameIds(opNodes(), st.mode === "duo", 90); return; }   // room for the callouts and the banner
    const s = curStep();
    if (s) { const h = highlight(); NET.frameIds([...s.focus, ...h.related], st.mode === "duo"); return; }
    if (st.mode === "duo" && st.sel) NET.focus(e2node(st.sel));
    else { NET.reset(); if (st.sel) NET.center(e2node(st.sel)); }
  }
  function e2node(id) { const e = I.get(id); return e && e.type === "link" ? e.a : id; }

  function startRoute(pid) {
    if (op.sim) stopPayment();
    if (dg.on) leaveDiag();
    st.parcours = pid; st.physical = true; st.functional = true;
    goStep(0, true);
  }
  // Each step selects its object, frames what it explains in both views and reveals its own cables and paths.
  function goStep(i, animate) {
    const p = route();
    st.step = Math.max(0, Math.min(p.steps.length - 1, i));
    const s = p.steps[st.step];
    st.sel = s.sel; st.zoom = p.view;
    if (st.mode !== "2d") M.zoomRect(s.view, animate !== false);
    render();
    frame2d();
  }
  function goGeneral() {
    if (op.sim) stopPayment();
    if (dg.on) leaveDiag();
    st.parcours = null; st.sel = null; st.zoom = "all";
    M.zoomTo("all", true); NET.reset(); render();
  }
  function setMode(m) {
    if (m !== "2d" && st.mode === "2d" && st.sel && !st.parcours) st.zoom = M.viewForDevice(e2node(st.sel));
    st.mode = m; document.body.dataset.mode = m;
    requestAnimationFrame(() => { reframe(); render(); });
  }

  function reframe() {
    const s = curStep();
    if (dg.on) { frameDiag(false); return; }
    if (op.sim) M.zoomRect(opView(), false); else if (s) M.zoomRect(s.view, false); else M.zoomTo(st.zoom, false);
    frame2d();
  }

  // ---------------------------------------------------------------- URL hash (shareable, survives reload)
  let writing = false;
  function writeHash() {
    const q = new URLSearchParams();
    q.set("vue", st.mode);
    if (st.sel) q.set("sel", st.sel);
    if (st.parcours) { q.set("parcours", st.parcours); q.set("etape", String(st.step + 1)); }
    if (st.zoom !== "all" && !st.parcours) q.set("zone", st.zoom);
    if (st.cables) q.set("cables", "1");
    if (dg.on && dg.live) { q.delete("sel"); q.delete("zone"); q.set("direct", "1"); if (/capture=1/.test(location.hash)) q.set("capture", "1"); }
    else if (dg.on) { q.delete("sel"); q.delete("zone"); q.set("diag", dg.sc || "parcours"); q.set("fen", String(dg.i + 1)); if (dg.showTruth) q.set("verite", "1"); }
    writing = true; history.replaceState(null, "", "#" + q.toString()); writing = false;
  }
  function readHash() {
    const q = new URLSearchParams(location.hash.slice(1));
    st.mode = ["3d", "2d", "duo"].includes(q.get("vue")) ? q.get("vue") : "3d";
    st.cables = q.get("cables") === "1";
    st.diag = q.get("diag") ? [q.get("diag"), Math.max(0, (Number(q.get("fen")) || 1) - 1)] : null;
    if (st.diag) dg.showTruth = q.get("verite") === "1";
    st.live = q.has("direct");
    const pr = q.get("parcours");
    if (pr && I.PARCOURS.some((p) => p.id === pr)) {
      const p = I.PARCOURS.find((x) => x.id === pr);
      st.parcours = pr; st.zoom = p.view;
      st.step = Math.max(0, Math.min(p.steps.length - 1, (Number(q.get("etape")) || 1) - 1));
      st.sel = p.steps[st.step].sel;
    } else {
      st.sel = q.get("sel") && I.get(q.get("sel")) ? q.get("sel") : null;
      st.zoom = I.VIEWS.some((v) => v.id === q.get("zone")) ? q.get("zone") : (st.sel ? M.viewForDevice(e2node(st.sel)) : "all");
    }
  }

  // ---------------------------------------------------------------- wiring
  function buildChrome() {
    const dest = I.VIEWS.filter((v) => !v.route);
    $("#zones").innerHTML = dest.map((v) => `<button data-zoom="${v.id}">${esc(v.name)}</button>`).join("");
    $("#goto").innerHTML = `<option value="" disabled>Aller à…</option>` + dest.map((v) => `<option value="${v.id}">${esc(v.name)}</option>`).join("");
    $("#parcours").innerHTML = I.PARCOURS.map((p) => `<button data-parcours="${p.id}">${esc(p.name)}</button>`).join("");
    const opts = [...I.NODES, ...I.LOCALS].map((n) => `<option value="${n.id}">${esc(n.label)}</option>`).join("") +
                 I.allLinks().map((l) => `<option value="${l.id}">${esc(I.LINK_LABEL[l.kind] + " " + l.a + " – " + l.b)}</option>`).join("");
    $("#ids").innerHTML = opts;
  }

  function goZone(v) {
    if (st.parcours) { st.parcours = null; st.sel = null; }
    st.zoom = v; if (st.mode === "2d") setMode("3d");
    M.zoomTo(v, true); render();
  }
  // The zone bar becomes a single "Aller à" selector when it does not fit (1280 × 720 projectors).
  function fitBar() {
    const bar = $(".bar");
    bar.classList.remove("compact");
    if (bar.scrollWidth > bar.clientWidth + 1) bar.classList.add("compact");
  }

  function onClick(ev) {
    if (ev.target.id === "proof") { closeProof(); return; }            // click on the backdrop
    const t = ev.target.closest("button, [data-goto], [data-step], [data-dg-goto]");
    if (!t) return;
    if (t.dataset.op) {
      const a = t.dataset.op;
      if (a === "start") startPayment();
      else if (a === "rec") startRecorded();
      else if (a === "cam") startCamera();
      else if (a === "park") startParking();
      else if (a === "close") stopPayment();
      else if (a === "toggle") op.playing ? pause() : play();
      else if (a === "next") opNext();
      else if (a === "replay") opReplay();
      return;
    }
    if (t.id === "diag-open") { dg.on && !dg.live ? closeDiag() : openDiag(dg.sc || "parcours", 0); return; }
    if (t.id === "live-open") { dg.on && dg.live ? closeDiag() : openLive(); return; }
    if (t.dataset.dg) {
      const a = t.dataset.dg;
      if (a === "fallback") { openDiag("parcours", 0); return; }
      if (a === "close") closeDiag(); else if (a === "truth") toggleTruth(); else if (a === "retry") { dg.data = dg.data || null; openDiag(dg.sc || "parcours", dg.i); }
      return;
    }
    if (t.dataset.dgSc) { dg.sc = t.dataset.dgSc; diagGo(0); return; }
    if (t.dataset.dgStep) { diagGo(Number(t.dataset.dgStep)); return; }
    if (t.dataset.dgMove) { diagGo(dg.i + Number(t.dataset.dgMove)); return; }
    if (t.dataset.dgGoto) { ev.preventDefault(); const ids = DG.frame({ ...dg.out, causes: dg.out.causes.filter((c) => c.cible === t.dataset.dgGoto), groupe_accepte: null });
      NET.frameIds(ids, st.mode === "duo", 30); if (st.mode !== "2d") M.zoomRect(DG.worldRect(ids), true); return; }
    if (t.dataset.pace) { setPace(t.dataset.pace); return; }
    if (t.dataset.rstep) { opGoStep(Number(t.dataset.rstep)); return; }
    if (t.dataset.proof) { openProof(Number(t.dataset.proof)); return; }
    if (t.hasAttribute("data-proof-close")) { closeProof(); return; }
    if (t.dataset.goto) { ev.preventDefault(); select(t.dataset.goto); return; }
    if (t.dataset.mode) { setMode(t.dataset.mode); return; }
    if (t.dataset.zoom) { goZone(t.dataset.zoom); return; }
    if (t.dataset.parcours) { st.parcours === t.dataset.parcours ? goGeneral() : startRoute(t.dataset.parcours); return; }
    if (t.dataset.tg) { st[t.dataset.tg] = !st[t.dataset.tg]; render(); return; }
    if (t.hasAttribute("data-close-route")) { st.parcours = null; render(); return; }
    if (t.dataset.stepMove) { goStep(st.step + Number(t.dataset.stepMove)); return; }
    if (t.dataset.step) { goStep(Number(t.dataset.step)); return; }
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
    fitBar();
    if (st.parcours) goStep(st.step, false); else { M.zoomTo(st.zoom, false); frame2d(); }
    if (st.live) openLive(); else if (st.diag) openDiag(st.diag[0], st.diag[1]);
    document.addEventListener("click", onClick);
    $("#goto").addEventListener("change", (ev) => { if (ev.target.value) goZone(ev.target.value); ev.target.blur(); });
    $("#search").addEventListener("change", (ev) => {
      const v = ev.target.value.trim().toUpperCase();
      if (I.get(v)) { select(v); ev.target.value = ""; ev.target.blur(); }
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.target.tagName === "INPUT") return;
      if (op.proof >= 0) { if (ev.key === "Escape") closeProof(); return; }
      if (dg.on && !dg.live && (ev.key === "ArrowRight" || ev.key === "ArrowLeft")) { diagGo(dg.i + (ev.key === "ArrowRight" ? 1 : -1)); return; }
      if (dg.on && ev.key === "Escape") { closeDiag(); return; }
      if (dg.on && !dg.live && (ev.key === "v" || ev.key === "V")) { toggleTruth(); return; }
      if (ev.key === "d" || ev.key === "D") { dg.on && !dg.live ? closeDiag() : openDiag(dg.sc || "parcours", 0); return; }
      if (ev.key === "l" || ev.key === "L") { dg.on && dg.live ? closeDiag() : openLive(); return; }
      if (op.sim && ev.key === " ") { ev.preventDefault(); op.playing ? pause() : play(); }
      else if (op.sim && ev.key === "ArrowRight") opNext();
      else if (ev.key === "Escape") goGeneral();
      else if (ev.key === "1") setMode("3d");
      else if (ev.key === "2") setMode("2d");
      else if (ev.key === "3") setMode("duo");
      else if (ev.key === "c") { st.cables = !st.cables; render(); }
      else if (st.parcours && (ev.key === "ArrowRight" || ev.key === "ArrowLeft")) {
        goStep(st.step + (ev.key === "ArrowRight" ? 1 : -1));
      }
    });
    window.addEventListener("resize", () => { fitBar(); reframe(); });
    window.addEventListener("hashchange", () => { if (!writing) { readHash(); setMode(st.mode); if (st.live) { if (!dg.live) openLive(); } else if (st.diag) openDiag(st.diag[0], st.diag[1]); } });
    render();
  }
  window.addEventListener("DOMContentLoaded", start);
  window.SMApp = { st, op, select, startRoute, goStep, goGeneral, setMode, startPayment, startRecorded, startCamera, startParking, stopPayment, play, pause, opNext, opReplay, opGoStep, setPace, openProof, closeProof, opState, dg, openDiag, closeDiag, diagGo, toggleTruth, openLive, liveFresh };
})();
