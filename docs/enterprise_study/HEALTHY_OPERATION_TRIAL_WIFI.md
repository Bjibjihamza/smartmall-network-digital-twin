# Quatrième essai de fonctionnement sain : Wi-Fi visiteurs et Wi-Fi personnel

**Statut :** réussi, deux essais sur deux, 5 décembre 2026. Ce document rend compte d'un essai, pas d'une
campagne. Il applique [`HEALTHY_OPERATION.md`](HEALTHY_OPERATION.md) §4 sur les chemins prévus de la
topologie v1 pour les deux accès Wi-Fi ([`TOPOLOGY_PROPOSAL.md`](TOPOLOGY_PROPOSAL.md), F-WIFI), en
fonctionnement normal. Aucun rejeu n'est encore fait dans la maquette : il viendra après la lecture de ce
verdict.

## Verdict

Dans les deux essais, tout ce qui est demandé est validé, pour le client visiteur GUEST-1 et le client
personnel STAFF-1.

1. **Adresse par DHCP.** Les deux clients démarrent sans aucune adresse IPv4 ni route. Chacun diffuse sa
   demande, que DSW-1 relaie vers SRV-INFRA avec l'adresse de la SVI de son VLAN comme agent relais.
   SRV-INFRA répond avec :
   - une adresse du bon sous-réseau ;
   - la passerelle .1 ;
   - le DNS prévu pour cet accès.
2. **DNS.** Chaque client résout ses noms avec le serveur reçu dans le bail :
   - le visiteur, avec le DNS externe ;
   - le personnel, avec SRV-INFRA, qui répond pour l'intranet et relaie les noms externes.
3. **Web.** Les deux clients reçoivent la page externe de test. Elle passe par le NAT de R-EDGE, et
   SRV-EXTERNAL ne voit que l'adresse traduite.
4. **Intranet, même service pour les deux.** Les deux clients demandent la même page de SRV-APP, à la même
   adresse et avec le même nom d'hôte.
   - **Le personnel** obtient la page.
   - **Le visiteur** est refusé en 2 ms. DSW-1 rejette sa demande et lui renvoie un ICMP « interdit par
     filtre ». SRV-APP ne voit rien passer, ni dans son journal ni sur son câble.
   - **La règle en cause** est la règle de refus prévue, `GUEST-10-deny-reseaux-internes`. Son compteur
     augmente de 1, autant que de demandes TCP du visiteur vues sur l'uplink. Aucune autre règle ne bouge
     pendant ce temps.
   - **Le compteur de la règle intranet du personnel** augmente de 6, autant que de paquets du personnel
     vers SRV-APP vus sur son uplink.

| | Essai 1 | Essai 2 |
|---|---|---|
| **GUEST-1** : adresse avant DHCP ; bail obtenu en | aucune ; 3,3 s | aucune ; 3,1 s |
| Bail : adresse / masque ; passerelle ; DNS ; serveur ; durée | 10.20.50.117 /24 ; 10.20.50.1 ; 203.0.113.10 ; 10.20.60.11 ; 600 s | 10.20.50.110 /24 ; idem |
| Demande relayée vue chez SRV-INFRA (P5) ; agent relais | oui (3 paquets) ; 10.20.50.2 | oui (3) ; 10.20.50.2 |
| **STAFF-1** : adresse avant DHCP ; bail obtenu en | aucune ; 3,3 s | aucune ; 3,1 s |
| Bail : adresse / masque ; passerelle ; DNS ; domaine | 10.20.55.28 /27 ; 10.20.55.1 ; 10.20.60.11 ; `smartmall.lan` | 10.20.55.12 /27 ; idem |
| Demande relayée vue chez SRV-INFRA (P5) ; agent relais | oui (3) ; 10.20.55.2 | oui (3) ; 10.20.55.2 |
| Baux enregistrés par SRV-INFRA (fichier de baux et `DHCPACK`) | 2 | 2 |
| **DNS** GUEST-1 : `www.exterieur.test` → par | 203.0.113.10 → 203.0.113.10 | idem |
| DNS STAFF-1 : `intranet.smartmall.lan` ; `www.exterieur.test` → par | 10.20.60.10 ; 203.0.113.10 → 10.20.60.11 | idem |
| **Web** : page externe (statut, marqueur) GUEST-1 ; STAFF-1 | 200, oui ; 200, oui | 200, oui ; 200, oui |
| Source vue par SRV-EXTERNAL | 198.51.100.2 (NAT) | idem |
| **Intranet** : STAFF-1 | 200, page reçue en 3,8 ms | 200, en 5,5 ms |
| GUEST-1, même URL `http://intranet.smartmall.lan/intranet/` à 10.20.60.10 | refusé : `EHOSTUNREACH` en 1,6 ms | refusé en 1,8 ms |
| Demande TCP du visiteur sur l'uplink SW-WIFI (P2) ; ICMP de refus de 10.20.50.2 | 1 ; 1 (code 13) | 1 ; 1 |
| Compteur `GUEST-10-deny-reseaux-internes` ; autres règles pendant ce refus | +1 ; 0 | +1 ; 0 |
| Compteur `STAFF-20-permit-intranet-srv-app` ; paquets du personnel vers SRV-APP (P4) | +6 ; 6 | +6 ; 6 |
| Trace du visiteur chez SRV-APP (journal Web, câble P6) | aucune | aucune |
| Environnement propre avant et après ; démon Open vSwitch inchangé | oui ; oui | oui ; oui |

