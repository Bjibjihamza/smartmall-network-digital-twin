# Audit fonctionnel, UI/UX et workflow du Digital Twin SmartMall

- **Date :** 13 décembre 2026.
- **Version auditée :** `main`, commit `bc9d1f5` (phase 7.3).
- **Périmètre :** `viewer/enterprise/`, `scripts/replay_server_7_1.py`, `scripts/live_server_7_2.py`,
  `scripts/live_vm_7_2.py` et la documentation 7.x.
- **Règle suivie :** observation seulement. Je n'ai modifié ni le code, ni les modèles, ni les données, ni les résultats.
  Les seuls fichiers créés sont dans `audit_digital_twin/`.
- **Moyens :**
  - lecture du code ;
  - suites de tests ;
  - application lancée avec ses propres scripts ;
  - captures prises par Edge sans interface, piloté par le protocole DevTools (script hors dépôt, sans effet
    sur le projet), à 1600 × 900, 1920 × 1080, 1280 × 720, 1024 × 768 et 390 × 844 ;
  - **mode direct exécuté de bout en bout sur la VM SmartMall**.

Les captures sont dans [`screenshots/`](screenshots/). Le détail des fonctions est dans
[`INVENTAIRE_FONCTIONNEL.md`](INVENTAIRE_FONCTIONNEL.md) et les recommandations dans
[`PROPOSITIONS.md`](PROPOSITIONS.md).

---

## 1. Résumé de l'état actuel

Le Digital Twin est **fonctionnel et honnête sur le plan scientifique**. Toutes les chaînes annoncées ont été
exécutées pendant cet audit :
- exploration ;
- parcours ;
- trois usages rejoués depuis des essais réels ;
- diagnostic en rejeu (4 scénarios) ;
- diagnostic en direct sur la VM : sain, panne, SW-SEC en tête, rétablissement, interruption, reprise, arrêt propre.

Les 274 tests Python et les 44 tests JavaScript passent. La séparation entre vérité terrain et inférence est réelle
dans le code, pas seulement dans le discours.

Le produit reste pensé **par et pour son auteur**. Trois faiblesses gêneraient une soutenance :

1. **La topologie de conception (80 éléments) est dessinée exactement comme si elle était émulée.** Seuls 13 espaces
   de noms existent dans la VM, et 34 des 77 cibles y sont testables. DSW-2, les caisses B à D, SW-COM-S, AP-GUEST-B
   ou PC-IT ressemblent à des équipements surveillés. Pendant une alerte, tout ce qui n'est pas marqué est simplement
   estompé. Rien ne dit qu'un équipement non émulé n'est **pas observé** : c'est le risque de « faux sain » que la
   mission demande d'éviter.
2. **La démonstration en direct demande deux terminaux et six commandes longues**, avec des avertissements
   scikit-learn à chaque appel. Les états intermédiaires, comme les 44 s d'« EN ATTENTE », n'ont pas d'explication
   à l'écran pour un public.
3. **La vue côte à côte, la plus utile au jury, est la moins lisible.** En vue générale, le schéma 2D tombe à des
   caractères de 6 px [03]. Les étiquettes 3D se chevauchent [03][34]. Les bulles des usages sont coupées au bord des
   vues [33][34].

À cela s'ajoute un piège d'interaction confirmé : **un clic sur un équipement pendant un diagnostic quitte le rejeu
ou le direct sans le dire** [51].

## 2. Architecture de l'interface

```
Navigateur (HTML/JS sans build, sans dépendance)
 ├─ inventory.js      inventaire partagé : 36 nœuds, 44 liens, 5 objets locaux, zones, parcours, vues
 ├─ mall3d.js         SVG isométrique du bâtiment (zoom, déplacement, marques, halos)
 ├─ net2d.js          SVG du schéma en couches (cadrage sur une liste d'identifiants)
 ├─ payment.js / camera.js / parking.js + recorded_*.js   modèles sans DOM des usages, preuves embarquées
 ├─ diagnostic.js     modèle pur du diagnostic : textes, marques, cadrage, fraîcheur du direct
 └─ app.js            état partagé (URL), panneaux, clavier, appels HTTP, SSE
          │  GET /api/rejeux, /api/etat, /api/verite ; POST /api/diagnostic
          │  GET /api/direct/etat, /api/direct/flux (SSE) ; POST /api/direct/affiche
Python, 127.0.0.1:8767
 ├─ replay_server_7_1.py   Diagnostician() chargé une fois ; la vérité est lue sur sa route seulement
 └─ live_server_7_2.py     même serveur + flux SSH du collecteur, chien de garde de fraîcheur, commandes
          │  ssh (BatchMode)
VM Ubuntu : live_vm_7_2.py, collecteur continu, fenêtres de 16 s, battement chaque seconde
```

