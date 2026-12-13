# SmartMall — script oral de la démonstration

Généré depuis les notes de `viewer/enterprise/presentation_script.js` (les mêmes que le panneau Notes, touche N, et la fenêtre présentateur). Chaque note dit ce qui peut être dit pendant la séquence ; les chiffres sont ceux des phases du projet (6.3 pour les tests figés, DT-04 pour le direct).

## 1. Découverte du Digital Twin

**1.1 · Le centre commercial**

Le jumeau numérique d'un centre commercial : le bâtiment en 3D et, à côté, son réseau d'entreprise en 2D. Une seule application, un seul état partagé entre les deux vues.

**1.2 · Les zones fonctionnelles**

Le réseau suit l'organisation du bâtiment : administration, galeries, exploitation, salle serveurs, Wi-Fi, sécurité, parking et IoT. La topologie de conception compte 36 équipements et 44 liens.

**1.3 · Un équipement et sa fiche**

Chaque équipement a sa fiche : rôle, zone, VLAN, connexions, et s'il est émulé dans la VM. SW-SEC, le switch de sécurité, sera la panne de la démonstration en direct.

**1.4 · Emplacement et connexions**

Vue combinée : à gauche où se trouve l'équipement, à droite à quoi il est relié. Une sélection d'un côté se répercute de l'autre.

## 2. Infrastructure réseau

**2.1 · La topologie générale**

La topologie v1 en couches : Internet simulé, bordure, cœur de distribution, accès, puis les équipements. Chaque switch d'accès correspond à une zone du bâtiment.

**2.2 · Organisation hiérarchique**

DSW-1 est le cœur : il route entre les VLAN et dessert tous les switchs d'accès. Tout le trafic inter-zones passe par lui, ce qui en fait un point clé du diagnostic.

**2.3 · Bordure, distribution et accès**

En haut, R-EDGE fait la traduction d'adresses (NAT) vers le fournisseur R-ISP et le service externe simulé. En dessous, la distribution DSW-1 et DSW-2, puis les switchs d'accès.

**2.4 · Liens principaux et de secours**

Chaque switch d'accès a deux uplinks : vers DSW-1, chemin principal, et vers DSW-2, secours prévu par la conception. DSW-2 et ces liens de secours ne sont pas émulés dans la VM.

**2.5 · Conception et périmètre émulé**

Trait plein : émulé dans la VM, 19 équipements et 3 objets IoT. Pointillés : conception seulement, aucune mesure n'en provient. Les 77 causes candidates du modèle figé visent 34 éléments, tous émulés ; ce que la conception montre au-delà n'est ni mesuré ni classé.

**2.6 · Du schéma au bâtiment**

La même sélection dans les deux vues : SW-COM-N est un switch du schéma, et un local technique de la galerie nord dans le bâtiment.

## 3. Services métier

**3.1 · Parking · la zone**

Premier usage : l'accès au parking. Avant toute panne, quatre usages ont été validés dans la VM (paiement, vidéosurveillance, parking, Wi-Fi) ; trois sont rejoués ici.

**3.2 · Parking · le lecteur de badge**

Le lecteur de badge à l'entrée, à hauteur du conducteur.

**3.3 · Parking · barrière et capteur**

La barrière et son capteur de position, qui dit si elle est ouverte ou fermée.

**3.4 · Parking · fonctionnement local**

Les trois objets dépendent en local de la passerelle IOT-GW, sans câble réseau : un badge autorisé ouvre la barrière même si le réseau est coupé.

**3.5 · Parking · la passerelle IoT**

IOT-GW est le seul élément du parking sur le réseau : il est relié à SW-IOT, dans la zone bâtiment / IoT.

**3.6 · Parking · commande distante prévue**

Trajet prévu de la commande : PC-SEC → SW-SEC → DSW-1 → SW-IOT → IOT-GW. C'est la conception, pas encore une mesure.

