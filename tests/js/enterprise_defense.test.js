// Defense presentation mode: the short "soutenance" script beside the complete tour. The script refers only to real
// features; navigation and addresses work for both decks; no navigation sends an operator action; the defense notes
// never reach the projected screen; the replay fallback is announced as a replay; live statuses only read what
// happened; the pre-flight check never reports an unverified condition as satisfied; leaving restores the interface.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const PR = require("../../viewer/enterprise/presentation.js");
const SCRIPT = require("../../viewer/enterprise/presentation_script.js");
const PF = require("../../viewer/enterprise/preflight.js");
const I = require("../../viewer/enterprise/inventory.js");
const DOCS = require("../../scripts/build_presentation_docs.js");

const SRC = (f) => fs.readFileSync(path.join(__dirname, "../../viewer/enterprise", f), "utf8");
const APP = SRC("app.js"), PRES = SRC("presentation.js"), SCR = SRC("presentation_script.js"), PRESENTER = SRC("presenter.html");
const PREFLIGHT = SRC("preflight.js"), REGIE = SRC("regie.js"), CSS = SRC("style.css"), INDEX = SRC("index.html");
const between = (src, a, b) => src.slice(src.indexOf(a), src.indexOf(b, src.indexOf(a)));
const ENGINE = between(APP, "presentation mode (DT-05.2", "// ---------------------------------------------------------------- actions");
const D = PR.DECKS.soutenance, V = PR.DECKS.visite;
const S = (id) => D.SEQ[D.find(id)];
const main = D.SEQ.filter((s) => D.CHAPTERS[s.ci].id !== "secours");

