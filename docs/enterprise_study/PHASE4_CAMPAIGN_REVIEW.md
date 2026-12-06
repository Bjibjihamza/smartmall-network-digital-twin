# Phase 4 : bilan des campagnes SMALL, MEDIUM et LARGE

**Date :** 6 décembre 2026. **Point de départ :** checkpoint Enterprise `a8415a5`
([`ENTERPRISE_CHECKPOINT.md`](../ENTERPRISE_CHECKPOINT.md)).

**Périmètre.** Ce document recompte les anciennes campagnes et relie chacune de leurs limites à une
question pour le catalogue Enterprise. Il ne conçoit pas encore ce catalogue : la tâche s'arrête au
bilan des campagnes.

**Comment les chiffres sont obtenus.**
- Les campagnes ont été retirées de `main` et vivent sous le tag `archive/pre-enterprise-cleanup`
  (commit `5aa8bf5`). Elles n'ont pas été restaurées.
- [`scripts/review_archived_campaigns.py`](../../scripts/review_archived_campaigns.py) lit chaque fichier
  avec `git show <tag>:<chemin>` et recalcule tout. Il écrit :
  - [`data/review/archived_campaigns/summary.json`](../../data/review/archived_campaigns/summary.json) :
    tous les chiffres de ce document ;
  - [`sources.json`](../../data/review/archived_campaigns/sources.json) : les 27 fichiers lus, chacun
    avec son empreinte Git au tag et son lien GitHub.
- Une seule exception lit des données locales hors Git (§6.1) :
  [`flows_from_raw.json`](../../data/review/archived_campaigns/flows_from_raw.json).
- [`tests/test_review_archived_campaigns.py`](../../tests/test_review_archived_campaigns.py) vérifie les
  fonctions de comptage sur de petites tables. Il recalcule aussi le résumé sur le tag et le compare au
  fichier versionné.

```powershell
python scripts/review_archived_campaigns.py --check    # « up to date » si le résumé versionné est à jour
```

Abréviations des sources (toutes au tag) :

| Abréviation | Fichier |
|---|---|
| `EXP` | `data/processed/<dataset>/experiments.csv` : un essai accepté par ligne |
| `LAB` | `data/processed/<dataset>/labels_window.csv` : vérité terrain par fenêtre |
| `EVAL` | `data/eval_meta/<dataset>/experiment_eval.csv` et `sample_eval_G1G2.csv` : observabilité prévue et mesurée, groupes structurels |
| `MAN` | `data/processed/<dataset>/build_manifest.json` : campagnes retenues, essais exclus et raisons |
| `DICT` | `data/processed/<dataset>/feature_dictionary_v3.csv` : colonnes mesurées, groupe et usage |
| `CFG` | `configs/small_stage{B,C,D}_full.json`, `configs/large_phase4_dataset.json`, `configs/excluded_campaigns.json` |
| `TOPO` | `topologies/{small,medium,large}.json` (encore présents sur `main`, identiques au tag) |
| `INV` | `data/catalog/small_v1_inventory.csv` : les 204 dossiers bruts de SMALL |

Avec `small_dataset_v2` pour SMALL et `dataset-large-phase4c-final` pour LARGE.

## 1. Vue d'ensemble

| | SMALL | MEDIUM | LARGE |
|---|---:|---:|---:|
| Topologie (`TOPO`) | 7 nœuds, 6 liens | 14 nœuds, 17 liens | 35 nœuds, 43 liens |
| **Cibles candidates** (nœuds + liens) | **13** | 31 | **78** |
| **Cibles distinctes mises en panne** | **13** (100 %) | 0 | **22** (28 %) |
| Campagnes retenues dans le dataset (`MAN`) | 5 | aucune | 8 |
| **Conditions** (protocole × clé de scénario, `EXP`) | **55** (52 avec panne, 3 témoins) | — | **39** clés : 36 avec panne, 3 témoins. Le plan en prévoit **45** (§6.1) |
| **Répétitions** par condition | 3 | — | 5 |
| **Essais acceptés** | **165** (156 avec panne, 9 témoins) | 0 | **225** (180 avec panne, 45 témoins) |
| Essais lancés puis écartés | 0 dans les campagnes retenues | — | 47 dans les campagnes retenues, plus 2 campagnes entières (§2.2) |
| Fenêtres (`LAB`) | 1 431 | — | 2 025 |
| **Fenêtres actives** (panne en cours) | **450** | — | **540** |

