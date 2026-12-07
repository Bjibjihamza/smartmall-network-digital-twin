# Phase 6.1 — premiers modèles appris sur le dataset Enterprise

Données : [`data/datasets/enterprise_5_2/`](../../data/datasets/enterprise_5_2/) (commit `b561122`), **partition
d'entraînement seulement**. Les tests A et B ne sont pas lus : ils restent réservés à la 6.3.
Code : [`scripts/train_6_1.py`](../../scripts/train_6_1.py). Résultats :
[`data/results/enterprise_6_1/`](../../data/results/enterprise_6_1/) (`resultats.json`, prédictions hors pli dans
`predictions.jsonl.gz`).

## 1. Résumé

| Validation interne (entraînement seulement) | Détection : rappel / fausses alertes | Localisation Top-1 | Top-3 | Groupe accepté (4.4) |
|---|---|---:|---:|---:|
| **CV-E** (par essai), régression logistique + forêt | 276/276 (100 %) / 1 sur 677 (0,15 %) | **76,8 %** | **99,3 %** | 78,6 % |
| **CV-E**, système à règles | 274/276 (99,3 %) / 0 sur 677 | 38,7 % | 58,7 % | 40,1 % |
| **CV-C** (cibles réservées), régression logistique + forêt | 272/276 (98,6 %) / 2 sur 677 (0,30 %) | 29,3 % | **85,9 %** | 32,3 % |
| **CV-C**, système à règles | 274/276 (99,3 %) / 0 sur 677 | **38,7 %** | 58,7 % | **40,1 %** |

- **Détection** : la régression logistique égale les règles. Elle détecte toutes les pannes en CV-E au prix d'une
  fausse alerte, et en manque 4 sur des cibles inconnues (CV-C).
- **Localisation de cibles déjà vues** : la forêt double le Top-1 des règles (76,8 % contre 38,7 %) et place la
  vraie cause dans ses trois premières dans 99 % des cas.
- **Cibles jamais vues en panne** : la forêt garde un bon Top-3 (85,9 %), mais son Top-1 tombe à 29,3 %, sous
  les règles. Deux causes expliquent presque tout l'écart (§5) : des familles entières n'existent que sur DSW-1 ou
  R-EDGE, et des paires de causes sont presque indiscernables avec les mesures actuelles.
- **Durée réelle** : 18 min 25 s (1 105 s) pour les deux validations imbriquées, sur un PC de 8 cœurs logiques
  (§7).

## 2. Données et précautions

| | Nombre |
|---|---:|
| Essais d'entraînement | 319 (276 en panne, 43 sains) |
| Fenêtres | 957 : 276 en panne, 677 saines ou rétablies, 4 exclues |
| Fenêtres exclues | les 4 fenêtres rétablies de F-NAT-R-EDGE-NAT_SRV-INFRA en entraînement où la panne persiste (`retablissement_effectif: false`) : jamais exemples sains, jamais comptées comme fausses alertes ; les 2 autres sont en test A, non lu |
| Causes candidates | les 77 scénarios de la campagne, sur 34 cibles et 10 familles |
| Niveaux d'activité | T1 et T2 mêlés, résultats aussi donnés par niveau |

Deux validations, toutes deux **imbriquées**. Le seuil de détection, la régularisation C et les réglages de la
forêt sont choisis dans des plis internes (3 plis) pris dans l'entraînement du pli externe, puis le modèle est
réentraîné et mesuré sur le pli externe (5 plis). Les chiffres sont donc hors échantillon, au sein de la
partition d'entraînement.

- **CV-E** : les 319 essais sont répartis en 5 plis, les répétitions de chaque scénario sur des plis différents.
  Les trois fenêtres d'un essai sont toujours dans le même pli.
- **CV-C** : les 29 cibles d'entraînement sont réparties en 5 plis de cibles. Aucun essai d'une cible de
  validation n'est appris. Les essais sains sont répartis entre les plis. Cela simule le test B, dont les cinq
  cibles réservées ne sont pas dans l'entraînement.

| Pli CV-C | Cibles réservées |
|---|---|
| 0 | ACC-AP-STAFF, ACC-IOT-GW, AP-STAFF, **DSW-1**, SW-COM-N, UP1-SW-SEC |
| 1 | CAM-ENTREE, **R-EDGE**, SW-IOT, SW-SEC, UP1-SW-WIFI, WAN |
| 2 | ACC-SRV-APP, ACC-SRV-INFRA, POS-A, SW-WIFI, UP1-SW-COM-N, UP1-SW-SRV |
| 3 | ACC-PC-SEC, ACC-POS-A, IOT-GW, NVR, SRV-INFRA, UP1-SW-IOT |
| 4 | ACC-CAM-ENTREE, ACC-NVR, EDGE-1, PC-SEC, SW-ADM |