test("two decks: the defense by default, the complete tour unchanged", () => {
  assert.deepEqual(Object.keys(PR.DECKS).sort(), ["soutenance", "visite"]);
  assert.equal(V.N, 53);
  assert.equal(PR.N, V.N); assert.equal(PR.SEQ, V.SEQ);                     // the former API is the tour's
  assert.equal(PR.deck(undefined), D);                                     // default deck
  assert.match(ENGINE, /function presEnter\(i, deckId\) \{\n    pres\.deck = deckId \|\| "soutenance";/);
  assert.deepEqual(D.CHAPTERS.map((c) => c.id), ["jumeau", "services", "direct", "secours"]);
  assert.deepEqual(D.SEQ.map((s) => s.code), ["D01", "D02", "D03", "D04", "D05", "D06", "D07", "D08", "D09", "D10", "D11", "R1", "R2", "R3"]);
  for (let i = 1; i < D.N; i++) assert.ok(D.SEQ[i].ci >= D.SEQ[i - 1].ci, "chapters are contiguous");
  for (const s of D.SEQ) {
    assert.ok(s.title.length <= 34, `${s.code}: short title`);
    assert.ok(s.say && s.say.length >= 60 && s.say.length <= 420, `${s.code}: oral guidance`);
    assert.ok(s.do, `${s.code}: presenter action`);
    assert.equal(s.note, s.say);
    assert.ok(["3d", "2d", "duo"].includes(s.view), s.code);
  }
});

test("the defense steps refer to real features and show each service's strongest recorded evidence", () => {
  const trials = { park: 5, rec: 4, cam: 5 };
  for (const s of D.SEQ) {
    if (s.sel) assert.ok(I.get(s.sel), `${s.code}: ${s.sel}`);
    if (s.frame && s.frame.zone) assert.ok(I.VIEWS.some((v) => v.id === s.frame.zone), `${s.code}: zone`);
    if (s.frame && s.frame.ids) for (const id of s.frame.ids) assert.ok(I.get(id), `${s.code}: ${id}`);
    if (s.trial) assert.ok(s.trial.step >= 0 && s.trial.step < trials[s.trial.mode], `${s.code}: trial step`);
    assert.ok([s.route, s.trial, s.replay, s.live].filter(Boolean).length <= 1, `${s.code}: one source at most`);
  }
  // payment: the NAT on R-EDGE, then the confirmed payment; parking: local opening with the network cut; video: end to end
  assert.deepEqual(D.SEQ.filter((s) => s.trial).map((s) => [s.code, s.trial.mode, s.trial.step]),
    [["D03", "rec", 2], ["D04", "rec", 3], ["D05", "park", 1], ["D06", "cam", 4]]);
  assert.match(S("d-paiement-nat").say, /10\.20\.31\.10.*198\.51\.100\.2/);
  assert.match(S("d-video").say, /SW-SEC/);
  for (const s of D.SEQ.filter((x) => x.trial)) assert.match(s.say, /^Essai enregistré|enregistré/, s.code);
  // no Wi-Fi service step: the viewer has none to show
  assert.ok(!D.SEQ.some((s) => /wi-?fi/i.test(s.title)));
  // the questions open real sequences of the complete tour
  for (const q of D.QUESTIONS) { assert.ok(q.index >= 0, q.id); assert.equal(V.SEQ[q.index].id, q.id); }
});

test("live steps: SW-SEC framed before the fault; only the two expected actions, only named", () => {
  const live = D.SEQ.filter((s) => s.live);
  assert.deepEqual(live.map((s) => s.code), ["D07", "D08", "D09", "D10", "D11"]);
  for (const s of live) {
    assert.ok(s.frame && s.frame.ids.includes("SW-SEC"), `${s.code}: SW-SEC framed`);
    assert.ok(s.fallback, `${s.code}: fallback instruction`);
  }
  assert.deepEqual(D.SEQ.filter((s) => s.action).map((s) => [s.code, s.action]), [["D08", "panne"], ["D11", "retablir"]]);
  assert.equal(S("d-localisation").unav, true);
  assert.deepEqual(D.SEQ.filter((s) => s.unav).map((s) => s.code), ["D10"]);
  const ul = between(APP, "function presUnavLine", "const presStillInjected");
  assert.match(ul, /Mesures non reçues dans cette fenêtre/);
  assert.match(ul, /une mesure absente ne prouve pas à elle seule l'arrêt d'un service/);
  assert.doesNotMatch(ul.replace(/mesures_indisponibles/g, ""), /indisponible|en panne|hors service/);
  // the framing applies only while the diagnosis marks nothing, and never against the presenter's own zoom
  const fd = between(APP, "function frameDiag", "function renderReplayPanel");
  assert.match(fd, /if \(ids\.length\) \{ NET\.frameIds\(ids/);
  assert.match(fd, /const pf = presLiveFrame\(\);/);
  assert.match(fd, /if \(!\(auto && NET\.manual\)\)/);
  assert.match(ENGINE, /return S && S\.live && S\.frame \? S\.frame : null;/);
});

test("addresses and keys for both decks", () => {
  assert.deepEqual(PR.parseHash("D04"), { deck: "soutenance", i: 3 });
  assert.deepEqual(PR.parseHash("r2"), { deck: "soutenance", i: D.find("r-panne") });
  assert.deepEqual(PR.parseHash("soutenance"), { deck: "soutenance", i: 0 });
  assert.deepEqual(PR.parseHash(""), { deck: "soutenance", i: 0 });
  assert.deepEqual(PR.parseHash("visite"), { deck: "visite", i: 0 });
  assert.deepEqual(PR.parseHash("3.4"), { deck: "visite", i: V.fromHash("3.4") });
  assert.deepEqual(PR.parseHash("5"), { deck: "visite", i: V.firstOf(4) });
  for (const dk of [D, V]) for (let i = 0; i < dk.N; i++) {
    const p = PR.parseHash(PR.deckHash(dk.id, i));
    assert.deepEqual(p, { deck: dk.id, i });
  }
  assert.match(APP, /q\.set\("presentation", PR\.deckHash\(pres\.deck, pres\.i\)\)/);
  assert.match(APP, /st\.presReq = q\.has\("presentation"\) \? PR\.parseHash\(q\.get\("presentation"\)\) : null;/);
  assert.match(APP, /presEnter\(st\.presReq\.i, st\.presReq\.deck\)/);
  const k = (key, deck, extra) => PR.key(Object.assign({ key, code: "", targetTag: "BODY" }, extra || {}), true, deck);
  assert.deepEqual(k("n", "soutenance"), { type: "presenter" });          // never the notes panel on the projected screen
  assert.deepEqual(k("n", "visite"), { type: "notes" });
  assert.deepEqual(k("x", "soutenance", { altKey: true, code: "Digit4" }), { type: "chapter", chapter: 3 });
  assert.equal(k("x", "soutenance", { altKey: true, code: "Digit5" }), null);
  assert.deepEqual(k("x", "visite", { altKey: true, code: "Digit5" }), { type: "chapter", chapter: 4 });
  assert.deepEqual(k("p", "soutenance"), { type: "toggle" });
  // entering: the defense starts at its first step, or where it was left
  assert.equal(D.entryIndex({}), 0);
  assert.equal(D.entryIndex({ last: 8, live: true }), 8);
  assert.equal(D.liveIndex(), D.find("d-direct"));
  assert.equal(D.replayIndex(), D.find("r-avant"));
});

test("no navigation sends an operator action; the pre-flight check only reads", () => {
  for (const src of [PRES, SCR, ENGINE]) {
    assert.doesNotMatch(src, /RG\.send|regie\/action|data-regie=|\.click\(|fetch\(/);
    assert.doesNotMatch(src, /DG\.marks|\.diagnose\(|dg\.out\s*=|dg\.truth\s*=/);
  }
  // preflight.js: GET only, three read routes, nothing else
  assert.doesNotMatch(PREFLIGHT, /method\s*:|POST|regie\/action|\/api\/regie|jeton/);
  const routes = [...PREFLIGHT.matchAll(/fetch\("([^"]+)"/g)].map((m) => m[1]).sort();
  assert.deepEqual(routes, ["/api/direct/etat", "/api/rejeux"]);
  // the presenter window posts presentation commands only
  assert.doesNotMatch(PRESENTER, /fetch\(|\/api\//);
  const cmds = [...PRESENTER.matchAll(/cmd: "(\w+)"/g)].map((m) => m[1]);
  assert.deepEqual([...new Set(cmds)].sort(), ["hello", "move", "resume", "secours"]);
  assert.match(ENGINE, /else if \(pres\.on && c === "secours" && pres\.deck === "soutenance"\) presGo\(DK\(\)\.replayIndex\(\)\);/);
  // the compact control room keeps the explicit click and the confirmations of the full card
  assert.match(REGIE, /if \(o && o\.strip && !R\.full && !R\.ask\)/);
  assert.match(REGIE, /\$\{btn\("panne", "danger", "pulse"\)\}\$\{btn\("retablir", "", "redo"\)\}/);
  assert.match(INDEX, /<script src="preflight\.js"><\/script>/);
});

test("defense notes stay off the projected screen and free of development references", () => {
  assert.match(ENGINE, /box\.hidden = !\(pres\.on && pres\.notes && pres\.deck === "visite"\);/);
  const bar = between(APP, "function renderPres()", "function renderPresMap");
  const map = between(APP, "function renderPresMap", "function renderPresNotes");
  for (const src of [bar, map]) assert.doesNotMatch(src, /\.say\b|\.note\b|\.do\b|\.fallback\b/);
  assert.match(PRESENTER, /S\.say/);
  for (const s of D.SEQ) {
    const t = [s.title, s.say, s.do, s.fallback || ""].join(" ");
    assert.doesNotMatch(t, /DT-0|\bphase\b|commit|\b[4-7]\.[0-9]\b|manifeste|F-OFF|F-CUT/i, s.code);
  }
  // the defense wording never assumes the outcome of a live window
  assert.match(S("d-detection").say, /explication possible, non démontrée/);
  assert.match(S("d-localisation").say, /ne prouve pas à elle seule/);
  assert.match(S("d-localisation").fallback, /SW-SEC pas au rang 1/);
  assert.doesNotMatch(D.SEQ.map((s) => s.say).join(" "), /fenêtre saine|toujours|garanti\b/i);
});

test("the replay fallback is entered on purpose and announced as a replay", () => {
  const spare = D.inChapter(D.CHAPTERS.length - 1);
  assert.deepEqual(spare.map((s) => [s.replay.sc, s.replay.fen]), [["parcours", 1], ["parcours", 2], ["parcours", 3]]);
  for (const s of spare) {
    assert.deepEqual(PR.contentKind(s), { id: "rejeu", text: "Rejeu enregistré" });
    assert.match(s.say + s.do, /rejeu|enregistrée?/i);
  }
  assert.match(spare[0].say, /pas disponible.*même scénario enregistré/);
  // next/previous never cross between the demonstration and the fallback; Alt+4 and the presenter window enter it
  assert.match(ENGINE, /if \(i === pres\.i \|\| \(D\.id === "soutenance" && spare\(i\) !== spare\(pres\.i\)\)\) return;/);
  // projected screen: the bar says "pas le direct"; presenter window: "REJEU"
  assert.match(ENGINE, /kind\.id === "rejeu" \? " · pas le direct" : ""/);
  assert.match(PRESENTER, /REJEU : annoncer que ce n'est pas le direct/);
  // a fault still injected on the VM while the replay is shown is said, and the control room stays at hand
  assert.match(ENGINE, /SW-SEC encore injectée : Rétablir dans la régie/);
  assert.match(ENGINE, /if \(pres\.on && pres\.vm && pres\.vm\.injecte && RG\.R\.on && !\(dg\.on && dg\.live\)\) RG\.R\.open = true;/);
  assert.match(PRESENTER, /La panne SW-SEC est encore injectée sur la VM/);
});

test("live statuses read what happened, including refused or unconfirmed actions", () => {
  const hms = (t) => `t${t}`, run = (events, delays) => ({ events, delays: delays || [] });
  const inj = S("d-injection"), ret = S("d-retablissement"), loc = S("d-localisation");
  let r = run([{ type: "debut", t: 1 }]);
  assert.deepEqual(PR.liveStatus(inj, r, null, { injecte: false, action: { action: "panne", etat: "en_cours" } }, hms), { done: false, text: "Injecter SW-SEC : en cours…" });
  assert.deepEqual(PR.liveStatus(inj, r, null, { injecte: false, action: { action: "panne", etat: "non_confirmee" } }, hms), { done: false, warn: true, text: "Injecter SW-SEC : non confirmé par la VM" });
  assert.deepEqual(PR.liveStatus(inj, r, null, { injecte: false, action: { action: "panne", etat: "echec" } }, hms), { done: false, warn: true, text: "Injecter SW-SEC : échec" });
  assert.equal(PR.liveStatus(inj, r, null, { injecte: false, action: { action: "retablir", etat: "echec" } }, hms).text, "Dans la régie : Injecter SW-SEC");
  r = run([{ type: "debut", t: 1 }, { type: "panne", t: 10 }, { type: "retablir", t: 40 }]);
  assert.equal(PR.liveStatus(ret, r, null, { injecte: true, action: { action: "retablir", etat: "non_confirmee" } }, hms).text, "Rétablir : non confirmé par la VM");
  assert.deepEqual(PR.liveStatus(ret, r, null, { injecte: false }, hms), { done: true, text: "Fait à t40 · pas encore de fenêtre sans alerte" });
  r.events.push({ type: "sain", t: 70, n: 14 });
  assert.deepEqual(PR.liveStatus(ret, r, null, { injecte: false }, hms), { done: true, text: "Fait à t40 · fenêtre sans alerte n° 14" });
  // localisation: not ranked first yet, with the latest window; never claimed before the measure says so
  const cyc = { delays: [{ mesure: "localisation", disponible: false }] };
  assert.deepEqual(PR.liveStatus(loc, r, cyc, {}, hms, { n: 12, type: "alerte" }), { done: false, text: "Panne injectée pas encore classée 1re · fenêtre n° 12 en alerte" });
  // the summary is complete only on a window without alert
  // D11 also carries the cycle summary: the three measured delays, and an alert that came back is said
  const delays = { delays: [{ disponible: true }, { disponible: true }, { disponible: true }] };
  assert.deepEqual(PR.liveStatus(ret, r, delays, { injecte: false }, hms, { n: 14, type: "sain" }), { done: true, text: "Fait à t40 · fenêtre sans alerte n° 14 · 3 délais mesurés sur ce cycle" });
  const back = PR.liveStatus(ret, r, delays, { injecte: false }, hms, { n: 15, type: "alerte" });
  assert.deepEqual(back, { done: true, text: "Fait à t40 · fenêtre sans alerte n° 14 · fenêtre n° 15 en alerte · 3 délais mesurés sur ce cycle" });
  assert.equal(PR.waiting(ret, back), true);                                            // still followed while the alert persists
  // freshness: a stale or interrupted stream is a warning, never a result
  assert.equal(PR.freshness("a_jour"), null);
  assert.match(PR.freshness("perime"), /périmées/);
  assert.match(PR.freshness("interrompu"), /ne rien conclure/);
  assert.match(PR.freshness("demarrage"), /pas encore prêt/);
  assert.match(ENGINE, /const warn = PR\.freshness\(livePhase\(\)\);/);
  // no "fenêtre saine" anywhere the live part speaks
  assert.doesNotMatch(PRES, /[Ff]enêtre saine/);
  assert.doesNotMatch(fs.readFileSync(path.join(__dirname, "../../scripts/smartmall_server.py"), "utf8"), /"Fenêtre saine"/);
});

test("delayed detection, verdict at the summary and oral guidance follow the observations", () => {
  const hms = (t) => `t${t}`, r = { events: [{ type: "debut", t: 1 }, { type: "panne", t: 10 }], delays: [] }, det = S("d-detection");
  assert.deepEqual(PR.liveStatus(det, r, null, {}, hms, null, null), { done: false, text: "Pas encore d'alerte depuis l'injection" });
  assert.deepEqual(PR.liveStatus(det, r, null, {}, hms, null, 1), { done: false, text: "Pas encore d'alerte depuis l'injection · 1 fenêtre reçue" });
  assert.deepEqual(PR.liveStatus(det, r, null, {}, hms, null, 2), { done: false, warn: true, text: "Pas d'alerte après 2 fenêtres reçues depuis l'injection" });
  // the same rule in the script, the guide and the application
  assert.match(det.fallback, /Pas d'alerte après 2 fenêtres reçues depuis l'injection/);
  const guide = fs.readFileSync(path.join(__dirname, "../../docs/presentation/GUIDE_SOUTENANCE.md"), "utf8");
  assert.match(guide, /Pas d'alerte après 2 fenêtres reçues depuis l'injection/);
  assert.doesNotMatch(guide + det.fallback, /attendre une fenêtre de plus|deux fenêtres à jour/);
  assert.match(ENGINE, /PR\.windowsAfterInjection\(run, dg\.hist\)/);
  const hist = [{ n: 1, type: "sain", t_fin: 5 }, { n: 2, type: "manquante" }, { n: 3, type: "sain", t_fin: 21 }, { n: 4, type: "sain", t_fin: 37 }];
  assert.equal(PR.windowsAfterInjection(r, hist), 2);
  assert.equal(PR.windowsAfterInjection({ events: [] }, hist), null);
  assert.equal(PR.windowsAfterInjection(r, [{ n: 1, type: "sain" }]), null);           // window end unknown: not counted
  // summary: an alert that persists is reported, never ticked
  const bil = S("d-retablissement");
  assert.equal(bil.title, "Rétablissement et bilan du cycle");
  assert.equal(S("d-bilan"), undefined);
  assert.match(bil.say, /encore en alerte, le dire/);
  assert.match(bil.say, /trois délais mesurés de ce cycle/);
  assert.match(bil.do, /revenir au diaporama/);
  assert.match(guide, /Alerte persistante au bilan/);
  // no oral line takes SW-SEC's rank, its presence in the Top-3 or the restoration for granted
  const oral = D.SEQ.filter((s) => s.live).map((s) => [s.say, s.do, s.fallback].join(" ")).join("\n");
  assert.doesNotMatch(oral, /Lire le rang de SW-SEC|montrer où il est classé|rang de SW-SEC dans le Top-3|^Aucune panne détectée à nouveau/m);
  assert.match(S("d-localisation").fallback, /ou qu'il n'y figure pas/);
  assert.match(S("d-retablissement").say, /la régie dit quand la VM l'a appliqué/);
  assert.doesNotMatch(guide, /montrer le rang de SW-SEC dans le Top-3/);
});

test("narrow network half: the first-ranked cause is framed, at a readable scale", () => {
  const fd = between(APP, "function frameDiag", "function renderReplayPanel");
  assert.match(fd, /ids2d = presNarrowIds\(ids\)/);
  assert.match(fd, /NET\.frameIds\(ids2d, st\.mode === "duo", 30\)/);
  const nf = between(APP, "function presNarrowIds", "const presStillInjected");
  assert.match(nf, /if \(!pres\.on \|\| st\.mode !== "duo"/);
  assert.match(nf, /getBoundingClientRect\(\)\.width >= 700\) return ids;/);
  assert.match(nf, /causes: dg\.out\.causes\.slice\(0, 1\)/);
  assert.doesNotMatch(nf, /kmin|0\.[0-5]\d*\)/);                              // the readable minimum scale is kept
});

test("the next-window deadline is an estimate from the server's own figure", () => {
  const e = { etat: "a_jour", attendue_avant: 1000 };
  assert.deepEqual(PR.deadline(e, 991.4), { late: false, s: 9, text: "Prochaine fenêtre attendue d'ici 9 s (estimation)" });
  assert.deepEqual(PR.deadline(e, 1003), { late: true, s: -3, text: "Échéance estimée dépassée de 3 s" });
  assert.equal(PR.deadline({ etat: "perime", attendue_avant: 1000 }, 990).late, true);
  assert.deepEqual(PR.deadline({ etat: "interrompu", attendue_avant: null }, 990), { late: true, s: null, text: "Flux interrompu : pas d'échéance" });
  assert.equal(PR.deadline({ etat: "attente", attendue_avant: null }, 990), null);
  assert.equal(PR.deadline(null, 990), null);
  // computed from the server clock of the last freshness message, shown only while a live step waits
  assert.match(ENGINE, /PR\.deadline\(dg\.etat, dg\.etat\.maintenant \+ \(Date\.now\(\) - dg\.etatAt\) \/ 1000\)/);
  assert.match(ENGINE, /if \(!S\.live \|\| !PR\.waiting\(S, live\) \|\| !dg\.etat \|\| !dg\.etatAt\) return null;/);
  const ret = S("d-retablissement"), det = S("d-detection");
  assert.equal(PR.waiting(det, { done: false, text: "Pas encore d'alerte depuis l'injection" }), true);
  assert.equal(PR.waiting(det, { done: true, text: "Première alerte à t · n° 3" }), false);
  assert.equal(PR.waiting(ret, { done: true, text: "Fait à t · pas encore de fenêtre sans alerte" }), true);
  assert.equal(PR.waiting(ret, { done: true, text: "Fait à t · fenêtre sans alerte n° 9" }), false);
  assert.equal(PR.waiting(det, null), false);
});

test("pre-flight: verified, failed or not verified, never assumed", () => {
  const now = 100000;
  const snap = (over) => Object.assign({ etat: { etat: "a_jour", connecte: true, derniere_fenetre: 12 },
    session: { vm: true, regie: true, injecte: false, possibles: { panne: true } },
    historique: [{ n: 9, type: "sain" }, { n: 10, type: "sain" }, { n: 11, type: "sain" }, { n: 12, type: "sain" }] }, over || {});
  const st = (r) => Object.fromEntries(r.items.map((x) => [x.id, x.state]));
  // nothing observed: nothing is satisfied
  let r = PF.evaluate({ reachable: true, snap: null, seen: [], regieOn: false, replayOk: null, now });
  assert.ok(Object.values(st(r)).every((x) => x !== "ok")); assert.equal(r.ready, false);
  // a full, healthy observation
  r = PF.evaluate({ reachable: true, snap: snap(), seen: [{ n: 11, at: now - 15000 }, { n: 12, at: now - 2000 }], regieOn: true, replayOk: true, now });
  assert.deepEqual(st(r), { connexion: "ok", fraicheur: "ok", avance: "ok", panne: "ok", verdicts: "ok", regie: "ok", rejeu: "ok" });
  assert.equal(r.ready, true);
  // one window seen: advancing not verified yet
  r = PF.evaluate({ reachable: true, snap: snap(), seen: [{ n: 12, at: now - 2000 }], regieOn: true, replayOk: true, now });
  assert.equal(st(r).avance, "unknown");
  // the same window for 40 s: failed
  r = PF.evaluate({ reachable: true, snap: snap(), seen: [{ n: 12, at: now - 45000 }, { n: 12, at: now - 1000 }], regieOn: true, replayOk: true, now });
  assert.equal(st(r).avance, "ko");
  // injected, stale, alerts, no control room, replay down
  r = PF.evaluate({ reachable: true, snap: snap({ etat: { etat: "perime", connecte: true, derniere_fenetre: 12 }, session: { vm: true, regie: true, injecte: true, possibles: { retablir: true } },
    historique: [{ n: 11, type: "sain" }, { n: 12, type: "alerte" }] }), seen: [], regieOn: true, replayOk: false, now });
  assert.equal(st(r).panne, "ko"); assert.equal(st(r).fraicheur, "ko"); assert.equal(st(r).verdicts, "warn"); assert.equal(st(r).rejeu, "ko");
  r = PF.evaluate({ reachable: true, snap: snap({ session: { vm: true, regie: false } }), seen: [], regieOn: false, replayOk: true, now });
  assert.equal(st(r).panne, "unknown"); assert.equal(st(r).regie, "ko");
  r = PF.evaluate({ reachable: false, snap: null, seen: [], regieOn: false, replayOk: false, now });
  assert.equal(st(r).connexion, "ko");
  r = PF.evaluate({ reachable: true, snap: snap({ session: { vm: false } }), seen: [], regieOn: false, replayOk: true, now });
  assert.equal(st(r).connexion, "ko");
});

test("presentation layout: one bar, no dock, no second navigation, compact control room; leaving restores it all", () => {
  assert.match(CSS, /body\.present \.dock \{ display: none; \}/);
  assert.match(CSS, /body\.present \.viewctl \.tools \{ display: none; \}/);
  assert.match(CSS, /body\.present #ctx \.steps, body\.present #ctx \.navrow, body\.present #ctx \.pace, body\.present #ctx \.svcswitch/);
  assert.match(CSS, /\.regiecard\.strip\[hidden\] \{ display: none; \}/);
  assert.match(APP, /box\.classList\.toggle\("strip", strip && !RG\.R\.full && !RG\.R\.ask\);/);
  const exit = between(APP, "function presExit", "function presToggle");
  assert.match(exit, /document\.body\.classList\.remove\("present"\); delete document\.body\.dataset\.deck;/);
  assert.match(exit, /M\.inset\.b = BASE_INSET; NET\.inset\.b = NET_BASE_INSET;/);
  assert.match(exit, /RG\.R\.full = false;/);
  assert.match(exit, /PF\.stop\(\)/);
  assert.doesNotMatch(exit, /leaveDiag|stopLive|closeDiag|stopPayment|openDiag|openLive/);   // what runs keeps running
});

test("the defense script document is generated and up to date", () => {
  const cur = fs.readFileSync(path.join(__dirname, "../../docs/presentation/SOUTENANCE_SCRIPT.md"), "utf8").replace(/\r\n/g, "\n");
  assert.equal(cur, DOCS["SOUTENANCE_SCRIPT.md"]);
  for (const s of D.SEQ) assert.ok(cur.includes(s.say), s.code);
  assert.equal(main.length, 11);
});
