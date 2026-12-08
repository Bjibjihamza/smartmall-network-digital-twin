# Phase 6.3 — modèle figé mesuré sur les tests A et B

Point de départ : commit `cb2bd08` (phase 6.2). Données :
[`data/datasets/enterprise_5_2/`](../../data/datasets/enterprise_5_2/) (`b561122`).
Code : [`scripts/model_6_3.py`](../../scripts/model_6_3.py). Modèle figé :
[`data/results/enterprise_6_3/fige/`](../../data/results/enterprise_6_3/fige/). Résultats :
[`data/results/enterprise_6_3/`](../../data/results/enterprise_6_3/) (`resultats.json`, `predictions.jsonl.gz`).

## 1. Résumé

Le pipeline figé (régression logistique → forêt 6.2) a été mesuré une seule fois sur les tests A et B, sans aucun
réglage après lecture. Le système à règles de 4.4 a été mesuré sur les mêmes fenêtres.

| | Test A (essais nouveaux, cibles connues) | Test B (cibles jamais vues) |
|---|---|---|
| Détection, régression logistique | rappel 138/138 ; 3 fausses alertes sur 325 | rappel 48/48 ; 0 sur 96 |
| Détection, règles | rappel 137/138 ; 1 fausse alerte sur 325 | rappel 48/48 ; 0 sur 96 |
| Localisation, pipeline : Top-1 / Top-3 / groupe des indiscernables | **78,3 / 100 / 97,1 %** | **79,2 / 100 / 91,7 %** |
| Localisation, règles : Top-1 / Top-3 / groupe des indiscernables | 38,3 / 57,6 / 49,8 % | 57,3 / 81,3 / 70,8 % |

- **Détection.** La régression logistique ne manque aucune panne sur A ni sur B. Ses 3 fausses alertes sur A
  restent sous la limite de 1 % fixée avant l'ouverture : 0,92 %. Deux d'entre elles ont un score à peine au-dessus
  du seuil, qui est très bas (§5).
- **Localisation.** La vraie cause est toujours dans les trois premières, sur A comme sur B. Sur A, 26 des 30
  erreurs Top-1 tombent dans une paire indiscernable ; la sortie groupée contient alors la vraie cause. Les règles
  restent loin derrière : 38 à 57 % de Top-1.
- **Bout en bout.** Comme la régression logistique détecte toutes les pannes, les scores de bout en bout du pipeline
  sont égaux aux scores sachant la panne. Pour les règles, la seule panne manquée sur A (F-SVC-CAM-ENTREE flux
  vidéo, niveau bas) n'avait de toute façon aucune cause correcte : leurs scores ne changent pas non plus.
- **Test B mieux que prévu par la CV-C.** La CV-C de la 6.2 annonçait 39 % de Top-1 sur des cibles jamais vues ;
  le test B donne 79 %. Ce n'est pas une contradiction. La CV-C réservait aussi DSW-1 et R-EDGE, qui portent seules
  des familles entières. Les cinq cibles de B appartiennent au contraire à des familles bien représentées à
  l'entraînement. B ne compte que 8 scénarios, de 6 fenêtres chacun : son estimation est très incertaine (§4).

## 2. Ce qui a été figé avant d'ouvrir A et B

Le gel est un commit à part, `8fa3958`, poussé avant toute lecture des tests. La commande
`python scripts/model_6_3.py freeze` ne lit que la partition d'entraînement : 319 essais, 957 fenêtres, dont
4 exclues.

| Élément | Valeur figée |
|---|---|
| Entrées de détection | `train_6_1.window_features`, 295 valeurs par fenêtre |
| Entrées de localisation | `train_6_2.Features62`, sans indicateurs de famille ni de rôle : 76 valeurs par paire (fenêtre, cause), 77 causes candidates |
| Référence saine | fenêtres saines de toute la partition d'entraînement, enregistrée comme donnée (`reference_saine.json`) : câbles actifs, médiane vidéo, médianes des interfaces, du total et des compteurs de service |
| Détection | `StandardScaler` puis régression logistique équilibrée, **C = 10**, **seuil 0,001641** |
| Localisation | forêt aléatoire équilibrée, 200 arbres, profondeur 12, au moins 3 exemples par feuille, graine 0, réentraînée une fois sur les 276 fenêtres en panne (21 252 lignes) |
| Sortie | classement des 77 causes ; si les deux premières forment une des **14 paires indiscernables** de la 6.2, elles sont rendues ensemble |
| Contrôle | `manifeste.json` donne le SHA-256 de chaque artefact, du code qui calcule les entrées et des fichiers du dataset ; `evaluate` refuse de tourner si l'un d'eux a changé |

