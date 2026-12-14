# Catalogue des cibles de diagnostic (T-03, topologie v1)

**Statut :** 4 décembre 2026.
- **Base :** établi sur la v0 de [`TOPOLOGY_PROPOSAL.md`](TOPOLOGY_PROPOSAL.md), puis aligné sur la
  v1, qui intègre les choix de [D-005](DECISIONS.md).
- **Périmètre :** la v1 ne change pas les éléments filaires. Les 80 éléments et les 77 candidats
  sont donc inchangés.
- **Mise à jour :** le catalogue est à refaire si la topologie change. Il ne fixe pas encore le nombre de pannes à injecter
(Q-13) ni le catalogue complet des familles de pannes (T-07).

**Étiquettes** (mêmes conventions que la proposition) :
- **[F]** fait documenté ;
- **[D]** déduit des configurations, pas encore observé : à confirmer avec le prédicteur (T-17) ;
- **[HC-xx]** hypothèse de conception. HC-01 à HC-08 et HC-12 (parking) sont dans la proposition ;
  HC-09 à HC-11 sont introduites ici.
- **H-xx** désigne une hypothèse de recherche de [`RESEARCH_QUESTIONS.md`](RESEARCH_QUESTIONS.md).

## 1. Périmètre des 80 éléments

La topologie compte **80 éléments filaires** : 36 nœuds et 44 liens.

| Inclus dans les 80 | Exclus des 80 |
|---|---|
| Routeurs, switches, hôtes filaires et câbles de la proposition | Clients sans fil (STAFF-1, GUEST-1, GUEST-2), dont la représentation reste ouverte (Q-18) |
| | **Équipements locaux au contrôleur IOT-GW [HC-12]** : lecteur de badge, barrière DOOR-PARKING et son capteur de position, SMOKE-1, SIREN-1. Ils ne sont reliés à aucun switch ; ce ne sont ni des nœuds ni des liens du réseau |
| R-ISP, SRV-EXTERNAL et leur lien, qui donnent une destination aux flux sortants | Éléments logiques : VLAN, SVI, passerelles virtuelles, règles NAT et ACL. Leurs pannes seront des familles de pannes de couche 3 (T-07), pas des éléments |

**Candidats au diagnostic : 77 [HC-09].** On retire R-ISP, SRV-EXTERNAL et leur lien :
- ils appartiennent au fournisseur et à Internet, pas au centre commercial ;
- vus de l'intérieur, leurs pannes sont indiscernables d'une panne du lien WAN : seul « l'extérieur
  ne répond plus » est visible.

Le lien WAN R-EDGE–R-ISP reste candidat, car c'est l'accès du centre.

Les 77 candidats comptent 34 nœuds (R-EDGE, 2 distributions, 8 switches d'accès, 23 hôtes) et
43 liens.

## 2. Comptage par zone

| Zone | Switch d'accès | Hôtes | Liens d'accès | Uplinks (principal + secours) | Éléments |
|---|---|---|---:|---:|---:|
| Administration | SW-ADM | PC-ADM1, PC-ADM2, AP-STAFF | 3 | 2 | 9 |
| Galerie nord | SW-COM-N | PC-SHOP-A, POS-A, PC-SHOP-C, POS-C | 4 | 2 | 11 |
| Galerie sud | SW-COM-S | PC-SHOP-B, POS-B, PC-SHOP-D, POS-D | 4 | 2 | 11 |
| Exploitation | SW-OPS | PC-IT, PRN-OPS | 2 | 2 | 7 |
| Salle serveurs | SW-SRV | SRV-APP, SRV-INFRA, NVR | 3 | 2 | 9 |
| Wi-Fi visiteurs | SW-WIFI | AP-GUEST-A, AP-GUEST-B | 2 | 2 | 7 |
| Sécurité | SW-SEC | PC-SEC, CAM-ENTREE, CAM-PARKING, CAM-GALERIE | 4 | 2 | 11 |
| Bâtiment / IoT | SW-IOT | IOT-GW | 1 | 2 | 5 |
| **Sous-total zones** | 8 | 23 | 23 | 16 | **70** |
| Cœur | — | DSW-1, DSW-2, trunk DSW-1–DSW-2 | — | — | 3 |
| Bordure | — | R-EDGE, liens R-EDGE–DSW-1 et R-EDGE–DSW-2, lien WAN | — | — | 4 |
| **Candidats** | | | | | **77** |
| Externe, hors candidats [HC-09] | — | R-ISP, SRV-EXTERNAL, leur lien | — | — | 3 |
| **Topologie** | | | | | **80** |

## 3. Comment lire les tableaux par rôle

**Familles de pannes**
- **Disponibles aujourd'hui [F]** (`src/smartmall/scenarios.py`, moteur générique de l'époque, retiré de `main` et conservé au tag `pre-release-restructure`) :
  - liens : coupure, délai, perte et débit (`LINK_FAILURE`, `LINK_DELAY`, `LINK_LOSS`,
    `LINK_BANDWIDTH`) ;
  - nœuds : `NODE_FAILURE` ;
  - switches : `SWITCH_BLACKHOLE`.
