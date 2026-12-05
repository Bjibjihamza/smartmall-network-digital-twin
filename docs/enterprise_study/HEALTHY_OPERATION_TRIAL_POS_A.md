# Premier essai de fonctionnement sain : paiement de test POS-A → SRV-EXTERNAL

**Statut :** réussi, deux essais sur deux, 5 décembre 2026. Ce document rend compte d'un essai, pas d'une
campagne. Il applique [`HEALTHY_OPERATION.md`](HEALTHY_OPERATION.md) §1 sur le chemin principal de la
topologie v1 ([`TOPOLOGY_PROPOSAL.md`](TOPOLOGY_PROPOSAL.md) §5.1), en fonctionnement normal.

## Résultat

| | Essai 1 | Essai 2 |
|---|---|---|
| Référence | `TX-POSA-20261205T171406-F73AF2` | `TX-POSA-20261205T171410-2F71C9` |
| Le service a reçu le paiement | oui : une requête journalisée, caisse POS-A, même référence | oui |
| Source vue par le service | `198.51.100.2` (adresse extérieure de R-EDGE, après NAT) | `198.51.100.2` |
| Réponse du service | « acceptée », avec la référence reçue | idem |
| La caisse a reçu la réponse | oui, HTTP 200 ; résultat, référence et caisse vérifiés | oui |
| État final de la caisse | « Paiement confirmé » | « Paiement confirmé » |
| Passages confirmés par les captures | 5 sur 5, à l'aller et au retour | 5 sur 5 |
| Environnement propre avant et après | oui (aucun espace de noms, pont, lien ou processus `sme`) | oui |
| Démon Open vSwitch inchangé | oui (même PID) | oui |

Le second essai est reparti d'un environnement nettoyé et vérifié vide, avec une nouvelle référence.

## Ce qui a été construit

Sur la VM d'expérience `SmartMall-Enterprise` (Ubuntu, noyau 7.0, Open vSwitch 3.7.1), le script
[`scripts/enterprise_payment_trial.py`](../../scripts/enterprise_payment_trial.py) construit le seul chemin
principal, avec des espaces de noms Linux, des paires veth et deux ponts Open vSwitch. Tous les noms
commencent par `sme`, et le réseau de la VM n'est pas touché.

| Élément | Réalisation | Adresses et réglages | Provenance |
|---|---|---|---|
| POS-A | espace de noms | 10.20.31.10/28, passerelle 10.20.31.1 | VLAN 31 /28 et passerelle .1 : [F] ; adresse de l'hôte : choix de l'essai |
| SW-COM-N | pont OVS | port d'accès VLAN 31 ; uplink en trunk 31, VLAN natif 999 | [F] |
| DSW-1 | pont OVS (commutation) + espace de noms (routage) | SVI 31 : .2 et passerelle virtuelle .1 ; 10.255.0.2/30 vers R-EDGE ; route par défaut 10.255.0.1 | .2, .1 et route par défaut : [F] ; .1 porté par DSW-1 actif : [D] |
| R-EDGE | espace de noms | 10.255.0.1/30 ; 198.51.100.2/30 ; route 10.20.0.0/16 vers DSW-1 ; NAT « overload » vers 198.51.100.2 pour les sources de l'ACL 10 (VLAN 31, 32, 50, 55) | sous-réseaux et ACL 10 : [F] ; extrémité .2 : choix de l'essai |
| R-ISP | espace de noms | 198.51.100.1/30 ; 203.0.113.1/24 ; **aucune route vers 10.20.0.0/16** | sous-réseaux : [F] ; extrémités : choix de l'essai |
| SRV-EXTERNAL | espace de noms + service HTTP de paiement simulé | 203.0.113.10/24, port 80, journal par requête | [F] |

R-ISP n'a pas de route vers les adresses privées : la réponse ne peut revenir à POS-A que par la
traduction de R-EDGE. L'adresse du service est utilisée directement, car le serveur DNS des caisses reste
ouvert (Q-22).

**La transaction.** POS-A envoie un `POST /paiement` qui contient son identifiant de caisse et une
référence unique. Le service journalise la requête, puis répond « acceptée » avec la référence reçue. La
caisse ne déclare le paiement confirmé qu'après avoir vérifié trois choses dans la réponse :
- le résultat « acceptée » ;
- la même référence ;
- la même caisse.

## Observé ou déduit

Des captures `tcpdump` sont prises en cinq points du chemin. Dans chaque essai, le paquet d'ouverture de
la connexion porte le même numéro de séquence aux cinq points : c'est donc bien la même connexion qui
traverse tout le chemin.