**Règle du seuil.** C et le seuil sont choisis sur les scores hors pli de la partition d'entraînement, avec les deux
découpages de la 6.1 : CV-E (par essai) et CV-C (cibles réservées). Le choix retenu est celui qui donne le plus
grand rappel minimal entre les deux, avec au plus 1 % de fausses alertes dans chacun.

| C | Seuil | Rappel CV-E | Rappel CV-C | Fausses alertes CV-E | Fausses alertes CV-C |
|---:|---:|---:|---:|---:|---:|
| 0,01 | 0,157979 | 100 % | 98,6 % | 0,44 % | 0,44 % |
| 0,1 | 0,055877 | 100 % | 98,6 % | 0,30 % | 0,30 % |
| 1 | 0,014266 | 100 % | 98,6 % | 0,30 % | 0,30 % |
| **10** | **0,001641** | **100 %** | **99,3 %** | **0,74 %** | **0,89 %** |

Les dénominateurs sont 276 fenêtres en panne et 677 fenêtres saines ou rétablies. C = 10 gagne une panne en CV-C
au prix d'un seuil proche de la limite de 1 %. Ce choix découle de la règle annoncée ; il n'a pas été revu après A
et B.

**Exemples sains.** Les fenêtres rétablies où la panne persiste (`retablissement_effectif` faux) sont écartées des
exemples sains, à l'entraînement comme au test. Il y en a 4 à l'entraînement et 2 en test A : les fenêtres w03 de
F-NAT-R-EDGE-NAT_SRV-INFRA #1 et #4. Le test B n'en a aucune.

## 3. Résultats

### 3.1 Détection

Les fausses alertes sont comptées sur les fenêtres saines ou rétablies, sans les fenêtres écartées.

| | Test A | Test B |
|---|---:|---:|
| Fenêtres en panne | 138 | 48 |
| Fenêtres saines ou rétablies | 325, dont 51 des 17 essais sains | 96, toutes avant ou après une panne |
| Régression logistique, rappel | 138/138 = 100 % | 48/48 = 100 % |
| Régression logistique, fausses alertes | 3/325 = 0,92 % ; essais sains 0/51 ; avant ou après une panne 3/274 | 0/96 |
| Règles, rappel | 137/138 = 99,3 % | 48/48 = 100 % |
| Règles, fausses alertes | 1/325 = 0,31 % ; essais sains 0/51 ; avant ou après une panne 1/274 | 0/96 |

Par niveau, sur A, la régression logistique fait 2 fausses alertes sur 164 fenêtres au niveau bas (T1) et 1 sur
161 au niveau haut (T2). Sur B, elle n'en fait aucune, sur 48 fenêtres à chaque niveau.

**Non calculable sur B : le taux de fausses alertes sur des essais sains.** Le plan ne met aucun essai sain en
test B : les essais sains sont tous en entraînement ou en test A. Les 96 fenêtres négatives de B sont les fenêtres
avant (w01) et après (w03) chaque panne.

### 3.2 Localisation, sachant la panne

Le Top-1 exact demande la vraie cause en tête. Le Top-3 demande la vraie cause dans les trois premières. Les scores
de groupe acceptent une cause du même groupe que la vraie :

- **Groupe accepté :** les groupes du protocole 4.4, qui ne contiennent que la paire POS-A.
- **Groupe des indiscernables :** les 14 paires figées.

Pour les règles, qui rendent un ensemble de causes non ordonné, le score est l'espérance d'un tirage au hasard
dans l'ensemble, comme en 6.1 et 6.2.

**Test A**