- **Contraintes déjà mesurées sur les liens entre switches [F]** (LARGE Phase 3) : perte au plus
  5 %, pas de congestion.
- **Futures, à définir (T-07) :** pannes de couche 3 et de services (passerelle, NAT, route, DHCP
  ou DNS, ACL). Elles demandent d'abord un nœud routeur dans le moteur.

**Comparables si une cible est réservée au test** (test « cible inédite ») :
- **fort :** même rôle, même type de zone, mêmes flux (ex. galerie nord et galerie sud) ;
- **moyen :** même rôle, mais zone ou flux différents (ex. SW-ADM et SW-SEC) ;
- **aucun :** rôle unique dans la topologie. Réserver cette cible au test revient à tester un
  **rôle** inédit, pas une cible inédite.

**Canaux d'observation, en régime normal :**
- **PC-IT** : sondes ICMP de la station de supervision (HC-05). Elles visent les adresses de gestion
  (VLAN 90), les passerelles et les hôtes.
- **Flux métier** : les flux du §2 de la proposition.
- **Compteurs** : débits et paquets par interface (G2), y compris le trafic de contrôle (BPDU,
  messages HSRP). L'état administratif et la porteuse (G3) restent exclus des entrées.

## 4. Tableaux par rôle

### 4.1 Nœuds (34 candidats)