**MEDIUM n'a jamais été émulé.** Le tag ne contient que sa topologie : aucune configuration de
campagne, aucun essai, aucun dataset. Ses 31 candidats (6 switches, 8 hôtes, 17 liens, dont un lien
entre distributions et 8 liaisons montantes) sont donnés pour mémoire.

## 2. Par campagne

### 2.1 SMALL

| Campagne (`EXP`, `MAN`) | Protocole | Contenu | Conditions | Répétitions | Essais acceptés | Fenêtres | Actives | Cibles distinctes |
|---|---|---|---:|---:|---:|---:|---:|---:|
| `campaign_20261125T134916Z_249a1c` | `small_link_v1` | coupures L1 à L6, sans charge | 6 | 1 | 6 | 36 | 12 | 6 |
| `campaign_20261125T140815Z_f24de3` | `small_link_v1` | les mêmes 6 coupures | 6 | 2 | 12 | 72 | 24 | 6 |
| `campaign_B_full_…155024Z_bef001` | `small_scenario_v2` | coupures L1 à L6 et témoins, à 0, 5 et 40 Mb/s | 21 | 3 | 63 | 567 | 162 | 6 |
| `campaign_C_full_…165402Z_db0b5f` | `small_scenario_v2` | délai, perte, débit sur L2 et L5 | 12 | 3 | 36 | 324 | 108 | 2 |
| `campaign_D_full_…173105Z_35c196` | `small_scenario_v2` | extinction et trou noir des 3 switches, extinction des 4 hôtes | 16 | 3 | 48 | 432 | 144 | 7 |
| **Total** | | | **55** | **3** | **165** | **1 431** | **450** | **13** |

- **Protocoles.** Les deux campagnes v1 partagent leurs clés de scénario avec la campagne B. Une
  condition est donc comptée par couple (protocole, clé).
- **Répétitions v1.** Le champ `repetition` y vaut `249a1c#1`, `f24de3#1` ou `f24de3#2`. Les 3 essais
  par condition v1 viennent donc de deux campagnes, sans configuration v1 au tag (§6.2).
- **Fenêtres.** Une fenêtre v2 dure 4 s. Chaque essai v2 en compte 9 : 3 saines, 3 en panne, 3 de
  récupération. Un essai v1 en compte 6, de 3,1 à 10,3 s, dont 2 actives.
- **Essais écartés.** Les campagnes retenues n'en ont aucun (`MAN`). L'inventaire (`INV`) recense
  204 dossiers bruts :
  - 165 dans le dataset ;
  - 21 pilotes et 1 essai de fumée v2 ;
  - 8 essais v1 de développement et 1 essai v1 échoué ;
  - 7 vérifications du récepteur, dont 3 échouées ;
  - 1 pilote de charge et 1 sonde de conception.

### 2.2 LARGE

Chaque campagne de production joue une répétition des 45 conditions. Les essais échoués ont été
relancés dans des campagnes `retry` :

| Répétition | Campagnes (`EXP`, `MAN`) | Acceptés | Écartés (`MAN`) | Fenêtres actives |
|---:|---|---:|---|---:|
| 1 | `…20261201T191101Z_2aecc9` | 45 | 0 | 108 |
| 2 | `…20261201T210437Z_1e0481`, puis `retry_…224435Z_8fcaf8` | 44 + 1 | 1 (`effect_loss_icmp_observed`) | 105 + 3 |
| 3 | `…20261201T225545Z_11209e` | 45 | 0 | 108 |
| 4 | `…20261202T004243Z_250ed1` | 45 | 0 | 108 |
| 5 | `…20261202T024510Z_28bec1`, puis `retry_…115427Z_ad4a77` et `retry_…135230Z_1f15dd` | 1 + 42 + 2 | 44 (`clock_integrity`) + 2 (signature de connectivité, délai de récupération) | 3 + 99 + 6 |
| **Total** | 8 campagnes | **225** | **47** sur 272 lancés | **540** |

