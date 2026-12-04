# Proposition de topologie SmartMall Enterprise (v0)

**Statut :** première proposition, 4 décembre 2026. Document de conception à relire.
- **Principe :** la relation avec la maquette Cisco est fixée par [D-004](DECISIONS.md). La maquette
  est une référence, pas une contrainte ; chaque écart doit être justifié et tracé.
- **Contenu :** cette proposition suit l'option B de
  [`TOPOLOGY_REFERENCE.md`](TOPOLOGY_REFERENCE.md) §6, soit un **noyau Cisco plus des extensions
  justifiées**. Chaque écart (E-xx) reste à valider individuellement.
- **Cibles :** le catalogue par rôle et par zone est dans [`TARGET_CATALOG.md`](TARGET_CATALOG.md).

Aucune configuration et aucune campagne ne sont produites à cette étape.

## Convention : faits et hypothèses

Chaque élément porte une étiquette :

| Étiquette | Sens |
|---|---|
| **[F]** fait documenté | Repris du cahier des charges Cisco (CDC v3.0, §), de la maquette `.pkt`, du compte rendu Cisco du 3 décembre ou du code du dépôt. La source est citée |
| **[D]** déduit | Conséquence directe de faits [F] (par exemple un chemin calculé depuis la configuration). Pas encore observé ; à vérifier |
| **[HC-xx]** hypothèse de conception | Choix proposé ici, à valider. Les écarts avec la maquette Cisco sont numérotés **E-xx** en §6. Le préfixe HC évite la confusion avec les hypothèses de recherche H-xx de [`RESEARCH_QUESTIONS.md`](RESEARCH_QUESTIONS.md), qui se vérifient par des mesures |

## 1. Zones, utilisateurs et services

| Zone | Utilisateurs et équipements | Services utilisés | Accès | Source |
|---|---|---|---|---|
| Administration | direction, personnel ; 2 PC | intranet, messagerie, DNS interne | interne contrôlé | [F] CDC §2.1, §3.3 |
| Wi-Fi personnel | employés ; 1 AP, portables | intranet, DNS, Web autorisé | interne restreint | [F] CDC §2.1, §6.1 |
| Commerces | vendeurs ; 1 PC par boutique | Web métier, FTP, messagerie (SRV-APP) | interne limité, boutiques isolées entre elles | [F] CDC §2.1, §7.1 |
| Caisses (POS) | terminaux de paiement simulés ; 1 par boutique | service externe de test seulement (DNS, HTTP vers SRV-EXTERNAL) | strictement restreint | [F] CDC §2.1, §7.1 |
| Exploitation | technicien IT (PC-IT), imprimante | SSH vers les équipements, supervision | privilégié | [F] CDC §2.1 ; supervision : [HC-05] |
| Salle serveurs | SRV-APP (Web, FTP, mail), SRV-INFRA (DHCP, DNS) | fournit les services internes | — | [F] CDC §3.3, §5.1 ; salle séparée : [HC-02] |
| Wi-Fi visiteurs | clients ; 2 AP (galerie, restauration) | DNS et Web externes | externe uniquement | [F] CDC §2.1, §6.1 |
| Sécurité / vidéo | agent de sécurité (PC-SEC), caméras | consultation des caméras ; enregistrement vidéo | réservé à l'opérateur | [F] CDC §2.1, §6.2 ; enregistreur : [HC-04] |
| Bâtiment / IoT | passerelle IoT, fumée, sirène, porte de parking | automatismes locaux | cloisonné | [F] CDC §2.1, §6.2 |
| Bordure / Internet simulé | R-EDGE (NAT), R-ISP, SRV-EXTERNAL | sortie Internet, site et services externes de test | — | [F] CDC §3.1, §4.3 |

## 2. Flux principaux

