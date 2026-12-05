# Troisième essai de fonctionnement sain : la barrière du parking, par badge et depuis PC-SEC

**Statut :** réussi, deux essais sur deux, 5 décembre 2026. Ce document rend compte d'un essai, pas d'une
campagne. Il applique [`HEALTHY_OPERATION.md`](HEALTHY_OPERATION.md) §3 sur le chemin principal de la
topologie v1 entre le poste de commande et le contrôleur IoT ([`TOPOLOGY_PROPOSAL.md`](TOPOLOGY_PROPOSAL.md),
F-BADGE et F-PARK), en fonctionnement normal.

## Verdict

Dans les deux essais, les trois cas demandés sont validés.

1. **Badge autorisé, réseau indisponible.** Le badge est accepté localement par IOT-GW. La barrière
   s'ouvre, le capteur lit « ouverte » 1,0 s après l'ordre, puis « fermée » après la refermeture
   automatique. Pendant toute la coupure, PC-SEC ne joint pas IOT-GW : connexion TCP et ping échouent,
   avant et après le badge. Aucun échange lié au badge ne passe sur le câble du contrôleur.
2. **Badge refusé.** La barrière est fermée au départ. Le badge inconnu est refusé, aucun ordre n'est
   donné à la barrière, et le capteur lit toujours « fermée » 3 s plus tard.
3. **Commande distante.** PC-SEC envoie la commande d'ouverture. Il reçoit l'accusé de réception
   d'IOT-GW, puis la position « ouverte » lue par le capteur. Les deux messages portent le numéro de la
   commande, dans cet ordre, sur PC-SEC et aux quatre points de capture. La commande est routée de 81
   vers 70 par DSW-1, la réponse de 70 vers 81.

Le retour périodique de position est inclus. Sur PC-SEC, la position connue a 1,4 s juste avant la
commande, sous le seuil de l'essai (2,5 s). En fin de coupure, elle a 13,0 s : PC-SEC sait que son
information est périmée.

| | Essai 1 | Essai 2 |
|---|---|---|
| **Cas 1** : réseau coupé pendant tout le cas (uplink SW-IOT sans porteuse) | oui | oui |
| Badge `BADGE-0042` accepté localement, ordre local d'ouverture | oui | oui |
| Capteur « ouverte » après l'ordre, puis « fermée » | 1,008 s ; oui | 1,019 s ; oui |
| PC-SEC → IOT-GW pendant la coupure, avant et après le badge (TCP 7000, ping) | échec, échec | échec, échec |
| Paquets de PC-SEC au-delà de DSW-1 ; sur l'uplink SW-IOT (P3) | 0 ; 0 | 0 ; 0 |
| Câble d'IOT-GW (P4) entre le badge et la refermeture | rapports périodiques seulement | idem |
| **Cas 2** : barrière fermée au départ, badge `BADGE-9999` refusé | oui | oui |
| Ordre donné à la barrière ; changement lu par le capteur | aucun ; aucun | aucun ; aucun |
| **Cas 3** : accusé reçu par PC-SEC, délai depuis la commande | 0,003 s | 0,003 s |
| Position « ouverte » reçue, délai depuis la commande | 1,019 s | 1,011 s |
| Même numéro de commande ; accusé avant position, sur PC-SEC et aux 4 points | oui ; oui | oui ; oui |
| Position = changement lu par le capteur (même horodatage) | oui | oui |
| Commande routée 81 → 70 ; position routée 70 → 81 par DSW-1 | oui ; oui | oui ; oui |
| **Retour périodique** : rapports reçus hors coupure, âge à la réception | 12, ≤ 3 ms | 12, ≤ 5 ms |
| Rapports perdus pendant la coupure | 6 (n° 5 à 10) | 6 (n° 5 à 10) |
| Âge de la position connue sur PC-SEC : fin de coupure ; avant la commande ; fin d'essai | 13,0 s ; 1,4 s ; 0,1 s | 13,0 s ; 1,4 s ; 0,0 s |
| Environnement propre avant et après ; démon Open vSwitch inchangé | oui ; oui | oui ; oui |

Le second essai est reparti d'un environnement nettoyé et vérifié vide.

## Choix d'émulation

