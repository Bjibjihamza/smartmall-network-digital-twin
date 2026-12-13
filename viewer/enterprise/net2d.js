/* SmartMall Enterprise: 2D network view (what a device connects to). Layered layout:
 * Internet simulé -> bordure -> cœur (DSW-1, DSW-2) -> 8 switches d'accès -> hôtes, and the devices local to IOT-GW.
 * Same identifiers as the 3D view (SMInventory). Exposes window.SMNet.
 */
(function () {
  "use strict";
  const I = window.SMInventory;
  const PER = window.SMPerimeter || { emulated: () => true };   // presentation only (DT-03)
  const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const W = 1700, H = 1000;
  const CW = 176, CH = 50, HW = 168, HH = 56, LW = 172, LH = 44;
  const COLX = (i) => 172 + i * 198;
  const Y = { ext: 58, isp: 140, edge: 222, core: 332, acc: 492, host: 604, hostStep: 70, local: 732, localStep: 52 };
  const ICON = { client: "⌁", router: "⇄", l3switch: "◆", switch: "▤", pc: "▭", pos: "€", server: "▥", ap: "((·))", camera: "◉",
                 printer: "⎙", gateway: "⌂", cloudsrv: "☁", badge: "▣", barrier: "━", sensor: "◎", smoke: "◌", siren: "♪" };

  const pos = {};                                    // id -> {x, y, w, h}
  function layout() {
    pos["SRV-EXTERNAL"] = { x: W / 2 + 330, y: Y.ext, w: CW + 70, h: CH + 6 };
    pos["R-ISP"] = { x: W / 2 + 330, y: Y.isp + 10, w: CW, h: CH };
    pos["R-EDGE"] = { x: W / 2, y: Y.edge, w: CW, h: CH };
    pos["DSW-1"] = { x: W / 2 - 190, y: Y.core, w: CW + 30, h: CH + 6 };
    pos["DSW-2"] = { x: W / 2 + 190, y: Y.core, w: CW + 30, h: CH + 6 };
    I.ACCESS_SWITCHES.forEach((sw, i) => {
      pos[sw] = { x: COLX(i), y: Y.acc, w: CW, h: CH };
      I.ACCESS_OF[sw].forEach((h, k) => { pos[h] = { x: COLX(i) + 14, y: Y.host + k * Y.hostStep, w: HW, h: HH }; });
    });
    const gw = pos["IOT-GW"];
    I.LOCALS.forEach((d, k) => { pos[d.id] = { x: gw.x + 4, y: Y.local + k * Y.localStep, w: LW, h: LH }; });
    // Wi-Fi test clients of the VM: under the last device of their access point's column.
    for (const c of I.CLIENTS) {
      const sw = I.ACCESS_SWITCHES.find((s) => I.ACCESS_OF[s].includes(c.ap)), col = I.ACCESS_OF[sw];
      pos[c.id] = { x: pos[c.ap].x + 10, y: Y.host + col.length * Y.hostStep + 6, w: HW - 20, h: LH };
    }
  }

  // Split a subtitle on a word boundary into at most two lines of `n` characters.
  function lines2(t, n) {
    if (t.length <= n) return [t];
    let i = t.lastIndexOf(" ", n);
    if (i < n * 0.5) i = n;
    const a = t.slice(0, i).trim(), b = t.slice(i).trim();
    return [a, b.length > n ? b.slice(0, n - 1) + "…" : b];
  }
  function card(e, local) {
    const p = pos[e.id], z = I.ZONES[e.zone || "IOT"];
    const x = p.x - p.w / 2, y = p.y - p.h / 2;
    const sub = lines2(e.label, p.w > 170 ? 24 : 22);
    const y0 = sub.length > 1 ? p.y - 9 : p.y - 3;
    return `<g class="node${local ? " local" : ""}${e.candidate === false ? " outside" : ""}${PER.emulated(e.id) ? "" : " design"}" data-id="${e.id}">` +
      `<rect class="card" x="${x}" y="${y}" width="${p.w}" height="${p.h}" rx="9"/>` +
      `<rect class="zbar" x="${x}" y="${y}" width="6" height="${p.h}" rx="3" fill="${z.color}"/>` +
      `<text class="ic" x="${x + 21}" y="${p.y + 5}">${ICON[e.kind] || "•"}</text>` +
      `<text class="nid" x="${x + 38}" y="${y0}">${esc(e.id)}</text>` +
      sub.map((t, k) => `<text class="nsub" x="${x + 38}" y="${y0 + 16 + k * 14}">${esc(t)}</text>`).join("") +
      `</g>`;
  }

  // Link geometry as a list of points.
  function geom(l) {
    const a = pos[l.a], b = pos[l.b];
    if (l.kind === "access") {
      const sw = pos[l.b], h = pos[l.a], x = sw.x - sw.w / 2 + 14;
      return [[x, sw.y + sw.h / 2], [x, h.y], [h.x - h.w / 2, h.y]];
    }
    if (l.kind === "wifi") {
      const ap = pos[l.b], c = pos[l.a], x = c.x - c.w / 2 - 10;
      return [[c.x - c.w / 2, c.y], [x, c.y], [x, ap.y + ap.h / 2 - 8], [ap.x - ap.w / 2, ap.y + ap.h / 2 - 8]];
    }
    if (l.kind === "local") {
      const gw = pos[l.b], d = pos[l.a], x = gw.x + gw.w / 2 + 12;
      return [[gw.x + gw.w / 2, gw.y], [x, gw.y], [x, d.y], [d.x + d.w / 2, d.y]];
    }
    if (l.kind === "uplink" || l.kind === "uplink-backup") {
      const i = I.ACCESS_SWITCHES.indexOf(l.a), core = pos[l.b];
      const off = (i - 3.5) * 16 + (l.kind === "uplink" ? -4 : 4);
      return [[a.x + (l.kind === "uplink" ? -18 : 18), a.y - a.h / 2], [core.x + off, core.y + core.h / 2]];
    }
    if (l.kind === "trunk") return [[a.x + a.w / 2, a.y], [b.x - b.w / 2, b.y]];
    if (l.kind === "edge" || l.kind === "edge-backup") return [[a.x + (l.kind === "edge" ? -30 : 30), a.y + a.h / 2], [b.x, b.y - b.h / 2]];
    if (l.kind === "wan") return [[a.x + a.w / 2, a.y], [b.x, a.y], [b.x, b.y + b.h / 2]];
    return [[a.x, a.y - a.h / 2], [b.x, b.y + b.h / 2]];
  }
  // Shift a polyline sideways by d (positive: to the right of the direction of travel).
  function offset(g, d) {
    const n = (a, b) => { const L = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1; return [-(b[1] - a[1]) / L, (b[0] - a[0]) / L]; };
    return g.map((p, i) => {
      const a = i > 0 ? n(g[i - 1], p) : null, b = i + 1 < g.length ? n(p, g[i + 1]) : null;
      const v = a && b ? [a[0] + b[0], a[1] + b[1]] : (a || b);
      const L = Math.hypot(v[0], v[1]) || 1, k = a && b ? d / Math.max(0.5, (v[0] * (a[0]) + v[1] * (a[1])) / L) : d;
      return [p[0] + v[0] / L * k, p[1] + v[1] / L * k];
    });
  }
  // Diagnostic replay classes: d1, d2, d3 by rank of the hypothesis, grp when it belongs to the accepted pair.
  function diagClasses(g, h, id) {
    const m = h.diag && h.diag.get(id);
    for (const r of [1, 2, 3]) g.classList.toggle("d" + r, !!m && m.rank === r);
    g.classList.toggle("dgrp", !!m && m.group);
  }
  const ptsOf = (g) => g.map((p) => p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ");

  const N = {
    svg: null, vb: null,
    init(svg, handlers) {
      this.svg = svg; this.onSelect = handlers.onSelect;
      layout();
      let s = `<rect class="bg" x="-200" y="-200" width="${W + 400}" height="${H + 400}"/>`;
      // Tier captions.
      const tier = (t, y) => `<text class="tier" x="8" y="${y}">${t}</text>`;
      s += tier("Internet simulé", Y.ext + 5) + tier("Bordure", Y.edge + 5) + tier("Cœur", Y.core + 5) +
           tier("Accès", Y.acc + 5) + tier("Équipements", Y.host - 40);
      // Local devices box under IOT-GW.
      const gw = pos["IOT-GW"], last = pos[I.LOCALS[I.LOCALS.length - 1].id];
      s += `<rect class="localbox" x="${gw.x - LW / 2 - 14}" y="${Y.local - 46}" width="${LW + 50}" height="${last.y - Y.local + 78}" rx="12"/>` +
           `<text class="localcap" x="${gw.x - LW / 2 - 4}" y="${Y.local - 28}">Local à IOT-GW (hors réseau)</text>`;
      s += `<g class="links">` + I.allLinks().map((l) =>
        `<g class="link k-${l.kind}${l.candidate === false ? " outside" : ""}${PER.emulated(l.id) ? "" : " design"}" data-link="${l.id}">` +
        `<polyline class="hitl" points="${ptsOf(geom(l))}"/><polyline class="ln" points="${ptsOf(geom(l))}"/></g>`).join("") + `</g>`;
      // Zone captions above each access switch, drawn over the uplinks with a halo so no line crosses them.
      s += `<g class="zcaps">` + I.ACCESS_SWITCHES.map((sw, i) => {
        const z = I.ZONES[I.get(sw).zone];
        return `<text class="zcap" x="${COLX(i)}" y="${Y.acc - 36}" fill="${z.color}" text-anchor="middle">${esc(z.name)}</text>`;
      }).join("") + `</g>`;
      s += `<g class="links clients">` + I.CLIENT_LINKS.map((l) =>
        `<g class="link k-wifi outside${PER.emulated(l.id) ? "" : " design"}" data-link="${l.id}">` +
        `<polyline class="hitl" points="${ptsOf(geom(l))}"/><polyline class="ln" points="${ptsOf(geom(l))}"/></g>`).join("") + `</g>`;
      s += `<g class="flows2d"></g>`;
      s += `<g class="nodes">` + I.NODES.map((n) => card(n, false)).join("") + I.LOCALS.map((d) => card(d, true)).join("") +
        I.CLIENTS.map((c) => card(c, true).replace('class="node local', 'class="node local client')).join("") + `</g>`;
      // Two usage badges on the simulated external server.
      const ex = pos["SRV-EXTERNAL"];
      s += `<g class="usages"><g transform="translate(${ex.x + ex.w / 2 + 16},${ex.y - 22})"><rect class="ubadge pay" width="210" height="22" rx="11"/>` +
           `<text x="12" y="16">Usage 1 : ${esc(I.USAGES.PAY.name)}</text></g>` +
           `<g transform="translate(${ex.x + ex.w / 2 + 16},${ex.y + 4})"><rect class="ubadge web" width="210" height="22" rx="11"/>` +
           `<text x="12" y="16">Usage 2 : ${esc(I.USAGES.WEB.name)}</text></g></g>`;
      s += `<g class="diaglayer"></g><g class="oplayer"></g>`;
      svg.innerHTML = s;
      this.flowLayer = svg.querySelector(".flows2d");
      this.opLayer = svg.querySelector(".oplayer");
      this.diagLayer = svg.querySelector(".diaglayer");
      this.full = [-10, 0, W + 20, H];
      this.setVB(this.full);
      this.bind();
    },
    bind() {
      const svg = this.svg;
      svg.addEventListener("click", (ev) => {
        if (this.dragged) return;
        const n = ev.target.closest(".node");
        if (n) { this.onSelect(n.dataset.id); return; }
        const l = ev.target.closest(".link");
        if (l) this.onSelect(l.dataset.link);
      });
      svg.addEventListener("wheel", (ev) => {
        ev.preventDefault();
        const f = ev.deltaY > 0 ? 1.15 : 1 / 1.15;
        const r = svg.getBoundingClientRect(), [x, y, w, h] = this.vb;
        const px = x + (ev.clientX - r.left) / r.width * w, py = y + (ev.clientY - r.top) / r.height * h;
        const nw = Math.min(this.full[2] * 1.3, Math.max(300, w * f)), nh = nw * h / w;
        this.manual = true;
        this.setVB([px - (px - x) * nw / w, py - (py - y) * nh / h, nw, nh]);
      }, { passive: false });
      let start = null;
      svg.addEventListener("pointerdown", (ev) => { start = [ev.clientX, ev.clientY, ...this.vb]; this.dragged = false; });
      window.addEventListener("pointermove", (ev) => {
        if (!start) return;
        const dx = ev.clientX - start[0], dy = ev.clientY - start[1];
        if (Math.abs(dx) + Math.abs(dy) > 4) { this.dragged = true; this.manual = true; }
        if (!this.dragged) return;
        const r = svg.getBoundingClientRect(), s = start[4] / r.width;
        this.setVB([start[2] - dx * s, start[3] - dy * s, start[4], start[5]]);
      });
      window.addEventListener("pointerup", () => { start = null; setTimeout(() => { this.dragged = false; }, 0); });
    },
    inset: { t: 60, b: 70, l: 12, r: 12 },
    fit(rect) {
      const r = this.svg.getBoundingClientRect(), RW = r.width || 1600, RH = r.height || 900, ins = this.inset;
      const [x, y, w, h] = rect;
      const aw = Math.max(120, RW - ins.l - ins.r), ah = Math.max(120, RH - ins.t - ins.b);
      const k = Math.min(aw / w, ah / h);
      const cx = x + w / 2, cy = y + h / 2;
      return [cx - (ins.l + aw / 2) / k, cy - (ins.t + ah / 2) / k, RW / k, RH / k];
    },
    // manual: the user zoomed or panned by hand. smooth: framings glide (presentation) instead of jumping.
    manual: false, smooth: false,
    zoomBy(f) {
      if (!this.vb) return;
      this.manual = true;
      const [x, y, w, h] = this.vb, nw = Math.min(this.full[2] * 1.3, Math.max(300, w * f)), nh = nw * h / w;
      this.setVB([x + (w - nw) / 2, y + (h - nh) / 2, nw, nh]);
    },
    // General view: the whole network when its text stays readable; otherwise (narrow pane) the core and the access
    // layer at a readable scale, the rest reached by panning or zooming (level of detail rather than tiny text).
    reset() {
      const r = this.svg.getBoundingClientRect(), RW = r.width || 1600, kmin = 0.66;
      const vb = this.fit(this.full), k = RW / vb[2];
      if (k >= kmin) { this.to(vb); return; }
      const w = (RW - this.inset.l - this.inset.r) / kmin;
      this.to(this.fit([W / 2 - w / 2, 0, w, 860]));
    },
    // Neighbourhood of a device, from the core down: used when the 2D pane is narrow (side-by-side mode).
    focus(id) {
      const p = pos[id];
      if (!p) { this.reset(); return; }
      const w = 900, x = Math.max(-10, Math.min(W + 10 - w, p.x - w / 2));
      const y0 = p.y < Y.core ? 0 : 290, y1 = Math.max(p.y + 70, y0 + 520);
      this.to(this.fit([x, y0, w, Math.min(H, y1) - y0]));
    },
    // Frame a set of devices (a route step): their bounding box with room for the cards, never tighter than 640 wide.
    frameIds(ids, narrow, pad, padX, kmin) {
      const ps = ids.map((id) => pos[id]).filter(Boolean);
      if (!ps.length) { this.reset(); return; }
      let x0 = Math.min(...ps.map((p) => p.x)) - 120 - (padX || 0), x1 = Math.max(...ps.map((p) => p.x)) + 120 + (padX || 0);
      let y0 = Math.min(...ps.map((p) => p.y)) - 80 - (pad || 0), y1 = Math.max(...ps.map((p) => p.y)) + 80 + (pad || 0);
      const mw = narrow ? 560 : 640;
      if (x1 - x0 < mw) { const c = (x0 + x1) / 2; x0 = c - mw / 2; x1 = c + mw / 2; }
      if (y1 - y0 < 360) { const c = (y0 + y1) / 2; y0 = c - 180; y1 = c + 180; }
      // never below a readable scale: a narrow pane shows the centre of the set, the rest is reached by panning
      const r = this.svg.getBoundingClientRect(), RW = r.width || 1600, RH = r.height || 900;
      kmin = kmin || 0.62;
      const vb = this.fit([x0, y0, x1 - x0, y1 - y0]);
      if (RW / vb[2] >= kmin) { this.to(vb); return; }
      const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2, ins = this.inset;
      this.to([cx - (ins.l + (RW - ins.l - ins.r) / 2) / kmin, cy - (ins.t + (RH - ins.t - ins.b) / 2) / kmin, RW / kmin, RH / kmin]);
    },
    to(vb) {
      cancelAnimationFrame(this.anim); clearTimeout(this.animEnd);
      if (!this.smooth || !this.vb) { this.setVB(vb); return; }
      const from = this.vb.slice(), t0 = performance.now(), D = 550;
      const step = (t) => {
        const k = Math.min(1, (t - t0) / D), e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
        this.setVB(from.map((v0, i) => v0 + (vb[i] - v0) * e));
        if (k < 1) this.anim = requestAnimationFrame(step);
      };
      this.anim = requestAnimationFrame(step);
      this.animEnd = setTimeout(() => { cancelAnimationFrame(this.anim); this.setVB(vb); }, D + 80);
    },
    setVB(vb) {
      this.vb = vb; this.svg.setAttribute("viewBox", vb.map((v) => v.toFixed(1)).join(" "));
      const r = this.svg.getBoundingClientRect();
      this.svg.style.setProperty("--s", (vb[2] / (r.width || 1600)).toFixed(4));   // svg units per screen px
      // level of detail: identifiers only when the schema is drawn small
      this.svg.classList.toggle("compact", (r.width || 1600) / vb[2] < 0.5);
      if (this.onView) this.onView();
    },
    // Test payment overlay (SMPayment.draw) on the drawn cables: outbound on one side, return on the other.
    renderOp(v) {
      if (!this.opLayer) return;
      if (!v || !window.SMPayment) { this.opLayer.innerHTML = ""; return; }
      const G = {
        hop: (a, b, dir) => {
          const l = I.linkBetween(a, b);
          let g = geom(l).map((q) => q.slice());
          if (l.a !== a) g.reverse();
          return offset(g, dir === "aller" ? -9 : 9);
        },
        anchor: (id) => [pos[id].x, pos[id].y],
        callout: {},
        statuses: document.body.dataset.mode !== "duo",   // combined view: statuses only in the 3D pane, no duplicate
        message: document.body.dataset.mode !== "duo",    // nor the label of the moving message: the marker is enough here
      };
      // Callouts sit beside the cards; their offset is in screen px, so convert the card half-width.
      const r = this.svg.getBoundingClientRect(), s = this.vb[2] / (r.width || 1600);
      G.callout["POS-A"] = [pos["POS-A"].w / 2 / s + 10, 0, "start"];
      G.callout["SRV-EXTERNAL"] = [-pos["SRV-EXTERNAL"].w / 2 / s - 10, 0, "end"];
      // Camera replay: PC-SEC and CAM-ENTREE are stacked under SW-SEC, so their callouts go left, one up, one down.
      if (pos["NVR"]) {
        // side by side: device statuses stay on the 3D pane
        G.callout["NVR"] = [-pos["NVR"].w / 2 / s - 10, 0, "end"];
        G.callout["PC-SEC"] = [-pos["PC-SEC"].w / 2 / s - 10, -26, "end"];
        G.callout["CAM-ENTREE"] = [-pos["CAM-ENTREE"].w / 2 / s - 10, 26, "end"];
        // Parking replay: PC-SEC sits left of IOT-GW, so IOT-GW's and the barrier's callouts go down-left, stacked.
        G.callout["IOT-GW@park"] = [-pos["IOT-GW"].w / 2 / s - 10, 80, "end"];
        G.callout["DOOR-PARKING@park"] = [-pos["DOOR-PARKING"].w / 2 / s - 10, 40, "end"];
      }
      this.opLayer.innerHTML = (v.drawWith || window.SMPayment.draw)(v, G, s);
    },
    render(h) {
      for (const g of this.svg.querySelectorAll(".node")) {
        g.classList.toggle("sel", g.dataset.id === h.sel);
        g.classList.toggle("rel", h.related.has(g.dataset.id));
        g.classList.toggle("dim", h.focus && g.dataset.id !== h.sel && !h.related.has(g.dataset.id));
        diagClasses(g, h, g.dataset.id);
        g.classList.toggle("unmeasured", !!(h.unmeasured && h.unmeasured.has(g.dataset.id)));
      }
      for (const g of this.svg.querySelectorAll(".link")) {
        g.classList.toggle("hi", h.links.has(g.dataset.link));
        g.classList.toggle("sel", g.dataset.link === h.sel);
        g.classList.toggle("dim", h.focus && !h.links.has(g.dataset.link));
        diagClasses(g, h, g.dataset.link);
      }
      this.renderDiag(h);
      let s = "";
      (h.flows || []).forEach((f, k) => {
        const fi = f.ci != null ? f.ci : k;
        const ptsList = f.path.map((id) => { const p = pos[id]; return [p.x + (fi ? 9 : -9), p.y + (fi ? 9 : -9)]; });
        s += `<polyline class="flow f${fi}" points="${ptsOf(ptsList)}"/>`;
        const e = ptsList[ptsList.length - 1];
        s += `<circle class="flowend f${fi}" cx="${e[0]}" cy="${e[1]}" r="7"/>`;
      });
      this.flowLayer.innerHTML = s;
    },
    // Diagnostic replay: a rank badge on each marked target (card corner, or middle of the cable).
    renderDiag(h) {
      if (!this.diagLayer) return;
      if (!h.diag || !h.diag.size) { this.diagLayer.innerHTML = ""; return; }
      let s = "";
      for (const [id, m] of h.diag) {
        const e = I.get(id);
        let x, y;
        if (e.type === "link") { const g = geom(e), k = Math.floor((g.length - 1) / 2); x = (g[k][0] + g[k + 1][0]) / 2; y = (g[k][1] + g[k + 1][1]) / 2; }
        else { const p = pos[id]; x = p.x + p.w / 2 - 4; y = p.y - p.h / 2 + 2; }
        s += `<g class="dbadge r${m.rank}${m.group ? " grp" : ""}" transform="translate(${x.toFixed(1)},${y.toFixed(1)})"><g class="dbi"><circle r="${m.ranks.length > 1 ? 19 : 15}"/><text dy="${m.ranks.length > 1 ? 5 : 6}" class="${m.ranks.length > 1 ? "multi" : ""}">${m.ranks.join("·")}</text></g></g>`;
      }
      this.diagLayer.innerHTML = s;
    },
    center(id) {
      const p = pos[id];
      if (!p || !this.vb) return;
      const [, , w, h] = this.vb;
      if (w >= this.full[2] * 0.95) return;              // whole network visible: nothing to do
      this.setVB([p.x - w / 2, p.y - h / 2, w, h]);
    },
    positions: pos,
  };
  window.SMNet = N;
})();