Deux campagnes entières sont exclues de tout dataset (`CFG` `excluded_campaigns.json`) :
- **tentative 1** (`…20261129T203658Z_22007c`) : abandonnée pour un décalage d'horloge sous WSL2.
  L'empreinte de ses preuves contient 8 identifiants d'essai ; le nombre d'essais lancés n'est pas
  enregistré (§6.2) ;
- **tranche 1, tentative 2** (`…20261130T181211Z_03563d`) : arrêtée à 30 essais sur 45 par décision.
  Ses 15 essais valides ne servent que de référence WSL2.

**Conditions.** La configuration en prévoit 45 : 36 avec panne et 9 témoins sans panne. Les témoins
sont un témoin au repos et huit couples (flux, charge). `EXP` ne garde que la charge : les 9 témoins
s'y réduisent à 3 clés (`NONE|-||load=0`, `=5`, `=40`), avec 5, 25 et 15 essais. Les 36 conditions
avec panne ont chacune exactement 5 essais acceptés, de répétition 1 à 5.

## 3. Couverture par type de cible, rôle et famille de panne

Les rôles sont déduits de la topologie (`TOPO`). Pour LARGE, les liens bloqués au démarrage et la
racine viennent de la configuration (`CFG` : `blocked_links`, priorité 4096 de DSW-1). « Exécutions »
compte les essais avec panne ; « Actives » compte les fenêtres en panne.

### 3.1 Par type de cible

| Type | SMALL : candidats / en panne / exécutions / actives | LARGE : candidats / en panne / exécutions / actives |
|---|---|---|
| Lien | 6 / 6 / 108 / 306 | 43 / 15 / 130 / 390 |
| Switch | 3 / 3 / 36 / 108 | 11 / 4 / 35 / 105 |
| Hôte | 4 / 4 / 12 / 36 | 24 / 3 / 15 / 45 |

### 3.2 Par rôle

| Rôle | SMALL | LARGE : candidats / en panne | Cibles LARGE en panne |
|---|---|---|---|
| Switch de distribution racine | DSW-1, seul switch de distribution, sans redondance : 1 / 1 | 1 / **0** | — (exclu par conception) |
| Autre switch de distribution | — | 2 / 2 | DSW-2, DSW-3 |
| Switch d'accès | 2 / 2 | 8 / 2 | SW-RETAIL-A, SW-SECURITY |
| Lien inter-distribution actif | — | 2 / 1 | L1 |
| Lien inter-distribution bloqué au démarrage | — | 1 / 0 | — (L2) |
| Liaison montante active | 2 / 2 | 8 / 6 | L4, L9, L14, L24, L29, L39 |
| Liaison montante bloquée (secours) | — | 8 / 2 | L10, L40 |
| Lien d'accès | 4 / 4 | 24 / 6 | L6, L8, L11, L28, L42, L43 |
| Hôte | 4 / 4 | 24 / 3 | PC-SHOP-02, PRINTER-ADM, SRV-MONITOR |

### 3.3 Par zone (LARGE)

| Zone | Candidats | En panne | Exécutions |
|---|---:|---:|---:|
| distribution (3 DSW, 3 liens entre eux) | 6 | 3 | 30 |
| administration | 9 | 4 | 20 |
| retail (deux switches) | 18 | 6 | 35 |
| security | 9 | 3 | 35 |
| services | 9 | 5 | 50 |
| iot | 9 | 1 | 10 |
| **payment** | 9 | **0** | 0 |
| **wifi** | 9 | **0** | 0 |

Dans SMALL, chaque zone a son lien d'accès et son hôte en panne. Les zones des switches d'accès y sont
déduites des hôtes qu'ils desservent : la topologie ne les donne pas.

### 3.4 Par famille de panne

| Famille (`EXP`) | SMALL : conditions / exécutions / cibles | LARGE : conditions / exécutions / cibles |
|---|---|---|
| `LINK_FAILURE` | 24 / 72 / L1–L6 | 12 / 60 / L1, L4, L8, L9, L10, L11, L14, L24, L28, L39, L40, L43 |
| `NODE_FAILURE` | 10 / 30 / 3 switches et 4 hôtes | 7 / 35 / DSW-2, DSW-3, SW-RETAIL-A, SW-SECURITY, 3 hôtes |
| `SWITCH_BLACKHOLE` | 6 / 18 / 3 switches | 3 / 15 / DSW-2, DSW-3, SW-SECURITY |
| `LINK_DELAY` | 5 / 15 / L2, L5 | 5 / 25 / L1, L28, L29, L39 |
| `LINK_LOSS` | 4 / 12 / L2, L5 | 5 / 25 / L14, L28, L29, L39, L42 |
| `LINK_BANDWIDTH` | 3 / 9 / L5 | 4 / 20 / L6, L28, L42 |

