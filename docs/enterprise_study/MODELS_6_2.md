# Phase 6.2 — forêt améliorée, causes indiscernables et essai d'un GNN

Point de départ : commit `740941b` (phase 6.1). Données :
[`data/datasets/enterprise_5_2/`](../../data/datasets/enterprise_5_2/) (`b561122`), **partition d'entraînement
seulement**. Les tests A et B restent fermés jusqu'à la 6.3.
Code : [`scripts/train_6_2.py`](../../scripts/train_6_2.py) (forêt) et
[`scripts/gnn_6_2.py`](../../scripts/gnn_6_2.py) (GNN). Résultats :
[`data/results/enterprise_6_2/`](../../data/results/enterprise_6_2/) (`resultats.json` et `predictions.jsonl.gz`
pour la forêt, `gnn.json` et `gnn_predictions.jsonl.gz` pour le GNN).

## 1. Résumé

Validation prioritaire : **CV-C**, où des cibles entières sont réservées pour simuler le test B. Mêmes plis, mêmes
276 fenêtres en panne et mêmes réglages imbriqués que la 6.1 ; le script vérifie que les plis sont identiques.

| CV-C, toutes les cibles (276 fenêtres) | Top-1 exact | Top-3 | Groupe accepté (4.4) | Groupe des indiscernables (§3) |
|---|---:|---:|---:|---:|
| Système à règles | 38,6 % | 58,7 % | 40,1 % | 50,1 % |
| Forêt 6.1 | 29,3 % | 85,9 % | 32,2 % | 65,6 % |
| **Forêt 6.2** | **39,1 %** | **93,1 %** | **42,0 %** | **72,8 %** |
| GNN (mêmes entrées, mêmes plis) | 22,5 % | 77,2 % | 25,4 % | 58,7 % |

- **Forêt améliorée.** Sur des cibles jamais vues en panne, la forêt gagne 10 points de Top-1 et 7 points de
  Top-3. Elle passe devant les règles au Top-1 et les dépasse de 34 points au Top-3. Sur les cibles déjà vues
  (CV-E), elle reste au niveau de la 6.1 : Top-1 76,1 % contre 76,8 %, Top-3 98,9 % contre 99,3 %.
- **Causes indiscernables.** Plus de la moitié des erreurs Top-1 restantes en CV-C (93 sur 168) opposent deux
  causes que **les mesures de cette campagne ne peuvent pas séparer** (§3). Aucun modèle ne peut les départager
  sans nouvelle mesure. Le score « groupe des indiscernables » accepte l'une pour l'autre.
- **GNN.** Le petit GNN, testé avec les mêmes entrées et les mêmes plis, fait moins bien que la forêt. Sa version
  sans échange entre voisins fait au moins aussi bien que lui : la propagation n'apporte rien ici (§6).
- **Modèle à figer pour la 6.3.** Détection par la régression logistique de la 6.1, localisation par la forêt
  6.2 (§7).
- **Durée réelle.** 54 min 38 s de calcul pour les essais de modèles, détaillés au §8.

## 2. Ce qui a changé par rapport à la 6.1

La détection n'est pas réentraînée. Les chiffres de la 6.1 restent valables :

| | Rappel | Fausses alertes |
|---|---|---|
| CV-E | 276/276 | 1/677 |
| CV-C | 272/276 | 2/677 |
| Règles (les deux validations) | 274/276 | 0 |

La forêt garde les entrées de la 6.1. Elle en reçoit 29 nouvelles par couple (fenêtre, cause candidate), toutes
calculées à partir de la topologie et des mesures propres à la cible, jamais à partir de son nom :