| Cibles | n | Modèle | Top-1 exact | Top-3 | Groupe accepté | Groupe des indiscernables |
|---|---:|---|---:|---:|---:|---:|
| Toutes | 138 | Pipeline | **78,3 %** | **100 %** | **79,7 %** | **97,1 %** |
| | | Règles | 38,3 % | 57,6 % | 39,7 % | 49,8 % |
| DSW-1 et R-EDGE | 42 | Pipeline | **92,9 %** | **100 %** | **92,9 %** | **97,6 %** |
| | | Règles | 36,9 % | 50,0 % | 36,9 % | 44,0 % |
| Autres cibles | 96 | Pipeline | **71,9 %** | **100 %** | **74,0 %** | **96,9 %** |
| | | Règles | 38,9 % | 60,9 % | 41,0 % | 52,3 % |

**Test B**

| Cibles | n | Modèle | Top-1 exact | Top-3 | Groupe accepté | Groupe des indiscernables |
|---|---:|---|---:|---:|---:|---:|
| Toutes | 48 | Pipeline | **79,2 %** | **100 %** | **79,2 %** | **91,7 %** |
| | | Règles | 57,3 % | 81,3 % | 57,3 % | 70,8 % |
| Autres cibles | 48 | identique à « Toutes » | | | | |

**Non calculable sur B : le sous-ensemble DSW-1 et R-EDGE.** Aucune des cinq cibles réservées (ACC-AP-GUEST-A,
AP-GUEST-A, SRV-APP, SW-SRV, UP1-SW-ADM) n'est sur DSW-1 ou R-EDGE. **Le groupe accepté n'apporte rien sur B** :
la paire POS-A n'y figure pas, donc ce score est égal au Top-1.

La sortie groupée contient la vraie cause dans 97,1 % des fenêtres de A et 91,7 % de B. C'est le score du groupe
des indiscernables, au prix d'une sortie de 1,36 cause en moyenne sur A et 1,38 sur B. La sortie compte deux
causes dans 50 fenêtres de A et 18 de B. Les règles ne donnent **aucune cause** dans 53 fenêtres de A sur 138 et
dans 9 de B sur 48.

### 3.3 Bout en bout

Ici, une panne non détectée compte comme un échec de localisation.

| | Modèle | Top-1 exact | Top-3 | Groupe accepté | Groupe des indiscernables |
|---|---|---:|---:|---:|---:|
| Test A (138) | Pipeline | 78,3 % | 100 % | 79,7 % | 97,1 % |
| | Règles | 38,3 % | 57,6 % | 39,7 % | 49,8 % |
| Test B (48) | Pipeline | 79,2 % | 100 % | 79,2 % | 91,7 % |
| | Règles | 57,3 % | 81,3 % | 57,3 % | 70,8 % |

