# Pilotes de pannes Enterprise (phase 4.3)

**Date :** 6 décembre 2026.

**Lot :** les huit pilotes P1 à P8 du catalogue `52e914e` ([`FAULT_CATALOG.md`](FAULT_CATALOG.md) §9).
Ils ont tourné à la suite, sur la topologie de l'essai intégré `5aa8bf5`, entre 01:15 et 01:28 UTC.
Chaque pilote est parti d'un environnement propre et l'a rendu propre (`clean_before.json` et
`clean_after.json` vides ; codes de retour 0).

| Fichier | Contenu |
|---|---|
| [`scripts/enterprise_fault_pilots.py`](../../scripts/enterprise_fault_pilots.py) | plan, prédiction, injection, collecte, rétablissement, analyse (`plan`, `pilot P`, `analyze DIR`, `down`) |
| [`scripts/run_enterprise_fault_pilots.sh`](../../scripts/run_enterprise_fault_pilots.sh) | le lot P1 à P8, avec un contrôle de propreté avant et après |
| [`tests/test_enterprise_fault_pilots.py`](../../tests/test_enterprise_fault_pilots.py) | 9 tests : plan conforme au catalogue, prédiction tirée du catalogue, analyse sur un cas synthétique, et sur la preuve enregistrée (verdicts reproduits, mesures sans étiquette) |
| [`data/validation/enterprise_fault_pilots/20261206T011527Z/`](../../data/validation/enterprise_fault_pilots/20261206T011527Z/) | la preuve : un dossier par pilote (4 Mo en tout) |

La génération du dataset reste pour la phase 5.

## 1. Protocole

**Fenêtres.** Chaque pilote est une série de fenêtres de 16 s, sur la même topologie, sous le même
trafic :

| Pilote | Série |
|---|---|
| P1, P4, P5, P6, P8 | saine, panne, rétablie |
| P2, P3 | saine, panne A, rétablie, panne B, rétablie : les deux causes sous le même trafic |
| P7 | saine, puis trois fois panne et rétablie |

Dans chaque fenêtre, les quatre usages tournent ensemble :
- **paiement :** une transaction de POS-A, avec les compteurs NAT avant et après ;
- **vidéo :** CAM-ENTREE envoie une image toutes les 0,5 s pendant toute la série ; PC-SEC consulte la
  dernière image ;
- **parking :** commande depuis PC-SEC, rapports de position toutes les 2 s, badge local ;
- **Wi-Fi :** un visiteur qui **arrive sans adresse** (nouvelle adresse MAC à chaque fenêtre) et un membre
  du personnel qui **garde son bail**. En P5, ce dernier tente aussi un renouvellement.

**Prédiction avant l'essai.** Le fichier `verite_terrain.json` reçoit la prédiction avant la première
injection. Exemple pour P1 : prédiction écrite à 01:15:28, injection à 01:15:59. La prédiction a deux
parties :
- les flux touchés et préservés, tirés du catalogue ;
- l'attendu du pilote, en texte.

**Vérité terrain et mesures, séparées.**

| Fichier | Qui y a accès | Contenu |
|---|---|---|
| `verite_terrain.json` | personne d'autre que l'évaluation | prédiction, commandes d'injection et de rétablissement, étiquette de chaque fenêtre, instantanés de configuration (OVS, interfaces, routes, iptables, tc) |
| `mesures/` | le futur diagnostic | journaux des usages, journaux des services (DHCP, DNS, relais, HTTP), compteurs G2 par interface (paquets, octets, erreurs), compteurs des règles NAT et d'accès, bornes des fenêtres **sans étiquette** |

L'analyse lit les mesures sans le fichier de vérité terrain. Un test vérifie que `mesures/` ne
contient ni « scenario » ni « label ».

**Rétablissement vérifié.** Après chaque rétablissement, la configuration est relue et comparée à la
référence prise avant la première panne. Elle est identique dans les 10 cas.

**Causes encore compatibles.** Elles sont calculées en deux temps :
1. **par les usages :** les scénarios du catalogue testables dans la VM dont les flux touchés prévus
   sont exactement les flux touchés observés. C'est le calcul de l'analyse, avec le catalogue corrigé
   (§4) ;
2. **par les compteurs et les journaux :** chaque cause restante est confrontée à ce qu'elle
   laisserait voir. Il s'agit d'une **déduction** : ces autres causes n'ont pas été injectées.

## 2. Résultats par pilote