| Groupe d'entrées | Ce qu'il mesure | Confusion visée |
|---|---|---|
| Vivacité | Paquets vus sur les interfaces qu'une cause met hors service : un lien coupé, un équipement ou un hôte éteint, une SVI arrêtée. Un seul paquet, dans un sens ou dans l'autre, contredit la cause. | Uplink coupé ou trou noir ; SVI ou VLAN ; hôte éteint ou VLAN |
| Équipement entier | Pour une cause qui touche tout un équipement (extinction, trou noir) : paquets reçus et émis, part de ses liens qui portent du trafic. | Trou noir ou coupure |
| SVI du VLAN | Paquets de l'interface passerelle du VLAN, pour une cause VLAN ou SVI. | VLAN ou SVI |
| Service | Compteur d'activité du service visé (ou des services d'un hôte éteint ou isolé), rapporté à la médiane saine. On garde le plus bas et le plus haut : un seul compteur vivant suffit à contredire un service arrêté. | Relais ou serveur DHCP ; DNS ou NAT ; ACL ou service de destination |
| Accords | Relais et serveur DHCP prédits muets, comparés à ce qui est observé. | Relais ou serveur DHCP |
| Mécanisme | Quatre grands types communs à plusieurs familles : arrêt, filtrage, service, dégradation. Une famille jamais vue n'est ainsi pas un vide. | Familles absentes de l'entraînement |

Les indicateurs de famille et de rôle de la 6.1 peuvent être retirés ; le choix est fait dans les plis internes.
En CV-C, 4 plis sur 5 les retirent. Le choix de la profondeur et de la taille minimale des feuilles reste celui de
la 6.1. Chaque pli est noté dans `resultats.json`.

**Deux essais d'entrées, à dire franchement.** Le premier jeu d'entrées donnait 35,1 % de Top-1 et 83,3 % de
Top-3 en CV-C. Il avait deux défauts, repérés en lisant ses erreurs en CV-C :

- le bloc « équipement » s'appliquait aussi aux causes qui ne touchent qu'une partie d'un équipement (une SVI, une
  ACL, une route, le relais, une règle NAT) ;
- l'activité d'un service ne retenait que le compteur le plus bas.

Après correction, on obtient les 39,1 % et 93,1 % du tableau. Les entrées ont donc été réglées deux fois sur la
CV-C, ce qui rend ces chiffres légèrement optimistes. Les tests A et B de la 6.3 donneront la mesure sans biais.
Le premier essai est conservé dans `resultats.json` (`premier_essai_des_entrees`).

## 3. Ce que les mesures collectées permettent, ou non, de distinguer

Chaque paire confondue en 6.1 a été examinée fenêtre par fenêtre dans les fenêtres en panne de l'entraînement.
On compare les compteurs d'interfaces, ceux des services et les usages.

### Coupure d'accès ou équipement arrêté

| Cible | Verdict | Raison |
|---|---|---|
| Hôtes : POS-A, PC-SEC, CAM-ENTREE, NVR, SRV-INFRA, SRV-APP, IOT-GW | **Indiscernables** | L'hôte n'a qu'une interface, et les deux pannes la coupent : la coupure met cette interface down, l'extinction met down toutes les interfaces de son espace. Le port du switch voit 0 paquet dans les deux cas. L'hôte n'a pas d'agent, et ses compteurs de service s'arrêtent dans les deux cas. Les seules différences trouvées portent sur des octets d'interfaces sans rapport ; elles ne tiennent pas d'une cible à l'autre. |
| Points d'accès : AP-GUEST-A, AP-STAFF | **Distinguables**, déjà justes en 6.1 | Un point d'accès éteint n'envoie plus rien sur le réseau de gestion hors bande : ses compteurs manquent. Si seul son lien est coupé, il continue à les envoyer. |

### Switch qui cesse de transmettre ou uplink coupé