LARGE donne aussi une famille d'étude par condition (`CFG`, champ `condition.family`). Exécutions :
- `link_failure_reroute` 30 ;
- `latency` 25 ;
- `packet_loss` 25 ;
- `access_link_failure` 20 ;
- `switch_failure` 20 ;
- `congestion` 15 ;
- `host_failure` 15 ;
- `silent_switch` 15 ;
- `link_failure_standby` 10 ;
- `capacity_not_binding` 5.

**Intensités.** Une ou deux par famille :
- SMALL : délai de 5 ou 20 ms, perte de 5 %, plafond de 10 Mb/s ;
- LARGE : délai de 10, 20 ou 40 ms, perte de 2, 5 ou 20 %, plafond de 10, 20 ou 50 Mb/s.

Toutes les pannes sont uniques, franches et de couche 2 ou physique.

## 4. Cas ambigus et invisibles

Deux sources, toutes deux dans `EVAL` :
- **la prévision**, calculée avant les essais à partir de la topologie et des flux ;
- **la mesure** : règles appliquées aux fenêtres actives (tolérance `p3s3-v1`, seuil RTT de 2 ms).

### 4.1 Invisibles

| | SMALL | LARGE |
|---|---|---|
| Prévus invisibles aux sondes (G1) | 6 essais, 1 cible : plafond de L5 à 0 et 5 Mb/s, non contraignant | **35 essais, 7 conditions :** L10 et L40 (secours bloqués) ; L1 et DSW-2 (détour de même longueur) ; extinction et trou noir de DSW-3 (switch de secours seulement) ; plafond de L42 à 50 Mb/s, non contraignant |
| Prévus marginaux (G1) | aucun | 10 essais : coupures de L4 et L9, détour de +2 ms |
| Prévus invisibles même avec les compteurs (G1+G2) | les mêmes 6 | **25 essais, 5 conditions.** Les compteurs rendent L1 et DSW-2 visibles |
| Fenêtres actives non détectées par les règles G1+G2 | **17 / 450**, toutes sur le plafond de L5 | **88 / 540** : L10 15, L40 15, plafond de L42 15, extinction de DSW-3 15, trou noir de DSW-3 14, et 14 fenêtres de perte (L28 5, L39 5, L29 3, L14 1) |
| Dont fenêtres avec une interface dont le débit en paquets tombe à 0 | 0 | 88 |

**Cas à vérifier.** Côté LARGE, les 88 fenêtres non détectées montrent chacune au moins une interface
dont le débit en paquets tombe à 0 (`pps_silenced_interfaces`). Ce signal G2 n'entrait pas dans les
règles de détection. Il apparaît aussi pour le plafond non contraignant de L42, qui ne coupe rien :
il ne désigne donc pas forcément la cible. Le bilan ne tranche pas.

### 4.2 Ambigus

Une fenêtre active est ambiguë quand son groupe structurel compte plus d'une cible : les cibles dont
la signature prévue G1+G2 est identique (`EVAL`, colonne `n_device_G1G2`).

| | SMALL | LARGE |
|---|---|---|
| Fenêtres actives ambiguës (G1+G2) | **324 / 450** (72 %) | **255 / 540** (47 %) |
| Avec toutes les mesures parfaites (`n_perfect_G1G2`) | 213 / 450 | 120 / 540 |
| Avec les sondes seules (`n_pair_G1`) | 324 / 450 | 210 / 540 |
| Groupes regroupés pour le découpage S3 | {DSW-1, L1, L2}, {L3, PC-ADM}, {L4, SRV-LOCAL}, {L5, PC-SHOP}, {L6, POS} | {DSW-2, L1, L14, L39}, {L43, SRV-MONITOR}, {L8, PRINTER-ADM} |
| Taille des groupes (essais avec panne) | 1 : 42 ; 2 : 72 ; 3 : 36 ; 6 : 6 | 1 : 95 ; 2 : 40 ; 3 : 20 ; 16 : 20 ; 43 : 5 |