« Détectée » veut dire qu'au moins un usage s'écarte de la fenêtre saine. « Localisée » veut dire que
les mesures ne laissent qu'une cause du catalogue.

### P1 : coupure de UP1-SW-IOT

| | |
|---|---|
| Cible | lien UP1-SW-IOT (`d1-diot` down) |
| Usages touchés | parking : commande en délai d'attente, 0 commande reçue par IOT-GW, 0 rapport de position au lieu de 8 |
| Usages préservés | paiement, vidéo, consultation, Wi-Fi visiteur et personnel ; **le badge local ouvre toujours** |
| Compteurs | `d1-diot` et `siot-up1` muets ; `siot-p1` reçoit encore 13 paquets d'IOT-GW |
| Causes compatibles par les usages | 9, dont toutes les pannes de la zone IoT et le refus 81 → 70 |
| Après compteurs | **2** : la coupure de l'uplink et le VLAN 70 retiré de ce trunk. Ce sont les deux seules causes qui rendent muettes les deux extrémités de l'uplink pendant que le port d'IOT-GW reçoit encore : tout le trafic de SW-IOT est en VLAN 70. Une extinction de SW-IOT ferait taire `siot-p1`. Un trou noir laisserait des entrées. Un refus d'accès laisserait passer les rapports (P8). |
| Après rétablissement | retour normal ; configuration identique |
| Verdict | conforme ; **détectée, localisée au lien** UP1-SW-IOT, mais pas à la nature de la panne (coupure ou VLAN) |

### P2 : coupure d'ACC-POS-A, puis extinction de POS-A

| | Coupure d'ACC-POS-A | Extinction de POS-A |
|---|---|---|
| Usages touchés | paiement : 0 confirmé sur 1 tentative, « No route to host » | paiement : **aucune tentative** (la caisse est éteinte) |
| Usages préservés | tous les autres | tous les autres |
| Requêtes reçues par le service, compteur NAT 31 | 0, +0 | 0, +0 |
| Interfaces muettes | `posa-eth0`, `swn-p1`, `swn-up1`, `d1-dn1`, `d1-svi31`, `d1-svi31b` | **les mêmes** |
| Causes compatibles par les usages | 8 (POS-A, son accès, SW-COM-N et son uplink, SVI 31, VLAN 31, NAT 31) | les mêmes 8 |
| Après compteurs | 4 : POS-A, ACC-POS-A, SW-COM-N, UP1-SW-COM-N. Le NAT, la SVI et le VLAN laisseraient la caisse émettre (P6). Dans la VM, POS-A est le seul hôte de SW-COM-N : une panne du switch fait taire les mêmes ports. | les mêmes 4 |
| Après rétablissement | retour normal ; configuration identique | retour normal ; configuration identique |

**Comparaison sous le même trafic.** Les mesures réseau sont identiques : mêmes usages, mêmes
interfaces muettes, mêmes compteurs de règles. Seul le journal de la caisse diffère : une tentative en
échec si la caisse vit, rien si elle est éteinte. Ce journal reste sur la caisse quand son lien est
coupé. Le groupe hôte ≡ lien d'accès du catalogue (§7) est donc **confirmé**.

Verdict : conforme pour les deux. **Détectées ; non localisées** au-delà du segment
POS-A / SW-COM-N. Pour aller plus loin, il faut `X-HOTES` (un second hôte sur SW-COM-N) et `X-SUP`
(sondes).

### P3 : extinction de SW-SEC, puis trou noir de SW-SEC

