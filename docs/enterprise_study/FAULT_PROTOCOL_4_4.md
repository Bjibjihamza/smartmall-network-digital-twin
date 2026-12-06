# Protocole de collecte du dataset Enterprise (phase 4.4)

**Date :** 6 décembre 2026.

**Point de départ :**
- le catalogue corrigé ([`FAULT_CATALOG.md`](FAULT_CATALOG.md)) ;
- les pilotes de la phase 4.3 ([`FAULT_PILOTS_4_3.md`](FAULT_PILOTS_4_3.md)).

La collecte en volume reste pour la phase 5. Cette phase fixe les entrées du modèle, recalcule les
conclusions des pilotes avec ces seules entrées, complète P7 et chiffre la campagne.

| Fichier | Contenu |
|---|---|
| [`scripts/enterprise_diagnostic_inputs.py`](../../scripts/enterprise_diagnostic_inputs.py) | les entrées (`INPUT_SPEC`), leur construction, le modèle de collecte, la détection, la localisation, l'évaluation, le balayage de perte (`spec`, `export`, `evaluate`, `sweep`) |
| [`scripts/plan_phase5.py`](../../scripts/plan_phase5.py) | le plan chiffré de la phase 5 et le partage entraînement / test |
| [`scripts/enterprise_fault_pilots.py`](../../scripts/enterprise_fault_pilots.py) | ajout des séries de balayage P7-A, P7-B, P7-C |
| [`tests/test_enterprise_diagnostic_inputs.py`](../../tests/test_enterprise_diagnostic_inputs.py) | 14 tests : format, disponibilité, chaînes interdites, verdicts, balayage, plan, partage |
| [`data/validation/enterprise_diagnostic_inputs/20261206T011527Z/`](../../data/validation/enterprise_diagnostic_inputs/20261206T011527Z/) | les entrées des pilotes 4.3 (`entrees.jsonl`), leur vérité (`verite.jsonl`), l'évaluation |
| [`data/validation/enterprise_loss_sweep/`](../../data/validation/enterprise_loss_sweep/) | la preuve des trois séries de balayage (7 Mo), leurs statistiques et leur évaluation |
| [`phase5_plan/plan.json`](phase5_plan/plan.json) (généré) | le plan de la phase 5, avec chaque essai et sa partie |
| [`phase5_plan/regle_perte_preenregistree.json`](phase5_plan/regle_perte_preenregistree.json) | la règle de détection de la perte, écrite avant les séries de validation |

## 1. Les entrées du modèle

### 1.1 Sources et disponibilité pendant une panne

Une entrée est un enregistrement par fenêtre, au même format dans les essais sains et en panne. Chaque
source appartient à une classe, qui dit quand elle reste lisible :

| Classe | Sources | Lecture | Indisponible quand |
|---|---|---|---|
| **A** | équipements réseau : switches, ponts des AP, DSW-1, R-EDGE | hors bande (hypothèse **H-OOB**) | l'équipement est éteint |
| **B** | journaux des serveurs : SRV-INFRA, SRV-APP, NVR | par le réseau, vers un collecteur placé sur SW-SRV (VLAN 60) | le serveur ne joint plus le collecteur |
| **C** | sondes d'usage sur les terminaux : caisse, caméra, PC-SEC, IOT-GW, clients Wi-Fi | comme B | le terminal ne joint plus le collecteur **pendant la fenêtre**, ou il est éteint |

| Entrée | Classe | Source | Contenu |
|---|---|---|---|
| `U-PAY` | C | POS-A | transactions tentées et confirmées ; forme et délai du premier échec |
| `U-VID` | C | CAM-ENTREE | images produites, accusées, échecs d'envoi ; délai médian et maximal des accusés ; accusés au-delà de 0,15 s et de 0,5 s |
| `S-NVR` | B | NVR | images enregistrées |
| `U-CONS` | C | PC-SEC | consultation réussie, âge de l'image, forme et délai de l'échec |
| `U-PARK-CMD` | C | PC-SEC | commande de la barrière : réussite, forme et délai de l'échec |
| `U-PARK-RAP` | C | PC-SEC | rapports de position reçus (sens 70 → 81), plus long silence |
| `S-IOTGW` | C | IOT-GW | commandes reçues, badge local accepté |
| `U-WIFI-V` | C | GUEST-1 | visiteur qui arrive : bail, durée du bail, DNS, Web, intranet refusé |
| `U-WIFI-P` | C | STAFF-1 | personnel : adresse, DNS interne et externe, intranet, Web (renouvellement : voir §1.2) |
| `S-DHCP` | B | SRV-INFRA | requêtes et réponses DHCP, requêtes et réponses DNS |
| `S-INTRANET` | B | SRV-APP | requêtes servies |
| `S-RELAIS` | A | DSW-1 | requêtes relayées, par VLAN (50, 55) |
| `CNT-IF` | A | équipements réseau | compteurs G2 de chaque interface : paquets, octets, erreurs, reçus et émis |
| `CNT-NAT` | A | R-EDGE | paquets traduits, pour 5 classes fixes |
| `CNT-ACL` | A | DSW-1 | paquets comptés, pour les 9 règles de la référence |

