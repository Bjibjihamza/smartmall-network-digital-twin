# SmartMall Network Digital Twin
## Point d'avancement — Infrastructure de simulation, génération de données et préparation de l'IA

**Projet :** Détection et localisation intelligente des défaillances réseau par Graph AI et jumeau numérique

**Périmètre :** Partie simulation réseau et intelligence artificielle

**État d'avancement :** 25 novembre 2026

---

## 1. Point de départ : quel problème cherchons-nous à résoudre ?

Notre projet concerne la surveillance intelligente du réseau informatique d'un centre commercial.

Un centre commercial connecté peut regrouper plusieurs infrastructures : administration, commerces, terminaux de paiement (POS), serveurs, vidéosurveillance, Wi-Fi et équipements IoT.

Lorsqu'une panne réseau survient, plusieurs équipements ou services peuvent devenir inaccessibles. Cependant, **observer qu'un service ne fonctionne plus ne signifie pas que nous connaissons l'origine du problème**.

Par exemple, si plusieurs terminaux ne communiquent plus avec un serveur, la cause peut être un lien réseau défaillant, un switch indisponible ou un problème de performance.

Notre objectif est donc de développer un système capable de :

- Surveiller l'état d'un réseau et détecter les anomalies.
- Identifier les équipements ou liens susceptibles d'être responsables.
- Exploiter les relations entre équipements à travers un modèle de Graph AI.
- Représenter le réseau et ses incidents dans un jumeau numérique.
- Étudier les conséquences possibles d'une panne avant ou après son apparition.

La question scientifique qui guide notre travail est la suivante :

**Dans quelle mesure la prise en compte de la topologie du réseau par un modèle de Graph Neural Network permet-elle d'améliorer la localisation des défaillances par rapport aux méthodes classiques ?**

## 2. Pourquoi avons-nous commencé par la simulation ?

Avant d'entraîner un modèle d'intelligence artificielle, nous avons besoin de données réseau fiables et représentatives.

Un modèle de détection de pannes doit apprendre à partir de situations normales et anormales : connectivité, latence, pertes de paquets, trafic, état des équipements, etc.

Nous aurions pu utiliser un dataset public existant. Cependant, plusieurs difficultés se présentent :

**Premièrement, les données doivent correspondre à notre architecture réseau.** Un dataset provenant d'une infrastructure différente ne représente pas nécessairement les relations entre les équipements de notre centre commercial.

**Deuxièmement, nous avons besoin de connaître précisément l'origine de chaque panne.** Pour entraîner et évaluer un modèle de localisation, il faut savoir quel lien ou quel équipement était réellement défaillant.

**Troisièmement, nous voulons observer l'évolution d'un incident.** Il ne suffit pas d'avoir des exemples étiquetés « normal » et « panne ». Nous voulons suivre le réseau avant, pendant et après une perturbation.

Nous avons donc retenu une approche de **génération expérimentale de données par émulation réseau**.

Le principe consiste à construire un réseau virtuel, le faire fonctionner, y générer du trafic, provoquer volontairement des incidents, puis mesurer leurs conséquences.

Nous connaissons ainsi la véritable cause de chaque incident, appelée *vérité terrain* ou *ground truth*.

**Point important :** les données ne sont pas inventées aléatoirement dans des fichiers CSV. Elles proviennent de mesures réalisées pendant l'exécution d'un réseau émulé. Elles restent expérimentales et ne doivent pas être considérées comme des données recueillies sur un véritable centre commercial.

## 3. Choix de l'environnement et des technologies

Nous avons choisi une architecture qui sépare l'émulation du réseau de l'analyse des données.

| Technologie | Rôle dans notre projet |
|---|---|
| **Ubuntu 22.04 / WSL2** | Fournir un environnement Linux pour les outils réseau |
| **Mininet** | Créer et exécuter les réseaux virtuels |
| **Open vSwitch (OVS)** | Assurer la commutation entre les équipements virtuels |
| **Python** | Automatiser les expériences, les pannes et la collecte |
| **iperf3** | Générer du trafic et mesurer les débits |
| **ping / ICMP** | Mesurer la connectivité, le RTT et les pertes |
| **Linux tc/netem** | Simuler les délais, pertes et limitations de bande passante |
| **JSON / CSV** | Décrire les topologies et enregistrer les données |
| **Conda sur Windows** | Préparer l'analyse des données et les futurs modèles IA |

