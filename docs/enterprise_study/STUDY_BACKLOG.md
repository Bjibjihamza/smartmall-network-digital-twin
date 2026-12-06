# Backlog d'étude

**Objectif :** suivre les tâches d'étude nécessaires pour répondre aux questions de
[`RESEARCH_QUESTIONS.md`](RESEARCH_QUESTIONS.md). Ce backlog ne contient **pas** le plan
d'exécution de la campagne, qui viendra après l'étude.

**Priorités :**
- P1 : bloque la conception ;
- P2 : nécessaire avant de valider la conception ;
- P3 : utile, peut attendre.

**États :** à faire · en cours · fait · abandonné (avec la raison).

| ID | Tâche | Questions | Priorité | État |
|---|---|---|---|---|
| T-01 | Inventorier les capacités actuelles du moteur d'émulation : VLAN, routage, VRRP, NAT, services, et estimer le coût de chaque ajout | Q-10, Q-11 | P1 | fait en lecture seule : [`TOPOLOGY_REFERENCE.md`](TOPOLOGY_REFERENCE.md) §4 |
| T-01b | Vérifier sur l'environnement de production les points restants : VLAN OVS avec RSTP, nœud routeur, keepalived, `iptables`/`nft`, DHCP/DNS, adresse de gestion des switches, PVST+/MSTP dans OVS 3.7.1, plusieurs flux iperf3 | Q-10, Q-19 | P1 | à faire |
| T-02 | Décider de la relation entre SmartMall Enterprise et la maquette Cisco v3 : copie, extension ou topologie propre. Comparer les options | Q-01 | P1 | fait : recommandation B ([`TOPOLOGY_REFERENCE.md`](TOPOLOGY_REFERENCE.md) §6), principe consigné en [D-004](DECISIONS.md) |
| T-03 | Établir le catalogue des classes de position par zone, et le nombre de cibles possibles par classe | Q-02 | P1 | fait sur la v0 : [`TARGET_CATALOG.md`](TARGET_CATALOG.md) ; à refaire si la topologie change |
| T-04 | Étudier les canaux d'observation réalistes : sondes vers la gestion des switches, compteurs. Prédire hors ligne leur effet avec le prédicteur existant | Q-04, H-01 | P1 | à faire |
| T-05 | Pour LARGE, à partir des groupes structurels G1+G2 déjà calculés (`scripts/build_eval_meta.py`, `data/eval_meta/dataset-large-phase4c-final/`), calculer par fenêtre active : la part de cibles identifiables seules, et le Top-1 maximal attendu si l'on choisit au hasard dans le groupe (moyenne de 1/taille). Ventiler par type de cible, par classe d'observabilité et par split. Ce plafond sert de référence à H-03 et aux critères d'observabilité de SmartMall Enterprise | Q-06, H-03 | P1 | à faire |
| T-06 | Revue externe : tomographie, localisation par GNN, datasets publics, pannes réelles en entreprise. Remplir [`STATE_OF_THE_ART.md`](STATE_OF_THE_ART.md) avec des sources citées | Q-09, Q-16 | P1 | à faire |
| T-07 | Établir le catalogue des pannes plausibles (L2, L3, services), avec réalisme, observabilité prévue et risque pour l'arbre couvrant | Q-05, Q-09, Q-11 | P2 | **fait (v1)** : [`FAULT_CATALOG.md`](FAULT_CATALOG.md) ; pilotes de la phase 4.3 faits et catalogue corrigé : [`FAULT_PILOTS_4_3.md`](FAULT_PILOTS_4_3.md) |
| T-08 | Proposer un modèle de trafic de centre commercial : flux, charges, trafic de fond, services | Q-07, H-04 | P2 | à faire |
| T-09 | Étudier la variation des arbres couvrants et la validation de la panne de la racine | Q-08 | P2 | à faire |
| T-10 | Tester par sous-échantillonnage de LARGE l'effet « plus de cibles, moins de répétitions » | Q-03, H-02 | P2 | à faire |
| T-11 | Estimer le volume de données nécessaire et la durée de génération | Q-13 | P2 | **fait pour la première campagne** : [`FAULT_PROTOCOL_4_4.md`](FAULT_PROTOCOL_4_4.md) §4 ; durée mesurée en préproduction, 71,6 s par essai, 522 essais en 10,4 h ([`PREPRODUCTION_5_1.md`](PREPRODUCTION_5_1.md) §7) |
| T-12 | Fixer le protocole d'évaluation (classes d'observabilité, groupe trouvé, cibles et topologies inédites) avant toute campagne | Q-14 | P2 | **fait en partie** : partage par essai, test A et test B (cibles inédites), groupes acceptés, dans [`FAULT_PROTOCOL_4_4.md`](FAULT_PROTOCOL_4_4.md) §4.3 ; topologies inédites encore ouvertes |
| T-13 | Confirmer ou réviser les 8 critères d'acceptation proposés dans la revue de LARGE | Q-15 | P2 | à faire |
| T-14 | Définir comment démontrer la crédibilité des données (références réelles, relecture externe) | Q-16 | P3 | à faire |
| T-15 | Préparer le test de transfert de LARGE vers une topologie de type Cisco | H-05 | P3 | à faire |
| T-16 | Rédiger une première proposition de topologie : zones, flux, schémas, trajets, écarts avec Cisco | Q-01, Q-02, Q-17 | P1 | fait : v0 puis v1 avec les choix de D-005, à relire : [`TOPOLOGY_PROPOSAL.md`](TOPOLOGY_PROPOSAL.md) |
| T-17 | Confirmer les trajets déduits de la proposition (§5) avec le prédicteur d'arbre, une fois la topologie écrite au format du dépôt | Q-01, H-01 | P2 | à faire |
| T-18 | Définir comment vérifier le fonctionnement normal de chaque usage (caisses, vidéo, barrière, Wi-Fi) dans le futur émulateur | Q-22 à Q-25, Q-18 | P1 | fait, à relire : [`HEALTHY_OPERATION.md`](HEALTHY_OPERATION.md) |
| T-19 | Construire le chemin principal POS-A → SRV-EXTERNAL dans la VM et valider un paiement de test, deux fois depuis un environnement propre | Q-22, O-01 | P1 | fait : [`HEALTHY_OPERATION_TRIAL_POS_A.md`](HEALTHY_OPERATION_TRIAL_POS_A.md) |
| T-20 | Construire les chemins CAM-ENTREE → NVR et PC-SEC → NVR dans la VM, valider production, enregistrement et consultation d'une image récente, deux fois depuis un environnement propre | Q-23, O-02 | P1 | fait : [`HEALTHY_OPERATION_TRIAL_CAM_ENTREE.md`](HEALTHY_OPERATION_TRIAL_CAM_ENTREE.md) |
| T-21 | Construire le chemin PC-SEC → IOT-GW dans la VM avec lecteur, barrière et capteur locaux au contrôleur ; valider badge autorisé réseau coupé, badge refusé et commande distante (accusé puis position), deux fois depuis un environnement propre | Q-24, O-03, HC-12 | P1 | fait : [`HEALTHY_OPERATION_TRIAL_PARKING.md`](HEALTHY_OPERATION_TRIAL_PARKING.md) |
| T-22 | Construire les accès Wi-Fi visiteurs et personnel dans la VM (bornes et clients filaires, relais DHCP sur DSW-1, SRV-INFRA, SRV-APP, NAT, règles d'accès) ; valider bail, DNS, Web et refus de l'intranet au visiteur, deux fois depuis un environnement propre | Q-18, O-04 | P1 | fait : [`HEALTHY_OPERATION_TRIAL_WIFI.md`](HEALTHY_OPERATION_TRIAL_WIFI.md) ; choix C-01 à C-08 à trancher |
| T-23 | Faire tourner les quatre essais validés ensemble sur une seule instance de la topologie (équipements et services partagés), usages simultanés, liens opérationnels ; verdict par usage et chronologie commune, deux fois depuis un environnement propre | T-19 à T-22, C-02 | P1 | fait : [`HEALTHY_OPERATION_TRIAL_INTEGRATED.md`](HEALTHY_OPERATION_TRIAL_INTEGRATED.md) ; exception NAT de SRV-INFRA et matrice §7.1 à trancher |