| # | Flux | Nature | Source |
|---|---|---|---|
| F-POS | Caisse → service externe de paiement (SRV-EXTERNAL) via NAT | courts échanges DNS + HTTP, critiques pour l'activité | [F] CDC §5.2, §7.1 ; ACL 10 du `.pkt` |
| F-VID | Caméra → enregistreur vidéo, en continu ; consultation depuis PC-SEC | flux soutenu, le plus lourd du réseau | caméras et PC-SEC : [F] CDC §6.2 ; enregistreur et débit : [HC-04] |
| F-SUP | PC-IT → adresses de gestion des switches, passerelles et hôtes | sondes ICMP périodiques | SSH de PC-IT : [F] CDC §5.2 ; sondes de supervision : [HC-05] |
| F-ADM | PC-ADM1 → SRV-INFRA (DNS) puis SRV-APP (HTTP) | interactif | [F] CDC §5.2 |
| F-COM | PC-SHOP-A → SRV-APP (FTP) ; mail boutique → administration | transferts ponctuels | [F] CDC §5.2 |
| F-WIFI | Invités → SRV-EXTERNAL via NAT ; DHCP via relais | Web, baux DHCP | [F] CDC §4.5, §5.2 |
| F-IOT | Fumée → passerelle → sirène ; commande de porte | local à la passerelle | [F] CDC §6.3 |

Ordres de grandeur à confirmer par l'état de l'art (T-06) **[HC-04]** :
- vidéo de quelques Mb/s par caméra ;
- échanges de caisse de quelques kilo-octets ;
- sondes de supervision de quelques paquets par cible et par fenêtre.

## 3. Schéma physique proposé

Légende :
- trait plein : lien qui transmet en régime normal ;
- pointillé : lien de secours, bloqué par le spanning tree ou route de secours ;
- double trait : trunk entre distributions.

Les éléments ajoutés par rapport à Cisco sont marqués ★.

```mermaid
flowchart TB
  subgraph WAN["Internet simulé [F]"]
    SRVEXT["SRV-EXTERNAL"]
    RISP["R-ISP"]
  end
  REDGE["R-EDGE<br/>NAT/PAT"]
  DSW1["DSW-1<br/>racine STP, HSRP actif"]
  DSW2["DSW-2<br/>secondaire, HSRP standby"]
  SRVEXT --- RISP --- REDGE
  REDGE ---|Gi0/0| DSW1
  REDGE -.-|"Gi0/2, route de secours"| DSW2
  DSW1 ===|trunk| DSW2

  subgraph ADM["Administration"]
    SWADM["SW-ADM"]
    PCADM["PC-ADM1, PC-ADM2"]
    APSTAFF["AP-STAFF"]
  end
  subgraph CN["Galerie nord ★"]
    SWCOMN["SW-COM-N ★"]
    SHOPN["PC-SHOP-A, POS-A<br/>PC-SHOP-C ★, POS-C ★"]
  end
  subgraph CS["Galerie sud ★"]
    SWCOMS["SW-COM-S ★"]
    SHOPS["PC-SHOP-B, POS-B<br/>PC-SHOP-D ★, POS-D ★"]
  end
  subgraph OPS["Exploitation"]
    SWOPS["SW-OPS"]
    PCIT["PC-IT (supervision ★)<br/>PRN-OPS"]
  end
  subgraph SRV["Salle serveurs ★"]
    SWSRV["SW-SRV ★"]
    SERV["SRV-APP, SRV-INFRA<br/>NVR ★"]
  end
  subgraph WIFI["Wi-Fi visiteurs"]
    SWWIFI["SW-WIFI"]
    APG["AP-GUEST-A, AP-GUEST-B"]
  end
  subgraph SEC["Sécurité ★ (séparée de l'IoT)"]
    SWSEC["SW-SEC"]
    CAMS["PC-SEC<br/>CAM-ENTREE, CAM-PARKING, CAM-GALERIE ★"]
  end
  subgraph IOT["Bâtiment / IoT ★ (séparé de la sécurité)"]
    SWIOT["SW-IOT ★"]
    IOTGW["IOT-GW<br/>(SMOKE-1, SIREN-1, DOOR-PARKING)"]
  end

  DSW1 --- SWADM & SWCOMN & SWCOMS & SWOPS & SWSRV & SWWIFI & SWSEC & SWIOT
  DSW2 -.- SWADM & SWCOMN & SWCOMS & SWOPS & SWSRV & SWWIFI & SWSEC & SWIOT
  SWADM --- PCADM & APSTAFF
  SWCOMN --- SHOPN
  SWCOMS --- SHOPS
  SWOPS --- PCIT
  SWSRV --- SERV
  SWWIFI --- APG
  SWSEC --- CAMS
  SWIOT --- IOTGW
```

