# DT-03 — UI/UX et visualisation du jumeau numérique

Refonte de l'interface du viewer `viewer/enterprise/` à partir des constats de l'audit DT-01. La chaîne de diagnostic n'a pas été touchée : modèles, artefacts, seuil, données, partitions, entrées du modèle, les 14 paires, les prédictions de référence, le contrat, les règles de fraîcheur et la séparation vérité terrain / inférence sont identiques à la version auditée (tag `dt01-audited`).

## 1. Ce qui a changé

### Structure générale
- **Scène d'abord.** La 3D ou la 2D occupe tout l'écran. Il n'y a plus de barre latérale permanente.
- **En-tête minimal :** marque, recherche, pastille du mode actif (rejeu, direct, essai, trajet), aide (`?`) et espace technique.
- **Contrôles de vue flottants :** 3D / 2D / Combinée, zoom, recentrer, toutes les connexions, légende et « Aller à » (zones).
- **Dock flottant :** Infrastructure, Services, Diagnostic IA (direct), Rejeu. Chaque bouton ouvre une fonction qui existe déjà. Aucun bouton n'est inactif ni fictif.
- **Panneaux contextuels à droite**, qu'on peut fermer et rouvrir depuis le dock :
  - le panneau de contexte (diagnostic, essai, trajet, infrastructure, services) ;
  - la fiche d'équipement.
- **Système visuel :** un seul accent (`#2563eb`), des couleurs de rang (1, 2, 3), des panneaux translucides, une typographie Inter et une police mono pour les identifiants.

### Périmètre émulé (F-01, F-02)
- `scripts/build_perimeter_dt03.py` génère `viewer/enterprise/perimeter.js` à partir des sources techniques réelles :
  - les namespaces `IT.NS`, les bridges OVS `IT.BR` et les câbles `IT.VETH` de `scripts/enterprise_integrated_trial.py` ;
  - les objets locaux de `scripts/enterprise_parking_trial.py`.
- Résultat : 19 équipements et 3 objets IoT émulés, 21 liens émulés. GUEST-1 et STAFF-1 existent dans la VM mais pas dans l'inventaire ; ils sont listés à part.
- L'option `--check` refuse un fichier périmé.
- **Affichage dans les deux vues :**
  - les éléments « conception seulement » sont estompés en 3D, en pointillés en 2D, et leurs liens sont atténués ;
  - la fiche d'équipement porte l'étiquette « Émulé dans la VM » ou « Conception seulement » ;
  - la légende et l'onglet Périmètre de l'espace technique expliquent la règle.
- **Le périmètre reste une information de présentation.** Le diagnostic ne le lit jamais : une cible « conception seulement » désignée par le modèle est marquée exactement comme les autres. Un test le vérifie.

### Panneau Diagnostic IA en trois niveaux
1. **Exploitation, visible par défaut :**
   - l'état, présenté comme une carte :
     - « Aucune panne détectée » ;
     - « Incident détecté » ;
     - « Diagnostic impossible : mesures insuffisantes » (état distinct, jamais « pas de panne ») ;
     - « Dernier état connu… » quand le flux est périmé ou interrompu ;
   - la fenêtre et sa fraîcheur ;
   - les hypothèses de panne en phrases, avec la cible et la famille.
   - Une paire indiscernable est présentée comme une alternative : « L'une ou l'autre, pas les deux à la fois ». Le marquage « 1·3 » est expliqué dans le panneau (F-09).
2. **À la demande** (sections repliables, dont l'état est conservé quand le panneau direct se redessine chaque seconde) :
   - scores du modèle, bruts, ni normalisés ni convertis en pourcentage (F-10) ;
   - mesures indisponibles ;
   - historique des fenêtres en direct.
3. **Espace technique, à part** (icône fiole ou touche V) :
   - onglet Modèle : version et empreintes du modèle, seuil, tests A/B ;
   - onglet Fenêtre : horodatages et délais ;
   - onglet Vérité terrain : chargée sur sa propre route, et seulement dans cet onglet ;
   - onglet Périmètre.

Un équipement non marqué n'est jamais présenté comme sain. Sa fiche dit « Non cité par le modèle dans cette fenêtre (ce n'est pas une preuve de bon fonctionnement) », « Mesures indisponibles » ou, hors périmètre émulé, « aucune mesure, état inconnu ». La marque du modèle passe toujours avant l'étiquette de périmètre.

