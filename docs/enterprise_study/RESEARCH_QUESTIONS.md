# Questions de recherche et hypothèses

**Objectif :** lister les questions qu'il faut trancher avant de concevoir SmartMall Enterprise, et
les hypothèses qui doivent être vérifiées.

**Comment s'en servir :**
- chaque question porte un identifiant stable et renvoie vers l'axe de la revue de LARGE
  ([`LARGE_DATASET_REVIEW.md`](https://github.com/Bjibjihamza/smartmall-network-digital-twin/blob/archive/pre-enterprise-cleanup/docs/large/LARGE_DATASET_REVIEW.md)) qui l'a fait naître ;
- quand une question est tranchée, la décision va dans [`DECISIONS.md`](DECISIONS.md) et la question
  passe à l'état « tranchée ».

**États :** ouverte · en étude · tranchée.

## Questions

| ID | Question | Origine | État |
|---|---|---|---|
| Q-01 | SmartMall Enterprise doit-il reproduire exactement la maquette Cisco v3, la reprendre en l'agrandissant, ou rester une topologie propre au projet ? | comparaison LARGE / Cisco | tranchée sur le principe par [D-004](DECISIONS.md) : la maquette est une référence, on peut s'en écarter. Le contenu de chaque écart reste ouvert ([`TARGET_CATALOG.md`](TARGET_CATALOG.md) §8) |
| Q-02 | Quelles classes de position faut-il mettre en panne, et combien de cibles par classe et par zone ? | axe 1 | en étude : catalogue v0 dans [`TARGET_CATALOG.md`](TARGET_CATALOG.md) ; les nombres de cibles à mettre en panne dépendent de Q-13 |
| Q-03 | Quel équilibre entre nombre de cibles distinctes et répétitions par condition ? | axe 2 | ouverte |
| Q-04 | Quels canaux d'observation sont réalistes et non révélateurs ? (sondes vers la gestion des switches, compteurs, autres) | axe 3 | ouverte |
| Q-05 | Quelle part de pannes invisibles par conception garder, et comment les étiqueter ? | axes 3 et 9 | ouverte |
| Q-06 | Comment calculer et stocker le groupe structurel (ambiguïté) de chaque fenêtre dans le dataset ? | axe 4 | ouverte |
| Q-07 | Quel modèle de trafic est crédible pour un centre commercial ? (flux simultanés, charges, trafic de fond, services) | axe 5 | ouverte |
| Q-08 | Comment obtenir plusieurs arbres couvrants, et la panne de la racine est-elle validable ? | axe 6 | ouverte |
| Q-09 | Quels types de pannes sont plausibles et observables ? (intensités, pannes graduelles, intermittentes, simultanées) | axe 7 | ouverte |
| Q-10 | Le moteur d'émulation peut-il supporter VLAN, routage inter-VLAN, VRRP (équivalent HSRP) et NAT, et à quel coût ? | axe 7, Cisco | en étude : rien de cela n'existe dans le code ([`TOPOLOGY_REFERENCE.md`](TOPOLOGY_REFERENCE.md) §4) ; faisabilité à vérifier sur l'environnement (T-01b) |
| Q-11 | Quelles pannes de couche 3 et de services inclure ? (bascule de passerelle, NAT, DHCP, DNS, ACL bloquante) | axe 7, Cisco | ouverte |
| Q-12 | Comment équilibrer le plan par famille de pannes et par type de cible ? | axe 8 | ouverte |
| Q-13 | Quel volume de données faut-il pour que les résultats soient stables ? (fenêtres par cible, par classe) | axes 1, 2, 8 | ouverte |
| Q-14 | Quel protocole d'évaluation adopter dès le départ ? (classes d'observabilité, groupe trouvé, moyenne par classe, cibles et topologies inédites) | axe 9 | ouverte |
| Q-15 | Quels critères d'acceptation retenir pour la conception ? Les 8 seuils de la revue sont des propositions | revue, section « Acceptance checks » | ouverte |
| Q-16 | Comment montrer que les données sont « crédibles » ? (comparaison à des mesures ou statistiques réelles, revue par un tiers) | objectif du centre | ouverte |
| Q-17 | Quel dispositif de mesure est réaliste dans un réseau segmenté par ACL ? (station de supervision qui sonde hôtes, switches et passerelles, plutôt que toutes les paires d'hôtes) | [`TOPOLOGY_REFERENCE.md`](TOPOLOGY_REFERENCE.md) §5.3 | ouverte |
| Q-18 | Comment représenter le Wi-Fi et les objets IoT sans émulation radio ? (AP comme switch ou hôte filaire, clients filaires) | idem §4.3 | ouverte ; pour l'IoT, D-005 et HC-12 fixent le principe : seul IOT-GW est raccordé, les objets du parking et de l'alarme incendie restent locaux au contrôleur ; pour le Wi-Fi, une forme a été essayée (borne = pont L2 sur un port d'accès, client filaire sans adresse statique, [`HEALTHY_OPERATION_TRIAL_WIFI.md`](HEALTHY_OPERATION_TRIAL_WIFI.md) C-01), à confirmer |
| Q-19 | Faut-il des arbres différents par groupe de VLAN (DSW-2 racine pour une partie des VLAN), et peut-on les émuler alors qu'OVS RSTP n'a qu'une instance ? | idem §4.1 et §5.4 | ouverte |
| Q-20 | Le dédoublement des galeries commerçantes (E-01) est-il acceptable au regard du CDC §1.1 (« sans duplication artificielle de chaque boutique ») ? | [`TOPOLOGY_PROPOSAL.md`](TOPOLOGY_PROPOSAL.md) §6 | tranchée sur le principe par [D-004](DECISIONS.md) : l'écart est permis s'il est justifié ; E-01 est justifié dans [`TARGET_CATALOG.md`](TARGET_CATALOG.md) §5 |
| Q-21 | L'enregistreur vidéo doit-il être central (salle serveurs) ou local (switch de sécurité), et avec quel débit par caméra ? | idem E-04 | en partie tranchée : enregistrement central retenu par [D-005](DECISIONS.md) ; débit par caméra ouvert (T-08) |
| Q-22 | Quelle transaction de test prouve qu'une caisse fonctionne ? (protocole, serveur DNS des caisses, délai maximal, fréquence) | [`HEALTHY_OPERATION.md`](HEALTHY_OPERATION.md) O-01 | ouverte |
| Q-23 | Quel âge maximal pour qu'une image soit « récente », à la réception par le NVR et à la consultation depuis PC-SEC ? | idem O-02, avec T-08 | ouverte ; seuil de 5 s pris pour le seul essai CAM-ENTREE ([`HEALTHY_OPERATION_TRIAL_CAM_ENTREE.md`](HEALTHY_OPERATION_TRIAL_CAM_ENTREE.md)) |
| Q-24 | Quels échanges entre PC-SEC et IOT-GW : commande, acquittement, confirmation par le capteur, période du retour de position, délais ? | idem O-03, HC-12 | ouverte ; une forme a été essayée (commande TCP, accusé puis position sur la même connexion, retour toutes les 2 s) dans [`HEALTHY_OPERATION_TRIAL_PARKING.md`](HEALTHY_OPERATION_TRIAL_PARKING.md) |
| Q-25 | Les preuves applicatives du fonctionnement normal restent-elles des contrôles d'acceptation, ou deviennent-elles des observations du dataset ? | idem O-05, avec Q-04 | ouverte |

## Hypothèses à vérifier

| ID | Hypothèse | Comment la vérifier | Lien |
|---|---|---|---|
| H-01 | Des sondes émises depuis une station de supervision vers l'adresse de gestion de chaque switch réduisent la taille des groupes structurels des pannes de switch. C'est le cas notamment pour un switch sans trafic d'hôte : DSW-3 dans LARGE, DSW-2 dans la maquette Cisco telle quelle. Ces sondes restent un symptôme mesuré, pas un indicateur administratif. Elles ne rendent pas visibles les liens bloqués. | 1) Prédire hors ligne les groupes structurels avec et sans ces sondes. 2) Si la réduction est nette, la mesurer dans un pilote : Top-1 et set hit sur cible inédite, par type de cible. 3) Vérifier que ce canal ne rend pas la panne de switch triviale au point de masquer les autres difficultés. | Q-04, Q-17 |
| H-02 | À budget égal, plus de cibles et moins de répétitions améliorent la généralisation à une cible inédite | comparaison par sous-échantillonnage de LARGE, puis pilote | Q-03 |
| H-03 | Une partie importante de l'écart Top-1 vient d'ambiguïtés structurelles et non des modèles | calcul du plafond atteignable par fenêtre (taille du groupe structurel) | Q-06 |
| H-04 | Plusieurs flux simultanés rendent visibles des liens aujourd'hui silencieux | prédiction des chemins de flux sur l'arbre, puis pilote | Q-07 |
| H-05 | Les modèles entraînés sur LARGE ne se transfèrent pas directement à une topologie de type Cisco | test de transfert, comme SMALL vers LARGE | Q-01 |
