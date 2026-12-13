# DT-04 — Workflows fonctionnels

Le viewer a désormais un lanceur unique, des états de session reliés à des événements réels, une régie opérateur, une chronologie avec des délais mesurés, un rejeu navigable avec un mode à l'aveugle, et une gestion des erreurs et des reprises.

La chaîne de diagnostic n'a pas changé : modèles, artefacts, seuil, données, 609 prédictions, 14 paires, entrées et sorties du modèle, longueur de fenêtre, contrat 6.4, règles de fraîcheur et séparation vérité terrain / inférence sont identiques à la version DT-03 (tag `dt03-approved`). Les fichiers figés ont été vérifiés avec `git diff dt03-approved -- models data scripts/diagnostic_6_4.py scripts/replay_server_7_1.py scripts/live_vm_7_2.py scripts/enterprise_diagnostic_inputs.py` : la sortie est vide.

## 1. Lancement

`smartmall.ps1`, Windows PowerShell 5.1 ou plus récent.

```powershell
.\smartmall.ps1                  # direct si la VM répond en SSH, sinon rejeu seul
.\smartmall.ps1 -Regie           # direct avec la régie opérateur
.\smartmall.ps1 -Mode rejeu      # rejeu seul
.\smartmall.ps1 -Mode direct     # direct ; si la VM ne répond pas, le serveur réessaie toutes les 5 s
.\smartmall.ps1 -Etat            # état du serveur et de la session
.\smartmall.ps1 -Arreter         # arrêt propre de la session VM, puis du serveur
```

- **Configuration**
  - Sources : `SMARTMALL_VM`, `SMARTMALL_VM_CLE` et `SMARTMALL_PYTHON`, ou `smartmall.local.json`.
  - `smartmall.local.json` est ignoré par Git et se crée à partir de `smartmall.example.json`.
  - Aucune adresse, clé ni chemin personnel n'est dans les sources suivies.
- **Vérifications avant le lancement**
  - Python 3.10 ou plus récent, avec numpy, scikit-learn et joblib.
  - `ssh` et la présence de la clé.
  - Joignabilité de la VM : en cas d'échec, l'erreur ssh réelle est affichée (par exemple « Connection timed out »).
- **Port**
  - Un serveur SmartMall déjà actif est réutilisé : le lanceur le reconnaît à `/api/session`.
  - Si un autre programme occupe le port, le lanceur passe au port libre suivant (vérifié : 8767 occupé par `http.server`, lancement sur 8768).
- **Serveur**
  - Lancé en arrière-plan.
  - Journaux : `.smartmall/serveur.log` et `serveur.err.log`. Leur fin est affichée si le serveur ne démarre pas en 60 s.
  - Les avertissements ne sont pas masqués.
- **`-Arreter`**
  - Envoie `arreter` au collecteur et attend que son processus disparaisse.
  - Signale tout namespace ou bridge restant, puis arrête le serveur.

## 2. Orchestration

`scripts/smartmall_server.py` est un serveur unique, sur 127.0.0.1 seulement. Il réutilise les composants existants sans les réécrire :

- `Replay` (7.1) pour le rejeu ;
- `Live`, `SSHStream`, `deploy`, `start_collector` et `command` (7.2) pour le direct ;
- `live_vm_7_2.py` sur la VM, inchangé.

La seule modification de `live_server_7_2.py` extrait la ligne de commande dans `command_text()` : 7 lignes ajoutées, 2 retirées.

| Phase | Événement réel qui la déclenche |
|---|---|
| Direct non lancé | serveur lancé sans VM (`--rejeu`, ou VM injoignable en mode auto) |
| Connexion | tentative SSH en cours |
| VM indisponible | échec SSH ; nouvel essai toutes les 5 s, durée comptée depuis le premier échec |
| Préparation | copie des scripts du collecteur |
| Collecteur en démarrage | collecteur lancé ; aucun battement postérieur au lancement |
| Attente première fenêtre | battements reçus, aucune fenêtre de cette session |
| Données à jour / périmées / flux interrompu | règles de fraîcheur 7.2 inchangées |
| Arrêt en cours, Session arrêtée | commande `arreter`, puis disparition du processus, vérifiée sur la VM |
| Serveur injoignable | côté navigateur : plus aucun message du serveur |

- Le panneau affiche le temps écoulé dans la phase, jamais un compte à rebours ni une barre de progression.
- Seule une nouvelle fenêtre valide ramène l'état « à jour ».
- Le dernier diagnostic reste affiché, marqué « Résultat historique » ou « Dernier état connu ».

## 3. Régie opérateur

- **Activation**
  - Absente par défaut. Elle n'existe que si le serveur est lancé avec `--regie`.
  - Sans cette option, `GET /api/regie` répond 404 et le bouton reste caché.