**Inventaire de la proposition**

| Élément | Nombre | Origine |
|---|---:|---|
| Routeurs (R-EDGE, R-ISP) et SRV-EXTERNAL | 3 | [F] Cisco |
| Distributions L3 (DSW-1, DSW-2) | 2 | [F] Cisco |
| Switches d'accès | 8 | 5 Cisco, dont SW-COM et SW-SEC-IOT dédoublés, + SW-SRV ([HC-01], [HC-02], [HC-03]) |
| Hôtes filaires | 23 | 17 Cisco (dont 3 AP, 2 caméras, IOT-GW) + 6 ajoutés : PC-SHOP-C, PC-SHOP-D, POS-C, POS-D, NVR, CAM-GALERIE ; voir §6 |
| Liens filaires | 44 | 1 WAN + 1 externe + 2 bordure + 1 trunk + 16 uplinks + 23 accès |
| Éléments filaires de la topologie | 80 (36 nœuds + 44 liens) | dont 77 candidats au diagnostic côté centre, hors R-ISP, SRV-EXTERNAL et leur lien ; voir [`TARGET_CATALOG.md`](TARGET_CATALOG.md) §1. À comparer : Cisco 59 éléments, LARGE 78 |

Les clients sans fil et les objets IoT derrière la passerelle ne sont pas comptés. Leur
représentation reste ouverte (Q-18).

## 4. Schéma logique proposé

Le plan d'adressage et les VLAN de Cisco sont **gardés tels quels [F]** (CDC §4.1) :
- réseau 10.20.0.0/16 ;
- passerelle .1 virtuelle (HSRP) ;
- SVI .2 sur DSW-1 et .3 sur DSW-2 ;
- VLAN natif 999 ;
- gestion sur le VLAN 90.

Ajouts **[HC-01]** :
- VLAN 23 SHOP_C et 24 SHOP_D, en 10.20.23.0/27 et 10.20.24.0/27 ;
- VLAN 33 POS_C et 34 POS_D, en 10.20.33.0/28 et 10.20.34.0/28.

Ces valeurs suivent la logique de numérotation du CDC.

```mermaid
flowchart LR
  subgraph L3["Distribution L3 : SVI + passerelle virtuelle .1 (HSRP) [F]"]
    GW["DSW-1 (.2, actif) / DSW-2 (.3, standby)"]
  end
  subgraph VL["VLAN d'accès"]
    V10["10 ADMIN /27"]
    V2X["21, 22 [F] · 23, 24 ★ SHOP /27"]
    V3X["31, 32 [F] · 33, 34 ★ POS /28"]
    V40["40 OPERATIONS /27"]
    V50["50 GUEST_WIFI /24"]
    V55["55 STAFF_WIFI /27"]
    V60["60 SERVICES /27"]
    V70["70 IOT_CTRL /27"]
    V80["80 CAMERAS /27 (+ NVR ★)"]
    V81["81 SEC_OPER /27"]
    V90["90 MGMT /27 (switches)"]
  end
  V10 & V2X & V3X & V40 & V50 & V55 & V60 & V70 & V80 & V81 & V90 --- GW
  GW -->|"10.255.0.0/30 et .4/30, routes statiques [F]"| REDGE["R-EDGE<br/>NAT : 31, 32 (+33, 34 ★), 50, 55 [F]"]
  REDGE -->|"198.51.100.0/30 [F]"| RISP["R-ISP"]
  RISP -->|"203.0.113.0/24 [F]"| SRVEXT["SRV-EXTERNAL 203.0.113.10"]
```

