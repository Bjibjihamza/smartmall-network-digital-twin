# Fonctionnement normal de SmartMall Enterprise : comment le vérifier

**Statut :** document d'étude, 4 décembre 2026. Aucune campagne ni code ici. Il dit ce qu'on vérifiera
dans le futur émulateur pour affirmer que le centre fonctionne normalement, avant toute panne.

**Base :**
- topologie v1 : [`TOPOLOGY_PROPOSAL.md`](TOPOLOGY_PROPOSAL.md) §0, §2 et §5 ;
- choix retenus : [D-005](DECISIONS.md) ;
- capacités actuelles de l'émulateur : [`TOPOLOGY_REFERENCE.md`](TOPOLOGY_REFERENCE.md) §4.

Les balises suivent la convention de la proposition :
- **[F]** fait documenté ;
- **[D]** déduit de la conception ;
- **[HC-xx]** hypothèse de conception.

## Principe

Un usage fonctionne quand **l'utilisateur obtient le résultat qu'il attend**. Qu'un équipement
réponde à un ping ne suffit pas. Chaque usage est donc découpé en étapes, et chaque étape a sa preuve :

- **Qui déclenche :** la personne ou l'objet qui agit. Dans l'émulateur, ce sera un script lancé sur
  l'hôte qui le représente.
- **Par où :** les équipements et les services traversés, d'après les trajets [D] de la proposition
  §5. DSW-1 est la passerelle active et la racine ; les uplinks vers DSW-2 sont des liaisons de secours
  prévues, bloquées en régime normal.
- **Résultat attendu :** ce que l'utilisateur constate.
- **Où vérifier :** au moins deux endroits, côté demandeur et côté service. Une preuve d'un seul côté
  ne distingue pas « la demande n'est pas partie » de « la réponse n'est pas revenue ».
- **Aujourd'hui :** ce que l'émulateur permet déjà (✅), en partie (◐) ou pas encore (❌).

Ces vérifications servent d'abord de **contrôle d'acceptation** : un scénario de panne n'a de sens
que si le même scénario sans panne passe tous ces contrôles. Savoir si elles entrent aussi dans le
dataset comme observations reste ouvert (voir la décision O-05).

## 1. Caisses et service de paiement partagé

**Équipements :**
- POS-A et POS-C sont sur SW-COM-N, en VLAN 31 et 33 ;
- POS-B et POS-D sont sur SW-COM-S, en VLAN 32 et 34 ;
- le service de paiement est l'usage « paiement » de SRV-EXTERNAL (203.0.113.10) [F] ;
- la sortie passe par le NAT de R-EDGE (ACL 10, à étendre aux VLAN 33 et 34 [HC-01]).

**Preuve :** une **transaction de test** émise par chaque caisse reçoit une réponse « acceptée ».
Chaque transaction porte l'identifiant de sa caisse. Après le NAT, les quatre caisses arrivent toutes
avec l'adresse extérieure de R-EDGE : c'est cet identifiant qui permet au service de les distinguer.

| Étape | Qui déclenche | Par où | Résultat attendu | Où vérifier | Aujourd'hui |
|---|---|---|---|---|---|
| Résolution du nom du service | la caisse, au début de la transaction | POS-x → SW-COM-N/S → DSW-1 → serveur DNS (à fixer, O-01) | adresse 203.0.113.10 | caisse : réponse DNS ; serveur DNS : journal de la requête | ❌ pas de DNS |
| Transaction de test | le vendeur ; script sur POS-A à POS-D | POS-x → SW-COM-N/S → DSW-1 (passerelle .1) → R-EDGE (NAT) → R-ISP → SRV-EXTERNAL [D] | réponse « acceptée » avec un numéro de transaction, sous un délai à fixer (O-01) | caisse : code, numéro, délai ; SRV-EXTERNAL : journal avec l'identifiant de la caisse et la source NAT ; R-EDGE : entrée de traduction | ❌ pas de nœud routeur, de NAT ni de service |
| Partage du service | les quatre caisses, dans la même fenêtre | les deux galeries, puis le même chemin à partir de DSW-1 | quatre réponses acceptées, aucune transaction perdue ni attribuée à une autre caisse | journal du service : 4 identifiants de caisse, numéros distincts | ❌ |
| Cloisonnement | script sur PC-SHOP-A | PC-SHOP-A → DSW-1 → SRV-EXTERNAL | refus : seuls les VLAN de caisse et de Wi-Fi sont traduits [F] | PC-SHOP-A : échec ; SRV-EXTERNAL : aucune trace | ❌ pas d'ACL |

**Premier essai :** la transaction de test de POS-A a été réalisée dans la VM sur le chemin principal, avec
l'adresse du service connue d'avance. Les deux essais ont réussi, et la traduction de R-EDGE a été observée.
Voir [`HEALTHY_OPERATION_TRIAL_POS_A.md`](HEALTHY_OPERATION_TRIAL_POS_A.md).