| Rôle | Instances | Nb | Familles possibles | Comparables | PC-IT | Flux métier | Compteurs |
|---|---|---:|---|---|---|---|---|
| Routeur de bordure | R-EDGE | 1 | extinction (futur nœud routeur), NAT et route (T-07) | aucun | adresse intérieure 10.255.0.1 [D] | caisses, invités vers l'extérieur | ports Gi0/1 des DSW |
| Distribution active | DSW-1 | 1 | extinction, trou noir, passerelle (T-07) | aucun | gestion .2, passerelles | tous les flux inter-VLAN et sortants | tous ses ports |
| Distribution de secours | DSW-2 | 1 | extinction, trou noir à définir pour un switch L3 | aucun ; E-06 lui donnerait DSW-1 comme comparable | gestion 10.20.90.3 : **seul canal** | aucun en régime normal [D] | trunk et uplinks bloqués : contrôle seulement |
| Accès galerie | SW-COM-N, SW-COM-S | 2 | extinction, trou noir | **fort** (l'autre galerie) | gestion .12 / .16, et ses hôtes | caisses, boutiques vers SRV-APP | oui |
| Accès autres zones | SW-ADM, SW-OPS, SW-SRV, SW-WIFI, SW-SEC, SW-IOT | 6 | extinction, trou noir | moyen | gestion et hôtes ; **SW-OPS porte PC-IT** (voir §7) | selon la zone ; pour SW-IOT, seulement la commande distante de la barrière et son retour de position (F-PARK) | oui ; faible pour SW-IOT (échanges courts) |
| Caisses | POS-A à POS-D | 4 | extinction | **fort** | oui (HC-05) | sa propre transaction | port d'accès |
| PC | PC-ADM1, PC-ADM2, PC-SHOP-A à D, PC-SEC | 7 | extinction | fort (ADM entre eux, boutiques entre elles) ; moyen sinon | oui | ADM et boutiques vers les serveurs ; PC-SEC vers le NVR, et commande de la barrière vers IOT-GW | port d'accès |
| Serveurs | SRV-APP, SRV-INFRA, NVR | 3 | extinction ; service arrêté (T-07) | moyen | oui | destination de la plupart des flux internes | ports d'accès chargés |
| Points d'accès | AP-STAFF, AP-GUEST-A, AP-GUEST-B | 3 | extinction | fort (AP invités) ; moyen (AP personnel) | à définir : un AP Packet Tracer n'a pas d'adresse [F], représentation ouverte (HC-07) | invités, personnel | port d'accès |
| Caméras | CAM-ENTREE, CAM-PARKING, CAM-GALERIE | 3 | extinction | **fort** | oui | vidéo continue vers le NVR | port d'accès chargé |
| Imprimante | PRN-OPS | 1 | extinction | moyen (hôte générique) | oui | aucun flux défini (T-08) | faible |
| Passerelle IoT | IOT-GW | 1 | extinction | moyen (hôte générique) ; aucun du même type | oui (10.20.70.10 [F]) | commande distante de la barrière et retour de position avec PC-SEC (F-PARK). Le badge et la règle fumée → sirène restent locaux, sans trafic réseau | faible |
| Station de supervision | PC-IT | 1 | extinction | aucun : sa panne fait taire toutes les sondes, signature unique | c'est la source des sondes | SSH | port d'accès |

### 4.2 Liens (43 candidats)

| Rôle | Instances | Nb | Familles possibles | Comparables | PC-IT | Flux métier | Compteurs |
|---|---|---:|---|---|---|---|---|
| WAN | R-EDGE–R-ISP | 1 | coupure, délai, perte, débit | aucun | non : le VLAN 40 n'est pas traduit par le NAT [F ACL 10] | caisses, invités | ports de R-EDGE, si collectés |
| Bordure active | R-EDGE–DSW-1 | 1 | idem | aucun | sonde vers 10.255.0.1 [D] | tous les flux sortants | oui |
| Bordure de secours | R-EDGE–DSW-2 | 1 | idem | aucun | seulement avec une sonde vers 10.255.0.6 [D, HC-10] | aucun en régime normal | presque rien : port routé sans protocole |
| Trunk entre distributions | DSW-1–DSW-2 | 1 | coupure ; délai, perte ≤ 5 % | aucun | traversé par la sonde vers DSW-2 | aucun en régime normal [D] | contrôle seulement (BPDU, HSRP) |
| Uplink principal | un par switch d'accès | 8 | coupure ; délai, perte ≤ 5 % ; pas de congestion | fort (galeries) ; moyen sinon | traversé par la sonde vers le switch et ses hôtes ; celui de SW-OPS porte toutes les sondes | flux de la zone | oui |
| Uplink de secours (bloqué) | un par switch d'accès | 8 | coupure (une dégradation n'a pas d'effet tant qu'il est bloqué) | fort entre eux : tous silencieux | **non** [D] | non | BPDU seulement, comme L40 dans LARGE |
| Lien d'accès | un par hôte | 23 | coupure, délai, perte, débit | moyen entre eux ; fort quand les hôtes desservis sont comparables forts. Le lien de PC-IT porte toutes les sondes (§7) | sonde vers l'hôte | flux de l'hôte | oui |

**Huit candidats n'ont aucun comparable :** R-EDGE, DSW-1, DSW-2, le lien WAN, les deux liens de
bordure, le trunk et PC-IT. Les 69 autres ont au moins un comparable moyen.

**Groupes ambigus prévisibles [D]** (même logique que LARGE) :
- **hôte ≡ son lien d'accès :** l'hôte devient injoignable dans les deux cas ; la différence n'est
  visible que dans l'état administratif (G3), exclu des entrées ;
- **extinction ≡ trou noir d'un switch d'accès :** la différence se voit surtout dans le trafic de
  contrôle (BPDU), comme dans LARGE ;