**Règles de filtrage.** La matrice du CDC §7.1 est **gardée [F]**, avec une exception :
**[HC-05]** autorise des sondes ICMP depuis PC-IT (VLAN 40) vers la gestion (90), les passerelles et
les hôtes (voir E-05).

**Adresses de gestion.**
- **[F]** Les adresses existantes sont conservées : DSW 10.20.90.2 et .3, puis .11 à .15 pour les
  cinq switches d'accès Cisco. SW-COM devient SW-COM-N (.12) et SW-SEC-IOT devient SW-SEC (.15).
- **[HC-01 à HC-03]** Nouvelles adresses : SW-COM-S .16, SW-SRV .17, SW-IOT .18.

## 5. Trajets

Les trajets sont **[D] déduits** de la configuration : racine STP et HSRP actif sur DSW-1, uplinks
vers DSW-2 bloqués (constaté le 3 décembre), routes de R-EDGE et des DSW. Aucun n'a encore été
observé dans un émulateur.

### 5.1 Transaction de caisse (POS-A → service de paiement externe)

```mermaid
flowchart LR
  POS["POS-A<br/>VLAN 31"] --> SWN["SW-COM-N"]
  SWN -->|uplink principal| D1["DSW-1<br/>passerelle .1, SVI 31"]
  D1 -->|"route par défaut<br/>10.255.0.1"| RE["R-EDGE<br/>NAT ACL 10"]
  RE --> RI["R-ISP"] --> EXT["SRV-EXTERNAL"]
  SWN -.->|"secours A : uplink débloqué"| D2["DSW-2"]
  D2 -.->|"trunk (passerelle toujours DSW-1)"| D1
  D2 -.->|"secours B : DSW-1 en panne<br/>HSRP bascule, route de secours R-EDGE"| RE
```