| Switch | Verdict | Signal |
|---|---|---|
| SW-SEC, SW-IOT | **Distinguables** | Sous un trou noir, l'uplink reste vivant : DSW-1 y envoie 7 ou 8 paquets vers SW-SEC, 3 vers SW-IOT. Coupé, il est à 0/0. |
| SW-SRV | **Distinguable** | La commutation locale continue quand l'uplink est coupé : les ports p1 et p2 émettent 42 à 45 paquets entre serveurs. Un trou noir n'émet rien. |
| SW-COM-N, SW-WIFI | **Indiscernables** dans cette campagne | Un seul port d'accès, et aucun trafic du cœur vers le switch pendant la fenêtre : l'uplink est à 0/0 dans les deux cas, et les compteurs sont identiques. |
| SW-ADM | **Indiscernables** (même raisonnement) | Même situation, établie par le mécanisme : la coupure de son uplink n'a pas d'essai en entraînement. |

### Panne VLAN ou panne SVI

| VLAN | Verdict | Signal |
|---|---|---|
| 60, 70, 80, 81 | **Distinguables** | Une SVI arrêtée est exactement à 0/0. Un VLAN retiré du trunk laisse la SVI émettre de 3 à 133 paquets, car du trafic routé vers ce VLAN arrive par ailleurs. |
| 31, 50 | **Indiscernables** dans cette campagne | Un seul switch porte chacun de ces VLAN, et rien ne leur est routé pendant la fenêtre. La SVI reste muette dans les deux cas, et le trunk reçoit les mêmes trames étiquetées (27 ou 28 pour le 31, 4 ou 5 pour le 50). |
| 55 | **Indiscernables** (même raisonnement) | Établi par analogie : la panne VLAN 55 n'a pas d'essai en entraînement. |

### Autres paires examinées

| Paire | Verdict | Signal |
|---|---|---|
| Route par défaut de DSW-1 ou coupure de EDGE-1 | **Indiscernables** | Le lien de bordure est à 0/0 dans les deux cas, et les compteurs NAT aussi. |
| Coupure WAN ou route de DSW-1 | Distinguables | Le lien de bordure porte 5 à 12 paquets dans chaque sens. |
| Route de retour de R-EDGE ou route de DSW-1 | Distinguables | Le lien de bordure n'est actif que dans un sens : 0 reçu, 14 émis côté DSW-1. |
| Relais DHCP ou serveur DHCP | Distinguables | Le relais transmet 0 demande quand il est en panne, 4 et 3 quand c'est le serveur. |
| DNS de SRV-INFRA ou NAT de SRV-INFRA | Distinguables | Le DNS en panne ne voit aucune requête ; avec le NAT en panne, il en voit 2 à 6 et le DNS interne répond. |
| ACL 81 vers 70 ou application IoT | Distinguables | Le contrôle local du badge reste accepté sous l'ACL ; il échoue quand l'application est arrêtée. |

Les 14 paires indiscernables sont listées dans `INDISTINGUISHABLE` (`scripts/train_6_2.py`) et dans
`resultats.json`. Le score « groupe des indiscernables » accepte l'une pour l'autre ; c'est le plafond honnête de
la localisation avec ces mesures.

## 4. Résultats

### CV-C (cibles réservées, simulation du test B)

| Sous-ensemble | n | Modèle | Top-1 exact | Top-3 | Groupe accepté | Groupe des indiscernables | Paires de la 6.1 |
|---|---:|---|---:|---:|---:|---:|---:|
| Toutes les cibles | 276 | Règles | 38,6 % | 58,7 % | 40,1 % | 50,1 % | 46,5 % |
| | | Forêt 6.1 | 29,3 % | 85,9 % | 32,2 % | 65,6 % | 55,4 % |
| | | **Forêt 6.2** | **39,1 %** | **93,1 %** | **42,0 %** | **72,8 %** | **62,7 %** |
| DSW-1 et R-EDGE | 84 | Règles | **36,9 %** | 50,0 % | **36,9 %** | 44,0 % | **36,9 %** |
| | | Forêt 6.1 | 23,8 % | 70,2 % | 23,8 % | 42,9 % | 23,8 % |
| | | **Forêt 6.2** | 34,5 % | **89,3 %** | 34,5 % | **53,6 %** | 34,5 % |
| Autres cibles | 192 | Règles | 39,4 % | 62,5 % | 41,5 % | 52,8 % | 50,7 % |
| | | Forêt 6.1 | 31,8 % | 92,7 % | 35,9 % | 75,5 % | 69,3 % |
| | | **Forêt 6.2** | **41,1 %** | **94,8 %** | **45,3 %** | **81,2 %** | **75,0 %** |

