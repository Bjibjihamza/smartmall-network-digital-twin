# Inventaire fonctionnel du Digital Twin SmartMall Enterprise

Audit du 13 décembre 2026, sur `main` au commit `bc9d1f5` (phase 7.3). Aucune modification du projet.

Légende de l'état observé :
- **V** : vérifié en exécutant l'application (navigateur ou serveur), avec capture quand elle est utile ;
- **T** : couvert par un test automatisé qui passe, sans manipulation manuelle de ma part ;
- **C** : présent dans le code, non exercé pendant l'audit ;
- **⚠** : fonctionne, mais avec un défaut décrit dans `AUDIT_DIGITAL_TWIN.md`.

Les numéros entre crochets renvoient aux captures de `screenshots/`.

## 1. Lancement et infrastructure logicielle

| Fonction | Point d'entrée | État | Observation |
|---|---|---|---|
| Visionneuse hors ligne (sans serveur) | `viewer/enterprise/index.html` en `file://` | V | Exploration, parcours et usages fonctionnent. Le rejeu et le direct affichent « serveur non joint » [40]. |
| Serveur de rejeu | `scripts/replay_server_7_1.py` | V | Prêt en moins d'une seconde. Modèle chargé une fois (0,18 à 0,25 s). Écoute 127.0.0.1 seulement. |
| Serveur direct, qui sert aussi le rejeu | `scripts/live_server_7_2.py --deployer --demarrer` | V | Copie des scripts dans la VM, lancement du collecteur, flux SSH, SSE vers le navigateur. |
| Commandes d'opérateur | `live_server_7_2.py commande panne / retablir / suspendre / reprendre / arreter` | V ⚠ | Les cinq commandes ont marché. Chaque appel prend 3 à 4 s et affiche les avertissements scikit-learn. |
| Repli si la VM est absente | serveur direct qui réessaie toutes les 5 s, bouton « Passer au rejeu (touche D) » | V | Le serveur démarre sans la VM. Le bouton de repli est proposé [40]. |
| Configurations de lancement | `.claude/launch.json` (4 entrées) | V | Fichier non suivi par Git. Chemins absolus propres au poste. |
| Tests Python | `python -m unittest discover -s tests` | V | **274 tests, OK** (1 ignoré), 51 s. |
| Tests JavaScript | `node --test tests/js/*.test.js` | V | **44 tests, OK**, 0,7 s. |
| Données de rejeu à jour | `build_recorded_*.py --check` (via les tests) | T | « up to date » pour paiement, caméra et parking. |

## 2. Exploration de l'infrastructure

| Fonction | État | Observation |
|---|---|---|
| Vue bâtiment 3D isométrique, toit ouvert | V | 12 espaces, île « Internet simulé ». Rendu soigné [01]. |
| Vue réseau 2D en couches | V ⚠ | Internet, bordure, cœur, accès, équipements, cadre « Local à IOT-GW » [02]. Libellés tronqués, titres de zone barrés par les liens. |
| Vue côte à côte | V ⚠ | Les deux vues partagent la sélection [06]. Vue générale : le schéma 2D est illisible (texte de 6 px) [03]. |
| Bascule 1 / 2 / 3 (boutons et clavier) | V | La sélection et le cadrage sont conservés. |
| Zoom molette, déplacement à la souris | C | Code présent (`mall3d.js`, `net2d.js`). Non exercé à la souris pendant l'audit. |
| « Aller à » une zone (10 destinations) | V | Sélecteur unique : la barre est toujours en mode compact, même à 1600 px. |
| Clic sur une zone ou un équipement | V | La fiche s'ouvre et les deux vues se cadrent [04][05]. |
| Fiche équipement : fonction, zone, emplacement, VLAN, gestion, usages, statut de cible, source, raccordement | V | Complète et cliquable [04][07]. |
| Fiche lien : extrémités, type, statut de cible | V | [37] |
| Recherche d'identifiant | V ⚠ | Accepte l'identifiant exact, sans tenir compte de la casse (`sw-sec`). Ne trouve rien par le nom (« Switch sécurité »), sans aucun message. |
| « Tous les câbles » (touche C) | V | [08] |
| État dans l'URL (vue, sélection, zone, parcours, diagnostic, fenêtre) | V ⚠ | Rouvre l'état à l'identique. Retirer `diag` de l'adresse ne quitte pas le diagnostic. |
| Distinction « émulé dans la VM / conception seulement » | **absente** | DSW-2, POS-B…D, SW-COM-S, AP-GUEST-B, PC-IT… sont dessinés et décrits comme les équipements émulés [07][39]. |

## 3. Parcours guidés (illustratifs)

| Parcours | État | Observation |
|---|---|---|
| Caisse (4 étapes) | V | Cadrage, câbles et trajet prévu par étape [09]. |
| Caméra (4 étapes) | V ⚠ | [36] Les tirets du trajet passent sur le texte des cartes. |
| Parking (4 étapes) | C | Même mécanisme ; couvert par les tests JS. |
| Mention « chemin principal prévu », « liaison de secours prévue » | V | Vocabulaire constant dans les parcours. |