**3.7 · Parking · retour de position prévu**

Le capteur renvoie la position de la barrière à PC-SEC par le même chemin principal.

**3.8 · Parking · essai : réseau coupé**

Essai enregistré dans la VM. Réseau coupé : PC-SEC ne joint plus IOT-GW. C'est voulu, pour vérifier le fonctionnement local.

**3.9 · Parking · essai : ouverture locale**

Toujours réseau coupé : un badge autorisé ouvre la barrière en local. Les preuves de chaque étape sont consultables.

**3.10 · Parking · essai : commande distante**

Réseau rétabli : PC-SEC envoie la commande, IOT-GW répond « Commande reçue ».

**3.11 · Parking · essai : résultat**

Résultat : ouverture confirmée par le capteur, et non par la seule commande. Usage validé deux fois depuis un état propre.

**3.12 · Paiement · la caisse POS-A**

Deuxième usage : le paiement par carte. La caisse POS-A, boutique A, galerie nord.

**3.13 · Paiement · la connexion au réseau**

Un câble d'accès relie POS-A au switch de la galerie nord, SW-COM-N.

**3.14 · Paiement · vers la distribution**

SW-COM-N remonte à DSW-1, chemin principal, et à DSW-2, secours prévu par la conception.

**3.15 · Paiement · trajet prévu**

Trajet prévu : POS-A → SW-COM-N → DSW-1 → R-EDGE (NAT) → R-ISP → service de paiement simulé.

**3.16 · Paiement · essai : le VLAN sur le trunk**

Essai enregistré : sur l'uplink SW-COM-N → DSW-1, la capture montre la même connexion étiquetée VLAN 31, le VLAN de la caisse.

**3.17 · Paiement · essai : R-EDGE traduit l'adresse**

Avant R-EDGE, la source est 10.20.31.10 ; après, 198.51.100.2, même port et même séquence. Le compteur de la règle NAT passe de 0 à 1.

**3.18 · Paiement · essai : résultat**

Le service accepte, la caisse reçoit la confirmation. Résultat lu dans les traces de l'essai, pas simulé.

**3.19 · Vidéo · la caméra d'entrée**

Troisième usage : la vidéosurveillance. CAM-ENTREE filme le hall d'entrée.

**3.20 · Vidéo · le switch de sécurité**

Son câble rejoint SW-SEC, au poste de sécurité. C'est le switch que nous couperons en direct.

**3.21 · Vidéo · trajet prévu vers le NVR**

Trajet prévu des images : SW-SEC → DSW-1 → SW-SRV → NVR, l'enregistreur en salle serveurs.

**3.22 · Vidéo · la consultation**

L'agent consulte les images depuis PC-SEC, par le même cœur de réseau.

**3.23 · Vidéo · essai : l'image part**

Essai enregistré : la caméra envoie l'image n° 008 au NVR.

**3.24 · Vidéo · essai : routage par DSW-1**

PC-SEC demande l'image : la requête passe du VLAN 81 au VLAN 80 par DSW-1, TTL décrémenté à 63. Le routage inter-VLAN est observé, pas supposé.

**3.25 · Vidéo · essai : résultat**

PC-SEC reçoit l'image : même empreinte sur la caméra, le NVR et le poste, et elle est récente. Usage validé.

## 4. Diagnostic IA en rejeu

**4.1 · Le diagnostic**

Une fenêtre de 16 s de mesures du collecteur entre, un diagnostic sort : détection par régression logistique, puis classement des causes par forêt aléatoire. Campagne de 522 essais ; modèle entraîné sur la partie d'entraînement, figé avant la lecture des tests A et B.

**4.2 · Une fenêtre sans alerte**

Fenêtre enregistrée avant la panne. Pas d'alerte, sur les mesures disponibles. Rien n'est déclaré sain : seuls les équipements mesurés sont jugés.

**4.3 · Une panne apparaît**

