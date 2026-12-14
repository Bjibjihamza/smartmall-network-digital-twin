/* SmartMall Enterprise: isometric 3D model of the mall (open roof), drawn in SVG.
 * Fixed isometric camera, painter's ordering, zoom presets, pan and wheel zoom. Devices come from SMInventory;
 * the building, furniture and parking are decor. Exposes window.SMMall.
 */
(function () {
  "use strict";
  const I = window.SMInventory;
  const PER = window.SMPerimeter || { emulated: () => true };   // presentation only (DT-03)
  const NS = "http://www.w3.org/2000/svg";
  const K = 10;                                    // svg units per metre
  const CO = Math.cos(Math.PI / 6), SI = 0.5;
  const TRAY = 4.3;                                // cable tray height (above the 3.2 m back walls)

  const P = (x, y, z) => [(x - y) * CO * K, (x + y) * SI * K - (z || 0) * K];
  const pts = (arr) => arr.map((p) => p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ");
  const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

  function shade(hex, f) {
    const n = parseInt(hex.slice(1), 16);
    const c = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => Math.max(0, Math.min(255, Math.round(v * f))));
    return "#" + c.map((v) => v.toString(16).padStart(2, "0")).join("");
  }

  function mix(hex, f) {                           // f of the colour, the rest white
    const n = parseInt(hex.slice(1), 16);
    const c = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((v) => Math.round(v * f + 255 * (1 - f)));
    return "#" + c.map((v) => v.toString(16).padStart(2, "0")).join("");
  }

  // ------------------------------------------------------------------ primitives (return svg strings)
  function boxSvg(x0, y0, x1, y1, z0, h, color, opt) {
    opt = opt || {};
    const zt = z0 + h;
    const top = [P(x0, y0, zt), P(x1, y0, zt), P(x1, y1, zt), P(x0, y1, zt)];
    const xf = [P(x1, y0, zt), P(x1, y1, zt), P(x1, y1, z0), P(x1, y0, z0)];
    const yf = [P(x0, y1, zt), P(x1, y1, zt), P(x1, y1, z0), P(x0, y1, z0)];
    const st = opt.stroke ? ` stroke="${opt.stroke}" stroke-width="${opt.sw || 0.4}"` : ' stroke="rgba(0,0,0,.18)" stroke-width="0.3"';
    const op = opt.opacity != null ? ` fill-opacity="${opt.opacity}"` : "";
    return `<polygon points="${pts(yf)}" fill="${opt.yface || shade(color, 0.86)}"${st}${op}/>` +
           `<polygon points="${pts(xf)}" fill="${opt.xface || shade(color, 0.7)}"${st}${op}/>` +
           `<polygon points="${pts(top)}" fill="${opt.top || shade(color, 1.06)}"${st}${op}/>`;
  }
  function flat(x0, y0, x1, y1, z, color, extra) {
    return `<polygon points="${pts([P(x0, y0, z), P(x1, y0, z), P(x1, y1, z), P(x0, y1, z)])}" fill="${color}" ${extra || ""}/>`;
  }
  function polyFlat(list, z, color, extra) {
    return `<polygon points="${pts(list.map((q) => P(q[0], q[1], z)))}" fill="${color}" ${extra || ""}/>`;
  }
  // Text painted on a plane: "y" = south-facing face (+y), "x" = east-facing face (+x), "floor".
  function planeText(text, x, y, z, plane, size, fill, opt) {
    opt = opt || {};
    const [X, Y] = P(x, y, z);
    const m = plane === "y" ? `${CO},${SI},0,1` : plane === "x" ? `${CO},${-SI},0,1` : `${CO},${SI},${-CO},${SI}`;
    const anchor = opt.anchor || "middle";
    return `<text transform="matrix(${m},${X.toFixed(1)},${Y.toFixed(1)})" font-size="${size}" fill="${fill}" ` +
           `text-anchor="${anchor}" font-weight="${opt.weight || 700}" font-family="${opt.font || "inherit"}" ` +
           `letter-spacing="${opt.ls || 0}" ${opt.dir ? 'direction="rtl"' : ""}>${esc(text)}</text>`;
  }

  // ------------------------------------------------------------------ scene assembly
  let solids = [];                                  // {d: depth, s: svg}
  let ground = [];                                  // drawn in order, below solids
  const box = (x0, y0, x1, y1, z0, h, color, opt) =>
    solids.push({ d: (x0 + x1) / 2 + (y0 + y1) / 2 + (opt && opt.bias || 0), s: boxSvg(x0, y0, x1, y1, z0, h, color, opt) });
  const solid = (d, s) => solids.push({ d, s });

  // Long boxes are split so painter's ordering stays right next to small objects.
  function wall(x0, y0, x1, y1, h, color, opt) {
    const along = x1 - x0 > y1 - y0 ? "x" : "y";
    const len = along === "x" ? x1 - x0 : y1 - y0;
    const n = Math.max(1, Math.ceil(len / 1.0));
    for (let i = 0; i < n; i++) {
      const a = along === "x" ? [x0 + (len * i) / n, y0, x0 + (len * (i + 1)) / n, y1] : [x0, y0 + (len * i) / n, x1, y0 + (len * (i + 1)) / n];
      box(a[0], a[1], a[2], a[3], 0, h, color, opt);
    }
  }

  const SAND = "#e9dcc3", STONE = "#efe7d8", TERRA = "#c46a3c", TEAL = "#1f7a6d", BLUE = "#2b5d8a", WOOD = "#b98a5a";

  function zellige(cx, cy, r) {
    // An eight-pointed star medallion (two squares) with a ring, painted on the floor.
    const sq = (rot, rr) => [0, 1, 2, 3].map((k) => { const a = rot + (k * Math.PI) / 2; return [cx + rr * Math.cos(a), cy + rr * Math.sin(a)]; });
    const ring = [...Array(16)].map((_, k) => { const a = (k * Math.PI) / 8; return [cx + r * Math.cos(a), cy + r * Math.sin(a)]; });
    ground.push(polyFlat(ring, 0.02, "#f7efe0", 'stroke="#c9a46a" stroke-width="0.6"'));
    ground.push(polyFlat(sq(0, r * 0.85), 0.03, BLUE, 'fill-opacity="0.85"'));
    ground.push(polyFlat(sq(Math.PI / 4, r * 0.85), 0.03, TEAL, 'fill-opacity="0.85"'));
    ground.push(polyFlat(sq(0, r * 0.45), 0.04, "#f3e6c8"));
    ground.push(polyFlat(sq(Math.PI / 4, r * 0.45), 0.04, TERRA, 'fill-opacity="0.9"'));
  }

  function parasol(x, y, c) {
    box(x - 0.04, y - 0.04, x + 0.04, y + 0.04, 0.75, 1.5, "#777");
    const ring = [...Array(8)].map((_, k) => { const a = (k * Math.PI) / 4 + Math.PI / 8; return P(x + 1.25 * Math.cos(a), y + 1.25 * Math.sin(a), 2.15); });
    const [X, Y] = P(x, y, 2.6);
    let s = "";
    ring.forEach((q, k) => { const n = ring[(k + 1) % 8];
      s += `<polygon points="${pts([q, n, [X, Y]])}" fill="${k % 2 ? c : "#fffaf0"}" stroke="${shade(c, 0.75)}" stroke-width="0.3"/>`; });
    solid(x + y + 1.4, s);
  }

  function palm(x, y, h, z0) {
    z0 = z0 || 0;
    box(x - 0.15, y - 0.15, x + 0.15, y + 0.15, z0, h, "#8d6e4f");
    const [X, Y] = P(x, y, z0 + h);
    let s = "";
    for (let k = 0; k < 7; k++) {
      const a = (k / 7) * Math.PI * 2;
      const ex = X + Math.cos(a) * 16, ey = Y + Math.sin(a) * 7 + 3;
      s += `<path d="M${X},${Y} Q${(X + ex) / 2},${Y - 6} ${ex},${ey}" stroke="#3f8f3a" stroke-width="3.2" fill="none" stroke-linecap="round"/>`;
    }
    solid(x + y + 0.3, s);
  }

  // A car: wheels, a low body with a hood and a boot, and a glazed cabin with sloped windscreen and rear window.
  // `axis` "y": long along y; "x": long along x. Only the +x, +y and top faces are visible from the camera.
  function car(x, y, color, axis) {
    const L = 2.3, W = 1.05, ax = axis === "x";
    const r = (a0, b0, a1, b1) => ax ? [x + a0, y + b0, x + a1, y + b1] : [x + b0, y + a0, x + b1, y + a1];
    for (const [a0, a1] of [[-0.95, -0.5], [0.5, 0.95]]) for (const [b0, b1] of [[-0.56, -0.4], [0.4, 0.56]]) {
      const q = r(a0, b0, a1, b1); box(q[0], q[1], q[2], q[3], 0, 0.42, "#1b1d21", { bias: -0.05 });
    }
    const q = r(-L / 2, -W / 2, L / 2, W / 2);
    box(q[0], q[1], q[2], q[3], 0.16, 0.42, color);
    // Cabin: a prism whose ends slope (windscreen and rear window), set back towards the rear.
    const zb = 0.58, zt = 1.02, a0 = -0.72, a1 = 0.42, t0 = -0.5, t1 = 0.18, h = W / 2 - 0.06;
    const G = (a, b, z) => ax ? P(x + a, y + b, z) : P(x + b, y + a, z);
    const glass = "#a9c7da", roof = shade(color, 1.12);
    let c = "";
    // side face (towards +y when long along x, +x when long along y)
    c += `<polygon points="${pts([G(a0, h, zb), G(a1, h, zb), G(t1, h, zt), G(t0, h, zt)])}" fill="${glass}" stroke="${shade(color, 0.7)}" stroke-width="0.5"/>`;
    c += `<polyline points="${pts([G((a0 + a1) / 2 - 0.05, h, zb), G((t0 + t1) / 2, h, zt)])}" stroke="${shade(color, 0.7)}" stroke-width="0.7"/>`;
    // windscreen (front, towards +x or +y)
    c += `<polygon points="${pts([G(a1, -h, zb), G(a1, h, zb), G(t1, h, zt), G(t1, -h, zt)])}" fill="#cfe3ee" stroke="${shade(color, 0.7)}" stroke-width="0.5"/>`;
    c += `<polygon points="${pts([G(t0, -h, zt), G(t1, -h, zt), G(t1, h, zt), G(t0, h, zt)])}" fill="${roof}" stroke="${shade(color, 0.7)}" stroke-width="0.4"/>`;
    // headlights on the bonnet front
    const f = L / 2 + 0.005;
    for (const b of [-0.34, 0.34]) c += `<polygon points="${pts([G(f, b - 0.12, 0.42), G(f, b + 0.12, 0.42), G(f, b + 0.12, 0.5), G(f, b - 0.12, 0.5)])}" fill="#fff6c8"/>`;
    solid(x + y + 0.02, c);
  }

  function building() {
    const A = Object.fromEntries(I.AREAS.map((a) => [a.id, a]));
    // Grounds, plaza, road and parking.
    ground.push(flat(-4, -11, 90, 56, -0.02, "#d7e6c0"));
    ground.push(flat(0, 40, 16, 45, 0, "#73767b"));                       // entry road
    ground.push(flat(12, 37, 68, 53, 0, "#62666c"));                      // parking asphalt
    ground.push(flat(12, 34.2, 68, 37, 0.01, "#ddd3bf"));                 // plaza / sidewalk
    for (let x = 16; x <= 66; x += 2.6) {
      ground.push(`<polyline points="${pts([P(x, 38, 0.02), P(x, 41, 0.02)])}" stroke="#f4f4f4" stroke-width="0.8" fill="none"/>`);
      ground.push(`<polyline points="${pts([P(x, 46, 0.02), P(x, 49.5, 0.02)])}" stroke="#f4f4f4" stroke-width="0.8" fill="none"/>`);
    }
    ground.push(`<polyline points="${pts([P(14, 43.5, 0.02), P(67, 43.5, 0.02)])}" stroke="#f4d35e" stroke-width="0.8" stroke-dasharray="6 5" fill="none"/>`);
    ground.push(planeText("PARKING", 52, 51.3, 0.03, "floor", 26, "#f4f4f4", { ls: 4 }));
    ground.push(planeText("P", 15, 50, 0.03, "floor", 40, "#f4d35e"));
    // Building floor and room floors.
    ground.push(flat(14, 2, 68, 34, 0, STONE));
    const tint = { office: "#e6ebf3", shop: "#f6efe4", closet: "#d9d6cf", atrium: "#f4ead7", server: "#cfd8e0", promenade: "#f4ead7", security: "#efdedd", entrance: "#f4ead7", food: "#f3e7d3" };
    for (const a of I.AREAS) {
      if (!tint[a.kind]) continue;
      const [x0, y0, x1, y1] = a.rect;
      ground.push(`<g class="area" data-area="${a.id}">${flat(x0, y0, x1, y1, 0.01, a.kind === "shop" ? mix(a.brand, 0.18) : tint[a.kind], 'fill-opacity="1"')}</g>`);
    }
    // Field of view of the three cameras, faint on the floor.
    for (const [cx, cy, a, b] of [[38.6, 29.6, [35.2, 34], [41, 34]], [46, 14, [38, 13.4], [38, 22.4]], [40, 45, [33, 52.5], [47, 52.5]]])
      ground.push(polyFlat([[cx, cy], a, b], 0.035, "rgba(255,193,7,.22)", 'stroke="rgba(230,150,0,.55)" stroke-width="0.5" stroke-dasharray="3 3"'));
    // Server room raised-floor grid.
    for (let x = 57.5; x < 68; x += 1.2) ground.push(`<polyline points="${pts([P(x, 2, 0.02), P(x, 13, 0.02)])}" stroke="#b5c2cc" stroke-width="0.4" fill="none"/>`);
    for (let y = 2.6; y < 13; y += 1.2) ground.push(`<polyline points="${pts([P(57, y, 0.02), P(68, y, 0.02)])}" stroke="#b5c2cc" stroke-width="0.4" fill="none"/>`);
    // Promenade: zellige medallion under the fountain and floor signage for the two galleries.
    zellige(37, 18, 4.2);
    ground.push(planeText("GALERIE NORD", 30, 14.6, 0.03, "floor", 13, "#a33a2a", { ls: 2 }));
    ground.push(planeText("GALERIE NORD", 47, 14.6, 0.03, "floor", 13, "#a33a2a", { ls: 2 }));
    ground.push(planeText("GALERIE SUD", 28, 22.3, 0.03, "floor", 13, "#a35b1a", { ls: 2 }));
    ground.push(planeText("GALERIE SUD", 46, 22.3, 0.03, "floor", 13, "#a35b1a", { ls: 2 }));
    ground.push(planeText("RESTAURATION", 58.5, 33.2, 0.03, "floor", 12, "#8a6a2e", { ls: 2 }));

    // Outer walls: tall at the back (north, west), low in front (open-roof cut-away).
    wall(14, 1.7, 68.3, 2, 3.2, SAND);
    wall(13.7, 1.7, 14, 34.3, 3.2, SAND);
    wall(68, 2, 68.3, 34.3, 0.7, SAND);
    wall(14, 34, 33, 34.3, 0.7, SAND);
    wall(41, 34, 68.3, 34.3, 0.7, SAND);
    // Internal partitions (low).
    const P1 = 1.1, PC = "#ddd0b8";
    for (const x of [23, 31, 41, 49, 57]) wall(x - 0.08, 2, x + 0.08, 13, P1, PC);
    wall(31, 5.92, 33, 6.08, P1, PC); wall(32.92, 2, 33.08, 6, P1, PC);
    wall(14, 12.92, 21, 13.08, P1, PC);                                   // admin front, door at 21-23
    wall(49, 12.92, 52, 13.08, P1, PC); wall(54, 12.92, 68, 13.08, P1, PC); // ops / server fronts
    wall(18.92, 13, 19.08, 16.5, P1, PC); wall(18.92, 18.5, 19.08, 23, P1, PC); // IoT room, door
    wall(14, 22.92, 19, 23.08, P1, PC);
    for (const x of [23, 31, 41, 49]) wall(x - 0.08, 23, x + 0.08, 34, P1, PC);
    wall(31, 29.92, 33, 30.08, P1, PC); wall(32.92, 30, 33.08, 34, P1, PC);
    wall(14, 22.92, 21, 23.08, P1, PC);                                   // security front, door 21-23
    // Shop fronts: glass, with a fascia sign facing the promenade for the north shops.
    for (const id of ["shopA", "shopC"]) {
      const [x0, , x1, y1] = A[id].rect;
      wall(x0 + 0.1, y1 - 0.1, x0 + 2.6, y1 + 0.05, 2.4, "#bcd8e6", { opacity: 0.35, stroke: "#8fb3c6" });
      wall(x0 + 5.0, y1 - 0.1, x1 - 0.1, y1 + 0.05, 2.4, "#bcd8e6", { opacity: 0.35, stroke: "#8fb3c6" });
      box(x0 + 0.1, y1 - 0.15, x1 - 0.1, y1 + 0.1, 2.4, 0.7, A[id].brand, { bias: 0.2 });
      solid(x1 + y1 + 0.5, planeText(A[id].sign, (x0 + x1) / 2, y1 + 0.11, 2.55, "y", 6.2, "#fff"));
    }
    for (const id of ["shopB", "shopD"]) {
      const [x0r, y0, x1] = A[id].rect;
      const x0 = id === "shopD" ? x1 - 1.6 : x0r;          // shop D's blade sign stays clear of the fountain
      wall(x0r + 0.1, y0 - 0.05, x0r + 2.6, y0 + 0.1, 0.5, "#bcd8e6", { opacity: 0.5, stroke: "#8fb3c6" });
      wall(x0r + 5.0, y0 - 0.05, x1 - 0.1, y0 + 0.1, 0.5, "#bcd8e6", { opacity: 0.5, stroke: "#8fb3c6" });
      // Blade sign sticking out into the promenade, readable from the camera.
      box(x0 + 0.6, y0 - 1.9, x0 + 0.75, y0 - 0.1, 2.2, 1.0, A[id].brand, { bias: 0.3 });
      solid(x0 + 0.75 + y0 + 0.2, planeText(A[id].sign.split(" · ")[0], x0 + 0.76, y0 - 1.0, 2.5, "x", 4.6, "#fff"));
      solid(x0 + 0.75 + y0 + 0.2, planeText(A[id].sign.split(" · ")[1], x0 + 0.76, y0 - 1.0, 2.95, "x", 3.6, "#fff", { weight: 500 }));
    }
    // Entrance portal: horseshoe arch on the south facade.
    entrancePortal();
    // Room signs (wall plaques on the back walls).
    solid(18.5 + 2, planeText("ADMINISTRATION", 18.5, 2.05, 2.6, "y", 5.5, "#36506f"));
    solid(53 + 2, planeText("EXPLOITATION", 53, 2.05, 2.6, "y", 5.5, "#4a3570"));
    solid(62.5 + 2, planeText("SALLE SERVEURS", 62.5, 2.05, 2.75, "y", 5.5, "#1f4c6b"));
    solid(14.05 + 18, planeText("LOCAL IoT", 14.05, 18, 2.6, "x", 5, "#4d6b17"));
    solid(14.05 + 28.5, planeText("POSTE DE SÉCURITÉ", 14.05, 28.5, 2.6, "x", 4.6, "#8e2c39"));
  }

  function entrancePortal() {
    const x0 = 33.2, x1 = 40.8, y = 34.15, H = 5.0;
    // Facade panel with a horseshoe arch cut out (even-odd), plus zellige band and sign.
    const outer = [P(x0, y, 0), P(x1, y, 0), P(x1, y, H), P(x0, y, H)];
    const cx = (x0 + x1) / 2, r = 2.0, sh = 2.4;
    const arch = [];
    arch.push(P(cx - r * 0.82, y, 0));
    for (let k = 0; k <= 24; k++) {
      const a = Math.PI + 0.6 - (k / 24) * (Math.PI + 1.2);
      arch.push(P(cx + r * Math.cos(a), y, sh + r * Math.sin(-a) * -1));
    }
    arch.push(P(cx + r * 0.82, y, 0));
    const d = "M" + outer.map((q) => q.join(",")).join(" L") + " Z M" + arch.map((q) => q.map((v) => v.toFixed(1)).join(",")).join(" L") + " Z";
    let s = `<path d="${d}" fill="${TERRA}" fill-rule="evenodd" stroke="#8f4523" stroke-width="0.5"/>`;
    const band = [P(x0, y, H - 1.05), P(x1, y, H - 1.05), P(x1, y, H - 0.65), P(x0, y, H - 0.65)];
    s += `<polygon points="${pts(band)}" fill="${TEAL}"/>`;
    for (let x = x0 + 0.3; x < x1 - 0.2; x += 0.6) {
      const dm = [P(x, y, H - 0.85 + 0.17), P(x + 0.17, y, H - 0.85), P(x, y, H - 0.85 - 0.17), P(x - 0.17, y, H - 0.85)];
      s += `<polygon points="${pts(dm)}" fill="#f3e6c8"/>`;
    }
    s += planeText("SMARTMALL", cx, y + 0.01, H - 0.18, "y", 8.5, "#fff7e8", { ls: 1.5 });
    s += planeText("سمارت مول", cx, y + 0.01, H - 1.35, "y", 5.2, "#fff7e8", { weight: 600 });
    solid(x1 + y + 1, s);
    box(x0 - 0.5, y - 0.3, x0, y + 0.2, 0, H + 0.3, shade(TERRA, 0.9), { bias: 1 });
    box(x1, y - 0.3, x1 + 0.5, y + 0.2, 0, H + 0.3, shade(TERRA, 0.9), { bias: 1 });
    palm(31.5, 35.6, 3.2); palm(42.5, 35.6, 3.2);
  }

  // ------------------------------------------------------------------ shop windows: what each shop sells, readable from afar
  function rack(x0, x1, y, garments) {                 // clothes rail along x with hanging garments
    box(x0, y - 0.05, x0 + 0.08, y + 0.05, 0, 1.6, "#9aa0a6");
    box(x1 - 0.08, y - 0.05, x1, y + 0.05, 0, 1.6, "#9aa0a6");
    box(x0, y - 0.04, x1, y + 0.04, 1.55, 0.06, "#9aa0a6", { bias: 0.02 });
    const n = Math.floor((x1 - x0 - 0.2) / 0.26);
    for (let k = 0; k < n; k++) {
      const gx = x0 + 0.14 + k * 0.26, len = k % 3 === 1 ? 1.05 : 0.8;
      box(gx, y - 0.32, gx + 0.12, y + 0.32, 1.5 - len, len, garments[k % garments.length], { bias: 0.01 });
    }
  }
  function mannequin(x, y, color) {
    box(x - 0.25, y - 0.25, x + 0.25, y + 0.25, 0, 0.08, "#cfd4d8");
    box(x - 0.03, y - 0.03, x + 0.03, y + 0.03, 0.08, 0.5, "#9aa0a6");
    box(x - 0.24, y - 0.15, x + 0.24, y + 0.15, 0.58, 0.85, color);                 // dress / jacket
    box(x - 0.08, y - 0.08, x + 0.08, y + 0.08, 1.43, 0.12, "#e7d4c0");
    const [X, Y] = P(x, y, 1.72);
    solid(x + y + 0.05, `<circle cx="${X}" cy="${Y}" r="1.7" fill="#ead9c6" stroke="#b9a48e" stroke-width="0.3"/>`);
  }
  function screenPanel(x0, x1, y, z0, z1, glow) {       // flat screen hung on a south-facing (+y) plane
    let s = `<polygon points="${pts([P(x0, y, z1), P(x1, y, z1), P(x1, y, z0), P(x0, y, z0)])}" fill="#14181f" stroke="#000" stroke-width="0.3"/>`;
    s += `<polygon points="${pts([P(x0 + 0.06, y + 0.01, z1 - 0.06), P(x1 - 0.06, y + 0.01, z1 - 0.06), P(x1 - 0.06, y + 0.01, z0 + 0.06), P(x0 + 0.06, y + 0.01, z0 + 0.06)])}" fill="${glow}"/>`;
    return s;
  }
  const SHOP_DISPLAY = {
    shopA(x0) {                                         // fashion: clothes rails and two mannequins in the window
      rack(x0 + 0.5, x0 + 3.0, 2.8, ["#c2185b", "#f8bbd0", "#263238", "#ffffff", "#7b1fa2"]);
      rack(x0 + 3.4, x0 + 6.0, 2.8, ["#1565c0", "#90caf9", "#f5f5f5", "#ad1457"]);
      rack(x0 + 4.4, x0 + 7.2, 7.4, ["#ef6c00", "#fff3e0", "#5d4037", "#c2185b"]);
      mannequin(x0 + 1.2, 12.0, "#c2185b"); mannequin(x0 + 6.8, 12.0, "#263238");
    },
    shopC(x0) {                                         // electronics: wall of TVs, display tables with phones and laptops
      let w = "";
      for (let k = 0; k < 3; k++) w += screenPanel(x0 + 0.5 + k * 2.4, x0 + 2.6 + k * 2.4, 2.06, 1.2, 2.5, ["#3aa0ff", "#00c2a8", "#7c4dff"][k]);
      solid(x0 + 4 + 2.1, w);
      for (const tx of [x0 + 1.8, x0 + 5.3]) {
        box(tx - 0.9, 6.4, tx + 0.9, 7.4, 0, 0.85, "#f5f5f5", { yface: "#cfd8dc" });
        for (let k = 0; k < 3; k++) box(tx - 0.7 + k * 0.55, 6.75, tx - 0.4 + k * 0.55, 7.05, 0.85, 0.05, "#1b1f27", { top: "#4fc3f7", bias: 0.02 });
      }
      w = screenPanel(x0 + 5.6, x0 + 7.6, 12.2, 0.6, 1.8, "#00b0ff");          // big screen in the window
      box(x0 + 6.5, 12.1, x0 + 6.7, 12.3, 0, 0.6, "#333");
      solid(x0 + 6.6 + 12.3, w);
    },
    shopB(x0) {                                         // craft: shelves of tagines and pottery, a rug on the wall
      for (const sx of [x0 + 0.4, x0 + 2.8]) {
        box(sx, 33.2, sx + 2.0, 33.9, 0, 1.6, "#a1887f");
        for (let k = 0; k < 3; k++) {
          const cx = sx + 0.35 + k * 0.65, c = ["#c46a3c", "#1f7a6d", "#2b5d8a"][k];
          box(cx - 0.22, 33.35, cx + 0.22, 33.75, 1.6, 0.14, c, { bias: 0.02 });
          const [X, Y] = P(cx, 33.55, 1.74), [Xt, Yt] = P(cx, 33.55, 2.2);
          solid(cx + 33.55 + 0.05, `<polygon points="${X - 3.6},${Y} ${X + 3.6},${Y} ${Xt},${Yt}" fill="${shade(c, 1.1)}" stroke="${shade(c, 0.7)}" stroke-width="0.4"/>`);
        }
      }
      box(x0 + 5.4, 28.8, x0 + 6.2, 29.6, 0, 0.6, "#8d6e63");
    },
    shopD(x0) {                                         // café & books: bookcases and a café table
      for (const sx of [x0 + 0.4, x0 + 2.8]) {
        box(sx, 33.2, sx + 2.0, 33.9, 0, 2.0, "#6d4c41");
        for (let r = 0; r < 3; r++) for (let k = 0; k < 7; k++)
          box(sx + 0.1 + k * 0.26, 33.05, sx + 0.3 + k * 0.26, 33.2, 0.2 + r * 0.6, 0.42, ["#e53935", "#fdd835", "#43a047", "#1e88e5", "#f5f5f5", "#8e24aa", "#fb8c00"][(k + r * 2) % 7], { bias: 0.03 });
      }
      box(x0 + 5.6, 28.6, x0 + 6.4, 29.4, 0, 0.75, "#f5f5f5"); box(x0 + 6.6, 28.8, x0 + 7.0, 29.2, 0, 0.45, "#6d4c41");
    },
  };

  function furniture() {
    // Administration: desks, chairs, plant.
    for (const x of [17.2, 20.6]) { box(x - 0.8, 5.6, x + 0.8, 6.4, 0, 0.75, WOOD); box(x - 0.3, 6.8, x + 0.3, 7.3, 0, 0.5, "#555"); }
    box(14.6, 11.4, 15.3, 12.1, 0, 0.6, "#8d6e4f"); palm(15, 11.8, 0.8, 0.6);
    // Shops: counters (POS on top), back desk for the shop PC, shelves with products.
    const shops = { shopA: ["#c2185b", 26.4, 9.6, 29.2, 4.4, "n"], shopC: ["#1565c0", 44.4, 9.6, 47.2, 4.4, "n"],
                    shopB: ["#e07b24", 26.4, 26.4, 29.2, 31.0, "s"], shopD: ["#2e7d32", 44.4, 26.4, 47.2, 31.0, "s"] };
    for (const id in shops) {
      const [c, px, py, dx, dy, side] = shops[id];
      box(px - 1.7, py - 0.45, px + 1.7, py + 0.45, 0, 1.05, "#f1e9dc", { yface: c, xface: shade(c, 0.75) });
      box(dx - 0.9, dy - 0.4, dx + 0.9, dy + 0.4, 0, 0.75, WOOD);
      const x0 = I.AREAS.find((a) => a.id === id).rect[0];
      SHOP_DISPLAY[id](x0);
    }
    // Exploitation: desk with two screens, chair.
    box(51.6, 7.0, 53.6, 7.8, 0, 0.75, WOOD); box(52.3, 8.2, 52.9, 8.7, 0, 0.5, "#555");
    box(55.2, 3.6, 56.1, 4.4, -0.0, 0.0001, "#888");
    // Security post: desk facing a video wall on the north wall.
    box(17.6, 27.6, 20.4, 28.4, 0, 0.75, WOOD); box(18.5, 28.8, 19.1, 29.3, 0, 0.5, "#555");
    let vw = "";
    for (let r = 0; r < 2; r++) for (let c = 0; c < 3; c++) {
      const x = 16.6 + c * 1.45, z = 1.4 + r * 0.85;
      vw += `<polygon points="${pts([P(x, 23.1, z + 0.75), P(x + 1.35, 23.1, z + 0.75), P(x + 1.35, 23.1, z), P(x, 23.1, z)])}" fill="#1d3557" stroke="#0d1b2a" stroke-width="0.4"/>`;
      vw += `<polygon points="${pts([P(x + 0.1, 23.11, z + 0.65), P(x + 1.25, 23.11, z + 0.65), P(x + 1.25, 23.11, z + 0.1), P(x + 0.1, 23.11, z + 0.1)])}" fill="${["#4f7cac", "#6c9a8b", "#8aa1b1"][(r + c) % 3]}"/>`;
    }
    solid(19 + 23.2, vw);
    // IoT room: wall shelf under the gateway.
    box(15.8, 19.1, 17.0, 20.1, 0, 0.9, "#9c8b74");
    // Promenade: fountain, benches, planters, pillars carrying the smoke detector and siren.
    box(35.0, 16.0, 39.0, 20.0, 0, 0.5, "#e7d8bb", { top: "#5fa8c7" });
    box(36.6, 17.6, 37.4, 18.4, 0.5, 1.1, "#d4c09a");
    box(36.2, 17.2, 37.8, 18.8, 1.6, 0.18, "#e7d8bb", { top: "#7cc0db", bias: 0.05 });
    {
      const [X, Y] = P(37, 18, 1.78);
      let j = "";
      for (let k = 0; k < 6; k++) { const a = (k / 6) * Math.PI * 2, ex = X + Math.cos(a) * 17, ey = Y + Math.sin(a) * 8.5 + 14;
        j += `<path d="M${X},${Y} Q${(X + ex) / 2},${Y - 15} ${ex},${ey}" stroke="#7fd0ee" stroke-width="1.3" fill="none" opacity=".9"/>`; }
      j += `<path d="M${X},${Y} L${X},${Y - 12}" stroke="#bfe9f7" stroke-width="2" stroke-linecap="round"/>`;
      solid(37 + 18 + 0.2, j);
    }
    for (const [x, y] of [[25, 15.2], [49, 15.2], [25, 20.8], [49, 20.8], [60, 15.2], [60, 20.8]]) box(x - 1, y - 0.3, x + 1, y + 0.3, 0, 0.45, WOOD);
    for (const [x, y] of [[31.5, 14.3], [42.5, 14.3], [31.5, 21.7], [42.5, 21.7]]) { box(x - 0.5, y - 0.5, x + 0.5, y + 0.5, 0, 0.7, "#a7865e"); palm(x, y, 1.6, 0.7); }
    for (const [x, y] of [[21.5, 15.5], [21.5, 20.8], [46, 14.0]]) box(x - 0.2, y - 0.2, x + 0.2, y + 0.2, 0, 3.0, "#d9ccb4");
    // Food court: kiosks with awnings and tables.
    // Food court: four counters, each with its menu board and its dishes, and tables under parasols.
    const KIOSKS = [[50.6, "#d84315", "TAJINE", ["Tajine poulet", "Couscous", "Harira"]], [55.2, "#6d4c41", "CAFÉ", ["Nous-nous", "Thé menthe", "Msemen"]],
                    [59.8, "#00897b", "PIZZA", ["Margherita", "4 fromages", "Calzone"]], [64.4, "#f9a825", "JUS", ["Orange", "Avocat", "Panaché"]]];
    for (const [x, c, name, items] of KIOSKS) {
      box(x, 32.4, x + 3.4, 33.9, 0, 2.4, "#efe4cf", { yface: shade(c, 0.95) });      // kitchen block
      box(x - 0.1, 31.2, x + 3.5, 32.2, 0, 1.05, "#fafafa", { xface: shade(c, 0.8), yface: c, top: "#e0e0e0" });  // service counter
      for (let k = 0; k < 4; k++) box(x + 0.3 + k * 0.8, 31.45, x + 0.8 + k * 0.8, 31.95, 1.05, 0.12, ["#ffcc80", "#a5d6a7", "#ef9a9a", "#fff59d"][k], { bias: 0.02 });
      box(x - 0.15, 31.0, x + 3.55, 31.5, 2.5, 0.22, c, { bias: 0.4 });                // awning
      // Menu board above the awning, facing the visitors' side of the camera.
      const mz0 = 2.85, mz1 = 4.15, my = 32.3;
      let m = `<polygon points="${pts([P(x + 0.1, my, mz1), P(x + 3.3, my, mz1), P(x + 3.3, my, mz0), P(x + 0.1, my, mz0)])}" fill="#1f2421" stroke="${c}" stroke-width="1"/>`;
      m += planeText(name, x + 1.7, my + 0.01, mz1 - 0.38, "y", 5.6, "#fff7e0", { ls: 1 });
      items.forEach((t, k) => { m += planeText(t, x + 0.3, my + 0.01, mz1 - 0.68 - k * 0.22, "y", 1.9, "#d7e8c8", { anchor: "start", weight: 500 }); });
      solid(x + 3.4 + my + 0.9, m);
    }
    for (let i = 0; i < 6; i++) {
      const x = 51.5 + (i % 3) * 5.2, y = 25.4 + Math.floor(i / 3) * 3.2;
      box(x - 0.6, y - 0.6, x + 0.6, y + 0.6, 0, 0.75, "#f5f5f5");
      for (const [dx, dy] of [[-1, 0], [1, 0], [0, 1], [0, -1]]) box(x + dx - 0.2, y + dy - 0.2, x + dx + 0.2, y + dy + 0.2, 0, 0.45, "#c46a3c");
      parasol(x, y, ["#d84315", "#00897b", "#f9a825"][i % 3]);
    }
    // Parking: cars, lamp posts, trees, barrier island.
    const colors = ["#b71c1c", "#eeeeee", "#263238", "#1565c0", "#9e9e9e", "#f9a825", "#2e7d32", "#4e342e"];
    let k = 0;
    for (let x = 17.3; x < 66; x += 2.6) {
      if ((k * 7) % 5 !== 1) car(x, 39.5, colors[k % colors.length], "y");
      if ((k * 3) % 4 !== 2) car(x, 47.8, colors[(k + 3) % colors.length], "y");
      k++;
    }
    for (const x of [20, 44, 62]) box(x - 0.12, 43.4, x + 0.12, 43.6, 0, 4.0, "#7a7f86");
    // Entry lane: a car waiting at the barrier, its window next to the badge kiosk.
    ground.push(`<polyline points="${pts([P(11.2, 40.2, 0.03), P(11.2, 44.6, 0.03)])}" stroke="#f4f4f4" stroke-width="1.4" fill="none"/>`);
    ground.push(polyFlat([[3.0, 42.1], [5.0, 42.1], [5.0, 41.6], [6.2, 42.5], [5.0, 43.4], [5.0, 42.9], [3.0, 42.9]], 0.03, "#f4f4f4"));
    car(8.0, 41.0, "#d32f2f", "x");
    for (const x of [18, 30, 52, 64]) palm(x, 52.2, 3.0);
  }

  // ------------------------------------------------------------------ devices
  const DIMS = { switch: [0.9, 0.6, 1.3], l3switch: [1.6, 1.0, 2.1], router: [1.4, 1.0, 1.7], server: [1.3, 1.0, 2.0],
                 pc: [0.75, 0.14, 0.5], pos: [0.5, 0.42, 0.32], printer: [0.75, 0.55, 0.45], ap: [0.6, 0.6, 0.12],
                 camera: [0.75, 0.42, 0.38], gateway: [0.6, 0.32, 0.3], cloudsrv: [1.4, 1.0, 2.2],
                 badge: [0.5, 0.4, 1.55], barrier: [0.3, 4.2, 1.3], sensor: [0.36, 0.36, 0.95], smoke: [0.5, 0.5, 0.12], siren: [0.45, 0.45, 0.35] };
  const DCOL = { switch: "#3c4a5c", l3switch: "#1f3a5a", router: "#6b4a2b", server: "#2f3640", pc: "#2b2f36", pos: "#263238",
                 printer: "#eceff1", ap: "#f5f7fa", camera: "#90a4ae", gateway: "#558b2f", cloudsrv: "#546e7a",
                 badge: "#37474f", barrier: "#e53935", sensor: "#fbc02d", smoke: "#fafafa", siren: "#e53935" };

  // Label placement for devices standing side by side (server room row, shop desks): [dx em, dy em, anchor].
  const LABEL_POS = { "R-EDGE": [-0.4, 0, "end"], "DSW-1": [0, -1.3, "middle"], "DSW-2": [0.4, 0, "start"],
                      "SW-SRV": [0.4, -1.3, "start"], "SRV-APP": [-0.3, 0, "end"], "SRV-INFRA": [0, -1.3, "middle"],
                      "NVR": [0.3, 0, "start"], "PC-SHOP-A": [0, -1.2, "middle"], "SW-IOT": [0, -1.3, "middle"],
                      "SW-SEC": [-0.3, 0, "end"], "R-ISP": [-0.4, 0, "end"], "SRV-EXTERNAL": [0.4, 0, "start"] };
  const LABELS = {};                                 // id -> label markup, reused in the top label layer
  function topOf(e) { const d = DIMS[e.kind]; return [e.pos[0], e.pos[1], e.pos[2] + d[2]]; }

  function deviceSvg(e) {
    const [x, y, z] = e.pos, [w, dpt, h] = DIMS[e.kind], c = DCOL[e.kind];
    const x0 = x - w / 2, x1 = x + w / 2, y0 = y - dpt / 2, y1 = y + dpt / 2;
    let s = "";
    if (e.kind === "camera" && e.id === "CAM-PARKING") s += boxSvg(x - 0.1, y - 0.1, x + 0.1, y + 0.1, 0, z, "#7a7f86");
    if (e.kind === "ap" || e.kind === "camera" || e.kind === "smoke" || e.kind === "siren") {
      if (z > 0.5 && e.id !== "CAM-PARKING" && e.area !== "promenade") s += boxSvg(x - 0.06, y - 0.06, x + 0.06, y + 0.06, 0, z, "#c9bfae");
    }
    if (e.kind === "barrier") {
      // End fork the arm rests on, the striped arm, then the housing with its lamp (drawn last: nearest).
      s += boxSvg(x - 0.07, y - 2.55, x + 0.07, y - 2.41, 0, 0.92, "#eceff1");
      s += boxSvg(x - 0.16, y - 2.6, x + 0.16, y - 2.36, 0.86, 0.12, "#37474f");
      for (let i = 0; i < 9; i++) s += boxSvg(x - 0.12, y - 2.5 + i * 0.5, x + 0.12, y - 2.0 + i * 0.5, 0.92, 0.26, i % 2 ? "#ffffff" : "#e53935");
      s += boxSvg(x - 0.42, y + 2.0, x + 0.42, y + 2.85, 0, 1.25, "#f2f4f5", { yface: "#dfe3e6" });
      s += boxSvg(x - 0.42, y + 2.0, x + 0.42, y + 2.85, 0.15, 0.14, "#fbc02d");
      const [X, Y] = P(x, y + 2.42, 1.4);
      s += `<ellipse cx="${X}" cy="${Y}" rx="2.6" ry="1.6" fill="#ff7043" stroke="#bf360c" stroke-width="0.4"/>`;
      return s;
    }
    if (e.kind === "badge") {
      // Kiosk at the driver's window: post, head with a screen and a contactless reader facing the lane (+y).
      s += boxSvg(x - 0.09, y - 0.09, x + 0.09, y + 0.09, 0, 0.95, "#78909c");
      s += boxSvg(x0, y0, x1, y1, 0.95, 0.55, "#263238");
      s += boxSvg(x0 - 0.05, y0 - 0.05, x1 + 0.05, y1 + 0.12, 1.5, 0.06, "#455a64");
      const yf = y1 + 0.005;
      s += `<polygon points="${pts([P(x0 + 0.07, yf, 1.42), P(x1 - 0.07, yf, 1.42), P(x1 - 0.07, yf, 1.24), P(x0 + 0.07, yf, 1.24)])}" fill="#4fc3f7"/>`;
      const [X, Y] = P(x, yf, 1.08);
      s += `<circle cx="${X}" cy="${Y}" r="1.1" fill="#69f0ae"/>`;
      for (const r of [2.0, 3.0]) s += `<path d="M${X + r * 0.6},${Y - r * 0.8} Q${X + r * 1.25},${Y} ${X + r * 0.6},${Y + r * 0.8}" stroke="#69f0ae" stroke-width="0.6" fill="none"/>`;
      return s;
    }
    if (e.kind === "sensor") {
      s += boxSvg(x - 0.05, y - 0.05, x + 0.05, y + 0.05, 0, 0.6, "#78909c");
      s += boxSvg(x0, y0, x1, y1, 0.6, 0.35, c, { xface: "#f9a825" });
      const [X, Y] = P(x, y1, 0.78);
      s += `<circle cx="${X}" cy="${Y}" r="1.1" fill="#e53935"/>`;
      return s;
    }
    if (e.kind === "pc") {
      s += boxSvg(x - 0.06, y - 0.03, x + 0.06, y + 0.05, z, 0.12, "#333");
      s += boxSvg(x0, y0, x1, y1, z + 0.12, h, c, { yface: "#5aa0d8" });
      return s;
    }
    if (e.kind === "pos") {
      s += boxSvg(x0, y0, x1, y1, z, h, c, { top: "#4caf50" });
      s += boxSvg(x0 + 0.05, y1 - 0.02, x1 - 0.05, y1 + 0.18, z, 0.08, "#455a64");
      return s;
    }
    s += boxSvg(x0, y0, x1, y1, z, h, c);
    if (["switch", "l3switch", "router", "server", "cloudsrv"].includes(e.kind)) {
      // Front (+y) face details: LED rows.
      const rows = e.kind === "switch" ? 2 : 4;
      for (let r = 0; r < rows; r++) {
        const zz = z + h - 0.25 - r * (h - 0.4) / Math.max(1, rows - 1) * 0.9;
        const led = e.kind === "server" && e.id === "NVR" ? "#ff7043" : e.kind === "router" ? "#ffb74d" : "#69f0ae";
        s += `<polyline points="${pts([P(x0 + 0.12, y1 + 0.01, zz), P(x1 - 0.12, y1 + 0.01, zz)])}" stroke="${led}" stroke-width="1.1" stroke-dasharray="1.4 1.2"/>`;
      }
    }
    if (e.kind === "ap") {
      const [X, Y] = P(x, y, z + h);
      for (const r of [3, 5.5]) s += `<path d="M${X - r},${Y - 1 - r * 0.5} Q${X},${Y - 1 - r * 1.3} ${X + r},${Y - 1 - r * 0.5}" stroke="#1e88e5" stroke-width="0.9" fill="none"/>`;
    }
    if (e.kind === "camera") {
      const [X, Y] = P(x1, y1, z + h / 2);
      s += `<circle cx="${X}" cy="${Y}" r="1.6" fill="#263238"/>`;
    }
    if (e.kind === "gateway") {
      const [X, Y] = P(x0 + 0.1, y0, z + h);
      s += `<line x1="${X}" y1="${Y}" x2="${X - 1}" y2="${Y - 5}" stroke="#333" stroke-width="0.6"/>`;
    }
    return s;
  }

  function deviceGroup(e, local) {
    const t = topOf(e), [X, Y] = P(t[0], t[1], t[2]);
    const [FX, FY] = P(e.pos[0], e.pos[1], 0);
    const [dx, dy, anchor] = LABEL_POS[e.id] || [0, 0, "middle"];
    LABELS[e.id] = `<g class="dlabel" transform`;
    const lbl = `<g class="dlabel" transform="translate(${X.toFixed(1)},${(Y - 4).toFixed(1)})">` +
                `<text class="dl" dx="${dx}em" dy="${dy}em" style="text-anchor:${anchor}">${esc(e.id)}</text></g>`;
    LABELS[e.id] = lbl;
    return `<g class="dev${local ? " local" : ""}${PER.emulated(e.id) ? "" : " design"}" data-id="${e.id}">` +
           `<ellipse class="halo" cx="${FX.toFixed(1)}" cy="${FY.toFixed(1)}" rx="13" ry="7.5"/>` +
           deviceSvg(e) +
           `<circle class="hit" cx="${X.toFixed(1)}" cy="${(Y + 4).toFixed(1)}" r="9"/>` + lbl + `</g>`;
  }

  // ------------------------------------------------------------------ cables
  function route(a, b, off) {
    const A = topOf(a), B = topOf(b), T = TRAY + off;
    return [P(A[0], A[1], A[2]), P(A[0], A[1], T), P(B[0], A[1], T), P(B[0], B[1], T), P(B[0], B[1], B[2])];
  }
  function cableSvg(l, idx, cls, offBase) {
    const a = I.get(l.a), b = I.get(l.b);
    if (l.kind === "local") {
      const A = topOf(a), B = topOf(b);
      const [x1, y1] = P(A[0], A[1], A[2]), [x2, y2] = P(B[0], B[1], B[2]);
      const mx = (x1 + x2) / 2, my = Math.min(y1, y2) - 40;
      return `<path class="cable k-local ${cls}${PER.emulated(l.id) ? "" : " design"}" data-link="${l.id}" d="M${x1},${y1} Q${mx},${my} ${x2},${y2}"/>`;
    }
    const off = (offBase || 0) + (idx % 9) * 0.07;
    return `<polyline class="cable k-${l.kind} ${cls}${PER.emulated(l.id) ? "" : " design"}" data-link="${l.id}" points="${pts(route(a, b, off))}"/>`;
  }

  // ------------------------------------------------------------------ public API
  const M = {
    svg: null, vb: null, full: null, anim: null, onSelect: null, onArea: null,
    init(svg, handlers) {
      this.svg = svg; this.onSelect = handlers.onSelect; this.onArea = handlers.onArea; this.onZoom = handlers.onZoom;
      solids = []; ground = [];
      building(); furniture();
      for (const n of I.NODES) solid(n.pos[0] + n.pos[1] + (n.kind === "pc" || n.kind === "pos" ? 0.6 : 0.2), deviceGroup(n, false));
      for (const d of I.LOCALS) solid(d.pos[0] + d.pos[1] + 2.4, deviceGroup(d, true));
      solids.sort((p, q) => p.d - q.d);
      const internet = this.internetIsland();
      const areaLabels = this.areaLabels();
      svg.innerHTML =
        `<defs><filter id="glow" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="2.2" result="b"/>` +
        `<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>` +
        `<g class="ground">${ground.join("")}${internet}</g>` +
        `<g class="solids">${solids.map((s) => s.s).join("")}</g>` +
        `<g class="cables"></g><g class="flows"></g><g class="alabels">${areaLabels}</g><g class="toplabels"></g><g class="diaglayer"></g><g class="oplayer"></g>`;
      this.cableLayer = svg.querySelector(".cables");
      this.flowLayer = svg.querySelector(".flows");
      this.labelLayer = svg.querySelector(".toplabels");
      this.opLayer = svg.querySelector(".oplayer");
      this.diagLayer = svg.querySelector(".diaglayer");
      const all = [...svg.querySelectorAll(".ground, .solids")].map((g) => g.getBBox());
      const x0 = Math.min(...all.map((b) => b.x)), y0 = Math.min(...all.map((b) => b.y));
      const x1 = Math.max(...all.map((b) => b.x + b.width)), y1 = Math.max(...all.map((b) => b.y + b.height));
      this.full = [x0, y0, x1 - x0, y1 - y0];
      this.sizeLabels();
      this.bindEvents();
      this.renderCables([]);
    },
    internetIsland() {
      const [x0, y0, x1, y1] = I.AREAS.find((a) => a.id === "internet").rect;
      let s = flat(x0, y0, x1, y1, 0, "#dfe9f2", 'stroke="#7d93a8" stroke-width="0.8" stroke-dasharray="5 4"');
      const [X, Y] = P(79, -8.6, 0);
      s += `<g transform="translate(${X},${Y - 18})" opacity="0.9"><path d="M-30,10 a12,12 0 0 1 10,-16 a16,16 0 0 1 28,-4 a12,12 0 0 1 20,8 a10,10 0 0 1 -2,18 z" fill="#ffffff" stroke="#9fb3c8"/></g>`;
      return s;
    },
    // Zone labels: white pills of constant screen size, in priority order (first kept when two collide).
    areaLabels() {
      const L = [
        ["Salle serveurs", 62.5, 8.0, 3.4, "#2e6f95"], ["Poste de sécurité", 18.5, 31.5, 2.4, "#b23a48"], ["Entrée", 37, 36.0, 5.6, "#7a3b1d"],
        ["Galerie nord", 37, 8.5, 2.2, "#c2185b"], ["Galerie sud", 37, 27.5, 2.2, "#e07b24"], ["Restauration", 58.5, 30.0, 3.4, "#0f8b8d"],
        ["Administration", 18.5, 7.5, 2.4, "#5b7db1"], ["Exploitation", 53, 10.5, 2.2, "#6a4c93"], ["Parking", 40, 44.0, 1.5, "#475569"],
        ["Local IoT", 16.5, 18.0, 2.6, "#6b8f23"], ["Internet simulé", 79, -7.5, 3.8, "#5c6f82"],
      ];
      return L.map(([t, x, y, z, c], k) => { const [X, Y] = P(x, y, z);
        return `<g class="alabel" data-prio="${k}" transform="translate(${X.toFixed(1)},${Y.toFixed(1)})"><g class="ali" style="--c:${c}">` +
               `<rect rx="15" ry="15" height="30" y="-15"/><circle r="4.5"/><text>${esc(t)}</text></g></g>`; }).join("");
    },
    // Size each pill to its text once the labels are in the document.
    sizeLabels() {
      for (const g of this.svg.querySelectorAll(".alabel")) {
        const t = g.querySelector("text"), w = t.getComputedTextLength() || t.textContent.length * 8;
        const W = w + 40;
        g.querySelector("rect").setAttribute("x", -W / 2); g.querySelector("rect").setAttribute("width", W);
        g.querySelector("circle").setAttribute("cx", -W / 2 + 15);
        t.setAttribute("x", -W / 2 + 26);
      }
    },
    // Label hierarchy: zone pills in the general view, device labels close up; a label that would overlap a label
    // of higher priority is hidden (selection and diagnostic labels are in the top layer and always win).
    declutter() {
      cancelAnimationFrame(this.dcl);
      this.dcl = requestAnimationFrame(() => {
        const taken = [];
        const free = (r) => !taken.some((q) => r.left < q.right + 4 && r.right > q.left - 4 && r.top < q.bottom + 2 && r.bottom > q.top - 2);
        // what is drawn above every label: the diagnostic rank badges and the callouts of a trial; labels give way to them
        for (const g of this.svg.querySelectorAll(".diaglayer .dbadge, .oplayer .oppill")) {
          const r = g.getBoundingClientRect();
          if (r.width) taken.push(r);
        }
        // top layer: the selection and the diagnostic targets always keep their label; the related devices give way
        const tops = [...this.svg.querySelectorAll(".toplabels .dlabel")];
        const keep = (g) => g.classList.contains("sel") || g.classList.contains("dg");
        tops.sort((a, b) => (keep(b) ? 1 : 0) - (keep(a) ? 1 : 0));
        for (const g of tops) {
          g.classList.remove("hid");
          const r = g.getBoundingClientRect();
          if (!r.width) continue;
          if (!keep(g) && !free(r)) g.classList.add("hid"); else taken.push(r);
        }
        const near = this.svg.classList.contains("near"), diag = this.svg.classList.contains("diag");
        // zone pills: in the general view, and during a diagnostic even close up (orientation), giving way to the causes
        if (!near || diag) for (const g of this.svg.querySelectorAll(".alabel")) {
          g.classList.remove("hid");
          const r = g.getBoundingClientRect();
          if (r.width && !free(r)) g.classList.add("hid"); else if (r.width) taken.push(r);
        }
        const devs = [...this.svg.querySelectorAll(".solids .dev")];
        devs.sort((a, b) => (b.classList.contains("design") ? 0 : 1) - (a.classList.contains("design") ? 0 : 1));
        for (const d of devs) {
          const g = d.querySelector(".dlabel"); if (!g) continue;
          g.classList.remove("hid");
          if (!near) continue;
          const r = g.getBoundingClientRect();
          if (r.width && !free(r)) g.classList.add("hid"); else if (r.width) taken.push(r);
        }
      });
    },
    bindEvents() {
      const svg = this.svg;
      svg.addEventListener("click", (ev) => {
        if (this.dragged) return;
        const d = ev.target.closest(".dev");
        if (d) { this.onSelect(d.dataset.id); return; }
        const c = ev.target.closest(".cable");
        if (c) { this.onSelect(c.dataset.link); return; }
        const a = ev.target.closest(".area");
        if (a) this.onArea(a.dataset.area);
      });
      svg.addEventListener("wheel", (ev) => {
        ev.preventDefault();
        const f = ev.deltaY > 0 ? 1.15 : 1 / 1.15;
        const pt = this.toSvg(ev.clientX, ev.clientY);
        const [x, y, w, h] = this.vb;
        const nw = Math.min(this.full[2] * 1.4, Math.max(60, w * f)), nh = nw * h / w;
        this.manual = true;
        this.setVB([pt[0] - (pt[0] - x) * nw / w, pt[1] - (pt[1] - y) * nh / h, nw, nh]);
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
    toSvg(cx, cy) {
      const r = this.svg.getBoundingClientRect(), [x, y, w, h] = this.vb;
      return [x + (cx - r.left) / r.width * w, y + (cy - r.top) / r.height * h];
    },
    inset: { t: 58, b: 92, l: 12, r: 12 },          // screen px kept free for the floating controls and the dock
    fit(rect) {
      const r = this.svg.getBoundingClientRect(), RW = r.width || 1600, RH = r.height || 900, ins = this.inset;
      let [x, y, w, h] = rect;
      const pad = 0.015;
      x -= w * pad; y -= h * pad; w *= 1 + 2 * pad; h *= 1 + 2 * pad;
      const aw = Math.max(120, RW - ins.l - ins.r), ah = Math.max(120, RH - ins.t - ins.b);
      const k = Math.min(aw / w, ah / h);                         // screen px per svg unit
      const cx = x + w / 2, cy = y + h / 2;
      return [cx - (ins.l + aw / 2) / k, cy - (ins.t + ah / 2) / k, RW / k, RH / k];
    },
    // manual: the user zoomed or panned by hand; automatic framing then leaves the view alone until reset by the app.
    manual: false,
    // Is the world rectangle r (metres) already well in view, in a view not much wider than the frame "room" would get?
    shows(r, room) {
      if (!this.vb || !r) return false;
      const [x, y, w, h] = this.worldRect(r), [vx, vy, vw, vh] = this.vb, m = 0.08;
      const inside = x >= vx + vw * m && y >= vy + vh * m && x + w <= vx + vw * (1 - m) && y + h <= vy + vh * (1 - m);
      return inside && vw <= this.fit(this.worldRect(room))[2] * 1.8;
    },
    zoomBy(f) {
      if (!this.vb) return;
      this.manual = true;
      const [x, y, w, h] = this.vb, nw = Math.min(this.full[2] * 1.4, Math.max(60, w * f)), nh = nw * h / w;
      this.setVB([x + (w - nw) / 2, y + (h - nh) / 2, nw, nh]);
    },
    worldRect(rect) {
      const [x0, y0, x1, y1] = rect;
      const c = [P(x0, y0, 4.5), P(x1, y0, 4.5), P(x1, y1, 0), P(x0, y1, 0), P(x0, y0, 0), P(x1, y1, 4.5)];
      const xs = c.map((p) => p[0]), ys = c.map((p) => p[1]);
      return [Math.min(...xs), Math.min(...ys), Math.max(...xs) - Math.min(...xs), Math.max(...ys) - Math.min(...ys)];
    },
    zoomTo(viewId, animate) {
      const v = I.VIEWS.find((q) => q.id === viewId) || I.VIEWS[0];
      this.zoomRect(v.rect, animate);
    },
    // Frame a world rectangle [x0, y0, x1, y1] (metres), e.g. the objects of a route step.
    zoomRect(rect, animate) {
      const target = this.fit(this.worldRect(rect));
      if (!animate || !this.vb) { this.setVB(target); return; }
      const from = this.vb.slice(), t0 = performance.now(), D = 650;
      cancelAnimationFrame(this.anim); clearTimeout(this.animEnd);
      const step = (t) => {
        const k = Math.min(1, (t - t0) / D), e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2;
        this.setVB(from.map((v0, i) => v0 + (target[i] - v0) * e));
        if (k < 1) this.anim = requestAnimationFrame(step);
      };
      this.anim = requestAnimationFrame(step);
      // Frames may be throttled (hidden tab, slow projector laptop): always land on the target.
      this.animEnd = setTimeout(() => { cancelAnimationFrame(this.anim); this.setVB(target); }, D + 80);
    },
    setVB(vb) {
      this.vb = vb;
      this.svg.setAttribute("viewBox", vb.map((v) => v.toFixed(1)).join(" "));
      const r = this.svg.getBoundingClientRect();
      const scale = (r.width || 1600) / vb[2];                   // screen px per svg unit
      this.svg.style.setProperty("--s", (1 / scale).toFixed(4));
      this.svg.classList.toggle("near", vb[2] < this.full[2] * 0.42);
      if (this.onZoom) this.onZoom(vb[2] / this.full[2]);
      this.declutter();
    },
    resize() { if (this.vb) this.setVB(this.fit([this.vb[0], this.vb[1], this.vb[2], this.vb[3]])); },
    // highlight: {sel, related:Set, links:Set, showAll:bool, flows:[{name,path,cls}], physical:Set}
    render(h) {
      this.svg.classList.toggle("routing", !!h.route);
      this.svg.classList.toggle("diag", !!(h.diag && h.diag.size));
      for (const g of this.svg.querySelectorAll(".dev")) {
        g.classList.toggle("sel", g.dataset.id === h.sel);
        g.classList.toggle("rel", h.related.has(g.dataset.id));
        const m = h.diag && h.diag.get(g.dataset.id);
        for (const r of [1, 2, 3]) g.classList.toggle("d" + r, !!m && m.rank === r);
        g.classList.toggle("dgrp", !!m && m.group);
        g.classList.toggle("unmeasured", !!(h.unmeasured && h.unmeasured.has(g.dataset.id)));
      }
      // Labels of the selection and its related devices go above walls, cables and paths.
      const top = [...h.related].filter((id) => LABELS[id]);
      if (h.sel && LABELS[h.sel]) top.push(h.sel);
      this.labelLayer.innerHTML = top.map((id) => LABELS[id].replace('class="dlabel"', `class="dlabel${id === h.sel ? " sel" : ""}${h.diag && h.diag.has(id) ? " dg" : ""}"`)).join("");
      this.declutter();
      const ids = new Set(h.links);
      const list = h.showAll ? I.allLinks() : I.allLinks().filter((l) => ids.has(l.id));
      this.renderCables(list, ids, h.showAll);
      this.renderFlows(h.flows || []);
      this.renderDiag(h);
    },
    // Diagnostic replay: rank classes on the marked cables and a rank badge above each marked target.
    renderDiag(h) {
      if (!this.diagLayer) return;
      if (!h.diag || !h.diag.size) { this.diagLayer.innerHTML = ""; return; }
      for (const c of this.cableLayer.querySelectorAll(".cable")) {
        const m = h.diag.get(c.dataset.link);
        for (const r of [1, 2, 3]) c.classList.toggle("d" + r, !!m && m.rank === r);
        c.classList.toggle("dgrp", !!m && m.group);
      }
      let s = "";
      for (const [id, m] of h.diag) {
        const e = I.get(id);
        let X, Y;
        if (e.type === "link") { const r = route(I.get(e.a), I.get(e.b), 0); [X, Y] = r[2]; }
        else { [X, Y] = P(e.pos[0], e.pos[1], 0); Y += 14; }      // on the floor, in front of the device: clear of the labels on top
        s += `<g class="dbadge r${m.rank}${m.group ? " grp" : ""}" transform="translate(${X.toFixed(1)},${Y.toFixed(1)})"><g class="dbi"><circle r="${m.ranks.length > 1 ? 19 : 15}"/><text dy="${m.ranks.length > 1 ? 5 : 6}" class="${m.ranks.length > 1 ? "multi" : ""}">${m.ranks.join("·")}</text></g></g>`;
      }
      this.diagLayer.innerHTML = s;
    },
    renderCables(list, hi, showAll) {
      if (!this.cableLayer) return;
      this.cableLayer.innerHTML = list.map((l, i) => cableSvg(l, i, hi && hi.has(l.id) ? "hi" : showAll && hi && hi.size ? "lo" : "", 0)).join("");
    },
    renderFlows(flows) {
      let s = "";
      flows.forEach((f, k) => {
        const fi = f.ci != null ? f.ci : k;
        const seg = [];
        for (let i = 0; i + 1 < f.path.length; i++) {
          const a = I.get(f.path[i]), b = I.get(f.path[i + 1]);
          const r = route(a, b, 0.9 + fi * 0.35);
          seg.push(i === 0 ? r : r.slice(1));
        }
        const all = seg.flat();
        s += `<polyline class="flow f${fi}" points="${pts(all)}"/>`;
        const [X, Y] = all[all.length - 1];
        s += `<circle class="flowend f${fi}" cx="${X}" cy="${Y}" r="3"/>`;
      });
      this.flowLayer.innerHTML = s;
    },
    // Test payment overlay (SMPayment.draw): outbound and return messages ride two lanes above the cable tray.
    renderOp(v) {
      if (!this.opLayer) return;
      if (!v || !window.SMPayment) { this.opLayer.innerHTML = ""; if (this.opKey) { this.opKey = ""; this.declutter(); } return; }
      const G = {
        hop: (a, b, dir) => {
          const l = I.linkBetween(a, b);
          if (l && l.kind === "local") {                             // local to IOT-GW: along the drawn arc, no cable tray
            const A = topOf(I.get(a)), B = topOf(I.get(b)), [x1, y1] = P(A[0], A[1], A[2]), [x2, y2] = P(B[0], B[1], B[2]);
            const mx = (x1 + x2) / 2, my = Math.min(y1, y2) - 40, out = [];
            for (let i = 0; i <= 16; i++) { const u = i / 16, w = 1 - u; out.push([w * w * x1 + 2 * w * u * mx + u * u * x2, w * w * y1 + 2 * w * u * my + u * u * y2]); }
            return out;
          }
          return route(I.get(a), I.get(b), dir === "aller" ? 1.3 : 1.9);
        },
        anchor: (id) => { const t = topOf(I.get(id)); return P(t[0], t[1], t[2]); },
        callout: { "POS-A": [0, -34, "middle"], "SRV-EXTERNAL": [40, 30, "end"],
                   "CAM-ENTREE": [0, 30, "middle"], "NVR": [0, 34, "middle"], "PC-SEC": [-40, -62, "start"],
                   "IOT-GW@park": [30, -64, "start"], "PC-SEC@park": [40, 62, "start"], "DOOR-PARKING@park": [0, 40, "middle"] },
      };
      const r = this.svg.getBoundingClientRect();
      // Narrow pane (side by side): the camera replay groups its device statuses in the bottom-left corner.
      if (document.body.dataset.mode === "duo") { const k = this.vb[2] / (r.width || 1600); G.legend = [this.vb[0] + 12 * k, this.vb[1] + this.vb[3] - 40 * k]; }
      this.opLayer.innerHTML = (v.drawWith || window.SMPayment.draw)(v, G, this.vb[2] / (r.width || 1600));
      // labels give way to the callouts (declutter): again only when the callouts themselves change
      const k = [...this.opLayer.querySelectorAll(".oppill")].map((g) => g.textContent).join("|");
      if (k !== this.opKey) { this.opKey = k; this.declutter(); }
    },
    viewForArea(areaId) {
      const map = { admin: "admin", shopA: "nord", closetN: "nord", atriumN: "nord", shopC: "nord", ops: "serveurs", srvroom: "serveurs",
                    iotroom: "parking", promenade: "entree", secpost: "securite", shopB: "sud", closetS: "sud", entrance: "entree",
                    shopD: "sud", food: "restauration", parking: "parking", internet: "internet" };
      return map[areaId] || "all";
    },
    viewForDevice(id) {
      const e = I.get(id);
      if (!e || !e.area) return "all";
      if (["R-EDGE", "DSW-1", "DSW-2"].includes(id)) return "serveurs";
      return this.viewForArea(e.area);
    },
  };
  window.SMMall = M;
})();
