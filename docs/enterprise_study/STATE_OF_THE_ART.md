# État de l'art : sources, méthodes et enseignements

**Objectif :** réunir ce que l'on sait déjà, dans le projet et à l'extérieur, sur la génération de
données de pannes réseau et sur leur localisation. Le but est de concevoir SmartMall Enterprise sur
des choix argumentés, pas sur des habitudes.

**Statut :** page initialisée. Les enseignements internes viennent de LARGE. La revue externe reste à
faire (voir [`STUDY_BACKLOG.md`](STUDY_BACKLOG.md)).

## 1. Enseignements internes (SMALL et LARGE)

| Enseignement | Source |
|---|---|
| L'émulation, l'injection et l'audit sont fiables : 225/225 expériences acceptées, 224/225 classes d'observabilité conformes à la prédiction | [rapport final de production LARGE](https://github.com/Bjibjihamza/smartmall-network-digital-twin/blob/archive/pre-enterprise-cleanup/data/validation/linux_migration/smartmallVX/production/final/README.md) |
| Le prédicteur d'arbre RSTP reproduit les arbres mesurés. Il permet de prévoir l'observabilité **avant** de lancer une campagne | [`LARGE_PHASE4_DATASET_DESIGN.md`](https://github.com/Bjibjihamza/smartmall-network-digital-twin/blob/archive/pre-enterprise-cleanup/docs/large/LARGE_PHASE4_DATASET_DESIGN.md) §1 et §3 |
| Les sondes entre hôtes ne voient ni les liens bloqués ni un switch sans trafic. Ajouter des paires d'hôtes ne change rien : il faut un autre canal d'observation | idem §2 |
| Des modèles très différents (GB, MLP, GCN) plafonnent au même niveau sur cible inédite (0,43 à 0,51 en Top-1). La limite vient surtout des données | [`P8_FINAL_REPORT.md`](https://github.com/Bjibjihamza/smartmall-network-digital-twin/blob/archive/pre-enterprise-cleanup/docs/graph_ai/P8_FINAL_REPORT.md) |
| Sur les fenêtres ambiguës, le bon groupe de candidats est trouvé bien plus souvent que la bonne cible exacte | [`LARGE_DATASET_REVIEW.md`](https://github.com/Bjibjihamza/smartmall-network-digital-twin/blob/archive/pre-enterprise-cleanup/docs/large/LARGE_DATASET_REVIEW.md) §4 |
| Inter-switch : la perte au-delà de 5 % et la congestion déplacent l'arbre RSTP. Ces cas ont été exclus | [`LARGE_PHASE3_PILOT_VALIDATION.md`](https://github.com/Bjibjihamza/smartmall-network-digital-twin/blob/archive/pre-enterprise-cleanup/docs/large/LARGE_PHASE3_PILOT_VALIDATION.md) |
| Les compteurs d'interface (G2) voient des pannes invisibles aux sondes, par exemple L40 classé 1er en P7. Les indicateurs administratifs (G3) révèlent la réponse et restent exclus des entrées | [`P7_INFERENCE.md`](https://github.com/Bjibjihamza/smartmall-network-digital-twin/blob/archive/pre-enterprise-cleanup/docs/graph_ai/P7_INFERENCE.md), design §7 |

## 2. Réseau de référence

La maquette Cisco v3 (hors dépôt, voir [`README.md`](README.md)) montre à quoi ressemble un réseau
de centre commercial réaliste :
- **architecture :** 3 niveaux, 13 VLAN, VLAN 90 de gestion avec une adresse IP par switch ;
- **services :** HSRP, NAT et services DHCP, DNS, HTTP, FTP et mail (prévus).

Enseignement à vérifier : l'adresse de gestion de chaque switch rend réaliste une sonde vers
chaque switch.

## 3. Revue externe à mener

Domaines à couvrir. Aucune source externe n'est encore retenue ; chaque source ajoutée doit être
citée précisément (auteurs, titre, année, lien).

| Domaine | Ce que l'on cherche |
|---|---|
| Tomographie réseau et localisation par sondes | Limites d'identifiabilité, placement des sondes, ambiguïtés structurelles |
| Localisation de pannes par graphes (GNN) | Jeux de données utilisés, protocoles d'évaluation, généralisation à des cibles ou topologies inédites |
| Datasets publics de pannes ou d'incidents réseau | Réalisme, volume, biais connus, ce qui manque aux données synthétiques |
| Modèles de pannes réelles en entreprise | Fréquence par type d'équipement, pannes intermittentes ou dégradées, pannes multiples |
| Émulation réseau (Mininet, conteneurs) | Support VLAN, routage, VRRP/HSRP, NAT ; fidélité temporelle |
| Génération de trafic réaliste | Profils de charge, trafic applicatif, bruit de fond |
| Conception d'expériences | Équilibrage, répétitions contre diversité des cibles, puissance statistique |

## 4. Méthodes à évaluer pour SmartMall Enterprise

Pistes notées dans la revue de LARGE ; chacune doit être confrontée à la revue externe :
- sondes vers les adresses de gestion des switches ;
- plusieurs flux simultanés et trafic de fond ;
- plusieurs arbres couvrants, et la panne de la racine ;
- pannes graduelles, intermittentes, simultanées ; pannes de couche 3 et de services ;
- étiquetage du groupe structurel et de la classe d'observabilité de chaque fenêtre.