Motifs récurrents :
- **un hôte équivaut à son lien d'accès** : dans les deux cas, l'hôte ne répond plus ;
- **des liens en série** sur le seul chemin d'un flux ;
- **les liens de secours** se ressemblent tous.

SMALL est plus ambigu que LARGE : c'est un arbre sans redondance, où chaque hôte pend à un seul lien.

## 5. Mesures disponibles

D'après `DICT`, identique pour les deux datasets, et les contrôles de `quality_report.json` :

| Groupe | Colonnes | Points d'observation | Usage comme entrée de modèle |
|---|---|---|---|
| **G1 sondes** | `packets_received`, `loss_pct`, `rtt_avg_ms`, `reachable` (`rtt_mdev_ms` non utilisé) | **d'hôte à hôte seulement**. SMALL : 6 paires entre 4 hôtes ; LARGE : 36 paires, politique `access_coverage`, couvrant les 24 hôtes. **Aucune sonde ne vise un switch** | oui, par des agrégats dérivés |
| **G2 compteurs** | `rx/tx_mbps`, `rx/tx_pps`, `rx/tx_errors_delta` | les deux extrémités de chaque lien : 12 lignes par fenêtre dans SMALL, 86 dans LARGE | oui |
| **G3 mécanisme** | `admin_up`, `carrier`, `oper_up`, `route_unreachable`, `probe_status`, `packets_sent`, `tx_dropped_delta`, `qdisc_*` | idem | **restreint** : ces colonnes révèlent l'injection. L'état administratif retrouve la cible exacte dans 288/288 fenêtres SMALL et 285/285 LARGE où la panne passe par lui |
| Flux | `receiver_mbps`, `receiver_lost_packets`, `sender_alive_at_window_end`, `flow_active_fraction` | **un seul flux de fond par essai** (iperf3 UDP) | exclues des profils P3 |
| Conditions | `offered_mbps` | — | seulement si le déploiement connaît la charge |

- **SMALL v1** n'a ni flux, ni compteurs de file. Ses sondes sont séquentielles, à 2 paquets, sur des
  fenêtres de durée variable.
- **Classement des colonnes.** `DICT` est la version v3 du dictionnaire : `packets_sent`,
  `route_unreachable` et les `qdisc_*` y sont passés d'« observation » à « révélateur du mécanisme ».
- **Pas de mesure applicative.** Aucune campagne ne mesurait de service (DNS, DHCP, HTTP) ni de
  résultat métier.

## 6. Chiffres qui ne peuvent pas être reconstitués depuis le tag

### 6.1 Le flux des essais témoins de LARGE

`EXP` ne garde pas le flux. Les 9 témoins prévus ne se distinguent donc pas dans le tag (§2.2). Pour les
essais avec panne, la configuration le donne, car chaque condition a un seul flux. Pour les témoins, seul
le `incident.json` brut de chaque essai le donne.

Ces données brutes sont sur ce poste, hors Git, et ne sont pas dans l'archive externe (voir le
checkpoint). Avec `--raw-dir data/raw/large_v1`, le script les lit et écrit
[`flows_from_raw.json`](../../data/review/archived_campaigns/flows_from_raw.json). Les 225 essais y
sont retrouvés :

| Flux | F1 | F2 | F3 | F4 | F5 | aucun (repos) |
|---|---:|---:|---:|---:|---:|---:|
| Essais | 90 (40 %) | 40 | 35 | 30 | 25 | 5 |

Ce chiffre confirme celui de la revue LARGE, mais **il ne se recalcule pas depuis le tag seul**.

### 6.2 Autres chiffres absents

