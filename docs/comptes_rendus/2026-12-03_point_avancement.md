# SmartMall Network Digital Twin — Point d'avancement

**Date :** 3 décembre 2026
**Précédent point :** 2 décembre 2026 ([point d'avancement](2026-12-02_point_avancement.md))
**Cadre méthodologique :** [guide de conception v2](annexes/2026-11_guide_conception_graph_ai_digital_twin_v2.pdf), phases P1 à P8
**Rapport technique de référence :** [rapport final d'évaluation P8](../graph_ai/P8_FINAL_REPORT.md)

---

## 1. En une minute

- **Depuis le 2 décembre**, les phases P3 à P8 ont été menées à terme : préparation des données, modèles,
  explications, jumeau numérique, intégration et évaluation finale.
- **Ce que savent faire les modèles :** quand on sait qu'une panne est en cours, ils classent les 78
  équipements et liens du réseau LARGE du plus suspect au moins suspect.
  - Si la panne touche un élément déjà vu en panne pendant l'apprentissage, le bon élément est **classé
    premier dans 85 % des cas** (GCN sur LARGE).
  - Si l'élément n'a **jamais** été vu en panne, ce taux tombe à **43–51 %** selon le modèle.
  - Un modèle appris sur le petit réseau SMALL et appliqué tel quel au grand réseau LARGE trouve le bon
    élément en premier dans **56 %** des cas (meilleur modèle).
- **Jumeau numérique :** un visualiseur rejoue 6 incidents enregistrés sur le plan du réseau. Il affiche
  les mesures, le classement de chaque modèle et, à la demande, la vraie panne. Il s'ouvre directement dans
  un navigateur, sans installation.
- **Chaîne complète vérifiée :** pour un incident (le lien L40), le diagnostic a été recalculé depuis les
  fichiers de mesure bruts jusqu'à l'affichage. Le résultat est identique à celui du banc d'essai.
- **Constat principal :** la méthode marche bien sur des pannes déjà rencontrées, beaucoup moins sur des
  pannes à un endroit nouveau. Certaines pannes, comme un switch de secours sans trafic, sont presque
  invisibles avec les mesures actuelles.

## 2. Où en est le plan (guide P1–P8)

| Phase | Contenu | État au 2 déc. | État au 3 déc. |
|---|---|---|---|
| **P1** Modélisation du réseau | Topologies SMALL, MEDIUM, LARGE | ✅ | ✅ inchangé (MEDIUM non émulée, jugée non nécessaire) |
| **P2** Génération des données | Émulation, pannes, mesures, audit | ✅ | ✅ inchangé |
| **P3** Préparation des données | Mesures retenues, graphes d'entraînement, découpages | 🟡 | ✅ Terminée |
| **P4** Machine learning et GNN | Règles, ML classique, GCN | ⏳ | ✅ Terminée (GraphSAGE non lancé) |
| **P5** IA explicable (XAI) | Pourquoi le modèle désigne tel élément | ⏳ | ✅ 5 cas étudiés en détail |
| **P6** Jumeau numérique | Affichage des incidents, « what-if » | ⏳ | ✅ Version 1 : rejeu de 6 incidents, « what-if » limité à des scénarios préparés |
| **P7** Intégration | Mesure → graphe → diagnostic → affichage | ⏳ | ✅ Version 1 : un incident, un modèle, hors ligne |
| **P8** Évaluation | Comparaison chiffrée, généralisation, limites | ⏳ | ✅ Rapport final rédigé |

## 3. Ce qui a été fait

| Phase | Étape | Résultat |
|---|---|---|
| **P3** | Choix des mesures données aux modèles | Deux familles : **tests de connectivité** (ping entre machines) et **compteurs des ports** (débit, paquets, erreurs). Les informations qui trahiraient directement la panne, comme l'état « lien coupé » ou la configuration de la panne, sont **exclues** |
| **P3** | Référence « avant la panne » | Chaque mesure est comparée aux 3 premières fenêtres de la même expérience, avant la panne. Le modèle voit donc des **changements**, pas des valeurs brutes |
| **P3** | Découpages entraînement / test | Trois manières de tester : sur des **répétitions** (pannes déjà vues), sur des **éléments jamais vus en panne**, et sur des **groupes d'éléments indiscernables** jamais vus |
| **P4** | Méthodes de référence | Règles de connectivité, Random Forest, gradient boosting (B3), tomographie. Elles servent d'étalon |
| **P4** | GNN | GCN (réseau de neurones sur graphe) comparé au même réseau sans graphe (MLP), sur SMALL puis LARGE, 5 tirages aléatoires chacun |
| **P4** | Transfert SMALL → LARGE | Modèles appris sur SMALL, testés sans réentraînement sur les 540 fenêtres de panne de LARGE |
| **P4** | Deux audits | Un pli d'évaluation anormalement mauvais sur SMALL, et le cas L1 / L39 sur LARGE (§5) : causes identifiées, aucun bug trouvé |
| **P5** | Explications | 5 incidents réels. Pour chacun, on modifie une mesure (on la supprime, on la remet à sa valeur normale, on échange deux liens) et on observe comment le classement change. Chaque modification est signalée « réaliste » ou « irréaliste » |
| **P6** | Visualiseur de rejeu | Plan du réseau cliquable, 3 couches séparées (mesures, classements des modèles, vraie panne masquée), tenant sur un seul écran 1280×900, avec un mode plein écran pour vidéoprojecteur |
| **P7** | Chaîne de bout en bout | Pour l'incident L40, recalcul complet depuis les fichiers bruts, sans lire la vraie panne, puis affichage dans le visualiseur comme 6ᵉ cas, étiqueté « Computed from recorded telemetry » |
| **P8** | Évaluation finale | Tableaux de comparaison générés automatiquement à partir des résultats figés, trois exemples commentés, procédures de reproduction, script de démonstration |

## 4. Résultats chiffrés

**Comment lire les chiffres.** Pour chaque fenêtre de 4 s où une panne est en cours, le modèle classe
tous les éléments du réseau.
- **Top-1** est la proportion de fois où la vraie panne est classée **première**.
- Le hasard « éclairé », qui sait seulement s'il faut chercher un lien ou un équipement, donne **0**.

**Top-1, LARGE (78 éléments, 540 fenêtres de panne, 180 expériences) :**

| Situation testée | GCN (graphe) | MLP (sans graphe) | Gradient boosting (B3) |
|---|---|---|---|
| Panne déjà vue (répétition) | **0,85** | 0,67 | 0,75 |
| Élément jamais vu en panne | 0,43 | 0,48 | **0,51** |
| Groupe indiscernable jamais vu | **0,52** | 0,51 | 0,44 |
| Appris sur SMALL, testé sur LARGE | 0,43 | 0,51 | **0,56** |

**À retenir :**

1. **Sur des pannes déjà vues, le graphe aide :** le GCN est nettement en tête sur LARGE (0,85).
2. **Sur des emplacements nouveaux, tout le monde baisse fortement.** Les écarts entre modèles sont alors
   plus petits que la variation d'un découpage à l'autre : aucun modèle n'est clairement meilleur.
3. **Le transfert SMALL → LARGE fonctionne partiellement**, au niveau des « éléments jamais vus ». Le GCN
   est celui qui perd le plus : ce qu'il a appris dépend de la forme du petit réseau.
4. **Selon le type de panne, le meilleur modèle change :**
   - les pannes de **switch** demandent l'information des voisins (graphe ou B3) : le MLP en trouve
     presque aucune en transfert (2,5 %), contre 42–43 % pour le GCN et B3 ;
   - les **pertes de paquets** sur un lien se voient sur ses propres compteurs, et le MLP fait alors
     souvent mieux (81 % en transfert).
5. **Ajouter les compteurs de ports aux pings change beaucoup :** sur SMALL, B3 passe de **0,59 à 0,85** en
   Top-1. Cela confirme le constat du 2 décembre : le ping seul ne suffit pas.
6. **Une méthode qui apprend « par cœur » les éléments échoue sur un emplacement nouveau.** Le Random
   Forest, qui apprend des noms d'éléments, tombe à **0** quand l'élément en panne n'a jamais été vu. Les
   modèles retenus décrivent chaque élément par ses mesures et celles de ses voisins, sans son nom.

Tous les chiffres, y compris SMALL, les moyennes par pli avec leur écart-type et le détail par type de
panne, sont dans le [rapport P8](../graph_ai/P8_FINAL_REPORT.md) avec le fichier source de chacun.

## 5. Trois incidents pour comprendre

Le visualiseur part toujours d'un **incident connu** : on sait qu'une panne est en cours, et la question
est « où ? ». La détection, c'est-à-dire savoir s'il y a une panne, n'est pas évaluée ici.

| Incident | Ce qui s'est passé | Ce que montrent les modèles | Leçon |
|---|---|---|---|
| **L40** : lien de secours coupé | Le lien ne transportait presque rien ; seuls ~6 paquets/s disparaissent | B3 classe L40 **premier**. Recalculé depuis les fichiers bruts, le résultat est identique au banc d'essai, à 0,0000005 près | La chaîne complète, de la mesure à l'affichage, fonctionne et se vérifie |
| **L1 / L39** : deux liens en série | Les deux liens perdent le même flux de 5 Mb/s, les mesures les rendent presque indiscernables | Le GCN désigne **L39** (5 tirages sur 5), le MLP et B3 désignent **L1** (la bonne réponse). Si l'on échange les mesures des deux liens, le MLP et B3 changent d'avis, pas le GCN | Quand les preuves sont ambiguës, les modèles tranchent différemment. Les montrer côte à côte est plus honnête qu'une réponse unique |
| **DSW-3** : switch de secours en panne | Le switch ne transporte aucun flux et aucun ping ne le vise : seuls 7 liens perdent ~2 paquets/s | Les **trois modèles le manquent** sur les 30 fenêtres concernées (classé 44ᵉ, 8ᵉ et 54ᵉ) | Limite des mesures, pas d'un modèle : un élément silencieux est presque invisible |

## 6. Le jumeau numérique (visualiseur)

![Incident L40 calculé depuis la télémétrie, vraie panne révélée](../graph_ai/p7_screens/02_computed_L40_revealed.png)

- **Ouverture :** `viewer/p6_replay/index.html` s'ouvre par un double-clic, sans serveur ni Internet.
- **Couches séparées :**
  - **bleu :** les mesures ;
  - **orange :** les classements des modèles, en scores de modèle et non en probabilités ;
  - **rouge :** la vraie panne, masquée jusqu'au clic sur « Reveal ground truth » et masquée de nouveau à chaque
    changement d'incident.
- **Garantie testée :** révéler la vraie panne ne modifie aucun score.
- **Noms neutres :** tant que la panne n'est pas révélée, les incidents portent des noms qui ne la trahissent
  pas, par exemple « Standby uplink » (« liaison de secours » ; l'interface est en anglais).
- **« What-if » :** pour les 5 incidents de P5, on peut afficher une mesure modifiée, présentée hachurée en
  violet comme hypothétique, avec un avertissement si la modification est physiquement irréaliste.
- **Égalités :** si plusieurs éléments ont le même score, l'égalité est signalée, par exemple « 6 more
  candidates share the score of place 3 » (6 autres candidats ont le même score que la 3ᵉ place).
- **Captures d'écran :** [P6](../graph_ai/p6_screens/) et [P7](../graph_ai/p7_screens/).

## 7. Fiabilité et reproductibilité

- **Résultats figés :** les résultats de chaque phase sont figés, avec leur empreinte numérique (SHA-256).
  Les phases suivantes vérifient ces empreintes avant de s'en servir, et rien n'a été recalculé en douce.
- **Vraie panne lue après le diagnostic :** dans les explications (P5) et la chaîne complète (P7), elle
  n'est lue qu'après le calcul des scores. Un test enregistre les fichiers ouverts pendant le diagnostic et
  vérifie qu'aucun fichier de vérité terrain n'en fait partie.
- **Reproduction vérifiée sur une copie neuve du dépôt :**
  - **Voir les résultats :** le visualiseur s'ouvre directement depuis une copie neuve, sans Python et sans
    données.
  - **Tout recalculer pour L40 :** avec les fichiers bruts de l'incident (archivés hors du dépôt) et
    l'environnement Python figé (`envs/p7-inference.txt`), tous les résultats sont reproduits **à
    l'identique, octet par octet**.
- **Logiciel :** **391 tests automatiques** réussis, contre 237 le 2 décembre.

## 8. Décisions prises depuis le 2 décembre

| Question ouverte le 2 déc. | Décision |
|---|---|
| Le modèle désigne-t-il un équipement, un lien, ou les deux ? | **Les deux** : un seul classement de tous les éléments (78 sur LARGE : 35 équipements et 43 liens) |
| Faut-il une campagne MEDIUM ? | **Non pour l'instant** : SMALL et LARGE ont suffi pour tester la généralisation et le transfert |

**Autres choix :**
- On évalue la **localisation** d'une panne connue, pas sa détection.
- Le modèle mis en avant par défaut dans le visualiseur est **B3**, meilleur en transfert SMALL → LARGE.
- GraphSAGE et des GCN plus profonds **n'ont pas été lancés**. Les résultats montrent que le facteur
  limitant est d'abord ce que l'on mesure (cas DSW-3), pas la taille du modèle.

## 9. Points d'attention

- **Localisation seulement :** les chiffres supposent qu'on sait déjà qu'une panne est en cours. Les fausses
  alertes et le délai de détection ne sont pas encore évalués.
- **Petits effectifs :** chaque type de panne ne compte que 9 à 60 expériences, et les résultats varient
  beaucoup d'un découpage à l'autre (jusqu'à ±0,25). Les détails par type de panne sont des tendances, pas
  des certitudes.
- **Toujours une simulation :** Mininet et Open vSwitch, une seule source de trafic par expérience. Rien ne
  garantit encore le comportement sur un vrai réseau.
- **Éléments silencieux :** un équipement sans trafic et non visé par les pings reste quasiment invisible
  (cas DSW-3).
- **Chaîne complète limitée :** une seule expérience et un seul modèle, hors ligne. Ce n'est pas encore une
  surveillance en temps réel.

## 10. Prochaines étapes possibles

| Priorité | Étape | Pourquoi |
|---|---|---|
| 1 | **Évaluer la détection** (y a-t-il une panne ?) sur les fenêtres saines et rétablies | Compléter le diagnostic : aujourd'hui seule la localisation est mesurée |
| 2 | **Mieux voir les éléments silencieux** : sondes vers les switches, trafic de fond sur les liens de secours | C'est la cause principale des échecs (DSW-3), avant le choix du modèle |
| 3 | **Étendre la chaîne P7** à toutes les expériences et aux trois modèles | Passer d'une démonstration à un outil |
| 4 | **« What-if » libre** dans le jumeau numérique : simuler une panne sur n'importe quel élément | Aujourd'hui limité aux scénarios préparés en P5 |
| 5 | GraphSAGE, MEDIUM, matériel réel | Seulement si les étapes 1 et 2 le justifient |

**Documents de référence :**
- [Rapport final P8](../graph_ai/P8_FINAL_REPORT.md)
- [Script de démonstration](../graph_ai/P8_DEMO_SCRIPT.md)
- [Visualiseur P6](../graph_ai/P6_REPLAY.md)
- [Chaîne complète P7](../graph_ai/P7_INFERENCE.md)
