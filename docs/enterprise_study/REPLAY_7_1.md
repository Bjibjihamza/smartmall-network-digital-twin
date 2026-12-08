# Phase 7.1 : le diagnostic dans le visualiseur Enterprise, en rejeu

Partie de `3f47d36`. Le modèle, son seuil (0,001641) et ses 14 paires indiscernables sont ceux du gel `8fa3958`, inchangés.

Le visualiseur Enterprise ([`viewer/enterprise/`](../../viewer/enterprise/)) affiche maintenant un diagnostic. Il rejoue
une à une des fenêtres du collecteur enregistrées pendant les essais. Un processus Python charge `Diagnostician()` une
seule fois, puis diagnostique chaque fenêtre que la page lui envoie. Les deux vues, bâtiment 3D et réseau 2D, surlignent
les mêmes hypothèses. La vérité terrain s'affiche dans un encadré à part. Elle n'entre jamais dans l'inférence et ne
pilote pas le surlignage.

## Lancer la démo

```powershell
python scripts/replay_server_7_1.py
```

Puis ouvrir <http://127.0.0.1:8767/#diag=parcours>, ou ouvrir le visualiseur et cliquer « Diagnostic · rejeu »
(touche `D`).

| Action | Souris | Clavier |
|---|---|---|
| Ouvrir ou fermer le rejeu | « Diagnostic · rejeu » | `D` ; `Échap` pour fermer |
| Fenêtre suivante ou précédente | « Suivante ▶ », « ◀ Précédente », pastilles 1-2-3 | `→`, `←` |
| Changer de scénario | boutons 1 à 4 du panneau | |
| Afficher la vérité terrain | « Afficher la vérité terrain » | `V` |
| Changer de vue | Bâtiment 3D, Réseau 2D, Côte à côte | `1`, `2`, `3` |

**État dans l'adresse.** L'URL garde la vue, le scénario, la fenêtre et l'encadré de vérité, par exemple
`#vue=duo&diag=paire&fen=2&verite=1`. Une étape de la démo peut donc être rouverte à l'identique.

**Sans serveur.** Si le visualiseur est ouvert sans le serveur (fichier local ou `http.server`), le panneau le dit et
donne la commande à lancer. Le reste du visualiseur fonctionne comme avant.

## Ce que fait le serveur

[`scripts/replay_server_7_1.py`](../../scripts/replay_server_7_1.py) est un seul processus Python. Il n'écoute que sur
`127.0.0.1`.

| Route | Contenu |
|---|---|
| `GET /` | le visualiseur (`viewer/enterprise/`) |
| `GET /api/etat` | mode « rejeu », version du modèle, commit du gel, seuil, nombre de paires, temps de chargement, temps d'inférence déjà mesurés |
| `GET /api/rejeux` | les scénarios : pour chaque étape, seulement l'entrée du contrat (`fenetre`, `duree_s`, `disponible`, `mesures`) ; et la table interface → équipement de la topologie |
| `GET /api/verite` | la vérité terrain des mêmes étapes, lue dans son fichier à chaque appel de cette route, et seulement là |
| `POST /api/diagnostic` | corps : une fenêtre du contrat ; réponse : `{"diagnostic": <smartmall-diagnostic/1>, "inference_ms": …}` |

`Diagnostician()` est construit une fois, au démarrage, puis protégé par un verrou : une inférence à la fois.

**Séparation de la vérité terrain.**
- Le corps posté est passé tel quel à `Diagnostician.diagnose()`. Celle-ci refuse les champs de vérité, statut
  `entree_invalide`.
- La page n'envoie que l'entrée de l'étape. Elle ne lit la vérité qu'à l'ouverture de son encadré, et ne l'utilise que
  pour cet affichage.
- Le surlignage vient de `SMDiagnostic.marks(diagnostic)`, dont le seul argument est la sortie du modèle.

## Scénarios rejouables

Les fenêtres viennent des tests A et B du dataset 5.2, jamais de la partie d'entraînement.
[`scripts/build_replay_7_1.py`](../../scripts/build_replay_7_1.py) les extrait dans
[`data/replay/enterprise_7_1/`](../../data/replay/enterprise_7_1/), en deux fichiers séparés :
- `rejeux.json` : les entrées seules ;
- `verite.json` : la vérité terrain.