Dans chaque pli, la référence saine (liens actifs, médiane vidéo, médianes des interfaces) vient des fenêtres
saines de l'entraînement du pli seulement. Elle sert aux modèles comme aux règles.

## 3. Modèles

- **Référence à règles** : `detect()` et `localize()` de 4.4 (avec les corrections de 5.1), sur les mêmes
  fenêtres et la même référence saine, restreintes aux 77 causes candidates. `localize()` rend un ensemble non
  ordonné. Son Top-k est donc l'espérance d'un tirage au hasard dans cet ensemble (1/|C| si la vraie cause en
  fait partie). Les règles ne proposent aucune cause dans 103 fenêtres en panne sur 276.
- **Détection** : régression logistique, entrées standardisées, classes équilibrées. Ses 295 entrées par fenêtre
  sont les disponibilités, l'état de chaque flux, les mesures des usages, les compteurs des 42 interfaces (rapport
  à la médiane saine, à l'activité de la fenêtre près), NAT, règles d'accès et les motifs dérivés (équipements
  muets, liens muets, entrées sans sortie). Seuil : le plus grand rappel avec au plus 1 % de fausses alertes dans
  les plis internes. C retenu : 0,01 dans tous les plis CV-E, 0,1 à 10 en CV-C, où le seuil est bien plus bas
  (0,002 à 0,06). Le modèle est donc moins sûr de lui sur des cibles inconnues.
- **Localisation** : une forêt aléatoire de 200 arbres (71 entrées par couple), entraînée sur les couples (fenêtre en panne, cause
  candidate), soit 77 couples par fenêtre. Les entrées d'un couple ne contiennent jamais le nom de la cible :
  - ce que la topologie prédit pour cette cause (`predict()`), comparé à l'observation : flux touchés et coupés,
    flux touchés mais intacts, flux coupés mais non expliqués, disponibilité, équipements et liens muets, entrées
    sans sortie, chacune des 13 contradictions de `consistent()` ;
  - les compteurs des interfaces propres à la cible (lien, équipement, lien d'accès d'un hôte, SVI) rapportés à
    la référence saine ;
  - la famille et le rôle de la cible.

  Le score d'un équipement ou d'un lien est le meilleur score de ses causes. Une cible jamais vue en panne reçoit
  donc un score à partir de sa place dans la topologie et de ses mesures. C'est ce que mesure la CV-C.

## 4. Résultats détaillés

### Détection

| | CV-E RL | CV-E règles | CV-C RL | CV-C règles |
|---|---|---|---|---|
| T1 (bas) : rappel, fausses alertes | 138/138, 1/340 | 136/138, 0/340 | 136/138, 2/340 | 136/138, 0/340 |
| T2 (haut) : rappel, fausses alertes | 138/138, 0/337 | 138/138, 0/337 | 136/138, 0/337 | 138/138, 0/337 |

- Règles : les deux pannes manquées sont le flux vidéo arrêté au niveau bas (une seule consultation, encore
  fraîche).
- RL en CV-C : elle manque 3 fenêtres de F-ACL-DSW-1-ACL_personnel_intranet (règle d'accès jamais vue quand
  DSW-1 est réservée) et 1 de F-NAT-R-EDGE-NAT_VLAN_55.
- Fausses alertes de la RL : F-LOSS-UP1-SW-SEC#1 w01 (saine) dans les deux validations, et
  F-CUT-ACC-SRV-INFRA#6 w03 (rétablie) en CV-C.

### Localisation

| | CV-E forêt | CV-E règles | CV-C forêt | CV-C règles |
|---|---:|---:|---:|---:|
| Top-1 (cause) | 76,8 % | 38,7 % | 29,3 % | 38,7 % |
| Top-3 (cause) | 99,3 % | 58,7 % | 85,9 % | 58,7 % |
| Groupe accepté de 4.4 (segment de POS-A) | 78,6 % | 40,1 % | 32,3 % | 40,1 % |
| Groupe ambigu attendu du plan | 89,5 % | 57,7 % | 68,1 % | 57,7 % |
| Cible Top-1 (équipement ou lien) | 76,8 % | 40,9 % | 30,1 % | 40,9 % |
| Cible Top-3 | 99,3 % | 58,7 % | 87,3 % | 58,7 % |

Les règles n'apprennent rien. Leurs chiffres ne dépendent que de la référence saine, et sont les mêmes dans les
deux validations.

