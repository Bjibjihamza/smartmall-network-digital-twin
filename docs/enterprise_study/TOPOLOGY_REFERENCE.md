# Dossier de référence topologique (T-01, T-02)

**Statut :** étude en lecture seule, 4 décembre 2026. Ce document sert de base pour décider de la
topologie de SmartMall Enterprise. **Aucune décision n'est prise ici.** La recommandation de la
section 6 doit être validée, puis notée dans [`DECISIONS.md`](DECISIONS.md).

## 1. Sources confrontées

| Source | Version | Accès | Ce qui en est repris ici |
|---|---|---|---|
| Cahier des charges technique Cisco (CDC) | 3.0, 21 novembre 2026 | hors dépôt | Exigences, inventaire, plan de ports, plan VLAN/IP, flux et protections |
| Maquette Packet Tracer `Centre_Commercial_v3_Working.pkt` | Packet Tracer 9.0.1 | fichier local hors dépôt, décodé en lecture seule | Équipements, câbles, VLAN, trunks, STP, SVI, HSRP, routes, NAT, état des services |
| Compte rendu de suivi Cisco | 3 décembre 2026 | hors dépôt | État d'avancement (P1 à P5 faits) et état STP mesuré |
| Code de l'émulateur | `main` au moment de l'étude (moteur générique de l'époque, retiré de `main` et conservé au tag `pre-release-restructure`) | dépôt | `src/smartmall/{topology,emulation,forwarding,l2safety,scenarios,probes,collector,experiment}.py` |
| Environnement de production | VMware `smartmallVX` | dépôt | [`LINUX_ENVIRONMENT_VALIDATION.md`](https://github.com/Bjibjihamza/smartmall-network-digital-twin/blob/archive/pre-enterprise-cleanup/docs/environment/LINUX_ENVIRONMENT_VALIDATION.md) : Mininet 2.3.0, Open vSwitch 3.7.1, iproute2, iputils, iperf3 3.22.1 |

**Règle de confidentialité.** Ce dépôt est public. On ne reprend de la maquette que des éléments de
conception, déjà présents dans le CDC (topologie, plan VLAN et IP, rôles). On ne reprend jamais :
- les comptes et mots de passe ;
- les configurations complètes ;
- le fichier `.pkt` lui-même ;
- l'outil de décodage.

## 2. Légende

Chaque comportement est évalué sur quatre états :

| Colonne | Signification |
|---|---|
| **Prévu** | Exigé par le CDC : [O] obligatoire, [C] conditionnel, [X] exclu |
| **Configuré** | Présent dans le `.pkt` actuel |
| **Émulable** | Possible **aujourd'hui** avec le code du dépôt, sans développement |
| **À vérifier** | Ce qu'il faut confirmer avant de s'appuyer dessus |

Symboles : ✅ oui · ◐ partiel · ❌ non · — sans objet.

## 3. Inventaire comparé

| Élément | Maquette Cisco v3 | LARGE (émulateur) |
|---|---|---|
| Distribution | 2 switches L3 (Catalyst 3560), reliés par un trunk | 3 switches L2 en triangle |
| Accès | 5 switches (un par zone), double uplink DSW-1 + DSW-2 | 8 switches, double uplink vers 2 des 3 DSW |
| Bordure et WAN | R-EDGE (NAT/PAT), R-ISP, SRV-EXTERNAL | aucun |
| Équipements | 33 objets : 27 filaires, 6 sans fil (3 portables, 3 objets IoT) | 35 nœuds (11 switches, 24 hôtes), tous filaires |
| Câbles | 32 | 43 liens |
| Candidats filaires à la localisation | environ 59 (27 nœuds + 32 liens) | 78 (35 nœuds + 43 liens) |
| Adressage | 13 VLAN, sous-réseaux /24 à /28, une adresse de gestion par switch (VLAN 90) | un seul sous-réseau 10.42.0.0/24 ; les switches n'ont pas d'adresse |

Le câblage du `.pkt` suit exactement le plan de ports du CDC (§3.4 et §3.5), soit 32 câbles sur 32.

## 4. Matrice des comportements

### 4.1 Couche 2

| Comportement | Prévu | Configuré | Émulable | À vérifier |
|---|---|---|---|---|
| Architecture à 3 niveaux, double uplink par switch d'accès | ✅ [O] | ✅ | ✅ (LARGE le fait déjà) | — |
| VLAN par zone, ports d'accès | ✅ [O] 13 VLAN | ✅ | ❌ : un seul domaine L2 sans VLAN | marquage VLAN des ports OVS (`tag`, `trunks`), non utilisé par le code |
| Trunks 802.1Q, VLAN natif 999, liste minimale par trunk | ✅ [O] | ✅ | ❌ | idem |
| Spanning tree | ✅ [O] Rapid-PVST+ | ✅ Rapid-PVST+ | ◐ RSTP à **une seule instance** (OVS) | OVS offre STP et RSTP, pas de PVST+ : à confirmer pour la version 3.7.1 |
| Racine DSW-1, secondaire DSW-2 | ✅ [O] | ✅ priorités 24576 / 28672 | ✅ priorités configurables (`bridge_priorities`) | — |
| Uplinks vers DSW-2 bloqués sur les 5 switches d'accès | conséquence du CDC | ✅ constaté le 3 décembre | ✅ prédit par `l2safety.predict_tree` | lancer le prédicteur sur la topologie Cisco |
| Arbre différent selon les groupes de VLAN (répartition de charge) | ❌ non demandé | ❌ | ❌ : RSTP à une instance | voir Q-19 |
| PortFast et ports d'extrémité | ✅ [O] | ◐ hôtes oui ; ports des AP non (question H7) | ✅ (`admin_edge`) | — |
| BPDU Guard, Port Security, ports inutilisés éteints | ✅ [O] | ❌ (P9 à venir) | ❌ | hors besoin des données ; à garder comme scénario de panne de configuration |
| VTP transparent | ❌ ajout hors CDC | ✅ | — | écart déjà noté par l'équipe Cisco |

### 4.2 Couche 3 et bordure

| Comportement | Prévu | Configuré | Émulable | À vérifier |
|---|---|---|---|---|
| Routage inter-VLAN (SVI sur DSW-1 et DSW-2) | ✅ [O] | ✅ 13 SVI par DSW | ❌ : types de nœuds limités à `switch` et `host` | nœud routeur (espace de noms Linux avec `ip_forward`), routage sur les DSW |
| Passerelle redondante | ✅ [C] HSRP | ✅ HSRP, DSW-1 actif (priorité 110, preempt) | ❌ | HSRP n'existe pas sous Linux. Équivalent proposé : VRRP (keepalived), absent de l'environnement documenté |
| Routes statiques, route de secours via DSW-2 | ✅ [O] | ✅ (distance 10 vers DSW-2) | ❌ | — |
| NAT/PAT vers l'extérieur | ✅ [O] | ✅ ACL 10 : POS (31, 32) et Wi-Fi (50, 55) seulement | ❌ | `iptables`/`nft` dans l'espace de noms du routeur |
| Bordure et FAI simulés (R-EDGE, R-ISP, SRV-EXTERNAL) | ✅ [O] | ✅ | ❌ : un lien routeur–routeur serait refusé (`topology.py` interdit les liens hôte–hôte) | modèle de nœud routeur |
| Adresse de gestion par switch (VLAN 90) | ✅ [O] | ✅ 10.20.90.2, .3, .11 à .15 | ❌ : les bridges OVS n'ont pas d'adresse joignable depuis les hôtes | port interne OVS dans le bon espace de noms, ou hôte de gestion par switch |
| OSPF | [C] hors socle | ❌ | ❌ | non requis |

### 4.3 Services, sans fil, IoT et sécurité

| Comportement | Prévu | Configuré | Émulable | À vérifier |
|---|---|---|---|---|
| DHCP (invités, personnel) + relais sur les DSW | ✅ [O] | ❌ serveur DHCP éteint, pas de relais | ❌ | serveur DHCP en espace de noms (ex. dnsmasq), non installé d'après la doc d'environnement |
| DNS interne et externe | ✅ [O] | ❌ serveur DNS éteint, aucun enregistrement | ❌ | idem |
| HTTP interne et externe | ✅ [O] | ◐ actif par défaut, aucun contenu propre au projet | ❌ | serveur HTTP minimal en espace de noms |
| HTTPS | [C] seulement s'il est réellement implémenté | ◐ case activée par défaut, rien de configuré | ❌ | ne pas le revendiquer |
| FTP, SMTP/POP3 | ✅ [O] | ◐ actifs par défaut, compte par défaut, 0 utilisateur mail | ❌ | — |
| Wi-Fi : 2 SSID, WPA2, 2 AP invités | ✅ [O] | ❌ aucun SSID, portables sans adresse | ❌ : pas de Mininet-WiFi | modéliser AP et clients en filaire (Q-18) |
| IoT : fumée, sirène, porte, passerelle | ✅ [C] | ❌ objets en DHCP sans réseau, passerelle sans configuration | ◐ comme simples hôtes | logique d'automatisation hors périmètre des données |
| Caméras | ✅ [C] | ◐ câblées, sans adresse | ◐ comme hôtes | — |
| ACL inter-VLAN (matrice §7.1) | ✅ [O] | ❌ seule l'ACL de NAT existe | ❌ | filtrage dans les nœuds routeurs ; impact sur les sondes (Q-17) |
| SSH de gestion depuis PC-IT | ✅ [O] | ❌ pas de SSH (VTY en `login` simple) | — | sans objet pour les données |

### 4.4 Ce que l'émulateur sait déjà faire

| Capacité | État dans le code | Utilité pour SmartMall Enterprise |
|---|---|---|
| Pannes de lien : coupure, délai, perte, débit | ✅ `scenarios.py` (`configLinkStatus`, netem, HTB) | à garder |
| Panne de nœud (extinction) et trou noir de switch | ✅ (interfaces du nœud éteintes ; OVS `fail-mode secure` sans flux) | à garder ; à étendre aux routeurs |
| Sondes ICMP entre hôtes (`all_pairs`, `explicit`, `access_coverage`) | ✅ `probes.py` | à compléter par des sondes vers les adresses de gestion |
| Compteurs d'interface et `tc` sur tous les ports | ✅ `collector.py` (`ip -s link`, `tc -s`) | à garder (G2) |
| Un flux UDP iperf3 par expérience, au plus 80 Mb/s | ✅ `experiment.py`, `iperf_receiver.py` | insuffisant : il faut plusieurs flux simultanés (Q-07) |
| Prédiction de l'arbre et de l'observabilité avant campagne | ✅ `l2safety.predict_tree`, `campaign_design.py` | à étendre au routage L3 |
| Audit, protection contre les tempêtes, chronologie RSTP | ✅ `audit.py`, `emulation.py` | à garder |

**Conclusion T-01.** L'émulateur actuel couvre très bien la couche 2 : topologie, RSTP, pannes,
mesures et audit. Il ne couvre **rien** de la couche 3 et des services : pas de VLAN, pas de
routeur, pas de passerelle redondante, pas de NAT, pas de services, pas d'adresse de switch.
Reproduire la maquette Cisco, même à l'identique, demande donc un développement du moteur, et ce
coût est le même que l'on reproduise ou que l'on étende.

## 5. Constats importants pour l'observabilité

Ces constats sont des **prévisions** tirées des configurations. Ils restent à confirmer par le
prédicteur, une fois la topologie Cisco écrite au format du dépôt.

1. **Dans la maquette telle quelle, DSW-2 est un switch de secours pur.**
   - Racine et passerelle HSRP active sont toutes deux sur DSW-1, pour tous les VLAN.
   - Les 5 uplinks vers DSW-2 sont donc bloqués, et la route de retour passe par DSW-1.
   - Aucun trafic d'hôte ne traverse alors :
     - DSW-2 ;
     - ses 5 uplinks ;
     - le lien R-EDGE–DSW-2 ;
     - le trunk DSW-1–DSW-2, qui ne porte que du contrôle (BPDU, HSRP).
   - Cela fait **8 composants sur environ 59**. C'est exactement l'angle mort de DSW-3 dans LARGE
     (Top-1 de 0,01 à 0,14 sur les pannes de switch, cible inédite).
2. **Les adresses de gestion existent** sur tous les switches (VLAN 90). Une sonde vers 10.20.90.3
   rendrait DSW-2 et le trunk observables de façon réaliste. Les uplinks bloqués resteraient
   invisibles aux sondes, sauf par les compteurs (BPDU).
3. **La politique d'accès limite les sondes réalistes.** Le CDC interdit, une fois les ACL posées :
   - les flux entre les deux commerces ;
   - les flux entre les POS ;
   - les flux des invités vers l'interne ;
   - les flux des POS vers l'interne.

   Une sonde « toutes paires d'hôtes », comme dans LARGE, n'est donc pas réaliste. Le modèle
   crédible est une **station de supervision** : PC-IT (VLAN 40), qui a le droit de joindre la
   gestion, sonde les hôtes, les switches et les passerelles (Q-17).
4. **Une seule instance RSTP suffit pour la maquette telle quelle.** Tous les VLAN y ont la même
   racine et les mêmes coûts, donc le même arbre. En revanche, une conception qui répartit les VLAN
   entre DSW-1 et DSW-2 n'est **pas** émulable avec OVS RSTP (Q-19).
5. **Le volume de cibles est plus petit que dans LARGE.** On compte environ 59 candidats, avec un
   seul switch d'accès par zone. Chaque classe de position (axe 1 de la revue) n'a donc qu'une
   instance par zone, ce qui limite l'étude de la généralisation à une cible inédite.

## 6. Options et recommandation (T-02)

| Critère | A. Reproduire la maquette telle quelle | B. Étendre, maquette comme noyau exact | C. Topologie propre au projet |
|---|---|---|---|
| Crédibilité (jumeau d'un réseau réel de référence) | maximale | maximale pour le noyau, argumentée pour l'extension | faible : retombe sur la critique faite à LARGE |
| Couverture des cibles (axes 1 et 2) | faible : environ 59 candidats, une instance par classe et par zone | réglable : plusieurs switches et hôtes par zone | réglable |
| Observabilité (axe 3) | angle mort DSW-2 reproduit (8 composants) | corrigeable par la supervision et les sondes de gestion ; extension possible des chemins | corrigeable |
| Coût moteur (VLAN, routage, VRRP, NAT) | élevé | élevé, **le même que A** | variable |
| Coût de campagne | faible | plus élevé, réglable | variable |
| Comparaison directe avec le `.pkt` | totale | totale sur le noyau | aucune |
| Test de transfert (H-05) | une seule topologie cible | noyau et extension : deux tailles, même conception | — |

**Recommandation : option B, étendre en gardant la maquette Cisco comme noyau exact.**

1. **Le coût moteur est le même.** Ce qui coûte, c'est la couche 3 et les services, qui manquent
   au moteur dans les deux cas. Une fois ce travail fait, ajouter des switches d'accès et des hôtes
   ne coûte presque rien en développement.
2. **Le noyau garde la crédibilité.** Si le noyau est une copie exacte du `.pkt` (mêmes noms, VLAN,
   adresses, rôles, arbre), on peut le valider point par point contre la maquette. On peut aussi
   présenter le jumeau comme celui du réseau de référence.
3. **L'extension corrige ce que la maquette ne peut pas corriger :**
   - le nombre de cibles par classe de position ;
   - le nombre de zones équivalentes ;
   - la diversité des chemins.

   La maquette telle quelle reproduirait au contraire deux défauts majeurs de LARGE : peu de cibles
   et un switch de secours invisible.
4. **Règle proposée pour l'extension :** n'ajouter que des **instances** des concepts déjà présents
   dans le CDC (switches d'accès, hôtes, zones, services), jamais un concept absent. Le noyau reste
   ainsi extractible tel quel, et chaque ajout se justifie par un axe de la revue.

**Ordre proposé, qui n'est pas un plan d'exécution :**
1. Écrire le noyau.
2. Vérifier qu'il reproduit la maquette : arbre, joignabilité entre VLAN, NAT.
3. Seulement ensuite, étendre.

**Points qui pourraient changer la recommandation :**
- si T-01b montre que VRRP, NAT ou les services sont impraticables dans l'environnement de
  production ;
- si le professeur exige le réseau Cisco strictement à l'identique.

## 7. Vérifications restantes (T-01b, sur l'environnement de production)

Ces points ne peuvent pas être tranchés en lecture seule depuis le dépôt :

1. Marquage VLAN des ports OVS (`tag`, `trunks`) avec les bridges RSTP actuels, et maintien des
   garde-fous L2.
2. Nœud routeur Mininet (espace de noms avec `ip_forward`), et routage inter-VLAN porté par les DSW.
3. Disponibilité de keepalived (VRRP), d'`iptables` ou `nft`, et d'un serveur DHCP/DNS dans
   l'environnement validé. Impact de leur installation sur la validation existante.
4. Adresse de gestion joignable pour chaque switch.
5. Support de PVST+ ou de MSTP par Open vSwitch 3.7.1.
6. Plusieurs flux iperf3 simultanés dans une expérience.

## 8. Ce que ce dossier ne tranche pas

- Le nombre exact de switches et d'hôtes de l'extension (Q-02, Q-13).
- Le catalogue de pannes de couche 3 et de services (Q-11, T-07).
- Le modèle de trafic (Q-07).
- Le choix final A ou B. Mise à jour du 4 décembre : [D-004](DECISIONS.md) a fixé le principe (la
  maquette est une référence, pas une contrainte), ce qui écarte A comme contrainte. Chaque écart de
  B reste à valider.
