# Catalogue des pannes SmartMall Enterprise (phase 4.2, T-07)

**Date :** 6 décembre 2026.

**Sources :**
- [`TARGET_CATALOG.md`](TARGET_CATALOG.md) : les 77 cibles, leurs rôles, les familles possibles et les
  canaux d'observation ;
- la topologie v1, à travers l'inventaire partagé
  [`viewer/enterprise/inventory.js`](../../viewer/enterprise/inventory.js) ;
- l'essai intégré `5aa8bf5`, qui fixe ce que la VM construit aujourd'hui
  ([`HEALTHY_OPERATION_TRIAL_INTEGRATED.md`](HEALTHY_OPERATION_TRIAL_INTEGRATED.md)) ;
- la revue des campagnes `a1224a7`, qui fournit les limites à corriger
  ([`PHASE4_CAMPAIGN_REVIEW.md`](https://github.com/Bjibjihamza/smartmall-network-digital-twin/tree/pre-release-restructure/docs/enterprise_study/PHASE4_CAMPAIGN_REVIEW.md), conservée dans l'historique Git).

**Livrables de l'étape :**

| Fichier | Contenu |
|---|---|
| ce document | méthode, familles, vérité terrain, exclusions, extensions, signaux à vérifier, pilotes |
| [`FAULT_CATALOG_SCENARIOS.md`](FAULT_CATALOG_SCENARIOS.md) (généré) | les comptes, la **matrice zone × rôle × famille**, chaque scénario retenu par zone, les exclusions, les pilotes |
| [`fault_catalog/catalog.json`](fault_catalog/catalog.json) (généré) | les 272 scénarios, un par entrée, avec tous leurs champs ; les usages et leurs flux ; les mesures |
| [`scripts/build_fault_catalog.py`](../../scripts/build_fault_catalog.py) | les règles par rôle, et la génération à partir de l'inventaire |
| [`tests/test_fault_catalog.py`](../../tests/test_fault_catalog.py) | 12 tests : cohérence avec l'inventaire et avec l'essai intégré, séparation de la vérité terrain, totaux de la matrice, pilotes testables, corrections issues des pilotes 4.3 |

```powershell
python scripts/build_fault_catalog.py --check    # « up to date » si les fichiers générés sont à jour
```

Cette étape s'arrête au catalogue et à sa matrice. Les huit pilotes de la phase 4.3 l'ont ensuite
confronté aux pannes réelles et l'ont corrigé sur trois points (P3, P5, P7) : voir
[`FAULT_PILOTS_4_3.md`](FAULT_PILOTS_4_3.md). Les nombres ci-dessous sont ceux du catalogue corrigé.

## 1. En bref

| | Nombre |
|---|---:|
| Cibles inventoriées (candidats de la topologie v1) | **77** |
| Cibles avec au moins un scénario retenu | **77** |
| Cibles testables dans la VM actuelle | **34** |
| Scénarios retenus / exclus | 213 / 59 |
| Scénarios retenus testables dans la VM actuelle | 97 (110 avant le pilote P7) |
| Scénarios retenus invisibles par conception, étiquetés | 9 |

- **Les 77 cibles ont toutes au moins un scénario retenu.** Dans LARGE, seules 22 des 78 cibles avaient
  été mises en panne (revue, limite 1). Chaque rôle de chaque zone est couvert, y compris les caisses,
  le Wi-Fi, la racine DSW-1 et les liens de secours.
- **34 cibles sont testables aujourd'hui**, ce qui fait 97 scénarios. Ce sont exactement les
  17 nœuds et 17 câbles que l'essai intégré construit. Les 43 autres cibles attendent des extensions
  (§6). Le pilote P7 a retiré 13 pertes : sur ces liens, la VM ne fait passer qu'une requête par
  fenêtre, et une perte de 3 % n'y laisse aucun symptôme. Elles attendent `X-CHARGE`.
- **Les familles couvrent les couches 2 et 3 et les services.** Aux six familles du moteur (coupure,
  délai, perte, débit, extinction, trou noir) s'ajoutent six familles nouvelles : VLAN retiré d'un
  trunk, SVI, route, NAT, règle d'accès et service arrêté. Dans LARGE, toutes les pannes étaient de
  couche 2 (limite 8).

## 2. Comment le catalogue est construit

1. **Les éléments.** Ils viennent de l'inventaire v1 : 80 éléments, dont 77 candidats. Les trois
   éléments externes, R-ISP, SRV-EXTERNAL et leur lien, sont hors candidats (HC-09).
2. **Une règle par rôle et par famille.** Chaque règle reprend les « familles possibles » du catalogue
   des cibles (§4.1, §4.2) et dit si la famille est retenue ou exclue, avec sa raison. Elle est ensuite
   appliquée à **chaque instance** du rôle. Un scénario désigne donc une cible exacte et, pour les
   pannes de couche 3 ou de service, l'objet visé sur cette cible : « DSW-1 / SVI 81 »,
   « R-EDGE / NAT VLAN 31 », « UP1-SW-SEC / VLAN 81 ».
3. **Les usages touchés sont calculés, pas écrits à la main.** Chaque usage est décrit par ses flux :
   un chemin de nœuds sur les liens principaux, plus les objets de couche 3 et les services dont il
   dépend (`catalog.json`, champ `usages`) :
   - le paiement, un flux par caisse ;
   - la vidéo, un flux par caméra ;
   - la consultation ;
   - le parking ;
   - le Wi-Fi visiteurs : DHCP par le relais, Web par le NAT ;
   - le Wi-Fi personnel : DHCP et DNS, intranet, Web ;
   - les usages partagés : supervision, postes d'administration et de boutique.

   Une panne touche un flux si sa cible est sur le chemin, ou si son objet est une dépendance du flux.
   Le calcul est fait deux fois :
   - **en conception**, sur la topologie v1 complète, avec la note de redondance quand un uplink
     principal ou DSW-1 tombe ;
   - **dans la VM**, sur les seuls flux que l'essai intégré fait tourner.
4. **Testable dans la VM actuelle** : le scénario est retenu, n'a besoin d'aucune extension, et au
   moins un usage émulé est touché. Les tests vérifient que les cibles construites sont exactement
   celles de l'essai intégré : mêmes câbles, mêmes espaces de noms, mêmes ponts.

## 3. Ce que contient chaque scénario

| Champ (`catalog.json`) | Contenu |
|---|---|
| `verite_terrain` | **cible exacte, objet, famille, mode, paramètre, mécanisme d'injection dans la VM, phases**. C'est l'étiquette ; elle n'est jamais une entrée du diagnostic |
| `diagnostic.mesures` | mesures que le diagnostic a le droit d'utiliser (§4) ; `mesures_vm` : celles qui existent déjà dans la VM |
| `diagnostic.exclues` | toujours `G3` : état administratif, porteuse, files tc, route absente côté émetteur. Ces colonnes révèlent l'injection : la revue a montré qu'elles retrouvent la cible dans 288/288 fenêtres SMALL et 285/285 LARGE |
| `usages_touches` | en conception, puis dans la VM, flux par flux |
| `observabilite` | `usages`, `sondes de supervision seulement`, `trafic de contrôle seulement` ou `sonde de bordure seulement` |
| `invisible_par_conception` | vrai si aucun usage n'est touché et si seul le contrôle ou une sonde de bordure peut voir la panne |
| `confusions` | **causes qui pourraient produire la même signature** |
| `prerequis` | extensions nécessaires pour émuler le scénario (§6) |
| `testable_vm`, `signaux_pilote` | faisable aujourd'hui ; ce que le pilote doit vérifier |

**La séparation est structurelle.** La vérité terrain et les mesures du diagnostic sont deux champs
distincts du même enregistrement. Le mécanisme d'injection (`ip link set … down`,
`ovs-ofctl add-flow … drop`, `iptables -D …`) ne figure que du côté de la vérité terrain. Un test
vérifie qu'aucune mesure G3 n'entre dans `diagnostic`.

## 4. Mesures disponibles

| ID | Mesure | Aujourd'hui |
|---|---|---|
| `APP-PAY`, `APP-VID`, `APP-PARK`, `APP-WIFI` | preuves applicatives des essais sains : paiement confirmé et délai ; accusés du NVR et âge de l'image ; accusé, confirmation et âge des rapports de position ; bail, DNS et HTTP | **collectées** |
| `CNT-NAT`, `CNT-ACL` | compteurs des règles NAT de R-EDGE et des règles d'accès de DSW-1 | **collectés** |
| `LOG-SVC` | journaux de dnsmasq (DHCP, DNS, relais) et des serveurs Web | **collectés** |
| `CNT-IF` | compteurs par interface et par port OVS (G2) | présents dans la VM, **collecte à ajouter** |
| `SONDE-IT` | sondes de PC-IT vers la gestion, les passerelles et les hôtes (E-05) | extension `X-SUP` |
| `SONDE-BORD`, `SONDE-2` | sondes de bordure (HC-10), seconde source de sondes (HC-11) | extensions |
| `CTRL` | trafic de contrôle par port : BPDU, annonces de passerelle | extension `X-CTRL` |
| `APP-POSTES` | DNS et HTTP des postes d'administration et des boutiques | extension `X-FLUX` |
| `CAPTURE` | captures aux points d'observation | collectées ; servent à vérifier et à dériver des mesures, pas comme entrée brute |

La question Q-25 reste ouverte. Les preuves applicatives servent ici de mesures, puisqu'un usage
touché est ce qu'un exploitant voit en premier. Il faudra décider si elles restent aussi des contrôles
d'acceptation.

## 5. Exclusions et leurs raisons

59 scénarios produits par les règles sont exclus. Chacun garde sa raison dans `catalog.json` et dans
la liste « Exclus » de chaque zone.

| Exclu | Nombre | Raison |
|---|---:|---|
| Débit plafonné sur les liens d'accès peu chargés : caisses, PC, AP, PC-SEC, IOT-GW, imprimante, serveurs | 19 | plafond non contraignant, donc invisible par conception, comme L42 dans LARGE. Le débit n'est retenu que sur les liens vidéo (caméras, NVR) et le WAN |
| Débit plafonné sur les uplinks principaux et le trunk | 9 | une congestion entre switches fait perdre des BPDU et déplace l'arbre (LARGE, phase 3) |
| Délai, perte et débit sur les 8 uplinks de secours | 24 | un lien bloqué ne transmet rien : une dégradation n'y a aucun effet |
| Délai, perte et débit sur EDGE-2 | 3 | aucun trafic sur la route de secours en régime normal |
| Délai et perte sur le trunk | 2 | trafic de contrôle seulement ; une perte sur les BPDU a déplacé l'arbre dans LARGE |
| Débit sur EDGE-1 | 1 | les flux sortants de l'étude restent faibles |
| Trou noir de DSW-2 | 1 | à définir pour un switch de niveau 3 de secours, qui ne porte rien |

**Hors catalogue, par construction :**
- **R-ISP, SRV-EXTERNAL et leur lien** (HC-09). Vues de l'intérieur, leurs pannes ressemblent à une
  panne du WAN : elles figurent comme confusions des scénarios WAN.
- **Les équipements locaux à IOT-GW** : badge, barrière, capteur, fumée, sirène. Ce ne sont pas des
  éléments du réseau. Leurs pannes ne se verraient qu'à travers le contrôleur ; elles relèvent
  d'un catalogue applicatif.
- **La radio Wi-Fi et les clients sans fil** (Q-18).
- **Les pannes simultanées, intermittentes ou progressives** (Q-09). Elles viendront après les
  pilotes, une fois les signatures des pannes simples connues.

## 6. Extensions qui débloquent des scénarios

| Extension | Débloque (scénarios à émuler) | Effet attendu |
|---|---:|---|
| `X-HOTES` : SW-COM-S, SW-OPS, caisses B à D, PC, PRN-OPS, deux caméras, AP-GUEST-B | 77 | la galerie sud, comparable forte de la galerie nord ; c'est le test « cible inédite » le plus propre (catalogue des cibles §5) |
| **`X-REDOND`** : DSW-2, trunk, uplinks de secours, EDGE-2 et la bascule | **11** | **les liens de secours**, voir ci-dessous |
| `X-CHARGE` : trafic soutenu sur les flux transactionnels de la VM (pilote P7) | 13 | les pertes sur les liens qui ne portent pas la vidéo deviennent mesurables |
| `X-SVI` : SVI des VLAN non routés (10, 21 à 24, 32 à 34, 40, 90) | 10 | passerelles des boutiques, caisses B à D, exploitation, gestion |
| `X-SUP` : PC-IT, VLAN 90, sondes E-05 | 1 à émuler ; observe 204 scénarios | seul canal pour 6 scénarios sans usage touché : DSW-2, trunk, imprimante |
| `X-CTRL` : collecte du contrôle par port | observe 36 scénarios | **seul canal pour les 8 coupures d'uplinks de secours** |
| `X-SONDE-BORD` (HC-10) | observe 17 scénarios | seul canal pour la coupure d'EDGE-2 |
| `X-FLUX` (T-08) | observe 68 scénarios | les postes d'administration et de boutique deviennent visibles autrement que par les sondes |
| `X-SONDE-2` (HC-11) | observe 10 scénarios | sépare une panne en exploitation d'une perte de la supervision |

**Les liens de secours.** Sans `X-REDOND`, aucun des 11 éléments de secours n'est émulable :
- les 8 uplinks de secours ;
- le trunk ;
- DSW-2 ;
- EDGE-2.

Sans `X-REDOND`, une coupure d'uplink principal isole aussi tout le switch dans la VM, alors qu'en
conception elle n'interrompt les usages que le temps de la reconvergence. Les 9 scénarios invisibles
par conception sont les 8 coupures d'uplinks de secours et la coupure d'EDGE-2. Ils sont gardés et
étiquetés : la revue demande d'en conserver un petit nombre pour mesurer les limites de détection
(limite 4). Ils ne deviennent observables qu'avec `X-CTRL` (BPDU par port) ou `X-SONDE-BORD`.
L'option E-06 les rendrait actifs, en faisant de DSW-2 la racine d'une partie des VLAN : elle reste
ouverte (Q-19).

**Ordre proposé :**
1. `CNT-IF`, qui ne demande qu'une collecte (fait : collectée par les pilotes 4.3) ;
2. `X-REDOND` avec `X-CTRL`, sans lesquels le cœur et les secours restent hors de portée ;
3. `X-SUP` ;
4. `X-HOTES` pour la galerie sud.

## 7. Causes de même signature : groupes ambigus prévus

Chaque scénario liste ses confusions. Les groupes récurrents, à étiqueter dès la conception (revue,
limite 6) :

| Groupe | Ce qui les sépare | Ce qui ne les sépare pas |
|---|---|---|
| Hôte éteint ≡ coupure de son lien d'accès | rien hors G3, sauf le journal de l'hôte lui-même (confirmé par P2) | usages, compteurs du port |
| Extinction ≡ trou noir d'un switch d'accès | **les compteurs G2** : entrées sans sortie pour le trou noir, ports muets pour l'extinction (P3) ; la forme de l'échec (délai contre « No route to host ») | usages |
| Coupure de UP1 ≡ extinction de son switch, **dans la VM** | rien sans secours ; avec `X-REDOND`, la reconvergence | usages |
| Les 8 coupures d'uplinks de secours entre elles | le port où les BPDU disparaissent (`X-CTRL`) | tout le reste |
| SVI arrêtée ≡ VLAN retiré du trunk ≡ refus de tout le VLAN | les échanges commutés dans le VLAN continuent quand seule la SVI tombe | les flux routés |
| DHCP arrêté ≡ relais arrêté ≡ refus du DHCP | les journaux du relais et du serveur (P5 : le relais transmet, le serveur ne répond pas) | les clients |
| NAT absent pour un VLAN ≡ refus de sortie de ce VLAN | le compteur NAT | le paiement |
| Dégradation d'un lien ≡ lenteur de l'hôte ou du service | rien dans la VM : les paquets jetés par la file ne sont pas comptés par l'interface (P7) | l'application, les compteurs G2 |

## 8. Signaux à vérifier en pilote

La liste complète, règle par règle, est dans `FAULT_CATALOG_SCENARIOS.md`. Points principaux :
- **Délai de détection.** En combien de temps chaque usage voit-il la panne ? Le parking publie toutes
  les 2 s, la caméra envoie toutes les 0,5 s, le paiement et le Wi-Fi sont ponctuels. Ce délai fixe la
  durée des fenêtres (revue, limite 14).
- **Masquage par l'état.** Les baux DHCP de 600 s et les entrées de suivi du NAT peuvent cacher une
  panne pendant toute une fenêtre.
- **Forme de l'échec.** Une SVI arrêtée, une règle d'accès ou un service arrêté répond-il par un refus
  (ICMP, TCP RST) ou par un silence ? Cela distingue les groupes du §7.
- **Intensités.** Il faut trouver le seuil où un délai ou une perte devient visible pour chaque usage.
  Les valeurs du catalogue sont des points de départ : 20 ms, 3 % sur les uplinks, 5 % sur les accès.
- **Trou noir par règle OVS.** La porteuse reste active : les compteurs suffisent-ils à séparer un trou
  noir d'une extinction ? Oui (P3).
- **Indépendance des usages.** Une panne dans une zone laisse-t-elle intacts les usages des autres
  zones ? C'est la condition pour que les quatre usages servent de capteurs.

## 9. Pilotes de la phase 4.3

Les résultats sont dans [`FAULT_PILOTS_4_3.md`](FAULT_PILOTS_4_3.md) ; le constat de chaque pilote est
aussi dans `catalog.json` (`pilotes[].constat_4_3`).

Huit pilotes, tous testables dans la VM actuelle sur la topologie de l'essai intégré. Chacun teste une
hypothèse du catalogue, pas une cible de plus :

| Pilote | Scénarios | Question |
|---|---|---|
| P1 | coupure de UP1-SW-IOT | refaire en intégré la panne déjà vue seule : seul le parking tombe, le badge local marche, les autres usages restent sains |
| P2 | coupure d'ACC-POS-A **et** extinction de POS-A | le groupe hôte ≡ lien d'accès est-il indiscernable hors G3 ? |
| P3 | extinction **et** trou noir de SW-SEC | les compteurs séparent-ils les deux ? |
| P4 | VLAN 81 retiré de UP1-SW-SEC | panne partielle : la vidéo continue, la consultation et la barrière tombent |
| P5 | DHCP de SRV-INFRA arrêté | masquage par les baux en cours ; journaux du relais |
| P6 | NAT du VLAN 31 retiré | le paiement tombe, le Web des visiteurs passe ; délai ou refus |
| P7 | perte de 3 % sur UP1-SW-SRV | dégradation partagée par la vidéo, la consultation et le DHCP ; balayage 1, 3, 5 % |
| P8 | refus 81 → 70 ajouté sur DSW-1 | erreur d'accès : la barrière est refusée, la consultation depuis le même poste passe ; compteur de la règle |

**Conditions communes :**
- partir de la référence saine de l'essai intégré : deux essais depuis un état propre ;
- garder les fenêtres saine, en panne et de récupération ;
- ajouter la collecte `CNT-IF` ;
- enregistrer la vérité terrain dans un fichier distinct des mesures.

## 10. Questions de la revue traitées ici

| Limite de la revue | Réponse du catalogue |
|---|---|
| 1. Couverture | 77/77 cibles ont un scénario retenu ; 34 sont testables aujourd'hui, avec les extensions pour les autres |
| 2. Racine jamais en panne | extinction et trou noir de DSW-1 retenus ; la bascule demande `X-REDOND` |
| 4. Invisibles par conception | 9 scénarios, étiquetés par `observabilite` |
| 5. Point de vue des sondes | `SONDE-IT`, `SONDE-BORD` et `SONDE-2` sont des mesures prévues, comptées par scénario |
| 6. Ambiguïté | groupes déclarés au §7 et confusions dans chaque scénario |
| 8. Familles | 12 familles, dont 6 de couche 3 ou de service |
| 10. Mesures | preuves applicatives et compteurs de règles intégrés ; G3 exclu par construction |

**Restent ouvertes :**
- les répétitions et le volume (Q-03, Q-13) ;
- l'équilibre du plan entre familles (Q-12). Les comptes par famille et par zone de la matrice en sont
  la base.
