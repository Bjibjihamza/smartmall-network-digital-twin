# Premier essai intégré de fonctionnement sain : les quatre usages ensemble, sur une seule topologie

**Statut :** réussi, deux essais sur deux, 5 décembre 2026. Ce document rend compte d'un essai, pas d'une
campagne. Il reprend les quatre essais déjà validés :
- paiement de POS-A ([`HEALTHY_OPERATION_TRIAL_POS_A.md`](HEALTHY_OPERATION_TRIAL_POS_A.md)) ;
- caméra et NVR ([`HEALTHY_OPERATION_TRIAL_CAM_ENTREE.md`](HEALTHY_OPERATION_TRIAL_CAM_ENTREE.md)) ;
- barrière du parking ([`HEALTHY_OPERATION_TRIAL_PARKING.md`](HEALTHY_OPERATION_TRIAL_PARKING.md)) ;
- Wi-Fi ([`HEALTHY_OPERATION_TRIAL_WIFI.md`](HEALTHY_OPERATION_TRIAL_WIFI.md)).

Ici, ils tournent **en même temps sur une seule instance** de la topologie v1, avec les équipements et services
communs partagés. Tous les liens restent opérationnels : c'est la référence saine.

## Verdict

Dans les deux essais, les quatre usages sont validés, et leur simultanéité est vérifiée dans les traces.

| Usage | Verdict (essai 1 ; essai 2) | Ce qui a été vérifié | Preuve principale |
|---|---|---|---|
| **Paiement** | réussi ; réussi | POS-A envoie la référence, SRV-EXTERNAL l'accepte et la renvoie, POS-A confirme après contrôle ; VLAN 31 sur le trunk, traduction par R-EDGE, SRV-EXTERNAL ne voit que 198.51.100.2 | `paiement/caisse_POS-A.jsonl`, `service_SRV-EXTERNAL.jsonl`, `nat_R-EDGE.json`, captures C1, C2, E1 à E3 |
| **Caméra** | réussi ; réussi | 30 images envoyées au NVR en 15 s, toutes accusées, enregistrées et identiques (caméra, NVR, disque) ; **pendant le flux**, PC-SEC reçoit la dernière image enregistrée à l'instant de sa demande (n° 9 dans les deux essais), âge 0,06 s et 0,05 s, identité lue dans l'image ; le flux continue après ; enregistrement commuté en VLAN 80, consultation routée 81 → 80 | `camera/nvr_NVR.jsonl`, `poste_PC-SEC.jsonl`, `pc-sec_derniere_image.png`, `nvr_stockage_empreintes.json`, captures V1 à V3, S3, S4 |
| **Parking** | réussi ; réussi | position publiée toutes les 2 s, **aucun rapport perdu**, âge à la réception ≤ 10 ms ; position connue à jour avant la commande (0,9 s) ; commande distante : « Commande reçue » (accusé) en 0,05 s et 0,007 s, puis « Ouverture confirmée par le capteur » en 1,06 s et 1,03 s, même numéro, dans cet ordre aux quatre points ; routée 81 → 70 et retour | `parking/poste_PC-SEC.jsonl`, `iot-gw_controleur.jsonl`, captures V2, V3, I1, I2 |
| **Wi-Fi** | réussi ; réussi | les deux clients démarrent sans adresse et reçoivent par le relais de DSW-1 un bail SRV-INFRA du bon sous-réseau, avec passerelle .1 et DNS prévu ; DNS et page externe via le NAT ; **intranet** : STAFF-1 obtient la page, GUEST-1 est refusé par `GUEST-10-deny-reseaux-internes` (compteur +1 = 1 demande TCP, ICMP code 13 de la SVI 50, aucune trace chez SRV-APP), comme attendu | `wifi/deroulement.jsonl` (baux, réponses DNS, HTTP, compteurs), journaux dnsmasq et Web, captures W1 à W4, S1, S2, E2 |
| **Simultanéité** | vérifiée ; vérifiée | voir ci-dessous | `chronologie.json`, `deroulement.jsonl`, `trial.json` (`simultaneite`) |
| Environnement propre avant et après ; démon Open vSwitch inchangé | oui ; oui | | `clean_*.json`, `trial.json` |

