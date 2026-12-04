# SmartMall Enterprise : maquette interactive

Première interface de **SmartMall Enterprise**. Elle montre la topologie de conception v1 de
[`docs/enterprise_study/TOPOLOGY_PROPOSAL.md`](../../docs/enterprise_study/TOPOLOGY_PROPOSAL.md) et
le périmètre de [`TARGET_CATALOG.md`](../../docs/enterprise_study/TARGET_CATALOG.md).

**Hors périmètre :** pas de pannes, pas de télémétrie, pas de prédiction. Ces couches viendront après.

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
| **Bâtiment 3D** | Où est-il ? | Centre isométrique à toit ouvert, de style marocain contemporain : portail en arc outrepassé, zellige, palmiers. On y trouve deux galeries, quatre boutiques (vitrine, comptoir, caisse), une circulation centrale, la restauration, le poste de sécurité, la salle serveurs, le local IoT, le parking avec sa barrière, et l'île « Internet simulé ». |
| **Réseau 2D** | À quoi est-il relié ? | Schéma en couches : Internet simulé, bordure, cœur (DSW-1, DSW-2), les 8 switches d'accès, les équipements. Les objets locaux à IOT-GW sont dans un cadre à part. Chaque carte porte l'identifiant et un rôle en français, pour qu'on puisse suivre la démo sans connaître les noms des switches. |
| **Côte à côte** | Les deux | Le schéma se cadre sur le voisinage de l'équipement sélectionné. |

### Navigation

- **Vue générale :** l'application s'ouvre sur tout le centre.
- **Zones :** un clic sur une zone (ou sur un bouton « Aller à ») zoome dessus.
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

Chaque parcours sépare deux choses, que l'on peut afficher ou masquer séparément :
- le **câblage physique**, en traits pleins, l'uplink de secours en tirets ;
- le **trajet fonctionnel** du trafic, en tirets animés.

| Parcours | Câblage physique | Trajet fonctionnel |
|---|---|---|
| **Caisse** | `ACC-POS-A`, `UP1-SW-COM-N` vers DSW-1, `UP2-SW-COM-N` vers DSW-2 | Paiement : POS-A → SW-COM-N → DSW-1 → R-EDGE → R-ISP → SRV-EXTERNAL |
| **Caméra** | `ACC-CAM-ENTREE`, uplinks de SW-SEC et de SW-SRV, `ACC-NVR`, `ACC-PC-SEC` | Vidéo : CAM-ENTREE → SW-SEC → DSW-1 → SW-SRV → NVR ; consultation : PC-SEC → … → NVR |
| **Parking** | Liaisons locales du badge, de la barrière et du capteur vers IOT-GW, puis `ACC-IOT-GW` et les deux uplinks de SW-IOT | Commande distante : PC-SEC → SW-SEC → DSW-1 → SW-IOT → IOT-GW, et retour de position en sens inverse |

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

Le test dans le navigateur confirme aussi :
- les mêmes identifiants dans les deux vues (41 équipements dont 5 locaux, 49 liens dont 5 locaux) ;
- la sélection conservée dans les deux sens ;
- les liens surlignés par parcours, exactement ceux du tableau ci-dessus.

**Identifiants créés pour la maquette :** `BADGE-PARKING` et `CAPTEUR-PARKING` nomment le lecteur de
badge et le capteur de position, que la proposition v1 décrit sans identifiant ([HC-12]). Les liens
sont nommés par rôle : `ACC-<hôte>`, `UP1-<switch>` et `UP2-<switch>`, `TRUNK`, `EDGE-1`, `EDGE-2`,
`WAN`, `EXT`, `LOC-<objet>`.

## Fichiers

| Fichier | Rôle |
|---|---|
| [`inventory.js`](inventory.js) | Inventaire partagé : zones, pièces, équipements, liens, usages, parcours. Fonctionne aussi dans node pour les tests. |
| [`mall3d.js`](mall3d.js) | Vue 3D isométrique en SVG : bâtiment, mobilier, équipements, câbles, zoom |
| [`net2d.js`](net2d.js) | Vue réseau 2D en couches |
| [`app.js`](app.js) | État partagé, fiche, parcours, URL, clavier |
| [`index.html`](index.html), [`style.css`](style.css) | Page et styles, lisibles au projecteur |
| [`screens/`](screens/) | Captures en 1920×1080, plus une en 1280×720 |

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