| | Extinction | Trou noir (règle OVS `drop`) |
|---|---|---|
| Usages touchés | vidéo (0 image enregistrée sur 6, 6 échecs d'envoi), consultation, parking (commande et rapports) | les mêmes (0 sur 4, 4 échecs) |
| Usages préservés | paiement, Wi-Fi | paiement, Wi-Fi |
| Forme de l'échec | « No route to host » (ARP sans réponse) | **délai d'attente** |
| Compteurs de SW-SEC | **tous les ports muets** : `cam-eth0`, `pcsec-eth0`, `ssec-p1`, `ssec-p2`, `ssec-up1`, `d1-dsec` | **entrées sans sortie** : `ssec-p1` 18 reçus / 0 émis, `ssec-p2` 8 / 0, `ssec-up1` 13 / 0 ; la caméra émet encore (`cam-eth0` 18 émis) |
| Autres interfaces muettes | `d1-svi80`, `nvr-eth0`, `ssrv-p3` | `d1-svi80`, `nvr-eth0`, `ssrv-p3` |
| Causes compatibles par les usages | 3 : extinction, trou noir, coupure de UP1-SW-SEC | les mêmes 3 |
| Après compteurs | **1** : l'extinction. Une coupure de l'uplink laisserait la caméra et `ssec-p1` actifs. | **1** : le trou noir |
| Après rétablissement | retour normal ; configuration identique | retour normal ; configuration identique |

**Comparaison sous le même trafic.** Les usages ne séparent pas les deux causes ; **les compteurs G2,
si**. Le catalogue disait l'inverse (« distinct seulement par le contrôle ou G3 ») : la fiche est
corrigée (§4).

Verdict : conforme pour les deux. **Détectées et localisées.**

### P4 : VLAN 81 retiré de UP1-SW-SEC

| | |
|---|---|
| Cible | VLAN 81 sur le trunk `d1-dsec` (`trunks=999,80`) |
| Usages touchés | consultation (délai d'attente), parking (commande en délai d'attente, 0 rapport) |
| Usages préservés | **enregistrement vidéo (VLAN 80) intact**, paiement, Wi-Fi |
| Compteurs | `pcsec-eth0` émet 8 et ne reçoit rien ; `d1-svi81` émet 9 et ne reçoit rien ; l'uplink porte toujours la vidéo (540 paquets) |
| Causes compatibles par les usages | 4 : coupure ou extinction de PC-SEC, SVI 81, VLAN 81 sur UP1-SW-SEC |
| Après compteurs | **1** : PC-SEC émet, donc il n'est ni éteint ni coupé. La SVI 81 émet, donc elle n'est pas arrêtée. Le VLAN est perdu entre les deux. |
| Après rétablissement | retour normal ; configuration identique |
| Verdict | conforme ; **détectée et localisée** |

### P5 : DHCP de SRV-INFRA arrêté, DNS gardé

| | Visiteur qui arrive sans adresse | Personnel qui garde son bail |
|---|---|---|
| Fenêtre saine | bail en 3,4 s, DNS, Web | premier bail, DNS, intranet, Web |
| Fenêtre en panne | **pas de bail** (8,3 s d'essai), donc **pas de DNS ni de Web** | **DNS, intranet et Web intacts** ; seul le **renouvellement échoue** |
| Fenêtre rétablie | bail en 3,1 s, tout passe | renouvellement accepté |

| | |
|---|---|
| Usages préservés | paiement, vidéo, consultation, parking |
| Journaux | le relais de DSW-1 transmet les requêtes des VLAN 50 et 55 vers 10.20.60.11 ; le serveur ne répond pas ; le DNS de SRV-INFRA répond au personnel |
| Compteurs | aucune interface muette ; les compteurs d'accès visiteurs restent à 0 pendant la panne (pas d'adresse, donc pas de trafic) |
| Causes compatibles par les usages | 4 avec le catalogue corrigé : DHCP de SRV-INFRA, relais de DSW-1, coupure ou extinction de SRV-INFRA. Avec la prédiction d'origine : 0, car aucune fiche ne prévoyait la perte du Web visiteur. |
| Après journaux | **1** : le relais transmet, donc il marche. SRV-INFRA répond en DNS, donc il est allumé et joignable. Reste son DHCP. |
| Après rétablissement | retour normal ; configuration identique |
| Verdict | **non conforme à la prédiction du catalogue** ; conforme à l'attendu écrit du pilote ; **détectée et localisée** (par les journaux) |

**Contradiction avec le catalogue.** Le catalogue rattachait le Web visiteur au seul NAT et à la
route. Or un visiteur qui arrive sans adresse n'a rien sans bail. Le bail masque la panne pour un
client déjà servi, mais seulement jusqu'à son renouvellement. La fiche est corrigée (§4).

### P6 : règle NAT du VLAN 31 retirée

| | |
|---|---|
| Cible | R-EDGE, règle `POSTROUTING` de 10.20.31.0/28 |
| Usages touchés | paiement : **délai d'attente** (pas de refus), aucune requête reçue par le service |
| Usages préservés | vidéo, consultation, parking, Web visiteur et personnel ; les compteurs NAT des VLAN 50 et 55 montent comme en fenêtre saine (+2, +1) |
| Compteurs | aucune interface muette ; la caisse émet (`posa-eth0` 8 paquets) et la SVI 31 relaie (8 reçus) ; compteur NAT 31 immobile |
| Causes compatibles par les usages | 8 (les mêmes que P2) |
| Après compteurs | **1** : la caisse émet et la SVI relaie, ce qui écarte les 7 autres. Seule la traduction manque. |
| Après rétablissement | retour normal ; configuration identique |
| Verdict | conforme ; **détectée et localisée** |

### P7 : perte de 3 % sur UP1-SW-SRV, dans les deux sens, trois cycles

**Volume observé sur le lien.** En fenêtre saine, `d1-dsrv` voit passer de 487 à 504 paquets en 16 s,
soit environ 30 paquets/s et 73 à 75 ko. L'essentiel est la vidéo, puis la consultation, le DHCP, le DNS et
l'intranet. À 3 %, cela fait environ 14 paquets perdus par fenêtre, presque tous de la vidéo : les
flux ponctuels ne font que quelques paquets.

| Fenêtre | Images produites / enregistrées | Accusés > 0,15 s | Accusé max (s) | Âge consultation (s) | Bail visiteur (s) | Paquets `d1-dsrv` |
|---|---|---:|---:|---:|---:|---:|
| w01 saine | 34 / 34 | 0 | 0,007 | 0,14 | 3,37 | 504 |
| **w02 panne** | 29 / 29 | **4** | **1,041** | 0,29 | 5,22 | 457 |
| w03 rétablie | 33 / 33 | 0 | 0,005 | 0,06 | 3,10 | 488 |
| **w04 panne** | 30 / 30 | **2** | **1,047** | 0,43 | 3,10 | 465 |
| w05 rétablie | 33 / 33 | 0 | 0,002 | 0,03 | 3,11 | 487 |
| **w06 panne** | 28 / 29 | **1** | **2,088** | 0,22 | 3,11 | 434 |
| w07 rétablie | 32 / 32 | 0 | 0,004 | 0,47 | 3,17 | 487 |

| | |
|---|---|
| Usages touchés | vidéo, **dégradée** : pas d'image perdue, mais des accusés qui attendent une reprise TCP (1 à 2 s) et une caméra qui produit moins (28 à 30 images au lieu de 32 à 34) |
| Usages préservés | consultation, DHCP, DNS, intranet, Web, paiement, parking : aucun échec en 3 cycles |
| Compteurs | **aveugles** : les paquets jetés par la file `netem` ne sont pas comptés par l'interface (émis d'un côté = reçus de l'autre) ; aucune erreur |
| Causes compatibles par les usages | 6 avec le catalogue corrigé : pertes sur ACC-CAM-ENTREE, UP1-SW-SEC, UP1-SW-SRV ou ACC-NVR ; délai ou débit plafonné sur ACC-CAM-ENTREE |
| Après compteurs | 6 : rien ne sépare un tronçon du chemin de la vidéo d'un autre |
| Après rétablissement | retour normal à chaque cycle ; configuration identique |
| Verdict | **non conforme à la prédiction du catalogue** (5 flux prévus, 1 observé) ; **détectée de justesse, non localisée** |

**L'effet se distingue-t-il de la variation normale ?** Oui, mais avec peu de marge :
- **séparation complète :** les trois fenêtres en panne ont au moins un accusé au-delà de 0,15 s et un
  maximum supérieur à 1 s (le délai de reprise TCP). Les quatre fenêtres saines ou rétablies n'ont
  aucun accusé au-delà de 0,15 s, et leur maximum reste sous 0,01 s ;
- **marge mince :** w06 n'a qu'**un** accusé tardif ;
- **règle fixée avant l'essai trop stricte :** elle exige plus de 2 accusés tardifs et ne marque que
  w02. Les deux autres cycles ne sont détectés que par l'indicateur brut ;
- **pas de séparation sur les autres mesures :** l'âge de la consultation varie autant en fenêtre saine
  (0,03 à 0,47 s) qu'en panne (0,22 à 0,43 s). Un seul bail visiteur est plus lent (5,2 s).

**Contradiction avec le catalogue.** Le catalogue prévoyait la consultation, le DHCP, le DNS et
l'intranet touchés. À une requête par fenêtre, ils passent par leurs reprises. La fiche est corrigée
(§4).

### P8 : refus 81 → 70 ajouté sur DSW-1

| | |
|---|---|
| Cible | DSW-1, règle `FORWARD` en tête : 10.20.81.0/27 → 10.20.70.0/27, `REJECT icmp-admin-prohibited` |
| Usages touchés | parking : **commande refusée immédiatement** (« No route to host », c'est-à-dire l'ICMP d'interdiction) ; 0 commande reçue par IOT-GW |
| Usages préservés | **les rapports de position 70 → 81 continuent** (8, comme en fenêtre saine) ; consultation depuis le même PC-SEC ; vidéo, paiement, Wi-Fi |
| Compteurs | aucune interface muette ; compteur de la règle +1 |
| Causes compatibles par les usages | 9 (les mêmes que P1 : le flux parking réunit commande et rapports) |
| Après compteurs et forme de l'échec | **1** : les rapports qui continuent écartent les pannes du chemin IoT. Une SVI 70 arrêtée ou IOT-GW coupé les ferait taire. Le refus immédiat et le compteur de la règle désignent l'accès. |
| Après rétablissement | retour normal ; configuration identique |
| Verdict | conforme ; **détectée et localisée** |

## 3. Synthèse comparative

| Pilote | Scénario | Prédiction du catalogue | Détectée | Causes compatibles (usages → compteurs et journaux) | Localisée | Retour normal |
|---|---|---|---|---|---|---|
| P1 | `F-CUT-UP1-SW-IOT` | conforme | oui | 9 → 2 | au lien, pas à la nature | oui |
| P2 | `F-CUT-ACC-POS-A` | conforme | oui | 8 → 4 | non (segment) | oui |
| P2 | `F-OFF-POS-A` | conforme | oui | 8 → 4 | non (segment) | oui |
| P3 | `F-OFF-SW-SEC` | conforme | oui | 3 → 1 | oui | oui |
| P3 | `F-BH-SW-SEC` | conforme | oui | 3 → 1 | oui | oui |
| P4 | `F-VLAN-UP1-SW-SEC-VLAN_81` | conforme | oui | 4 → 1 | oui | oui |
| P5 | `F-SVC-SRV-INFRA-DHCP` | **non** : le Web visiteur tombe aussi | oui | 4 → 1 | oui (journaux) | oui |
| P6 | `F-NAT-R-EDGE-NAT_VLAN_31` | conforme | oui | 8 → 1 | oui | oui |
| P7 | `F-LOSS-UP1-SW-SRV` | **non** : seule la vidéo bouge | de justesse | 6 → 6 | non | oui |
| P8 | `F-ACL-DSW-1-ACL_81_vers_70` | conforme | oui | 9 → 1 | oui | oui |

**Les usages servent de capteurs indépendants.** Dans les 10 pannes, chaque usage hors du chemin de la
panne est resté sain. Les usages seuls détectent tout, mais localisent mal (3 à 9 causes). Les
compteurs G2 et les journaux des services ramènent 6 pannes sur 10 à une seule cause, et une septième
(P1) à un seul lien.

## 4. Corrections du catalogue

Le catalogue est régénéré : `python scripts/build_fault_catalog.py`. La version passe à « phase 4.3 ».

| Fiche | Avant | Après | Preuve |
|---|---|---|---|
| Flux `WIFI_VISITEURS:*:web` | dépend du NAT et de la route seulement | requiert aussi le bail du visiteur (`requiert`). Le DHCP, le relais, la règle d'accès DHCP et le chemin vers SRV-INFRA touchent donc aussi le Web visiteur | P5, fenêtre w02 : pas de bail, pas de DNS, pas de Web |
| Famille `PERTE`, usages dans la VM | tous les flux du chemin | seuls les flux continus (vidéo). La vue de conception garde tous les flux | P7 : 3 cycles, aucun échec hors vidéo |
| 13 pertes sur des liens sans vidéo (WAN, EDGE-1, accès et uplinks de la caisse, du Wi-Fi, de l'IoT, des serveurs) | testables | prérequis `X-CHARGE` ; testables dans la VM : 110 → 97 scénarios | P7 : à une requête par fenêtre, une perte de 3 % ne laisse aucun symptôme |
| Confusions `R-SW` (extinction ≡ trou noir d'un switch) | « distinct seulement par le contrôle ou G3 » | séparés par les compteurs G2 | P3, w02 contre w04 |
| `FAULT_CATALOG.md` §7 | « dégradation d'un lien : les compteurs (pertes) » | rien dans la VM : la file jette sans compter | P7 |
| Signaux à vérifier `R-SW`, `R-RELAIS`, et la question des baux dans `R-SVC` | ouverts | traités | P3, P5 |
| Mesure `CNT-IF` | « VM, collecte à ajouter » | « VM, déjà collectée » | les 8 pilotes |
| Pilotes | « à vérifier » | plus un champ `constat_4_3` par pilote | ce document |

Le fichier `verite_terrain.json` garde la prédiction **d'origine**. La colonne « prédiction » du §3
est jugée contre elle ; les causes compatibles, contre le catalogue corrigé.

## 5. Bilan

**Cibles distinctes réellement testées : 9.** Ce sont UP1-SW-IOT, ACC-POS-A, POS-A, SW-SEC,
UP1-SW-SEC, SRV-INFRA, R-EDGE, UP1-SW-SRV et DSW-1, avec 10 scénarios, sur les 34 cibles testables dans
la VM.

**Scénarios prêts pour la campagne (9).** Leur signature est stable, le retour est vérifié et la
prédiction est conforme ou corrigée :
- `F-CUT-UP1-SW-IOT`
- `F-CUT-ACC-POS-A` et `F-OFF-POS-A`, à étiqueter comme **groupe ambigu**
- `F-OFF-SW-SEC`
- `F-BH-SW-SEC`
- `F-VLAN-UP1-SW-SEC-VLAN_81`
- `F-SVC-SRV-INFRA-DHCP`, avec un client qui arrive à chaque fenêtre
- `F-NAT-R-EDGE-NAT_VLAN_31`
- `F-ACL-DSW-1-ACL_81_vers_70`

**Pas prêt : `F-LOSS-UP1-SW-SRV`.** Avant la campagne, il faut :
1. une règle de détection recalibrée et fixée d'avance, par exemple un accusé au-delà de 0,5 s (signe
   d'une reprise TCP). Sur les 7 fenêtres, elle séparerait 3/3 de 0/4, mais il faut la valider sur de
   nouvelles fenêtres ;
2. plus de volume ou des fenêtres plus longues (`X-CHARGE`), et un balayage 1, 3, 5 % ;
3. une mesure par tronçon pour localiser : sondes de `X-SUP` à chaque saut. Aujourd'hui, 6 causes
   restent compatibles.

**Observations à régler avant la campagne :**
- **Configuration visible dans les compteurs de règles.** La collecte lit les règles présentes : en P6,
  la règle NAT 31 **disparaît** de la liste ; en P8, la règle ajoutée y **apparaît**, sous le nom
  `PILOTE-P8-refus-81-vers-70`. Il faut décider :
  - soit la présence d'une règle est une mesure légitime (audit de configuration) ;
  - soit la collecte suit une liste fixe de règles, celle de la référence.
  
  Le script donne désormais à la règle injectée un nom neutre (`SEC-05-deny-iot`). La preuve de ce lot
  garde l'ancien nom. L'analyse n'utilise pas ces noms.
- **Redémarrage visible dans le journal du service.** En P5, le journal de dnsmasq montre l'arrêt et la
  relance sans plage DHCP. C'est ce qu'un vrai arrêt laisserait aussi, mais la relance trahit le
  mécanisme. Il faut garder ces lignes, ou n'exposer que les requêtes et les réponses.
- **Une seule erreur pour deux causes.** « No route to host » vient d'un ARP sans réponse (P2, P3
  extinction) **et** d'un refus ICMP (P8). Le diagnostic ne doit pas s'y fier seul.
- **Le flux parking réunit commande et rapports.** Les séparer dans les mesures distingue P8 de P1 dès
  les usages.
- **Un seul hôte par switch d'accès** dans la VM (SW-COM-N, SW-IOT) : une panne du switch et une panne
  de son hôte se confondent. Il faut `X-HOTES`.

**Extensions pour les autres scénarios :** celles du catalogue (`X-REDOND`, `X-HOTES`, `X-SUP`,
`X-CTRL`, `X-SVI`, `X-SONDE-BORD`, `X-SONDE-2`, `X-FLUX`), plus `X-CHARGE`, ajoutée par ce lot pour les
13 pertes sur les liens sans flux continu.

## 6. Reproduire

```powershell
python scripts/enterprise_fault_pilots.py plan                        # pilotes, fenêtres, prédictions
python scripts/enterprise_fault_pilots.py analyze data/validation/enterprise_fault_pilots/20261206T011527Z/P3
python -m unittest tests.test_enterprise_fault_pilots tests.test_fault_catalog
```

Le lot lui-même tourne dans la VM, en root, depuis une copie de `scripts/` et du catalogue :

```bash
sudo bash scripts/run_enterprise_fault_pilots.sh /tmp/smf_pilots/<horodatage>
```
