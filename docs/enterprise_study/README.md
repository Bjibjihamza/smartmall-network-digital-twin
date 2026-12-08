# Centre d'étude SmartMall Enterprise

**Statut :** ouvert le 4 décembre 2026, phase d'étude. Aucune campagne n'est lancée depuis ce
dossier. Le plan d'exécution viendra après l'étude, dans un document séparé.

## Objectif

Étudier puis concevoir **SmartMall Enterprise**, le prochain réseau émulé et son dataset. L'étude
doit aboutir à des données crédibles, proches d'un réseau réel, sans biais connu et aussi complètes
que possible. On ne lance une campagne qu'une fois que la conception couvre tous les axes identifiés.

## Point de départ : LARGE

LARGE est notre point de départ :
- topologie de 35 nœuds et 43 liens ;
- 225 expériences acceptées ;
- modèles P4 à P8 évalués.

Il reste **gelé** : ses données et ses résultats ne changent pas, et il sert de référence de
comparaison.

**Depuis le nettoyage du 5 décembre 2026**, LARGE, SMALL, leurs données, scripts et rapports, ainsi que
les travaux P4 à P8, ne sont plus sur `main`. Ils sont intacts dans le tag Git
`archive/pre-enterprise-cleanup` ([`ENTERPRISE_CHECKPOINT.md`](../ENTERPRISE_CHECKPOINT.md)). Les liens de
ce dossier y renvoient, et les chemins cités sans lien (`scripts/build_large_dataset_review.py`,
`data/processed/…`, `data/eval_meta/…`) s'y trouvent aussi.