**Points forts de l'architecture :**
- un seul état, sérialisé dans l'URL ;
- des modèles purs testés dans Node (`diagnostic.js`, `payment.js`…) ;
- le navigateur ne fait que dessiner ce que renvoie le diagnostic ;
- un chien de garde de fraîcheur côté serveur, plus un délai de silence côté navigateur (5 s).

**Points faibles :**
- `app.js` (830 lignes) concentre l'exploration, les parcours, quatre usages, le rejeu et le direct, avec des
  sorties croisées (`stopPayment`, `leaveDiag`, `stopLive`) appelées depuis de nombreuses actions. C'est l'origine
  du défaut F-04 (clic qui quitte le diagnostic).
- Les panneaux sont du HTML reconstruit à chaque rendu. Cela suffit pour la taille actuelle, mais rend fragile
  l'ajout d'un mode présentation.

## 3. Fonctionnalités vérifiées

Le tableau complet est dans `INVENTAIRE_FONCTIONNEL.md`. En résumé :

| Domaine | Vérifié en exécution | Remarque |
|---|---|---|
| Exploration 3D, 2D, côte à côte, fiches, recherche, URL | oui | défauts de lisibilité et de recherche |
| Parcours caisse et caméra | oui | parcours parking : code et tests seulement |
| Paiement simulé, paiement / caméra / barrière rejoués avec preuves | oui | |
| Rejeu du diagnostic, 4 scénarios, vérité terrain | oui | |
| Direct sur la VM : attente, à jour, alerte, rétabli, interrompu, périmé, repris, serveur arrêté | **oui** | VM disponible pendant l'audit |
| Repli VM absente → rejeu | partiellement | bouton vu [40] ; serveur direct sans VM non relancé |
| Zoom à la molette et déplacement à la souris | non | code présent, pas exercé manuellement |

**Mesures relevées en direct le 13/12/2026 :**

| Mesure | Valeur | Remarque |
|---|---|---|
| Démarrage → première fenêtre | ≈ 44 s | |
| Panne → alerte avec SW-SEC en tête | ≈ 20 s, dans la même fenêtre | |
| Rétablissement → fenêtre saine | ≈ 21 s | |
| Suspension → « FLUX INTERROMPU » | ≈ 3 s | |
| Reprise → « PÉRIMÉ » → « À JOUR » | ≈ 10 s | avec la fenêtre n° 8 signalée manquante |
| Inférence | 46 à 208 ms | |

Ces valeurs sont cohérentes avec `DEMO_7_3.md` et `LIVE_7_2.md`.

## 4. Forces et défauts

### Forces observées

- **Honnêteté du discours :**
  - « simulation illustrative » et « essai réel » ont chacun leur bannière et leur couleur [30][31] ;
  - « chemin principal prévu » et « liaison de secours prévue » ;
  - « REJEU · pas le réseau en direct » [11] ;
  - les scores sont présentés comme des scores du modèle, qui ne somment pas à 1 et ne sont pas des probabilités [11].
- **États du flux rigoureux :** un écran périmé ne redevient jamais vert avec le temps, seulement avec une nouvelle
  fenêtre valide [47][48][49]. La fenêtre manquante est montrée en pointillés.