### Pourquoi Ubuntu et WSL2 ?

Notre machine principale fonctionne sous Windows, mais Mininet et les mécanismes de réseau virtuel dont nous avons besoin s'appuient sur les fonctionnalités du noyau Linux.

Nous avons donc installé **Ubuntu dans WSL2**, qui permet d'exécuter un environnement Linux directement sur notre machine Windows, sans consacrer un ordinateur physique supplémentaire à la simulation.

Nous utilisons Ubuntu pour créer les réseaux et réaliser les expériences. Windows, avec Python et Conda, sert principalement au développement, à l'analyse et à la préparation des données.

### Pourquoi Mininet ?

Mininet permet de créer plusieurs équipements réseau virtuels sur une seule machine.

Chaque hôte virtuel dispose de sa propre pile réseau Linux et peut exécuter des commandes comme `ping` ou `iperf3`. Les liens et les switches sont également configurables.

Cela nous permet de tester des incidents sur une infrastructure contrôlée, sans acheter plusieurs switches, serveurs ou machines.

**Mininet n'est pas notre modèle d'IA.** C'est le laboratoire expérimental qui permet de produire les observations dont le modèle aura besoin.

## 4. Première réalisation : modéliser le réseau du centre commercial

Nous avons commencé par définir des topologies de tailles différentes afin de ne pas limiter le projet à un seul réseau.

Trois niveaux ont été retenus :

| Topologie | Dimension | Objectif |
|---|---|---|
| **SMALL** | 7 nœuds, 6 liens | Développer et valider le pipeline expérimental |
| **MEDIUM** | 14 nœuds, 17 liens | Étudier une infrastructure plus complexe et redondante |
| **LARGE** | 35 nœuds, 43 liens | Étudier le changement d'échelle |

Les trois topologies ont été décrites dans des fichiers JSON. Actuellement, SMALL est exécutée et validée ; MEDIUM et LARGE sont encore des conceptions à rendre opérationnelles.

### Exemple : SMALL

Notre première topologie comprend :

- Un switch de distribution : `DSW-1`.
- Deux switches d'accès : `SW-ADM` et `SW-COM`.
- Quatre hôtes : `PC-ADM`, `SRV-LOCAL`, `PC-SHOP` et `POS`.
- Six liens identifiés de L1 à L6.

Les liens disposent de paramètres de débit et de latence. Dans cette première topologie, les liaisons montantes sont configurées à 1 Gb/s et les accès à 100 Mb/s, avec un délai de base de 1 ms par lien.

Nous avons ensuite développé des scripts Python capables de lire la description JSON et de construire automatiquement le réseau correspondant dans Mininet.

Après son démarrage, nous avons validé la connectivité entre les hôtes. Le premier objectif était de disposer d'un réseau sain et reproductible avant de commencer les injections de pannes.

## 5. Comment fonctionne concrètement notre simulateur ?

C'est le cœur de notre travail actuel.

Nous avons développé un ensemble de scripts qui transforment Mininet en véritable environnement d'expérimentation automatisée.

Une expérience suit le processus suivant :

**Étape 1 — Construction du réseau**

Le script charge la topologie JSON, crée les switches et les hôtes, configure les liens et vérifie la connectivité initiale.

**Étape 2 — Génération de trafic**

Nous utilisons notamment iperf3 pour produire du trafic UDP entre `PC-SHOP` et `SRV-LOCAL`.

Nous avons défini plusieurs conditions : aucun trafic supplémentaire, 5 Mb/s et 40 Mb/s.

Cela permet d'étudier comment le réseau se comporte à différents niveaux de charge.

**Étape 3 — Observation du réseau sain**

Pendant une première période, nous collectons des mesures de référence. Elles représentent le fonctionnement normal du réseau.

**Étape 4 — Injection d'un incident**

Le script provoque volontairement un problème précis : coupure d'un lien, panne d'un équipement, augmentation de latence, perte de paquets ou limitation de bande passante.

L'identifiant du composant concerné et les paramètres de l'incident sont enregistrés séparément comme vérité terrain.

**Étape 5 — Mesure des conséquences**

Pendant la panne, nous enregistrons notamment :