| Passage | Statut | Preuve |
|---|---|---|
| POS-A → SW-COM-N | **observé**, aller et retour | P1 (`swn-p1`) : trames non étiquetées, 10.20.31.10 ↔ 203.0.113.10 |
| SW-COM-N → DSW-1, dans le VLAN 31 | **observé**, aller et retour | P2 (`swn-up1`) : trames 802.1Q, `vlan 31` |
| DSW-1 → R-EDGE | **observé**, aller et retour | P3 (`re-gi01`) : source encore privée 10.20.31.10, adresses MAC changées par le routage de DSW-1 |
| Traduction sur R-EDGE | **observée** | P3 → P4 : source 10.20.31.10 réécrite en 198.51.100.2, même port ; entrée `conntrack` ; compteur de la règle VLAN 31 passé de 0 à 1 ; source 198.51.100.2 dans le journal du service |
| R-EDGE → R-ISP | **observé**, aller et retour | P4 (`re-wan`) |
| R-ISP → SRV-EXTERNAL | **observé**, aller et retour | P5 (`srv-eth0`) |
| Référence de la transaction | **observée dans les journaux** | journal de la caisse et journal du service ; les captures ne décodent pas le contenu HTTP |
| Acheminement à l'intérieur de chaque équipement | **déduit** | arrivée sur le segment suivant ; aucune capture interne |
| DSW-1 passerelle active (HSRP) | **déduit, non émulé** | .1 configuré directement sur DSW-1 ; pas de DSW-2, pas de HSRP |
| Liaison de secours vers DSW-2, spanning tree | **hors périmètre** | non construits (chemin principal seulement) |
| Filtrage inter-VLAN (matrice §7.1), DNS | **non émulés** | seul le NAT de l'ACL 10 est en place |

Aucune latence n'est mesurée ni revendiquée. Les horodatages des journaux servent seulement à l'ordre des
événements.

## Preuves

Elles sont dans [`data/validation/enterprise_payment_trial/20261205T171406Z/`](../../data/validation/enterprise_payment_trial/20261205T171406Z/).

| Fichier (par essai, dans `trial1/` et `trial2/`) | Contenu |
|---|---|
| `caisse_POS-A.jsonl` | journal de la caisse : demande envoyée, réponse reçue et vérifiée, état final |
| `service_SRV-EXTERNAL.jsonl` | journal du service : source vue, requête, réponse |
| `nat_R-EDGE.json` | compteurs de la règle NAT avant et après, table `conntrack` |
| `P1.pcap` à `P5.pcap`, avec leur lecture texte `P*_<interface>.txt` | captures aux cinq points |
| `commands.json` | chaque commande exécutée et son code retour |
| `trial.json` | précontrôle, état propre avant et après, verdict et passages |

Au niveau de la série : `last_run.log` (sortie complète), `preflight.json`, puis les contrôles
`clean_before_1`, `down`, `clean_before_2` et `clean_after` (`.json` et `.rc`).

## Commandes

Sur la VM, depuis la copie du dépôt, la série complète (précontrôle, essai 1, nettoyage, essai 2) prend
environ 20 secondes :

```bash
sudo bash scripts/run_enterprise_payment_trials.sh 2>&1 | tee last_run.log
```

Un essai seul, puis le nettoyage et sa vérification :

```bash
sudo python3 -B scripts/enterprise_payment_trial.py trial --out results/essai
sudo python3 -B scripts/enterprise_payment_trial.py down
sudo python3 -B scripts/enterprise_payment_trial.py check-clean
```

Sans root, pour relire le plan :

```bash
python3 scripts/enterprise_payment_trial.py plan
```

Il affiche les 74 commandes de construction et celles du démontage.

## Tests

[`tests/test_enterprise_payment_trial.py`](../../tests/test_enterprise_payment_trial.py) compte 9 tests,
sans root, passés sous Windows et dans la VM.
- **Plan :** adresses documentées, liens de l'inventaire partagé, VLAN 31 en accès et en trunk, NAT limité
  à l'ACL 10, aucune route de retour sur R-ISP, démontage complet en commençant par les ponts.
- **Analyse des preuves :** essai réussi ; essai perdu après la traduction, qui donne le dernier point
  observé ; mauvaise référence ou absence de traduction, qui sont refusées.

## Suite

- Fait : l'essai 1 se rejoue dans les vues 2D et 3D, hors ligne, avec ses preuves ([`viewer/enterprise/README.md`](../../viewer/enterprise/README.md), « Rejouer le paiement enregistré »).
- Étendre l'essai aux trois autres caisses, puis aux autres usages de `HEALTHY_OPERATION.md`.
- Ajouter DSW-2, le trunk et HSRP (ou VRRP), puis vérifier que l'essai reste sain quand on bascule sur le
  secours.