- **Preuves consultables :** extraits des journaux et captures, SHA-256 recalculés dans le navigateur [32][33].
- **Paire indiscernable bien présentée :** cartouche dédié, deux marques n° 1 et « vérifier les deux sur place » [13].
- **Mesures indisponibles** listées, avec les équipements concernés en pointillés gris [11][14].
- **Vérité terrain isolée** dans le code et à l'écran, avec la mention « jamais envoyée au modèle » [16].
- **Bâtiment 3D attrayant**, qui situe les équipements dans des espaces reconnaissables [01][38].
- **Démarrage robuste :** le serveur direct démarre même si la VM est absente. Le navigateur détecte seul l'arrêt du
  serveur [50].

### Défauts observés (numérotés pour les propositions)

| N° | Défaut | Où | Conséquence |
|---|---|---|---|
| F-01 | Rien ne distingue les équipements émulés des équipements de conception seulement. La fiche dit « Cible candidate » pour DSW-2 et POS-B [07][39]. | `inventory.js`, `renderInfo()`, rendus 2D et 3D | Le jury peut croire que tout le centre est surveillé, et qu'un équipement non marqué pendant une alerte est sain. |
| F-02 | Pendant une alerte, l'absence de marque et l'absence d'observation se ressemblent : tout le reste est estompé de la même façon [11][43]. | `diagHighlight()`, CSS `.unmeasured` | Même risque. Seules les mesures indisponibles du contrat sont distinguées, pas le hors-périmètre. |
| F-03 | En côte à côte et en vue générale, le schéma 2D est réduit à des caractères de 6 px [03][14][48]. | `NET.reset()` en mode côte à côte | Pendant le direct sain, la moitié de l'écran est illisible. |
| F-04 | Un clic sur un équipement pendant le rejeu ou le direct quitte le mode diagnostic sans confirmation ni message [51]. | `select()` appelle `leaveDiag()` | Pendant la soutenance, un clic pour « montrer SW-SEC » fait disparaître l'alerte et le flux. Il faut retrouver la touche L. |
| F-05 | Les étiquettes 3D se chevauchent : « Administration / Local IoT », « Entrée / Galerie sud », « Salle serveurs / Internet simulé » [01][03] ; BADGE / DOOR / CAPTEUR-PARKING [34]. | `mall3d.js` | Lecture difficile, surtout au projecteur. |
| F-06 | Les bulles des usages sont coupées au bord de chaque vue : « SRV-EXTERN », « Image 008 affichée sur PC- », « ink SW-IOT rétabli » [31][33][34]. Les quatre bulles sont dupliquées dans les deux vues [30]. | `renderOp` des deux vues | Information tronquée, écran chargé. |
| F-07 | En dessous de 1280 px, l'en-tête déborde : « Tous les câbles » et « Vue générale » deviennent inaccessibles à 1024 px [22]. Aucune mise en page mobile [24]. | `style.css` (pas de règle sous 1500 px) | Faible pour la soutenance, mais réel sur un vidéoprojecteur en 1024 × 768. |
| F-08 | Dans le schéma 2D, les titres de zone sont barrés par les uplinks (« Galerie nord ») et les libellés tronqués (« Poste du personnel admini… », « Passerelle IoT (contrôle… ») [02]. Les tirets des trajets passent sur le texte des cartes [36]. | `net2d.js` | Fini peu professionnel sur la vue « réseau ». |
| F-09 | La notation « 1·3 » sur SW-SEC (cité aux rangs 1 et 3) n'est expliquée nulle part [11][43]. | `marks()`, rendu | Question probable du jury. |
| F-10 | « score 1,0000 ≥ seuil 0,001641 » se lit spontanément comme une certitude de 100 %. Le texte explicatif du contrat (`nature_du_score`) n'est pas affiché [11]. | `detectionText()` | Contredit l'esprit de la consigne « pas de pourcentage de certitude ». |
| F-11 | La recherche n'accepte que l'identifiant exact ; un nom (« Switch sécurité ») ne donne ni résultat ni message. | `#search` | Prise en main ratée pour un nouveau venu. |
| F-12 | Retirer `diag` ou `direct` de l'URL ne quitte pas le mode : l'adresse est réécrite avec `diag=` [vérifié en script]. | `hashchange` / `readHash()` | Comportement surprenant ; préparer une démo par URL devient peu fiable. |
| F-13 | La carte « Serveur direct non joint » conseille `python scripts/live_server_7_2.py --demarrer`, sans `--vm`, `--cle` ni `--deployer`. Le bouton de repli « Passer au rejeu » est proposé même hors serveur (file://), où le rejeu échouera aussi [40]. | `renderLivePanel()` | Consigne de dépannage incomplète, sous pression. |
| F-14 | Les usages métier ne sont accessibles que depuis la fiche de POS-A, CAM-ENTREE ou DOOR-PARKING ; la barre « Parcours guidés » mène aux parcours illustratifs, pas aux essais réels. | `renderInfo()` | La meilleure preuve du projet (essais réels) est cachée. |
| F-15 | La barre « Aller à » est toujours réduite au sélecteur, même à 1600 px et 1920 px (`fitBar`), alors que la doc annonce des boutons de zone hors 1280 × 720. | `fitBar()` | Mineur ; écart entre doc et produit. |
| F-16 | Les boutons de l'en-tête ont pour nom accessible leur `title` (« Touche 1 », « Échap ») et non leur texte (arbre d'accessibilité du navigateur). | `index.html` | Accessibilité ; lecteurs d'écran. |
| F-17 | La bande d'historique du direct passe à la ligne à 1280 × 720 dès 9 fenêtres [50]. | `.dhist` | Mineur. |

## 5. Problèmes UI/UX illustrés

| Capture | Ce qu'elle montre |
|---|---|
| [03] `03_vue_generale_cote_a_cote.png` | F-03, F-05 : schéma 2D minuscule, étiquettes 3D superposées, 3D calée en bas à gauche, grand vide à droite. |
| [02] `02_vue_generale_2d.png` | F-08 : titres de zone barrés, libellés tronqués ; DSW-2 identique à DSW-1 (F-01). |
| [07] `07_selection_dsw2_non_emule_2d.png` | F-01 : DSW-2 « Cible candidate », neuf uplinks de secours en évidence, rien ne dit « non émulé ». |
| [39] `39_selection_pos_b_non_emule.png` | F-01 : même cas pour une caisse non émulée. |
| [11] `11_diag_rejeu_fen2_panne.png` | Bon diagnostic, mais F-02, F-09 (« 1·3 »), F-10 (« score 1,0000 »). |
| [14] `14_diag_rejeu_entree_insuffisante.png` | Bon traitement du cas, mais vue côte à côte inutilisable (F-03). |
| [21] `21_1280x720_diag_panne_cote_a_cote.png` | Au format projecteur, les mesures indisponibles sont hors de l'écran ; le 2D est petit. |
| [22] `22_1024x768_cote_a_cote.png` | F-07 : boutons d'en-tête coupés. |
| [24] `24_mobile_390x844.png` | F-07 : panneau par-dessus la vue, inutilisable. |
| [30] / [31] | F-06 : quatre bulles dupliquées ; « SRV-EXTERN » coupé. |
| [33] / [34] | F-05, F-06 : bulles coupées, étiquettes du parking superposées. |
| [36] `36_parcours_camera_etape4_2d.png` | F-08 : tirets du trajet sur le texte des cartes. |
| [40] `40_direct_ouvert_depuis_fichier_sans_serveur.png` | F-13 : commande de dépannage incomplète. |
| [51] `51_clic_equipement_pendant_diagnostic_quitte_le_rejeu.png` | F-04 : un clic sur PC-SEC a fermé le rejeu ; plus d'alerte à l'écran. |

## 6. Audit 2D / 3D

**Vue bâtiment 3D [01][04][17][38][44].**
- *Points forts :* espaces reconnaissables, équipements bien situés (SW-SEC au poste de sécurité, baie de la salle
  serveurs). Le zoom sur une zone met en avant les étiquettes utiles. Les marques 1·2·3 sont visibles et cohérentes
  avec le 2D.
- *Défauts :*
  - en vue générale, les étiquettes se chevauchent (F-05) ;
  - les câbles d'uplink sont tracés en ligne droite au-dessus des murs ; dans un diagnostic, la cause n° 2 « câble
    UP1-SW-SEC » devient un grand trait orange en diagonale qui traverse le bâtiment [11]. On comprend le lien
    logique, pas le chemin physique ;
  - la vue « tous les câbles » est dense mais lisible [08].

**Vue réseau 2D [02][05][18].**
- *Points forts :* couches claires (Internet, bordure, cœur, accès, équipements), cadre « Local à IOT-GW (hors
  réseau) », couleur par zone. Le cadrage sur un diagnostic est excellent en 2D seul [18].
- *Défauts :* F-08 ; textes de 6 px en côte à côte (F-03).
- *Liens principaux et de secours :* bien distingués (trait plein ou tirets). Mais les **uplinks de secours sont
  dessinés comme réels** alors qu'ils ne sont pas émulés (F-01).

**Vue côte à côte [06][11][13].**
- La sélection et les marques sont synchronisées : 24/24 dans 7.1, et vérifié ici sur les quatre scénarios.
- Le 2D se cadre sur le voisinage.
- C'est la vue la plus convaincante quand il y a quelque chose à cadrer, et la plus faible sinon (F-03).

**Observé, non émulé, suspecté.**
- *Suspecté :* marques numérotées, couleur par rang. Clair.
- *Mesure indisponible dans la fenêtre :* gris en pointillés. Clair, mais sans légende à l'écran : la légende du bas
  ne parle que des câbles.
- *Non émulé :* **non représenté** (F-01, F-02).

## 7. Workflows

| Parcours utilisateur | Fluidité | Difficultés |
|---|---|---|
| Découverte : ouverture → zone → équipement → connexions → bascule 2D/3D | Bonne pour qui sait quoi chercher | Pas d'accueil ; recherche par identifiant seulement (F-11) ; « Aller à » réduit (F-15). |
| Usages métier | Très bonne une fois lancés | Trouvables seulement via la fiche du bon équipement (F-14) ; bulles coupées (F-06). La distinction illustratif / observé est bonne (bannières, mentions « observé » par point de capture). |
| Diagnostic en rejeu | Bonne | Scénarios aux titres techniques (« Cible jamais vue à l'entraînement (test B) ») ; F-04 ; F-09 ; F-10. |
| Diagnostic en direct | Correcte techniquement, lourde en démo | Deux terminaux ; commandes longues (`--vm`, `--cle` à chaque appel sauf variables d'environnement) ; 3 à 4 s par commande ; avertissements scikit-learn qui remplissent la console ; 44 s d'attente sans compte à rebours ni étapes ; aucune trace à l'écran de l'action de l'opérateur (« panne injectée à 18:09:19 ») : on ne voit pas le délai de détection. |

## 8. Fiabilité

| Constat | Gravité | Commentaire |
|---|---|---|
| `InconsistentVersionWarning` : les estimateurs ont été sérialisés avec scikit-learn 1.9.0, l'environnement `cenv` a la 1.9.1. | **à traiter avant soutenance** (sans toucher au modèle) | `test_diagnostic_6_4` reproduit les 609 prédictions de 6.3 et passe : pas d'écart constaté aujourd'hui. Il faut figer la version de l'environnement (1.9.0) plutôt que re-sérialiser le modèle. |
| F-04 : le clic quitte le diagnostic | élevée en démo | Il suffit d'un geste naturel. |
| F-12 : l'URL ne quitte pas le mode | moyenne | |
| Le serveur de prévisualisation a été arrêté par l'application hôte au bout de 34 min (début de séance) | sans rapport avec le projet | Pour la soutenance, lancer le serveur dans un vrai terminal. |
| `.claude/launch.json` non suivi, chemins absolus | faible | Le README donne les commandes portables. |
| Direct : un seul processus pour tout ; un arrêt est détecté par le navigateur en 5 s | bon | |
| VM après `arreter` : 0 espace de noms, 0 pont | bon | |
| Aucune erreur dans la console du navigateur sur les 45 captures | bon | |

## 9. Notes sur 10

| Axe | Note | Justification |
|---|---|---|
| Design | **6,5** | Bâtiment 3D soigné, palette sobre, en-tête clair, typographie lisible à 1600 px. Mais chevauchements (F-05), bulles coupées (F-06), schéma 2D dense et tronqué (F-08), beaucoup d'espace perdu en côte à côte. |
| Ergonomie | **5,5** | Raccourcis cohérents (1/2/3, D, L, V, C, Échap), état dans l'URL. Mais clic qui quitte le diagnostic (F-04), recherche stricte (F-11), usages cachés (F-14), en-tête cassé sous 1280 px (F-07). |
| Visualisation 2D | **6** | Structure en couches juste, cadrage de diagnostic excellent en 2D seul. Illisible en vue générale côte à côte (F-03), titres barrés, textes tronqués (F-08). |
| Visualisation 3D | **7** | Localisation immédiate, zones identifiables, marques bien visibles. Étiquettes superposées en vue générale, uplinks en diagonale au-dessus des murs. |
| Navigation | **6** | Trois vues et une sélection partagée bien synchronisées, URL rejouable. « Aller à » réduit, F-12, pas d'accueil, sorties de mode implicites. |
| Clarté du diagnostic | **7,5** | Bien au-dessus de la moyenne : statuts explicites, Top-3, paire, mesures indisponibles, vérité séparée, mention « pas des probabilités ». Pénalisé par « score 1,0000 » (F-10), « 1·3 » (F-09) et l'absence du hors-périmètre (F-02). |
| Workflow de démonstration | **5,5** | Le script 7.3 fonctionne (vérifié). Mais deux terminaux, commandes longues, avertissements, attente non expliquée ; l'action de l'opérateur n'apparaît pas à l'écran. |
| Fiabilité | **7,5** | 318 tests au vert, états du flux rigoureux, VM propre après arrêt, aucune erreur JS. Version de scikit-learn non figée, F-04, F-12. |
| Maturité générale | **6,5** | Prototype de recherche abouti et traçable ; pas encore un produit de supervision qu'un inconnu prend en main seul. |

## 10. Améliorations proposées et plan d'évolution

Détail, priorité, valeur, effort et risque : [`PROPOSITIONS.md`](PROPOSITIONS.md). Dans l'ordre :

1. **P0, avant toute démo :**
   - marquer le périmètre émulé ;
   - empêcher la sortie silencieuse du diagnostic ;
   - figer scikit-learn 1.9.0 ;
   - lisibilité du côte à côte.
2. **P1 :**
   - un mode présentation ;
   - les commandes de l'opérateur dans l'interface (orchestration seulement) ;
   - un journal des événements ;
   - les usages réels accessibles depuis la barre.
3. **P2 :**
   - finitions 2D/3D ;
   - recherche par nom ;
   - mise en page en dessous de 1280 px ;
   - accessibilité.

## 11. Éléments scientifiques qui doivent rester inchangés

- Modèle `enterprise-6.3` gelé en `8fa3958`, manifeste `3ef5269e…`. Pipeline : régression logistique puis forêt
  de 200 arbres.
- Seuil de détection **0,001641**.
- Contrat d'entrée et de sortie `smartmall-diagnostic/1` (`diagnostic_6_4.schema.json`) et ses statuts
  (`entree_insuffisante`, `entree_invalide`).
- Données d'entraînement et de test A/B, et résultats de 6.3 (rappel, Top-1, Top-3).
- Les **14 paires indiscernables** et la règle du groupe accepté.
- Séparation de la vérité terrain : route `/api/verite` à part, refus des champs de vérité par `diagnose()`,
  `marks()` / `frame()` sans argument de vérité.
- Contrôles d'intégrité : manifeste SHA-256, tests de reproduction des 609 prédictions, `build_recorded_*.py --check`.
- Règles de fraîcheur du direct : un écran n'est « À JOUR » qu'avec une nouvelle fenêtre valide, et la fenêtre
  manquante est signalée.
- Fenêtres de 16 s du collecteur, et paramètres de la campagne.

Toute proposition de `PROPOSITIONS.md` dit si elle touche la **présentation**, l'**orchestration** ou si elle
pourrait toucher la **validité scientifique**. Aucune proposition retenue n'est de cette dernière catégorie.