Le bail prend environ 3 s parce que SRV-INFRA vérifie par ping que l'adresse est libre avant de
l'offrir (comportement par défaut de dnsmasq ; voir C-06).

## Choix d'émulation

Sur la VM `SmartMall-Enterprise` (Ubuntu, Open vSwitch 3.7.1, dnsmasq 2.92, BusyBox 1.37), le script
[`scripts/enterprise_wifi_trial.py`](../../scripts/enterprise_wifi_trial.py) construit les chemins prévus.
Il utilise huit espaces de noms, des paires veth et six ponts Open vSwitch, tous nommés `smw`. Le réseau de
la VM n'est pas touché, et IPv6 est désactivé sur les interfaces de l'essai.

```
GUEST-1 ~ AP-GUEST-A --(VLAN 50)-- SW-WIFI ==(trunk)==+
STAFF-1 ~ AP-STAFF   --(VLAN 55)-- SW-ADM  ==(trunk)==+== DSW-1 (SVI 50, 55, 60 ; relais DHCP ; règles d'accès)
SRV-INFRA, SRV-APP   --(VLAN 60)-- SW-SRV  ==(trunk)==+        --10.255.0.0/30-- R-EDGE (NAT) --198.51.100.0/30-- R-ISP --203.0.113.0/24-- SRV-EXTERNAL
```

`~` : liaison radio représentée par un câble [HC-07].

| Élément | Réalisation | Adresses et réglages | Provenance |
|---|---|---|---|
| GUEST-1, STAFF-1 | espace de noms **sans adresse ni route** ; client DHCP BusyBox `udhcpc`, qui applique le bail (adresse, passerelle, `resolv.conf` propre à l'espace de noms) | aucune au départ | clients de test : §4 ; représentation : [HC-07], Q-18 |
| AP-GUEST-A, AP-STAFF | pont OVS sans VLAN (borne en mode pont), sur un port d'accès de son switch | — | [F] ; forme : choix de l'essai (C-01) |
| SW-WIFI, SW-ADM, SW-SRV | ponts OVS | accès VLAN 50, 55, 60 ; uplinks en trunk avec VLAN natif 999, liste réduite au VLAN de l'essai | [F] |
| DSW-1 | pont OVS (commutation) + espace de noms (routage) | SVI 50 (/24), 55 et 60 (/27) : .2 et passerelle .1 ; route par défaut 10.255.0.1 | sous-réseaux, .1 : [F] ; .2 et .1 portés par DSW-1 : [D] |
| Relais DHCP de DSW-1 | dnsmasq en mode relais, DNS coupé, sur les SVI 50 et 55, vers SRV-INFRA | agent relais = adresse .2 de la SVI du client | relais sur les DSW : [D] |
| Règles d'accès de DSW-1 | `iptables`, une chaîne par VLAN, appliquée en entrée de la SVI (comme une ACL `in` sur l'interface VLAN Cisco) | voir ci-dessous | politique : [F] CDC §6.1, §7.1 ; forme : choix de l'essai (C-04) |
| SRV-INFRA | espace de noms + dnsmasq : DHCP des deux sous-réseaux relayés, DNS de la zone interne, relais des autres noms vers SRV-EXTERNAL | 10.20.60.11/27 | rôle : [F] ; adresse : choix de l'essai |
| SRV-APP | espace de noms + serveur Web : page intranet de test | 10.20.60.10/27 ; `/intranet/` | rôle : [F] ; adresse et page : choix de l'essai |
| R-EDGE | espace de noms ; NAT vers 198.51.100.2 des sources de l'ACL 10, plus SRV-INFRA seul | 10.255.0.1/30 ; 198.51.100.2/30 | ACL 10 : [F] ; ajout de SRV-INFRA : choix de l'essai (C-02) |
| R-ISP, SRV-EXTERNAL | espaces de noms ; R-ISP n'a pas de route vers 10.20.0.0/16 | SRV-EXTERNAL 203.0.113.10 : DNS (publie `www.exterieur.test`) et page Web de test | [F] ; noms : choix de l'essai |