| Chiffre | Pourquoi | Où il pourrait être |
|---|---|---|
| Flux de fond des campagnes SMALL C et D | les configurations ne le précisent pas ; seule B le décrit (PC-SHOP → SRV-LOCAL) | `incident.json` bruts de SMALL, dans l'archive externe `../smartmall-data-archive` |
| Plan de conception de SMALL v1 | aucune configuration v1 au tag. Les 6 conditions et leurs 3 essais sont déduits de `EXP` | anciens scripts `legacy/` au tag |
| Nombre d'essais lancés par la tentative 1 de LARGE | non enregistré. Seuls 8 identifiants d'essai figurent dans l'empreinte de ses preuves | brut local, s'il existe encore |
| Fenêtres des 47 essais écartés et des campagnes exclues | hors dataset : seules les raisons sont au tag | brut local (LARGE) |
| Détail des audits par essai accepté | `EXP` ne garde que `PASS` | `data/audits/` et brut local |
| Arbre couvrant réellement observé dans chaque essai | `EXP` ne donne que les liens bloqués prévus | `rstp_show_at_start.txt` brut |
| Horodatage réel d'un essai LARGE (`scn_20261202T024510Z_e52127`) | les horodatages sont décalés de 27 028 s, conservés tels quels (`report.md`) | le rapport de la tranche 5 |
| Essais des phases antérieures (LARGE 1 à 4B, SMALL étape A) | hors dataset ; seuls les pilotes SMALL sont dans `INV` | rapports `docs/large/`, `docs/small/` au tag |
| Tout chiffre MEDIUM au-delà des candidats | jamais émulé | — |

### 6.3 Concordance avec les rapports d'époque

| Rapport | Chiffre | Recalcul |
|---|---|---|
| Fiche SMALL (`docs/small/SMALL_DATASET_CARD.md`) | 165 essais, 1 431 fenêtres, 0 exclu | identique |
| `report.md` de LARGE | 225 essais, 2 025 fenêtres, 47 exclus | identique |
| Revue LARGE (`docs/large/LARGE_DATASET_REVIEW.md`) | 22 cibles sur 78 ; 36 × 5 ; 35/180 invisibles ; 255/540 ambiguës ; F1 = 90 | identique (F1 : depuis le brut seulement) |
| `EVAL_REPORT.md` | 17 et 88 fenêtres non détectées | identique |

## 7. Synthèse : chaque limite historique et sa question pour le catalogue Enterprise

Le catalogue Enterprise ([`TARGET_CATALOG.md`](TARGET_CATALOG.md)) compte 77 candidats.