Sur la VM `SmartMall-Enterprise` (Ubuntu, Open vSwitch 3.7.1), le script
[`scripts/enterprise_parking_trial.py`](../../scripts/enterprise_parking_trial.py) construit le chemin
principal PC-SEC → SW-SEC → DSW-1 → SW-IOT → IOT-GW. Il utilise trois espaces de noms, des paires veth et
trois ponts Open vSwitch, tous nommés `smp`. Le réseau de la VM n'est pas touché, et IPv6 est désactivé
sur les interfaces de l'essai pour que les captures ne montrent que son trafic.

| Élément | Réalisation | Adresses et réglages | Provenance |
|---|---|---|---|
| PC-SEC | espace de noms + trois programmes : réception du retour périodique, test de joignabilité, commande | 10.20.81.10/27, passerelle 10.20.81.1 | [F] ; poste de commande : [HC-12] |
| SW-SEC | pont OVS | accès VLAN 81 (PC-SEC) ; uplink en trunk 80, 81, VLAN natif 999 | [F] |
| DSW-1 | pont OVS (commutation) + espace de noms (routage) | SVI 81 et SVI 70 : .2 et passerelle .1 | VLAN 70 /27, .2 et .1 : [F] ; .1 porté par DSW-1 actif : [D] |
| SW-IOT | pont OVS | uplink en trunk 70, VLAN natif 999 (liste minimale) ; accès VLAN 70 (IOT-GW) | [F] |
| IOT-GW | espace de noms + programme contrôleur | 10.20.70.10/27, passerelle 10.20.70.1 ; commande TCP 7000 | adresse : [F] (catalogue des cibles) ; port : choix de l'essai |
| BADGE-PARKING, DOOR-PARKING, CAPTEUR-PARKING | **objets du programme contrôleur**, dans l'espace de noms d'IOT-GW ; aucune interface réseau | voir ci-dessous | locaux à IOT-GW : [HC-12] |

**Les objets locaux.** Ils ne sont reliés à aucun switch, conformément à HC-12.
- Le **lecteur de badge** lit une file locale (FIFO) : présenter un badge, c'est y écrire son numéro.
  Un seul badge est autorisé, `BADGE-0042` ; `BADGE-9999` est inconnu (choix de l'essai).
- La **barrière** est un moteur : sur ordre, elle passe « en mouvement », puis « ouverte » ou « fermée »
  après 1 s de course. Ouverte, elle se referme d'elle-même 2 s plus tard (choix de l'essai).
- Le **capteur** lit la position physique de la barrière toutes les 20 ms et signale chaque changement
  au contrôleur. Il est distinct de l'ordre : une barrière qui recevrait l'ordre sans bouger ne ferait
  pas changer le capteur.
- Une **console locale** de maintenance, autre FIFO, permet de relever ce que lit le capteur à un
  instant donné (« lire ») ; elle sert au cas 2.

**Réseau indisponible (cas 1).** L'extrémité DSW-1 de l'uplink UP1-SW-IOT (`d1-diot`) est mise à l'arrêt.
Côté SW-IOT, l'uplink perd sa porteuse (`NO-CARRIER`), état relevé dans `deroulement.jsonl`. La liaison de
secours vers DSW-2 n'est pas construite, donc IOT-GW est isolé du reste du réseau, tout en restant relié à
SW-IOT. Le contrôleur, lui, n'est pas prévenu : il continue de fonctionner seul.

**Échanges distants (O-03 et Q-24 restent ouvertes).** Les formats suivants sont des choix de l'essai :
- **commande :** PC-SEC ouvre une connexion TCP vers IOT-GW:7000 et envoie une ligne JSON
  `{"type": "commande", "commande": "CMD-PCSEC-<horodatage>", "action": "ouvrir", "poste": "PC-SEC"}` ;
- **accusé :** IOT-GW répond aussitôt `{"type": "accuse", "commande": …}`, puis donne l'ordre à la
  barrière ;
- **position :** quand le capteur lit « ouverte », IOT-GW envoie `{"type": "position", "commande": …,
  "position": "ouverte", "capteur_a": <heure du changement lu par le capteur>}` sur la même connexion.
  Sans confirmation du capteur sous 5 s, il enverrait « non confirmée » ;
- **autorisation :** seul 10.20.81.10 est accepté comme poste de commande. CDC §7.1 autorise PC-SEC vers
  l'interface de contrôle [F] ; aucune ACL réseau n'est émulée ;