Chaque usage est jugé par l'analyse de son propre essai validé, appelée telle quelle (paiement, parking, Wi-Fi),
ou adaptée au flux continu (caméra : la « dernière image » est celle enregistrée au moment de la demande, et non
plus la dernière de la série).

## Simultanéité

La fenêtre commune dure environ 15 s, le temps du flux de la caméra. Les actions y sont lancées à des
instants fixés :

| Départ | Usage | Action |
|---|---|---|
| fond | caméra | CAM-ENTREE envoie une image au NVR toutes les 0,5 s (30 images) |
| fond | parking | IOT-GW publie la position de la barrière toutes les 2 s |
| + 1,0 s | Wi-Fi | GUEST-1 et STAFF-1 demandent un bail en parallèle, puis DNS et page externe ; ensuite intranet |
| + 4,0 s | caméra | PC-SEC demande la dernière image |
| + 4,5 s | parking | PC-SEC envoie la commande d'ouverture |
| + 5,0 s | paiement | POS-A envoie le paiement de test |

Trois contrôles, calculés à partir des journaux (horloge commune de la VM) et des captures :

1. **Un instant commun aux quatre usages.** L'intervalle actif de chaque usage est :
   - caméra : de la première image à la dernière enregistrée ;
   - parking : de la commande à la confirmation ;
   - paiement : de l'envoi à la réponse ;
   - Wi-Fi : de la première demande DHCP à la dernière requête Web.

   Leur intersection n'est pas vide : de 5,14 s à 5,19 s dans l'essai 1, et de 5,19 s à 5,23 s dans
   l'essai 2. C'est la durée du paiement, qui est l'action la plus courte. À cet instant :
   - la caméra envoie ses images ;
   - la barrière s'ouvre (accusé reçu, confirmation pas encore) ;
   - les deux clients Wi-Fi attendent leur bail.
2. **Chaque action pendant les flux de fond.** Pour le paiement, la consultation, la commande, les deux baux et les
   deux requêtes intranet :
   - une image est enregistrée par le NVR dans la seconde qui précède l'action, et dans celle qui la suit ;
   - une position périodique est reçue par PC-SEC dans les 2,5 s avant et après.
3. **Les quatre usages sur le fil dans les mêmes 2 s**, autour de l'instant commun :

   | Usage | Ce qui est compté | Essai 1 | Essai 2 |
   |---|---|---|---|
   | caméra | paquets du port 8080 sur l'uplink SW-SEC (V3) | 56 | 68 |
   | parking | paquets des ports 7000 et 7001 sur l'uplink SW-IOT (I1) | 14 | 13 |
   | paiement | paquets du port 80 sur l'uplink SW-COM-N (C2) | 14 | 15 |
   | Wi-Fi | paquets en VLAN 50 ou 55 sur les uplinks Wi-Fi (W2, W4) | 6 | 6 |

   Les paquets Wi-Fi comptés ici sont l'attente des baux : demandes DHCP retransmises, offres relayées par DSW-1, ping de vérification de SRV-INFRA et ARP.

### Chronologie commune (essai 1)

Temps en secondes depuis le début de la fenêtre. Des 30 images, seules quelques-unes sont reprises ici ; la
chronologie complète est dans `trial1/chronologie.json`.