Fenêtre suivante du même essai : le détecteur dépasse son seuil. Sur les tests figés : 138 pannes sur 138 détectées au test A, 3 fausses alertes sur 325 fenêtres saines.

**4.4 · Première hypothèse et Top-3**

Le modèle classe les causes : SW-SEC éteint en premier. Top-1 de 78 % au test A et 79 % au test B, et la vraie cause est dans le Top-3 pour toutes les fenêtres en panne des tests A et B.

**4.5 · Équipements concernés**

Les mêmes marques dans le réseau : le rang est porté sur l'équipement ou le lien. Le surlignage vient uniquement de la sortie du modèle.

**4.6 · Causes indiscernables**

Caisse éteinte ou câble coupé : les mesures ne les séparent pas. Le modèle le dit au lieu de trancher au hasard. 14 paires de ce type ont été identifiées.

**4.7 · Diagnostic à l'aveugle**

Un enregistrement dont la situation est cachée. Le jury lit le diagnostic comme un exploitant, sans connaître la panne.

**4.8 · La vérité terrain**

Révélation : une fenêtre du test B, sur une cible jamais vue à l'entraînement. La panne injectée n'est pas classée première : c'est une limite réelle du modèle, montrée telle quelle.

**4.9 · Retour sans alerte**

Dans cet enregistrement, la fenêtre qui suit le rétablissement ne donne plus d'alerte : aucune panne détectée sur les mesures disponibles, ce qui ne démontre pas à lui seul le bon état de chaque équipement.

## 5. Diagnostic en direct

**5.1 · Connexion à la VM**

Le collecteur tourne dans la VM sur le réseau émulé. Chaque fenêtre de 16 s est diagnostiquée à son arrivée, par le même modèle que le rejeu.

**5.2 · L'état initial**

On attend une fenêtre sans alerte. La régie agit sur la VM ; le modèle n'en reçoit rien, il ne voit que les mesures.

**5.3 · Injection de la panne** · *régie : Injecter SW-SEC*

J'éteins SW-SEC depuis la régie. La présentation ne le fait jamais à ma place : c'est ce clic, et lui seul.

**5.4 · La première alerte**

L'alerte arrive à la fin de la fenêtre en cours. Sa première hypothèse peut être fausse : en DT-04, la fenêtre de première alerte plaçait le NAT de R-EDGE en tête. Explication possible, non démontrée : la panne ne couvrait qu'une partie de cette fenêtre.

**5.5 · Évolution du diagnostic**

La fenêtre suivante peut couvrir entièrement la panne, et l'hypothèse principale peut alors changer, sans garantie. Rien n'est filtré ni retardé : chaque fenêtre est montrée telle que le modèle la classe.

**5.6 · Localisation de la cause**

Quand SW-SEC passe au rang 1, la barre l'indique avec son délai. Ce n'est garanti à aucune fenêtre précise : cela dépend notamment du moment où la panne tombe dans la fenêtre de 16 s.

**5.7 · Rétablissement** · *régie : Rétablir*

Je rallume SW-SEC depuis la régie.

**5.8 · Les fenêtres suivantes**

Une alerte peut encore suivre le rétablissement ; explication possible : la fenêtre mêle la panne et le retour. Une fenêtre sans alerte suit en général, sans délai garanti. Sans alerte veut dire aucune panne détectée sur les mesures disponibles, pas un bon état démontré.

**5.9 · Bilan des délais mesurés**

Les délais de ce cycle partent de la fin de l'application de la commande sur la VM et s'arrêtent à la réception de la fenêtre ; l'intervalle couvre la durée d'application et l'incertitude d'horloge. En DT-04, le départ était le début de l'application : environ 5,7–5,9 s jusqu'à la première alerte et 21,8–21,9 s jusqu'à SW-SEC en tête. Les deux séries ne se comparent pas directement, et quelques cycles ne font pas une distribution. Arrêter la session depuis la régie à la fin.