## 4. Usages métier

| Usage | Mode | État | Observation |
|---|---|---|---|
| Paiement POS-A | simulation illustrative, référence fictive | V | Bannière orange « Simulation illustrative · trajet prévu » [30]. |
| Paiement POS-A | rejeu de l'essai réel (commit 2471f77), 4 étapes avec preuves | V | Bannière verte « essai réel » [31]. Fenêtre de preuve avec extraits surlignés [32]. |
| Caméra CAM-ENTREE → NVR → PC-SEC | rejeu de l'essai réel (commit 67fe39d), 5 étapes | V ⚠ | PNG reçu, âge 1,098 s, trois SHA-256 recalculés [33]. Bulles tronquées au bord des vues. |
| Barrière du parking | rejeu de l'essai réel (commit 12d4c53), 5 étapes | V ⚠ | [34][35] Les étiquettes 3D se chevauchent (BADGE, DOOR, CAPTEUR, SW-SEC). |
| Lecture : pas à pas, lent, continu ; pause ; étape suivante ; rejouer | V | Contrôles présents ; espace et → au clavier. |
| Accès aux usages | V ⚠ | Seulement depuis la fiche de POS-A, de CAM-ENTREE ou de DOOR-PARKING : aucun point d'entrée dans les barres. |

## 5. Diagnostic en rejeu (phase 7.1)

| Fonction | État | Observation |
|---|---|---|
| 4 scénarios : parcours (3 fenêtres), paire (3), entrée insuffisante (1), cible du test B (1) | V | [10]–[15] |
| Fenêtre saine : « Pas d'alerte », score comparé au seuil | V | [10][12] |
| Fenêtre en panne : alerte, Top-3, scores du modèle, marques 1·2·3 dans les deux vues | V | [11][17][18] |
| Paire indiscernable : cartouche « Cause acceptée : paire indiscernable » et marques « l'un ou l'autre » | V | [13][23] |
| Entrée insuffisante : aucun diagnostic, vues grisées, problèmes listés | V | [14] |
| Mesures indisponibles : sources, équipements, interfaces, NAT, ACL ; équipements en pointillés | V | [11][14] |
| Vérité terrain dans un encadré à part (touche V), chargée par sa propre route | V | [16] Jamais lue par `marks()` / `frame()` (vérifié dans le code). |
| Modèle, gel, seuil, temps d'inférence affichés | V | |
| Navigation : ◀ ▶, pastilles 1-2-3, flèches du clavier | V | |
| Clic sur un équipement pendant le diagnostic | V ⚠ | **Quitte le rejeu sans prévenir** [51]. |

## 6. Diagnostic en direct (phase 7.2), exécuté sur la VM le 13/12/2026

Déroulé réel : serveur lancé à 18:08:21, VM `hamza@192.168.16.129`.

| Étape | Heure | État | Observation |
|---|---|---|---|
| Démarrage, copie des scripts, montage de la topologie | 18:08:21 → 18:09:05 | V | « EN ATTENTE » [41]. Première fenêtre saine au bout d'environ **44 s** [42]. |
| `commande panne` (SW-SEC éteint) | 18:09:19 | V | Alerte avec **SW-SEC éteint en tête dès la première fenêtre d'alerte**, environ **20 s** après [43][44][45]. |
| `commande retablir` | 18:10:05 | V | Fenêtre n° 6 « pas d'alerte » au bout d'environ **21 s** [46]. |
| `commande suspendre` | 18:10:43 | V | « FLUX INTERROMPU » au bout d'environ **3 s** ; vues grisées ; dernier état « plus garanti » [47]. |
| `commande reprendre` | 18:11:03 | V | Passe à « DONNÉES PÉRIMÉES » [48], puis « À JOUR » avec la fenêtre n° 9 ; la fenêtre manquante n° 8 apparaît en pointillés [49]. |
| Arrêt du serveur, page restée ouverte | après 18:11:17 | V | Le navigateur passe seul à « FLUX INTERROMPU » [50]. |
| `commande arreter` | après 18:11:17 | V | VM propre ensuite : 0 espace de noms, 0 pont OVS, collecteur arrêté. |
| Bande d'historique des fenêtres (couleur par état) | V ⚠ | Lisible ; à 1280 × 720 elle passe à la ligne dès 9 fenêtres [50]. |
| Délais (fermeture → publication → réception, inférence, décalage d'horloge) | V | Affichés sous le diagnostic. |

## 7. Ce qui n'existe pas aujourd'hui

- Aucun marquage visuel du périmètre réellement émulé (13 espaces de noms) dans le dessin de la topologie de conception.
- Aucun « mode présentation » ni page d'accueil qui explique l'application en une phrase.
- Aucune commande de démo dans l'interface : panne, rétablissement et interruption passent par un second terminal.
- Aucun journal des événements (alerte levée, rétablissement, interruption) avec l'heure.
- Pas de mise en page pour tablette ou téléphone : en dessous de 1280 px, l'en-tête déborde [22][24].