### CV-E (essais groupés, cibles déjà vues)

| Sous-ensemble | n | Règles (Top-1 / Top-3) | Forêt 6.1 | Forêt 6.2 |
|---|---:|---|---|---|
| Toutes les cibles | 276 | 38,6 / 58,7 % | 76,8 / 99,3 % | 76,1 / 98,9 % |
| DSW-1 et R-EDGE | 84 | 36,9 / 50,0 % | 91,7 / 100 % | 91,7 / 98,8 % |
| Autres cibles | 192 | 39,4 / 62,5 % | 70,3 / 99,0 % | 69,3 / 99,0 % |

En CV-E, le groupe des indiscernables donne 95,7 % pour la forêt 6.2 et 96,0 % pour la 6.1 : sur les cibles déjà
vues, presque toutes les erreurs restantes (54 sur 66) sont dans ces paires.

### Les paires confondues en 6.1, avant et après (CV-C, erreurs Top-1)

| Confusion de la 6.1 | 6.1 | 6.2 | Mesure disponible ? |
|---|---:|---:|---|
| Uplink coupé SW-COM-N → trou noir SW-COM-N | 4 | 0 | non (le sens inverse reste à 4) |
| Uplink coupé SW-WIFI → trou noir SW-WIFI | 4 | 3 | non |
| VLAN 80 de SW-SRV → NVR éteint | 4 | **0** | oui |
| Service NVR → flux vidéo de la caméra | 4 | **0** | oui |
| Serveur DHCP → relais DHCP | 4 | **0** | oui |
| ACL 81 vers 70 → application IoT | 4 | **0** | oui |
| ACL 81 vers 80 → service NVR | 4 | **0** | oui |
| DNS de SRV-INFRA → NAT de SRV-INFRA | 4 | 2 | oui |
| NAT de SRV-INFRA → DNS de SRV-INFRA | 4 | 3 | oui |
| Coupure ou extinction des hôtes (13 sens ; l'extinction de SRV-APP n'a pas d'essai d'entraînement) | 52 | 50 | **non** |
| Trou noir → uplink coupé, SW-ADM, SW-COM-N, SW-WIFI | 12 | 12 | **non** |
| SVI 31, 50, 55 ou VLAN | 12 | 12 | **non** |
| VLAN 31, 50 → SVI | 8 | 8 | **non** |
| Route par défaut de DSW-1 ou coupure de EDGE-1 | 8 | 8 | **non** |
| SVI 60, 70, 80, 81 → VLAN | 16 | 16 | oui, mais famille absente de l'entraînement |
| Relais DHCP → serveur DHCP | 4 | 4 | oui, mais famille absente de l'entraînement |
| ACL personnel intranet → Web, ACL visiteurs DHCP → VLAN 50 | 8 | 8 | en partie ; famille absente de l'entraînement |
| Route de R-EDGE et coupure WAN → route de DSW-1 | 8 | 8 | oui, mais pli sans exemple voisin |
| Trou noir SW-IOT → VLAN 70 | 4 | 4 | oui (sens du trafic sur le trunk), non appris |
| VLAN 60 → trou noir DSW-1 | 4 | 4 | oui, non appris |
| Application IoT → ACL 81 vers 70 | 4 | 4 | oui (contrôle local du badge), non appris |
| NAT du VLAN 55 → NAT ou DNS de SRV-INFRA | 4 | 2 | oui |
| Flux vidéo de la caméra → ACL 81 vers 80 | 2 | 2 | oui, non appris |
| Pertes : accès ou uplink sur le chemin vidéo | 13 | 14 | à peine : seul le flux vidéo porte assez de trafic pour mesurer la perte |