### Interactions (F-04, F-11, F-12)
- **Sélection pendant un diagnostic :** cliquer un équipement pendant un diagnostic ouvre sa fiche sous le panneau. Le diagnostic, ses marques et le flux direct sont conservés (F-04). La vue 3D n'est pas recadrée.
- **Fermer et replier :** « Réduire » replie le panneau sans arrêter le flux direct. Seuls ✕ et la pastille quittent le mode.
- **Recherche (F-11) :** elle porte sur l'identifiant, le nom et la fonction, sans tenir compte des accents. On s'y déplace au clavier. Sans résultat, elle affiche « Aucun équipement ni lien ne correspond ».
- **Adresse (F-12) :** une adresse sans `diag` ni `direct` quitte le diagnostic.
- **Clavier :** Échap ferme dans l'ordre fenêtre, sélection, panneau, puis vue générale. Les autres raccourcis : 1/2/3, C, D, L, V, ←/→, Espace et ?.

### Lisibilité 3D et 2D (F-03, F-05, F-06, F-08)
- **Étiquettes 3D :**
  - les zones sont des pastilles hiérarchisées ;
  - un « déclutter » masque les étiquettes qui se chevauchent ;
  - la sélection et les cibles du diagnostic gardent toujours leur étiquette.
- **2D :**
  - cartes plus grandes ;
  - sous-titres sur deux lignes plutôt que tronqués ;
  - titres de zone au-dessus des liens, avec un halo.
- **Échelle minimale de lecture en 2D :** quand le volet est étroit (vue combinée, 1280 px), la 2D montre le cœur et l'accès à une taille lisible plutôt que tout le réseau en minuscule. Le reste est accessible par déplacement ou zoom.
- **Séparateur combiné :** il est réglable entre 25 et 75 %.

### Scénarios de rejeu
| id | Nom affiché |
|---|---|
| `parcours` | Défaillance du switch de sécurité |
| `paire` | Caisse ou liaison d'accès |
| `insuffisante` | Mesures insuffisantes |
| `cible_reservee` | Panne du service Web sur une cible inédite |

### Services
Le panneau Services regroupe les usages métier, chacun avec sa nature affichée :
- « Trajet prévu » et « Simulation » : illustratifs ;
- « Essai enregistré » : rejeu d'un essai réel de la VM avec ses preuves.

Les usages concernés : Paiement (trajet, essai, simulation), Vidéosurveillance (trajet, essai), Parking (trajet, essai).

## 2. Défauts DT-01 traités

| Défaut | Statut |
|---|---|
| F-01/F-02 périmètre émulé non distingué | corrigé, sources techniques réelles |
| F-03 2D minuscule en vue combinée | corrigé (échelle minimale, séparateur) |
| F-04 un clic quitte le diagnostic | corrigé, testé |
| F-05 étiquettes 3D superposées | corrigé (pastilles et déclutter) |
| F-06 bulles tronquées ou dupliquées | corrigé pour les étiquettes de cibles |
| F-07 en-tête qui déborde sous 1280 px | corrigé (vérifié à 1024 et 390 px) |
| F-08 titres 2D barrés et libellés tronqués | corrigé |
| F-09 « 1·3 » non expliqué | corrigé |
| F-10 « score 1,0000 » lu comme une certitude | scores au niveau 2 seulement, bruts |
| F-11 recherche par identifiant seulement | corrigé |
| F-12 l'adresse ne quitte pas le mode | corrigé, testé |
| F-13 commande serveur incomplète | corrigé dans l'aide du panneau direct |
| F-14 usages cachés | panneau Services |
| F-16 noms accessibles | boutons et régions nommés (aria) |
| F-17 bande d'historique qui passe à la ligne | historique en pastilles, au niveau 2 |
| F-15 fitBar | sans objet (barre supprimée) |

## 3. Vérifications

