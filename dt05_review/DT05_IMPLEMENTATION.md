# DT-05 — Expérience de présentation (DT-05 et DT-05.2)

Ajout d'un mode présentation facultatif, construit sur l'application réelle, et correction des défauts relevés pendant l'essai de DT-04.

La chaîne de diagnostic n'a pas changé : modèles, artefacts, données, partitions, seuil, 609 prédictions, 14 paires, contrat, règles de fraîcheur et séparation vérité terrain / orchestration / inférence. La commande suivante ne renvoie aucune différence :

```
git diff dt04-approved -- models data scripts/diagnostic_6_4.py scripts/replay_server_7_1.py scripts/live_vm_7_2.py scripts/live_server_7_2.py scripts/enterprise_diagnostic_inputs.py
```

Référence DT-04 : tag `dt04-approved` (98d0f60).

## 1. Mode présentation

> DT-05.2 a remplacé les cinq étapes par 5 chapitres et 53 séquences (§7 bis). L'accès, la gestion des états et l'absence d'action opérateur décrits ici restent valables.

**Accès**
- Un bouton discret dans l'en-tête (icône écran, à côté de l'aide), ou la touche `P`. Le dock n'est pas modifié.
- En mode présentation, une barre d'étapes apparaît au-dessus du dock : précédente, étapes 1 à 5, suivante, plein écran et quitter.
- Sous 1440 px, seule l'étape courante garde son nom.

**Raccourcis**

| Touche | Effet |
|---|---|
| `P` | Entrer ou quitter |
| `Page suiv.` / `Page préc.` | Étape suivante ou précédente (touches des télécommandes) |
| `Alt+1` … `Alt+5` | Aller à une étape (touche physique : fonctionne en AZERTY et en QWERTY) |
| `F` | Plein écran |

- Aucun conflit avec les touches existantes (`1` `2` `3`, flèches, espace, `C`, `D`, `L`, `V`, `?`, `Échap`).
- Les raccourcis sont ignorés pendant la saisie dans un champ.
- L'état de la présentation est inscrit dans l'adresse (`presentation=N`) et survit au rechargement.

**Les cinq étapes** (`viewer/enterprise/presentation.js`, des fonctions pures)

| Étape | Vue | Panneau | Source du diagnostic |
|---|---|---|---|
| 1 Jumeau numérique | 3D, vue générale | aucun | aucune |
| 2 Infrastructure réseau | 2D, légende (émulé / conception) | aucun | aucune |
| 3 Services métier | 3D | Services : le présentateur choisit un usage | aucune |
| 4 Diagnostic IA · rejeu | combinée | Diagnostic | rejeu |
| 5 Diagnostic IA · direct | combinée | Diagnostic et régie ouverte | direct |

Chaque étape arrange l'écran avec les fonctions existantes : `setMode`, `openDiag`, `openLive` et les panneaux. Aucune logique de diagnostic, de rejeu ou de visualisation n'est dupliquée, et l'application reste entièrement interactive à toutes les étapes.

**Gestion des états**
- **Entrée** : l'étape de départ correspond à ce qui est déjà à l'écran (direct → 5, rejeu → 4, usage ou trajet → 3, 2D → 2, sinon 1). Rien de ce qui tourne n'est interrompu.
- **Changement d'étape** : seuls des états d'affichage sont quittés.
  - Rejeu : il garde son scénario, sa fenêtre et le mode à l'aveugle pour un retour ultérieur.
  - Direct : seul l'affichage du flux s'arrête. La session de la VM continue, et le retour à l'étape 5 réaffiche la dernière fenêtre et la chronologie.
  - Usage ou trajet en cours : il est fermé.
  - Sélection : elle est effacée.