- **les 8 uplinks de secours entre eux :** chacun n'est visible que par la disparition de ses BPDU.

## 5. Exemple 1 : les deux galeries

Chaque galerie compte 11 éléments :
- 1 switch d'accès ;
- 2 uplinks (principal et secours) ;
- 4 liens d'accès ;
- 4 hôtes (2 PC de boutique, 2 caisses).

**Les 11 éléments de la galerie nord ont chacun un comparable fort dans la galerie sud** : même
rôle, même type de VLAN, même flux de caisse vers l'extérieur. Seuls changent les numéros de VLAN,
l'adresse de gestion et les ports.

Signatures attendues pour la galerie nord [D] :

| Panne | PC-IT | Flux métier | Compteurs | Se distingue de |
|---|---|---|---|---|
| Extinction de SW-COM-N | .12 et les 4 hôtes ne répondent plus | caisses A et C bloquées | port de DSW-1 vers N à 0 ; BPDU de N absentes sur son uplink de secours | trou noir de N : contrôle encore actif |
| Coupure de l'uplink principal N | tout répond, avec un léger surcoût de temps | caisses fonctionnelles, détour par DSW-2 et le trunk | **le trunk et l'uplink de secours N se mettent à porter le trafic de la galerie** | extinction de N ; panne du trunk |
| Coupure de l'uplink de secours N | aucun effet | aucun effet | BPDU absentes sur ce lien seulement | uplinks de secours des autres zones : groupe ambigu |
| Perte de 3 % sur l'uplink principal N | pertes sur .12 et les hôtes de N | transactions plus lentes ou répétées | pertes sur ce lien | même panne en S, par les adresses touchées |
| Coupure du lien de POS-A, ou extinction de POS-A | POS-A ne répond plus | caisse A bloquée | port de POS-A à 0 | groupe ambigu entre les deux |

**Usage pour l'évaluation.** On entraîne sur les pannes d'une galerie et on teste sur l'autre, dans
les deux sens. C'est le test « cible inédite » le plus propre de la topologie : les cibles de test
sont nouvelles, mais leur rôle a été vu. C'est l'argument principal pour garder E-01.

## 6. Exemple 2 : le couple DSW-2 / trunk

En régime normal, DSW-2, le trunk, le lien R-EDGE–DSW-2 et les 8 uplinks de secours ne portent
**aucun trafic métier** [D]. Cela forme un bloc de 11 éléments silencieux, l'équivalent de DSW-3
dans LARGE. Seules les sondes de PC-IT et le trafic de contrôle les touchent.

| Panne | PC-IT | Flux métier | Compteurs | Se distingue de |
|---|---|---|---|---|
| Extinction de DSW-2 | 10.20.90.3 et les SVI .3 ne répondent plus | aucun effet (HSRP perd son secours, sans conséquence sur les données) | trunk et 8 uplinks de secours sans contrôle | panne du trunk : DSW-2 répond encore |
| Coupure du trunk | DSW-2 répond encore, par un autre chemin, un peu plus long [D] | aucun effet | trunk à 0 ; **un uplink de secours se met à porter du contrôle et la sonde** (lequel : à prédire, T-17) | extinction de DSW-2 |
| Coupure de R-EDGE–DSW-2 | aucun effet, sauf sonde vers 10.255.0.6 (HC-10) | aucun effet | presque rien | invisible sans HC-10 |
| Trou noir de DSW-2 | à définir pour un switch de niveau 3 (T-07) | — | — | — |

**Conséquences**
- **Aucun de ces éléments n'a de comparable.** Les réserver au test revient à tester un rôle
  inédit. Ils doivent figurer dans l'entraînement, être évalués en régime de répétition, et être
  rapportés à part.
- **Sans PC-IT, ce bloc est invisible**, comme DSW-3 dans LARGE. Avec PC-IT, DSW-2 et le trunk se
  distinguent : DSW-2 répond ou non. Les uplinks de secours restent accessibles seulement par les
  compteurs.