| # | Limite historique (preuve) | Question concrète pour le catalogue Enterprise | Lien |
|---|---|---|---|
| 1 | **Couverture.** LARGE ne met en panne que 22 de ses 78 candidats. Ni la zone paiement ni le Wi-Fi n'ont de cible ; DSW-1 jamais ; 2 secours sur 8, 6 liens d'accès sur 24, 3 hôtes sur 24 (§3). SMALL couvre tout, mais sur 13 candidats | Quels rôles du catalogue (§4.1 et §4.2) reçoivent au moins une cible dans **chaque zone**, en particulier les galeries (caisses), le Wi-Fi et la salle serveurs ? | Q-02, T-03 |
| 2 | **Racine jamais en panne.** DSW-1 est exclu de LARGE, faute de réélection validée | DSW-1 porte la racine, les passerelles et la bordure active. Sa panne sera-t-elle une cible, avec la bascule de passerelle validée avant la campagne ? | Q-08, Q-19, T-09 |
| 3 | **Répétitions contre cibles.** 3 (SMALL) et 5 (LARGE) essais par condition. Les signatures se répètent : la v1 de SMALL donnait déjà des signatures identiques sur 3 essais (`CFG` B) | Combien de répétitions par condition, 2 ou 3, pour libérer du budget vers des cibles distinctes ? | Q-03, T-10 |
| 4 | **Invisibles par conception.** 6/156 essais SMALL ; 35/180 LARGE invisibles aux sondes, dont 25/180 encore invisibles avec les compteurs (§4.1) | Le catalogue prévoit ses propres invisibles : les 8 uplinks de secours bloqués, et R-EDGE–DSW-2 sans sonde HC-10. DSW-2 et le trunk ne sont vus que par les sondes de gestion. Lesquels garder, en quelle proportion, et avec quelle étiquette par fenêtre ? | Q-05, T-04 |
| 5 | **Point de vue des sondes.** Les sondes vont d'hôte à hôte, aucune ne vise un switch (§5) | PC-IT sonde les adresses de gestion, mais c'est une seule source (catalogue §7). Faut-il une seconde source (HC-11), et sonder les adresses de bordure (HC-10) ? | Q-04, Q-17 |
| 6 | **Ambiguïté.** 72 % des fenêtres actives SMALL et 47 % LARGE ont un groupe de plus d'une cible (§4.2). Le groupe n'est calculé qu'après coup, dans `EVAL` | Le groupe structurel et la classe d'observabilité de chaque fenêtre seront-ils calculés **avant** la campagne et stockés dans le dataset ? Que faire des groupes prévus « hôte ≡ lien d'accès » et « extinction ≡ trou noir » ? | Q-06, T-05, T-17 |
| 7 | **Trafic.** Un flux par essai ; F1 porte 40 % des essais LARGE. Le flux des témoins n'est même pas dans les tables (§6.1) | L'essai intégré fait déjà tourner quatre usages en même temps. Quels flux simultanés et quelles charges garder par essai, et comment enregistrer le flux de chaque essai dans la table des essais ? | Q-07, T-08 |
| 8 | **Familles de pannes.** Couche 2 seulement : pannes uniques et franches, une ou deux intensités (§3.4) | NAT, DHCP, DNS, ACL et passerelle existent maintenant, validés en fonctionnement sain. Quelles pannes de couche 3 et de service entrent au catalogue, avec quelles intensités, et faut-il des pannes intermittentes ou progressives ? | Q-09, Q-11, T-07 |
| 9 | **Équilibre.** SMALL : 72 de ses 156 essais avec panne sont des coupures de lien (46 %). LARGE : de 5 à 30 essais par famille d'étude (§3.4) | Comment équilibrer le plan par famille et par type de cible ? Le seuil « au plus un facteur 2 » de la revue LARGE est-il retenu ? | Q-12, Q-15, T-13 |
| 10 | **Mesures.** G3 révèle l'injection et reste restreint. Les mesures de flux ont été exclues. Aucune mesure de service n'était prise (§5) | Les preuves des essais sains (paiement, âge de l'image, acquittement de la barrière, bail DHCP, compteur ACL) deviennent-elles des mesures du dataset, ou restent-elles des contrôles d'acceptation ? | Q-25, Q-04 |
| 11 | **Essais écartés.** 47 essais LARGE sur 272, dont 44 pour l'intégrité d'horloge dans une seule tranche, et deux campagnes entières exclues (§2.2) | Quel budget de relance prévoir, et quelles portes avant chaque tranche (horloge, état propre) reprendre des essais Enterprise ? | Q-13, T-11 |
| 12 | **Métadonnées hors des tables.** Flux, arbre réellement observé, détail d'audit et rôle de la cible ne sont que dans le brut. Le brut LARGE n'a pas de copie vérifiée accessible (§6) | Quelles colonnes la table des essais Enterprise doit-elle porter dès la conception : rôle, zone, flux, classe d'observabilité, groupe ? Où archiver le brut avant de construire le dataset ? | Q-06, Q-14 |
| 13 | **Une topologie, un arbre.** SMALL n'a aucune redondance ; LARGE a un seul arbre RSTP ; MEDIUM n'a jamais tourné | Enterprise sera-t-il la seule topologie de la campagne, ou faut-il garder un test de transfert vers LARGE ? Faut-il varier les priorités de pont ? | Q-01, Q-08, T-15 |
| 14 | **Fenêtres.** Fenêtres de 4 s, 3 saines, 3 en panne, 3 de récupération. `window_id` révèle la phase. La v1 avait des fenêtres de durée variable (§2.1) | Les usages Enterprise ont leurs propres échelles de temps : images toutes les 0,5 s, position du parking périodique, bail DHCP en 3 à 6 s. Quelle durée et quel découpage de fenêtres retenir pour eux ? | Q-13, Q-23, Q-24 |

**À garder des anciennes campagnes :**
- l'audit de chaque essai et l'exclusion des essais échoués ;
- la prévision d'observabilité avant campagne ;
- la séparation des étiquettes et des mesures ;
- les groupes G1, G2 et G3 ;
- les découpages par essai et par cible.

Les chiffres de ce bilan montrent qu'ils ont tenu : les décomptes recalculés concordent tous avec les
rapports d'époque (§6.3).
