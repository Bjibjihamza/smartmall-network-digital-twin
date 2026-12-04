// SmartMall Enterprise viewer inventory tests (node --test): the shared inventory matches the design topology
// of docs/enterprise_study/TOPOLOGY_PROPOSAL.md v1 and the counts of TARGET_CATALOG.md.
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const ROOT = path.resolve(__dirname, "..", "..");
const I = require(path.join(ROOT, "viewer", "enterprise", "inventory.js"));
const CATALOG = fs.readFileSync(path.join(ROOT, "docs", "enterprise_study", "TARGET_CATALOG.md"), "utf8");

test("36 wired nodes, 44 links, 16 uplinks, 77 diagnostic candidates", () => {
  const c = I.counts();
  assert.equal(c.nodes, 36);
  assert.equal(c.links, 44);
  assert.equal(c.elements, 80);
  assert.equal(c.uplinks, 16);
  assert.equal(c.candidates, 77);
  const out = [...I.NODES, ...I.LINKS].filter((e) => !e.candidate).map((e) => e.id).sort();
  assert.deepEqual(out, ["EXT", "R-ISP", "SRV-EXTERNAL"]);
});

test("identifiers are unique and every link joins two known elements", () => {
  const ids = [...I.NODES, ...I.LOCALS, ...I.allLinks()].map((e) => e.id);
  assert.equal(new Set(ids).size, ids.length);
  const nodes = new Set([...I.NODES, ...I.LOCALS].map((n) => n.id));
  for (const l of I.allLinks()) {
    assert.ok(nodes.has(l.a), l.id + " " + l.a);
    assert.ok(nodes.has(l.b), l.id + " " + l.b);
  }
});

test("each of the 8 access switches has one uplink to DSW-1 and one to DSW-2", () => {
  assert.equal(I.ACCESS_SWITCHES.length, 8);
  for (const sw of I.ACCESS_SWITCHES) {
    const ups = I.LINKS.filter((l) => l.a === sw && (l.b === "DSW-1" || l.b === "DSW-2"));
    assert.deepEqual(ups.map((l) => [l.b, l.kind]).sort(), [["DSW-1", "uplink"], ["DSW-2", "uplink-backup"]], sw);
  }
});

test("every host has exactly one access cable to an access switch", () => {
  const hosts = I.NODES.filter((n) => !["router", "l3switch", "switch", "cloudsrv"].includes(n.kind));
  assert.equal(hosts.length, 23);
  for (const h of hosts) {
    const ls = I.linksOf(h.id).filter((l) => l.kind !== "local");
    assert.equal(ls.length, 1, h.id);
    assert.equal(ls[0].kind, "access");
    assert.ok(I.ACCESS_SWITCHES.includes(I.other(ls[0], h.id)), h.id);
  }
});

test("parking devices are local to IOT-GW and outside the 80 elements", () => {
  assert.deepEqual(I.LOCALS.map((d) => d.id).sort(),
    ["BADGE-PARKING", "CAPTEUR-PARKING", "DOOR-PARKING", "SIREN-1", "SMOKE-1"]);
  for (const d of I.LOCALS) {
    assert.equal(d.controller, "IOT-GW");
    const ls = I.linksOf(d.id);
    assert.deepEqual(ls.map((l) => l.kind), ["local"], d.id);
  }
  assert.deepEqual(I.linksOf("IOT-GW").filter((l) => l.kind !== "local").map((l) => l.b), ["SW-IOT"]);
});

test("payment and visitor Web are two usages of the same simulated external server", () => {
  assert.deepEqual(I.get("SRV-EXTERNAL").usages, ["PAY", "WEB"]);
  assert.notEqual(I.USAGES.PAY.name, I.USAGES.WEB.name);
});

test("zone element counts equal TARGET_CATALOG.md §2", () => {
  const want = {};
  const names = { "Administration": "ADM", "Galerie nord": "NORD", "Galerie sud": "SUD", "Exploitation": "OPS",
                  "Salle serveurs": "SRV", "Wi-Fi visiteurs": "WIFI", "Sécurité": "SEC", "Bâtiment / IoT": "IOT" };
  for (const line of CATALOG.split("\n")) {
    const cells = line.split("|").map((c) => c.trim());
    if (names[cells[1]] && /^\d+$/.test(cells[cells.length - 2])) want[names[cells[1]]] = Number(cells[cells.length - 2]);
  }
  assert.equal(Object.keys(want).length, 8);
  want.COEUR = 3; want.BORD = 4; want.EXT = 3;        // core, edge and external rows of the same table
  const got = {};
  for (const e of [...I.NODES, ...I.LINKS]) got[e.zone] = (got[e.zone] || 0) + 1;
  assert.deepEqual(got, want);
});

test("guided routes only use existing elements and connected paths", () => {
  assert.deepEqual(I.PARCOURS.map((p) => p.id), ["caisse", "camera", "parking"]);
  for (const p of I.PARCOURS) {
    assert.ok(I.get(p.select), p.select);
    for (const l of p.physical) assert.ok(I.get(l) && I.get(l).type === "link", l);
    for (const f of p.functional) assert.equal(I.pathLinks(f.path).length, f.path.length - 1);
    assert.ok(I.VIEWS.some((v) => v.id === p.view), p.view);
  }
  const caisse = I.PARCOURS[0];
  assert.deepEqual(caisse.physical, ["ACC-POS-A", "UP1-SW-COM-N", "UP2-SW-COM-N"]);
});

test("each route step frames, selects and reveals only elements of its route", () => {
  for (const p of I.PARCOURS) {
    assert.equal(p.steps.length, 4, p.id);
    const shown = new Set();
    p.steps.forEach((s, i) => {
      const where = `${p.id} step ${i + 1}`;
      assert.ok(s.title && s.text, where);
      assert.ok(I.get(s.sel), where + " sel " + s.sel);
      assert.ok(s.focus.includes(s.sel), where + " frames its selection");
      for (const id of s.focus) assert.ok(I.get(id), where + " focus " + id);
      for (const l of s.links) { assert.ok(p.physical.includes(l), where + " link " + l); shown.add(l); }
      for (const f of s.flows) assert.ok(p.functional[f], where + " flow " + f);
      const [x0, y0, x1, y1] = s.view;
      assert.ok(x1 > x0 && y1 > y0, where + " view");
      for (const id of s.focus) {
        const e = I.get(id), [x, y] = e.pos;
        assert.ok(x >= x0 && x <= x1 && y >= y0 && y <= y1, `${where}: ${id} (${x},${y}) outside the framing`);
      }
    });
    assert.deepEqual([...shown].sort(), [...p.physical].sort(), p.id + ": every cable of the route is revealed by a step");
    assert.equal(p.steps[0].links.length, 0, p.id + " starts on the object, without cables");
  }
  // Caisse reveals the access cable, then both uplinks, then the payment path.
  const c = I.PARCOURS[0].steps;
  assert.deepEqual(c.map((s) => s.links.length), [0, 1, 3, 3]);
  assert.deepEqual(c.map((s) => s.flows.length), [0, 0, 0, 1]);
});

test("every device sits inside its architectural area", () => {
  for (const e of [...I.NODES, ...I.LOCALS]) {
    const a = I.AREAS.find((x) => x.id === e.area);
    assert.ok(a, e.id + " area " + e.area);
    const [x0, y0, x1, y1] = a.rect, [x, y] = e.pos;
    assert.ok(x >= x0 && x <= x1 && y >= y0 && y <= y1, `${e.id} (${x},${y}) outside ${a.id}`);
  }
});