**La forme d'un échec** a quatre valeurs :
- `refus_immediat` : l'erreur arrive en moins de 0,5 s (refus ICMP ou TCP) ;
- `delai` : délai d'attente ;
- `injoignable` : « No route to host » après un ARP sans réponse ;
- `refus`.

Le délai sépare deux causes de « No route to host » que le texte de l'erreur confondait en 4.3. Le
refus de P8 arrive en 0,002 s. Un ARP sans réponse prend 2,6 à 3,1 s (P2, P3).

**Le modèle de collecte.** Dans les pilotes, la VM a gardé chaque journal localement. La disponibilité
est donc **émulée** à partir de la topologie et de la panne (`availability()`, côté émulateur). Le
résultat est un masque `disponible` dans l'entrée ; la panne elle-même n'y figure pas. En phase 5, les
journaux devront traverser le réseau émulé jusqu'au collecteur : on lira alors ce qui arrive vraiment.

### 1.2 Ce qui est retiré des entrées

| Origine | Retiré |
|---|---|
| lanceur | événements de début et de fin (seule la durée reste) ; numéro et ordre des fenêtres (identifiants opaques) ; « situation » des clients Wi-Fi ; adresse MAC tirée par le lanceur ; instantanés NAT pris autour du paiement ; **tentative de renouvellement du bail**, lancée en P5 seulement |
| injecteur | lignes de démarrage et d'arrêt de dnsmasq (le redémarrage de P5) ; règle d'accès ajoutée par P8 (hors de la liste fixe) ; absence de la règle NAT de P6 (la classe reste, à 0) ; tout ce qui relève de G3 (état administratif, porteuse, files `tc`) |
| pilote | la référence de transaction (`TX-POSA-P5w01-…`) ; tout nom de pilote ou de scénario ; les étiquettes |
| hors du réseau exploité | journaux de SRV-EXTERNAL et du DNS extérieur ; compteurs des hôtes et de R-ISP |

Chaque entrée exportée passe par `sanitized()`. Une expression régulière y cherche les noms de
pilotes, de scénarios, les étiquettes et les marqueurs du lanceur et de l'injecteur. Un test vérifie
qu'aucune des 32 entrées des pilotes 4.3 n'en contient.

**Conséquence pour P5.** Sans le renouvellement, un client qui garde son bail n'exerce pas le DHCP pendant
la fenêtre. Son flux `dhcp-dns` est alors noté « inconnu » si le DNS répond. En phase 5, le
renouvellement fera partie du profil de **chaque** fenêtre (profil T1, §4).

### 1.3 Compteurs NAT et ACL : un seul format

Chaque fenêtre porte toujours les **5 classes NAT** (10.20.31.0/28, 10.20.32.0/28, 10.20.50.0/24,
10.20.55.0/27, 10.20.60.11) et les **9 règles d'accès** de la référence, dans le même ordre. Chaque
valeur s'écrit `{"paquets": n, "disponible": vrai}` ou `{"paquets": null, "disponible": faux}`.

| Cas | Valeur |
|---|---|
| compteur lu, aucun paquet | `paquets: 0, disponible: vrai` |
| règle absente sur l'équipement (P6) | `paquets: 0, disponible: vrai` : aucun paquet de la classe n'a été traduit, ce qui est vrai ; l'absence de la règle reste hors des entrées |
| règle ajoutée par l'injection (P8) | ignorée : elle n'est pas dans la liste fixe |
| équipement éteint, ou lecture impossible | `paquets: null, disponible: faux` |

Une valeur nulle est donc une mesure : le compteur a été lu. Une mesure indisponible est `null`, avec
`disponible: faux`. Le même principe vaut pour toutes les sources, avec `null` à la place du bloc
entier.

## 2. Les conclusions de 4.3, recalculées avec ces seules entrées