- **Actions autorisées** (liste fermée) : démarrer, injecter la panne SW-SEC, rétablir, suspendre le flux, reprendre, arrêter.
  - Chaque action correspond à un mot déjà connu de `live_vm_7_2.py`.
  - Aucune nouvelle panne n'est créée.
  - Aucune route n'exécute un texte venant du navigateur.
- **Provenance des requêtes**
  - L'en-tête Host doit valoir `127.0.0.1:<port>` ou `localhost:<port>`.
  - `Sec-Fetch-Site` doit valoir `same-origin` ou `none`, et `Origin` doit désigner la même origine.
  - Le corps doit être en JSON.
  - Un jeton aléatoire par serveur est exigé, comparé en temps constant.
- **Réponses du serveur**
  - 400 : action inconnue.
  - 428 : confirmation absente pour une action qui interrompt la session (suspendre, arrêter).
  - 409 : une autre commande est en cours, ou l'état ne permet pas l'action (par exemple, rétablir sans panne injectée).
  - 202 : action acceptée.
  - Un bouton refusé est désactivé, et la raison apparaît en infobulle.
- **États d'une action** : envoyée → appliquée, sans effet, non confirmée ou échec.
  - La confirmation vient du journal de la VM (`journal.jsonl`), lu en continu par SSH.
  - La réponse de la commande SSH ne suffit pas.
- **Séparation régie / inférence**
  - Les actions ne passent jamais par `diagnose()`, les entrées, le seuil, les scores, le Top-3, `marks()`, `frame()` ou le surlignage.
  - Elles ne vont que vers `VMOps.command` et la chronologie.
  - Des tests le vérifient (§6).

## 4. Chronologie et délais

- **Deux catégories**, jamais mêlées (le code le vérifie par assertion) :
  - *Opérateur* : session démarrée, panne injectée, rétablissement demandé, flux suspendu, flux repris, arrêt demandé, session arrêtée.
  - *Observé* : première fenêtre valide, alerte détectée, nouvelle hypothèse principale, fenêtre saine, flux interrompu, reconnexion, fenêtre manquante, données périmées.
- **Horodatage**
  - L'heure d'une action est celle du journal de la VM (`t_debut`), ramenée à l'horloge locale par le décalage d'horloge mesuré.
  - L'incertitude affichée est la durée d'application, plus l'erreur sur ce décalage.
- **Mesure des délais**
  - Fin de la mesure : réception de la fenêtre par le serveur (`t_recu`).
  - La fermeture de la fenêtre (`fermeture_s`) et le temps d'inférence (`inference_ms`) sont donnés à part. Le temps d'inférence n'est jamais compté comme délai de détection.
  - Une fenêtre ne compte que si elle se termine après l'action et commence avant l'action opposée suivante ou la fin de l'exécution du collecteur.
- **Délai indisponible** dans deux cas :
  - l'action n'a pas été confirmée par le journal ;
  - aucune fenêtre ne remplit ces conditions.
- **Les sorties transitoires du modèle sont conservées.** Exemple observé : l'hypothèse « service NVR » apparaît juste après le rétablissement (§7).

## 5. Rejeu, services, inventaire, retouches visuelles

