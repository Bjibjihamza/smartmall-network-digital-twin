# Phase 6.4 — point d'entrée de diagnostic avec le modèle figé

Point de départ : commit `c5cf889` (phase 6.3), artefacts figés en `8fa3958`
([`data/results/enterprise_6_3/fige/`](../../data/results/enterprise_6_3/fige/)). Le modèle, son seuil et les
14 paires indiscernables ne changent pas : rien n'est réentraîné ni réglé.

| Livrable | Fichier |
|---|---|
| Point d'entrée et commande | [`scripts/diagnostic_6_4.py`](../../scripts/diagnostic_6_4.py) |
| Contrat JSON (entrée et sortie) | [`diagnostic_6_4.schema.json`](diagnostic_6_4.schema.json), généré par `diagnostic_6_4.py schema` |
| Exemples pour l'interface | [`data/examples/diagnostic_6_4/`](../../data/examples/diagnostic_6_4/) : entrée et sortie de chaque cas, et `exemples.json` qui donne leur vérité terrain |
| Vérifications et latence | [`scripts/check_6_4.py`](../../scripts/check_6_4.py) → [`data/results/enterprise_6_4/verification.json`](../../data/results/enterprise_6_4/verification.json) |
| Tests | [`tests/test_diagnostic_6_4.py`](../../tests/test_diagnostic_6_4.py) |

## 1. Résumé

- **Reproduction de la 6.3.** Sur les 609 fenêtres des tests A et B, le point d'entrée redonne exactement les
  prédictions figées : le score et la décision du détecteur, les 10 premières causes avec leurs scores, les trois
  causes rendues et le groupe accepté. Il ne reçoit pour cela que l'enregistrement d'entrée de chaque fenêtre. Aucun
  écart.
- **Contrat.** Les 1 566 fenêtres du dataset 5.2 (entraînement, A et B) sont acceptées par le contrat d'entrée.
  Les entrées malformées, incomplètes, porteuses de vérité terrain ou hors du domaine d'entraînement reçoivent un
  statut explicite (§3).
- **Sans vérité ni partition.** L'inférence lit uniquement les artefacts figés, après contrôle de leurs empreintes,
  ainsi que le catalogue des pannes et la topologie de la VM. Elle n'ouvre jamais le dataset ni le plan des
  partitions, ce qu'un test vérifie avec un crochet d'audit Python sur les ouvertures de fichiers.
- **Latence.** Une fois les artefacts chargés (0,14 s), il faut 54,5 ms en médiane par fenêtre, 79 ms au 95ᵉ
  centile et 111 ms au plus. Un appel complet de la commande pour une fenêtre prend 4,6 s, en grande partie pour
  démarrer Python et importer les bibliothèques.

## 2. Utilisation

