# DT-06 : assurance qualité finale, fiabilité et finitions

Dernière phase avant la validation du produit. Le travail part du tag `dt05-approved` (3a44e81). Aucune partie de la chaîne scientifique figée n'a changé :
- données, partitions, modèles de détection et de localisation ;
- seuil 0,001641, 77 causes candidates, 14 paires indiscernables ;
- empreintes, contrat de diagnostic, règles de fraîcheur.

`git diff dt05-approved` et `git diff dt04-approved` sont vides sur `data/results`, `data/datasets`, `data/catalog` et le code figé du manifeste.

## A. Alertes persistantes en direct

Analyse complète, avec la séparation entre faits et hypothèses : [`LIVE_RELIABILITY_ANALYSIS.md`](LIVE_RELIABILITY_ANALYSIS.md).

- **Cause démontrée : la caméra émulée CAM-ENTREE s'arrêtait après 4 000 images.** Cette limite a été conçue pour les essais de campagne, qui durent environ une minute. Le collecteur continu la réutilisait.
  - Le flux vidéo s'arrêtait réellement, et le modèle le détectait.
  - Sa première hypothèse était la panne du catalogue qui décrit exactement ce mécanisme.
  - Le défaut a été reproduit sur une session de référence de 2 h 10 sans injection : arrêt de la caméra à 22:53:52, puis 364 fenêtres en alerte sur 364.
- **Correction minimale, limitée au direct**, dans `scripts/enterprise_campaign.py` : `camera_images(live)` donne 4 000 en campagne (protocole inchangé) et 10 000 000 en direct.
  - Test : `tests/test_live_camera_dt06.py`. Vérification sur la VM : section E.
- **Alertes isolées marginales** (score de 1 à 3 fois le seuil, tous les services observés en bon état) :
  - elles arrivent par salves toutes les 9,5 minutes environ, en même temps qu'une baisse du trafic sur le port d'IOT-GW ;
  - le direct présente un écart de distribution par rapport à l'entraînement ;
  - **c'est une limite documentée du modèle.** Le seuil n'a pas été relevé ; aucun filtre et aucun réentraînement n'ont été ajoutés.
- **Outils en lecture seule** :
  - `scripts/analyse_live_dt06.py` rejoue les fenêtres archivées dans le même `Diagnostician` et calcule les contributions de chaque variable ;
  - `scripts/controle_session_dt06.py` contrôle la VM indépendamment pendant une session ;
  - `scripts/cycles_dt06.py` déroule une session d'opérateur scriptée, par le même chemin que la régie.

## B. Environnement et fiabilité de session

- **Environnement des artefacts figés** :
  - `requirements-models.txt` fixe Python 3.13.2, numpy 2.2.3, scikit-learn 1.9.0 et joblib 1.5.3, les versions du manifeste.
  - L'environnement `.venv` du projet les fournit, et le lanceur le prend par défaut.
  - Le lanceur compare les versions à celles du manifeste et signale tout écart au lieu de le cacher.
  - Les artefacts se chargent avec les avertissements traités comme des erreurs ; aucun avertissement de version n'apparaît.
  - Aucune resérialisation. Les 609 prédictions de référence sont reproduites (suite Python).
- **Session** : démarrage à froid, préparation qui redéploie les scripts sur la VM, lecture de la session précédente (`Sessions précédentes`), rattachement à un collecteur déjà en marche, suspension et reprise, arrêt propre.
  - Résultats : section E.

## C. Cohérence des états affichés

- **Cibles du modèle** : `viewer/enterprise/model_targets.js` est généré depuis le manifeste 6.3 par `scripts/build_model_targets.py`. Il reprend la correspondance des serveurs (`_Knowledge.describe`) ; aucune liste n'est saisie à la main. Mode `--check`.
  - 77 causes portent sur 34 éléments, tous émulés.
  - Aucun élément « conception seulement » n'est une cible. PC-IT n'en est pas une.
- **Fiches** : la ligne « Diagnostic » d'un équipement ou d'un lien distingue :
  - « Cible du modèle · N causes candidates » ;
  - « Visé par aucune cause candidate du modèle » ;
  - « Conception seulement · visé par aucune cause candidate » ;
  - « Hors cibles (Internet simulé) » ;
  - « Objet local à IOT-GW ».
- **Pendant un diagnostic** : un élément hors cibles est « Hors causes candidates · non classé par le modèle ». Un élément ciblé et non classé reste « Non suspecté · État non confirmé ». « Non suspecté » n'est jamais présenté comme « sain ».
- **Inventaire** : `candidate` garde son sens d'inventaire du catalogue (77 éléments). Un commentaire le distingue des cibles du modèle.
- **Note 2.5 de la présentation** : « Les 77 causes candidates du modèle figé visent 34 éléments, tous émulés ».
- **Tests** : `tests/js/enterprise_dt06.test.js` et `tests/test_model_targets_dt06.py`.