## 2. Caméras : production, réception et consultation

**Équipements :**
- CAM-ENTREE, CAM-PARKING et CAM-GALERIE sont sur SW-SEC, en VLAN 80 ;
- le NVR est sur SW-SRV, en VLAN 80 [HC-04] ;
- PC-SEC est sur SW-SEC, en VLAN 81.

L'enregistrement reste commuté dans le VLAN 80. La consultation est routée de 81 vers 80 par DSW-1 [D].

**Trois preuves distinctes**, car chacune localise un problème différent :
- **Production :** la caméra émet des images.
- **Réception :** le NVR les reçoit et les enregistre. Production sans réception pointe le chemin
  caméra → NVR.
- **Consultation :** l'agent voit une image récente. Réception sans consultation pointe le chemin
  PC-SEC → NVR, ou le service de lecture.

Chaque image porte l'identifiant de la caméra, un numéro de séquence et un horodatage. Les hôtes de
l'émulateur partagent l'horloge de la machine, donc l'âge d'une image se calcule directement.

| Étape | Qui déclenche | Par où | Résultat attendu | Où vérifier | Aujourd'hui |
|---|---|---|---|---|---|
| Production | chaque caméra, en continu | caméra → port d'accès de SW-SEC | flux au débit prévu (T-08), numéros de séquence sans trou | caméra : images émises et octets ; SW-SEC : compteur reçu du port d'accès | ◐ un hôte peut émettre un flux synthétique ; pas de format d'image horodaté |
| Réception | le flux arrive au NVR | SW-SEC → DSW-1 → SW-SRV → NVR, VLAN 80 [D] | pour chaque caméra, dernière image reçue de moins de N s (O-02), perte sous un seuil | NVR : journal par caméra (dernière séquence, âge, trous), enregistrement qui grandit ; compteurs des uplinks SW-SEC–DSW-1 et DSW-1–SW-SRV | ◐ goodput et perte côté récepteur (`flow_window`) ; pas de journal par caméra |
| Consultation | l'agent ; script sur PC-SEC qui demande la dernière image d'une caméra | PC-SEC → SW-SEC → DSW-1 (routage 81 → 80) → SW-SRV → NVR, et retour [D] | image de la bonne caméra, âgée de moins de N s | PC-SEC : identifiant de la caméra et âge de l'image ; NVR : journal de la requête | ❌ pas de routage ni de service de lecture |

Les trois caméras passent par le même switch et les mêmes uplinks. Seule la vérification par caméra
distingue « une caméra muette » de « toute la vidéo coupée ».

**Premier essai :** CAM-ENTREE a été réalisée dans la VM sur les deux chemins principaux, avec une courte
série d'images de test et un seuil de fraîcheur de 5 s choisi pour l'essai. Les deux essais ont réussi :
images enregistrées sans trou ni altération, dernière image consultée depuis PC-SEC, identique, âgée de
1,1 s ; enregistrement commuté et consultation routée par DSW-1 observés. Voir
[`HEALTHY_OPERATION_TRIAL_CAM_ENTREE.md`](HEALTHY_OPERATION_TRIAL_CAM_ENTREE.md).

## 3. Barrière : badge local et commande distante

**Équipements :**
- IOT-GW est sur SW-IOT, en VLAN 70. C'est le seul élément raccordé du parking.
- Le lecteur de badge (BADGE-PARKING), la barrière (DOOR-PARKING) et son capteur de position
  (CAPTEUR-PARKING) sont **locaux à IOT-GW**, hors réseau [HC-12].
- PC-SEC est le poste de commande [HC-12].

**Deux preuves pour la commande distante :**
- la **réception de la commande**, prouvée par l'acquittement de IOT-GW ;
- la **confirmation d'ouverture**, prouvée par le capteur.

Un acquittement sans changement de position signale un problème local à la barrière, invisible pour
le réseau.