**Tests :**
- Python : 277 tests OK (1 ignoré), dont la reproduction des 609 prédictions (`tests/test_diagnostic_6_4.py`), l'intégrité des artefacts, la non-régression du rejeu 7.1 et du direct 7.2, et la séparation de la vérité terrain.
- JavaScript : 52 tests OK.
- Nouveaux tests :
  - `tests/test_perimeter_dt03.py` : fichier à jour ; chaque élément émulé est bien construit par la VM ; le diagnostic et ses serveurs ne lisent pas le périmètre ;
  - `tests/js/enterprise_dt03.test.js` : périmètre dans l'inventaire ; marques indépendantes du périmètre ; noms de scénarios ; sélection pendant un diagnostic ; repli sans arrêt du flux ; sortie par l'adresse ; scores jamais en pourcentage ; vérité terrain réservée à l'espace technique ; recherche.

**Navigateur réel :** Edge sans interface (CDP), plus le panneau navigateur intégré. Aucune erreur console sur l'ensemble des captures.

**Tailles d'écran :** 1920×1080, 1600×900, 1280×720, 1024×768, ainsi que 390×844 hors exigence.

**Mode direct sur la VM**, le 13/12/2026 :
- première fenêtre en environ 40 s ;
- panne SW-SEC injectée depuis le terminal opérateur : alerte avec SW-SEC au rang 1 environ 25 s après ;
- rétablissement ;
- suspension : état « Flux interrompu », avec le dernier état connu grisé ;
- reprise, puis arrêt.
- La VM a été laissée propre : aucun collecteur, aucun namespace, aucun bridge.
- La fenêtre de transition qui suit le rétablissement (n° 7) a donné une alerte sur DSW-1. C'est la sortie réelle du modèle, affichée telle quelle (capture `10f`).

**Fichiers figés inchangés :** `git diff dt01-audited` est vide pour `models/`, `data/`, `scripts/diagnostic_6_4.py`, les serveurs 7.1/7.2 et le collecteur VM.

## 4. Captures (`screenshots/`)
- **01–03 :** vues générales 3D, 2D et combinée.
- **04 et 04b :** équipement sélectionné, émulé (SW-SEC) et conception seulement (DSW-2).
- **05 :** diagnostic sans alerte.
- **06, 06b, 06c :** panne SW-SEC ; scores et mesures ouverts ; équipement ouvert pendant le diagnostic.
- **07 :** causes indiscernables (POS-A ou ACC-POS-A).
- **08 et 08b :** entrée insuffisante ; cible inédite (test B).
- **09, 09b–d :** vidéosurveillance (essai enregistré) ; paiement simulé ; panneau Services ; preuve d'essai.
- **10, 10b–f :** direct sur la VM : à jour, alerte, panneau replié avec le flux actif, flux interrompu.
- **11 et 12 :** espace technique, onglets vérité terrain et périmètre.
- **13 et 13b :** recherche par nom ; recherche sans résultat.
- **14 et 15 :** infrastructure avec la légende ; trajet prévu de la caméra.
- **20–25 :** contrôles de tailles d'écran.

## 5. Commits
- `c9b16ec` DT-03 : nouvelle interface, périmètre émulé, panneau à trois niveaux, tests.
- Commit suivant : ajustement de l'en-tête à largeur téléphone, ce dossier et ses captures.
- Tag de retour à la version auditée : `dt01-audited`.

## 6. Limites et décisions
- **Noms de scénarios :** comme demandé, ils décrivent la situation rejouée, donc la panne injectée. C'est un choix de présentation du rejeu ; le modèle ne les reçoit pas.
- **Avertissement scikit-learn :** l'avertissement `InconsistentVersionWarning` (modèle sérialisé en 1.9.0, environnement en 1.9.1) demeure. Fixer la version à 1.9.0 reste à faire hors interface. Le modèle n'a pas été resérialisé.
- **Vue combinée étroite :** sous 1280 px, la 2D de la vue combinée ne montre pas tout le réseau d'un coup. C'est volontaire, pour garder les identifiants lisibles.
- **Largeur téléphone :** elle reste un dépannage. Le panneau couvre la scène et les outils de zoom sont masqués.
- **Hors DT-03, renvoyé à DT-04 :** commandes opérateur depuis l'interface, régie, lanceur unifié, journal d'événements, mode présentation. Aucun bouton de ce type n'a été ajouté.