## D. Audit visuel

Résolutions 1920×1080, 1600×900, 1280×720 et 1024×768 ; vues 3D, 2D et combinée ; fiche ; trois services ; rejeu ; carte ; direct. Captures dans [`screenshots/`](screenshots/).

Défauts démontrés et corrigés, sans refonte :

| Défaut | Correction |
|---|---|
| Des étiquettes d'équipements et de zones passaient sous les badges de rang du diagnostic et sous les bulles des essais enregistrés (par exemple « Poste de sécurité » sous le badge 1·3 à 1024 px, « SW-SEC/IOT-GW » sous les bulles du parking) | Les étiquettes cèdent la place aux badges et aux bulles, recalculé quand les bulles changent (`mall3d.js`, `declutter`) |
| Vue combinée à 1024 px : les titres de zones de la 2D compacte se chevauchaient (« Administratio », « Salle serveu ») | En mode compact, un titre ne dépasse plus sa colonne (`style.css`) |
| Carte de la présentation à 1280×720 et 1024×768 : la fin des services et les boutons « Reprendre » et « Fenêtre présentateur » demandaient de faire défiler | Sur un écran court, services sur trois colonnes et marges réduites : la carte tient entière sans défilement aux trois tailles mesurées |

Le reste est conservé tel quel : canvas d'abord, thème clair, dock et panneaux flottants, pas de barre latérale permanente.

## E. Validation en conditions réelles

Détail : [`LIVE_RELIABILITY_ANALYSIS.md`](LIVE_RELIABILITY_ANALYSIS.md), §3 et §6. Données : `session_longue/` et `cycles/`.

**Session de référence, collecteur non corrigé** (2 h 10, sans injection) :
- 489 fenêtres attendues, 489 reçues ;
- défaut de la caméra reproduit.

**Session corrigée** (57 min) :
- **Observation sans injection** :
  - 45 min, puis 186 fenêtres hors panne au total ;
  - la caméra dépasse 4 000 images ;
  - 6 alertes marginales, sans service en échec.
- **Trois cycles SW-SEC réels** :
  - première alerte en 7,2, 14,0 et 14,5 s ;
  - SW-SEC au rang 1 en 23,2, 30,1 et 30,6 s ;
  - fenêtre sans alerte 29,5 à 30,7 s après le rétablissement ;
  - hypothèses transitoires conservées.
- **Suspension et reprise** : vérifiées.
- **Rattachement** d'un serveur relancé au collecteur en marche : vérifié.
- **Arrêt propre** : VM vide.

**Répétition des 53 séquences** :
- toutes atteintes avec « Suivant » sur le serveur de rejeu, sans erreur ;
- requêtes de la page : lectures, plus `POST /api/diagnostic`, la fenêtre enregistrée envoyée au modèle par le rejeu ;
- chapitre 5 sur le vrai serveur en direct : seule requête non-GET, `POST /api/direct/affiche` (heure d'affichage d'une fenêtre, mesure de délai) ;
- **aucune navigation n'envoie d'action d'opérateur** ;
- le plein écran a été vérifié en DT-05 dans Edge fenêtré.

**Régression** (environnement `.venv` aux versions du manifeste) :

| Vérification | Résultat |
|---|---|
| Suite Python (dont 609 prédictions de référence, 14 paires, empreintes, absence de fuite de la vérité terrain) | 305 tests, OK (1 ignoré, comme en DT-05), aucun avertissement de version |
| Suite JS | 82/82 |
| Documents de présentation, cibles du modèle, données des essais enregistrés (`--check`) | à jour |
| Chaîne figée par rapport à `dt05-approved` et `dt04-approved` | aucune différence |

**Différences avec DT-05** :
- correction de la caméra en direct ;
- cibles du modèle générées depuis le manifeste ;
- environnement fixé ;
- trois corrections d'affichage ;
- README.
- Aucun changement du modèle, du seuil, des données ou du contrat.

## F. Publication

- **README principal** : installation (`.venv`, `requirements-models.txt`, `smartmall.local.json`), lancement, usage, présentation, vérifications, arrêt, historique des phases.
- **Ce qui n'est pas commité** : les archives brutes de la VM (`*.tgz`). Elles restent hors Git ; leurs empreintes sont dans `SHA256SUMS`.
- **Ce qui est conservé** : les preuves expérimentales et les rapports des phases précédentes.