Sa revue, [`../large/LARGE_DATASET_REVIEW.md`](https://github.com/Bjibjihamza/smartmall-network-digital-twin/blob/archive/pre-enterprise-cleanup/docs/large/LARGE_DATASET_REVIEW.md), liste 9 axes à
corriger. Chaque chiffre y est recalculé par `scripts/build_large_dataset_review.py`. Les trois axes
principaux :
- seulement 22 composants sur 78 sont mis en panne ;
- aucune sonde ne vise un switch ;
- 255 fenêtres actives sur 540 sont ambiguës.

Autres sources internes :
- conception de la campagne LARGE :
  [`../large/LARGE_PHASE4_DATASET_DESIGN.md`](https://github.com/Bjibjihamza/smartmall-network-digital-twin/blob/archive/pre-enterprise-cleanup/docs/large/LARGE_PHASE4_DATASET_DESIGN.md) ;
- évaluation finale : [`../graph_ai/P8_FINAL_REPORT.md`](https://github.com/Bjibjihamza/smartmall-network-digital-twin/blob/archive/pre-enterprise-cleanup/docs/graph_ai/P8_FINAL_REPORT.md).

## Réseau de référence : maquette Cisco v3

La maquette Cisco Packet Tracer « Centre commercial v3 » et son cahier des charges sont réalisés par
un membre de l'équipe.
- **Contenu :** 2 switches de distribution de niveau 3, 5 switches d'accès, 13 VLAN, routage
  inter-VLAN, HSRP, NAT et sortie WAN simulée.
- **Hors dépôt :** les fichiers `.pkt` et le cahier des charges ne sont pas versionnés ici. Le `.pkt`
  contient des identifiants d'équipement, et ce dépôt est public.
- **Ce qu'on cite :** seulement des éléments de conception (topologie, plan VLAN), jamais de mot de
  passe ni de configuration complète.

## Périmètre

| Inclus | Exclu pour l'instant |
|---|---|
| Choix de la topologie, alignée ou non sur la maquette Cisco | Lancement de campagnes |
| Catalogue des pannes plausibles et de leur réalisme | Modification de LARGE ou de ses résultats |
| Observabilité : sondes, compteurs, adresses de gestion | Entraînement de nouveaux modèles |
| Trafic, équilibre du plan, volume de données | Plan d'exécution (document séparé, plus tard) |
| Capacités du moteur d'émulation (VLAN, routage L3, VRRP, NAT) | |
| Protocole d'évaluation et critères d'acceptation | |

## Index

| Page | Rôle |
|---|---|
| [`STATE_OF_THE_ART.md`](STATE_OF_THE_ART.md) | Sources, méthodes et enseignements utiles |
| [`RESEARCH_QUESTIONS.md`](RESEARCH_QUESTIONS.md) | Questions ouvertes et hypothèses à vérifier |
| [`TOPOLOGY_REFERENCE.md`](TOPOLOGY_REFERENCE.md) | Dossier de référence topologique : CDC, maquette et émulateur confrontés ; options et recommandation (T-01, T-02) |
| [`TOPOLOGY_PROPOSAL.md`](TOPOLOGY_PROPOSAL.md) | Proposition de topologie v1 (choix retenus D-005) : zones, flux, schéma fonctionnel des usages, schémas physique et logique, trajets caisse, vidéo et supervision avec secours, écarts avec Cisco |
| [`TARGET_CATALOG.md`](TARGET_CATALOG.md) | Catalogue des cibles (T-03) : périmètre des 80 éléments et 77 candidats, comptage par zone, rôles, comparables, canaux d'observation ; exemples galeries et DSW-2/trunk ; conserver, ajuster, laisser ouvert |
| [`PHASE4_CAMPAIGN_REVIEW.md`](PHASE4_CAMPAIGN_REVIEW.md) | Phase 4 : recomptage des campagnes SMALL, MEDIUM et LARGE depuis le tag d'archive, cas ambigus et invisibles, chiffres non reconstituables, limites reliées aux questions du catalogue |
| [`FAULT_CATALOG.md`](FAULT_CATALOG.md) | Catalogue des pannes (T-07) : 12 familles, 213 scénarios retenus sur les 77 cibles, vérité terrain séparée des mesures, exclusions, extensions (dont les liens de secours), signaux à vérifier, 8 pilotes pour la phase 4.3 ; scénarios et matrice zone × rôle × famille dans [`FAULT_CATALOG_SCENARIOS.md`](FAULT_CATALOG_SCENARIOS.md) (généré) ; corrigé par les pilotes (P3, P5, P7) |
| [`REPLAY_7_1.md`](REPLAY_7_1.md) | Phase 7.1 : le diagnostic dans le visualiseur Enterprise, en rejeu de fenêtres enregistrées ; un processus Python qui charge le modèle figé une fois ; vues 2D et 3D synchronisées ; parcours sain → panne → rétabli, cause en tête, paire « caisse éteinte ou câble coupé », entrée insuffisante ; vérité terrain à part ; commande, scénarios, temps mesurés, ordre des travaux, choix du rejeu avant le direct, difficultés |
| [`LIVE_7_2.md`](LIVE_7_2.md) | Phase 7.2 : le diagnostic en direct du collecteur de la VM dans le visualiseur ; fenêtres successives au contrat de la 6.4, analysées par le même `Diagnostician()` ; parcours sain → arrêt de SW-SEC → rétabli ; fenêtre manquante et flux arrêté ; délais panne → alerte et fermeture → navigateur ; ordre des travaux, difficultés, durée |
| [`DEMO_7_3.md`](DEMO_7_3.md) | Phase 7.3 : script court de la démonstration (commandes, moments, phrases), solution de secours par le rejeu |
| [`SYNTHESE_7_3.md`](SYNTHESE_7_3.md) | Phase 7.3 : démonstration complète depuis un démarrage à froid, captures 2D et 3D, interruption du flux, délai d'alerte et délai de localisation, secours sans VM, corrections issues de la répétition |
| [`DIAGNOSTIC_6_4.md`](DIAGNOSTIC_6_4.md) | Phase 6.4 : point d'entrée et commande de diagnostic d'une fenêtre avec le modèle figé de la 6.3 ; contrat JSON ([`diagnostic_6_4.schema.json`](diagnostic_6_4.schema.json)), statuts d'entrée invalide ou insuffisante, mesures indisponibles ; reproduction exacte des prédictions de la 6.3 ; trois exemples pour l'interface ; latence ; durée |
| [`MODELS_6_3.md`](MODELS_6_3.md) | Phase 6.3 : entrées, paramètres, seuil et paires indiscernables figés sur l'entraînement avant l'ouverture des tests ; pipeline régression logistique → forêt 6.2 et règles sur les tests A et B ; rappel, fausses alertes, Top-1, Top-3, groupes, bout en bout ; principales erreurs et conséquences pour le jumeau ; durée |
| [`MODELS_6_2.md`](MODELS_6_2.md) | Phase 6.2 : forêt améliorée (vivacité des composants, activité des services, entrées communes aux familles) contre les règles et la forêt 6.1 sur les mêmes plis ; Top-1, Top-3 et groupes sur toutes les cibles, DSW-1 et R-EDGE, et les autres ; paires de causes que les mesures ne séparent pas ; petit GNN testé et non retenu ; modèle proposé pour la 6.3 ; durée |
| [`MODELS_6_1.md`](MODELS_6_1.md) | Phase 6.1 : régression logistique (détection) et forêt aléatoire (causes et cibles, y compris jamais vues) contre le système à règles, sur l'entraînement seulement ; validations par essai (CV-E) et par cibles réservées (CV-C), imbriquées ; rappel, fausses alertes, Top-1, Top-3, groupes, confusions, durée ; suite 6.2 et avis sur un GNN |
| [`DATASET_5_2.md`](DATASET_5_2.md) | Phase 5.2 : campagne complète (522 essais, 1 566 fenêtres, 10 h 30), dataset et rapport de qualité : rattachement temporel (0 événement mal classé), données manquantes, marqueurs, partitions, échecs et relances, 6 fenêtres rétablies où la panne persiste (signalées), localiseur a priori conservé tel quel, références de version |
| [`PREPRODUCTION_5_1.md`](PREPRODUCTION_5_1.md) | Phase 5.1 : collecteur dans la VM, réseau de gestion séparé, injecteur des 77 scénarios, petit lot de 37 essais sains et en panne à deux niveaux d'activité ; audit de `plan.json` et répartition des six répétitions, disponibilité réelle des mesures, sondes identiques dans chaque fenêtre, marqueurs, événements mal classés, ordre et horloge monotone, 14 écarts corrigés, temps réel par essai ; verdict : prêt pour la collecte complète |
| [`FAULT_PROTOCOL_4_4.md`](FAULT_PROTOCOL_4_4.md) | Phase 4.4 : entrées du modèle (source, classe, disponibilité pendant une panne, format NAT/ACL fixe, ce qui est retiré), verdicts de 4.3 recalculés avec ces seules entrées (détection, localisation, P2 au niveau du segment), balayage de perte 1, 3, 5 % avec règle préenregistrée, plan chiffré de la phase 5 et partage entraînement / test par essai, recommandation de périmètre |
| [`FAULT_PILOTS_4_3.md`](FAULT_PILOTS_4_3.md) | Phase 4.3 : les huit pilotes P1 à P8 sur la topologie intégrée, en un lot ; prédiction avant l'essai, vérité terrain séparée des mesures, tableau par pilote, comparaison des causes (P2, P3), bail gardé contre client sans adresse (P5), perte de 3 % face à la variation normale (P7), détection puis localisation, corrections du catalogue, scénarios prêts pour la campagne |
| [`HEALTHY_OPERATION.md`](HEALTHY_OPERATION.md) | Fonctionnement normal : pour les caisses, la vidéo, la barrière et le Wi-Fi, qui déclenche, par où, résultat attendu et où le vérifier ; observations que l'émulateur doit encore permettre ; décisions ouvertes |
| [`HEALTHY_OPERATION_TRIAL_INTEGRATED.md`](HEALTHY_OPERATION_TRIAL_INTEGRATED.md) | Premier essai intégré dans la VM : paiement, caméra, parking et Wi-Fi en même temps sur une seule topologie ; divergences entre les scripts et choix provisoires, verdict par usage, chronologie commune et simultanéité, périmètre émulé, preuves |
| [`HEALTHY_OPERATION_TRIAL_WIFI.md`](HEALTHY_OPERATION_TRIAL_WIFI.md) | Quatrième essai dans la VM : Wi-Fi visiteurs et personnel, baux DHCP par le relais de DSW-1, DNS, page externe via le NAT, même page intranet obtenue par le personnel et refusée au visiteur par la règle d'accès ; deux essais réussis, choix de configuration encore ouverts, preuves |
| [`HEALTHY_OPERATION_TRIAL_PARKING.md`](HEALTHY_OPERATION_TRIAL_PARKING.md) | Troisième essai dans la VM : barrière du parking, badge autorisé réseau coupé, badge refusé, commande distante depuis PC-SEC avec accusé puis position du capteur, retour périodique ; choix d'émulation, deux essais réussis, preuves |
| [`HEALTHY_OPERATION_TRIAL_CAM_ENTREE.md`](HEALTHY_OPERATION_TRIAL_CAM_ENTREE.md) | Deuxième essai dans la VM : CAM-ENTREE enregistrée par le NVR, dernière image consultée depuis PC-SEC ; deux essais réussis, âge mesuré, seuil de l'essai, passages observés ou déduits, preuves |
| [`HEALTHY_OPERATION_TRIAL_POS_A.md`](HEALTHY_OPERATION_TRIAL_POS_A.md) | Premier essai dans la VM : paiement de test POS-A → SRV-EXTERNAL sur le chemin principal, deux essais réussis, passages observés ou déduits, preuves et commandes |
| [`../../viewer/enterprise/`](../../viewer/enterprise/README.md) | Maquette interactive de la v1 : bâtiment 3D (où) et réseau 2D (à quoi c'est relié), avec parcours caisse, caméra et parking |
| [`DECISIONS.md`](DECISIONS.md) | Décisions prises, avec leur justification |
| [`STUDY_BACKLOG.md`](STUDY_BACKLOG.md) | Tâches d'étude, priorités et état d'avancement |

## Règles de tenue

- **Questions :** une question ouverte va dans `RESEARCH_QUESTIONS.md`. Quand elle est tranchée, on
  ajoute une entrée datée dans `DECISIONS.md`, qui cite la question et la preuve.
- **Décisions :** une décision n'est jamais réécrite. Si elle change, une nouvelle entrée la remplace
  et pointe vers l'ancienne.
- **Chiffres :** tout chiffre cité vient d'un fichier du dépôt ou d'une source externe nommée.
