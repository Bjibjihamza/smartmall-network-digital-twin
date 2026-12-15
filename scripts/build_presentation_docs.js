#!/usr/bin/env node
/* Builds docs/presentation/PRESENTATION_MAP.md and PRESENTATION_SCRIPT.md (complete tour) and SOUTENANCE_SCRIPT.md
 * (defense) from viewer/enterprise/presentation_script.js, so that the documents never drift from what the viewer
 * plays. --check: exit 1 when a document is out of date.
 */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const ROOT = path.join(__dirname, "..");
const PR = require(path.join(ROOT, "viewer/enterprise/presentation.js"));
const I = require(path.join(ROOT, "viewer/enterprise/inventory.js"));
const OUT = path.join(ROOT, "docs", "presentation");

const TRIAL = { park: "Parking", rec: "Paiement", cam: "Vidéosurveillance" };
const SC = { parcours: "Parcours complet", paire: "Paire indiscernable", cible_reservee: "Cible jamais vue (test B)", insuffisante: "Entrée insuffisante" };
const OBS = { a_jour: "données à jour", alerte: "première alerte après l'injection", hypothese: "changement d'hypothèse principale",
              localisation: "cause injectée au rang 1", sain: "fenêtre sans alerte après le rétablissement", delais: "délais du cycle",
              bilan: "délais du cycle et dernière fenêtre" };
const ACT = { panne: "Injecter SW-SEC", retablir: "Rétablir", arreter: "Arrêter" };
const VIEW = { "3d": "3D", "2d": "2D", duo: "combinée" };

function what(s) {
  const out = [];
  if (s.route) {
    const r = I.PARCOURS.find((x) => x.id === s.route.id);
    out.push(`trajet prévu « ${r.name} », étape ${s.route.step + 1} : ${r.steps[s.route.step].title}`);
  }
  if (s.trial) out.push(`essai enregistré ${TRIAL[s.trial.mode]}, étape ${s.trial.step + 1}`);
  if (s.replay) out.push(`rejeu ${s.replay.blind ? "à l'aveugle" : `« ${SC[s.replay.sc]} »`}, fenêtre ${s.replay.fen}` +
    (s.replay.tech === "verite" ? ", vérité terrain révélée" : s.replay.tech === "modele" ? ", onglet Modèle" : ""));
  if (s.live) out.push("direct");
  if (s.frame && s.frame.zone) out.push(`cadrage ${s.frame.zone === "all" ? "vue générale" : I.VIEWS.find((v) => v.id === s.frame.zone).name}`);
  if (s.frame && s.frame.ids && s.frame.ids.length) out.push(`2D cadrée sur ${s.frame.ids.join(", ")}`);
  if (s.sel) out.push(`fiche ${s.sel}`);
  if (s.panel) out.push(`panneau ${s.panel === "infra" ? "Infrastructure" : "Services"}`);
  if (s.cables) out.push("toutes les connexions");
  if (s.legend) out.push("légende");
  return out.join(" · ");
}

function map() {
  let md = `# SmartMall — carte de la présentation\n\nGénéré depuis \`viewer/enterprise/presentation_script.js\` par \`node scripts/build_presentation_docs.js\`. ` +
    `${PR.CHAPTERS.length} chapitres, ${PR.N} séquences. Adresse d'une séquence : \`#presentation=<chapitre>.<séquence>\`.\n\n` +
    `Une séquence marquée **régie** attend un clic du présentateur dans la régie ; la présentation ne l'envoie jamais. ` +
    `Une séquence marquée **observé** affiche ce qui s'est réellement passé dans la session en cours, sans le provoquer.\n`;
  PR.CHAPTERS.forEach((c, ci) => {
    md += `\n## ${ci + 1}. ${c.name}\n\n| N° | Séquence | Vue | Ce qui est montré | Régie / observé |\n|---|---|---|---|---|\n`;
    for (const s of PR.inChapter(ci)) {
      const extra = s.action ? `**régie** : ${ACT[s.action]}` : s.observe ? `observé : ${OBS[s.observe]}` : "";
      md += `| ${PR.hashOf(s.index)} | ${s.title} | ${VIEW[s.view] || ""} | ${what(s)} | ${extra} |\n`;
    }
  });
  return md;
}

function script() {
  let md = `# SmartMall — script oral de la démonstration\n\nGénéré depuis les notes de \`viewer/enterprise/presentation_script.js\` ` +
    `(les mêmes que le panneau Notes, touche N, et la fenêtre présentateur). Chaque note dit ce qui peut être dit pendant la séquence ; ` +
    `les chiffres sont ceux des phases du projet (6.3 pour les tests figés, DT-04 pour le direct).\n`;
  PR.CHAPTERS.forEach((c, ci) => {
    md += `\n## ${ci + 1}. ${c.name}\n`;
    for (const s of PR.inChapter(ci)) {
      md += `\n**${PR.hashOf(s.index)} · ${s.title}**${s.action ? ` · *régie : ${ACT[s.action]}*` : ""}\n\n${s.note}\n`;
    }
  });
  return md;
}

function defense() {
  const D = PR.DECKS.soutenance;
  let md = `# SmartMall — script de la démonstration de soutenance\n\nGénéré depuis \`viewer/enterprise/presentation_script.js\` ` +
    `par \`node scripts/build_presentation_docs.js\`. Touche P : soutenance ; adresse d'une étape : \`#presentation=<code>\` ` +
    `(par exemple \`#presentation=D07\`). Les textes « À dire » sont ceux de la fenêtre présentateur ; ils ne s'affichent jamais ` +
    `sur l'écran projeté.\n\n| Code | Étape | Contenu | Vue | Régie / observé |\n|---|---|---|---|---|\n`;
  for (const s of D.SEQ) {
    const extra = s.action ? `**régie** : ${ACT[s.action]}` : s.observe ? `observé : ${OBS[s.observe]}` : "";
    md += `| ${s.code} | ${s.title} | ${PR.contentKind(s).id === "jumeau" ? "jumeau numérique · " : ""}${what(s)} | ${VIEW[s.view] || ""} | ${extra} |\n`;
  }
  D.CHAPTERS.forEach((c, ci) => {
    md += `\n## ${ci + 1}. ${c.name}\n`;
    for (const s of D.inChapter(ci)) {
      md += `\n**${s.code} · ${s.title}**${s.action ? ` · *régie : ${ACT[s.action]}*` : ""}\n\n- À dire : ${s.say}\n- À faire : ${s.do}\n` +
        (s.fallback ? `- Si besoin : ${s.fallback}\n` : "");
    }
  });
  md += `\n## Pour les questions\n\nDepuis la carte (touche M), ces séquences de la visite complète :\n\n` +
    D.QUESTIONS.map((q) => `- ${q.label} (\`#presentation=${PR.hashOf(q.index)}\`)`).join("\n") + "\n";
  return md;
}

const docs = { "PRESENTATION_MAP.md": map(), "PRESENTATION_SCRIPT.md": script(), "SOUTENANCE_SCRIPT.md": defense() };
if (require.main === module) {
  const check = process.argv.includes("--check");
  let stale = 0;
  for (const [f, text] of Object.entries(docs)) {
    const p = path.join(OUT, f);
    const cur = fs.existsSync(p) ? fs.readFileSync(p, "utf8").replace(/\r\n/g, "\n") : null;
    if (check) { if (cur !== text) { console.log(`${f} : périmé`); stale++; } else console.log(`${f} : à jour`); }
    else { fs.writeFileSync(p, text); console.log(`${f} : écrit`); }
  }
  process.exit(stale ? 1 : 0);
}
module.exports = docs;