| t (s) | Usage | Événement |
|---|---|---|
| −0,32 | parking | position périodique n° 3 reçue par PC-SEC (fermée) |
| 0,11 | caméra | image 001 enregistrée par le NVR |
| 1,06 | Wi-Fi | GUEST-1 et STAFF-1 démarrent sans adresse, demandent un bail |
| 1,68 | parking | position n° 4 reçue (fermée) |
| 3,68 | parking | position n° 5 reçue (fermée) |
| 4,11 | caméra | image 009 enregistrée |
| 4,14 | caméra | PC-SEC demande la dernière image |
| 4,16 | caméra | le NVR sert l'image 009 ; PC-SEC l'affiche (âge 0,058 s) |
| 4,61 | caméra | image 010 enregistrée |
| 4,63 | parking | PC-SEC envoie la commande |
| 4,68 | parking | « Commande reçue » (accusé d'IOT-GW) |
| **5,15** | **paiement** | **POS-A envoie le paiement** |
| **5,19** | **paiement** | **« Paiement confirmé »** |
| 5,69 | parking | « Ouverture confirmée par le capteur » ; position n° 6 reçue (en mouvement) |
| 7,25 | Wi-Fi | STAFF-1 reçoit le bail 10.20.55.23 |
| 7,29 | Wi-Fi | GUEST-1 reçoit le bail 10.20.50.106 |
| 7,31 à 7,40 | Wi-Fi | résolutions DNS (intranet et extérieur pour STAFF-1 ; extérieur pour GUEST-1, nom intranet refusé par le DNS externe) |
| 7,49 et 7,54 | Wi-Fi | pages externes reçues (200) par STAFF-1 et GUEST-1 |
| 7,69 | parking | position n° 7 reçue (ouverte) |
| 7,96 | Wi-Fi | STAFF-1 obtient la page intranet (200) |
| 8,80 | Wi-Fi | GUEST-1 demande la même page : refusé (`EHOSTUNREACH`) |
| 9,69 | parking | position n° 8 reçue (fermée : la barrière s'est refermée) |
| 14,62 | caméra | image 030 enregistrée, fin du flux |

L'essai 2 suit le même déroulement, avec un décalage de quelques dizaines de millisecondes.

**Ce que l'intégration a changé.** En parallèle, les deux baux prennent 6,2 s au lieu de 3,2 s quand ils sont
demandés seuls. Le journal de SRV-INFRA l'explique : dnsmasq ne fait qu'une vérification par ping à la fois
avant d'offrir une adresse. L'un des clients reçoit donc son offre 3 s avant l'autre (le personnel dans l'essai 1, le visiteur dans
l'essai 2), et chaque client retransmet sa demande en attendant (choix C-06 de l'essai Wi-Fi). Aucun autre usage n'a été ralenti de
façon visible :
- l'accusé de la barrière arrive en 3 à 52 ms ;
- la confirmation arrive en 1,0 à 1,06 s, comme dans l'essai seul ;
- le paiement est confirmé en moins de 50 ms ;
- la dernière image a moins de 0,1 s.

## Divergences relevées avant le lancement

Elles ont été lues dans les plans des quatre scripts validés. La commande
`python3 scripts/enterprise_integrated_trial.py divergences` les recalcule, et le résultat est aussi
enregistré dans `trial.json` (`divergences`).

| Sujet | Divergence entre les scripts | Choix provisoire de l'essai intégré |
|---|---|---|
| Adressage | **aucune** : les hôtes et interfaces communs ont la même adresse partout (PC-SEC, SVI 81, SRV-EXTERNAL, R-EDGE, R-ISP, lien DSW-1 – R-EDGE) | adresses reprises telles quelles des quatre essais, aucune nouvelle |
| Routage : SVI de DSW-1 | chaque essai ne construisait que ses SVI (31 ; 80, 81 ; 70, 81 ; 50, 55, 60) | **un seul DSW-1** qui route les sept SVI 31, 50, 55, 60, 70, 80 et 81, chacune en .2 avec passerelle .1 |
| Routage : sortie | route par défaut de DSW-1 vers R-EDGE dans les essais paiement et Wi-Fi, absente des essais caméra et parking | route par défaut présente ; sans effet sur la caméra et le parking, qui restent internes |
| NAT | paiement : ACL 10 seule (31, 32, 50, 55) ; Wi-Fi : ACL 10 **plus SRV-INFRA seul** (10.20.60.11/32) ; caméra et parking : pas de NAT | ACL 10 plus **l'exception NAT de SRV-INFRA**, provisoire. Sans elle, SRV-INFRA ne peut pas relayer les noms externes du personnel. C'est un écart à l'ACL 10 [F], à trancher (C-02 de l'essai Wi-Fi) |
| Filtrage | seul l'essai Wi-Fi pose des règles (entrée des SVI 50 et 55) ; les autres n'ont aucun filtrage inter-VLAN | règles Wi-Fi reprises telles quelles ; **la matrice du CDC §7.1 n'est pas émulée** pour les VLAN 31, 60, 70, 80 et 81. Les flux de l'essai y sont tous autorisés [F] |
| Commutation : trunks | SW-SRV porte le VLAN 80 dans l'essai caméra et le VLAN 60 dans l'essai Wi-Fi ; les autres listes sont minimales | uplink SW-SRV en trunk 60 et 80 ; les autres reprises telles quelles |
| Commutation : noms de ports | `ssrv-p1` raccorde le NVR dans l'essai caméra et SRV-INFRA dans l'essai Wi-Fi | SRV-INFRA en `ssrv-p1`, SRV-APP en `ssrv-p2`, **NVR en `ssrv-p3`** |
| Services | SRV-EXTERNAL sert le paiement (POST `/paiement`, port 80) dans un essai, et le site externe (GET `/`, port 80) plus le DNS dans l'autre | **un seul serveur Web** sur le port 80, construit à partir des deux programmes validés, gestionnaires inchangés ; le DNS externe tel quel |
| IPv6 | désactivé dans les essais parking et Wi-Fi, pas dans les essais paiement et caméra | désactivé partout, pour que les captures ne montrent que le trafic de l'essai |
| Captures | filtrées sur un port et sans horodatage absolu (paiement, caméra), ou complètes avec horodatage (parking, Wi-Fi) | 18 captures complètes avec horodatage absolu (chronologie). Les analyses paiement et caméra relisent leur port dans des extraits produits à part |
| Durées | caméra : 8 images ; parking : coupure de 13 s et deux badges | caméra : 30 images en 15 s (fond de la fenêtre) ; parking : pas de coupure ni de badge (liens opérationnels) |