| N° | Scénario | Essai (test) | Fenêtres | Ce que rend le modèle |
|---|---|---|---|---|
| 1 | Parcours complet en trois fenêtres | `F-OFF-SW-SEC#5` (A) | sain → panne → rétabli | pas d'alerte ; alerte, en tête « Switch SW-SEC éteint » (0,9966) ; pas d'alerte |
| 2 | Panne avec paire indiscernable | `F-CUT-ACC-POS-A#5` (A) | sain → panne → rétabli | pas d'alerte ; alerte, paire acceptée « Caisse POS-A éteinte ou câble ACC-POS-A coupé » (0,9853 et 0,9847) ; pas d'alerte |
| 3 | Entrée insuffisante | fenêtre de panne du n° 1, **modifiée** | 1 | statut `entree_insuffisante`, aucun diagnostic, rien n'est surligné |
| 4 | Cible jamais vue à l'entraînement | `F-SVC-SRV-APP-Web#2` (B) | 1 (panne) | alerte ; en tête l'ACL « personnel, intranet » de DSW-1, la vraie cause (service Web de SRV-APP) en 2ᵉ |

**Scénario 3.** C'est la seule entrée qui n'est pas une fenêtre telle qu'enregistrée. La source `CNT-IF` y est déclarée
indisponible, et ses 42 compteurs sont mis à `null`. Le panneau et la bannière l'indiquent (« modifiée pour la démo »).
C'est un cas que le modèle n'a jamais vu : aucune des 1 566 fenêtres du dataset n'est insuffisante.

**Scénario 4.** Il montre honnêtement une erreur connue de la 6.3. Sur 4 des 6 essais B de ce service, la forêt place
l'ACL en tête. Avec la vérité affichée, l'écran montre que le surlignage suit le modèle et non la vérité.

```powershell
python scripts/build_replay_7_1.py --check
```

## Ce que montre l'écran

- **Rejeu signalé :** une bannière au-dessus des vues annonce « REJEU · fenêtre enregistrée du collecteur 2 / 3 · pas
  le réseau en direct ». Le panneau rappelle aussi « Mode rejeu : … pas le réseau en direct ».
- **Détecteur :** « Pas d'alerte » en vert, ou « Alerte : panne détectée » en rouge, avec le score comparé au seuil figé,
  par exemple « score 0,000069 < seuil 0,001641 ».
- **Trois hypothèses classées :** une phrase en français pour chacune (« Switch SW-SEC éteint », « Câble UP1-SW-SEC
  coupé »…), la cible et le score. Le panneau précise que ce sont des scores du modèle : moyenne des 200 arbres, ils ne
  somment pas à 1 et ne sont pas des probabilités.
- **Paire acceptée :** un encadré « Cause acceptée : paire indiscernable » avec la phrase « Caisse POS-A éteinte ou câble
  ACC-POS-A coupé » et la consigne de vérifier les deux.
- **Mesures indisponibles :** sources, équipements, interfaces, compteurs NAT et ACL, avec le sens de chaque source. Les
  équipements sans mesure sont aussi tramés en gris dans les deux vues.
- **Entrée insuffisante :** un état distinct.
  - un encadré violet en tirets « Entrée insuffisante · aucun diagnostic », avec les problèmes renvoyés par le contrat ;
  - la bannière passe au violet ;
  - les vues sont grisées ;
  - rien n'est surligné.