- **Sortie** : l'écran reste tel qu'il est (rejeu, direct, sélection). Le plein écran est quitté. Aucune action n'est envoyée.
- **Aucune action opérateur** : une étape n'injecte, ne rétablit, ne suspend et n'arrête rien ; revenir à une étape ne répète rien. La régie est seulement ouverte pour l'affichage à l'étape 5.
- **Passage direct / rejeu explicite** : « Ouvrir le rejeu », le dock ou `D` / `L` mènent à l'étape correspondante. La barre d'étapes et la puce de l'en-tête indiquent toujours la source.
- **Garanties conservées** : changer de vue garde le diagnostic, sélectionner un équipement le garde, et réduire un panneau ne coupe pas le flux.

## 2. Panneau Diagnostic IA

- **Résumé toujours visible.** L'en-tête, l'état, la fraîcheur et le résultat (alerte ou absence d'alerte, avec la fenêtre) sont fixés en haut du panneau, qui défile désormais seul. La fiche d'équipement s'affiche dessous, avec son propre défilement. Le défilement automatique qui faisait sortir le résultat de l'écran est supprimé.
- **Ordre** : résumé, Top-3 du modèle, délais du cycle, chronologie de la session, sessions précédentes, détails (scores, mesures indisponibles, historique des fenêtres).
- **Repliés par défaut** : la chronologie, l'historique et les scores. Les informations scientifiques (empreintes, seuil, contrat, vérité terrain) restent dans l'espace technique.
- Le libellé « Non suspecté · État non confirmé » est conservé : un équipement non marqué n'est jamais présenté comme sain.

## 3. Chronologie et délais

- **Une session par lancement du collecteur.** Une session commence à chaque événement « Session démarrée » du journal de la VM (`SMSession.sessions`). Le panneau montre la session courante. Les sessions précédentes sont rangées à part, entières, avec leurs propres délais. Aucune donnée n'est supprimée.
- **Délais par cycle.** Un cycle correspond à une injection et au rétablissement qui la suit. Le panneau affiche le dernier cycle ; des numéros permettent d'en choisir un autre. Pendant la session, une mesure pas encore observée s'affiche « pas encore observé » ; « indisponible » est réservé aux sessions closes.
- **Points de mesure, redéfinis (serveur)**
  - Le journal de la VM horodate le début (`t_debut`) et la fin (`t_fin`) de l'application de la commande. La panne prend effet quelque part entre les deux.
  - **Départ** : `t_fin`, l'instant où le changement est certainement en place. Auparavant, le départ était `t_debut`.
  - **Arrivée** : la réception de la fenêtre par le serveur local.
  - **Intervalle** : le serveur transmet `delai_min_s = réception − t_fin − erreur d'horloge` et `delai_max_s = réception − t_debut + erreur d'horloge`. L'interface affiche cet intervalle, arrondi au dixième, ou une seule valeur quand les deux bornes s'arrondissent pareil.
  - La fermeture de la fenêtre et le temps d'inférence restent donnés à part, dans l'infobulle.

## 4. Autres corrections ergonomiques

- **Régie**
  - Les boutons tiennent dans la carte : libellés courts, retour à la ligne, colonnes qui ne débordent plus. Le libellé complet reste dans l'infobulle et dans la demande de confirmation.
  - La carte se replie : seuls l'état de l'environnement et la dernière action restent visibles. Une confirmation en attente n'est jamais masquée.
  - L'action en cours est signalée sur son bouton.
- **Cadrage 3D d'une alerte**
  - Le cadre couvre au moins 44 × 30 m autour des causes, avec 10 % de marge.
  - À chaque nouvelle fenêtre, la vue ne bouge pas si les causes sont déjà à l'écran.
  - Elle ne bouge plus du tout après un zoom ou un déplacement manuel, jusqu'à « Recentrer » ou un changement d'étape.
- **Étiquettes de zones.** Elles disparaissaient pendant les diagnostics : la classe `routing` posée par toute alerte les masquait. Elles restent désormais visibles, légèrement atténuées, même en vue rapprochée. Les étiquettes des causes restent prioritaires en cas de chevauchement.

## 5. Vérifications

| Suite | Résultat |
|---|---|
| Python, `unittest discover -s tests` | 302 tests, OK (1 ignoré, déjà ignoré avant DT-05) |
| dont reproduction des 609 prédictions (`test_diagnostic_6_4`) et empreintes des artefacts (`test_models_6_3`) | OK |
| dont `test_smartmall_server_dt04` (bornes des délais ajoutées) | 25 tests, OK |
| JS, `node --test tests/js/*.test.js` | 75 tests, OK (dont 14 nouveaux dans `enterprise_dt05.test.js`) |

Couverture des nouveaux tests :

- **Navigation** : entrée et sortie, navigation entre les étapes, étape d'entrée qui conserve ce qui tourne.
- **Aucune action** : une étape ne quitte que des états d'affichage ; ni la navigation ni la sortie n'envoient d'action à la régie et ne touchent au diagnostic.
- **Changement de source** : passer du direct au rejeu par le dock ou les touches mène à l'étape correspondante.
- **Raccourcis** : pas de conflit avec les touches existantes, ignorés pendant la saisie.
- **Adresse** : l'état est inscrit dans l'adresse.
- **Sessions** : chronologies isolées par session sur les mesures réelles DT-04 ; aucun événement perdu ; aucun délai à cheval sur deux sessions.
- **Cycles** : regroupement des délais par injection.
- **Délais** : intervalle d'application et points de mesure.
- **Affichage** : résumé fixé en haut, fiche sous le diagnostic, cadrage, étiquettes, carte de la régie.

**Répétition dans un navigateur réel** (Edge, serveur unifié en rejeu seul), pilotée au clavier et à la souris. Résultat de chaque étape :

| Action | Résultat |
|---|---|
| `P` | Étape 1 |
| `Page suiv.` | Étape 2, en 2D |
| `Page suiv.`, puis essai vidéosurveillance | L'essai s'ouvre |
| `Page suiv.` | Étape 4, rejeu |
| Mode aveugle, puis `→` | Fenêtre 2 ; aucun nom de scénario affiché |
| Sélection de PC-SEC | Le diagnostic reste affiché |
| `Alt+5` | Direct non lancé |
| « Ouvrir le rejeu » | Retour à l'étape 4, même fenêtre, toujours en aveugle |
| `Page préc.`, puis `Page suiv.` | Retour au rejeu, même fenêtre |
| `P` | Sortie ; le rejeu reste affiché |

Aucune erreur dans la console.

**Rendu vérifié** à 1920 × 1080, 1600 × 900, 1280 × 720 et 1024 × 768 (§7).

**Secours vérifié** avec le serveur unifié :
- Rejeu seul : l'étape 5 affiche « Direct non lancé » et « Ouvrir le rejeu ».
- VM injoignable (adresse de test 192.0.2.1) : « VM indisponible », nouvel essai automatique, « Ouvrir le rejeu », régie visible avec toutes ses actions désactivées.

## 6. Cycle direct sur la VM (clôture DT-05, 13/12/2026)

### 6.1 Session précédente conservée, puis arrêtée

Avec l'accord de l'utilisateur, la session en direct lancée à 20:26 a été conservée, puis arrêtée. Rien n'a été analysé ni modifié dans la chaîne scientifique ; les preuves sont gardées pour DT-06.

- **Preuves** (`evidence_live_20261213/`, index `README.md`, empreintes `SHA256SUMS`) :
  - état du serveur avant l'arrêt (session, état du direct, mesures de toutes les fenêtres) ;
  - journaux du lanceur ;
  - archive complète du dossier du collecteur sur la VM, avant et après l'arrêt : flux brut de chaque fenêtre, journal, sondages, battements, mesures par usage, vérité terrain ;
  - état réseau et système de la VM : namespaces, OVS, routes, règles et compteurs, horloge, dmesg, journal système.
- **Constats conservés, non analysés.**
  - 296 fenêtres en tout.
  - Alertes sans injection en cours : fenêtres 64 (20:44), 88 (20:50), 118 (20:58) et 138 (21:03), chacune suivie de fenêtres saines.
  - À partir de 21:04 : alerte continue sur 151 fenêtres. Cause en tête : flux vidéo de CAM-ENTREE 112 fois, ACL 81→80 sur DSW-1 36 fois, NAT de R-EDGE 3 fois. Elle change 35 fois d'une fenêtre à la suivante.
  - Le serveur ne garde que la cause en tête de chaque fenêtre. Les entrées brutes permettent de recalculer le Top-3 avec le modèle figé en DT-06.
- **Arrêt** par `.\smartmall.ps1 -Arreter` à 21:46. Le collecteur était arrêté et il restait 0 namespace, 0 bridge OVS et 0 veth.
- **Hors Git.** Les archives `.tgz` (14 Mo) et les journaux du lanceur, qui contiennent des chemins locaux, restent dans le dossier. Leurs empreintes sont versionnées.

### 6.2 Chapitre 5 sur la VM réelle

Relance par `.\smartmall.ps1 -Regie` (version DT-05.2), puis déroulé du chapitre 5 dans le navigateur de l'application à 1920 × 1080, avec Suivant / Précédent. Les seules actions envoyées à la VM sont les trois clics du présentateur dans la régie. Données brutes : `live_ch5_20261213/`.

| Heure (UTC) | Séquence | Événement réel |
|---|---|---|
| 21:47:08 | 5.1 | Début du collecteur ; première fenêtre à 21:47:25, sans alerte |
| — | 5.1 → 5.3, retour en 5.2, puis 5.3 | Aucune action enregistrée par le serveur ; la barre affiche « Dans la régie : Injecter SW-SEC » et le bouton porte son anneau |
| 21:48:22 | 5.3 | **Clic Injecter SW-SEC** |
| 21:48:29 | 5.4 | Première alerte, fenêtre 5 : NAT de R-EDGE en tête (comme en DT-04) |
| 21:48:46 | 5.5 – 5.6 | Fenêtre 6 : SW-SEC éteint au rang 1, puis SW-SEC en tête jusqu'à la fenêtre 10 |
| — | 5.6 → 5.3 → 5.6 | Retour par-dessus la séquence d'injection, puis retour avant : aucune nouvelle injection |
| 21:49:58 | 5.7 | **Clic Rétablir** |
| 21:50:06 | 5.8 | Fenêtre 11, de transition : service d'enregistrement du NVR en tête |
| 21:50:22 | 5.8 | Fenêtre 12 sans alerte ; fenêtres 13 à 28 sans alerte |
| 21:54:30 | 5.9 | **Clic Arrêter**, avec confirmation ; fin du journal à 21:54:38 |

- **Délais du cycle** (méthode DT-05 : départ à la fin de l'application de la commande, intervalle qui couvre l'application et l'incertitude d'horloge) :
  - injection → première alerte : **7,0–7,1 s** ;
  - injection → SW-SEC au rang 1 : **23,2 s** ;
  - rétablissement → fenêtre sans alerte : **23,3–23,4 s**.
- **Comparaison avec DT-04.** DT-04 mesurait depuis le début de l'application (5,7–5,9 s, 21,8–21,9 s, 23,9–24,9 s). Les deux séries ne se comparent pas directement, et chacune dépend de la position de l'action dans la fenêtre de 16 s.
- **Statuts de la barre.** Chaque statut correspond à la chronologie du serveur : « Fait à … », « Première alerte à 21:48:29 · n° 5 », « Fenêtre saine à … », « 3 délais mesurés sur ce cycle ».
- **Après l'arrêt**, la VM est propre : collecteur absent, 0 namespace, 0 bridge OVS, 0 veth.
- **Aucune alerte spontanée** pendant ce cycle : les 17 fenêtres 12 à 28, après le rétablissement, sont sans alerte.
- **Erreur 428 dans la console.** Elle apparaît au premier clic sur Arrêter : c'est le serveur qui demande la confirmation prévue. La journalisation du navigateur n'est pas masquée.
- **Au lancement**, le serveur relit l'ancien journal des opérateurs de la VM. Il le classe en « Sessions précédentes », sans mélange avec la session en cours, comme prévu en DT-04.

### 6.3 Plein écran

- **Navigateur de l'application** (vue intégrée) : la demande de plein écran reste sans réponse. Ce n'est pas vérifiable là.
- **Edge en fenêtre**, piloté avec de vraies touches :
  - `F` passe en plein écran (`document.fullscreenElement` présent, fenêtre 1536 × 864 pixels CSS = écran entier ; capture 46) ;
  - `F` en sort ;
  - la séquence 5.9 est conservée.
- **Fenêtre sans focus.** Si la fenêtre n'a pas le focus, le navigateur refuse. Le refus était ignoré en silence ; il est maintenant signalé dans la barre (« Plein écran refusé par le navigateur : touche F11 ») et dans la console.

### 6.4 Relecture des notes du présentateur

Huit notes ont été reprises. Un test bloque le retour des formulations absolues.

- **Absence de détection et état sain** : 4.9 et 5.8 disent « aucune panne détectée sur les mesures disponibles », sans démontrer l'état de chaque équipement. 4.2 le disait déjà.
- **Cibles non émulées.** La note 2.5 affirmait que le modèle « ne peut rien dire » d'un équipement non émulé. Elle reprend maintenant un fait vérifiable : les 77 causes candidates du manifeste figé (`data/results/enterprise_6_3/fige/manifeste.json`) sont définies sur le périmètre émulé.
  - La vérification montre qu'aucune de ces causes ne vise un équipement « conception seulement ». La remarque des rapports précédents sur PC-IT (« cible candidate du modèle ») ne se vérifie donc pas dans le manifeste. Elle vient probablement du drapeau `candidate` de l'inventaire du viewer, vrai pour tous les équipements.
  - La fiche affiche donc « Cible du modèle » pour des équipements que le modèle ne classe pas. Ce libellé n'a pas été modifié ; il est signalé pour décision.
- **Fenêtres de transition** : 5.4 et 5.8 présentent la fenêtre partielle comme une explication possible, non démontrée.
- **Pas de garantie** : 5.5 et 5.6 ne promettent ni changement d'hypothèse ni localisation à une fenêtre donnée ; 5.8 ne promet pas de délai de retour.
- **Méthodes de mesure** : 5.9 sépare la méthode DT-05 (fin de l'application, intervalle) de celle de DT-04 (début de l'application). Les chiffres DT-04 ne sont plus présentés comme des délais du direct en cours.
- **Documents** : `PRESENTATION_SCRIPT.md` et `PRESENTATION_MAP.md` sont régénérés depuis le script.

## 7. Captures (`screenshots/`)

| N° | Contenu |
|---|---|
| 01–02 | Étape 1, bâtiment en vue générale, à 1600 px et 1024 px |
| 03–04 | Étape 2, réseau 2D avec la légende, à 1600 px et 1280 px |
| 05 | Étape 3, essai vidéosurveillance enregistré (daté), à 1920 px |
| 06–08 | Étape 4, rejeu en alerte : vue combinée, cadrage 3D, étiquettes de zones gardées pendant le diagnostic |
| 09 | Étape 4, PC-SEC sélectionné : la fiche s'ouvre sous le diagnostic, dont le résumé reste visible (1280 px) |
| 10 | Étape 4, mode aveugle sur une paire indiscernable, à 1024 px |
| 11–12 | Étape 5, VM indisponible : régie compacte et accès au rejeu, à 1600 px et 1024 px |
| 13 | Étape 5, serveur en rejeu seul : « Direct non lancé » et accès au rejeu |

## 7 bis. DT-05.2 — présentation guidée

La présentation en cinq étapes (§1) devient une présentation guidée à deux niveaux : 5 chapitres, 53 séquences. Le présentateur déroule la soutenance avec Précédent et Suivant, et garde la main sur le jumeau à tout moment.

**Script déclaratif** (`viewer/enterprise/presentation_script.js`)
- Chaque séquence déclare seulement ce qu'elle montre :
  - vue, cadrage (zone 3D ou équipements 2D), équipement sélectionné, panneau, câblage, légende ;
  - étape d'un trajet prévu, étape d'un essai enregistré ;
  - scénario et fenêtre de rejeu, mode aveugle, onglet technique ;
  - action attendue dans la régie, état observé en direct ;
  - note du présentateur.
- Le moteur (`app.js`, section « presentation mode (DT-05.2) ») applique la séquence avec les fonctions existantes : `goStep`, `openOp` et l'avance pas à pas de l'essai, `openDiag` / `diagGo`, `openTech`, `openLive`, la sélection, les panneaux, `frame3d` / `frame2d`. Aucune logique n'est dupliquée.
- `presentation.js` reste pur : navigation, adresse `#presentation=c.s`, touches, états quittés, lecture de l'état en direct. Il est testé sous Node.

**Navigation**
- Suivant passe à la séquence suivante et franchit les chapitres. `Alt+1…5` va au début d'un chapitre.
- La carte (`M`, ou un clic sur le titre dans la barre) liste les chapitres et les séquences, avec la position. Les séquences qui attendent la régie y sont marquées.
- Dans un même usage, le trajet ou l'essai reste ouvert et Suivant fait seulement avancer son étape. L'essai est lu une étape à la fois (rythme « pas à pas »).
- Les cadrages 2D glissent (550 ms, uniquement en présentation) au lieu de sauter. Le cadrage 3D garde l'animation existante.

**Exploration libre et reprise**
- Un instantané de l'état (vue, sélection, panneau, trajet, essai, rejeu) est pris après chaque séquence.
- Si le présentateur change l'état, zoome ou déplace la vue à la main, la barre affiche « Reprendre ». `R` réapplique la séquence et son cadrage.

**Notes**
- Les notes sont masquées par défaut. Elles s'affichent sur demande dans un panneau (`N`), ou dans une fenêtre présentateur distincte (`presenter.html`).
- Cette fenêtre reçoit la séquence courante par `BroadcastChannel` et renvoie seulement Précédent, Suivant ou Reprendre. Elle n'a aucun accès à la régie ni au serveur.
- Les notes s'appuient sur les sources du projet (6.3, essais enregistrés, DT-04). `PRESENTATION_SCRIPT.md` et `PRESENTATION_MAP.md` sont générés depuis le script par `node scripts/build_presentation_docs.js`, et un test vérifie qu'ils sont à jour.

**Intégrité**
- **Aucune action opérateur.** Les séquences 5.3 « Injection » et 5.7 « Rétablissement » posent seulement `RG.R.expect` : un message dans la barre et un anneau sur le bouton de la régie, s'il est utilisable. Le moteur, le script et la fenêtre présentateur ne contiennent ni `RG.send`, ni `fetch`, ni clic simulé (vérifié par test).
- **Direct.** Les séquences du chapitre 5 lisent la chronologie réelle de la session (`liveStatus`), par exemple « Pas encore d'alerte depuis l'injection ».
  - Une alerte antérieure à l'injection ne compte pas comme première alerte.
  - Le rétablissement n'est marqué fait qu'une fois confirmé par le serveur.
  - Le statut ne modifie jamais ce qu'il lit.
- **Rejeu.** Les fenêtres et les hypothèses sont celles du modèle.
  - Le cas à l'aveugle est l'enregistrement B, où la cause injectée est classée 2ᵉ, et non un cas favorable.
  - La séquence à l'aveugle ne sélectionne ni ne cadre rien elle-même, et son titre et sa note ne nomment pas la panne (vérifié par test).
  - La vérité terrain est ouverte à la séquence suivante.
- La chaîne de diagnostic est inchangée : `git diff --name-only dt04-approved` ne touche ni `models/` ni `data/`, et les 302 tests Python passent, dont la reproduction des 609 prédictions et les empreintes des artefacts.

**Vérifications DT-05.2**
- **Déroulé complet.** 52 appuis sur `Page suiv.` de 1.1 à 5.9, à 1280 × 720, avec l'état relevé après chaque séquence. Résultats :
  - les trajets parking / caisse / caméra avancent étape par étape ;
  - les essais `park`, `rec` et `cam` sont ouverts au bon pas ;
  - le rejeu suit les fenêtres `parcours` 1→2, puis `paire`, puis `cible_reservee` à l'aveugle, puis la vérité, puis `parcours` 3 ;
  - le direct est ouvert sur tout le chapitre 5 ;
  - aucune dérive n'est signalée et la console n'a aucune erreur.
- **Retour en arrière et accès direct.** 4.1 → 3.25 rouvre l'essai caméra ; `Alt+5` va en 5.1 ; 5.1 → 4.9 ; la carte va en 1.3.
- **Exploration et reprise.**
  - Sélection de PC-SEC et passage en vue combinée : « Reprendre » apparaît, et `R` rétablit SW-SEC en 3D.
  - Molette : « Reprendre » apparaît.
- **Fenêtre présentateur** jointe à une instance réelle de l'application : Suivant fait passer 3.16 → 3.17, l'exploration y est signalée, et Reprendre rétablit la sélection.
- **Écrans.** 1920 × 1080 et 1280 × 720 (captures 20 à 37).
- **Direct sans VM.** Sur un serveur de test pointant vers une adresse injoignable : la séquence 5.3 affiche « Dans la régie : Injecter SW-SEC », et les boutons restent désactivés.
- **Tests.** JS : 78/78, dont 10 nouveaux tests DT-05.2 (`tests/js/enterprise_dt052.test.js`). Python : 302 OK (1 ignoré).

**Captures DT-05.2** (`screenshots/20` à `37`)

| N° | Contenu |
|---|---|
| 20–21 | 1.1 vue générale (1920) ; 1.4 emplacement et connexions (1280) |
| 22–23 | 2.3 bordure / distribution / accès cadrés (1920) ; 2.5 conception et périmètre émulé (1280) |
| 24–25 | 3.4 parking, fonctionnement local (1920) ; 3.11 essai parking, résultat (1280) |
| 26–27 | 3.17 essai paiement, NAT sur R-EDGE (1920) ; 3.25 essai vidéo, résultat (1920) |
| 28–31 | 4.4 Top-3 en 3D ; 4.6 paire indiscernable ; 4.7 à l'aveugle ; 4.8 vérité terrain |
| 32–33 | 5.3 injection attendue dans la régie, VM indisponible (1920, 1280) |
| 34–35 | Carte de la présentation (1920, 1280) |
| 36 | Exploration libre : « Reprendre » dans la barre et panneau de notes ouvert |
| 37 | Fenêtre présentateur jointe |
| 38–45 | Chapitre 5 sur la VM réelle : injection attendue, première alerte, évolution en 3D, localisation, rétablissement attendu, fenêtres suivantes, bilan des délais (1920 et 1280) |
| 46 | Plein écran dans Edge en fenêtre |

**Limites DT-05.2**
- **Chapitre 5** : déroulé sur la VM réelle à la clôture (§6.2).
- **Fenêtre présentateur.** Elle suppose le même navigateur que la fenêtre principale (`BroadcastChannel`).

## 8. Limites

- **Plein écran** : vérifié dans Edge en fenêtre (§6.3). Il ne fonctionne pas dans la vue intégrée de l'application Claude, ni dans une fenêtre sans focus ; dans ce cas, la barre le signale.
- **Vue combinée à 1024 px** : la vue 3D y reste petite. La touche `1` passe en 3D seule sans quitter l'étape.
- **Libellé « Cible du modèle »** : il est affiché sur la fiche de 17 équipements « conception seulement » qu'aucune des 77 causes candidates ne vise (§6.4). À trancher.
- **Avertissement scikit-learn** : toujours présent ; il relève de DT-06.

## 9. Commits

- `dt04-approved` : 98d0f60, référence DT-04.
- `fe08f3e` : mode présentation, panneau de diagnostic, chronologie par session, délais avec intervalle, cadrage, étiquettes, régie, tests.