**Comment les verdicts sont calculés :**
- **Détection** (`detect`) : règles absolues, sans fenêtre de référence étiquetée. Un usage en échec,
  une source indisponible, un équipement sans réponse, un lien muet, des entrées sans sortie, ou du DHCP
  relayé sans réponse rendent la fenêtre anormale.
- **Lien muet :** jugé contre une référence apprise sur les fenêtres saines des **autres** pilotes.
- **Localisation** (`localize`) : pour chacun des 97 scénarios testables dans la VM, le module prédit ce
  que les entrées montreraient, puis garde les scénarios non contredits. La prédiction porte sur les
  flux touchés, le masque de disponibilité, les équipements sans réponse, les liens qui doivent, peuvent
  ou ne peuvent pas se taire, les entrées sans sortie, le NAT, la forme de l'échec, le DHCP et le délai
  médian.

**Résultats sur les pilotes 4.3 :**
- **Détection :** 12/12 fenêtres en panne, **0 fausse alerte** sur 20 fenêtres saines ou rétablies.
- **Localisation :** dans le tableau ci-dessous.

| Pilote | Scénario | Détection : ce qui la déclenche | Localisation | Ce qui décide |
|---|---|---|---|---|
| **P3** | `F-OFF-SW-SEC` | sources de PC-SEC et de la caméra indisponibles ; SW-SEC sans réponse ; liens muets | **exacte** | l'équipement ne répond plus (classe A) |
| **P3** | `F-BH-SW-SEC` | mêmes sources indisponibles ; SW-SEC reçoit sans rien émettre | **exacte** | entrées sans sortie, SW-SEC répond |
| **P5** | `F-SVC-SRV-INFRA-DHCP` | visiteur indisponible (pas d'adresse) ; DHCP relayé sans réponse | **exacte** | le relais transmet ; le journal de SRV-INFRA arrive, donc le serveur est joignable |
| **P6** | `F-NAT-R-EDGE-NAT_VLAN_31` | paiement en échec | **exacte** | classe NAT 31 à 0 pendant que la SVI 31 reçoit ; aucun lien muet |
| **P8** | `F-ACL-DSW-1-ACL_81_vers_70` | commande de la barrière en échec | **exacte** | refus immédiat (0,002 s) ; rapports 70 → 81 maintenus |
| P4 | `F-VLAN-UP1-SW-SEC-VLAN_81` | sources de PC-SEC indisponibles ; SVI 80 muette | **exacte** | port de PC-SEC actif (pas de coupure) ; SVI 81 active (pas arrêtée) |
| P1 | `F-CUT-UP1-SW-IOT` | commande et rapports en échec ; IOT-GW indisponible ; uplink muet | 2 causes : coupure, ou VLAN 70 retiré du même uplink | tout le trafic de SW-IOT est en VLAN 70 |
| **P2** | `F-CUT-ACC-POS-A` | caisse indisponible ; port de SW-COM-N muet | **groupe accepté** | voir ci-dessous |
| **P2** | `F-OFF-POS-A` | mêmes signes | **groupe accepté** | voir ci-dessous |
| P7 | `F-LOSS-UP1-SW-SRV` (3 fenêtres) | vidéo dégradée (accusé au-delà de 0,5 s) | 5 causes, dont la vraie | rien ne sépare les tronçons du chemin vidéo |

**P2.** La vérité terrain garde les deux causes exactes, `F-CUT-ACC-POS-A` et `F-OFF-POS-A`. Le niveau
de diagnostic atteignable est le **segment POS-A** : le groupe {coupure d'ACC-POS-A, extinction de POS-A},
déclaré dans `ACCEPTED_GROUPS`. Avec les entrées, la caisse ne joint plus le collecteur dans les deux
cas, et le port de SW-COM-N se tait dans les deux cas. Le journal de la caisse, seule différence en
4.3, n'est plus lisible pendant la panne. L'évaluation classe donc les deux fenêtres « groupe
accepté » ; un diagnostic qui nomme le segment est jugé juste.

**Écarts avec 4.3 :**
- **P3 :** reste séparé, mais grâce à la classe A (l'équipement éteint ne répond plus) et aux entrées
  sans sortie. Ces conclusions dépendent de **H-OOB**. Avec une gestion en bande, le trou noir couperait
  aussi la lecture des compteurs de SW-SEC, et les deux causes se confondraient. C'est une limite à
  garder.
- **P8 :** le compteur de la règle ajoutée a disparu des entrées. La localisation tient sans lui, par
  le refus immédiat et les rapports qui continuent.
- **P6 :** la règle absente n'est plus visible ; c'est le compteur nul face à une SVI qui reçoit qui
  décide.

**Prudence.** Les règles de localisation ont été écrites en connaissant les résultats de 4.3. Ces
verdicts montrent que les entrées **suffisent**, pas que le localiseur généralise. La campagne le dira,
sur des cibles tenues hors de l'entraînement (§4.3).

## 3. Complément P7 : pertes de 1, 3 et 5 %

### 3.1 Dispositif

| | |
|---|---|
| Séries | **P7-A**, calibration, UP1-SW-SRV ; **P7-B**, validation, UP1-SW-SRV ; **P7-C**, validation, **UP1-SW-SEC** |
| Fenêtres par série | 25 de 16 s : 1 saine, puis 12 pertes (4 par intensité) chacune suivie d'une fenêtre rétablie ; ordre tourné d'un cycle à l'autre (1-3-5, 3-5-1, 5-1-3, 1-3-5) |
| Témoins | les 13 fenêtres saines et rétablies de chaque série : même durée, même charge, même topologie |
| Charge | profil T1 sur les deux sens du lien. Sur UP1-SW-SRV, 484 à 518 paquets et 72 à 77 ko par fenêtre saine ; sur UP1-SW-SEC, 480 à 499 paquets. C'est surtout la vidéo (2 images/s), plus la consultation, le DHCP, le DNS et l'intranet. |
| Règle | **au moins un accusé d'image au-delà de 0,5 s**, proposée en 4.3, **inchangée** après la calibration, et écrite dans [`regle_perte_preenregistree.json`](phase5_plan/regle_perte_preenregistree.json) à 02:04 UTC, avant les séries B et C |
| Fin de série | environnement propre ; configuration identique à la référence après chaque rétablissement ; aucune erreur |

### 3.2 Résultats

| Série | Lien | Fausses alertes | 1 % | 3 % | 5 % |
|---|---|---|---|---|---|
| P7-A, calibration | UP1-SW-SRV | 0 / 13 | 2 / 4 | 2 / 4 | 4 / 4 |
| P7-B, validation | UP1-SW-SRV | 0 / 13 | 2 / 4 | 4 / 4 | 4 / 4 |
| P7-C, validation | UP1-SW-SEC | 0 / 13 | 2 / 4 | 4 / 4 | 4 / 4 |
| **Validation (B + C)** | | **0 / 26** (IC 95 % : 0 à 0,13) | **4 / 8** (0,22 à 0,78) | **8 / 8** (0,68 à 1) | **8 / 8** (0,68 à 1) |
| Les trois séries | | 0 / 39 (0 à 0,09) | 6 / 12 (0,25 à 0,75) | 10 / 12 (0,55 à 0,95) | 12 / 12 (0,76 à 1) |

Les intervalles sont ceux de Wilson.

**Lecture :**
- **Aucune fausse alerte en 39 fenêtres témoins.** Leur accusé le plus lent arrive en 0,013 s.
- **Ce que la règle voit :** les accusés tardifs sont tous des reprises TCP, vers 1 s, parfois 2 s.
  Aucun seuil plus bas n'en voit davantage ; la règle n'a donc pas été ajustée.
- **5 % :** se détecte à chaque fenêtre.
- **3 % :** dans 10 fenêtres sur 12. Les deux manques sont dans la calibration.
- **1 % :** une fenêtre sur deux. À 2 images/s pendant 16 s, une perte de 1 % ne touche pas toujours un
  segment qui compte.
- **Effet secondaire :** le flux vidéo produit moins d'images pendant la perte (jusqu'à 24 au lieu de
  32 à 5 %), parce que la caméra attend ses accusés.
- **Autres usages :** la requête DNS unique du personnel a échoué deux fois sur 36 fenêtres en panne
  (une fois à 3 % en A, une fois à 3 % en B) ; aucun autre usage n'a bougé.

**Localisation :**
- **26 fenêtres sur 28** des fenêtres détectées restent à **5 causes, dont la vraie** : perte sur
  ACC-CAM-ENTREE, UP1-SW-SEC, UP1-SW-SRV ou ACC-NVR, ou débit plafonné sur ACC-CAM-ENTREE. Les deux
  séries le donnent sur les deux liens.
- **Les 2 autres écartent la vraie cause** : ce sont celles où le DNS a échoué. Le localiseur suppose
  qu'une dégradation ne fait échouer aucun flux. Il faudra tolérer un échec isolé d'une requête UDP.

**Où ce résultat est établi :**
- **Liens :** UP1-SW-SRV et UP1-SW-SEC, les deux uplinks du chemin vidéo, perte dans les deux sens ;
- **Trafic :** profil T1, fenêtres de 16 s, une caméra à 2 images/s, connexions HTTP courtes.

Il **ne** s'étend **pas** :
- aux liens sans flux continu (13 scénarios de perte, `X-CHARGE`) ;
- à une perte dans un seul sens ;
- à d'autres charges ou d'autres durées de fenêtre ;
- à ACC-CAM-ENTREE et ACC-NVR, qui sont sur le même chemin mais n'ont pas été balayés.

## 4. Plan chiffré de la phase 5

Généré par `python scripts/plan_phase5.py` dans [`phase5_plan/plan.json`](phase5_plan/plan.json) ; un
test vérifie qu'il est à jour.

### 4.1 Première campagne, sur la VM actuelle

| | |
|---|---|
| Cibles distinctes | **34**, toutes celles de la VM actuelle |
| Scénarios | **77** sur les 97 testables : coupure 17, extinction 17, VLAN 8, trou noir 7, SVI 7, service 7, NAT 4, ACL 4, perte 4, route 2 |
| Reportés | délai (17) et débit (3) : aucun pilote, intensité à fixer comme pour la perte |
| Profil de trafic | **T1** (celui de 4.3), plus un renouvellement de bail dans chaque fenêtre et un visiteur nouveau dans chaque fenêtre. T2 (transactions toutes les 2 s) attend `X-CHARGE`. |
| Pertes | 5 % (détection 12/12) ; 3 % en second niveau d'intensité |
| Essai | 3 fenêtres : saine, panne, rétablie, depuis un environnement propre ; 75 s (71 s mesurées en 4.3) |
| Répétitions | **6 essais par scénario** : 462 essais en panne |
| Essais sains | **60** essais de 3 fenêtres saines |
| Total | **522 essais, 1 566 fenêtres, environ 10,9 h** de VM |

**Localisation attendue a priori.** Le module a appliqué le localiseur à la prédiction de chaque
scénario, sous sa forme minimale (effets requis seulement).

| Résultat | Scénarios |
|---|---:|
| exacte | **37** |
| groupe de 2 | 34 |
| groupe de 3 | 2 |
| groupe de 5 | 4 (les pertes du chemin vidéo) |

Les groupes de 2 sont :
- hôte ≡ son lien d'accès, pour les 7 hôtes ;
- SVI ≡ VLAN retiré du seul uplink qui porte ce VLAN ;
- coupure ou trou noir d'un switch ≡ son seul VLAN retiré ;
- route par défaut ≡ route de retour, avec la coupure d'EDGE-1 ou du WAN.

C'est une borne pessimiste : en 4.3, P3 et P4 sont exacts alors que la prédiction minimale les laissait
en groupe.

### 4.2 Ce qu'apporterait chaque extension

| Extension | Scénarios débloqués (seule) | Cibles nouvelles | Scénarios mieux observés | Essais en plus (×6) | Heures en plus |
|---|---:|---:|---:|---:|---:|
| `X-HOTES` (galerie sud, caisses B à D, caméras, PC, AP-GUEST-B) | 81 | 31 | 0 | 486 | 10,1 |
| `X-CHARGE` (profil T2) | 13 | 0 | 0 | 78 | 1,6 |
| **`X-REDOND`** (DSW-2, trunk, 8 uplinks de secours, EDGE-2, bascule) | **11** | **11** | 0 | 66 | 1,4 |
| `X-SVI` (VLAN non routés) | 10 | 0 | 0 | 60 | 1,2 |
| `X-SUP` (VLAN 90, PC-IT, sondes) | 1 | 1 | **204** | 6 | 0,1 |
| `X-FLUX` (postes d'administration et boutiques) | 0 | 0 | 68 | 0 | 0 |
| `X-CTRL` (BPDU et passerelle par port) | 0 | 0 | 36 | 0 | 0 |
| `X-SONDE-BORD` | 0 | 0 | 17 | 0 | 0 |
| `X-SONDE-2` | 0 | 0 | 10 | 0 | 0 |

**DSW-2 et les liens de secours.**
- `X-REDOND` ajoute les 11 cibles de secours. Seules, 9 d'entre elles (les 8 coupures d'uplinks de
  secours et celle d'EDGE-2) restent **invisibles par conception** : il leur faut `X-CTRL` ou
  `X-SONDE-BORD` pour être observées.
- Surtout, `X-REDOND` **change le sens** de 7 scénarios déjà dans la campagne : les 6 coupures d'uplinks
  principaux et l'extinction de DSW-1. Ils deviennent des reconvergences au lieu d'isolements.
- Ces 7 scénarios devront être **recollectés** après l'extension, et non mélangés avec ceux de la VM
  actuelle.
- Enfin, `X-SUP` est l'extension qui améliore le plus l'observation (204 scénarios). Elle demande en
  retour de revoir H-OOB : la gestion passerait en bande.

### 4.3 Partage entraînement / test

- **Unité de partage : l'essai.** Ses trois fenêtres vont toujours ensemble, ce que vérifie un test.
  L'identifiant de l'essai dans les entrées est opaque.
- **Test A, même scénario, essais nouveaux :** pour chaque scénario, les 2 derniers de ses 6 essais
  (rang tiré d'un hachage de l'identifiant).
- **Test B, cible inédite :** tous les essais de 5 cibles tenues hors de l'entraînement, une par rôle
  qui en compte au moins deux dans la VM : ACC-AP-GUEST-A, AP-GUEST-A, SRV-APP, SW-SRV, UP1-SW-ADM.
- **Essais sains :** 1 sur 5 en test A.
- **Bilan :** 319 essais d'entraînement, 155 en test A, 48 en test B.

Le plan donne la partie de chaque essai avant toute collecte. Le partage ne dépend donc pas des
résultats.

## 5. Recommandation pour la première campagne

**Périmètre :**
- les 77 scénarios du §4.1 sur les 34 cibles de la VM actuelle, profil T1, 6 essais par scénario et 60
  essais sains, soit environ 11 h ;
- perte à 5 % sur le chemin vidéo ;
- délai et débit après un balayage du même type que P7.

**Avant de lancer :**
1. **Faire traverser le réseau aux journaux** jusqu'au collecteur, pour remplacer le modèle de collecte.
   Vérifier sur un essai par famille que la disponibilité réelle égale celle du modèle.
2. **Mettre le renouvellement de bail et le visiteur nouveau dans chaque fenêtre** (profil T1). Ne rien
   lancer dans un seul essai.
3. **Contrôler le mécanisme** des familles jamais pilotées (SVI, route, autres services, autres règles
   d'accès) : un essai chacune, comme P1 à P8, avant la série.
4. **Tirer l'ordre des essais au hasard** et ne garder dans les entrées ni numéro ni ordre de fenêtre.

**Ambiguïtés acceptées, étiquetées comme groupes :**
- hôte ≡ son lien d'accès (7 groupes, dont P2) : le niveau atteignable est le segment ;
- uplink coupé ≡ son seul VLAN retiré (P1), et SVI ≡ VLAN retiré du seul uplink qui le porte ;
- route par défaut ≡ route de retour ≡ coupure d'EDGE-1 ou du WAN ;
- les pertes le long du chemin vidéo (5 causes) : on attend la détection, pas la localisation.

**Limites restantes :**
- la séparation extinction / trou noir repose sur **H-OOB** ;
- 1 % de perte n'est détecté qu'une fenêtre sur deux ;
- aucune perte n'est mesurable hors du chemin vidéo sans `X-CHARGE` ;
- le localiseur est écrit à partir de 4.3 et doit être jugé sur le test B ;
- un seul hôte par switch d'accès dans la VM, donc pas de galerie comparable sans `X-HOTES` ;
- la redondance (`X-REDOND`) changera 7 scénarios de la campagne ;
- les pannes simultanées, intermittentes ou progressives restent hors périmètre.

## 6. Reproduire

```powershell
python scripts/enterprise_diagnostic_inputs.py spec
python scripts/enterprise_diagnostic_inputs.py evaluate data/validation/enterprise_fault_pilots/20261206T011527Z
python scripts/enterprise_diagnostic_inputs.py sweep data/validation/enterprise_loss_sweep/20261206T015536Z
python scripts/plan_phase5.py --check
python -m unittest tests.test_enterprise_diagnostic_inputs
```

Dans la VM, en root, depuis une copie de `scripts/` et du catalogue :

```bash
python3 scripts/enterprise_fault_pilots.py pilot P7-B --out /tmp/smf_sweep/<horodatage>/P7-B
```
