# Propositions d'amélioration du Digital Twin

Ces propositions découlent des défauts F-01 à F-17 de `AUDIT_DIGITAL_TWIN.md`. **Aucune n'est implémentée.** Leur
périmètre reste à décider ensemble.

## Nature de chaque changement

| Code | Nature | Ce qui est touché |
|---|---|---|
| **PRÉS** | Présentation | HTML, CSS, rendu SVG et textes de l'interface. Ne change aucune entrée ni sortie du modèle. |
| **ORCH** | Orchestration | Scripts de lancement, routes du serveur local, commandes d'opérateur, environnement. Ne change pas ce qui entre dans `diagnose()`. |
| **SCI** | Validité scientifique possible | Entrées du modèle, seuil, modèles, données, paires, vérité terrain. **Aucune proposition retenue n'est dans cette catégorie.** |

**Échelles :**
- *Valeur* (pour la soutenance et l'usage) : ★ à ★★★.
- *Effort* : S (≤ ½ j), M (1–2 j), L (3 j et plus).
- *Risque* : risque de régression ou de mauvaise interprétation.

## P0 : avant toute démonstration

| N° | Proposition | Défauts | Nature | Valeur | Effort | Risque |
|---|---|---|---|---|---|---|
| P0-1 | **Marquer le périmètre émulé** (voir le détail ci-dessous). | F-01, F-02 | PRÉS | ★★★ | M | faible, si la liste vient de la doc (voir ci-dessous) |
| P0-2 | **Ne plus quitter le diagnostic sur un clic.** En rejeu ou en direct, un clic sur un équipement ouvre sa fiche sous le panneau de diagnostic, sans fermer le mode. On ne sort qu'avec ✕, Échap ou D/L. | F-04 | PRÉS | ★★★ | S | faible ; les tests de `liveFresh()` et `marks()` ne sont pas touchés |
| P0-3 | **Figer `scikit-learn==1.9.0`** dans l'environnement de démo, ainsi que `pyproject.toml` ou un fichier d'environnement, puis vérifier que l'avertissement disparaît. Ne **pas** re-sérialiser le modèle. | fiabilité | ORCH | ★★★ | S | nul pour le modèle ; vérifier avec `test_diagnostic_6_4` |
| P0-4 | **Lisibilité du côte à côte en vue générale :** cadrer le 2D sur la partie utile (cœur et accès), ou basculer en 3D seul tant que rien n'est sélectionné. Taille minimale de texte de 11 px. | F-03 | PRÉS | ★★★ | S–M | faible |
| P0-5 | **Expliquer « 1·3 »** dans une légende du diagnostic (« même équipement cité aux rangs 1 et 3 »). **Reformuler le score de détection :** « au-dessus du seuil (score du détecteur, pas une probabilité) », en reprenant le texte `nature_du_score` du contrat. | F-09, F-10 | PRÉS | ★★ | S | nul ; texte seulement |

**Détail de P0-1, marquer le périmètre émulé :**
- dans `inventory.js`, ajouter un attribut `emule: true/false` pour chaque équipement et chaque lien, tiré de
  `HEALTHY_OPERATION_TRIAL_INTEGRATED.md` § « Périmètre réellement émulé » ;
- dans les deux vues, dessiner les éléments non émulés avec un style « conception seulement » (contour clair et
  mention dédiée) ;
- dans la fiche, afficher une ligne « Émulé dans la VM : oui / non, non observé » ;
- pendant un diagnostic, les distinguer à la fois des « non suspectés » et des « mesures indisponibles », et ajouter
  une légende ;
- utiliser un attribut d'**inventaire** : il ne doit en aucun cas être lu par `marks()`.

**Détail de P0-1, risque :** faible si la liste vient de la doc. Il faut un test JS qui compare cette liste au
périmètre de l'essai intégré.

## P1 : soutenance fluide

| N° | Proposition | Défauts | Nature | Valeur | Effort | Risque |
|---|---|---|---|---|---|---|
| P1-1 | **Mode présentation** : un bandeau de chapitres « 1 Infrastructure · 2 Usages réels · 3 Incident en rejeu · 4 Direct ». | F-14, workflow | PRÉS | ★★★ | M | faible ; il réutilise les fonctions existantes (`startRoute`, `startRecorded`, `openDiag`, `openLive`) |
| P1-2 | **Commandes d'opérateur dans l'interface** : un tiroir « Régie », visible seulement si le serveur a été lancé avec `--regie`, avec les boutons Panne SW-SEC / Rétablir / Suspendre / Reprendre. Ils appellent la même fonction `command()` que la CLI. | workflow | ORCH | ★★★ | M | moyen (voir ci-dessous) |
| P1-3 | **Journal d'événements horodaté** dans le panneau direct : ce qui arrive au flux et le délai mesuré. | workflow | PRÉS (+ ORCH pour les actions) | ★★ | S–M | faible ; les actions d'opérateur restent hors du diagnostic |
| P1-4 | **Attente expliquée au démarrage** : étapes et durée habituelle. | workflow | PRÉS + ORCH | ★★ | S | faible |
| P1-5 | **Un seul lanceur de démo** (voir ci-dessous). | workflow, F-13 | ORCH | ★★ | S | faible |
| P1-6 | **Bulles d'usage** placées dans la vue, sans être coupées. En côte à côte, ne pas dupliquer les quatre bulles : statuts en 3D, passages en 2D. | F-06 | PRÉS | ★★ | M | faible |
| P1-7 | **Noms de scénarios de rejeu pour un public** : « Switch éteint », « Caisse ou câble ? », « Mesures manquantes », « Panne inconnue du modèle ». Garder les titres techniques en infobulle. | workflow | PRÉS | ★ | S | nul |

**Détail de P1-1, mode présentation :**
- chaque chapitre plein écran, avec un seul panneau et une phrase de contexte ;
- touches PageSuivante et PagePrécédente ;
- l'URL rejouable reste disponible.

**Détail de P1-2, commandes dans l'interface :**
- le tiroir doit afficher clairement « action d'opérateur : injectée dans la VM, jamais lue par le diagnostic » ;
- risque moyen : il faut garantir que l'action ne passe jamais dans la fenêtre ni dans le surlignage. La séparation
  existe déjà côté serveur, il faut la conserver et la tester.

**Détail de P1-3, journal d'événements :**
- exemples d'entrées : « 18:09:19 panne injectée (opérateur) », « 18:09:39 alerte, SW-SEC éteint en tête ».
- le délai mesuré entre l'action et l'alerte devient visible, ce qui est l'argument clé de 7.3.

**Détail de P1-4, attente expliquée au démarrage :**
- afficher les étapes : copie des scripts → topologie → première fenêtre (≈ 45 s), avec une barre ;
- le serveur connaît déjà ces étapes et les écrit dans sa console.

**Détail de P1-5, un seul lanceur de démo :**
- un script PowerShell `demo.ps1` qui fixe `SMARTMALL_VM` et `SMARTMALL_VM_CLE`, lance le serveur, ouvre le
  navigateur à la bonne adresse et filtre les avertissements ;
- corriger la commande proposée par la carte « Serveur direct non joint ».

## P2 : finitions

| N° | Proposition | Défauts | Nature | Valeur | Effort | Risque |
|---|---|---|---|---|---|---|
| P2-1 | Placement des étiquettes 3D sans chevauchement : décalage par collision, ou étiquettes de zone seulement quand on n'a pas zoomé. | F-05 | PRÉS | ★★ | M | faible |
| P2-2 | Schéma 2D : titres de zone au-dessus des liens, libellés sur deux lignes au lieu de « … », trajets tracés sous le texte des cartes. | F-08 | PRÉS | ★★ | S–M | faible |
| P2-3 | Recherche par identifiant **ou par nom**, avec suggestions et un message « aucun résultat ». | F-11 | PRÉS | ★ | S | nul |
| P2-4 | Faire suivre l'URL : retirer `diag` ou `direct` doit quitter le mode. | F-12 | PRÉS | ★ | S | faible |
| P2-5 | En-tête repliable sous 1280 px, panneau latéral en tiroir sous 900 px. | F-07 | PRÉS | ★ | M | faible |
| P2-6 | Accessibilité : `aria-label` des boutons = texte visible, raccourci dans `aria-keyshortcuts` ; contraste des textes estompés. | F-16 | PRÉS | ★ | S | nul |
| P2-7 | `fitBar()` : afficher les boutons de zone quand ils tiennent (1920 px), comme le dit la doc ; sinon mettre la doc à jour. | F-15 | PRÉS | ★ | S | nul |
| P2-8 | Historique du direct sur une ligne défilante, avec les 14 dernières fenêtres. | F-17 | PRÉS | ★ | S | nul |
| P2-9 | Uplinks 3D : tracé qui suit les couloirs (ou en hauteur, au-dessus du toit), pour ne plus traverser les murs. | 3D | PRÉS | ★ | M | faible |
| P2-10 | Découper `app.js` en modules (exploration, usages, diagnostic, direct), avec une sortie de mode centralisée. | architecture | PRÉS | ★★ (maintenance) | M | moyen : à faire avec les tests JS et une série de captures de référence |

## Propositions écartées, car elles toucheraient la validité scientifique

| Idée | Pourquoi l'écarter |
|---|---|
| Afficher les scores en pourcentage ou les normaliser à 100 % | Ce ne sont pas des probabilités calibrées. Ce serait une contre-vérité. |
| Retenir ou valider l'alerte sur deux fenêtres pour éviter la « première cause fausse » | Cela change la règle de détection, et donc les délais mesurés en 7.3. |
| Ajouter les commandes d'opérateur ou l'état de la VM en entrée du modèle, pour accélérer la localisation | Ce serait une fuite de vérité terrain. |
| Colorer en vert les équipements non cités | Cela suggère qu'ils sont sains, ce qui est précisément le défaut F-02. |
| Ré-entraîner ou re-sérialiser le modèle pour supprimer l'avertissement de scikit-learn | Il faut figer l'environnement (P0-3), pas toucher au modèle. |

## Plan d'évolution proposé

| Lot | Contenu | Durée indicative | Critère de fin |
|---|---|---|---|
| **Lot 1, sûreté de la démo** | P0-1 à P0-5 | 2 à 3 j | Nouvelle série de captures. Tests JS ajoutés : périmètre émulé conforme à la doc, clic pendant le diagnostic sans sortie. Les 274 + 44 tests passent toujours. |
| **Lot 2, soutenance** | P1-1 à P1-7 | 4 à 5 j | Démo 7.3 rejouée **depuis l'interface seule**, deux fois, avec les délais affichés par le journal. Repli rejeu vérifié VM éteinte. |
| **Lot 3, finitions** | P2-1 à P2-10 selon le temps | 3 à 5 j | Captures 1280 × 720 et 1920 × 1080 sans texte tronqué ni chevauchement. |

**À chaque lot :**
- relancer les tests de reproduction (`test_diagnostic_6_4`, `test_replay_7_1`, `test_live_7_2`) ;
- vérifier dans le code que `marks()`, `frame()` et la route `/api/diagnostic` n'ont reçu aucun nouvel argument ;
- refaire les captures de référence de `screenshots/` pour comparer.
