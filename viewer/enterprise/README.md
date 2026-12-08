# SmartMall Enterprise : maquette interactive

Première interface de **SmartMall Enterprise**. Elle montre la topologie de conception v1 de
[`docs/enterprise_study/TOPOLOGY_PROPOSAL.md`](../../docs/enterprise_study/TOPOLOGY_PROPOSAL.md) et
le périmètre de [`TARGET_CATALOG.md`](../../docs/enterprise_study/TARGET_CATALOG.md).

**Diagnostic :** depuis la phase 7.1, le visualiseur rejoue le diagnostic du modèle figé sur des fenêtres enregistrées
du collecteur (voir [« Diagnostic en rejeu »](#diagnostic-en-rejeu-phase-71)). Depuis la phase 7.2, il suit aussi en
direct le collecteur de la VM SmartMall (voir [« Diagnostic en direct »](#diagnostic-en-direct-phase-72)).

## Lancer

L'application n'a aucune dépendance ni étape de build. On peut ouvrir directement le fichier :

```powershell
Start-Process viewer\enterprise\index.html
```

Ou la servir en local :

```powershell
python -m http.server 8766 --bind 127.0.0.1 --directory viewer/enterprise
```

Puis ouvrir <http://127.0.0.1:8766/>.

Tests de l'inventaire :

```powershell
node --test tests/js/enterprise_inventory.test.js
```

## Deux vues liées

Les deux vues partagent un seul inventaire, [`inventory.js`](inventory.js), et les mêmes
identifiants. La sélection reste la même quand on passe d'une vue à l'autre.

| Vue | Question | Contenu |
|---|---|---|
| **Bâtiment 3D** | Où est-il ? | Centre isométrique à toit ouvert, de style marocain contemporain. Repères : portail en arc outrepassé, fontaine à jets sur médaillon de zellige, deux galeries. Chaque boutique montre son activité : portants et mannequins pour la mode, mur d'écrans et tables de démonstration pour l'électronique, tajines pour l'artisanat, bibliothèques pour le café-livres. La restauration a quatre comptoirs avec leur menu et des tables sous parasols. Au parking : voitures à silhouette lisible, borne de badge à hauteur du conducteur, une voiture qui attend, barrière avec bras rayé, fourche et feu. On y trouve aussi le poste de sécurité, la salle serveurs, le local IoT et l'île « Internet simulé ». |
| **Réseau 2D** | À quoi est-il relié ? | Schéma en couches : Internet simulé, bordure, cœur (DSW-1, DSW-2), les 8 switches d'accès, les équipements. Les objets locaux à IOT-GW sont dans un cadre à part. Chaque carte porte l'identifiant et un rôle en français, pour qu'on puisse suivre la démo sans connaître les noms des switches. |
| **Côte à côte** | Les deux | Le schéma se cadre sur le voisinage de l'équipement sélectionné. |

### Navigation

- **Vue générale :** l'application s'ouvre sur tout le centre.
- **Zones :** un clic sur une zone (ou sur un bouton « Aller à ») zoome dessus. Quand la barre ne tient pas sur
  une ligne (1280 × 720), les destinations sont regroupées dans un sélecteur « Aller à ».
- **Équipements :** un clic sur un équipement ou un câble ouvre la fiche : nom, fonction, zone,
  emplacement, raccordement, statut de cible, source dans l'étude.
- **Câbles :** ils apparaissent pour la sélection, et tous ensemble à la demande (« Tous les câbles »).
- **Clavier et souris :**
  - molette : zoom ; glisser : déplacer ;
  - `Échap` : vue générale ;
  - `1`, `2`, `3` : choix de la vue ;
  - `C` : tous les câbles ;
  - `←` et `→` : étapes d'un parcours.
- **Adresse :** l'état est dans l'URL, par exemple `index.html#vue=2d&parcours=caisse&etape=3`. Une
  démo peut donc être préparée et rouverte à l'identique.

## Parcours guidés

Chaque parcours a 4 étapes. À chaque étape, l'image suit l'explication :
- les deux vues se cadrent sur les objets de l'étape ;
- l'objet présenté est sélectionné ;
- seuls les câbles et trajets utiles à l'étape sont affichés ;
- seules les étiquettes de l'étape restent visibles, au-dessus des murs et des câbles.

Le panneau du parcours garde ensemble l'étape en cours, son explication, les boutons Précédent / Suivant et
la fiche courte de l'objet présenté, y compris à 1280 × 720.

Les chemins sont déduits de la conception (DSW-1 actif, DSW-2 en secours) : on parle de **chemin principal
prévu** et de **liaison de secours prévue**. Le câblage (traits pleins, secours en tirets) et le trafic prévu
(tirets animés) s'affichent ou se masquent séparément.

| Parcours | Étape 1 | Étape 2 | Étape 3 | Étape 4 |
|---|---|---|---|---|
| **Caisse** | POS-A au comptoir de la boutique A | câble `ACC-POS-A` vers SW-COM-N | uplinks `UP1-SW-COM-N` (chemin principal prévu) et `UP2-SW-COM-N` (liaison de secours prévue) | paiement : POS-A → SW-COM-N → DSW-1 → R-EDGE → R-ISP → SRV-EXTERNAL |
| **Caméra** | CAM-ENTREE dans le hall d'entrée, avec son champ de vue | câble `ACC-CAM-ENTREE` vers SW-SEC | vidéo : SW-SEC → DSW-1 → SW-SRV → NVR | consultation : PC-SEC → SW-SEC → DSW-1 → SW-SRV → NVR |
| **Parking** | lecteur, barrière et capteur, en gros plan | liaisons locales vers IOT-GW | cadrage élargi : commande distante PC-SEC → SW-SEC → DSW-1 → SW-IOT → IOT-GW | retour de position, en sens inverse |

Une adresse comme `index.html#parcours=parking&etape=3` rouvre directement une étape.

## Opération : lancer un paiement test

Première opération interactive, tirée de
[`HEALTHY_OPERATION.md`](../../docs/enterprise_study/HEALTHY_OPERATION.md) §1 : la fiche de **POS-A** porte
le bouton « Lancer un paiement test ».

**Déroulement :**
1. **Demande créée :** une référence fictive est créée (par exemple `TX-POSA-4056-A6`) et la caisse affiche
   « En attente de confirmation ».
2. **Aller :** la demande suit le chemin principal prévu POS-A → SW-COM-N → DSW-1 → R-EDGE → R-ISP →
   SRV-EXTERNAL, en orange, avec un repère mobile et des chevrons dans le sens de circulation.
3. **Acceptée par le service :** SRV-EXTERNAL affiche « Transaction acceptée par le service ». La caisse
   attend toujours.
4. **Retour :** la réponse revient par le même chemin, en violet. Elle porte la référence que le service a
   reçue.
5. **Confirmée à la caisse :** POS-A affiche « Paiement confirmé » seulement à la réception de la réponse,
   avec la même référence.

**Présentation :**
- la mention « Simulation illustrative · trajet prévu » reste affichée pendant toute l'opération ;
- boutons Pause / Reprendre, Étape suivante et Rejouer ; au clavier, `Espace` et `→` ;
- l'état de l'opération est partagé par les deux vues : changer de vue en cours de route, même en pause,
  retrouve la même transaction à la même étape.

**Périmètre :**
- un paiement réussi de POS-A ;
- l'adresse du service est supposée connue, car le serveur DNS des caisses reste ouvert (Q-22) ;
- les événements sont simulés : pas de latence mesurée, pas de télémétrie, pas de panne.

Le modèle, [`payment.js`](payment.js), est sans DOM et testé dans node :
[`tests/js/enterprise_payment.test.js`](../../tests/js/enterprise_payment.test.js) vérifie l'ordre des 13
événements, la même référence entre demande et réponse, et la confirmation seulement après le retour.

![Paiement test : clic, aller, acceptation, confirmation](screens/10_paiement_test.webp)

## Opération : rejouer le paiement enregistré

La fiche de **POS-A** porte aussi le bouton « Rejouer le paiement enregistré ». Il rejoue l'essai 1 du
premier essai de fonctionnement sain, validé dans la VM le 5 décembre 2026 (commit `2471f77`,
[compte rendu](../../docs/enterprise_study/HEALTHY_OPERATION_TRIAL_POS_A.md)), avec sa vraie référence
`TX-POSA-20261205T171406-F73AF2`.

**Quel mode est ouvert :**
- les deux boutons restent sur la fiche, et celui du mode ouvert est marqué « · ouvert » ;
- en tête du panneau, « Mode ouvert : rejeu de l'essai réel enregistré » (bleu-vert) ou « Mode ouvert :
  simulation illustrative · trajet prévu » (orange) ;
- au-dessus des vues, le bandeau « Paiement enregistré · essai réel · commit 2471f77 » ou « Simulation
  illustrative · trajet prévu ».

**Quatre étapes**, chacune avec sa preuve (bouton « Voir la preuve ») :

| Étape | Ce que montre le rejeu | Preuve ouverte |
|---|---|---|
| 1. La caisse envoie la requête | POS-A envoie `POST /paiement` avec son identifiant et la référence | journal de la caisse (`demande_envoyee`) ; capture P1, sans étiquette VLAN |
| 2. Le trunk montre le VLAN 31 | les mêmes trames sur l'uplink SW-COM-N → DSW-1, étiquetées `vlan 31` | capture P2 (aller et retour) ; P1 pour comparaison, même numéro de séquence |
| 3. R-EDGE change l'adresse | source 10.20.31.10 avant R-EDGE, 198.51.100.2 après, même port | captures P3 et P4 ; compteur de la règle NAT de 0 à 1 ; entrée `conntrack` |
| 4. Le service accepte, la caisse confirme | le service journalise la source 198.51.100.2 et répond « acceptée » ; POS-A confirme avec la même référence | journal du service ; capture P5 ; réponse en P1 ; journal de la caisse (`reponse_recue`, vérifications) |

Sur la carte, l'étiquette du message indique pendant chaque passage le point de capture qui l'a observé :
« P2 observé · 802.1Q · vlan 31 », « P3 observé · source 10.20.31.10 », « P4 observé · source
198.51.100.2 », etc.

**Rythme de lecture :** « Pas à pas » (arrêt à la fin de chaque étape, par défaut), « Lent » ou
« Continu ». C'est un choix d'affichage : l'animation ne reproduit pas la durée réelle de l'essai, et
aucune latence n'est revendiquée. Le panneau rappelle aussi ce qui est observé (les cinq points de
capture) et ce qui est déduit (l'acheminement à l'intérieur de chaque équipement).

**Hors ligne :** les extraits de preuve sont recopiés dans [`recorded_payment.js`](recorded_payment.js),
généré par [`scripts/build_recorded_payment.py`](../../scripts/build_recorded_payment.py) depuis
`data/validation/enterprise_payment_trial/20261205T171406Z/trial1/`. Le rejeu n'a donc besoin ni de la VM
ni d'un serveur : il fonctionne en ouvrant `index.html` directement. Les lignes de capture sont seulement
raccourcies (fenêtre TCP et options retirées).

```powershell
python scripts/build_recorded_payment.py --check
```

**Vérifications :**
- [`tests/test_recorded_payment_viewer.py`](../../tests/test_recorded_payment_viewer.py) : fichier embarqué à
  jour ; même référence côté caisse et côté service ; `vlan 31` en P2 et aucune étiquette en P1 ; source
  privée en P3, traduite en P4 et P5 ; même numéro de séquence aux cinq points ; extraits identiques aux
  fichiers de l'essai ; aucune donnée privée ;
- [`tests/js/enterprise_payment.test.js`](../../tests/js/enterprise_payment.test.js) : regroupement des 13
  événements en 4 étapes, preuves de chaque étape, notes de carte ;
- dans le navigateur, à 1280 × 720 : à cinq instants du rejeu en pause, mêmes messages, mêmes états et
  même nombre de tracés dans les deux vues ;
- hors ligne : la capture ci-dessous a été enregistrée depuis `file://`, réseau coupé, sans serveur ni
  VM, avec de vrais clics (bouton, « Voir la preuve », fermeture, « Lecture ») et sans erreur.

![Rejeu du paiement enregistré : quatre étapes et leurs preuves, hors ligne à 1280 × 720](screens/11_paiement_enregistre.webp)

| Étape 3 : changement d'adresse sur R-EDGE | Étape 4 : confirmation | Preuve de l'étape 2 |
|---|---|---|
| ![](screens/11_paiement_enregistre_nat.png) | ![](screens/12_paiement_enregistre_confirme.png) | ![](screens/13_preuve_vlan31.png) |

## Opération : rejouer l'essai caméra enregistré

La fiche de **CAM-ENTREE** porte le bouton « Rejouer l'essai caméra enregistré ». Il rejoue l'essai 1 du
premier essai de fonctionnement normal de la caméra d'entrée, validé dans la VM le 5 décembre 2026
(commit `67fe39d`, [compte rendu](../../docs/enterprise_study/HEALTHY_OPERATION_TRIAL_CAM_ENTREE.md)) :
l'image 008 sur 8, dernière de la série. Même contrôleur, mêmes rythmes de lecture et même fenêtre de
preuve que le paiement enregistré ; le bandeau indique « Essai caméra enregistré · essai réel · commit
67fe39d ».

**Cinq étapes**, chacune avec sa preuve :

| Étape | Ce que montre le rejeu | Preuve ouverte |
|---|---|---|
| 1. La caméra envoie l'image 008 | CAM-ENTREE → SW-SEC → DSW-1 → SW-SRV → NVR, dans le VLAN 80 : sans étiquette en P1 et P5, `vlan 80` en P3 et P4 ; source MAC de la caméra et TTL 64 jusqu'au NVR, donc commutée | journal de la caméra (`image_produite`) ; captures P1, P3, P4, P5 |
| 2. Le NVR l'enregistre et accuse réception | `CAM-ENTREE/000008.png`, 3 ms après la production ; réponse `201 Created` ; accusé comparé par la caméra | journal du NVR (`image_enregistree`) ; réponse en P5 et P1 ; journal de la caméra (`image_envoyee`, `accuse_conforme`) |
| 3. PC-SEC demande l'image via DSW-1 | `GET /cameras/CAM-ENTREE/latest` : `vlan 81` et TTL 64 avant DSW-1 (P3), `vlan 80`, source MAC de l'interface VLAN 80 de DSW-1 et TTL 63 après (P4) | journal de PC-SEC ; captures P2, P3, P4, P5 |
| 4. Le NVR renvoie l'image 008 | `200 OK` et les 471 octets du PNG, `vlan 80` puis `vlan 81` après DSW-1 | journal du NVR (`consultation`) ; captures P5, P4, P3, P2 |
| 5. PC-SEC vérifie l'image reçue | le PNG réellement reçu, son âge à la consultation (1,098 s, seuil de l'essai 5 s) et ses empreintes | l'image et son texte PNG ; tableau des SHA-256 ; journal de PC-SEC (`image_consultee`) |

Sur la carte, trois étiquettes suivent l'état de la caméra, du NVR et de PC-SEC ; l'étiquette du message
donne le point de capture et ce qu'il a vu, par exemple « P4 observé · 802.1Q vlan 80 · ttl 63 ». Les
tracés de l'enregistrement pâlissent pendant la consultation. En vue côte à côte, les trois états sont
regroupés en bas à gauche de la vue 3D.

**Vérification de l'image :** les trois copies de l'image 008 (caméra, NVR, PC-SEC) sont embarquées octet
pour octet. La visionneuse recalcule leur SHA-256 (implémentation JavaScript, testée contre `crypto` de
node) et les compare aux empreintes journalisées par la caméra, l'index du NVR et PC-SEC. L'âge est
recalculé depuis les heures de production et de consultation, sur l'horloge commune de la VM.

**Hors ligne :** [`recorded_camera.js`](recorded_camera.js) est généré par
[`scripts/build_recorded_camera.py`](../../scripts/build_recorded_camera.py) depuis
`data/validation/enterprise_camera_trial/20261205T181326Z/trial1/`. Les lignes de capture réunissent les deux
lignes de `tcpdump -v` d'un paquet (heure, MAC, VLAN, TTL, puis adresses et drapeaux TCP), sans somme de
contrôle, fenêtre ni options.

```powershell
python scripts/build_recorded_camera.py --check
```

**Vérifications :**
- [`tests/test_recorded_camera_viewer.py`](../../tests/test_recorded_camera_viewer.py) : fichier embarqué à
  jour ; trois copies identiques aux fichiers et de même SHA-256 que les journaux ; âge et seuil ; VLAN 80
  et TTL 64 à l'enregistrement ; VLAN 81 puis 80 et TTL 63 à la consultation ; même connexion à chaque
  point ; extraits identiques aux fichiers de l'essai ; aucune donnée privée ;
- [`tests/js/enterprise_camera.test.js`](../../tests/js/enterprise_camera.test.js) : SHA-256, ordre des 22
  événements, notes de carte, 5 étapes et leurs preuves, résultat final, altération d'un octet détectée ;
- dans le navigateur, à 1280 × 720, en vues 3D, 2D et côte à côte : à la fin de chaque étape et à quatre
  instants en cours de passage, mêmes messages, mêmes états et même nombre de tracés dans les deux vues ;
- hors ligne : la capture ci-dessous a été enregistrée depuis `file://`, réseau coupé, sans serveur ni
  VM, avec de vrais clics et sans erreur.

![Rejeu de l'essai caméra enregistré : cinq étapes et leurs preuves, hors ligne à 1280 × 720](screens/14_camera_enregistree.webp)

| Étape 3 : consultation routée par DSW-1 | Étape 5 : image reçue et vérifiée | Preuve de l'étape 5 |
|---|---|---|
| ![](screens/14_camera_enregistree_routage.png) | ![](screens/15_camera_image_recue.png) | ![](screens/16_preuve_empreintes.png) |

## Opération : rejouer l'essai barrière enregistré

La fiche de la barrière **DOOR-PARKING** (objet local à IOT-GW) porte le bouton « Rejouer l'essai barrière
enregistré ». Il rejoue l'essai 1 du premier essai de la barrière, validé dans la VM le 5 décembre 2026
(commit `12d4c53`, [compte rendu](../../docs/enterprise_study/HEALTHY_OPERATION_TRIAL_PARKING.md)), avec sa
vraie commande `CMD-PCSEC-20261205T214211652`. Même contrôleur, mêmes rythmes de lecture et même fenêtre de
preuve que les autres rejeux ; le bandeau indique « Essai barrière enregistré · essai réel · commit 12d4c53 ».

**Cinq étapes pour les trois cas**, chacune avec sa preuve :

| Étape | Ce que montre le rejeu | Preuve ouverte |
|---|---|---|
| 1. Réseau coupé : PC-SEC ne joint plus IOT-GW | uplink SW-IOT barré en rouge ; tentative de PC-SEC arrêtée à DSW-1, qui répond « hôte injoignable » | déroulement (coupure, `NO-CARRIER`) ; tests de joignabilité de PC-SEC ; captures P1 et P2 ; P3 : aucun paquet |
| 2. Badge autorisé : ouverture locale | badge → IOT-GW → barrière, capteur « ouverte » puis « fermée », sur les liaisons locales (en vert) ; rétablissement | journal local d'IOT-GW ; P4 : seuls les rapports périodiques ; position connue de PC-SEC en fin de coupure |
| 3. Badge refusé : la barrière reste fermée | relevé du capteur, badge `BADGE-9999` refusé, aucun ordre, capteur toujours « fermée » | journal local d'IOT-GW |
| 4. Commande distante : « Commande reçue » | commande routée 81 → 70, accusé au même numéro ; PC-SEC affiche « Commande reçue » | journaux de PC-SEC et d'IOT-GW ; captures P1 à P4 (commande, puis accusé) |
| 5. « Ouverture confirmée par le capteur » | ordre local, capteur « ouverte », position renvoyée au même numéro ; PC-SEC affiche « Ouverture confirmée par le capteur » | journaux ; captures P4 à P1 (accusé puis position) ; un rapport périodique routé ; position connue en fin d'essai |

**Position connue sur PC-SEC.** Son étiquette donne la dernière position reçue par le retour périodique et
son âge, lus dans les journaux à l'heure de chaque événement. Au-delà du seuil de l'essai (2,5 s), elle est
marquée « périmée » en rouge. Pendant la coupure, plus aucun rapport n'arrive : elle devient périmée dès le
premier retour de PC-SEC (3,7 s) et le reste jusqu'au rétablissement (13,0 s relevés en fin de coupure).
Elle est de nouveau à jour avant la commande (1,5 s).

**Statut de PC-SEC pendant la commande :** « Commande envoyée », puis « Commande reçue » à l'arrivée de
l'accusé, puis « Ouverture confirmée par le capteur » à l'arrivée de la position. Les étiquettes de message
portent le numéro de la commande et le point de capture qui les a vues, par exemple « P3 observé · 802.1Q
vlan 70 · ttl 63 ».

**Hors ligne :** [`recorded_parking.js`](recorded_parking.js) est généré par
[`scripts/build_recorded_parking.py`](../../scripts/build_recorded_parking.py) depuis
`data/validation/enterprise_parking_trial/20261205T214142Z/trial1/`. Les trois journaux y sont recopiés
tels quels, et leurs extraits s'affichent ligne pour ligne comme dans les fichiers. Les lignes de capture
réunissent l'en-tête d'un paquet, ses adresses et le message JSON qu'il porte ; pour UDP 7001, le décodage
« rx » (AFS) de tcpdump est retiré.

```powershell
python scripts/build_recorded_parking.py --check
```

**Vérifications :**
- [`tests/test_recorded_parking_viewer.py`](../../tests/test_recorded_parking_viewer.py) : fichier embarqué à
  jour ; journaux identiques aux fichiers ; coupure vue aux quatre points ; commande, accusé et position au
  même numéro et dans cet ordre à chaque point ; routage par DSW-1 ; extraits identiques aux captures ;
  aucune donnée privée ;
- [`tests/js/enterprise_parking.test.js`](../../tests/js/enterprise_parking.test.js) : trois cas dans l'ordre,
  liaisons locales seulement pour les objets locaux, 5 étapes et leurs preuves, extraits de journaux
  inchangés, position périmée pendant la coupure, « Commande reçue » avant « Ouverture confirmée par le
  capteur », dessin de la coupure ;
- dans le navigateur, à 1280 × 720, en vues 3D, 2D et côte à côte : à la fin de chaque étape et à cinq
  instants en cours de passage, mêmes messages, mêmes états et même nombre de tracés dans les deux vues ;
- hors ligne : la capture ci-dessous a été enregistrée depuis `file://`, réseau coupé, sans serveur ni VM,
  avec de vrais clics et sans erreur.

![Rejeu de l'essai barrière enregistré : trois cas en cinq étapes et leurs preuves, hors ligne à 1280 × 720](screens/17_barriere_enregistree.webp)

| Étape 1 : coupure, position périmée | Étape 4 : « Commande reçue » | Étape 5 : « Ouverture confirmée par le capteur » | Preuve de l'étape 1 |
|---|---|---|---|
| ![](screens/17_barriere_coupure.png) | ![](screens/18_barriere_commande_recue.png) | ![](screens/19_barriere_ouverture_confirmee.png) | ![](screens/20_preuve_coupure.png) |

## Diagnostic en rejeu (phase 7.1)

Le bouton « Diagnostic · rejeu » (touche `D`) rejoue des fenêtres du collecteur enregistrées pendant les essais. Chaque
fenêtre est envoyée, seule, au serveur de rejeu, un processus Python qui a chargé le modèle figé une fois. Le panneau
montre :
- la décision du détecteur, avec son score et le seuil ;
- les trois hypothèses classées, avec leurs scores du modèle ;
- la paire acceptée, quand il y en a une ;
- les mesures indisponibles ;
- un état distinct quand l'entrée est insuffisante.

Les deux vues marquent les mêmes cibles, rang 1 en rouge, 2 en orange, 3 en ocre. La vérité terrain s'affiche à part
(touche `V`) et ne pilote pas le surlignage. Une bannière rappelle en permanence qu'il s'agit d'un rejeu.

```powershell
python scripts/replay_server_7_1.py
```

Puis ouvrir <http://127.0.0.1:8767/#diag=parcours>. Sans ce serveur, le panneau indique la commande à lancer.

Scénarios, vérifications, temps mesurés et choix du rejeu avant le direct : voir
[`REPLAY_7_1.md`](../../docs/enterprise_study/REPLAY_7_1.md).

| Paire indiscernable « caisse éteinte ou câble coupé » | Entrée insuffisante |
|---|---|
| ![](screens/24_diag_paire.png) | ![](screens/25_diag_insuffisante.png) |

## Diagnostic en direct (phase 7.2)

Le bouton « Direct · VM » (touche `L`) suit le collecteur de la VM SmartMall. Une fenêtre de 16 s se ferme toutes les
16 s ; le serveur direct la reçoit, la fait diagnostiquer par le même `Diagnostician()` chargé une fois, et pousse le
résultat au navigateur, qui redessine les deux vues. Seules les mesures du collecteur entrent dans le diagnostic et le
surlignage : le visualiseur n'a aucune commande d'injection et ne connaît pas la panne en cours.

Le panneau montre en plus la fraîcheur du flux :
- **À jour** : la dernière fenêtre est arrivée à temps ;
- **Données périmées** : la fenêtre suivante est en retard ou manque ; le dernier diagnostic reste affiché, estompé,
  marqué « dernier état connu, plus garanti » ;
- **Flux interrompu** : plus rien n'arrive de la VM (ni fenêtre, ni battement) ou le serveur s'est tu.

Seule une nouvelle fenêtre valide ramène l'écran à « À jour ». Une bande numérote les dernières fenêtres (vert : pas
d'alerte, rouge : alerte, pointillés : fenêtre manquante).

```powershell
python scripts/live_server_7_2.py --vm <utilisateur>@<adresse-vm> --cle <clé-ssh> --deployer --demarrer
```

Puis ouvrir <http://127.0.0.1:8767/#direct>. Le rejeu de la 7.1 reste servi par le même processus. Parcours, délais
mesurés et difficultés : voir [`LIVE_7_2.md`](../../docs/enterprise_study/LIVE_7_2.md).

| Réseau sain | SW-SEC éteint, cause en tête | Rétabli |
|---|---|---|
| ![](screens/31_direct_sain.png) | ![](screens/32_direct_panne_sw_sec.png) | ![](screens/34_direct_retabli.png) |

| Fenêtre manquante : données périmées | Flux interrompu | Retour avec une nouvelle fenêtre |
|---|---|---|
| ![](screens/35_direct_fenetre_manquante.png) | ![](screens/37_direct_flux_interrompu.png) | ![](screens/38_direct_retour.png) |

Démonstration de présentation (phase 7.3), script et secours : [`DEMO_7_3.md`](../../docs/enterprise_study/DEMO_7_3.md),
synthèse et captures 2D / 3D : [`SYNTHESE_7_3.md`](../../docs/enterprise_study/SYNTHESE_7_3.md). Si la VM ne répond pas,
le panneau direct propose « Passer au rejeu ».

## Fidélité au périmètre (vérifiée par les tests)

[`tests/js/enterprise_inventory.test.js`](../../tests/js/enterprise_inventory.test.js) vérifie :
- **Comptes :** 36 équipements réseau, 44 liens, 80 éléments, 16 uplinks et 77 cibles. Les 3
  éléments hors cibles sont `EXT`, `R-ISP` et `SRV-EXTERNAL`.
- **Zones :** le nombre d'éléments par zone est relu dans le tableau §2 de `TARGET_CATALOG.md`.
- **Uplinks :** chaque switch d'accès a un uplink vers DSW-1 et un vers DSW-2.
- **Hôtes :** chacun des 23 hôtes a un seul câble d'accès.
- **Objets locaux :** les 5 objets du parking et du bâtiment ne dépendent que d'IOT-GW et restent
  hors des 80 éléments.
- **Serveur externe :** il porte deux usages distincts, le paiement des caisses et le Web/DNS des
  visiteurs.
- **Cohérence :** les parcours n'utilisent que des éléments existants et des chemins connexes, et
  chaque équipement est placé dans sa pièce.
- **Étapes :** chacune sélectionne un objet de son cadrage, ne montre que des câbles de son parcours, et
  l'ensemble des étapes révèle tous ces câbles ; la première étape montre l'objet seul.

Le test dans le navigateur confirme aussi :
- les mêmes identifiants dans les deux vues (41 équipements dont 5 locaux, 49 liens dont 5 locaux) ;
- la sélection conservée dans les deux sens ;
- pour chacune des 12 étapes à 1280 × 720 : l'objet sélectionné dans le cadre, l'explication, la fiche et les
  boutons Précédent / Suivant visibles ensemble, et les mêmes liens surlignés en 3D et en 2D ;
- le retour à la vue générale par `Échap` et le sélecteur « Aller à ».

**Identifiants créés pour la maquette :** `BADGE-PARKING` et `CAPTEUR-PARKING` nomment le lecteur de
badge et le capteur de position, que la proposition v1 décrit sans identifiant ([HC-12]). Les positions
dans le bâtiment sont celles de la maquette : CAM-ENTREE est sur un mât dans le hall pour rester visible
derrière le portail. Les liens
sont nommés par rôle : `ACC-<hôte>`, `UP1-<switch>` et `UP2-<switch>`, `TRUNK`, `EDGE-1`, `EDGE-2`,
`WAN`, `EXT`, `LOC-<objet>`.

## Fichiers

| Fichier | Rôle |
|---|---|
| [`inventory.js`](inventory.js) | Inventaire partagé : zones, pièces, équipements, liens, usages, parcours. Fonctionne aussi dans node pour les tests. |
| [`mall3d.js`](mall3d.js) | Vue 3D isométrique en SVG : bâtiment, mobilier, équipements, câbles, zoom |
| [`net2d.js`](net2d.js) | Vue réseau 2D en couches |
| [`app.js`](app.js) | État partagé, fiche, parcours, opération de paiement, URL, clavier |
| [`payment.js`](payment.js) | Paiement test et rejeu enregistré : événements, étapes de lecture et preuves, états de la caisse et du service, dessin commun aux deux vues |
| [`recorded_payment.js`](recorded_payment.js) | Extraits des preuves de l'essai 1 (commit `2471f77`), générés, pour le rejeu hors ligne |
| [`camera.js`](camera.js) | Rejeu de l'essai caméra : événements, étapes de lecture et preuves, états de la caméra, du NVR et de PC-SEC, SHA-256 des copies |
| [`parking.js`](parking.js) | Rejeu de l'essai barrière : événements des trois cas, étapes de lecture et preuves, états de PC-SEC (position connue et son âge), d'IOT-GW et de la barrière, coupure |
| [`recorded_parking.js`](recorded_parking.js) | Journaux et extraits de capture de l'essai barrière 1 (commit `12d4c53`), générés, pour le rejeu hors ligne |
| [`diagnostic.js`](diagnostic.js) | Rejeu du diagnostic (7.1) : rendu sans DOM d'une sortie du modèle (état du panneau, phrases des causes, marques des deux vues, cadrage) ; la vérité terrain n'en est jamais un argument. Direct (7.2) : états de fraîcheur du flux, âges |
| [`recorded_camera.js`](recorded_camera.js) | Extraits des preuves et copies de l'image 008 de l'essai caméra 1 (commit `67fe39d`), générés, pour le rejeu hors ligne |
| [`index.html`](index.html), [`style.css`](style.css) | Page et styles, lisibles au projecteur |
| [`screens/`](screens/) | Captures en 1920×1080 et 1280×720 |

## Captures

| Vue générale | Caisse en 3D | Caisse en 2D |
|---|---|---|
| ![](screens/01_vue_generale.png) | ![](screens/02_caisse_3d.png) | ![](screens/03_caisse_2d.png) |

| Parking en 3D | Parking en 2D | Caméra en 3D |
|---|---|---|
| ![](screens/04_parking_3d.png) | ![](screens/05_parking_2d.png) | ![](screens/06_camera_3d.png) |

| Côte à côte | Projecteur 1280×720 |
|---|---|
| ![](screens/07_cote_a_cote.png) | ![](screens/08_projecteur_1280x720.png) |

| Parcours Caisse, étapes 1 à 4 (1280 × 720) |
|---|
| ![](screens/09_caisse_etapes_1280x720.png) |