Le détail par paire est dans `resultats.json` (`paires_6_1`), avec les 25 principales confusions de la forêt 6.2
(`confusions_foret_6_2`).

## 5. Erreurs restantes de la forêt 6.2 en CV-C

La forêt 6.2 fait 168 erreurs Top-1 sur 276 fenêtres en panne.

| Origine | Erreurs Top-1 | Peut-on faire mieux ? |
|---|---:|---|
| Paires indiscernables (§3) | 93 | Pas avec ces mesures. Il faut une mesure de plus (§7) ou rendre la paire comme un groupe. |
| Familles présentes **uniquement** sur DSW-1 (SVI 60 à 81 : 16, ACL : 8, relais : 4). Quand DSW-1 est réservé, aucun exemple n'en reste à l'entraînement. | 28 | Un modèle supervisé ne peut pas apprendre une famille qu'il n'a jamais vue. Les mêmes causes sont justes en CV-E. Les règles, qui encodent ce savoir, gardent l'avantage au Top-1 sur DSW-1 et R-EDGE (36,9 % contre 34,5 %). |
| Signal présent mais non appris : coupure WAN, route de retour de R-EDGE, NAT, trou noir SW-IOT, VLAN 60 et 80, application IoT, flux vidéo, DNS | 33 | Oui, par une règle ou une entrée dédiée ; ce sont souvent des cibles seules de leur espèce, réservées sans exemple voisin. |
| Pertes sur le chemin vidéo | 14 | Il faudrait mesurer la perte sur un autre flux qui partage le lien. |

Le Top-3, à 93,1 %, montre que la vraie cause est presque toujours dans le trio proposé. L'erreur résiduelle tient
surtout à l'ordre à l'intérieur d'une paire indiscernable.

## 6. Petit GNN : testé, non retenu

Les erreurs sur les pertes suggéraient qu'une comparaison entre voisins pouvait aider : un lien d'accès dégradé se
distingue de l'uplink de son switch par les autres hôtes du même switch. Un petit GNN a donc été testé.

**Montage**

- **Entrées et plis** : les mêmes entrées par couple que la forêt 6.2, standardisées sur l'entraînement du pli, et
  les mêmes plis.
- **Graphe** : un nœud par cible possible, soit 34 nœuds ; chaque lien est relié aux équipements ou hôtes de ses
  extrémités, soit 33 arêtes.
- **Architecture** : deux couches de passage de messages (moyenne sur les voisins), puis un score par cause qui
  combine les entrées de la cause et l'état de sa cible ; perte d'entropie croisée sur les 77 causes. Il est
  écrit en numpy, avec un gradient vérifié par différences finies.
- **Témoin** : le même modèle sans échange entre voisins.
- **Réglages** : décroissance des poids et indicateurs de famille, choisis dans les plis internes ; trois graines
  moyennées par pli.

| CV-C | Top-1 | Top-3 | Groupe des indiscernables |
|---|---:|---:|---:|
| Forêt 6.2 | **39,1 %** | **93,1 %** | **72,8 %** |
| GNN | 22,5 % | 77,2 % | 58,7 % |
| Même modèle sans propagation | 27,5 % | 79,0 % | 61,6 % |
| *DSW-1 et R-EDGE : forêt / GNN / sans propagation* | *34,5 / 11,9 / 21,4 %* | *89,3 / 56,0 / 64,3 %* | |
| *Autres cibles : forêt / GNN / sans propagation* | *41,1 / 27,1 / 30,2 %* | *94,8 / 86,5 / 85,4 %* | |

En CV-E, les trois modèles sont proches (Top-1 76,1 %, 75,0 % et 75,0 % ; Top-3 98,9 %, 99,3 % et 99,3 %).