| Étape | Qui déclenche | Par où | Résultat attendu | Où vérifier | Aujourd'hui |
|---|---|---|---|---|---|
| Badge autorisé | le conducteur ; script simulant le lecteur dans IOT-GW | lecteur → IOT-GW → barrière, en local ; aucun paquet sur le réseau [HC-12] | barrière ouverte, puis refermée | journal local de IOT-GW : badge accepté, ordre d'ouverture, capteur à « ouverte » ; réseau : aucun échange | ❌ pas de contrôleur simulé |
| Badge refusé | idem, badge inconnu | idem | barrière fermée [F] CDC F-15 [C] | journal IOT-GW : badge refusé ; capteur toujours à « fermée » | ❌ |
| Réception de la commande | l'agent ; script sur PC-SEC | PC-SEC → SW-SEC → DSW-1 (routage 81 → 70) → SW-IOT → IOT-GW [D] | IOT-GW acquitte avec le numéro de la commande | PC-SEC : acquittement reçu, délai ; IOT-GW : journal de la commande reçue | ❌ pas de routage ni de contrôleur |
| Confirmation d'ouverture | le capteur passe à « ouverte » | capteur → IOT-GW (local), puis IOT-GW → SW-IOT → DSW-1 (routage 70 → 81) → SW-SEC → PC-SEC [D] | PC-SEC reçoit « ouverte » pour ce numéro de commande, sous un délai à fixer (O-03) | PC-SEC : état et délai depuis la commande ; IOT-GW : changement d'état du capteur | ❌ |
| Retour de position périodique | IOT-GW, toutes les N s [HC-12] | même chemin de retour | PC-SEC connaît la position et son âge reste sous N s | PC-SEC : âge du dernier état reçu | ❌ |

**Contrôle croisé :** si le badge ouvre la barrière alors que la commande distante échoue, le
contrôleur et la barrière fonctionnent ; le problème est sur le chemin réseau ou sur PC-SEC.

**Premier essai :** réalisé dans la VM, avec le lecteur, la barrière et le capteur simulés comme objets
locaux du contrôleur IOT-GW. Les deux essais ont réussi : badge autorisé ouvrant la barrière réseau
coupé, PC-SEC ne joignant pas IOT-GW pendant la coupure ; badge refusé sans ouverture ; commande
distante acquittée puis confirmée par le capteur, sous le même numéro et dans cet ordre, routée par
DSW-1 ; retour périodique toutes les 2 s, position connue de 1,4 s avant la commande. Voir
[`HEALTHY_OPERATION_TRIAL_PARKING.md`](HEALTHY_OPERATION_TRIAL_PARKING.md).

## 4. Wi-Fi visiteurs et Wi-Fi personnel

**Représentation :** l'émulateur n'a pas de radio. Les bornes et les clients sont représentés en
filaire [HC-07], et la forme exacte reste ouverte (Q-18). Les clients de test s'appellent comme dans
le catalogue : GUEST-1 et GUEST-2 derrière AP-GUEST-A et AP-GUEST-B (SW-WIFI, VLAN 50), STAFF-1
derrière AP-STAFF (SW-ADM, VLAN 55). Ils restent hors des 77 cibles.

**Adressage et sortie :**
- les baux sont distribués par SRV-INFRA, via le relais DHCP des DSW [D] ;
- les VLAN 50 et 55 sont traduits par le NAT de R-EDGE [F].

| Étape | Qui déclenche | Par où | Résultat attendu | Où vérifier | Aujourd'hui |
|---|---|---|---|---|---|
| Visiteur : obtenir une adresse | GUEST-1 se connecte | GUEST-1 → AP-GUEST-A → SW-WIFI → DSW-1 (relais) → SW-SRV → SRV-INFRA | bail en 10.20.50.0/24, passerelle .1 [D] | GUEST-1 : bail ; SRV-INFRA : journal DHCP avec l'agent relais du VLAN 50 | ❌ pas de DHCP ni de relais |
| Visiteur : naviguer | GUEST-1 et GUEST-2 ; script de requête Web | client → SW-WIFI → DSW-1 → R-EDGE (NAT) → R-ISP → SRV-EXTERNAL (usage Web/DNS) | nom résolu, page de test reçue | client : contenu et délai ; SRV-EXTERNAL : journal Web, source NAT | ❌ |
| Visiteur : rester dehors | GUEST-1 vers SRV-APP | client → DSW-1 | refus : accès externe seulement [F] | client : échec ; SRV-APP : aucune trace | ❌ pas d'ACL |
| Personnel : obtenir une adresse | STAFF-1 se connecte | STAFF-1 → AP-STAFF → SW-ADM → DSW-1 (relais) → SRV-INFRA | bail en 10.20.55.0/27 [D] | STAFF-1 : bail ; SRV-INFRA : journal DHCP, VLAN 55 | ❌ |
| Personnel : intranet et Web | STAFF-1 ; requêtes vers SRV-APP puis vers l'extérieur | STAFF-1 → SW-ADM → DSW-1 → SW-SRV → SRV-APP ; et → R-EDGE (NAT) → SRV-EXTERNAL | page intranet et page externe reçues [F] CDC §6.1 | STAFF-1 : deux réponses ; SRV-APP et SRV-EXTERNAL : journaux | ❌ |

**Séparation des deux réseaux :** le personnel atteint l'intranet, le visiteur non. C'est ce couple
de résultats qui prouve que les deux accès sont bien distincts.

