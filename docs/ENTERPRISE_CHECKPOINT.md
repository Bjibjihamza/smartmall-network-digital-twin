# Checkpoint SmartMall Enterprise : clôture des étapes 1 à 3

**Date :** 5 décembre 2026.

## Les étapes 1 à 3

1. **Étude.** Cahier des charges, maquette Cisco v3 et émulateur confrontés, topologie v1, catalogue des
   77 cibles, décisions et questions ouvertes : [`enterprise_study/`](enterprise_study/README.md).
2. **Essais de fonctionnement sain, usage par usage, dans la VM.** Paiement de POS-A, caméra CAM-ENTREE
   et NVR, barrière du parking, Wi-Fi visiteurs et personnel. Chacun est validé deux fois depuis un état
   propre. Les trois premiers se rejouent hors ligne dans le visualiseur
   ([`viewer/enterprise/`](../viewer/enterprise/README.md)).
3. **Essai intégré.** Les quatre usages tournent en même temps sur une seule topologie, avec les
   équipements et services partagés, et sont validés deux fois. Les divergences entre les scripts et les
   choix provisoires sont documentés, dont l'exception NAT de SRV-INFRA :
   [`HEALTHY_OPERATION_TRIAL_INTEGRATED.md`](enterprise_study/HEALTHY_OPERATION_TRIAL_INTEGRATED.md).

| Essai | Commit | Preuves |
|---|---|---|
| Paiement POS-A | `2471f77` | `data/validation/enterprise_payment_trial/` |
| Caméra et NVR | `67fe39d` | `data/validation/enterprise_camera_trial/` |
| Barrière du parking | `12d4c53` | `data/validation/enterprise_parking_trial/` |
| Wi-Fi visiteurs et personnel | `996c133` | `data/validation/enterprise_wifi_trial/` |
| Essai intégré | `5aa8bf5` | `data/validation/enterprise_integrated_trial/` |

## Archive de l'existant

**Tag Git : `archive/pre-enterprise-cleanup`**, posé sur `5aa8bf5`, le dernier commit stable avant le
nettoyage.

Il contient tout ce qui a été retiré de `main` :
- SMALL, MEDIUM, LARGE ;
- les datasets et résultats ;
- les travaux P4 à P8 ;
- les démos P6 et P7 ;
- les comptes rendus ;
- la migration d'environnement.

L'historique n'a pas été réécrit : chaque fichier retiré reste lisible à ce tag.

```bash
git checkout archive/pre-enterprise-cleanup                          # tout l'état d'avant
git show archive/pre-enterprise-cleanup:docs/large/LARGE_DATASET_REVIEW.md   # un seul fichier
git restore --source archive/pre-enterprise-cleanup -- docs/graph_ai/        # remettre un dossier
```

Sur GitHub : <https://github.com/Bjibjihamza/smartmall-network-digital-twin/tree/archive/pre-enterprise-cleanup>.

## Ce qui a été retiré de `main`

Au tag, le dépôt suivi compte 1 961 fichiers (125 Mo) ; après nettoyage, 617 (26 Mo). Ce qui reste est
surtout constitué des preuves des essais Enterprise et des captures du visualiseur.

| Retiré | Raison |
|---|---|
| `configs/` (21 fichiers) | configurations des campagnes SMALL et LARGE et des phases P4 à P7 |
| `data/processed/`, `data/results/`, `data/splits/`, `data/eval_meta/`, `data/catalog/` | datasets SMALL v2 et LARGE phase 4C, résultats P4 à P8, découpages, métadonnées d'évaluation, catalogue de l'archive SMALL |
| `data/validation/linux_migration/` (780 fichiers), `large_phase2*`, `large_phase3`, `large_phase4*`, `archive_receipts/` | preuves de la migration d'environnement et de la production LARGE, reçus d'archivage |
| `docs/small/`, `docs/large/`, `docs/graph_ai/`, `docs/environment/`, `docs/comptes_rendus/`, `docs/figures/`, `docs/OPERATIONS.md` | rapports SMALL, LARGE, P4 à P8, migration WSL2 → Arch → VMware, points d'avancement, figures et commandes de ces travaux |
| `scripts/` : 42 scripts, dont les 11 de `legacy/` et les 2 de `diagnostics/` | lanceurs de campagne, analyses, construction des datasets, P4 à P8, archivage |
| `src/smartmall/` : `ambiguity`, `benchmark`, `campaign_design`, `dataset`, `explain`, `feature_profiles`, `gnn`, `graph_export`, `graph_loader`, `inference`, `paths`, `splits`, `tomography`, `transfer` | chaîne dataset et Graph AI |
| `tests/` : 24 tests Python, `tests/js/p6_logic.test.js`, 5 fixtures RSTP et `ip link` | tests de ces campagnes, de leurs données et de leurs lanceurs |
| `viewer/p6_replay/`, `envs/`, `models/`, `notebooks/` | démo P6 et P7, environnement d'inférence, dossiers réservés au Graph AI |
| `viewer/enterprise/screens/avant_apres/` | captures redondantes d'une ancienne refonte du visualiseur |