- La disponibilité des communications entre hôtes.
- Le temps aller-retour des paquets, appelé RTT.
- Les paquets transmis, reçus ou perdus.
- Le trafic entrant et sortant des interfaces.
- Les variations de compteurs et les rejets de paquets.
- Les mesures du flux UDP et les informations temporelles.

**Étape 6 — Restauration**

Le script rétablit le lien ou l'équipement et poursuit les mesures pour vérifier si le réseau retrouve son fonctionnement initial.

Dans notre protocole SMALL v2, les expériences sont organisées en trois phases : **HEALTHY → FAILED → RECOVERED**, avec trois fenêtres de mesure de quatre secondes par phase.

Une expérience produit donc plusieurs observations successives, et pas seulement une ligne de données.

**Étape 7 — Sauvegarde et audit**

Les résultats sont enregistrés dans des fichiers structurés, accompagnés d'un identifiant d'expérience, de la configuration utilisée et des informations sur l'incident.

Un auditeur automatique vérifie ensuite la cohérence des mesures, le comportement attendu de la panne et la restauration du réseau.

Les scénarios sont répétés afin d'étudier leur reproductibilité.

## 6. Quels incidents avons-nous réellement simulés ?

Nous avons progressivement enrichi notre environnement expérimental.

### Première campagne : coupures de liens

Nous avons commencé par désactiver les six liens de SMALL, un par un.

L'objectif était de vérifier si la perte d'un lien provoquait les interruptions de communication attendues, puis si la connectivité revenait après restauration.

Nous avons ensuite répété ces expériences avec différentes charges de trafic.

Cette étape a permis de valider simultanément l'injection de pannes, la génération de trafic et la collecte de télémétrie.

### Deuxième campagne : dégradations de performances

Nous avons ensuite étudié des problèmes qui ne rendent pas nécessairement le réseau totalement inaccessible.

Par exemple, nous avons introduit des délais supplémentaires, des pertes de paquets et une limitation de débit.

Un résultat important concerne la congestion : lorsqu'un flux de 40 Mb/s traverse une liaison limitée à 10 Mb/s, le débit reçu tombe autour de 9,6 à 9,8 Mb/s, avec des rejets de paquets réellement mesurés.

À l'inverse, un flux de 5 Mb/s reste transmis normalement dans ce même scénario de limitation.

Cela montre qu'une configuration réseau n'est pas nécessairement une anomalie observable : **l'effet dépend aussi du trafic qui traverse le réseau**.

### Troisième campagne : pannes d'équipements

Nous avons finalement ajouté des pannes de switches et d'hôtes, ainsi que des défaillances silencieuses.

Une panne silencieuse correspond ici à un switch qui reste apparemment actif, avec ses interfaces opérationnelles, mais qui ne transmet plus correctement les paquets.

Ces scénarios sont particulièrement intéressants pour notre objectif de diagnostic intelligent, car certains incidents produisent des conséquences similaires alors que leurs causes sont différentes.

## 7. Résultat actuel : notre premier dataset expérimental

À la fin des campagnes SMALL, nous avons construit et validé un premier dataset comprenant :

| Catégorie | Expériences |
|---|---:|
| Coupures de liens | 72 |
| Dégradations de latence | 15 |
| Pertes de paquets | 12 |
| Limitation de bande passante | 9 |
| Pannes de switches et d'hôtes | 30 |
| Défaillances silencieuses de switches | 18 |
| Réseau sans panne | 9 |
| **Total** | **165** |

Ce dataset représente **1 431 fenêtres de mesure**, dont 450 correspondent à une période où une panne est active.

Les contrôles de qualité rapportés sont satisfaisants : 19 vérifications de dataset et 48 tests logiciels ont réussi.

Les données sont conservées avec leurs métadonnées expérimentales, leurs labels et les rapports d'audit.

### Une première observation scientifique importante

Nous avons découvert que différentes pannes peuvent produire exactement les mêmes symptômes.

Par exemple, une coupure de L1, une coupure de L2 et certaines pannes du switch de distribution peuvent provoquer les mêmes pertes de connectivité entre les hôtes.

Cela signifie que la connectivité seule ne suffit pas toujours pour localiser précisément un incident.

L'ajout de mesures d'interfaces permet de distinguer davantage de situations, mais certaines ambiguïtés restent présentes.

C'est précisément une des motivations de notre prochaine étape : exploiter plusieurs mesures et la structure du réseau pour construire un système de diagnostic intelligent.