- **Rejeu**
  - Navigation : recommencer, précédente, fenêtres numérotées, suivante, lecture automatique (4 s par fenêtre, barre d'espace), pause.
  - Seules les fenêtres enregistrées sont affichées ; il n'y a aucune interpolation.
- **Diagnostic à l'aveugle**
  - Les enregistrements deviennent « Enregistrement A–D ». Le scénario n'apparaît qu'avec « Révéler la situation », qui ouvre l'onglet Vérité terrain.
  - C'est un mode de présentation : le modèle reçoit exactement la même entrée.
- **Services**
  - Paiement, Vidéosurveillance et Parking sont accessibles depuis le dock.
  - Un sélecteur permet de basculer entre Trajet prévu, Essai enregistré (avec sa date) et Simulation.
  - Dans la vue combinée, la bulle de message mobile n'apparaît plus.
- **Inventaire**
  - GUEST-1 et STAFF-1 sont établis dans la VM : namespace et câble veth vers AP-GUEST-A et AP-STAFF dans `enterprise_integrated_trial.py`.
  - Ils sont ajoutés comme « client de test », avec une association Wi-Fi vers leur borne.
  - Ils n'ont aucun emplacement physique, aucune mesure, aucun état de santé et ne sont pas des cibles du modèle.
  - Le périmètre généré passe à 19 nœuds, 3 objets locaux, 2 clients et 23 liens. `--check` le signale « à jour ».
- **Retouches visuelles**
  - Dock plus marqué (84 px).
  - Cadrage du bâtiment resserré.
  - Panneaux plus larges sur les grands écrans : 424 px à partir de 1700 px, 468 px à partir de 2200 px.
  - Légende compacte et estompage réduit.
  - Bandeaux redondants retirés.
  - Libellés compacts : « Non suspecté · État non confirmé », « Non observé · hors périmètre émulé ».

## 6. Vérifications

| Suite | Résultat |
|---|---|
| Python, `unittest discover -s tests` | 302 tests, OK (1 ignoré, déjà ignoré avant DT-04) |
| dont `test_diagnostic_6_4` (reproduction des 609 prédictions, sorties figées) et `test_models_6_3` (empreintes des artefacts) | OK |
| dont `test_smartmall_server_dt04` (nouveau) | 25 tests, OK |
| JS, `node --test tests/js/*.test.js` | 61 tests, OK (dont 9 nouveaux dans `enterprise_dt04.test.js`) |
| `build_perimeter_dt03.py --check` | à jour |

Couverture des nouveaux tests :

- **Autorisation de la régie** : régie absente → 404 ; Host, Origin et Sec-Fetch-Site étrangers → 403 ; corps non JSON → 415 ; jeton faux → 403 ; action inconnue → 400 ; confirmation absente → 428.
- **Concurrence** : commandes concurrentes → 409.
- **Séparation régie / inférence** : aucun appel au diagnosticien et aucune fenêtre produite par une action ; le code source ne contient ni `.diagnose(` ni rien qui touche au modèle.
- **Chronologie** : catégories, horodatage, incertitude, action non confirmée, délai indisponible, absence de délai à cheval sur deux exécutions, journal d'une exécution précédente.
- **Transitions de session** : VM indisponible avec durée stable sur plusieurs essais, démarrage, attente, à jour, interrompu, reconnexion, arrêt du collecteur sans demande.
- **Viewer** : fraîcheur, navigation du rejeu, mode à l'aveugle, reprise.

## 7. Deux cycles complets sur la VM (13 décembre 2026)

- **Déroulé**
  - Les deux cycles ont été pilotés depuis la régie du viewer, par clics réels dans un navigateur headless.
  - Séquence : démarrage, première fenêtre, panne SW-SEC, diagnostic, rétablissement, observation, suspension (avec confirmation), reprise, arrêt (avec confirmation).
  - Mesures brutes : `mesures/cycle1_session.json` et `mesures/cycle2_session.json`.
- **Démarrage à froid**
  - Cycle 1, par le lanceur : collecteur en démarrage à 19:52:13, attente à 19:52:37, données à jour à 19:52:53.
  - Cycle 2, par « Démarrer la session » dans la régie : préparation à 19:57:24, démarrage à 19:57:27, attente à 19:57:50, première fenêtre (n° 1) à 19:58:05.

| Mesure | Cycle 1 | Cycle 2 |
|---|---|---|
| Injection → première alerte | **5,9 s ± 0,1 s** (fenêtre n° 9, fermée 4,7 s après l'injection, inférence 46 ms) | **5,7 s ± 0,1 s** (n° 39, fermée 4,4 s après, 44 ms) |
| Injection → SW-SEC au rang 1 | **21,9 s ± 0,1 s** (n° 10, inférence 46 ms) | **21,8 s ± 0,1 s** (n° 40, 48 ms) |
| Rétablissement → fenêtre sans alerte | **23,9 s ± 0,1 s** (n° 12, inférence 65 ms) | **24,9 s ± 0,1 s** (n° 42, 45 ms) |
| Suspension → « Flux interrompu » affiché | 4,1 s | 4,4 s |
| Reprise → reconnexion | 1,2 s | 1,5 s |
| Arrêt demandé → arrêt confirmé par le journal | 2,8 s | 17,1 s |
| Nettoyage de la VM après l'arrêt | netns 0, bridges OVS 0, collecteur absent | netns 0, bridges OVS 0, collecteur absent |

Ces délais dépendent du moment où l'action tombe dans la fenêtre de 16 s. Ils sont plus courts que ceux de 7.3 (10,1–17,6 s et 17,6–26,3 s) parce que, ici, l'injection est arrivée peu avant la fin d'une fenêtre. Ce ne sont pas des bornes.

Comportements observés, gardés tels quels :

- **Première alerte mal localisée.** Dans les deux cycles, la fenêtre de la première alerte place en tête « Traduction NAT SRV-INFRA absente sur R-EDGE ». SW-SEC n'est au rang 1 qu'à la fenêtre suivante, la première entièrement en panne. La première fenêtre ne contient la panne que sur une partie de sa durée.
- **Hypothèse transitoire après le rétablissement.** La première fenêtre qui suit le rétablissement (n° 11 et n° 41) donne encore une alerte, avec « Service d'enregistrement arrêté sur NVR » en tête. La fenêtre saine n'arrive qu'à la suivante.
- **Fenêtre manquante après la reprise.** La fenêtre en cours pendant la suspension n'est jamais publiée (n° 13 et n° 43) ; elle est signalée « manquante ».
- **Arrêt plus long au cycle 2.** L'arrêt a pris 17,1 s, contre 2,8 s au cycle 1 : le collecteur termine sa fenêtre en cours avant de démonter le réseau. L'état est resté « Arrêt en cours » jusqu'à la confirmation.

Problèmes trouvés pendant les essais et corrigés avant de les rejouer :

- **Délai calculé entre deux sessions.** Un délai de 3692 s associait le rétablissement d'une session précédente (le fichier journal de la VM la contenait encore) à une fenêtre de la nouvelle session. Désormais, les lignes antérieures au lancement du collecteur sont ignorées, et aucun délai ne franchit une borne début/fin. Deux tests couvrent ce cas.
- **Erreurs ssh et python fatales dans le lanceur.** Sous PowerShell 5.1, la sortie d'erreur d'un échec ssh ordinaire devenait une erreur fatale. Les appels passent désormais par `Invoke-Native`, qui garde le message et le code de retour.
- **Mode auto avec VM injoignable.** Le serveur restait en « Connexion à la VM » parce qu'il lisait encore `SMARTMALL_VM`. L'option `--rejeu` force désormais le rejeu seul.
- **Temps écoulé faux.** Il était remis à zéro à chaque nouvel essai SSH, et il était faux lorsque le serveur était arrêté. Les deux cas sont corrigés.

## 8. Captures (`screenshots/`)

Les captures sont authentiques, prises sur le viewer réel (VM réelle pour 01–18), à 1600 × 900, sauf 29 (1920 × 1080) et 30 (1280 × 720).

| N° | Contenu |
|---|---|
| 01–04 | Régie « Démarrer la session », puis préparation, attente de la première fenêtre, données à jour |
| 05–06 | Régie, flux publié, puis panne injectée |
| 07–08 | Diagnostic de la première alerte (vues combinée et 3D), avec la chronologie et le premier délai |
| 09–10 | Rétablissement, puis fenêtre saine |
| 11–14 | Flux suspendu, flux interrompu, reprise et reconnexion, fenêtre manquante |
| 15–16 | Arrêt en cours, puis session arrêtée avec le résultat historique |
| 17–18 | Cycle 2 : première alerte, session arrêtée (chronologie des deux cycles) |
| 19–21 | Rejeu à l'aveugle, vérité révélée, rejeu annoncé en lecture automatique |
| 22–23 | Reprise : VM indisponible (adresse injoignable, nouvel essai automatique), serveur injoignable |
| 24–26 | Services : dock, essai enregistré avec sélecteur, trajet prévu |
| 27 | Client Wi-Fi GUEST-1, sans emplacement et hors cibles du modèle |
| 28–30 | Vue générale 3D, vue combinée à 1920 px, direct à 1280 px |

## 9. Limites

- **Confirmation non capturée.** Dans la capture 11, l'état « suspendu » est visible, mais pas la boîte de confirmation : le script l'a validée tout de suite. Le refus 428 sans confirmation est couvert par les tests.
- **Commande en échec non provoquée sur la VM.** Les états « non confirmée » et « échec » sont couverts par les tests avec une VM simulée.
- **Avertissement scikit-learn.** L'avertissement de version de scikit-learn au chargement du modèle reste en place ; il relève de DT-06. Le modèle n'a été ni réentraîné ni resérialisé.
- **Délais dépendants de la fenêtre.** Ils dépendent de la position de l'action dans la fenêtre de 16 s. Deux mesures par cycle ne donnent pas de distribution.
- **Chronologie du serveur.** Elle garde les cycles précédents du même serveur comme historique. Les délais restent calculés au sein de chaque cycle.
- **PC-IT.** Il est marqué « Conception seulement » dans le périmètre, mais reste une cible candidate du modèle. Cette incohérence était déjà relevée en DT-03 ; elle n'est pas corrigée ici, car elle touche les cibles du modèle.
- **Pas de DT-05.** DT-05 n'est pas commencé.

## 10. Commits

- Tag `dt03-approved` : c33133c, version DT-03 de référence.
- `f33d35b` : lanceur, serveur unifié, régie, chronologie, rejeu, services, inventaire, retouches, tests.
- `540e308` : ce rapport, les mesures brutes des deux cycles et les captures.
- `SmartMall_DT04_Review.zip` (ignoré par Git) : rapport, mesures et captures.