Sur les 16 pannes de perte en CV-C, la forêt trouve la cause au Top-1 2 fois et au Top-3 14 fois. Le GNN la
trouve au Top-1 0 fois et au Top-3 4 fois, autant que sans propagation.

Le critère d'arrêt fixé en 6.1 n'est pas atteint : sur les autres cibles, le GNN fait 86,5 % de Top-3 contre
92,7 % demandé, et 64,6 % au groupe de paires contre 69,3 %. La propagation ne fait pas mieux que son absence, et
les deux restent sous la forêt.

Ce résultat s'explique bien :

- les entrées de la forêt contiennent déjà la propagation qui compte : les prédictions de la topologie (flux
  touchés, liens qui doivent être muets) et, désormais, la vivacité des composants ;
- avec 276 fenêtres en panne pour 77 causes, un réseau apprend moins bien qu'une forêt ;
- les erreurs restantes sont soit indiscernables, soit des familles absentes de l'entraînement. Le passage de
  messages ne résout ni l'un ni l'autre.

**Le GNN n'est pas retenu.** Il mériterait d'être repris seulement avec une topologie plus grande ou plus maillée,
où plusieurs chemins rendent la comparaison entre voisins décisive, et avec beaucoup plus d'essais.

## 7. Modèle proposé à figer pour la 6.3

| Étage | Modèle | Réglages |
|---|---|---|
| Détection | Régression logistique de la 6.1 (`scripts/train_6_1.py`) | C et seuil choisis par validation interne sur toute la partition d'entraînement, avec la même règle : au plus 1 % de fausses alertes |
| Localisation | Forêt 6.2 (`scripts/train_6_2.py`), entrées de la 6.1 et du §2, sans indicateurs de famille ni de rôle | 200 arbres, profondeur 12, au moins 3 exemples par feuille : le réglage choisi par 3 plis CV-C sur 5. L'absence d'indicateurs de famille est choisie par 4 plis sur 5. |
| Sortie | Classement des 77 causes, avec la cible associée à chacune | Quand les deux premières causes forment une paire indiscernable (§3), les rendre ensemble, comme un groupe, et non comme une certitude |

Le modèle sera réentraîné une seule fois, sur toute la partition d'entraînement, puis mesuré sur les tests A et B
sans nouveau réglage. Les règles restent la référence de comparaison.

**À trancher avant la 6.3, si l'on veut lever des paires indiscernables.** Il faudrait une collecte nouvelle, donc
une nouvelle version du dataset et non un réglage :

- un battement applicatif ou un agent sur les hôtes, pour séparer coupure et extinction ;
- un sondage périodique depuis DSW-1 vers chaque switch et chaque VLAN, pour séparer trou noir et uplink, ainsi
  que VLAN et SVI, sur les switchs à un seul port ;
- un sondage de bordure, pour séparer la route par défaut de la coupure EDGE-1.

## 8. Durée réelle et reproduction

Calcul sur le même PC qu'en 6.1 (8 cœurs logiques) :

| Étape | Durée |
|---|---:|
| Forêt 6.2, premier essai des entrées (CV-C puis CV-E) | 1 110 s |
| Forêt 6.2, entrées corrigées : CV-C 576 s, CV-E 612 s | 1 188 s |
| GNN et témoin sans propagation : CV-C 473 s, CV-E 507 s | 980 s |
| **Total des essais de modèles** | **3 278 s, soit 54 min 38 s** |

L'examen des paires du §3 a pris quelques minutes de lecture de données, non comptées.

```powershell
python scripts/train_6_2.py
```

```powershell
python scripts/gnn_6_2.py
```

```powershell
python -m unittest tests.test_models_6_2
```

`python scripts/train_6_2.py analyse` recalcule la synthèse à partir des prédictions enregistrées. Les deux
scripts lisent les prédictions de la 6.1 (`data/results/enterprise_6_1/`) pour les règles et la forêt 6.1, et
vérifient que les plis sont identiques.