- **retour périodique :** toutes les 2 s, IOT-GW envoie à PC-SEC (UDP 7001) la position lue par le
  capteur et l'heure de la lecture (HC-12 dit « toutes les N s » ; N = 2 s ici). PC-SEC garde la dernière
  position reçue.

**Âge de la position sur PC-SEC.** C'est l'écart entre l'instant où PC-SEC consulte sa position connue et
l'heure de lecture du capteur. Les hôtes partagent l'horloge de la VM. Le seuil de l'essai est une
période plus 0,5 s, soit 2,5 s : au-delà, au moins un rapport manque. Ce seuil ne tranche pas O-03.

**Valeurs observées.** Les délais (accusé en 3 ms, position en 1,0 s, âge à la réception de quelques ms)
viennent d'une VM au repos. La seconde de la position est la course choisie de la barrière, pas une
mesure. Aucune performance n'est revendiquée.

**Déroulement de chaque essai :**
1. contrôle d'un environnement propre, construction, captures aux quatre points ;
2. démarrage de PC-SEC (réception) et d'IOT-GW ; 6 s de retour périodique ;
3. cas 1 : coupure, test de joignabilité, badge autorisé, attente de la refermeture, second test,
   relevé de la position connue sur PC-SEC, rétablissement ;
4. cas 2 : relevé du capteur, badge refusé, attente d'une durée d'ouverture complète, second relevé ;
5. cas 3 : position connue, commande, attente de la refermeture, position connue en fin d'essai ;
6. démontage, contrôle de propreté, conversion des captures et analyse.

## Observé ou déduit

Des captures `tcpdump` sont prises en quatre points, tous sur des ports Open vSwitch. Le contenu des
messages (`-A`) est lu dans les captures : chaque paquet est relié à sa commande par son numéro.

| Cas | Passage | Point | Statut | Ce que montre la capture |
|---|---|---|---|---|
| 3 | PC-SEC → SW-SEC | P1 (`ssec-p2`) | **observé**, aller et retour | commande, puis accusé, puis position, même numéro ; non étiquetés ; réponses en TTL 63 |
| 3 | SW-SEC → DSW-1 | P2 (`ssec-up1`) | **observé**, aller et retour | `vlan 81` ; commande en TTL 64 ; accusé et position en TTL 63, MAC source de la SVI 81 de DSW-1 : **routés 70 → 81** |
| 3 | DSW-1 → SW-IOT | P3 (`siot-up1`) | **observé**, aller et retour | `vlan 70` ; commande en TTL 63, MAC source de la SVI 70 de DSW-1 : **routée 81 → 70** ; accusé et position en TTL 64 |
| 3 | SW-IOT → IOT-GW | P4 (`siot-p1`) | **observé**, aller et retour | non étiquetés ; même connexion qu'en P1 (même numéro de séquence) |
| 3 | ordre des messages | P1 à P4 et journaux | **observé** | accusé avant position aux quatre points, sur PC-SEC et dans le journal d'IOT-GW (commande reçue, accusé, ordre, capteur « ouverte », position envoyée) |
| 1 | badge → contrôleur → barrière → capteur | journal d'IOT-GW | **observé** (journal local) | événements marqués `canal: local` ; aucun paquet correspondant |
| 1 | coupure | P3 et P2 | **observé** | P3 : aucun paquet pendant la coupure ; P1 et P2 : tentatives de PC-SEC, puis « hôte injoignable » renvoyé par DSW-1 |
| 1 | câble d'IOT-GW pendant le badge | P4 | **observé** | seuls les rapports périodiques UDP d'IOT-GW, qui s'arrêtent à SW-IOT |
| 2 | badge refusé | journal d'IOT-GW | **observé** (journal local) | refus, aucun ordre, capteur sans changement |
| Tous | acheminement à l'intérieur des ponts | | **déduit** | arrivée sur le segment suivant ; aucune capture interne aux ponts |
| Tous | DSW-1 passerelle active (HSRP) | | **déduit, non émulé** | .1 configuré directement sur DSW-1 ; pas de DSW-2 ni de HSRP |
| Tous | liaisons de secours vers DSW-2, spanning tree | | **hors périmètre** | non construites ; la coupure du cas 1 isole donc IOT-GW |
| Tous | filtrage inter-VLAN (matrice §7.1) | | **non émulé** | PC-SEC → IOT-GW est autorisé par la matrice [F] ; seul le contrôleur vérifie l'adresse du poste |
| Tous | fumée → sirène (F-IOT) | | **hors périmètre** | autres objets locaux d'IOT-GW, non simulés ici |