**Baux (choix de l'essai).**

| Accès | Plage | Passerelle | DNS | Domaine | Durée |
|---|---|---|---|---|---|
| Visiteurs (VLAN 50) | 10.20.50.100 à .199 | 10.20.50.1 | 203.0.113.10 (externe) | — | 10 min |
| Personnel (VLAN 55) | 10.20.55.10 à .29 | 10.20.55.1 | 10.20.60.11 (SRV-INFRA) | `smartmall.lan` | 10 min |

**Règles d'accès de DSW-1**, dans l'ordre, chacune avec son compteur :

| Chaîne (SVI) | Règle | Correspondance | Action |
|---|---|---|---|
| `ACL_GUEST_IN` (SVI 50) | `GUEST-05-permit-dhcp-srv-infra` | UDP vers 10.20.60.11:67 (renouvellement du bail) | accepter |
| | `GUEST-10-deny-reseaux-internes` | vers 10.0.0.0/8 | **rejeter**, ICMP « interdit par filtre » (code 13) |
| | `GUEST-20-permit-exterieur` | le reste | accepter |
| `ACL_STAFF_IN` (SVI 55) | `STAFF-05-permit-dhcp-srv-infra` | UDP vers 10.20.60.11:67 | accepter |
| | `STAFF-10` et `STAFF-11-permit-dns-srv-infra` | UDP et TCP vers 10.20.60.11:53 | accepter |
| | `STAFF-20-permit-intranet-srv-app` | TCP vers 10.20.60.10:80 | accepter |
| | `STAFF-30-deny-autres-internes` | vers 10.0.0.0/8 | rejeter |
| | `STAFF-40-permit-web-exterieur` | le reste | accepter |

**Déroulement d'un essai.**
1. Construction ; démarrage des captures et des services.
2. Pour chaque client : état de l'interface, `udhcpc`, état de l'interface et du `resolv.conf`.
3. Requêtes DNS avec `dig`, qui lit le `resolv.conf` écrit par le client DHCP.
4. Page externe, à l'adresse résolue.
5. Relevé des compteurs ; page intranet par STAFF-1, à l'adresse que son DNS a donnée ; relevé.
6. Même requête par GUEST-1 ; relevé.
7. Arrêt, démontage, contrôle de propreté, analyse.

L'essai dure environ 15 s.

## Choix de configuration encore ouverts

L'essai a dû fixer ces points. Aucun n'est tranché par l'étude ; ils sont repris dans
[`RESEARCH_QUESTIONS.md`](RESEARCH_QUESTIONS.md) (Q-18) et doivent être confirmés avant de servir au dataset.

| N° | Point ouvert | Choix de l'essai | Autres options | Ce qui en dépend |
|---|---|---|---|---|
| C-01 | Forme des bornes et des clients (Q-18, O-04) | borne = pont L2 sur un port d'accès ; client = hôte filaire ; un seul VLAN par borne | borne en trunk portant plusieurs SSID ; borne comme hôte avec adresse de gestion (VLAN 90) | les cibles « borne » : avec un pont, une borne en panne coupe ses clients mais n'a pas d'adresse à sonder |
| C-02 | Comment le personnel résout les noms externes | SRV-INFRA relaie vers 203.0.113.10 ; pour sortir, **SRV-INFRA seul est ajouté au NAT** de R-EDGE | donner aussi un DNS externe au personnel (sans nom intranet par ce serveur) ; autre sortie pour les serveurs | **écart à l'ACL 10 [F]**, qui ne traduit que 31, 32, 50 et 55 : à valider ou à remplacer |
| C-03 | DNS des visiteurs | DNS externe 203.0.113.10, conforme à « externe uniquement » | SRV-INFRA, avec une exception DNS dans la règle des visiteurs | la règle visiteurs reste sans exception interne |
| C-04 | Forme et contenu des règles d'accès (la maquette n'a pas d'ACL inter-VLAN) | listes en entrée des SVI 50 et 55 ; refus par **rejet ICMP** (comme `ip unreachables` sur Cisco) | refus silencieux (le client attend jusqu'au délai) ; liste précise du « Web autorisé » du personnel (ici : tout l'extérieur) ; filtrage du trafic visiteur vers DSW-1 lui-même (non filtré ici) | la signature d'un refus dans les données : échec immédiat ou délai |
| C-05 | Plages, durée de bail, noms, adresses de SRV-APP et SRV-INFRA | voir les tableaux ci-dessus | — | le nombre de clients possibles par accès |
| C-06 | Vérification de l'adresse par ping avant l'offre DHCP | gardée (défaut de dnsmasq, ~3 s par bail) | désactivée (`--no-ping`) ; vérification courte comme Cisco IOS (2 pings, 500 ms) | **le délai d'obtention du bail** s'il devient une observation |
| C-07 | Relais sur les deux DSW (HSRP) | relais sur DSW-1 seul ; pas de DSW-2 | relais sur DSW-1 et DSW-2 : SRV-INFRA reçoit alors chaque demande en double | le journal DHCP attendu |
| C-08 | Isolation entre clients visiteurs, deuxième borne | non testée ; GUEST-2 et AP-GUEST-B non construits | isolation dans la borne ; deuxième client sur AP-GUEST-B | les cibles AP-GUEST-B et la séparation entre visiteurs |

## Observé ou déduit

Points de capture (`tcpdump` sur toute la durée de l'essai) :
- **P1** : GUEST-1 → AP-GUEST-A ;
- **P2** : uplink SW-WIFI → DSW-1 ;
- **P3** : STAFF-1 → AP-STAFF ;
- **P4** : uplink SW-ADM → DSW-1 ;
- **P5** : accès de SRV-INFRA ;
- **P6** : accès de SRV-APP ;
- **P7** : sortie de R-EDGE, après traduction.

| Passage | Point | Statut | Ce que montre la capture ou le journal |
|---|---|---|---|
| demande DHCP du client sans adresse | P1, P3 | **observé** | `0.0.0.0.68 > 255.255.255.255.67`, MAC du client, non étiqueté |
| demande sur l'uplink | P2, P4 | **observé** | même diffusion, `vlan 50` ou `vlan 55` |
| relais de DSW-1 vers SRV-INFRA | P5 et journal du relais | **observé** | `10.20.50.2.67 > 10.20.60.11.67`, `Gateway-IP 10.20.50.2`, `hops 1`, MAC du client (de même pour 55) ; « DHCP relay at 10.20.50.2 -> 10.20.60.11 » |
| bail accordé | journal et fichier de baux de SRV-INFRA ; client | **observé** | `DHCPACK(infra-eth0) <adresse> <MAC> GUEST-1` ; ligne de bail ; variables du bail reçues par `udhcpc` |
| vérification de l'adresse avant l'offre | P5 | **observé** | ping de SRV-INFRA vers l'adresse proposée, sans réponse |
| DNS du visiteur, via NAT | client, P7, journal DNS de SRV-EXTERNAL | **observé** | `SERVER: 203.0.113.10` ; requête vue « from 198.51.100.2 » |
| DNS du personnel, et relais de SRV-INFRA | client, journal de SRV-INFRA, P7 | **observé** | `SERVER: 10.20.60.11` ; « config intranet.smartmall.lan is 10.20.60.10 » ; « forwarded www.exterieur.test to 203.0.113.10 » |
| page externe, avant et après NAT | P2 ou P4, P7, journal Web de SRV-EXTERNAL | **observé** | `GET /` avec la source du client et le VLAN ; puis la source 198.51.100.2 |
| page intranet du personnel | P4, P6, journal Web de SRV-APP | **observé** | `GET /intranet/` de l'adresse du bail ; statut 200 |
| refus du visiteur par DSW-1 | P2, compteurs, client | **observé** | SYN vers 10.20.60.10:80 en `vlan 50` ; ICMP « admin prohibited filter » de 10.20.50.2 (MAC de la SVI 50) ; compteur de la règle de refus +1 ; `EHOSTUNREACH` |
| absence du visiteur chez SRV-APP | P6, journal Web de SRV-APP | **observé** (absence) | aucun paquet ni aucune requête de l'adresse du visiteur |
| acheminement à l'intérieur des ponts | | **déduit** | arrivée sur le segment suivant ; aucune capture interne aux ponts |
| passerelle virtuelle (HSRP), DSW-2, relais en double | | **non émulé** | voir C-07 |
| radio : association, WPA2, isolation des clients | | **hors périmètre** | [HC-07], E-07 ; voir C-01 et C-08 |

## Preuves

Elles sont dans
[`data/validation/enterprise_wifi_trial/20261205T225952Z/`](../../data/validation/enterprise_wifi_trial/20261205T225952Z/).

| Fichier (par essai, dans `trial1/` et `trial2/`) | Contenu |
|---|---|
| `GUEST-1_bail_udhcpc.env`, `STAFF-1_bail_udhcpc.env` | **baux côté client** : variables de chaque événement du client DHCP (`deconfig`, puis `bound` avec adresse, masque, passerelle, DNS, domaine, serveur, durée) |
| `srv-infra_baux.leases`, `srv-infra_dnsmasq.log` | **baux côté serveur** et journal de SRV-INFRA : échanges DHCP, requêtes DNS, réponses et relais vers SRV-EXTERNAL |
| `dsw1_relais_dhcp.log` | journal du relais DHCP de DSW-1 |
| `srv-external_dns.log` | requêtes reçues par le DNS de SRV-EXTERNAL, avec leur source |
| `srv-app_http.jsonl`, `srv-external_http.jsonl` | requêtes Web reçues : source, nom d'hôte, chemin, statut |
| `deroulement.jsonl` | le pilote de l'essai : état des interfaces avant et après DHCP, sortie de `udhcpc`, **réponses DNS** (`dig` complet), **résultats HTTP** (statut, taille, empreinte, page ou erreur), **compteurs** des règles d'accès avec la sortie brute de `iptables` |
| `P1.pcap` à `P7.pcap`, avec leur lecture texte `P*_<interface>.txt` (`tcpdump -nn -e -v -tt -A`) | captures aux sept points |
| `macs.json` | adresses MAC des clients, des serveurs internes, des SVI 50, 55, 60 et des sorties de DSW-1 et R-EDGE |
| `commands.json`, `trial.json` | chaque commande et son code retour ; précontrôle, règles d'accès et NAT appliqués, état propre avant et après, verdict par contrôle, observations |

Au niveau de la série : `preflight.json`, puis les contrôles `clean_before_1`, `down`, `clean_before_2` et
`clean_after` (`.json` et `.rc`). L'état propre couvre les espaces de noms, les ponts, les interfaces, les
processus et les `resolv.conf` par espace de noms (`/etc/netns`), pour cet essai et les trois précédents.

**Séries écartées.** Deux séries ont précédé celle-ci le même soir, et aucune n'est gardée.
- La première a échoué : dnsmasq n'a pas démarré, car son chemin de journal était relatif et dnsmasq
  travaille depuis `/`. Aucun bail n'a été distribué, et l'analyse a bien rendu « échec » sur tous les
  contrôles qui en dépendent.
- La deuxième a réussi, mais ses preuves contenaient des chemins absolus de la VM.

dnsmasq écrit désormais dans `/run/smw_wifi`, et ses fichiers sont copiés dans le dossier de l'essai.

## Commandes

Sur la VM, depuis la copie du dépôt, la série complète prend environ 35 secondes :

```bash
sudo bash scripts/run_enterprise_wifi_trials.sh
```

Pour relire le plan sans root : `python3 scripts/enterprise_wifi_trial.py plan`.

## Tests

[`tests/test_enterprise_wifi_trial.py`](../../tests/test_enterprise_wifi_trial.py) compte 17 tests, sans
root.
- **Plan :**
  - préfixe `smw` seul ;
  - aucune adresse ni route posée sur les clients ;
  - câbles de l'inventaire partagé ;
  - VLAN 50, 55, 60 et trunks ;
  - relais vers SRV-INFRA depuis les SVI .2 ;
  - NAT : ACL 10 inchangée, plus SRV-INFRA ;
  - règles en entrée des SVI 50 et 55, le refus avant l'autorisation générale.
- **Preuves :**
  - les deux essais et les contrôles de propreté ;
  - l'analyse relancée sur les preuves committées redonne le même verdict ;
  - lecture de l'agent relais et de l'ICMP de refus dans les captures.
- **Analyse sur des preuves altérées**, chacune devant échouer sur le bon contrôle :
  - client ayant déjà une adresse ;
  - bail hors du sous-réseau ;
  - visiteur recevant le DNS interne ;
  - relais absent chez SRV-INFRA ;
  - réponse DNS venue d'un autre serveur ;
  - visiteur obtenant la page intranet ;
  - visiteur demandant un autre service ;
  - refus non compté par la règle prévue ;
  - requête du visiteur arrivée chez SRV-APP.

## Suite

- Lire ce verdict et trancher C-01 à C-04, surtout C-02 (écart à l'ACL 10).
- Puis ajouter le rejeu de l'essai 1 dans la maquette, sur la fiche des bornes. Il montrera : le bail
  relayé, les réponses DNS, la page externe via le NAT, la page intranet du personnel et le refus du
  visiteur avec son compteur.
- Ajouter GUEST-2 sur AP-GUEST-B, et vérifier l'isolation entre visiteurs (C-08).