## Périmètre réellement émulé

**Construit** (13 espaces de noms, 9 ponts Open vSwitch, préfixe `smi`) :
- POS-A – SW-COM-N ;
- CAM-ENTREE et PC-SEC – SW-SEC ;
- IOT-GW – SW-IOT, avec lecteur de badge, barrière et capteur locaux au contrôleur ;
- SRV-INFRA, SRV-APP et NVR – SW-SRV ;
- GUEST-1 – AP-GUEST-A – SW-WIFI ;
- STAFF-1 – AP-STAFF – SW-ADM ;
- DSW-1 (sept SVI, relais DHCP, règles Wi-Fi) ;
- R-EDGE (NAT), R-ISP, SRV-EXTERNAL (paiement, site externe, DNS).

Tous les câbles portent les identifiants de l'inventaire partagé (`ACC-…`, `UP1-…`, `EDGE-1`, `WAN`, `EXT`), sauf les
liaisons client – borne, qui représentent la radio.

**Pas émulé**, et donc pas couvert par ce verdict :
- **DSW-2, HSRP, les uplinks de secours (`UP2-…`) et le spanning tree** : la passerelle .1 est posée directement
  sur DSW-1 ;
- **les autres hôtes** : SW-COM-S et les caisses B à D, les PC des boutiques et de l'administration, PC-IT,
  GUEST-2 et AP-GUEST-B, la gestion en VLAN 90 ;
- **la matrice de filtrage du CDC §7.1**, hors règles Wi-Fi ; l'exception E-05 de supervision non plus ;
- **les cas non sains des essais seuls** : coupure de l'uplink SW-IOT, badges autorisé et refusé ;
- **la vidéo réelle** : RTSP et débit restent ouverts (T-08) ; les images sont des PNG envoyés en HTTP ;
- **la radio Wi-Fi** : association, chiffrement, isolation des clients ([HC-07], Q-18).

## Preuves

Elles sont dans
[`data/validation/enterprise_integrated_trial/20261205T231517Z/`](../../data/validation/enterprise_integrated_trial/20261205T231517Z/).