Une fenêtre au format du collecteur (l'enregistrement `entrees` du dataset 5.2) donne un diagnostic JSON :

```powershell
python scripts/diagnostic_6_4.py diagnose data/examples/diagnostic_6_4/3_panne_paire_ambigue.entree.json
```

Démonstration sur les trois exemples, avec contrôle que chaque sortie est identique à celle enregistrée :

```powershell
python scripts/diagnostic_6_4.py demo
```

Un fichier JSONL, ou `-` pour l'entrée standard, donne un diagnostic par ligne. Le code de retour vaut 0 si toutes
les fenêtres ont un diagnostic, 3 si l'une d'elles est invalide ou insuffisante. Depuis Python :

```python
from diagnostic_6_4 import Diagnostician
d = Diagnostician()          # charge et contrôle les artefacts une fois
sortie = d.diagnose(fenetre) # ne lève pas d'exception sur une mauvaise fenêtre : voir sortie["statut"]
```

## 3. Contrat

### Entrée

| Champ | Contenu |
|---|---|
| `duree_s` | durée de la fenêtre, obligatoire |
| `disponible` | une valeur booléenne pour chacune des 15 sources ; en option, `EQ:<équipement>` pour les 10 équipements réseau |
| `mesures` | les 15 sources. Les 12 sources applicatives contiennent leurs champs typés, ou `null` si la source est indisponible. `CNT-IF` contient une entrée par interface mesurée (42), `null` si l'interface n'a pas de compteur. `CNT-NAT` (5 classes) et `CNT-ACL` (9 règles) contiennent `{paquets, disponible}` |
| `fenetre`, `essai` | identifiants opaques, facultatifs ; `fenetre` est recopié dans la sortie |

Tout autre champ est refusé. Les noms de vérité terrain (`scenario`, `etiquette`, `partie`, `cause`, `cible`…)
le sont avec un message qui le dit.

### Statuts

| Statut | Quand | Sortie |
|---|---|---|
| `diagnostic` | entrée conforme et dans le domaine du modèle | détection, puis causes si alerte |
| `entree_invalide` | JSON illisible, champ absent, inconnu ou mal typé, compteur négatif, source déclarée disponible sans mesure, vérité terrain en entrée | `detection` null, `causes` vide, `problemes` liste chaque champ en cause |
| `entree_insuffisante` | entrée conforme mais hors de ce que l'entraînement couvre : `CNT-IF` indisponible ; plus de 11 sources indisponibles sur 15 ; plus de 21 interfaces sans compteur sur 42 ; durée hors de 15 à 17 s (les fenêtres de la campagne durent 16,0 à 16,1 s) | idem, avec la raison |

Les limites d'insuffisance sont les maxima observés sur les 957 fenêtres d'entraînement. Au-delà, le modèle
extrapolerait sans le dire.

### Sortie

| Champ | Contenu |
|---|---|
| `contrat` | `smartmall-diagnostic/1` |
| `statut` | voir ci-dessus |
| `modele` | `version` (`enterprise-6.3`), `gel` (`8fa3958`), `manifeste_sha256`, `seuil_detection` (0,001641), nombre de paires indiscernables (14) |
| `mesures_indisponibles` | les sources, équipements, interfaces et compteurs NAT et ACL indisponibles dans la fenêtre, toujours rendus, même pour une entrée insuffisante |
| `detection` | `alerte`, `score`, `seuil` et `nature_du_score` |
| `causes` | les trois premières causes si alerte, vide sinon : `rang`, `cause`, `cible`, `famille`, `objet`, `type_de_cible`, `score_modele` |
| `groupe_accepte` | non nul quand les deux premières causes forment une paire indiscernable figée : les deux causes, leurs cibles et le motif |
| `nature_des_scores_de_causes` | rappel de ce que sont ces scores, présent quand il y a des causes |
| `problemes` | vide pour un diagnostic ; sinon un `{champ, message}` par problème |

**Scores du modèle.** Les deux scores sont des sorties de modèle, pas des probabilités calibrées, et la sortie le
dit :

- le score de détection sort d'une régression logistique entraînée avec des classes équilibrées ; il n'a de sens
  que comparé au seuil ;
- chaque score de cause est la moyenne, sur les 200 arbres, de l'estimation que la cause est la bonne ; les causes
  sont notées une à une et leurs scores ne somment pas à 1.

Le schéma JSON (draft 2020-12) décrit l'entrée et la sortie, avec la liste exacte des interfaces, compteurs et
causes. Le contrôle du script est un peu plus strict que le schéma, sur trois points :

- une source déclarée disponible doit avoir ses mesures ;
- chaque interface doit être présente dans `CNT-IF`, au besoin avec la valeur `null` ;
- les limites d'insuffisance s'appliquent.

## 4. Exemples pour l'interface

Trois fenêtres du test A, dont la vérité terrain est dans `exemples.json` et non dans l'entrée :

| Exemple | Vérité | Sortie |
|---|---|---|
| `1_reseau_sain` | essai sain | pas d'alerte (score 0,000172, seuil 0,001641), aucune mesure indisponible |
| `2_panne_cause_proposee` | extinction de SW-SEC | alerte (score 1,0) ; 1. F-OFF-SW-SEC (0,9966), 2. F-CUT-UP1-SW-SEC (0,0886), 3. F-BH-SW-SEC (0,0236) ; pas de groupe ; indisponibles : 4 sources, l'équipement SW-SEC et ses 3 interfaces |
| `3_panne_paire_ambigue` | coupure de l'accès de POS-A | alerte (0,999977) ; 1. F-OFF-POS-A (0,9853), 2. F-CUT-ACC-POS-A (0,9847), 3. F-CUT-UP1-SW-COM-N (0,4525) ; groupe accepté : extinction de POS-A **ou** coupure de son accès ; indisponible : U-PAY |

Le troisième exemple montre pourquoi le groupe compte. La vraie cause est deuxième, à 0,0006 de la première :
l'interface doit présenter les deux causes ensemble, pas la première seule.

## 5. Vérifications

`python scripts/check_6_4.py` lit le dataset pour vérifier le point d'entrée, mais ne lui donne que les entrées.

| Vérification | Résultat |
|---|---|
| Contrat d'entrée : entraînement, A, B | 957, 465 et 144 fenêtres acceptées ; aucune refusée |
| Reproduction de la 6.3 (A et B) | 609 fenêtres, 186 en panne, 191 alertes, 68 groupes rendus : **0 écart** |
| Commande CLI sur l'exemple 3 | sortie identique à celle enregistrée |
| Tests (`tests/test_diagnostic_6_4.py`) | 12 tests : voir la liste ci-dessous |

Les 12 tests couvrent :

- l'absence d'ouverture du dataset et du plan pendant l'inférence ;
- les sorties des trois exemples et leur situation ;
- la version et le seuil annoncés ;
- les mesures indisponibles listées ;
- le refus de la vérité terrain et des champs inconnus ;
- 10 entrées invalides et 3 entrées insuffisantes ;
- l'acceptation d'une source indisponible à `null` ;
- l'égalité du schéma enregistré avec le schéma généré ;
- la commande CLI ;
- le fichier de vérification.

Les 191 alertes comprennent les 186 fenêtres en panne et les 3 fausses alertes déjà connues en 6.3, sur A ;
s'y ajoutent 2 alertes sur les fenêtres de A écartées des exemples sains, où la panne persiste.

## 6. Latence

Les mesures ont été prises sur le même PC qu'en 6.1 à 6.3 (8 cœurs logiques), en un seul processus, sur les
609 fenêtres de A et B.

| Étape | Durée |
|---|---:|
| Chargement et contrôle des artefacts (une fois) | 0,14 s |
| `diagnose()` par fenêtre : médiane / 95ᵉ centile / max / moyenne | 54,5 / 79,0 / 110,8 / 57,0 ms |
| Commande complète pour une fenêtre (démarrage de Python, imports, chargement, diagnostic) | 4,6 s |

La forêt (200 arbres sur 77 causes) et le calcul des entrées représentent l'essentiel du temps par fenêtre. Pour la
future interface, il faut garder un processus chargé, avec `Diagnostician` créé une fois, plutôt que d'appeler la
commande à chaque fenêtre. Avec des fenêtres de 16 s, la marge est de plus de deux cents fois.

## 7. Durée du travail

| Étape | Durée |
|---|---:|
| Phase 6.4 en temps réel, selon l'horloge du système : relevé du format des entrées sur l'entraînement, point d'entrée, contrôle, tests, rapport, jusqu'au commit | environ 11 min |
| Calcul : `check_6_4.py` (contrat sur 1 566 fenêtres, reproduction et latence sur 609, exemples, appel CLI), lancé deux fois | 50 s par passage |
| Tests de la phase (12) ; suite complète (243 tests Python) | 5 s ; 33 s |

Pour reproduire :

```powershell
python scripts/check_6_4.py
```

```powershell
python -m unittest tests.test_diagnostic_6_4
```