Il faudra néanmoins respecter une limite fondamentale : **aucun modèle d'IA ne peut garantir la distinction de deux pannes si les observations disponibles sont réellement identiques**.

## 8. Où en sommes-nous aujourd'hui ?

Il est important de distinguer l'avancement de l'infrastructure expérimentale de celui du projet global.

**Ce qui est réalisé :**

Nous avons construit l'environnement Ubuntu/Mininet, défini les trois topologies, automatisé la construction des réseaux, développé les mécanismes d'injection de pannes et de génération de trafic, validé les campagnes SMALL et produit un premier dataset.

Nous disposons également d'outils de contrôle qualité et d'une première représentation structurée des données, destinée à faciliter leur exploitation future.

**Ce qui n'est pas encore réalisé :**

Nous n'avons pas encore entraîné ni évalué le modèle Graph Neural Network du projet.

Nous n'avons pas encore démontré qu'un GNN localise mieux les pannes que les méthodes classiques.

Les topologies MEDIUM et LARGE ne sont pas encore validées expérimentalement, et le jumeau numérique intelligent final n'est pas encore opérationnel.

Notre position actuelle est donc claire :

**Nous avons terminé la première grande fondation expérimentale du projet : la simulation et la génération contrôlée de données sur SMALL. Nous entrons maintenant dans les étapes de généralisation et de préparation à l'apprentissage automatique.**

## 9. Quelle est la suite logique du projet ?

### A. Généraliser et enrichir les données

Nous allons adapter les scripts aux topologies MEDIUM et LARGE, dont la structure est plus complexe, puis exécuter de nouvelles campagnes contrôlées.

L'objectif est de disposer de données représentant plusieurs tailles de réseaux et différentes formes de pannes, et pas uniquement SMALL.

### B. Préparer les données pour l'IA

Nous transformerons ensuite les mesures brutes en données exploitables pour l'apprentissage.

La particularité de notre projet est que le réseau sera représenté sous forme de graphe :

- **Les nœuds** représenteront les switches, hôtes ou autres équipements.
- **Les arêtes** représenteront les connexions réseau.
- **Les attributs** représenteront les mesures : RTT, pertes, trafic, compteurs, etc.

Nous pourrons associer ces mesures à différentes fenêtres temporelles pour observer l'évolution du réseau.

Les labels d'incident seront utilisés pour l'apprentissage et l'évaluation, mais pas comme variables d'entrée du modèle.

### C. Développer et comparer les modèles de diagnostic

Nous commencerons par des méthodes de référence, telles que des règles fondées sur la connectivité et des modèles de machine learning tabulaire.

Nous développerons ensuite un ou plusieurs modèles de Graph Neural Networks, capables d'exploiter explicitement les relations de voisinage entre les équipements.

L'objectif sera de comparer les méthodes sur la détection et surtout la localisation des pannes, en évitant que des fenêtres issues d'une même expérience se retrouvent à la fois dans l'entraînement et dans le test.

### D. Construire le jumeau numérique

Le jumeau numérique constituera la couche de représentation et d'interaction du projet.

Il devra afficher la topologie du réseau, son état observé, les incidents détectés et les composants suspectés par le modèle.

Nous voulons également introduire une fonctionnalité *what-if* : sélectionner hypothétiquement un lien ou un équipement et étudier les conséquences possibles de sa défaillance sur le réseau.

Le jumeau numérique ne sera donc pas simplement un schéma interactif : il devra relier la représentation du réseau, les observations, le diagnostic intelligent et la simulation d'impact.

## 10. Synthèse du point d'avancement

Notre démarche suit une logique progressive :

**Concevoir le réseau → l'émuler → générer du trafic → injecter des pannes → mesurer → constituer un dataset → préparer les graphes → entraîner et comparer les modèles IA → construire le jumeau numérique.**

Jusqu'à présent, notre effort a surtout porté sur la partie qui précède l'intelligence artificielle.

Ce choix est méthodologique : un système de diagnostic intelligent nécessite d'abord des observations fiables, une vérité terrain connue et un protocole expérimental reproductible.

La prochaine grande étape consistera à transformer cette infrastructure de simulation en **un système capable d'apprendre à reconnaître et localiser des défaillances réseau**, puis de présenter ses résultats dans un jumeau numérique du centre commercial.
