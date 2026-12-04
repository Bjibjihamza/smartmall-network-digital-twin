# Questions de recherche et hypothèses

**Objectif :** lister les questions qu'il faut trancher avant de concevoir SmartMall Enterprise, et
les hypothèses qui doivent être vérifiées.

**Comment s'en servir :**
- chaque question porte un identifiant stable et renvoie vers l'axe de la revue de LARGE
  ([`LARGE_DATASET_REVIEW.md`](../large/LARGE_DATASET_REVIEW.md)) qui l'a fait naître ;
- quand une question est tranchée, la décision va dans [`DECISIONS.md`](DECISIONS.md) et la question
  passe à l'état « tranchée ».

**États :** ouverte · en étude · tranchée.

## Questions

| ID | Question | Origine | État |
|---|---|---|---|
| Q-01 | SmartMall Enterprise doit-il reproduire exactement la maquette Cisco v3, la reprendre en l'agrandissant, ou rester une topologie propre au projet ? | comparaison LARGE / Cisco | ouverte |
| Q-02 | Quelles classes de position faut-il mettre en panne, et combien de cibles par classe et par zone ? | axe 1 | ouverte |
| Q-03 | Quel équilibre entre nombre de cibles distinctes et répétitions par condition ? | axe 2 | ouverte |
| Q-04 | Quels canaux d'observation sont réalistes et non révélateurs ? (sondes vers la gestion des switches, compteurs, autres) | axe 3 | ouverte |
| Q-05 | Quelle part de pannes invisibles par conception garder, et comment les étiqueter ? | axes 3 et 9 | ouverte |
| Q-06 | Comment calculer et stocker le groupe structurel (ambiguïté) de chaque fenêtre dans le dataset ? | axe 4 | ouverte |
| Q-07 | Quel modèle de trafic est crédible pour un centre commercial ? (flux simultanés, charges, trafic de fond, services) | axe 5 | ouverte |
| Q-08 | Comment obtenir plusieurs arbres couvrants, et la panne de la racine est-elle validable ? | axe 6 | ouverte |
| Q-09 | Quels types de pannes sont plausibles et observables ? (intensités, pannes graduelles, intermittentes, simultanées) | axe 7 | ouverte |
| Q-10 | Le moteur d'émulation peut-il supporter VLAN, routage inter-VLAN, VRRP (équivalent HSRP) et NAT, et à quel coût ? | axe 7, Cisco | ouverte |
| Q-11 | Quelles pannes de couche 3 et de services inclure ? (bascule de passerelle, NAT, DHCP, DNS, ACL bloquante) | axe 7, Cisco | ouverte |
| Q-12 | Comment équilibrer le plan par famille de pannes et par type de cible ? | axe 8 | ouverte |
| Q-13 | Quel volume de données faut-il pour que les résultats soient stables ? (fenêtres par cible, par classe) | axes 1, 2, 8 | ouverte |
| Q-14 | Quel protocole d'évaluation adopter dès le départ ? (classes d'observabilité, groupe trouvé, moyenne par classe, cibles et topologies inédites) | axe 9 | ouverte |
| Q-15 | Quels critères d'acceptation retenir pour la conception ? Les 8 seuils de la revue sont des propositions | revue, section « Acceptance checks » | ouverte |
| Q-16 | Comment montrer que les données sont « crédibles » ? (comparaison à des mesures ou statistiques réelles, revue par un tiers) | objectif du centre | ouverte |

## Hypothèses à vérifier

| ID | Hypothèse | Comment la vérifier | Lien |
|---|---|---|---|
| H-01 | Une sonde vers chaque switch rend les pannes de switch localisables (aujourd'hui Top-1 de 0,01 à 0,14 sur cible inédite) | prédiction hors ligne de l'observabilité avec le prédicteur existant, puis petite campagne pilote | Q-04 |
| H-02 | À budget égal, plus de cibles et moins de répétitions améliorent la généralisation à une cible inédite | comparaison par sous-échantillonnage de LARGE, puis pilote | Q-03 |
| H-03 | Une partie importante de l'écart Top-1 vient d'ambiguïtés structurelles et non des modèles | calcul du plafond atteignable par fenêtre (taille du groupe structurel) | Q-06 |
| H-04 | Plusieurs flux simultanés rendent visibles des liens aujourd'hui silencieux | prédiction des chemins de flux sur l'arbre, puis pilote | Q-07 |
| H-05 | Les modèles entraînés sur LARGE ne se transfèrent pas directement à une topologie de type Cisco | test de transfert, comme SMALL vers LARGE | Q-01 |