| Famille (n) | Top-1 forêt CV-E | Top-1 forêt CV-C | Top-3 forêt CV-C | Top-1 règles |
|---|---:|---:|---:|---:|
| ACL (16) | 100 % | 0 % | 31 % | 62,5 % |
| COUPURE (60) | 70 % | 27 % | 100 % | 34 % |
| EXTINCTION (56) | 75 % | 57 % | 100 % | 41 % |
| NAT (16) | 87,5 % | 50 % | 69 % | 56 % |
| PERTE (16) | 56 % | 19 % | 69 % | 25 % |
| ROUTE (8) | 50 % | 0 % | 50 % | 0 % |
| SERVICE (24) | 92 % | 8 % | 62,5 % | 17 % |
| SVI (28) | 96 % | 0 % | 96 % | 29 % |
| TROU_NOIR (24) | 67 % | 33 % | 100 % | 58 % |
| VLAN_TRUNK (28) | 71 % | 43 % | 86 % | 50 % |

### Principales confusions de la forêt (Top-1 faux)

| CV-E (cibles vues) | n | CV-C (cibles réservées) | n |
|---|---:|---|---:|
| F-VLAN-UP1-SW-COM-N-VLAN_31 → F-SVI-DSW-1-SVI_31 | 4 | F-SVI-DSW-1-SVI_xx → F-VLAN-UP1-…-VLAN_xx (les 7 SVI) | 28 |
| F-VLAN-UP1-SW-WIFI-VLAN_50 → F-SVI-DSW-1-SVI_50 | 4 | F-CUT-ACC-IOT-GW → F-OFF-IOT-GW | 4 |
| F-CUT-ACC-POS-A → F-OFF-POS-A (P2) | 4 | F-RTE-DSW-1-route_par_défaut → F-CUT-EDGE-1 | 4 |
| F-RTE-DSW-1-route_par_défaut → F-CUT-EDGE-1 | 4 | F-SVC-DSW-1-relais_DHCP → F-SVC-SRV-INFRA-DHCP | 4 |
| F-BH-SW-COM-N → F-CUT-UP1-SW-COM-N | 4 | | |
| F-BH-SW-WIFI → F-CUT-UP1-SW-WIFI | 4 | | |
| F-OFF-CAM-ENTREE → F-CUT-ACC-CAM-ENTREE | 4 | | |
| F-CUT-ACC-NVR → F-OFF-NVR, F-CUT-ACC-CAM-ENTREE → F-OFF-CAM-ENTREE, F-CUT-ACC-SRV-INFRA → F-OFF-SRV-INFRA | 3 chacune | | |

Entre familles, les erreurs se concentrent sur quelques paires :

- **CV-E** : coupure ↔ extinction (18 et 14), VLAN ↔ SVI (8), trou noir → coupure (8), et la perte confondue
  avec une autre perte (7).
- **CV-C** : coupure ↔ extinction (28 et 24), SVI → VLAN (28).

## 5. Lecture des erreurs

1. **Des familles entières n'existent que sur une cible.** DSW-1 porte toutes les SVI (7 scénarios), toutes les
   règles d'accès (4), la route par défaut, le relais DHCP, son extinction et son trou noir. R-EDGE porte toutes
   les NAT (4), la route de retour et son extinction. Quand le pli CV-C réserve DSW-1, la forêt n'a jamais vu
   une seule SVI ni une seule règle d'accès en panne, d'où 0 % de Top-1 sur ces familles. Aucun modèle ne peut
   apprendre une famille sans exemple. Les 84 fenêtres en panne de DSW-1 et R-EDGE comptent pour un tiers de la
   CV-C. Sans elles, la forêt atteint 31,8 % de Top-1 et **92,7 % de Top-3**, contre 39,4 % et 62,5 % pour les
   règles. Le test B réserve ACC-AP-GUEST-A, AP-GUEST-A, SRV-APP, SW-SRV et UP1-SW-ADM : aucune ne porte seule
   une famille. C'est donc ce sous-ensemble qui ressemble le plus au test B.
2. **Des paires de causes ont presque la même signature.** Un lien d'accès coupé et son hôte éteint rendent tous
   deux le port muet. Le trou noir d'un commutateur et la coupure de son lien montant laissent tous deux des
   entrées sans sortie. Une SVI arrêtée et le VLAN retiré du seul lien montant qui le porte coupent le même
   trafic. Les mesures actuelles (compteurs d'interfaces) ne voient pas l'état physique du lien. Si l'on accepte
   les 15 paires « lien d'accès / hôte » et « trou noir / lien montant » comme groupes :

   | | Forêt CV-E | Règles | Forêt CV-C hors DSW-1 et R-EDGE | Règles, même sous-ensemble |
   |---|---:|---:|---:|---:|
   | Top-1 strict | 76,8 % | 38,7 % | 31,8 % | 39,4 % |
   | Groupe par paires | **91,3 %** | 46,5 % | **69,3 %** | 50,7 % |

   Le protocole de 4.4 n'accepte que la paire de POS-A (P2). Étendre ces groupes est une décision de protocole,
   à fixer avant d'ouvrir les tests en 6.3. Les deux chiffres sont donnés ici.
3. **Peu d'exemples par cause rare** : la route par défaut (4 essais d'entraînement), confondue avec la coupure
   d'EDGE-1, ne se distingue que par la forme de l'échec (refus immédiat contre délai). Les pertes (16
   fenêtres) restent confondues entre elles : ce qui les distingue est un faible écart de compteurs sur un chemin
   partagé.