Les chiffres sont égaux à ceux du §3.2. Le pipeline détecte toutes les pannes. Les règles en manquent une
(F-SVC-CAM-ENTREE-flux vidéo #6, niveau bas, sur A), mais elles n'y proposaient de toute façon pas la vraie cause.

### 3.4 Par cible de B et par famille

| Cible de B | Scénarios | n | Pipeline Top-1 | Pipeline groupe des indiscernables | Règles Top-1 |
|---|---|---:|---:|---:|---:|
| ACC-AP-GUEST-A | coupure | 6 | 100 % | 100 % | 0 % (aucune cause) |
| AP-GUEST-A | extinction | 6 | 100 % | 100 % | 100 % |
| SRV-APP | extinction, service Web arrêté | 12 | 66,7 % | 66,7 % | 37,5 % |
| SW-SRV | extinction, trou noir | 12 | 100 % | 100 % | 100 % |
| UP1-SW-ADM | coupure, VLAN 55 retiré du trunk | 12 | 50,0 % | 100 % | 41,7 % |

Sur A, toutes les familles ont un Top-3 de 100 %. Le Top-1 va de 50 % (ROUTE, 4 fenêtres ; TROU_NOIR, 12) à
100 % (NAT, SERVICE, SVI). Les règles ne dépassent 60 % de Top-1 que pour l'ACL (62,5 %).

## 4. Comparaison avec la validation de la 6.2

| | Top-1 | Top-3 | Groupe des indiscernables |
|---|---:|---:|---:|
| CV-E 6.2, forêt 6.2 (276) | 76,1 % | 98,9 % | — |
| **Test A, pipeline figé (138)** | **78,3 %** | **100 %** | **97,1 %** |
| CV-C 6.2, forêt 6.2 (276) | 39,1 % | 93,1 % | 72,8 % |
| **Test B, pipeline figé (48)** | **79,2 %** | **100 %** | **91,7 %** |

- **Test A.** Il confirme la CV-E. Le léger mieux s'explique par la forêt finale, entraînée sur toute la partition
  au lieu de 4/5.
- **Test B.** Il ne mesure pas la même difficulté que la CV-C :
  - La CV-C réservait des cibles par plis de cinq environ, dont DSW-1 et R-EDGE. Quand DSW-1 est réservée, les
    familles SVI, ACL et relais n'ont aucun exemple d'entraînement.
  - Le test B réserve une cible par rôle. Les familles de ses 8 scénarios (coupure, extinction, trou noir, service,
    VLAN) sont toutes vues à l'entraînement, sur d'autres cibles.
  - B ne contient que 8 scénarios. Les 6 fenêtres d'un scénario se ressemblent : une erreur de scénario coûte
    12,5 points. **La CV-C reste la meilleure estimation pour une famille jamais vue ; B mesure une cible jamais
    vue dans une famille connue.**

## 5. Principales erreurs

**Test A : 30 erreurs Top-1, dont 26 dans une paire indiscernable.**

| Vraie cause | Prédite en tête | n | Lecture |
|---|---|---:|---|
| Coupure d'accès de POS-A, PC-SEC, CAM-ENTREE, NVR, SRV-INFRA, SRV-APP | extinction de l'hôte | 12 | paire indiscernable ; la forêt penche pour l'extinction |
| Extinction d'IOT-GW | coupure de son accès | 2 | paire indiscernable |
| Trou noir de SW-COM-N, SW-WIFI, SW-ADM | coupure de l'uplink | 6 | paire indiscernable |
| VLAN 31 et VLAN 50 retirés du trunk | SVI 31 et SVI 50 arrêtées | 4 | paire indiscernable |
| Route par défaut de DSW-1 | coupure EDGE-1 | 2 | paire indiscernable |
| Perte sur UP1-SW-SRV et UP1-SW-SEC | perte sur un autre lien du chemin vidéo, ou ACL 81 → 80 | 3 | même symptôme (vidéo dégradée) ; vraie cause 2ᵉ ou 3ᵉ |
| ACL intranet du personnel | service Web de SRV-APP arrêté | 1 | séparable : voir B |

**Test B : 10 erreurs Top-1, dont 6 dans une paire indiscernable.**

- **VLAN 55 retiré de UP1-SW-ADM, pris pour la SVI 55 de DSW-1 (6 sur 6).** C'est une paire indiscernable, et ce
  scénario n'existe qu'en test B. La sortie groupée rend les deux causes, avec la vraie en deuxième.
- **Service Web de SRV-APP arrêté, pris pour l'ACL intranet du personnel (4 sur 6).** Cette erreur sort des paires.
  Les deux pannes privent le personnel d'intranet, et le compteur de requêtes du serveur tombe à 0 dans les deux
  cas. **Les mesures séparent pourtant les deux causes.** Le compteur de la règle ACL
  `STAFF-20-permit-intranet-srv-app` reste à 0 avec l'ACL fautive. Il compte 1 à 3 paquets quand seul le service est
  arrêté : le trafic traverse le cœur et le serveur refuse. Aucune entrée 6.2 ne relie ce compteur aux causes de
  service. La forêt, qui n'a vu de service arrêté que sur d'autres hôtes, ne l'a pas appris. **Cette confusion n'est
  pas corrigée en 6.3**, puisque les paramètres restent figés. La sortie ne contient alors qu'une cause : la vraie
  n'y est pas, mais elle reste dans le Top-3.

**Fausses alertes de la régression logistique sur A**

| Essai | Fenêtre | Score | Lecture |
|---|---|---:|---|
| F-CUT-UP1-SW-SRV #2 | w01, saine | 0,877 | flux vidéo dégradé dans une fenêtre saine, déjà signalé dans le dataset ; les règles l'alertent aussi |
| F-NAT-R-EDGE-NAT_VLAN_31 #2 | w03, rétablie | 0,0028 | aucun flux anormal ; score à peine au-dessus du seuil (0,0016) |
| F-CUT-ACC-AP-STAFF #3 | w03, rétablie | 0,0017 | idem |

Les deux dernières alertes viennent du seuil très bas qu'impose C = 10. Les fenêtres saines suivantes ont un score
de 0,0014, 0,0014 et 0,0012 : la marge est mince.

**Toutes les mesures n'ont pas pu être calculées.** Sur B, il manque le taux de fausses alertes sur des essais sains
et le sous-ensemble DSW-1 et R-EDGE (§3). Tout le reste est calculé.

## 6. Conséquences pour le jumeau numérique

- **Une alerte par panne, peu de fausses alertes.** Avec ce seuil, le jumeau a détecté toutes les pannes des deux
  tests. Il faut s'attendre à environ une fausse alerte pour cent fenêtres saines, surtout juste après un
  rétablissement. Le jumeau peut afficher le score : les fausses alertes de A sont presque toutes à la limite.
- **Proposer trois causes, et des groupes.** La vraie cause est toujours dans les trois premières : le jumeau doit
  présenter un court classement, pas une seule cause. Une paire indiscernable doit être affichée comme telle (« accès
  coupé ou hôte éteint »), avec la vérification qui la tranche sur place, par exemple l'alimentation ou le câble.
  Le Top-1 à l'intérieur d'une paire n'est qu'une préférence apprise : sur A, la forêt choisit l'extinction pour 6 hôtes sur 7.
- **Risque d'intervention mal dirigée.** Deux erreurs enverraient un technicien au mauvais endroit :
  - VLAN 55 contre SVI 55 : intervenir sur le cœur DSW-1 au lieu du trunk de SW-ADM. La sortie groupée donne les
    deux causes, ce qui limite le risque.
  - Service Web contre ACL : chercher une règle d'accès sur DSW-1 alors que le serveur est arrêté. La sortie n'en
    donne qu'une. C'est l'erreur la plus coûteuse de B, et celle qu'une entrée de plus corrigerait : le compteur
    ACL déjà collecté.
- **Dégradations.** Les pertes restent le point faible : 5 sur 8 en tête sur A. Les liens d'un même chemin donnent
  le même symptôme. Le jumeau doit les présenter comme une zone, le chemin vidéo, plutôt que comme un lien.
- **Ce qu'il faudrait pour aller plus loin.** Il faudrait relier le compteur ACL aux causes de service, et ajouter
  les mesures déjà listées en 6.2 §7 : battement applicatif des hôtes, sondage depuis DSW-1, sondage de bordure.
  Toute modification sera validée sur l'entraînement, puis mesurée sur une **nouvelle** partition de test : A et B
  sont désormais lus.

## 7. Durée réelle

| Étape | Durée |
|---|---:|
| Gel : scores hors pli (CV-E et CV-C, 4 valeurs de C), modèles finaux, artefacts | 9,5 s |
| Évaluation : test A (465 fenêtres) 12,4 s, test B (144 fenêtres) 4,8 s | 17,2 s |
| **Calcul de la phase** | **26,7 s** |

Calcul sur le même PC qu'en 6.1 et 6.2 (8 cœurs logiques). Pour mémoire, la collecte des essais mesurés ici a pris
11 002 s pour A (3 h 03 min, 155 essais) et 3 439 s pour B (57 min, 48 essais), lors de la campagne 5.2.

Pour reproduire :

```powershell
python scripts/model_6_3.py freeze
```

```powershell
python scripts/model_6_3.py evaluate
```

```powershell
python -m unittest tests.test_models_6_3
```

Relancer `freeze` réécrirait les artefacts. Le commit `8fa3958` garde ceux qui ont été mesurés. `evaluate` vérifie
leurs empreintes avant de les appliquer.