- **E-06 changerait tout.** Si DSW-2 était racine et passerelle d'un groupe de VLAN, il porterait du
  trafic et DSW-1 deviendrait son comparable. Cela dépend de Q-19 et T-01b.

## 7. Point d'attention : la position de PC-IT

PC-IT, son lien d'accès, SW-OPS et l'uplink principal de SW-OPS sont sur le chemin de **toutes**
les sondes. Une panne sur l'un d'eux fait échouer toutes les sondes en même temps [D]. Cette
signature reste reconnaissable, car les flux métier et les compteurs des autres zones restent
normaux. Mais toute la supervision repose sur un seul point de vue.

Une seconde source de sondes dans une autre zone (HC-11, par exemple un agent en salle serveurs)
ajouterait :
- un deuxième point de vue, qui permet de recouper ;
- une supervision qui survit à une panne en exploitation.

## 8. Recommandation : conserver, ajuster, laisser ouvert

### Conserver

| Élément | Argument |
|---|---|
| Noyau Cisco : 2 distributions L3, HSRP, NAT, plan VLAN et IP, gestion en VLAN 90 | Crédibilité. [D-004](DECISIONS.md) permet de s'en écarter, mais rien dans ce catalogue ne l'impose |
| Deux galeries (E-01) | 11 paires de comparables forts : le meilleur banc d'essai « cible inédite » de la topologie (§5) |
| Salle serveurs et NVR central (E-02, E-04) | Le flux le plus lourd traverse la distribution. Les uplinks de SW-SEC et SW-SRV deviennent observables par les flux, pas seulement par les sondes |
| Station de supervision PC-IT (E-05) | Seul canal réaliste vers DSW-2 et le trunk (§6) |
| Périmètre de 77 candidats, éléments externes hors candidats (HC-09) | Évite de compter des pannes indiscernables de la panne du WAN |
| DSW-2, trunk et R-EDGE–DSW-2 comme cibles, avec l'étiquette « rôle unique » | Pannes réelles et importantes, à garder ; elles doivent être rapportées à part, pas réservées au test |

### Ajuster

| Élément | Ajustement proposé | Argument |
|---|---|---|
| Supervision | Ajouter une seconde source de sondes dans une autre zone (HC-11) | §7 : un seul point de vue, qui est aussi un point de panne |
| Adresses de bordure | Sonder aussi les adresses de R-EDGE et des DSW côté bordure (HC-10) | Sans cela, le lien R-EDGE–DSW-2 est invisible (§6) |
| Groupes ambigus | Les déclarer dès la conception : hôte ≡ lien d'accès, extinction ≡ trou noir d'un switch d'accès, uplinks de secours entre eux | Revue de LARGE, axe 4 : étiqueter plutôt que subir |
| Imprimante | Lui donner un flux (impression depuis l'administration ou l'exploitation) dans le modèle de trafic (T-08) | Sinon elle n'est visible que par les sondes |

### Laisser ouvert

| Élément | Pourquoi ouvert | Dépend de |
|---|---|---|
| E-06 : répartir les VLAN entre DSW-1 et DSW-2 | Apport majeur (DSW-2 actif et comparable à DSW-1), mais non émulable aujourd'hui | Q-19, T-01b |
| SW-IOT | Le flux F-PARK (D-005) le fait traverser par des échanges réels, mais il ne garde qu'un hôte filaire et un trafic faible. Deux options restent ouvertes : le refusionner avec SW-SEC (retour à Cisco) ou ajouter un contrôleur filaire (par exemple un automate de chauffage et ventilation, comme HVAC-CONTROLLER dans LARGE) | Q-18, T-08 |
| Nombre de boutiques par galerie et de caméras | 2 et 3 sont retenus pour l'étude (D-005) ; à revoir seulement si le volume de données l'exige | Q-13 (volume) |
| Représentation du Wi-Fi et adressage des AP | Pas de radio dans l'émulateur | Q-18 |
| Pannes de couche 3 et de services | Le moteur n'a pas encore de nœud routeur | T-07, T-01b |
| Débit du NVR | Enregistrement central retenu (D-005) ; débit par caméra à fixer | Q-21, T-08 |