| Situation | Chemin | Statut |
|---|---|---|
| Normal | POS-A → SW-COM-N → DSW-1 → R-EDGE (NAT) → R-ISP → SRV-EXTERNAL | [D] |
| Coupure de l'uplink SW-COM-N–DSW-1 | RSTP débloque l'uplink vers DSW-2. Le trafic remonte par DSW-2, traverse le trunk et ressort par DSW-1, qui reste la passerelle | [D], test CDC T-22 |
| Panne de DSW-1 | HSRP passe sur DSW-2, DSW-2 devient racine, et R-EDGE utilise sa route de secours (distance 10) vers DSW-2 | [D] ; HSRP configuré [F], bascule non testée (CDC T-23) |
| Coupure du lien DSW-1–R-EDGE, DSW-1 vivant | **Pas de secours dans la maquette.** DSW-1 reste passerelle active (pas de suivi d'interface HSRP) et n'a qu'une route par défaut, via ce lien. Le trafic vers l'extérieur est perdu | [D] depuis le `.pkt` : pas de `track`, une seule route par défaut ; voir E-08 |
| Panne de R-EDGE ou du WAN | Pas de secours, comme prévu | [F] CDC §4.6, §7.3 |

### 5.2 Flux vidéo (CAM-ENTREE → NVR, et consultation depuis PC-SEC)

```mermaid
flowchart LR
  CAM["CAM-ENTREE<br/>VLAN 80"] --> SWS["SW-SEC"]
  SWS -->|"uplink principal<br/>VLAN 80, commuté (L2)"| D1["DSW-1"]
  D1 -->|"VLAN 80, commuté"| SWR["SW-SRV ★"] --> NVR["NVR ★<br/>VLAN 80"]
  PCS["PC-SEC<br/>VLAN 81"] --> SWS
  SWS --> D1
  D1 -->|"routé 81 → 80<br/>(ACL : autorisé [F])"| SWR
  SWS -.->|"secours : uplink débloqué"| D2["DSW-2"]
  D2 -.->|trunk| D1
```

| Situation | Chemin | Statut |
|---|---|---|
| Enregistrement | CAM-ENTREE → SW-SEC → DSW-1 → SW-SRV → NVR, dans le VLAN 80, sans routage | [D] avec [HC-02], [HC-04] |
| Consultation | PC-SEC → SW-SEC → DSW-1 (routage 81 → 80) → SW-SRV → NVR | [D] ; flux PC-SEC → caméras autorisé : [F] CDC §7.1 |
| Coupure de l'uplink SW-SEC–DSW-1 ou SW-SRV–DSW-1 | Passage par DSW-2 puis le trunk ; le VLAN 80 reste commuté | [D] |
| Panne de DSW-1 | DSW-2 devient racine et passerelle ; la vidéo reste dans le VLAN 80, via DSW-2 | [D] |

Avec l'enregistreur en salle serveurs, la vidéo, flux le plus lourd, traverse la distribution. Ce
choix rend observables les uplinks et la distribution, et il correspond à une salle serveurs
centralisée **[HC-02]**. L'alternative serait un enregistreur local sur SW-SEC, où la vidéo resterait
sur un seul switch ; elle est comparée en E-04.

### 5.3 Sonde de supervision (PC-IT → gestion des switches)

```mermaid
flowchart LR
  IT["PC-IT<br/>VLAN 40"] --> SWO["SW-OPS"]
  SWO -->|uplink principal| D1["DSW-1<br/>routage 40 → 90"]
  D1 -->|"trunk vers l'accès, VLAN 90"| SWX["SW-COM-N<br/>10.20.90.12"]
  D1 ==>|"trunk DSW, VLAN 90"| D2["DSW-2<br/>10.20.90.3"]
  D1 --> GW["passerelles .1/.2/.3"]
  SWX -.->|"secours : si le trunk DSW est coupé,<br/>DSW-2 est rejoint par un uplink<br/>d'accès débloqué"| D2
```

| Situation | Chemin | Statut |
|---|---|---|
| Sonde vers un switch d'accès | PC-IT → SW-OPS → DSW-1 (routage 40 → 90) → trunk → switch ciblé (SVI 90) | [D] ; adresses de gestion : [F] `.pkt` |
| Sonde vers DSW-2 | PC-IT → SW-OPS → DSW-1 → trunk DSW-1–DSW-2 → SVI 90 de DSW-2 | [D] |
| Trunk DSW-1–DSW-2 coupé | RSTP rattache DSW-2 par un uplink d'accès jusque-là bloqué ; DSW-2 reste joignable par un autre chemin | [D], à confirmer avec le prédicteur |
| Uplink bloqué en panne | Aucune sonde ne le voit (pas de trafic). Seuls les compteurs (BPDU) peuvent le montrer | [D], limite connue (hypothèse de recherche H-01) |

C'est le seul flux qui rend DSW-2 et le trunk observables dans la conception de base. Il
répond à l'angle mort identifié dans [`TOPOLOGY_REFERENCE.md`](TOPOLOGY_REFERENCE.md) §5.

## 6. Écarts avec la maquette Cisco

| ID | Écart | Justification | Prix et risque | Hypothèse |
|---|---|---|---|---|
| E-01 | SW-COM est dédoublé en deux galeries (nord, sud), avec deux boutiques et deux caisses chacune | Un centre commercial a plusieurs ailes. Plusieurs instances de chaque classe de position (accès boutique, accès caisse, uplink de galerie) sont nécessaires pour la généralisation à une cible inédite (revue de LARGE, axes 1 et 2) | Le CDC §1.1 demande « deux commerces représentatifs, sans duplication artificielle ». C'est donc **un écart assumé**, autorisé dans son principe par D-004 (Q-20) | [HC-01] |
| E-02 | Une salle serveurs (SW-SRV) est séparée de l'exploitation (SW-OPS) | Pratique courante : les serveurs ont leur propre switch. Cela crée une classe de position « accès serveur » distincte et un point de passage pour la vidéo et les services | Un switch et deux uplinks de plus | [HC-02] |
| E-03 | SW-SEC-IOT est séparé en SW-SEC (vidéo) et SW-IOT (bâtiment) | Le flux vidéo soutenu et les automatismes de sécurité incendie ont des contraintes différentes. Les deux systèmes sont souvent distincts dans un bâtiment | Un switch et deux uplinks de plus | [HC-03] |
| E-04 | Un enregistreur vidéo (NVR) en VLAN 80, en salle serveurs, et une troisième caméra | Le CDC prévoit des caméras mais aucune destination d'enregistrement. Un NVR donne au flux vidéo une destination réaliste et un trajet à travers la distribution. Alternative : NVR local sur SW-SEC, plus simple, mais la vidéo ne traverserait aucun uplink | Ajoute la charge principale du réseau ; débit à fixer (T-08) | [HC-04] |
| E-05 | PC-IT devient une station de supervision : sondes ICMP vers les adresses de gestion, les passerelles et les hôtes | Avec les ACL du CDC, les sondes « toutes paires d'hôtes » de LARGE ne sont pas réalistes. Une station centrale est la pratique courante, et c'est le seul moyen réaliste de voir DSW-2 et le trunk | Exception à la matrice §7.1, limitée à l'ICMP depuis le VLAN 40 | [HC-05] |
| E-06 | **Conditionnel :** répartir les groupes de VLAN entre DSW-1 et DSW-2 (racine et HSRP actif alignés par groupe) | Supprimerait le switch de secours pur : chaque distribution porterait du trafic, comme dans une conception d'entreprise équilibrée | **Non émulable aujourd'hui :** OVS RSTP n'a qu'une instance (Q-19, T-01b). Sans solution, on garde le comportement Cisco et on compte sur E-05 | [HC-06] |
| E-07 | Wi-Fi représenté en filaire (AP et clients) | L'émulateur n'a pas de radio (pas de Mininet-WiFi) | Les phénomènes radio sont hors périmètre ; à expliciter dans le rapport (Q-18) | [HC-07] |
| E-08 | Secours de la sortie de DSW-1 : suivi de l'interface vers R-EDGE dans HSRP, ou route par défaut de secours via DSW-2 | Dans la maquette, la coupure DSW-1–R-EDGE coupe l'accès externe alors que DSW-2 et son lien sont disponibles (§5.1) | Un réglage de configuration ; à proposer à l'équipe Cisco plutôt qu'à imposer | [HC-08] |

**Ce qui ne change pas [F] :**
- distribution L3 à deux switches, trunk entre eux, double uplink par switch d'accès ;
- racine DSW-1 ;
- HSRP, routes statiques et route de secours de R-EDGE ;
- NAT et ACL 10, plan VLAN et IP, VLAN natif 999, gestion en VLAN 90 ;
- bordure et FAI simulés ;
- matrice de filtrage (hors E-05).

Un noyau égal à la maquette reste extractible : on retire E-01 à E-05, on refusionne les switches
dédoublés, et on retrouve la maquette.

## 7. Questions ouvertes par cette proposition

- **Q-20 :** le dédoublement des galeries (E-01) est-il acceptable au regard du CDC §1.1 ?
- **Q-21 :** l'enregistreur doit-il être central (E-04) ou local ? Avec quel débit par caméra ?
- **E-06** dépend de Q-19 et de T-01b.
- **E-05** dépend de Q-17.
- Les nombres de boutiques et de caméras sont des valeurs de départ. Ils seront revus avec Q-02 et
  Q-13 (couverture et volume).
