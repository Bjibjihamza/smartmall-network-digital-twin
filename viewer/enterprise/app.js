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
    renderInfo(); renderRoute(); renderOpPanel(); renderOpViews(); writeHash();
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

  // ---------------------------------------------------------------- actions
  function select(id, opts) {
    opts = opts || {};
    if (op.sim && id !== opOwner()) stopPayment();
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
    if (op.sim) { NET.frameIds(opNodes(), st.mode === "duo", 90); return; }   // room for the callouts and the banner
    const s = curStep();
    if (s) { const h = highlight(); NET.frameIds([...s.focus, ...h.related], st.mode === "duo"); return; }
    if (st.mode === "duo" && st.sel) NET.focus(e2node(st.sel));
    else { NET.reset(); if (st.sel) NET.center(e2node(st.sel)); }
  }
  function e2node(id) { const e = I.get(id); return e && e.type === "link" ? e.a : id; }

  function startRoute(pid) {
    if (op.sim) stopPayment();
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
    writing = true; history.replaceState(null, "", "#" + q.toString()); writing = false;
  }
  function readHash() {
    const q = new URLSearchParams(location.hash.slice(1));
    st.mode = ["3d", "2d", "duo"].includes(q.get("vue")) ? q.get("vue") : "3d";
    st.cables = q.get("cables") === "1";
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
    const t = ev.target.closest("button, [data-goto], [data-step]");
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
    document.addEventListener("click", onClick);
    $("#goto").addEventListener("change", (ev) => { if (ev.target.value) goZone(ev.target.value); ev.target.blur(); });
    $("#search").addEventListener("change", (ev) => {
      const v = ev.target.value.trim().toUpperCase();
      if (I.get(v)) { select(v); ev.target.value = ""; ev.target.blur(); }
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.target.tagName === "INPUT") return;
      if (op.proof >= 0) { if (ev.key === "Escape") closeProof(); return; }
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
    window.addEventListener("hashchange", () => { if (!writing) { readHash(); setMode(st.mode); } });
    render();
  }
  window.addEventListener("DOMContentLoaded", start);
  window.SMApp = { st, op, select, startRoute, goStep, goGeneral, setMode, startPayment, startRecorded, startCamera, startParking, stopPayment, play, pause, opNext, opReplay, opGoStep, setPace, openProof, closeProof, opState };
})();