## Preuves

Elles sont dans
[`data/validation/enterprise_parking_trial/20261205T214142Z/`](../../data/validation/enterprise_parking_trial/20261205T214142Z/).

| Fichier (par essai, dans `trial1/` et `trial2/`) | Contenu |
|---|---|
| `iot-gw_controleur.jsonl` | **événements locaux** du contrôleur : badges présentés, acceptés ou refusés, ordres à la barrière (origine : badge, commande, refermeture automatique), changements lus par le capteur, relevés de la console ; et côté réseau : commande reçue, accusé et position envoyés, rapports périodiques |
| `poste_PC-SEC.jsonl` | **PC-SEC** : tests de joignabilité, rapports périodiques reçus et leur âge, positions connues et leur âge, commande, accusé, position, vérifications |
| `deroulement.jsonl` | le pilote de l'essai : début et fin de chaque cas, coupure et rétablissement avec l'état des interfaces, badges présentés |
| `P1.pcap` à `P4.pcap`, avec leur lecture texte `P*_<interface>.txt` (`tcpdump -nn -e -v -tt -A`) | captures aux quatre points, sur toute la durée de l'essai |
| `macs.json` | adresses MAC de PC-SEC, d'IOT-GW et des SVI 81 et 70 de DSW-1 |
| `commands.json`, `trial.json` | chaque commande et son code retour ; précontrôle, état propre avant et après, réglages, verdict par cas, passages, chronologie |

Au niveau de la série : `last_run.log`, `preflight.json`, puis les contrôles `clean_before_1`, `down`,
`clean_before_2` et `clean_after` (`.json` et `.rc`).

## Commandes

Sur la VM, depuis la copie du dépôt, la série complète prend environ 75 secondes :

```bash
sudo bash scripts/run_enterprise_parking_trials.sh 2>&1 | tee last_run.log
```

Pour relire le plan sans root : `python3 scripts/enterprise_parking_trial.py plan`.

## Tests

[`tests/test_enterprise_parking_trial.py`](../../tests/test_enterprise_parking_trial.py) compte 15 tests, passés sous Windows et dans la VM,
sans root.
- **Plan :** préfixe `smp` seul ; aucun objet local dans la construction réseau ; chemin et câbles de
  l'inventaire partagé (sans UP2-SW-IOT) ; adresses, VLAN 70 et 81, trunks, routage sur DSW-1 ; coupure
  sur l'extrémité DSW-1 de UP1-SW-IOT.
- **Preuves :** les deux essais et les contrôles de propreté ; l'analyse relancée sur les preuves
  committées redonne le même verdict ; lecture du VLAN, du TTL, de la MAC et des messages dans les captures.
- **Analyse sur des preuves altérées**, chacune devant échouer sur le bon contrôle :
  - IOT-GW joignable pendant la coupure ;
  - barrière qui ne s'ouvre jamais ;
  - badge refusé qui ouvre quand même ;
  - accusé reçu après la position ;
  - position portant un autre numéro de commande ;
  - commande absente de l'uplink SW-IOT ;
  - position connue périmée avant la commande.

## Suite

- Fait : l'essai 1 se rejoue depuis la fiche de la barrière, hors ligne, avec ses preuves ; la position connue sur PC-SEC y apparaît périmée pendant la coupure ([`viewer/enterprise/README.md`](../../viewer/enterprise/README.md), « Rejouer l'essai barrière enregistré »).
- Trancher O-03 et Q-24 : format des messages, délai d'ouverture attendu, période du retour de position.
  L'essai fournit une forme qui fonctionne et sépare bien réception de la commande et confirmation.
- Ajouter les cas de panne locale : accusé sans changement du capteur (barrière bloquée), capteur muet.
  Le contrôleur répond alors « non confirmée », déjà prévu mais non exercé ici.
- Émuler DSW-2 et la liaison de secours : la coupure de UP1-SW-IOT ne devrait alors plus isoler IOT-GW.