## Ce qui reste, et pourquoi

| Gardé | Raison |
|---|---|
| `scripts/enterprise_*_trial.py`, `run_enterprise_*_trials.sh` | les quatre essais et l'essai intégré. **L'essai intégré importe les quatre scripts individuels** : ils doivent rester côte à côte |
| `data/validation/enterprise_*` | preuves des essais. **Les rejeux du visualiseur sont générés à partir d'elles** (`scripts/build_recorded_*.py --check`), et les tests y relancent les analyses |
| `src/smartmall/` : `topology`, `emulation`, `forwarding`, `l2safety`, `scenarios`, `probes`, `collector`, `experiment`, `telemetry`, `audit`, `clockcheck`, `iperf_receiver` ; `topologies/` ; `scripts/check_environment.py`, `check_clock.py`, `validate_topology.py`, `visualize_topology.py` ; leurs tests et fixtures | **noyau du moteur d'émulation**. L'étude Enterprise recommande de l'étendre (recommandation B de [`TOPOLOGY_REFERENCE.md`](enterprise_study/TOPOLOGY_REFERENCE.md), T-01). Il ne sert donc pas qu'aux anciennes campagnes. Ses lanceurs SMALL et LARGE sont au tag |
| `viewer/enterprise/` | le visualiseur, ses données de rejeu et ses captures actuelles |

Les liens des documents Enterprise vers LARGE, P7, P8 et l'environnement pointent désormais vers le tag.
Quelques commentaires du code du moteur citent encore des scripts SMALL retirés ; ils décrivent
l'historique et n'ont aucun effet à l'exécution.

## Données brutes hors Git

Elles sont ignorées par Git (`data/raw/`, `data/campaigns/`, `data/audits/`, `data/interim/`), sur le poste
Windows, et **n'ont pas été supprimées**.

| Données locales | Sauvegarde vérifiée (SHA-256) |
|---|---|
| SMALL v1 | dans l'archive externe `../smartmall-data-archive` ; le dossier local `data/raw/small_v1` n'existe plus |
| LARGE, 326 scénarios (257 Mo), et leurs campagnes et audits | **pas dans l'archive de ce poste**. Les reçus d'archivage (au tag, `data/validation/archive_receipts/`) indiquent une copie vérifiée sur l'archive de l'ancienne VM Linux, que ce poste ne peut pas vérifier |
| `data/interim/` (60 Mo : tenseurs, modèles, notes de faisabilité) | aucune : ce sont des produits intermédiaires régénérables |

Ces données locales sont donc la seule copie vérifiable d'ici des mesures LARGE. Elles restent en place
tant qu'une copie n'a pas été vérifiée sur un support accessible.

## Vérification de la clôture

Elle a été faite depuis un clone propre du commit de clôture `d670df6`, sans l'archive externe à côté :

| Vérification | Résultat |
|---|---|
| `python -m unittest discover -s tests` | 143 tests, tous passés ; 1 ignoré sous Windows (horloge `CLOCK_MONOTONIC_RAW`, Linux seulement) |
| `node --test tests/js/*.test.js` (Node 22) | 32 tests, tous passés |
| `python scripts/build_recorded_{payment,camera,parking}.py --check` | les trois générateurs retrouvent leurs preuves : « up to date » |
| `python scripts/enterprise_integrated_trial.py plan` | 315 commandes, sans root ni changement réseau ; le mode `plan` des quatre essais individuels fonctionne aussi |
| Visualiseur en `file://`, réseau coupé, 1280 × 720 (Chrome sans interface) | les rejeux paiement, caméra et barrière s'ouvrent dans les vues 3D et 2D, aucune erreur dans la console |
| `scripts/validate_topology.py topologies/large.json` (avec `networkx`) | validation structurelle réussie |

Le dépôt n'a pas d'intégration continue (aucun dossier `.github/`) : il n'y avait pas de CI à corriger.