4. **Détection** : la régression logistique est déjà au niveau des règles. Son seuil, très bas en CV-C, montre
   qu'elle se calibre mal sur des cibles inconnues.

## 6. Suite proposée pour la 6.2

1. **Fixer le protocole avant la 6.3** :
   - décider des groupes acceptés (paires lien d'accès / hôte, trou noir / lien montant, et peut-être SVI / VLAN
     du lien montant) ;
   - présenter la CV-C en deux parts : DSW-1 et R-EDGE, qui portent seuls des familles, et le reste, qui
     ressemble au test B.
2. **Entrées de la forêt** : ajouter des signaux propres à l'objet de la cause, sans nom de cible.
   - VLAN de la cause : la SVI de ce VLAN reçoit-elle encore, et le lien montant porte-t-il d'autres VLAN ? Cela
     sépare SVI et VLAN.
   - Asymétrie émission / réception sur le lien montant : elle sépare le trou noir de la coupure.
   - Forme de l'échec par flux : elle sépare route et coupure.
   - Écart par lien pour les pertes.
3. **Modèle de classement** : remplacer la classification binaire par couple par un modèle qui classe les causes
   d'une même fenêtre (gradient boosting avec objectif de classement, ou softmax par fenêtre), et le comparer à la
   forêt sur les mêmes plis.
4. **Détection** : combiner la régression logistique et les règles (alerte si l'une ou l'autre), et calibrer les
   probabilités. Les deux pannes manquées par les règles sont prises par la RL, et inversement.
5. **Données** : les paires indiscernables ne se sépareront pas sans une mesure de plus, comme l'état physique
   d'un port ou un voisinage LLDP/CDP. C'est une extension du catalogue à chiffrer, pas un réglage de modèle. Les
   familles qui n'existent que sur DSW-1 ou R-EDGE demanderaient une seconde distribution ou un second routeur
   pour pouvoir être évaluées sur des cibles inconnues.

### Un GNN mérite-t-il d'être testé ?

**Oui, mais une seule fois, petit, et avec un critère d'arrêt fixé d'avance.**

- **Pour** : les erreurs restantes sont structurelles. Il s'agit de deux éléments voisins sur un même chemin
  (lien d'accès et hôte, commutateur et son lien montant, SVI et VLAN), et de la généralisation à des cibles
  inconnues. Un GNN sur le graphe des 34 cibles, avec par nœud ses compteurs et l'état des flux qui le
  traversent, peut apprendre de façon générique des motifs comme « tout est muet en aval, actif en amont ».
  C'est ce que la forêt approche avec des entrées construites à la main.
- **Contre** : il n'y a qu'une topologie, donc aucun transfert entre topologies, qui est l'atout principal d'un
  GNN. Il n'y a que 276 fenêtres en panne. Les familles qui n'existent que sur DSW-1 ou R-EDGE restent sans
  exemple. Les paires indiscernables le restent, faute de mesure.
- **Critère proposé** : mêmes entrées, mêmes plis. On garde le GNN seulement s'il dépasse la forêt améliorée
  (point 2) sur la CV-C hors DSW-1 et R-EDGE : Top-3 au-delà de 92,7 % et groupe par paires au-delà de 69,3 %.
  Sinon, on arrête la piste GNN pour cette topologie.

## 7. Durée réelle et reproduction

| Étape | Durée |
|---|---:|
| CV-E (5 plis externes × 3 plis internes, 4 valeurs de C, 4 réglages de forêt) | 634 s |
| CV-C (même schéma) | 470 s |
| **Total** | **1 105 s (18 min 25 s)** |
| Par pli externe | 69 à 182 s |

Machine : PC Windows, processeur Intel 8 cœurs logiques, scikit-learn 1.9.0, numpy 2.2.3, graine 0.

```
python scripts/train_6_1.py            # entraîne, valide et écrit data/results/enterprise_6_1/
python scripts/train_6_1.py analyse    # relit les prédictions hors pli et recalcule l'analyse du §5
python -m unittest tests.test_models_6_1
```