**Premier essai :** réalisé dans la VM avec GUEST-1 et STAFF-1, bornes et clients en filaire. Les deux
essais ont réussi. Les deux clients, démarrés sans adresse, ont reçu par le relais de DSW-1 un bail
SRV-INFRA du bon sous-réseau, avec la passerelle .1 et le DNS prévu. Ils ont résolu leurs noms et reçu
la page externe via le NAT. Pour la même page intranet de SRV-APP, le personnel l'obtient, et le
visiteur est refusé par la règle d'accès de DSW-1 (compteur +1, ICMP « interdit par filtre », aucune
trace chez SRV-APP). Plusieurs choix de configuration restent ouverts, dont l'ajout de SRV-INFRA au NAT
pour ses requêtes DNS externes. Voir
[`HEALTHY_OPERATION_TRIAL_WIFI.md`](HEALTHY_OPERATION_TRIAL_WIFI.md).

## 4 bis. Les quatre usages ensemble

**Premier essai intégré :** les quatre essais ci-dessus ont tourné en même temps dans la VM, sur une seule
instance de la topologie, avec tous les liens opérationnels. Le paiement a eu lieu pendant que la caméra
envoyait ses images, que la barrière s'ouvrait sur commande et que les clients Wi-Fi attendaient leur bail.
Les deux essais ont réussi, usage par usage et pour la simultanéité. Les choix provisoires sont documentés,
dont l'exception NAT de SRV-INFRA, et le périmètre émulé aussi (sans DSW-2, ni HSRP, ni la matrice §7.1 hors
Wi-Fi). Voir [`HEALTHY_OPERATION_TRIAL_INTEGRATED.md`](HEALTHY_OPERATION_TRIAL_INTEGRATED.md).

## 5. Observations que l'émulateur devra rendre possibles

Aucun des usages ci-dessus n'est vérifiable de bout en bout aujourd'hui. Il manque :

| ID | Observation à ajouter | Usages concernés | Lien |
|---|---|---|---|
| OBS-01 | Nœuds routeurs (DSW en L3, R-EDGE, R-ISP) avec passerelle redondante et NAT, et entrée de traduction lisible sur R-EDGE | tous | T-01b, Q-10 |
| OBS-02 | Service de paiement simulé sur SRV-EXTERNAL : réponse à une transaction de test et journal par caisse | caisses | O-01 |
| OBS-03 | DNS, HTTP et DHCP minimaux (SRV-INFRA, SRV-APP, SRV-EXTERNAL), relais DHCP sur les DSW, avec journaux | caisses, Wi-Fi | T-01b |
| OBS-04 | Flux vidéo synthétique horodaté par caméra ; récepteur NVR qui journalise séquence, âge et pertes ; lecture de la dernière image depuis PC-SEC | vidéo | O-02, T-08 |
| OBS-05 | Contrôleur IoT simulé dans IOT-GW : objets locaux (lecteur, barrière, capteur), commande avec acquittement, état de position, journal local | barrière | O-03, HC-12 |
| OBS-06 | Filtrage inter-VLAN de la matrice CDC §7.1, pour les contrôles de cloisonnement | caisses, Wi-Fi | Q-17 |
| OBS-07 | Clients de test filaires GUEST-1, GUEST-2 et STAFF-1, avec leur borne | Wi-Fi | Q-18 |

Les compteurs d'interface et le goodput côté récepteur existent déjà dans le pipeline de LARGE
(`interface_window`, `flow_window`). Ils servent ici de preuve secondaire sur le chemin.

## 6. Décisions ouvertes

| ID | Décision | Pourquoi elle compte |
|---|---|---|
| O-01 | Forme de la transaction de test : protocole (HTTP simple), serveur DNS des caisses (SRV-EXTERNAL ou SRV-INFRA), délai maximal, fréquence | Fixe ce qu'est une caisse « en état de marche » |
| O-02 | Débit par caméra (T-08) et âge maximal d'une image « récente » | Seuils de la réception et de la consultation |
| O-03 | Échanges entre PC-SEC et IOT-GW : format de la commande et de l'acquittement, délai d'ouverture attendu, période du retour de position [HC-12] | Sépare la réception de la commande de la confirmation d'ouverture |
| O-04 | Représentation filaire des bornes et des clients Wi-Fi | Reprend Q-18 ; fixe où vérifier le bail et la navigation |
| O-05 | Les preuves applicatives (réponse de caisse, âge d'image, position) sont-elles seulement des contrôles d'acceptation, ou aussi des observations du dataset ? Dans le second cas, il faut vérifier qu'elles ne révèlent pas la cible | Touche Q-04 (canaux réalistes et non révélateurs) |

Ces décisions sont reportées dans [`RESEARCH_QUESTIONS.md`](RESEARCH_QUESTIONS.md) (Q-22 à Q-25 ; O-04
reprend Q-18).