| Dossier ou fichier (par essai, dans `trial1/` et `trial2/`) | Contenu |
|---|---|
| `deroulement.jsonl`, `chronologie.json` | début et fin de la fenêtre, lancement et fin de chaque action ; chronologie commune des quatre usages |
| `paiement/` | journaux de POS-A et du service, compteurs NAT de R-EDGE, extraits du port 80 des captures C1, C2, E1, E2, E3 |
| `camera/` | journaux de la caméra, du NVR et de PC-SEC ; images produites, images stockées par le NVR et leurs empreintes ; image affichée sur PC-SEC ; extraits du port 8080 des captures V1, V2, V3, S4, S3 |
| `parking/` | journal du contrôleur IOT-GW (événements locaux et réseau), journal de PC-SEC (rapports périodiques et leur âge, positions connues, commande, accusé, position), déroulement de la commande |
| `wifi/` | baux côté client (`*_bail_udhcpc.env`) et côté serveur (`srv-infra_baux.leases`), journaux dnsmasq de SRV-INFRA, du relais et du DNS externe, journaux Web de SRV-APP et SRV-EXTERNAL, déroulement (états des interfaces, réponses DNS, résultats HTTP, compteurs des règles) |
| `captures/` | les 18 captures (`.pcap`) et leur lecture texte complète (`tcpdump -nn -e -v -tt -A`) |
| `macs.json`, `commands.json`, `trial.json` | adresses MAC ; chaque commande et son code retour ; précontrôle, divergences, règles et NAT appliqués, routes de DSW-1, verdict par usage et simultanéité |

Au niveau de la série : `preflight.json`, puis les contrôles `clean_before_1`, `down`, `clean_before_2` et
`clean_after`. L'état propre couvre les préfixes des cinq essais (`sme`, `smc`, `smp`, `smw`, `smi`).

## Commandes

Sur la VM, depuis la copie du dépôt (les quatre scripts validés doivent être à côté), la série complète prend
environ 55 secondes :

```bash
sudo bash scripts/run_enterprise_integrated_trials.sh
```

Pour relire le plan sans root : `python3 scripts/enterprise_integrated_trial.py plan`, et les divergences :
`python3 scripts/enterprise_integrated_trial.py divergences`.

## Tests

[`tests/test_enterprise_integrated_trial.py`](../../tests/test_enterprise_integrated_trial.py) compte 12 tests,
sans root.
- **Plan :**
  - une seule instance de chaque élément partagé (13 espaces de noms, 9 ponts, un DSW-1 à sept SVI et une
    route par défaut) ;
  - aucun nom de port en double ;
  - préfixe `smi` seul ;
  - adresses, NAT et règles repris des essais validés ;
  - clients sans adresse.
- **Divergences et services :**
  - adressage identique ;
  - conflit `ssrv-p1` ;
  - exception NAT ;
  - routes et IPv6 ;
  - serveur unique de SRV-EXTERNAL avec ses deux gestionnaires.
- **Preuves :**
  - les deux essais et les contrôles de propreté ;
  - l'analyse relancée sur les preuves committées redonne le même verdict, usage par usage et pour la
    simultanéité.
- **Analyse sur des preuves altérées** :
  - paiement déplacé hors de la fenêtre : la simultanéité échoue, le paiement reste valide ;
  - image plus ancienne servie ;
  - flux de la caméra arrêté à la consultation ;
  - rapport périodique perdu ;
  - visiteur obtenant la page intranet.

## Suite

- Trancher l'exception NAT de SRV-INFRA (C-02) et la forme des règles d'accès (C-04), puis émuler la matrice
  du CDC §7.1 sur les autres VLAN : l'essai intégré devra rester sain avec elle.
- Ajouter DSW-2, HSRP et les uplinks de secours. Il deviendra alors possible de couper un lien sans isoler un
  usage.
- Cette référence saine sert de point de départ aux essais de panne : chaque panne devra être comparée à ce
  déroulement.