- **Surlignage 2D et 3D :**
  - rang 1 en rouge, 2 en orange, 3 en ocre, avec un badge numéroté sur chaque cible (carte ou milieu du câble en 2D,
    au sol devant l'équipement en 3D) ;
  - les deux causes de la paire acceptée sont en rouge, en tirets ;
  - une cible nommée deux fois porte les deux rangs : SW-SEC « éteint » et « trou noir » donne le badge « 1·3 » ;
  - les deux vues se cadrent sur les cibles ; sur une fenêtre sans alerte, elles reviennent à la vue générale.
- **Vérité terrain :** encadré gris en tirets, fermé par défaut. Il est marqué « Hors inférence · affichée à part pour
  expliquer le scénario · jamais envoyée au modèle, ne pilote pas le surlignage ». Il donne :
  - le moment (avant la panne, pendant, après le rétablissement) ;
  - la panne injectée, et son rang dans le classement du modèle ;
  - l'essai et le test.
- **Modèle :** version, commit du gel, seuil, paires ; temps d'inférence de la fenêtre ; temps de chargement.

| Fenêtre 1 : sain | Fenêtre 2 : panne, cause en tête | Fenêtre 3 : rétabli |
|---|---|---|
| ![](../../viewer/enterprise/screens/21_diag_sain.png) | ![](../../viewer/enterprise/screens/22_diag_panne.png) | ![](../../viewer/enterprise/screens/23_diag_retabli.png) |

| Paire indiscernable, vérité affichée | Entrée insuffisante | Cible du test B, vérité affichée |
|---|---|---|
| ![](../../viewer/enterprise/screens/24_diag_paire.png) | ![](../../viewer/enterprise/screens/25_diag_insuffisante.png) | ![](../../viewer/enterprise/screens/26_diag_cible_reservee.png) |

![Paire indiscernable dans le bâtiment 3D](../../viewer/enterprise/screens/27_diag_paire_3d.png)

Les captures sont faites à 1280 × 720, et à 1280 × 1080 quand l'encadré de vérité est ouvert. Elles ont été prises par
Edge sans fenêtre, à partir des adresses de rejeu, avec le serveur lancé.

## Vérifications

**Tests Python** ([`tests/test_replay_7_1.py`](../../tests/test_replay_7_1.py), 11 tests). Ils démarrent le vrai serveur
sur un port libre, avec le modèle figé, et vérifient :
- **Fichiers :** fichiers de rejeu à jour ; aucune clé ni valeur de vérité dans les entrées rejouées ; parcours n° 1
  sain → panne → rétabli d'après `verite.json`.
- **Chargement unique :** `Diagnostician()` construit une seule fois pour tous les appels.
- **Séparation :** ni le dataset ni `verite.json` ouverts au démarrage ni pendant les 8 diagnostics (crochet d'audit
  Python sur les ouvertures de fichiers).
- **Reproduction de la 6.3 :** sur les 7 fenêtres non modifiées, mêmes décision, score, trois premières causes avec
  leurs scores et sortie que les prédictions figées.
- **Statuts :** `entree_insuffisante` pour le scénario 3 ; refus d'une fenêtre portant `scenario` ; JSON illisible
  refusé (400).
- **Service :** écoute sur 127.0.0.1 seulement ; visualiseur servi ; chemins hors du visualiseur refusés.
- **Phrases :** chacune des 77 causes figées a une phrase française sans trou et une cible connue du visualiseur
  (appel à node).

**Tests JS** ([`tests/js/enterprise_diagnostic.test.js`](../../tests/js/enterprise_diagnostic.test.js), 8 tests). Sur
les sorties de la 6.4, ils vérifient :
- un état de panneau par situation ;
- l'ordre et les scores des hypothèses ;
- la phrase de la paire ;
- les mêmes marques pour les deux vues ;
- aucune marque sur une fenêtre saine ou insuffisante ;
- les fonctions de surlignage, qui ne prennent que la sortie du modèle (un champ de vérité ajouté ne change rien) ;
- les mesures indisponibles ;
- le score comparé au seuil.

**Dans le navigateur, avec le serveur, à 1280 × 720 :**
- **Même surlignage partout :** pour les 8 fenêtres des 4 scénarios, en vue 3D, 2D et côte à côte, les deux vues
  marquent les mêmes objets avec les mêmes rangs, soit 24 cas sur 24. Les badges sont identiques.
- **Vrais clics et clavier :** bouton « Diagnostic · rejeu », « Suivante », touches `D`, `→`, `V`.
- **Vérité sans effet :** ouvrir puis fermer la vérité ne change aucune marque.
- **Aucune erreur** dans la console.
- **Sans serveur :** le panneau « Serveur de diagnostic non joint » donne la commande à lancer. Les parcours guidés et
  le rejeu du paiement fonctionnent toujours.

## Temps mesurés

Mesures prises sur le portable de développement (8 cœurs logiques), avec
[`scripts/check_7_1.py`](../../scripts/check_7_1.py). Le script lance la vraie commande dans un processus à part, puis
rejoue 20 fois les 8 fenêtres. Le détail par fenêtre est dans
[`mesures.json`](../../data/results/enterprise_7_1/mesures.json).

| Mesure | Médiane | 95ᵉ centile | Max |
|---|---|---|---|
| Démarrage du serveur, de la commande à la première réponse | 3,15 s | | |
| dont chargement de `Diagnostician()`, une seule fois | 0,15 s | | |
| Inférence dans le serveur, 160 appels | 46,5 ms | 65,0 ms | 110,7 ms |
| Aller-retour HTTP vu par un client Python, 160 appels | 50,2 ms | 74,3 ms | 112,6 ms |
| Navigateur : aller-retour de `fetch`, 24 appels | 56,0 ms | 76,8 ms | 84,4 ms |
| Navigateur : de la demande au panneau et aux deux vues redessinés, 24 appels | 88,3 ms | 111,5 ms | 148,8 ms |

**Inférence et réponses.**
- Par fenêtre diagnostiquée, l'inférence médiane va de 46,5 à 48,4 ms.
- La fenêtre insuffisante est refusée en 0,1 ms, avant tout calcul du modèle.
- Les réponses sont identiques aux 20 passes.

**Démarrage.** Les 3 secondes servent surtout à démarrer Python et à importer les bibliothèques. Il n'a lieu qu'une fois
par démonstration : ensuite, passer d'une fenêtre à l'autre prend moins d'un dixième de seconde.

**Mesures du navigateur.** Elles ont été prises dans le panneau navigateur de l'application, masqué pendant la mesure ;
une page en arrière-plan peut être un peu ralentie.

**Captures sans fenêtre.** Edge headless avance un temps virtuel, donc l'aller-retour mesuré par la page y est faux. Le
panneau n'affiche l'aller-retour que s'il est au moins égal au temps d'inférence du serveur.

## Ordre des travaux

1. **Lecture du visualiseur :** état partagé, surlignage commun aux deux vues, panneau d'opération. Les 77 cibles du
   modèle existent toutes dans l'inventaire du visualiseur.
2. **Choix des fenêtres :** dans les prédictions figées de la 6.3, des essais du test A dont les fenêtres saine et
   rétablie ne déclenchent pas d'alerte ; un essai à cause en tête (SW-SEC) ; un essai à paire (ACC-POS-A) ; une erreur
   connue du test B.
3. **Fichiers de rejeu :** extraction en deux fichiers, entrées d'un côté et vérité de l'autre ; contrôle de chaque
   étape avec `Diagnostician`.
4. **Modèle de rendu sans DOM** (`diagnostic.js`) : états, phrases, marques, cadrage.
5. **Serveur de rejeu.**
6. **Intégration :** dans `app.js`, puis dans les deux vues, avec les styles.
7. **Vérification dans le navigateur, corrections, captures.**
8. **Tests :** Python et JS.
9. **Mesure des temps, compte rendu.**

## Pourquoi le rejeu avant le direct

- **Le direct suppose un collecteur qui tourne en continu,** et produit des fenêtres au contrat. Aujourd'hui, les
  fenêtres ne naissent que pendant les essais pilotés dans la VM. Brancher le direct d'abord aurait mêlé deux sources
  d'erreur : la chaîne de collecte et l'affichage du diagnostic.
- **Le rejeu donne une référence connue.** Chaque fenêtre rejouée a une prédiction figée en 6.3, et le test vérifie que
  l'écran rend exactement la même. En direct, on ne pourrait pas distinguer une erreur d'interface d'une erreur du
  modèle.
- **La vérité terrain n'existe que pour des essais enregistrés.** Le rejeu peut l'afficher à part pour expliquer le
  scénario, et montrer qu'elle ne pilote rien. En direct, il n'y a pas de vérité.
- **La démo est reproductible.** Elle se joue sans la VM, toujours dans le même ordre, et chaque étape a une adresse.
- **La suite se branche sans changer la page.** Le contrat d'entrée, la route `POST /api/diagnostic` et le rendu sont
  ceux qu'utilisera le direct. Il suffira qu'une autre source poste les fenêtres du collecteur, et de changer la
  bannière.

## Difficultés rencontrées

- **Fenêtre insuffisante d'abord refusée comme invalide.** J'avais mis `mesures.CNT-IF` à `null`. Or le contrat exige
  un objet avec une entrée par interface, `null` quand l'interface n'est pas mesurée. Corrigé en mettant les 42 entrées
  à `null`, comme le contrat le prévoit : le statut est alors bien `entree_insuffisante`.
- **Une cible classée deux fois.** SW-SEC est 1ᵉʳ (éteint) et 3ᵉ (trou noir) dans la même fenêtre. Le badge porte
  « 1·3 » plutôt que de masquer le 3ᵉ rang.
- **Badges 3D sur les étiquettes.** Au-dessus des équipements, les badges couvraient les étiquettes ou tombaient sur un
  équipement voisin dans la salle serveurs. Ils sont maintenant posés au sol, devant l'équipement.
- **Panneau trop long à 720 lignes.** Je l'ai resserré : scénarios sur deux colonnes, mention et barres de score
  retirées. L'encadré de vérité reste sous les hypothèses et demande de faire défiler à 1280 × 720.
- **Temps faussés en mode sans fenêtre.** Avec Edge headless, le temps virtuel rendait l'aller-retour plus court que
  l'inférence. J'ai pris les temps du navigateur dans le panneau de l'application, et le panneau masque désormais un
  aller-retour incohérent.
- **Mesure bloquée.** Panneau du navigateur masqué, `requestAnimationFrame` ne se déclenchait pas. J'ai mesuré sans
  attendre l'image suivante.
- **Fausse alerte de ma propre comparaison 2D/3D.** Des clés non triées faisaient croire à un écart. Refaite sur des
  listes triées : 24 cas sur 24 identiques.
- **Modèle non ré-entraînable.** Le scénario 4 montre une erreur qu'un compteur ACL aurait pu lever (§ 6.3). Le modèle
  étant figé, elle est montrée telle quelle.

## Limites

- **Pas le réseau en direct :** 8 fenêtres enregistrées, dont une modifiée.
- **Temps mesurés sur une seule machine,** serveur et navigateur sur le même poste.
- **Cadrage 3D en côte à côte :** quand les cibles sont éloignées (SW-SEC et DSW-1), il reste large.
- **Scores affichés sur 4 décimales :** un score de détection de 0,999999 s'affiche « 1,0000 ».

## Durée du travail

Environ 20 minutes selon l'horloge du système, de la demande au commit. Le script de mesure prend 11 s. Les tests
Python de la 7.1 prennent 2 s ; la suite complète, 254 tests Python et 40 tests JS, passe en 33 s.

## Fichiers

| Fichier | Rôle |
|---|---|
| [`scripts/replay_server_7_1.py`](../../scripts/replay_server_7_1.py) | serveur de rejeu : `Diagnostician()` chargé une fois, visualiseur et routes |
| [`scripts/build_replay_7_1.py`](../../scripts/build_replay_7_1.py) | extraction des scénarios rejouables, `--check` |
| [`data/replay/enterprise_7_1/rejeux.json`](../../data/replay/enterprise_7_1/rejeux.json) | entrées rejouées, sans vérité |
| [`data/replay/enterprise_7_1/verite.json`](../../data/replay/enterprise_7_1/verite.json) | vérité terrain des mêmes étapes, à part |
| [`viewer/enterprise/diagnostic.js`](../../viewer/enterprise/diagnostic.js) | rendu sans DOM d'une sortie de diagnostic : états, phrases, marques, cadrage |
| [`viewer/enterprise/app.js`](../../viewer/enterprise/app.js), [`net2d.js`](../../viewer/enterprise/net2d.js), [`mall3d.js`](../../viewer/enterprise/mall3d.js), [`style.css`](../../viewer/enterprise/style.css), [`index.html`](../../viewer/enterprise/index.html) | intégration : panneau, bannière, badges et surlignage dans les deux vues |
| [`scripts/check_7_1.py`](../../scripts/check_7_1.py), [`data/results/enterprise_7_1/mesures.json`](../../data/results/enterprise_7_1/mesures.json) | mesure des temps par la vraie commande |
| [`tests/test_replay_7_1.py`](../../tests/test_replay_7_1.py), [`tests/js/enterprise_diagnostic.test.js`](../../tests/js/enterprise_diagnostic.test.js) | tests |
| [`viewer/enterprise/screens/21_…` à `27_…`](../../viewer/enterprise/screens/) | captures |
